#!/usr/bin/env python3
"""Agrega as contagens volumetricas de radares da BHTrans (dados abertos PBH).

Le o ZIP mensal membro a membro (AAAAMMDD/AAAAMMDD_HH.json, sem descompactar
em disco) e gera, em --saida-dir:

* volumes_horarios.csv  posto, data, hora, volumes por classe, n_faixas_vistas
* postos.csv            cadastro dos postos (coordenada = mediana)
* relatorio.md          qualidade do dado + analise de dias uteis (ter-qui)
* contagens_pico_tarde.csv / contagens_pico_manha.csv  (posto,x,y,volume)
  formato de entrada do passo 17 da issue #12 (EPSG:4326).

Posto = (ID DE ENDERECO, SENTIDO normalizado). So biblioteca padrao.

Uso:
    python3 scripts/prepara_contagens_bhtrans.py \
        --zip ABRIL_2023.zip --saida-dir agregado/ [--excluir-datas 2023-04-07,...]

Modo ``--contagens-auto`` (passo 17 da issue #12): a partir de
``volumes_horarios.csv`` + ``postos.csv`` ja gerados em ``--saida-dir`` (sem ``--zip``),
escreve ``contagens_auto_h7.csv``, ``contagens_auto_h17.csv`` (``posto,x,y,volume,sentido,via``)
e ``relatorio_contagens_auto.md``:

    python3 scripts/prepara_contagens_bhtrans.py --contagens-auto --saida-dir agregado/
"""
import argparse
import calendar
import csv
import datetime as dt
import json
import math
import multiprocessing as mp
import re
import statistics
import time
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

# Caixa aproximada de Belo Horizonte para validar coordenadas.
LAT_MIN, LAT_MAX = -20.2, -19.7
LON_MIN, LON_MAX = -44.2, -43.8
# Feriados do mes (informativo; ver --excluir-datas para exclusoes efetivas).
FERIADOS_ABRIL_2023 = {
    dt.date(2023, 4, 7): "Sexta-feira Santa",
    dt.date(2023, 4, 21): "Tiradentes",
}
PONTO_FACULTATIVO_POSSIVEL = dt.date(2023, 4, 6)
MANHA = range(5, 12)  # janela de busca da hora-pico da manha (5h-11h)
TARDE = range(14, 21)  # janela de busca da hora-pico da tarde (14h-20h)
MIN_HORAS_DIA_VALIDO = 20
FRACAO_DIAS_VALIDOS = 0.70
LIMIAR_COORD_M = 50.0
# Modo --contagens-auto
QUINTA_SANTA = dt.date(2023, 4, 6)
MIN_DIAS_AUTO = 4
HORAS_AUTO = (7, 17)


def norm_texto(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def norm_sentido(s):
    t = unicodedata.normalize("NFKD", norm_texto(s).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "sem-sentido"


def classe(c):
    """auto / moto / pesado / outro, a partir do texto bruto."""
    t = unicodedata.normalize("NFKD", norm_texto(c).upper())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    if t.startswith("AUTOMOVEL"):
        return "auto"
    if t == "MOTO":
        return "moto"
    if "CAMINHAO" in t or "ONIBUS" in t:
        return "pesado"
    return "outro"


def parse_coord(v):
    try:
        return float(str(v).strip().replace(",", "."))
    except ValueError:
        return None


def processa_membro(args):
    """Agrega um arquivo horario. Retorna estruturas pequenas (picklaveis)."""
    zip_path, nome = args
    with zipfile.ZipFile(zip_path) as z:
        eventos = json.loads(z.read(nome))
    esperado = re.search(r"(\d{8})_(\d{2})", nome)
    data_nome = esperado.group(1) if esperado else None
    vol = defaultdict(lambda: [0, 0, 0, 0])  # (end,sent,data,hora) -> t,a,m,p
    faixas_h = defaultdict(set)
    meta = {}
    brutos_class, brutos_sent = Counter(), Counter()
    invalidas = 0
    fora_data = 0
    sem_chave = 0
    for e in eventos:
        dh = e.get("DATA HORA")
        idend = e.get("ID DE ENDEREÇO")
        if not dh or idend is None:
            sem_chave += 1
            continue
        data, hora = dh[:10], int(dh[11:13])
        if data_nome and data.replace("-", "") != data_nome:
            fora_data += 1
        sent_raw = e.get("SENTIDO")
        sent = norm_sentido(sent_raw)
        brutos_class[repr(e.get("CLASSIFICAÇÃO"))] += 1
        brutos_sent[repr(sent_raw)] += 1
        k = (idend, sent, data, hora)
        v = vol[k]
        v[0] += 1
        c = classe(e.get("CLASSIFICAÇÃO", ""))
        if c == "auto":
            v[1] += 1
        elif c == "moto":
            v[2] += 1
        elif c == "pesado":
            v[3] += 1
        faixas_h[k].add(e.get("FAIXA"))
        m = meta.get((idend, sent))
        if m is None:
            m = meta[(idend, sent)] = {
                "coords": Counter(), "eqp": set(), "faixas": set(),
                "end": Counter(), "vel": Counter(), "sentidos": Counter(),
            }
        lat, lon = parse_coord(e.get("LATITUDE")), parse_coord(e.get("LONGITUDE"))
        if (lat is None or lon is None or not (LAT_MIN <= lat <= LAT_MAX)
                or not (LON_MIN <= lon <= LON_MAX)):
            invalidas += 1
        else:
            m["coords"][(round(lat, 6), round(lon, 6))] += 1
        m["eqp"].add(e.get("ID EQP"))
        m["faixas"].add(e.get("FAIXA"))
        m["end"][norm_texto(e.get("ENDEREÇO", ""))] += 1
        m["vel"][norm_texto(e.get("VELOCIDADE DA VIA", ""))] += 1
        m["sentidos"][norm_texto(sent_raw)] += 1
    return {
        "n": len(eventos), "vol": dict(vol),
        "faixas": {k: v for k, v in faixas_h.items()},
        "meta": meta, "class": brutos_class, "sent": brutos_sent,
        "invalidas": invalidas, "fora_data": fora_data, "sem_chave": sem_chave,
    }


def haversine_m(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 2 * 6371000 * math.asin(math.sqrt(a))


def mediana_ponderada(counter_valores):
    itens = sorted(counter_valores.items())
    total = sum(n for _, n in itens)
    acc = 0
    for v, n in itens:
        acc += n
        if acc >= total / 2:
            return v


def agrega(zip_path, nomes, workers):
    vol = defaultdict(lambda: [0, 0, 0, 0])
    faixas = defaultdict(set)
    meta = {}
    cls, sent = Counter(), Counter()
    tot = {"n": 0, "invalidas": 0, "fora_data": 0, "sem_chave": 0}
    tarefas = [(zip_path, n) for n in nomes]
    with mp.Pool(workers) as pool:
        for i, r in enumerate(pool.imap(processa_membro, tarefas), 1):
            for k, v in r["vol"].items():
                a = vol[k]
                for j in range(4):
                    a[j] += v[j]
            for k, s in r["faixas"].items():
                faixas[k] |= s
            for k, m in r["meta"].items():
                M = meta.get(k)
                if M is None:
                    meta[k] = m
                else:
                    M["coords"].update(m["coords"])
                    M["eqp"] |= m["eqp"]
                    M["faixas"] |= m["faixas"]
                    M["end"].update(m["end"])
                    M["vel"].update(m["vel"])
                    M["sentidos"].update(m["sentidos"])
            cls.update(r["class"])
            sent.update(r["sent"])
            for c in tot:
                tot[c] += r[c]
            if i % 60 == 0:
                print(f"  {i}/{len(tarefas)} arquivos", flush=True)
    return vol, faixas, meta, cls, sent, tot


def ordena(it):
    return sorted(it, key=lambda x: (str(x).zfill(0)))


def escreve_csvs(saida, vol, faixas, meta):
    postos = {}
    anomalias = []
    for (idend, sent), m in sorted(meta.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        pid = f"{idend}_{sent}"
        lat = lon = None
        if m["coords"]:
            lat = mediana_ponderada(Counter({c[0]: n for c, n in m["coords"].items()}))
            lon = mediana_ponderada(Counter({c[1]: n for c, n in m["coords"].items()}))
            dmax = max(haversine_m(lat, lon, c[0], c[1]) for c in m["coords"])
            if dmax > LIMIAR_COORD_M:
                anomalias.append((pid, dmax, len(m["coords"])))
        postos[pid] = {
            "posto_id": pid, "id_endereco": idend,
            "sentido": m["sentidos"].most_common(1)[0][0],
            "endereco": m["end"].most_common(1)[0][0],
            "lat": lat, "lon": lon,
            "equipamentos": " ".join(str(x) for x in sorted(m["eqp"], key=str)),
            "faixas_vistas": " ".join(str(x) for x in sorted(m["faixas"], key=str)),
            "velocidade_via": m["vel"].most_common(1)[0][0],
        }
    with open(saida / "postos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(next(iter(postos.values())).keys()))
        w.writeheader()
        w.writerows(postos.values())
    with open(saida / "volumes_horarios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["posto", "data", "hora", "volume_total", "volume_auto",
                    "volume_moto", "volume_pesado", "n_faixas_vistas"])
        for k in sorted(vol, key=lambda k: (k[0], k[1], k[2], k[3])):
            v = vol[k]
            w.writerow([f"{k[0]}_{k[1]}", k[2], k[3], v[0], v[1], v[2], v[3],
                        len(faixas[k])])
    return postos, anomalias


def datas_consideradas(mes_datas, excluir):
    """Ter-qui do mes, menos as datas excluidas. 6/4 permanece incluida."""
    out = []
    for d in sorted(mes_datas):
        if d.weekday() in (1, 2, 3) and d not in excluir and d not in FERIADOS_ABRIL_2023:
            out.append(d)
    return out


def analise(saida, datas_dado, excluir):
    """Le volumes_horarios.csv e produz texto + CSVs de pico."""
    por_posto = defaultdict(lambda: defaultdict(dict))  # posto -> data -> hora -> vol
    with open(saida / "volumes_horarios.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            por_posto[r["posto"]][r["data"]][int(r["hora"])] = int(r["volume_total"])
    dias = datas_consideradas(datas_dado, excluir)
    iso = [d.isoformat() for d in dias]
    linhas = ["", "## Dias uteis considerados (terca a quinta)", ""]
    for d in dias:
        nota = " (possivel ponto facultativo, mantida)" if d == PONTO_FACULTATIVO_POSSIVEL else ""
        linhas.append(f"- {d.isoformat()} {calendar.day_abbr[d.weekday()]}{nota}")
    linhas.append("")
    linhas.append(f"Total: {len(dias)} dias. Feriados do mes: "
                  + "; ".join(f"{d} ({n}, {calendar.day_name[d.weekday()]})"
                              for d, n in FERIADOS_ABRIL_2023.items())
                  + ". Nenhum cai de terca a quinta. Excluidas por argumento: "
                  + (", ".join(sorted(x.isoformat() for x in excluir)) or "nenhuma") + ".")
    # Curva horaria: soma de todos os postos por dia, mediana entre dias.
    soma = {d: [0] * 24 for d in iso}
    for dias_p in por_posto.values():
        for d in iso:
            for h, v in dias_p.get(d, {}).items():
                soma[d][h] += v
    curva = [statistics.median(soma[d][h] for d in iso) for h in range(24)]
    pico_m = max(MANHA, key=lambda h: curva[h])
    pico_t = max(TARDE, key=lambda h: curva[h])
    linhas += ["", "## Curva horaria (soma de todos os postos, mediana entre dias)", "",
               "| hora | veiculos |", "|---|---|"]
    linhas += [f"| {h:02d} | {curva[h]:.0f} |" for h in range(24)]
    linhas += ["", f"Hora-pico da manha (busca em {MANHA.start}h-{MANHA.stop - 1}h): "
               f"**{pico_m:02d}h-{pico_m + 1:02d}h** ({curva[pico_m]:.0f})",
               f"Hora-pico da tarde (busca em {TARDE.start}h-{TARDE.stop - 1}h): "
               f"**{pico_t:02d}h-{pico_t + 1:02d}h** ({curva[pico_t]:.0f})"]
    # Por posto.
    postos_csv = {}
    with open(saida / "postos.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            postos_csv[r["posto_id"]] = r
    minimo = math.ceil(FRACAO_DIAS_VALIDOS * len(iso) - 1e-9)
    tabela = []
    saidas = {"manha": [], "tarde": []}
    for p in sorted(por_posto):
        validos = [d for d in iso if len(por_posto[p].get(d, {})) >= MIN_HORAS_DIA_VALIDO]
        linha = {"posto": p, "validos": len(validos)}
        for nome, h in (("manha", pico_m), ("tarde", pico_t)):
            vs = [por_posto[p][d][h] for d in validos if h in por_posto[p][d]]
            linha[nome] = statistics.median(vs) if vs else None
            linha[nome + "_n"] = len(vs)
            c = postos_csv.get(p, {})
            if (len(validos) >= minimo and vs and c.get("lat") and c.get("lon")):
                saidas[nome].append((p, float(c["lon"]), float(c["lat"]), linha[nome]))
        tabela.append(linha)
    for nome, regs in saidas.items():
        with open(saida / f"contagens_pico_{nome}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["posto", "x", "y", "volume"])
            for p, x, y, v in regs:
                w.writerow([p, f"{x:.6f}", f"{y:.6f}", f"{v:g}"])
    linhas += ["", "## Pico por posto", "",
               f"Dia valido = posto com registro em >= {MIN_HORAS_DIA_VALIDO} das 24 horas. "
               f"Posto entra nos CSVs de pico com >= {FRACAO_DIAS_VALIDOS:.0%} dos {len(iso)} "
               f"dias validos (>= {minimo}) e coordenada valida. Mediana sobre os dias validos "
               "em que a hora-pico tem registro (hora sem registro nao conta como zero).",
               "", f"Postos com dados: {len(tabela)}; nos CSVs: manha {len(saidas['manha'])}, "
               f"tarde {len(saidas['tarde'])}.", "",
               "| posto | dias validos | mediana manha | n manha | mediana tarde | n tarde |",
               "|---|---|---|---|---|---|"]
    for t in tabela:
        fm = lambda x: "-" if x is None else f"{x:g}"
        linhas.append(f"| {t['posto']} | {t['validos']} | {fm(t['manha'])} | {t['manha_n']} "
                      f"| {fm(t['tarde'])} | {t['tarde_n']} |")
    return linhas, pico_m, pico_t, saidas


_ABREV_VIA = {"av": "avenida", "r": "rua", "rod": "rodovia", "pca": "praca", "pc": "praca",
              "al": "alameda", "tv": "travessa", "est": "estrada", "trav": "travessa"}


def normaliza_via(texto):
    """Nome da via sem acento, minusculo, sem numero nem complemento.

    ``"Av. Amazonas nº 7800"`` -> ``"avenida amazonas"``; o complemento depois da primeira
    virgula (``", esquina com ..."``, ``", oposto ao nº ..."``) tambem cai. Abreviaturas
    iniciais (Av., R., Rod., Pça., Al., Tv., Est.) viram a palavra inteira.
    """
    t = unicodedata.normalize("NFKD", str(texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.split(",")[0]
    t = re.split(r"\bn[o°º]?\.?\s*\d|\bn[°º]", t)[0]
    t = re.sub(r"[.\-]", " ", t)
    palavras = [w for w in t.split() if not w.isdigit()]
    if palavras and palavras[0] in _ABREV_VIA:
        palavras[0] = _ABREV_VIA[palavras[0]]
    return " ".join(palavras)


def sentido_centro(sentido):
    """'afasta' (Centro/Bairro), 'aproxima' (Bairro/Centro) ou None (par de bairros)."""
    n = norm_sentido(sentido)
    if n == "centro-bairro":
        return "afasta"
    if n == "bairro-centro":
        return "aproxima"
    return None


def agrega_contagens_auto(volumes, postos, hora, excluir=(), min_dias=MIN_DIAS_AUTO):
    """Contagem de autos de uma hora por endereco (funcao pura; ver --contagens-auto).

    Args:
        volumes: iteravel de dicts com as colunas de ``volumes_horarios.csv``.
        postos: dict ``posto_id -> dict`` com as colunas de ``postos.csv``
            (``id_endereco``, ``sentido``, ``lat``, ``lon``).
        hora: hora cheia (7 = 07:00-07:59).
        excluir: datas (``datetime.date``) excluidas.
        min_dias: minimo de dias validos por posto.

    Regras: so terca a quinta; hora com ``n_faixas_vistas`` menor que o maximo do
    posto no periodo (radar parcial) nao conta; volume do posto = mediana de
    ``volume_auto`` nos dias validos (>= ``min_dias``, senao o posto sai).
    Endereco com 2+ postos validos: soma das medianas, ``sentido`` vazio. Endereco
    com um posto: ``afasta``/``aproxima`` se Centro/Bairro ou Bairro/Centro; demais
    sentidos unicos saem.

    Returns:
        tuple: ``(linhas, rel)``; ``linhas`` = lista de ``(posto, x, y, volume,
        sentido)``; ``rel`` = contadores e listas de exclusoes.
    """
    excluir = set(excluir)
    max_faixas = defaultdict(int)
    registros = defaultdict(dict)  # posto -> data -> (volume_auto, n_faixas) na hora
    for r in volumes:
        p = r["posto"]
        nf = int(r["n_faixas_vistas"])
        if nf > max_faixas[p]:
            max_faixas[p] = nf
        if int(r["hora"]) != hora:
            continue
        registros[p][r["data"]] = (float(r["volume_auto"]), nf)
    rel = {"postos_com_dado": len(registros), "sem_dias_minimos": [],
           "dias_parciais_descartados": 0, "sentido_unico_excluido": [],
           "sem_cadastro": [], "enderecos_dois_sentidos": 0, "enderecos_afasta": 0,
           "enderecos_aproxima": 0}
    medianas = {}
    for p, dias in registros.items():
        vals = []
        for data, (v, nf) in dias.items():
            d = dt.date.fromisoformat(data)
            if d.weekday() not in (1, 2, 3) or d in excluir:
                continue
            if nf < max_faixas[p]:
                rel["dias_parciais_descartados"] += 1
                continue
            vals.append(v)
        if len(vals) < min_dias:
            rel["sem_dias_minimos"].append((p, len(vals)))
            continue
        medianas[p] = statistics.median(vals)
    por_end = defaultdict(list)
    for p, m in medianas.items():
        c = postos.get(p)
        if not c or not c.get("lat") or not c.get("lon"):
            rel["sem_cadastro"].append(p)
            continue
        por_end[c["id_endereco"]].append(p)
    linhas = []
    for end in sorted(por_end, key=lambda e: str(e).zfill(12)):
        ps = sorted(por_end[end])
        lats = [float(postos[p]["lat"]) for p in ps]
        lons = [float(postos[p]["lon"]) for p in ps]
        x, y = sum(lons) / len(lons), sum(lats) / len(lats)
        if len(ps) >= 2:
            rel["enderecos_dois_sentidos"] += 1
            linhas.append((str(end), x, y, sum(medianas[p] for p in ps), "",
                           normaliza_via(postos[ps[0]].get("endereco"))))
            continue
        p = ps[0]
        s = sentido_centro(postos[p]["sentido"])
        if s is None:
            rel["sentido_unico_excluido"].append((p, postos[p]["sentido"]))
            continue
        rel["enderecos_" + s] += 1
        linhas.append((p, x, y, medianas[p], s, normaliza_via(postos[p].get("endereco"))))
    return linhas, rel


def contagens_auto(saida, excluir):
    """Gera contagens_auto_h{7,17}.csv e relatorio_contagens_auto.md em ``saida``."""
    with open(saida / "postos.csv", encoding="utf-8") as f:
        postos = {r["posto_id"]: r for r in csv.DictReader(f)}
    with open(saida / "volumes_horarios.csv", encoding="utf-8") as f:
        volumes = list(csv.DictReader(f))
    excl = {QUINTA_SANTA} | set(excluir)
    r = ["# Relatorio - contagens de autos por hora-pico", "",
         "Fonte: `volumes_horarios.csv` + `postos.csv` (radares BHTrans, abril/2023). "
         "Volume = mediana de `volume_auto` na hora sobre tercas, quartas e quintas, "
         f"excluindo {', '.join(sorted(d.isoformat() for d in excl))} e horas com "
         "`n_faixas_vistas` menor que o maximo do posto no periodo (radar parcial); "
         f"minimo de {MIN_DIAS_AUTO} dias validos por posto.", ""]
    for h in HORAS_AUTO:
        linhas, rel = agrega_contagens_auto(volumes, postos, h, excl)
        with open(saida / f"contagens_auto_h{h}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["posto", "x", "y", "volume", "sentido", "via"])
            for p, x, y, v, s, via in linhas:
                w.writerow([p, f"{x:.6f}", f"{y:.6f}", f"{v:g}", s, via])
        r += [f"## Hora {h}h ({h:02d}:00-{h:02d}:59)", "",
              f"- Postos (id_endereco, sentido) com dado na hora: {rel['postos_com_dado']}",
              f"- Horas parciais descartadas (radar com menos faixas que o maximo): "
              f"{rel['dias_parciais_descartados']}",
              f"- Postos fora por < {MIN_DIAS_AUTO} dias validos: {len(rel['sem_dias_minimos'])}"
              + "".join(f"\n  - {p}: {n} dias" for p, n in rel["sem_dias_minimos"]),
              f"- Postos sem cadastro/coordenada: {len(rel['sem_cadastro'])}",
              f"- Linhas no CSV: {len(linhas)} (enderecos com dois sentidos somados: "
              f"{rel['enderecos_dois_sentidos']}; so Centro/Bairro `afasta`: "
              f"{rel['enderecos_afasta']}; so Bairro/Centro `aproxima`: "
              f"{rel['enderecos_aproxima']})",
              f"- Excluidos por sentido unico que nao e Centro/Bairro nem Bairro/Centro: "
              f"{len(rel['sentido_unico_excluido'])}"
              + "".join(f"\n  - {p} ({s})" for p, s in rel["sentido_unico_excluido"]), ""]
        print(f"h{h}: linhas={len(linhas)} dois_sentidos={rel['enderecos_dois_sentidos']} "
              f"afasta={rel['enderecos_afasta']} aproxima={rel['enderecos_aproxima']} "
              f"sem_dias={len(rel['sem_dias_minimos'])} "
              f"sentido_unico_excluido={len(rel['sentido_unico_excluido'])}", flush=True)
    (saida / "relatorio_contagens_auto.md").write_text("\n".join(r) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zip", default=None)
    ap.add_argument("--contagens-auto", action="store_true",
                    help="gera contagens_auto_h7/h17.csv a partir dos CSVs ja agregados em "
                         "--saida-dir (nao usa --zip)")
    ap.add_argument("--saida-dir", required=True)
    ap.add_argument("--excluir-datas", default="",
                    help="datas AAAA-MM-DD separadas por virgula, excluidas da analise")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    saida = Path(a.saida_dir)
    saida.mkdir(parents=True, exist_ok=True)
    excluir = {dt.date.fromisoformat(s) for s in a.excluir_datas.split(",") if s.strip()}
    if a.contagens_auto:
        contagens_auto(saida, excluir)
        return
    if not a.zip:
        ap.error("--zip e obrigatorio fora do modo --contagens-auto")
    t0 = time.time()
    with zipfile.ZipFile(a.zip) as z:
        nomes = sorted(n for n in z.namelist() if n.lower().endswith(".json"))
    print(f"{len(nomes)} arquivos", flush=True)
    vol, faixas, meta, cls, sent, tot = agrega(a.zip, nomes, a.workers)
    postos, anomalias = escreve_csvs(saida, vol, faixas, meta)
    t_agrega = time.time() - t0

    datas_dado = {dt.date.fromisoformat(k[2]) for k in vol}
    # Dias com dado e horas sem registro por posto (dentro do periodo observado).
    horas_posto = defaultdict(set)
    dias_posto = defaultdict(set)
    for (idend, s, d, h) in vol:
        pid = f"{idend}_{s}"
        horas_posto[pid].add((d, h))
        dias_posto[pid].add(d)
    todas_datas = sorted(d.isoformat() for d in datas_dado)
    n_horas_esperadas = 24 * len(todas_datas)

    r = ["# Relatorio - contagens BHTrans", "",
         f"- Arquivo: `{Path(a.zip).name}` ({len(nomes)} membros)",
         f"- Eventos lidos: {tot['n']:,}",
         f"- Eventos sem DATA HORA ou ID DE ENDERECO (descartados): {tot['sem_chave']}",
         f"- Eventos cuja DATA HORA nao bate com a data do nome do arquivo: {tot['fora_data']:,} "
         "(a data usada e a de DATA HORA)",
         f"- Postos (ID DE ENDERECO, SENTIDO): {len(postos)}",
         f"- Eventos com coordenada invalida/fora de BH: {tot['invalidas']:,}",
         f"- Intervalo de datas com dado: {todas_datas[0]} a {todas_datas[-1]} "
         f"({len(todas_datas)} dias)",
         "", "## Valores distintos de CLASSIFICACAO (texto bruto: eventos)", ""]
    r += [f"- {k}: {n:,}" for k, n in cls.most_common()]
    r += ["", "## Valores distintos de SENTIDO (texto bruto: eventos)", ""]
    r += [f"- {k}: {n:,}" for k, n in sent.most_common()]
    r += ["", "## Postos com coordenadas divergentes (> 50 m da mediana)", ""]
    r += ([f"- {p}: {d:.0f} m, {n} coordenadas distintas" for p, d, n in anomalias]
          or ["- nenhum"])
    r += ["", "## Cobertura por posto", "",
          f"Horas esperadas no periodo: {n_horas_esperadas} ({len(todas_datas)} dias x 24). "
          "Hora sem registro = nenhum evento naquele posto naquela hora (equipamento parado "
          "ou via sem fluxo).", "",
          "| posto | dias com dado | horas sem registro |", "|---|---|---|"]
    for p in sorted(postos):
        r.append(f"| {p} | {len(dias_posto[p])} | {n_horas_esperadas - len(horas_posto[p])} |")
    linhas, pico_m, pico_t, saidas = analise(saida, datas_dado, excluir)
    r += linhas
    t_total = time.time() - t0
    r += ["", "## Tempo de processamento", "",
          f"- Leitura e agregacao: {t_agrega:.0f} s; total: {t_total:.0f} s "
          f"({a.workers} processos)"]
    (saida / "relatorio.md").write_text("\n".join(r) + "\n", encoding="utf-8")
    print(f"postos={len(postos)} pico_manha={pico_m} pico_tarde={pico_t} "
          f"csv_manha={len(saidas['manha'])} csv_tarde={len(saidas['tarde'])} "
          f"tempo={t_total:.0f}s", flush=True)


if __name__ == "__main__":
    main()
