#!/usr/bin/env python3
"""Matriz OD de autos da hora-pico da RMBH (OD 2019 x fracao auto da OD 2012).

Issue #12, passo 17. Os dados ficam fora do repo (--base, padrao
/home/diego/dados-bhtrans). Fonte: https://www.agenciarmbh.mg.gov.br/pesquisa-od/

Metodo:
  1. AH (OD 2012) -> UE (OD 2019): pointOnSurface de cada setor censitario 2010
     (malha IBGE) dentro das UEs; peso = POP2010 (setores_unidades.xlsx). A AH vai
     para a UE com maior populacao.
  2. Fracao auto por UE de origem e hora de inicio, pela OD 2012:
     sum(fator, modos 3/17/18) / sum(fator, todos os modos exceto 1 'A pe').
     Fallback (amostra < 30 viagens nao a pe): UE no dia util todo -> municipio
     de origem no dia -> RMBH no dia.
  3. Autos(o, d, h) = sum(vol_universo OD 2019, dia util, nov/2019, hora_inicio=h)
     x fracao(ue_or, h).

Uso: python3 -I prepara_od_rmbh.py [--base DIR] [--hora 7 17 ...]
Requer GDAL/OGR (osgeo), pandas, openpyxl.
"""
import argparse
import os
import sys
import unicodedata

import pandas as pd
from osgeo import ogr, osr

ogr.UseExceptions()

MODOS_AUTO = (3, 17, 18)
MODO_A_PE = 1
MIN_AMOSTRA = 30
HORAS_PADRAO = (7, 17, 8, 18)
# rel.txt secao 3: nov/2019 dias 1-20 = 2 feriados, 2 sabados, 3 domingos e 13 dias uteis.
# Conferido nos dados: soma do vol_universo de 'Dia util' / 13 = 6,46 M viagens/dia
# = 1,66 viagens/hab (3,9 M adultos), proximo do indice 1,63 do relatorio.
DIAS_UTEIS = 13


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return s.upper().strip()


def ler_ues(shp):
    ds = ogr.Open(shp)
    lyr = ds.GetLayer(0)
    linhas, geoms = [], {}
    for f in lyr:
        g = f.GetGeometryRef().Clone()
        p = g.PointOnSurface()
        uid = int(f["id"])
        geoms[uid] = g
        linhas.append(dict(id=uid, munic_ibge=f["munic_ibge"], munic_nome=f["munic_nome"],
                           populacao=f["populacao"], px=p.GetX(), py=p.GetY()))
    return pd.DataFrame(linhas), geoms


def setores_para_ue(base, ues_geoms, log):
    """Setor 2010 -> UE (pointOnSurface do setor dentro da UE)."""
    x = pd.read_excel(os.path.join(base, "setores_unidades.xlsx"), sheet_name="Export_Output",
                      dtype={"CD_GEOCODI": str})
    x = x[["CD_GEOCODI", "AH2011", "POP2010", "Nome_Mun"]].dropna(subset=["CD_GEOCODI"])
    x["POP2010"] = x["POP2010"].fillna(0)
    alvo = set(x.CD_GEOCODI)
    ds = ogr.Open(os.path.join(base, "ibge", "31SEE250GC_SIR.shp"))
    lyr = ds.GetLayer(0)
    pts = {}
    for f in lyr:
        c = f["CD_GEOCODI"]
        if c in alvo:
            g = f.GetGeometryRef()
            if g is not None and not g.IsEmpty():
                p = g.PointOnSurface()
                pts[c] = (p.GetX(), p.GetY())
    log.append(f"setores na planilha: {len(x)}; com geometria na malha IBGE: {len(pts)}")
    # indice espacial simples por bbox
    bbs = {u: g.GetEnvelope() for u, g in ues_geoms.items()}
    ue_de = {}
    for c, (px, py) in pts.items():
        pt = ogr.Geometry(ogr.wkbPoint)
        pt.AddPoint_2D(px, py)
        for u, (x0, x1, y0, y1) in bbs.items():
            if x0 <= px <= x1 and y0 <= py <= y1 and ues_geoms[u].Contains(pt):
                ue_de[c] = u
                break
    x["ue"] = x.CD_GEOCODI.map(ue_de)
    x["tem_geom"] = x.CD_GEOCODI.isin(pts)
    return x


def ah_para_ue(x):
    """Cada AH vai para a UE com maior populacao. Retorna (mapa, tabela_diag)."""
    linhas = []
    for ah, g in x.groupby("AH2011"):
        pop_tot = g.POP2010.sum()
        peso = g.POP2010 if pop_tot > 0 else pd.Series(1.0, index=g.index)
        tot = peso.sum()
        com_ue = g[g.ue.notna()]
        if com_ue.empty:
            linhas.append(dict(ah=int(ah), ue=None, pop=pop_tot, pct_fora=100.0, n_ues=0))
            continue
        por_ue = peso[com_ue.index].groupby(com_ue.ue).sum().sort_values(ascending=False)
        linhas.append(dict(ah=int(ah), ue=int(por_ue.index[0]), pop=pop_tot,
                           pct_fora=100.0 * (1 - por_ue.iloc[0] / tot), n_ues=len(por_ue)))
    return pd.DataFrame(linhas)


def ler_od2012(base):
    d = pd.read_csv(os.path.join(base, "od2012", "csv", "dbo_TB_VIAGENS_INTERNAS_RMBH.csv"),
                    usecols=["AH origem", "Hora início", "Modo principal", "Fator expansão",
                             "Município origem"])
    d = d.rename(columns={"AH origem": "ah", "Hora início": "hora_txt", "Modo principal": "modo",
                          "Fator expansão": "fator", "Município origem": "munic"})
    d["hora"] = d.hora_txt.str.extract(r"(\d{1,2}):\d{2}:\d{2}$")[0].astype(int)
    d["auto"] = d.modo.isin(MODOS_AUTO)
    d["nao_pe"] = d.modo != MODO_A_PE
    return d


def calcula_fracoes(d, ues):
    """Fracao auto por (ue, hora) com fallback. Retorna DataFrame longo."""
    d = d[d.nao_pe].copy()
    d["fa"] = d.fator.where(d.auto, 0.0)

    def agrega(chaves):
        g = d.groupby(chaves).agg(n=("fator", "size"), fa=("fa", "sum"), ft=("fator", "sum"))
        g["share"] = g.fa / g.ft
        return g

    g_h = agrega(["ue", "hora"])
    g_d = agrega(["ue"])
    # municipio de origem da propria viagem (2012) para o nivel 'municipio'
    d["munic_ue"] = d.munic.map(norm)
    g_m = agrega(["munic_ue"])
    tot = d.fa.sum() / d.fator.sum()
    linhas = []
    for r in ues.itertuples():
        u, mun = int(r.id), norm(r.munic_nome)
        for h in range(24):
            if (u, h) in g_h.index and g_h.loc[(u, h), "n"] >= MIN_AMOSTRA:
                row, origem = g_h.loc[(u, h)], "hora"
            elif u in g_d.index and g_d.loc[u, "n"] >= MIN_AMOSTRA:
                row, origem = g_d.loc[u], "ue_dia"
            elif mun in g_m.index and g_m.loc[mun, "n"] >= MIN_AMOSTRA:
                row, origem = g_m.loc[mun], "municipio"
            else:
                row, origem = None, "rmbh"
            if row is None:
                linhas.append(dict(ue=u, hora=h, share=tot, origem="rmbh", n_amostra=0))
            else:
                linhas.append(dict(ue=u, hora=h, share=row.share, origem=origem,
                                   n_amostra=int(row.n)))
    return pd.DataFrame(linhas), tot


def le_od2019(base, log, dias):
    cam = os.path.join(base, "od2019", "matriz_od_completa.txt")
    partes, lidas, mantidas = [], 0, 0
    for c in pd.read_csv(cam, sep=";", chunksize=1_000_000,
                         usecols=["ue_or", "ue_ds", "hora_inicio", "vol_universo", "tipo_dia",
                                  "periodo"]):
        lidas += len(c)
        c = c[(c.tipo_dia == "Dia util") & (c.periodo == "novembro 2019")]
        mantidas += len(c)
        partes.append(c.groupby(["ue_or", "ue_ds", "hora_inicio"], as_index=False).vol_universo.sum())
    m = pd.concat(partes).groupby(["ue_or", "ue_ds", "hora_inicio"], as_index=False).vol_universo.sum()
    m["hora_inicio"] = m.hora_inicio.astype(int)
    m["vol_universo"] = m.vol_universo / dias
    log.append(f"vol_universo dividido por {dias} dias uteis (a coluna e a soma do periodo; "
               f"total/dia util = {m.vol_universo.sum():,.0f} viagens)")
    log.append(f"OD 2019: {lidas} linhas lidas; {mantidas} em dia util/nov 2019; "
               f"{len(m)} celulas (o,d,h)")
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--base", default="/home/diego/dados-bhtrans")
    ap.add_argument("--dias-uteis", type=int, default=DIAS_UTEIS,
                    help="dias uteis do periodo nov/2019 (1-20): o vol_universo e a SOMA do periodo")
    ap.add_argument("--hora", type=int, nargs="+", default=list(HORAS_PADRAO),
                    help="horas cheias de inicio (hora_inicio) a exportar")
    a = ap.parse_args()
    base = a.base
    out = os.path.join(base, "od_auto")
    os.makedirs(out, exist_ok=True)
    log = []

    ues, geoms = ler_ues(os.path.join(base, "od2019", "shp_rmbh_v3.shp"))
    x = setores_para_ue(base, geoms, log)
    ahs = ah_para_ue(x)
    mapa = ahs.dropna(subset=["ue"]).set_index("ah").ue.astype(int)
    # populacao dos setores por UE (diagnostico)
    pop_setor_ue = x.dropna(subset=["ue"]).groupby("ue").POP2010.sum()
    ues["pop_setores2010"] = ues.id.map(pop_setor_ue).fillna(0)

    # zonas_ue.gpkg (poligonos + pontos)
    gp = os.path.join(out, "zonas_ue.gpkg")
    if os.path.exists(gp):
        os.remove(gp)
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(gp)
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    for nome, tipo in (("zonas_ue", ogr.wkbPolygon), ("pontos_ue", ogr.wkbPoint)):
        lyr = ds.CreateLayer(nome, srs, tipo)
        for fn, ft in (("id", ogr.OFTInteger), ("munic_ibge", ogr.OFTString),
                       ("munic_nome", ogr.OFTString), ("populacao", ogr.OFTReal),
                       ("pop_setores2010", ogr.OFTReal), ("px", ogr.OFTReal),
                       ("py", ogr.OFTReal)):
            lyr.CreateField(ogr.FieldDefn(fn, ft))
        for r in ues.itertuples():
            f = ogr.Feature(lyr.GetLayerDefn())
            for fn in ("id", "munic_ibge", "munic_nome", "populacao", "pop_setores2010", "px", "py"):
                v = getattr(r, fn)
                f[fn] = int(v) if fn == "id" else (float(v) if fn not in ("munic_ibge", "munic_nome") else str(v))
            if nome == "zonas_ue":
                f.SetGeometry(geoms[int(r.id)])
            else:
                p = ogr.Geometry(ogr.wkbPoint)
                p.AddPoint_2D(r.px, r.py)
                f.SetGeometry(p)
            lyr.CreateFeature(f)
    ds = None

    # fracao auto
    d = ler_od2012(base)
    d["ue"] = d.ah.map(mapa)
    n_total, f_total = len(d), d.fator.sum()
    sem_ue = d[d.ue.isna()]
    d_ue = d[d.ue.notna()].copy()
    d_ue["ue"] = d_ue.ue.astype(int)
    fr, share_rmbh = calcula_fracoes(d_ue, ues)
    fr.to_csv(os.path.join(out, "fracoes_auto.csv"), index=False, float_format="%.5f")

    # OD 2019
    m = le_od2019(base, log, a.dias_uteis)
    m = m.merge(fr[["ue", "hora", "share"]], left_on=["ue_or", "hora_inicio"],
                right_on=["ue", "hora"], how="left")
    sem_frac = m.share.isna().sum()
    m["share"] = m.share.fillna(share_rmbh)
    m["autos"] = m.vol_universo * m.share
    m["intra"] = m.ue_or == m.ue_ds
    porhora = m.groupby("hora_inicio").agg(viagens=("vol_universo", "sum"), autos=("autos", "sum"))
    intra_h = m[m.intra].groupby("hora_inicio").autos.sum()
    porhora["autos_intrazonais"] = intra_h.reindex(porhora.index).fillna(0)
    porhora["share_medio"] = porhora.autos / porhora.viagens

    for h in a.hora:
        s = m[m.hora_inicio == h]
        inter = s[~s.intra].groupby(["ue_or", "ue_ds"], as_index=False).autos.sum()
        inter.columns = ["origem", "destino", "autos"]
        inter.round({"autos": 2}).to_csv(os.path.join(out, f"od_auto_hora{h}.csv"), index=False)
        intra = s[s.intra].groupby("ue_or", as_index=False).autos.sum()
        intra.columns = ["zona", "autos_intrazonais"]
        intra.round({"autos_intrazonais": 2}).to_csv(
            os.path.join(out, f"od_auto_intra_hora{h}.csv"), index=False)

    total_auto_dia = m.autos.sum()
    auto12 = d[d.modo.isin((3,))].fator.sum()
    taxi12 = d[d.modo.isin((17, 18))].fator.sum()
    carona12 = d[d.modo == 2].fator.sum()
    origem_cnt = fr.origem.value_counts()
    origem_h = {h: fr[fr.hora == h].origem.value_counts().to_dict() for h in a.hora}

    # relatorio
    L = []
    P = L.append
    P("# OD de autos da hora-pico da RMBH (passo 17, issue #12)\n")
    P("Gerado por `scripts/prepara_od_rmbh.py`. Fonte: https://www.agenciarmbh.mg.gov.br/pesquisa-od/ "
      "(OD 2019 por telefonia, OD 2012 domiciliar, zoneamento 2019, malha de setores IBGE 2010).\n")
    P("## O que a matriz OD 2019 representa (relatorio de metodologia, `rel.txt`)\n")
    P("- Dados de telefonia movel (Telefonica), **todos os modos, pessoas**; modo nao e inferido "
      "(secao 2.8: 'nao e possivel realizar inferencia [de modo] utilizando-se somente o dado de telefonia').")
    P("- `hora_inicio`/`hora_fim`: 'faixa horaria de inicio da viagem, faixas horarias de 1 hora' "
      "(tabela 1) -> `hora_inicio=7` e a hora cheia 07:00-07:59.")
    P("- `vol_universo`: 'volume de viagens expandida'. **Armadilha**: nos dados o `vol_universo` de "
      "'Dia util' nov/2019 soma 84,0 M, ou seja, e o total dos 13 dias uteis do periodo (1-20/nov, "
      "secao 3), nao a media diaria; 84,0/13 = 6,46 M viagens/dia = 1,66 viagens/hab (3,9 M adultos), "
      "coerente com o indice 1,63 do relatorio. Domingo/sabado/feriado tambem batem com 3/2/2 dias. "
      "O script divide por 13 (`--dias-uteis`). A populacao considerada e **so adultos (>= 18 anos)** "
      "com deslocamentos > 500 m (secao 7.3). Os resultados sao extrapolados para a populacao "
      "(expansao por residencia noturna 22-06 h x populacao do Censo 2010 por zona, secao 2.7).")
    P("- Arredondamento: celulas com volume < 10 -> <5 viram 0 (excluidas) e >=5 viram 10; o "
      "relatorio estima reducao de **9,04%** do total de viagens medidas (secao 2.7).")
    P("- **Viagens curtas**: 'a cobertura de telefonia tem uma variabilidade a partir de um raio minimo "
      "de 500 metros, portanto a metodologia nao informa viagens com distancia inferior a esse raio' "
      "(secao 2.8). Por isso a caminhada curta nao e bem captada e a fracao auto exclui 'A pe' do "
      "denominador. Observacao: o mesmo relatorio registra 'alto volume de viagens curtas' (permanencia "
      "minima de 15 min) -- a cobertura de curtas e incerta nos dois sentidos.")
    P("- Motivo so casa/trabalho-estudo/outros; sem velocidade; indice de mobilidade nov/2019 = 1,63 "
      "viagens/habitante/dia util (secao 7.3).")
    P("- Zonas = 393 UEs; intrazonais existem na matriz mas a alocacao as ignora (exportadas a parte).\n")
    P("## Metodo\n")
    P("1. AH (OD 2012) -> UE: `pointOnSurface` de cada setor 2010 (malha IBGE `31SEE250GC_SIR`, MG) "
      "testado nas UEs 2019 (WGS84; SIRGAS 2000 tratado como equivalente); peso = POP2010 da planilha "
      "`setores_unidades.xlsx` (aba Export_Output, campo AH2011). Cada AH vai para a UE com a maior "
      "populacao.")
    P(f"2. Fracao auto = soma(fator, modos {MODOS_AUTO}: auto dirigindo + taxi) / soma(fator, todos os "
      f"modos exceto 1 'A pe'), por UE de origem e hora de inicio (OD 2012, hora = HH de 'Hora inicio'). "
      f"Fallback quando < {MIN_AMOSTRA} viagens nao a pe (amostra, sem expansao): UE no dia util todo "
      "(`ue_dia`) -> municipio no dia (`municipio`) -> RMBH no dia (`rmbh`). Coluna `origem` em "
      "`fracoes_auto.csv`. 'Automovel carona' fica fora do numerador (conta como ocupante, nao veiculo "
      "- o dado so da pessoas); entra no denominador.")
    P("3. Autos(o,d,h) = soma(vol_universo, dia util, novembro 2019, hora_inicio=h) x fracao(ue_or, h).\n")
    P("## Resultados\n")
    P("Log do processamento:\n")
    for l in log:
        P(f"- {l}")
    P("")
    P("### Totais por hora de inicio (dia util, nov/2019)\n")
    P("| hora | viagens (todos modos) | autos estimados | intrazonais (autos) | fracao media |")
    P("|---|---|---|---|---|")
    for h, r in porhora.iterrows():
        mk = " **(exportada)**" if h in a.hora else ""
        P(f"| {h}{mk} | {r.viagens:,.0f} | {r.autos:,.0f} | {r.autos_intrazonais:,.0f} | {r.share_medio:.3f} |")
    P("")
    P(f"Fracao RMBH no dia (OD 2012, sem 'A pe'): {share_rmbh:.3f}.\n")
    P("### Sanidade: total diario\n")
    P(f"- Autos/dia estimados (OD 2019 x fracao 2012, todas as horas, inclui intrazonais): "
      f"**{total_auto_dia:,.0f}**")
    P(f"- OD 2012 expandida: 'Automovel dirigindo' (modo 3) = {auto12:,.0f}; taxi (17+18) = {taxi12:,.0f}; "
      f"soma = {auto12 + taxi12:,.0f} (carona, nao somada: {carona12:,.0f}).")
    P(f"- Razao 2019/2012 = {total_auto_dia / (auto12 + taxi12):.2f}. "
      "Leitura: so comparavel em ordem de grandeza; 2019 cobre apenas adultos > 500 m e perde ~9% por "
      "arredondamento <10; 2012 inclui todas as idades e viagens curtas; crescimento da frota 2012-2019 "
      "e a premissa de fracao 2012 constante tambem pesam.\n")
    P("### Diagnostico da ligacao AH -> UE\n")
    n_ah = len(ahs)
    sem = ahs[ahs.ue.isna()]
    div = ahs[(ahs.n_ues > 1)]
    P(f"- AHs na planilha: {n_ah}; sem UE (setores fora do zoneamento ou sem geometria): {len(sem)}"
      + (f" (AHs {', '.join(str(int(v)) for v in sem.ah.head(40))}{'...' if len(sem) > 40 else ''})" if len(sem) else "") + ".")
    P(f"- Setores sem geometria na malha IBGE: {(~x.tem_geom).sum()} de {len(x)}; setores com geometria "
      f"mas fora de qualquer UE: {(x.tem_geom & x.ue.isna()).sum()}.")
    P(f"- AHs divididas entre mais de uma UE: {len(div)}. % da populacao fora da UE escolhida: "
      f"media ponderada {(div.pct_fora * div['pop']).sum() / max(div['pop'].sum(), 1):.1f}%; "
      f"maximo {div.pct_fora.max() if len(div) else 0:.1f}%; AHs com > 25% fora: {(div.pct_fora > 25).sum()}; "
      f"> 50%: {(div.pct_fora > 50).sum()}.")
    pop_tot = x.POP2010.sum()
    pop_ue = x[x.ue.notna()].POP2010.sum()
    P(f"- Populacao 2010 dos setores da planilha: {pop_tot:,.0f}; dentro de alguma UE: {pop_ue:,.0f} "
      f"({100 * pop_ue / pop_tot:.1f}%).")
    P(f"- Viagens 2012 (amostra / expandidas) sem UE na origem: {len(sem_ue)} de {n_total} / "
      f"{sem_ue.fator.sum():,.0f} de {f_total:,.0f} ({100 * sem_ue.fator.sum() / f_total:.1f}% expandidas); "
      f"excluidas do calculo das fracoes.")
    ahs.to_csv(os.path.join(out, "ah_para_ue.csv"), index=False, float_format="%.3f")
    sem_obs = ues[~ues.id.isin(d_ue.ue.unique())]
    P(f"- UEs 2019 sem nenhuma viagem 2012 de origem mapeada: {len(sem_obs)} de {len(ues)}.\n")
    P("### Origem das fracoes (UE x hora, 393 x 24 = 9432)\n")
    P("| origem | n |\n|---|---|")
    for k in ("hora", "ue_dia", "municipio", "rmbh"):
        P(f"| {k} | {origem_cnt.get(k, 0)} |")
    P("")
    P("Por hora exportada (UEs por origem da fracao): "
      + "; ".join(f"h{h}: {origem_h[h]}" for h in a.hora) + ".\n")
    P(f"Celulas (o,h) da OD 2019 sem fracao propria (usou fracao RMBH): {sem_frac}.\n")
    P("### Arquivos\n")
    for h in a.hora:
        s = m[m.hora_inicio == h]
        P(f"- `od_auto_hora{h}.csv` (origem,destino,autos; interzonal): {(~s.intra).sum()} pares, "
          f"{s[~s.intra].autos.sum():,.0f} autos; `od_auto_intra_hora{h}.csv`: "
          f"{s[s.intra].autos.sum():,.0f} autos intrazonais.")
    P("- `zonas_ue.gpkg` (camadas `zonas_ue` poligonos e `pontos_ue` pointOnSurface; campos id, "
      "munic, populacao, pop_setores2010, px, py), `fracoes_auto.csv`, `ah_para_ue.csv`.\n")
    P("## Decisoes e limitacoes\n")
    P("- Pico da OD de pessoas nao e pico de autos: as horas devem vir do agregado dos radares "
      "(`agregado/relatorio.md`); o script aceita `--hora`.")
    P("- A OD 2019 por telefonia mistura modos e nao capta viagens < ~500 m; a fracao 2012 e um "
      "proxy aplicado a viagens de 2019 (motorizacao cresceu entre 2012 e 2019; fracao provavelmente subestimada).")
    P("- Fracao por UE de origem apenas (nao varia com destino/motivo/renda). A OD 2012 e domiciliar "
      "com amostra por AH; a fracao horaria por UE tem ruido (limite de 30 viagens).")
    P("- UE 2019 foi montada de AH 2012 via setores 2010: AH grande dividida entre UEs vai inteira a uma UE.")
    P("- Autos = viagens-veiculo estimadas com ocupacao 1 (modo 3 + taxi); carona nao entra. Sem fator "
      "de ocupacao nem veiculos de carga/moto.")
    P("- Valores de OD 2019 < 10 foram arredondados/zerados na fonte; matriz subestima ~9% o total.")
    P("- Viagens fora das 393 UEs (resto do estado) nao existem na matriz.")
    with open(os.path.join(out, "relatorio.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
