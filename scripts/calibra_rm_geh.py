#!/usr/bin/env python3
# coding=utf-8
"""Calibração GEH urbana da RMBH (passo 17 da issue #12).

Aloca a matriz OD de autos de uma hora-pico (``prepara_od_rmbh.py``) sobre a malha OSM da
RMBH (GISBR, mesmo caminho de ``bench_rm_osm.py``) e compara o volume modelado com as
contagens dos radares da BHTrans (``prepara_contagens_bhtrans.py --contagens-auto``).

Etapas: malha OSM -> ``build_network`` -> conectores das UEs (``anchor_centroids``) ->
casamento posto -> arco (raio de busca, ``calibration.selecionar_no_posto``) -> contração
de nós de grau 2 protegendo os arcos dos postos -> BFW (motor SciPy do AoN) -> GEH bruto
(fator 1) -> fator global ``k = Σ(m·c)/Σ(m²)`` (mínimos quadrados) -> matriz escalada ->
nova alocação -> GEH calibrado.

Postos com ``sentido`` vazio comparam com a soma fw+bw do link (``volume_no_posto``);
``afasta``/``aproxima`` comparam com o(s) arco(s) mais próximo(s) do posto, de qualquer link
no raio, que se afastam/aproximam de ``--ponto-centro``.

Uso (da raiz do repo; precisa de QGIS e GISBR)::

    QT_QPA_PLATFORM=offscreen python3 scripts/calibra_rm_geh.py \\
        --contagens ~/dados-bhtrans/agregado/contagens_auto_h7.csv \\
        --zonas ~/dados-bhtrans/od_auto/zonas_ue.gpkg|pontos_ue \\
        --od ~/dados-bhtrans/od_auto/od_auto_hora7.csv --rotulo h7 --saida-dir saida/
"""

import argparse
import csv
import datetime
import difflib
import gc
import math
import os
import platform
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)
sys.path.insert(0, AQUI)

from bench_rm_osm import (  # noqa: E402
    BBOX_RECORTES, CLASSES_PROIBIDAS_PADRAO, GISBR_PADRAO, MAX_DIST_PAINEL_M,
    _memoria_gb, _modelo_cpu, _status_kb, _versao_gisbr)
from desire_lines.traffic import calibration  # noqa: E402
from prepara_contagens_bhtrans import normaliza_via  # noqa: E402

CENTRO_PADRAO = '-43.9386,-19.9191'  # Praça Sete, Belo Horizonte
RAIO_POSTO_PADRAO_M = 50.0
CACHE_PADRAO = '/tmp/claude-1000/s/198017692571/scratchpad/cache_rm'


# ---------------------------------------------------------------------------
# Funções puras (testadas em test/test_calibra_rm_geh.py)
# ---------------------------------------------------------------------------

def distancia_ponto_polilinha(pt, pontos):
    """Menor distância (mesma unidade das coordenadas) de ``pt`` à polilinha ``pontos``."""
    px, py = pt
    if not pontos:
        return math.inf
    if len(pontos) == 1:
        return math.hypot(px - pontos[0][0], py - pontos[0][1])
    melhor = math.inf
    for (x0, y0), (x1, y1) in zip(pontos[:-1], pontos[1:]):
        dx, dy = x1 - x0, y1 - y0
        den = dx * dx + dy * dy
        t = 0.0 if den == 0.0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / den))
        d = math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))
        if d < melhor:
            melhor = d
    return melhor


def indices_no_sentido(extremos, centro, modo):
    """Índices dos arcos que se afastam (``'afasta'``) ou se aproximam (``'aproxima'``) do centro.

    Args:
        extremos: sequência de ``((x0, y0), (x1, y1))`` — início e fim de cada arco.
        centro: ``(x, y)`` do centro, no mesmo CRS métrico dos arcos.
        modo: ``'afasta'`` (fim mais longe do centro que o início) ou ``'aproxima'``
            (fim mais perto). Arco com distâncias iguais não entra em nenhum dos dois.

    Returns:
        list[int]: índices (na ordem de entrada) dos arcos que atendem ao modo.
    """
    if modo not in ('afasta', 'aproxima'):
        raise ValueError(f"modo inválido: {modo!r} (use 'afasta' ou 'aproxima')")
    cx, cy = centro
    saida = []
    for i, ((x0, y0), (x1, y1)) in enumerate(extremos):
        d0 = math.hypot(x0 - cx, y0 - cy)
        d1 = math.hypot(x1 - cx, y1 - cy)
        if (modo == 'afasta' and d1 > d0) or (modo == 'aproxima' and d1 < d0):
            saida.append(i)
    return saida


# Hierarquia funcional OSM (maior = mais importante); ``*_link`` fica abaixo da classe-base.
RANK_CLASSE = {'motorway': 9, 'trunk': 8, 'primary': 7, 'secondary': 6, 'tertiary': 5,
               'unclassified': 4, 'residential': 3, 'living_street': 2, 'service': 1}


def rank_classe(classe):
    """Posto da classe funcional OSM na hierarquia (``*_link`` = base - 0,5; desconhecida = 0)."""
    c = (classe or '').lower()
    if c.endswith('_link'):
        return RANK_CLASSE.get(c[:-5], 0.5) - 0.5
    return RANK_CLASSE.get(c, 0)


RAZAO_NOME_APROX = 0.85
RANK_ALTA = RANK_CLASSE['tertiary']  # classe "alta" da guarda: tertiary ou superior
ORDEM_CRITERIO = ('nome', 'nome_aprox', 'classe', 'distancia')


def nomes_casam(nome_arco, via):
    """``'nome'`` (igual), ``'nome_aprox'`` (``SequenceMatcher`` ratio >= 0,85) ou ``None``."""
    if not nome_arco or not via:
        return None
    if nome_arco == via:
        return 'nome'
    if difflib.SequenceMatcher(None, nome_arco, via).ratio() >= RAZAO_NOME_APROX:
        return 'nome_aprox'
    return None


def prefere_via(candidatos, info, via):
    """Restringe os candidatos à via do posto: nome, senão classe mais alta.

    Nome casa se igual ou aproximado (``nomes_casam``). **Guarda de classe**: casamento por
    nome em arco de classe baixa (``residential``, ``service``, ``living_street``,
    ``unclassified``, ``track``) não vale quando há, nos candidatos, arco de classe
    ``tertiary`` ou superior cujo nome também case; se nenhum de classe alta casar, o de
    classe baixa com nome continua valendo. Entre os que ficam, o nome exato vence o aproximado.

    Args:
        candidatos: ``[(dist_m, link_id, id_do_arco), ...]``.
        info: ``{id_do_arco: (nome_normalizado, classe_funcional)}`` ou ``None``.
        via: nome normalizado da via do posto (``''`` se a coluna ``via`` não existe).

    Returns:
        tuple: ``(filtrados, criterio)``; ``criterio`` = ``'nome'``, ``'nome_aprox'``,
        ``'classe'`` (sem nome casando; ficam os de maior classe, e isso descartou algum) ou
        ``'distancia'`` (nada a preferir; todos ficam).
    """
    if not candidatos or info is None:
        return list(candidatos), 'distancia'
    if via:
        casados = [(c, nomes_casam(info[c[2]][0], via)) for c in candidatos]
        casados = [(c, t) for c, t in casados if t]
        if any(rank_classe(info[c[2]][1]) >= RANK_ALTA for c, _t in casados):
            casados = [(c, t) for c, t in casados if rank_classe(info[c[2]][1]) >= RANK_ALTA]
        if casados:
            exatos = [c for c, t in casados if t == 'nome']
            if exatos:
                return exatos, 'nome'
            return [c for c, _t in casados], 'nome_aprox'
    topo = max(rank_classe(info[c[2]][1]) for c in candidatos)
    por_classe = [c for c in candidatos if rank_classe(info[c[2]][1]) == topo]
    if len(por_classe) < len(candidatos):
        return por_classe, 'classe'
    return list(candidatos), 'distancia'


def escolhe_arcos_posto(candidatos, extremos_por_arco, centro, modo, info=None, via='',
                        tol_m=1.0):
    """Arcos do posto: sentido (se ``modo``), depois via (``prefere_via``), depois distância.

    ``modo`` = ``'afasta'``/``'aproxima'`` filtra os candidatos que vão no sentido pedido,
    entre TODOS os arcos do raio (qualquer link); ``None`` (posto de soma) não filtra.
    Sobre o que sobra aplica ``prefere_via`` e ``calibration.selecionar_no_posto`` (link mais
    próximo, somando arcos do mesmo link a até ``tol_m``). Pista dupla com links separados
    por sentido casa com o link certo mesmo que o outro esteja mais perto.

    Returns:
        tuple: ``(ids, criterio, filtrados)``: ids dos arcos escolhidos, critério de
        ``prefere_via`` e candidatos que entraram na escolha final. ``ids == []`` se nenhum
        arco do raio anda no sentido pedido.
    """
    if modo is not None:
        ok = indices_no_sentido([extremos_por_arco[c[2]] for c in candidatos], centro, modo)
        candidatos = [candidatos[i] for i in ok]
    filtrados, criterio = prefere_via(candidatos, info, via)
    sel = calibration.selecionar_no_posto(filtrados, tol_m=tol_m)
    return [filtrados[i][2] for i in sel], criterio, filtrados


def escolhe_arcos_soma(candidatos, extremos_por_arco, centro, info=None, via='', tol_m=1.0):
    """Posto de soma (dois sentidos): aplica a regra com ``afasta`` e com ``aproxima``.

    Cobre pista simples de mão dupla (fw+bw do mesmo link) e pista dupla (dois links).

    Returns:
        tuple: ``(ids, criterio)``; ``ids == []`` se algum dos sentidos não achou arco (o
        posto sai). ``criterio`` é o mais fraco dos dois (ordem ``ORDEM_CRITERIO``).
    """
    ids, crits = [], []
    for modo in ('afasta', 'aproxima'):
        i, c, _f = escolhe_arcos_posto(candidatos, extremos_por_arco, centro, modo,
                                       info=info, via=via, tol_m=tol_m)
        if not i:
            return [], None
        ids += i
        crits.append(c)
    return ids, max(crits, key=ORDEM_CRITERIO.index)


def escolhe_arcos_direcionais(candidatos, extremos_por_arco, centro, modo, tol_m=1.0):
    """Atalho de ``escolhe_arcos_posto`` sem preferência de via (só sentido e distância)."""
    return escolhe_arcos_posto(candidatos, extremos_por_arco, centro, modo, tol_m=tol_m)[0]


def fator_global(pares):
    """Fator de mínimos quadrados ``k = Σ(m·c)/Σ(m²)`` sobre pares ``(modelado, contado)``.

    Minimiza ``Σ(k·m − c)²``. Levanta ``ValueError`` se ``Σ(m²) == 0`` ou se ``k <= 0``.
    """
    smc = sum(m * c for m, c in pares)
    smm = sum(m * m for m, _c in pares)
    if smm <= 0.0:
        raise ValueError('Σ(m²) = 0: nenhum posto com volume modelado.')
    k = smc / smm
    if k <= 0.0:
        raise ValueError(f'fator global não positivo: {k}')
    return k


def linhas_resumo(postos, volumes, fator=1.0):
    """Linhas para ``calibration.resumo`` a partir de ``postos`` e volumes modelados.

    Args:
        postos: lista de dicts com ``'contado'`` e ``'modelado_fn'`` (callable que recebe o
            vetor de fluxos e devolve o modelado do posto) — ou, mais simples, ``'modelado'``.
        volumes: vetor de fluxos por arco (ignorado se o posto já traz ``'modelado'``).
        fator: multiplicador do modelado.
    """
    linhas = []
    for p in postos:
        m = (p['modelado_fn'](volumes) if 'modelado_fn' in p else p['modelado']) * fator
        c = p['contado']
        g = calibration.geh(m, c)
        linhas.append({'posto': p['posto'], 'contagem': c, 'modelado': m, 'geh': g,
                       'faixa': calibration.faixa_geh(g)})
    return linhas


def le_contagens(caminho):
    """Lê ``posto,x,y,volume[,sentido]``; devolve lista de dicts (volume float, sentido str)."""
    saida = []
    with open(caminho, encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            saida.append({'posto': r['posto'], 'x': float(r['x']), 'y': float(r['y']),
                          'volume': float(r['volume']),
                          'sentido': (r.get('sentido') or '').strip().lower(),
                          'via': normaliza_via(r.get('via') or '')})
    return saida


def parse_zonas(texto):
    """``'arquivo.gpkg|camada'`` -> ``(arquivo, camada)``; camada padrão ``pontos_ue``."""
    caminho, _sep, camada = texto.partition('|')
    return os.path.expanduser(caminho), (camada or 'pontos_ue')


def le_od(caminho):
    """Lê ``origem,destino,autos`` -> lista ``[(origem_int, destino_int, autos)]``."""
    saida = []
    with open(caminho, encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            saida.append((int(float(r['origem'])), int(float(r['destino'])), float(r['autos'])))
    return saida


# ---------------------------------------------------------------------------
# Execução (precisa de QGIS)
# ---------------------------------------------------------------------------

class Cron(object):
    """Tempos por etapa, com eco no log."""

    def __init__(self):
        self.etapas = []

    def __call__(self, nome, fn):
        gc.collect()
        t0 = time.perf_counter()
        res = fn()
        dt = time.perf_counter() - t0
        self.etapas.append((nome, dt))
        print(f'[{nome}] {dt:.1f} s (RSS {_status_kb("VmRSS") / 1024:.0f} MiB)', flush=True)
        return res


def candidatos_dos_postos(postos_xy, arcos_reais, raio_m):
    """Para cada posto, ``[(dist_m, link_id, indice_em_arcos_reais)]`` dentro de ``raio_m``."""
    import numpy as np
    n = len(arcos_reais)
    minx = np.empty(n)
    miny = np.empty(n)
    maxx = np.empty(n)
    maxy = np.empty(n)
    for i, a in enumerate(arcos_reais):
        g = a.geometry
        xs = [p[0] for p in g]
        ys = [p[1] for p in g]
        minx[i], maxx[i], miny[i], maxy[i] = min(xs), max(xs), min(ys), max(ys)
    saida = []
    for x, y in postos_xy:
        idx = np.nonzero((minx - raio_m <= x) & (x <= maxx + raio_m)
                         & (miny - raio_m <= y) & (y <= maxy + raio_m))[0]
        cands = []
        for i in idx:
            d = distancia_ponto_polilinha((x, y), arcos_reais[i].geometry)
            if d <= raio_m:
                cands.append((d, arcos_reais[i].link_id, int(i)))
        saida.append(cands)
    return saida


def executar(args):
    sys.path.insert(0, args.gisbr)
    from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                           QgsPointXY, QgsProject, QgsVectorLayer)
    qgs = QgsApplication([], False)
    qgs.initQgis()
    try:
        return _executar(args, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                         QgsPointXY, QgsProject, QgsVectorLayer)
    finally:
        qgs.exitQgis()


def _executar(args, QgsCrs, QgsTransform, QgsPointXY, QgsProject, QgsVectorLayer):
    from desire_lines.traffic import assignment, aon_csgraph, malha_osm, network
    from desire_lines.traffic import graph as graph_mod
    from desire_lines.traffic.contracao import contrair, expandir_fluxos

    cron = Cron()
    rel = {'avisos': []}
    assignment.AON_MOTOR = 'scipy'
    if not aon_csgraph.DISPONIVEL:
        raise RuntimeError('SciPy/numpy indisponíveis: o motor scipy da #30 não pode rodar.')

    bbox = BBOX_RECORTES['rm']
    cache_dir = os.path.expanduser(args.cache_dir)
    os.makedirs(cache_dir, exist_ok=True)

    # 1. malha OSM ----------------------------------------------------------
    (camada, rel_osm) = cron('malha_osm', lambda: malha_osm.baixar_malha_osm(
        limite=None, bbox=bbox, bbox_crs=QgsCrs('EPSG:4674'),
        raio_consolidacao_m=args.raio_consolidacao_m, cache_dir=cache_dir))
    cons = rel_osm['consolidacao']
    rel['malha'] = {'cache_origem': rel_osm['cache']['origem'], 'ways': rel_osm['ways'],
                    'nos_antes': cons['nos_antes'], 'nos_depois': cons['nos_depois'],
                    'arcos_antes': cons['arcos_antes'], 'arcos_depois': cons['arcos_depois'],
                    'bbox_4674': bbox}
    crs_metrico = camada.crs()
    rel['malha']['crs'] = crs_metrico.authid()
    feicoes = list(camada.getFeatures())
    attr_link = {f['link_id']: (normaliza_via(f['name'] or ''), (f['classe_funcional'] or '').lower())
                 for f in feicoes}
    arcs_raw = cron('build_network', lambda: network.build_network(feicoes, id_field='link_id'))
    rel['malha']['arcos_dirigidos'] = len(arcs_raw)
    del feicoes, camada
    gc.collect()

    # 2. zonas e conectores -------------------------------------------------
    arq_z, nome_z = parse_zonas(args.zonas)
    lz = QgsVectorLayer(f'{arq_z}|layername={nome_z}', 'zonas', 'ogr')
    if not lz.isValid():
        raise RuntimeError(f'camada de zonas inválida: {args.zonas}')
    xf = QgsTransform(lz.crs(), crs_metrico, QgsProject.instance())
    zonas = []
    for f in lz.getFeatures():
        p = xf.transform(f.geometry().asPoint())
        zonas.append((int(f['id']), (p.x(), p.y())))
    zonas.sort()
    id_para_idx = {zid: i for i, (zid, _p) in enumerate(zonas)}
    centroides = [p for _zid, p in zonas]
    proibidas = tuple(p for p in args.classes_proibidas.replace(';', ',').split(',') if p.strip())
    anc = cron('anchor_centroids', lambda: network.anchor_centroids(
        arcs_raw, centroides, max_dist_m=args.max_dist_m, classes_proibidas=proibidas,
        n_conectores=1))
    net_arcs, conn_arcs, zone_node, rep_anc = anc
    rel['zonas'] = {'n': len(zonas), 'sem_conector': len(rep_anc.get('unconnected') or []),
                    'conectores': len(conn_arcs), 'classes_proibidas': proibidas}
    arcs_all = net_arcs + conn_arcs
    del arcs_raw, anc, net_arcs, conn_arcs
    gc.collect()

    # 3. demanda --------------------------------------------------------------
    od_bruta = le_od(args.od)
    od_pairs = []
    fora_mapa = sem_zona = 0
    demanda_total = demanda_alocavel = 0.0
    for o, d, v in od_bruta:
        demanda_total += v
        if o not in id_para_idx or d not in id_para_idx:
            fora_mapa += 1
            continue
        io, idd = id_para_idx[o], id_para_idx[d]
        if io not in zone_node or idd not in zone_node:
            sem_zona += 1
            continue
        od_pairs.append((io, idd, v))
        demanda_alocavel += v
    rel['demanda'] = {'linhas': len(od_bruta), 'pares_alocaveis': len(od_pairs),
                      'pares_id_fora_das_zonas': fora_mapa, 'pares_zona_sem_conector': sem_zona,
                      'total_veic_h': demanda_total, 'alocavel_veic_h': demanda_alocavel}
    print(f'[demanda] {len(od_pairs)} pares, {demanda_alocavel:.0f} de {demanda_total:.0f} veíc/h '
          'alocáveis', flush=True)

    # 4. casamento posto -> arco (rede original, antes da contração) --------
    contagens = le_contagens(args.contagens)
    xp = QgsTransform(QgsCrs(args.crs_contagens), crs_metrico, QgsProject.instance())
    lon_c, lat_c = (float(v) for v in args.ponto_centro.split(','))
    pc = QgsTransform(QgsCrs('EPSG:4326'), crs_metrico, QgsProject.instance()).transform(
        QgsPointXY(lon_c, lat_c))
    centro = (pc.x(), pc.y())
    pts = []
    for c in contagens:
        p = xp.transform(QgsPointXY(c['x'], c['y']))
        pts.append((p.x(), p.y()))
    reais = [a for a in arcs_all if a.scope not in network.VIRTUAL_SCOPES]
    cands = cron('casar_postos', lambda: candidatos_dos_postos(pts, reais, args.raio_posto_m))
    postos = []
    criterios = {}
    sem_arco = []
    sem_sentido = []
    for c, cand in zip(contagens, cands):
        if not cand:
            sem_arco.append(c['posto'])
            continue
        # candidatos: (dist, link_id, indice em `reais`)
        ext = {i: (tuple(reais[i].geometry[0]), tuple(reais[i].geometry[-1]))
               for _d, _l, i in cand}
        info = {i: attr_link.get(reais[i].link_id, ('', '')) for _d, _l, i in cand}
        if c['sentido'] in ('afasta', 'aproxima'):
            idxs, criterio, _f = escolhe_arcos_posto(
                cand, ext, centro, c['sentido'], info=info, via=c['via'])
        else:
            idxs, criterio = escolhe_arcos_soma(cand, ext, centro, info=info, via=c['via'])
        if not idxs:
            sem_sentido.append(c['posto'])
            continue
        criterios[criterio] = criterios.get(criterio, 0) + 1
        postos.append({'posto': c['posto'], 'sentido': c['sentido'], 'contado': c['volume'],
                       'arcos_idx': idxs, 'criterio': criterio,
                       'arc_ids': [reais[i].arc_id for i in idxs]})
    rel['postos'] = {'lidos': len(contagens), 'casados': len(postos),
                     'sem_arco_no_raio': sem_arco, 'sem_arco_no_sentido': sem_sentido,
                     'raio_m': args.raio_posto_m, 'criterios': criterios}
    print(f'[postos] lidos {len(contagens)}, casados {len(postos)}, sem arco no raio '
          f'{len(sem_arco)}, sem arco no sentido {len(sem_sentido)}', flush=True)
    if not postos:
        raise RuntimeError('Nenhum posto casou com a malha.')

    # índice de cada arco real na lista completa (para ler o fluxo expandido)
    pos_em_all = {a.arc_id: i for i, a in enumerate(arcs_all)}
    for p in postos:
        p['pos_all'] = [pos_em_all[aid] for aid in p['arc_ids']]
        p['modelado_fn'] = (lambda v, pa=sorted(set(p['pos_all'])): sum(v[i] for i in pa))
    n2 = sum(1 for p in postos if p['sentido'] == '' and len(p['pos_all']) >= 2)
    rel['postos']['soma_com_2_ou_mais_arcos'] = n2
    rel['postos']['soma_com_1_arco'] = sum(
        1 for p in postos if p['sentido'] == '' and len(p['pos_all']) == 1)
    del reais, cands
    gc.collect()

    # 5. contração (protege os arcos dos postos), grafo ---------------------
    protegidos = set(zone_node.values())
    for a in arcs_all:
        if a.scope in network.VIRTUAL_SCOPES:
            protegidos.add(a.from_node)
            protegidos.add(a.to_node)
    arcos_prot = {aid for p in postos for aid in p['arc_ids']}
    (arcs_c, mapa) = cron('contracao', lambda: contrair(
        arcs_all, nos_protegidos=protegidos, arcos_protegidos=arcos_prot))
    rel['contracao'] = {'arcos_antes': len(arcs_all), 'arcos_depois': len(arcs_c),
                        'nos_removidos': mapa['nos_removidos'],
                        'arcos_protegidos_dos_postos': len(arcos_prot)}
    graph = cron('build_graph', lambda: graph_mod.build_graph(arcs_c))
    rel['grafo'] = {'arcos': len(arcs_c), 'nos': len(graph.adjacency)}

    # 6. alocação -------------------------------------------------------------
    def alocar(od, max_iter, rotulo):
        marcas = [time.perf_counter()]

        def _prog(_it, _mx):
            marcas.append(time.perf_counter())
        fl, hist, stats = assignment.assign(
            graph, arcs=arcs_c, od_pairs=od, zone_node=zone_node, method='bfw',
            max_iter=max_iter, gap_tol=args.gap, progress=_prog)
        tempos = [marcas[i + 1] - marcas[i] for i in range(len(marcas) - 1)]
        info = {'rotulo': rotulo, 'iteracoes': len(hist), 'max_iter': max_iter,
                'gap_final': hist[-1]['gap'], 'tempo_total_s': marcas[-1] - marcas[0],
                'tempos_iter_s': tempos, 'nao_alocados_inalcancaveis': stats.get('unreachable'),
                'rss_pico_mib': _status_kb('VmHWM') / 1024.0}
        print(f"[bfw {rotulo}] {info['iteracoes']} iterações em {info['tempo_total_s']:.1f} s; "
              f"gap final {info['gap_final']}", flush=True)
        return expandir_fluxos(fl, mapa), info

    _f, med = alocar(od_pairs, 3, 'medida 3 iterações')
    t1 = med['tempos_iter_s'][0]
    t_it = sum(med['tempos_iter_s'][1:]) / max(1, len(med['tempos_iter_s']) - 1)
    rel['medida_iteracao'] = {'primeira_iter_s': t1, 'iter_2_3_media_s': t_it,
                              'tempos_s': med['tempos_iter_s']}
    print(f'[medida] 1ª iteração (AoN scipy + preparo) {t1:.1f} s; iterações 2-3: média '
          f'{t_it:.1f} s', flush=True)
    del _f
    por_aloc_s = args.limite_bfw_s / 2.0
    max_iter = max(3, min(args.max_iter, int((por_aloc_s - t1) / max(t_it, 1e-9)) + 1))
    rel['max_iter_efetivo'] = max_iter
    rel['max_iter_pedido'] = args.max_iter
    if max_iter < args.max_iter:
        rel['avisos'].append(
            f'max_iter reduzido de {args.max_iter} para {max_iter} para caber em '
            f'{args.limite_bfw_s:.0f} s por hora-pico (duas alocações de {por_aloc_s:.0f} s; '
            f'1ª iteração {t1:.1f} s, demais {t_it:.1f} s).')
        print('[aviso] ' + rel['avisos'][-1], flush=True)

    t_ini = time.perf_counter()
    vol0, info0 = alocar(od_pairs, max_iter, 'bruta (fator 1)')
    res0 = linhas_resumo(postos, vol0)
    resumo0 = calibration.resumo(res0)

    # 7. fator global, matriz escalada, realocação ---------------------------
    k = fator_global([(r['modelado'], r['contagem']) for r in res0])
    resumo_lin = calibration.resumo(linhas_resumo(postos, vol0, fator=k))
    od_cal, descartadas = calibration.matriz_od_calibrada(od_pairs, k)
    vol1, info1 = alocar(od_cal, max_iter, f'calibrada (k={k:.4f})')
    res1 = linhas_resumo(postos, vol1)
    resumo1 = calibration.resumo(res1)
    cron.etapas.append(('alocações BFW (bruta + calibrada, com GEH)',
                        time.perf_counter() - t_ini))
    rel.update({'k': k, 'resumo_antes': resumo0, 'resumo_linear': resumo_lin,
                'resumo_depois': resumo1, 'info_antes': info0, 'info_depois': info1,
                'od_descartadas': descartadas})

    # 8. saídas ----------------------------------------------------------------
    os.makedirs(args.saida_dir, exist_ok=True)
    rot = args.rotulo
    with open(os.path.join(args.saida_dir, f'geh_{rot}.csv'), 'w', newline='',
              encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['posto', 'sentido', 'criterio_via', 'contado', 'modelado_bruto', 'geh_bruto',
                    'modelado_calibrado', 'geh_calibrado', 'faixa_calibrada', 'n_arcos', 'arco'])
        for p, a, b in zip(postos, res0, res1):
            w.writerow([p['posto'], p['sentido'], p['criterio'], f"{p['contado']:g}", f"{a['modelado']:.1f}",
                        f"{a['geh']:.2f}", f"{b['modelado']:.1f}", f"{b['geh']:.2f}",
                        b['faixa'], len(p['pos_all']),
                        ';'.join(str(x) for x in p['arc_ids'])])
    rel['cronometro'] = cron.etapas
    return rel


def _pct(x):
    return 'n/m' if x is None else f'{100.0 * x:.1f}%'


def _rm(x):
    return 'n/m' if x is None else f'{x:.1f}%'


def formata_relatorio(rel, args, amb):
    r = rel
    L = [f'# Calibração GEH urbana RMBH — {args.rotulo} — {amb["data"]}', '',
         '## Ambiente', '',
         f'- Data: {amb["data"]}',
         f'- Máquina: {amb["nproc"]} CPUs; {amb["mem_gb"]:.1f} GiB RAM; {amb["cpu"]}',
         f'- Python {amb["python"]}; QGIS {amb["qgis"]}; GISBR {amb["gisbr"]}; '
         f'numpy {amb["numpy"]}; SciPy {amb["scipy"]}',
         f'- Motor AoN: `assignment.AON_MOTOR = \'scipy\'`; método BFW; gap alvo {args.gap}; '
         f'max_iter pedido {r["max_iter_pedido"]}, efetivo {r["max_iter_efetivo"]}; '
         f'orçamento {args.limite_bfw_s:.0f} s por hora-pico',
         f'- Entradas: contagens `{os.path.basename(args.contagens)}`; OD `{os.path.basename(args.od)}`; '
         f'zonas `{args.zonas}`', '',
         '## Malha e demanda', '']
    m = r['malha']
    L += [f'- Malha OSM (GISBR, cache origem `{m["cache_origem"]}`; bbox declarado da RMBH '
          f'{m["bbox_4674"]} em EPSG:4674): {m["ways"]} ways; consolidação '
          f'nós {m["nos_antes"]} -> {m["nos_depois"]}, arcos {m["arcos_antes"]} -> '
          f'{m["arcos_depois"]}; {m["arcos_dirigidos"]} arcos dirigidos em {m["crs"]}',
          f'- Zonas: {r["zonas"]["n"]} UEs; {r["zonas"]["sem_conector"]} sem conector; '
          f'{r["zonas"]["conectores"]} arcos conectores; classes proibidas '
          f'{",".join(r["zonas"]["classes_proibidas"])}',
          f'- Contração: arcos {r["contracao"]["arcos_antes"]} -> {r["contracao"]["arcos_depois"]} '
          f'({r["contracao"]["nos_removidos"]} nós removidos), protegendo '
          f'{r["contracao"]["arcos_protegidos_dos_postos"]} arcos dos postos; grafo com '
          f'{r["grafo"]["nos"]} nós',
          f'- Demanda: {r["demanda"]["linhas"]} linhas; {r["demanda"]["pares_alocaveis"]} pares '
          f'alocáveis; {r["demanda"]["alocavel_veic_h"]:.0f} de {r["demanda"]["total_veic_h"]:.0f} '
          f'veíc/h; pares fora do mapa de zonas {r["demanda"]["pares_id_fora_das_zonas"]}; '
          f'pares com zona sem conector {r["demanda"]["pares_zona_sem_conector"]}', '',
          '## Postos', '']
    p = r['postos']
    L += [f'- Contagens lidas: {p["lidos"]}; casadas com arco: {p["casados"]} (raio de busca '
          f'{p["raio_m"]:.0f} m)',
          '- Casados por nome da via: {}; por nome aproximado: {}; por classe funcional: {}; '
          'por distância: {}'.format(
              p['criterios'].get('nome', 0), p['criterios'].get('nome_aprox', 0),
              p['criterios'].get('classe', 0), p['criterios'].get('distancia', 0)),
          f'- Sem arco no raio: {len(p["sem_arco_no_raio"])}'
          + (' (' + ', '.join(p['sem_arco_no_raio']) + ')' if p['sem_arco_no_raio'] else ''),
          f'- Sem arco no sentido (afasta/aproxima): {len(p["sem_arco_no_sentido"])}'
          + (' (' + ', '.join(p['sem_arco_no_sentido']) + ')' if p['sem_arco_no_sentido'] else ''),
          f'- Postos de soma (sentido vazio) com 2+ arcos selecionados: '
          f'{p["soma_com_2_ou_mais_arcos"]}; com 1 arco só: {p["soma_com_1_arco"]}', '',
          '## Tempos por etapa', '', '| etapa | tempo (s) |', '|---|---|']
    L += [f'| {n} | {t:.1f} |' for n, t in r['cronometro']]
    mi = r['medida_iteracao']
    ia, id_ = r['info_antes'], r['info_depois']
    L += ['', '## Alocação BFW (motor scipy)', '',
          f'- Medida prévia (3 iterações): 1ª iteração {mi["primeira_iter_s"]:.1f} s; '
          f'iterações 2-3, média {mi["iter_2_3_media_s"]:.1f} s',
          f'- Bruta: {ia["iteracoes"]} iterações, {ia["tempo_total_s"]:.1f} s, gap final '
          f'{ia["gap_final"]}', f'- Calibrada: {id_["iteracoes"]} iterações, '
          f'{id_["tempo_total_s"]:.1f} s, gap final {id_["gap_final"]}',
          f'- Pico de RSS: {max(ia["rss_pico_mib"], id_["rss_pico_mib"]):.0f} MiB']
    for a in r['avisos']:
        L.append(f'- AVISO: {a}')
    L += ['', '## Resultado', '',
          f'Fator global (mínimos quadrados, k = Σ(m·c)/Σ(m²)): **k = {r["k"]:.4f}**', '',
          '| situação | postos | % GEH<5 | % GEH<10 | %RMSE |', '|---|---|---|---|---|']
    for nome, rs in (('antes (fator 1)', r['resumo_antes']),
                     ('modelado × k, sem realocar', r['resumo_linear']),
                     ('depois (matriz × k, realocada)', r['resumo_depois'])):
        L.append(f'| {nome} | {rs["n"]} | {_pct(rs["pct_a"])} | {_pct(rs["pct_ab"])} | '
                 f'{_rm(rs["rmse_pct"])} |')
    L.append('')
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--contagens', required=True, help='CSV posto,x,y,volume[,sentido]')
    ap.add_argument('--crs-contagens', default='EPSG:4326')
    ap.add_argument('--zonas', required=True, help='arquivo.gpkg|camada (pontos com campo id)')
    ap.add_argument('--od', required=True, help='CSV origem,destino,autos (veículos/h)')
    ap.add_argument('--ponto-centro', default=CENTRO_PADRAO, help='lon,lat do centro (EPSG:4326)')
    ap.add_argument('--cache-dir', default=CACHE_PADRAO)
    ap.add_argument('--max-iter', type=int, default=30)
    ap.add_argument('--gap', type=float, default=1e-3)
    ap.add_argument('--limite-bfw-s', type=float, default=2400.0,
                    help='orçamento total de BFW por hora-pico (duas alocações), em s.')
    ap.add_argument('--saida-dir', required=True)
    ap.add_argument('--rotulo', default='h', help='sufixo das saídas (ex.: h7 -> geh_h7.csv)')
    ap.add_argument('--raio-posto-m', type=float, default=RAIO_POSTO_PADRAO_M)
    ap.add_argument('--raio-consolidacao-m', type=float, default=20.0)
    ap.add_argument('--max-dist-m', type=float, default=MAX_DIST_PAINEL_M)
    ap.add_argument('--classes-proibidas', default=CLASSES_PROIBIDAS_PADRAO)
    ap.add_argument('--gisbr', default=GISBR_PADRAO)
    args = ap.parse_args()

    rel = executar(args)

    import numpy
    import scipy
    from qgis.core import Qgis
    amb = {'data': datetime.date.today().isoformat(), 'nproc': os.cpu_count(),
           'mem_gb': _memoria_gb(), 'cpu': _modelo_cpu(), 'python': platform.python_version(),
           'qgis': Qgis.version(), 'gisbr': _versao_gisbr(args.gisbr),
           'numpy': numpy.__version__, 'scipy': scipy.__version__}
    texto = formata_relatorio(rel, args, amb)
    with open(os.path.join(args.saida_dir, f'relatorio_geh_{args.rotulo}.md'), 'w',
              encoding='utf-8') as fh:
        fh.write(texto)
    print('\n' + texto, flush=True)


if __name__ == '__main__':
    main()
