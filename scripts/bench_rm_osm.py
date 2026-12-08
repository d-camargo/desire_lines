#!/usr/bin/env python3
# coding=utf-8
"""Benchmark ponta a ponta da malha OSM de uma região metropolitana (decisão 10).

Roda o pipeline do painel de tráfego sobre a malha OSM real baixada pelo
GISBR (Overpass), com o QGIS em modo headless, e mede tempo e memória de cada
etapa:

1. ``download`` — ``malha_osm.baixar_malha_osm`` sem cache (cache vazio) e com
   cache (mesmo cache reaproveitado), com os tempos internos (download,
   topologia, filtro, consolidação, camada) e nós/arcos antes e depois da
   consolidação de interseções;
2. ``leitura da camada`` — iteração das feições da ``QgsVectorLayer``;
3. ``build_network``;
4. ``anchor_centroids`` (zonas em grade; ``classes_proibidas`` recomendadas
   ``motorway,trunk,motorway_link,trunk_link``);
5. ``contração`` (``traffic/contracao.contrair``; opcional) com arcos antes/depois;
6. ``build_graph``;
7. alocação BFW com o padrão do painel (``max_iter=500``, ``gap_tol=1e-4``),
   tempo por iteração e total, com orçamento de tempo (``--limite-bfw-s``).

Memória: ``tracemalloc`` (pico das alocações Python, em passe dedicado, pois
o tracemalloc distorce o tempo) e RSS de ``/proc/self/status`` (``VmHWM`` zerado
antes de cada etapa via ``/proc/self/clear_refs``; ``VmRSS`` ao fim).

Demanda sintética (declarada): modelo gravitacional simples com massas iguais
por zona, ``T_ij ∝ 1 / max(d_ij, 1 km)^2`` (``d_ij`` euclidiana entre os
centroides), normalizado para totalizar ``--demanda-total`` veículos/h. O
benchmark mede desempenho, não demanda.

Recorte: ``--recorte rm`` tenta o polígono da RM via GISBR
(``gisbr_bridge.limite_recorte('rm', '04501')``, precisa de rede/processing); sem
o polígono, usa o bbox declarado em ``BBOX_RECORTES``. ``--recorte bh`` usa o
bbox do município de Belo Horizonte; ``--bbox`` informa um bbox em EPSG:4674.

Uso (da raiz do repo; precisa de QGIS e GISBR)::

    QT_QPA_PLATFORM=offscreen python3 scripts/bench_rm_osm.py --recorte rm \\
        --saida-md /caminho/bench_rm_osm.md
"""

import argparse
import datetime
import gc
import json
import math
import os
import platform
import shutil
import sys
import time
import tracemalloc

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
GISBR_PADRAO = '/home/diego/projects/gisbr'

MIB = 1024.0 * 1024.0
CLASSES_PROIBIDAS_PADRAO = 'motorway,trunk,motorway_link,trunk_link'
MAX_ITER_PAINEL = 500
GAP_TOL_PAINEL = 1e-4
MAX_DIST_PAINEL_M = 5000.0
CACHE_PADRAO = os.path.expanduser('~/.cache/desire-lines/bench_rm_osm')

# (xmin, ymin, xmax, ymax) em EPSG:4674 (graus). Declarados à mão: envolvem os
# municípios da RMBH (id GISBR 04501) e o município de Belo Horizonte.
BBOX_RECORTES = {
    'rm': (-44.50, -20.35, -43.45, -19.20),
    'bh': (-44.06, -20.06, -43.85, -19.77),
}
ID_RM_GISBR = {'rm': '04501'}


class OrcamentoEsgotado(Exception):
    """Interrompe o BFW quando o orçamento de tempo é excedido."""


# ---------------------------------------------------------------------------
# Utilidades de medição
# ---------------------------------------------------------------------------

def _status_kb(chave):
    """Lê ``chave`` (ex.: ``VmRSS``) de ``/proc/self/status`` em KiB (None se falhar)."""
    try:
        with open('/proc/self/status', 'r', encoding='utf-8') as fh:
            for linha in fh:
                if linha.startswith(chave + ':'):
                    return int(linha.split()[1])
    except (OSError, ValueError, IndexError):
        return None
    return None


def _zerar_pico_rss():
    """Zera ``VmHWM`` (``clear_refs`` = 5). Devolve False se não for possível."""
    try:
        with open('/proc/self/clear_refs', 'w', encoding='ascii') as fh:
            fh.write('5')
        return True
    except OSError:
        return False


def _mib(kb):
    return None if kb is None else kb / 1024.0


def _executar(fn):
    """Executa ``fn()`` medindo tempo e RSS (pico VmHWM e final VmRSS), sem tracemalloc."""
    gc.collect()
    _zerar_pico_rss()
    rss_ini = _status_kb('VmRSS')
    t0 = time.perf_counter()
    res = fn()
    dt = time.perf_counter() - t0
    return res, {
        'tempo_s': dt,
        'rss_ini_mib': _mib(rss_ini),
        'rss_pico_mib': _mib(_status_kb('VmHWM')),
        'rss_fim_mib': _mib(_status_kb('VmRSS')),
    }


def _pico_tracemalloc(fn):
    """Executa ``fn()`` sob tracemalloc e devolve ``(resultado, tempo_s, pico_mib)``."""
    gc.collect()
    tracemalloc.start()
    t0 = time.perf_counter()
    try:
        res = fn()
        _atual, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return res, time.perf_counter() - t0, pico / MIB


def _modelo_cpu():
    try:
        with open('/proc/cpuinfo', 'r', encoding='utf-8') as fh:
            for linha in fh:
                if linha.startswith('model name'):
                    return linha.split(':', 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def _memoria_gb():
    kb = None
    try:
        with open('/proc/meminfo', 'r', encoding='utf-8') as fh:
            for linha in fh:
                if linha.startswith('MemTotal:'):
                    kb = int(linha.split()[1])
                    break
    except (OSError, ValueError, IndexError):
        return None
    return None if kb is None else kb / (1024.0 * 1024.0)


def _versao_gisbr(caminho_gisbr):
    """Lê a versão do GISBR do ``metadata.txt`` (``version=``)."""
    for rel in ('gisbr/metadata.txt', 'metadata.txt'):
        arq = os.path.join(caminho_gisbr, rel)
        try:
            with open(arq, 'r', encoding='utf-8') as fh:
                for linha in fh:
                    if linha.startswith('version='):
                        return linha.split('=', 1)[1].strip()
        except OSError:
            continue
    return None


# ---------------------------------------------------------------------------
# Zonas e demanda sintéticas
# ---------------------------------------------------------------------------

def zonas_em_grade(bbox, n_zonas):
    """Centros de células de uma grade regular sobre ``bbox`` (``n_zonas`` pontos).

    A grade tem ``nx`` colunas e ``ny`` linhas com ``nx * ny >= n_zonas`` e
    proporção parecida com a do bbox; sobras são descartadas pelo fim.
    """
    xmin, ymin, xmax, ymax = bbox
    if n_zonas < 2:
        raise ValueError('n_zonas deve ser >= 2.')
    larg = (xmax - xmin) * math.cos(math.radians((ymin + ymax) / 2.0))
    alt = ymax - ymin
    nx = max(1, round(math.sqrt(n_zonas * larg / alt)))
    ny = max(1, math.ceil(n_zonas / nx))
    pts = []
    for j in range(ny):
        for i in range(nx):
            pts.append((xmin + (i + 0.5) * (xmax - xmin) / nx,
                        ymin + (j + 0.5) * (ymax - ymin) / ny))
    return pts[:n_zonas], (nx, ny)


def demanda_gravitacional(centroides, total_vph, d_min_m=1000.0):
    """Matriz OD gravitacional simples (massas iguais, ``1/d²``) somando ``total_vph``."""
    n = len(centroides)
    pesos = {}
    soma = 0.0
    for o in range(n):
        xo, yo = centroides[o]
        for d in range(n):
            if o == d:
                continue
            dist = math.hypot(centroides[d][0] - xo, centroides[d][1] - yo)
            w = 1.0 / (max(dist, d_min_m) ** 2)
            pesos[(o, d)] = w
            soma += w
    fator = total_vph / soma
    return [(o, d, w * fator) for (o, d), w in pesos.items()]


# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------

def _resolver_area(args, QgsGeometry):
    """Devolve ``(bbox_4674, limite_ou_None, descricao)``."""
    if args.bbox:
        return tuple(args.bbox), None, 'bbox informado (EPSG:4674)'
    bbox = BBOX_RECORTES[args.recorte]
    if args.recorte in ID_RM_GISBR and not args.sem_poligono:
        from desire_lines.traffic import gisbr_bridge
        try:
            limite = gisbr_bridge.limite_recorte('rm', ID_RM_GISBR['rm'])
        except (RuntimeError, ValueError, ImportError, OSError) as err:
            print(f'[aviso] polígono da RM indisponível ({err}); usando o bbox declarado.',
                  flush=True)
            return bbox, None, f'bbox declarado da RMBH {bbox} (polígono GISBR falhou: {err})'
        r = limite.boundingBox()
        return ((r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum()), limite,
                'polígono da RMBH via GISBR (limite_recorte rm 04501)')
    return bbox, None, f'bbox declarado do recorte {args.recorte!r} {bbox}'


def executar(args):
    sys.path.insert(0, args.gisbr)
    from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsPointXY, QgsProject  # noqa: E402

    qgs = QgsApplication([], False)
    qgs.initQgis()
    try:
        return _executar_com_qgis(
            args, QgsGeometry, QgsPointXY, QgsCoordinateReferenceSystem,
            QgsCoordinateTransform, QgsProject)
    finally:
        qgs.exitQgis()


def _executar_com_qgis(args, QgsGeometry, QgsPointXY, QgsCrs, QgsTransform, QgsProject):
    from desire_lines.traffic import graph as graph_mod
    from desire_lines.traffic import malha_osm, network
    from desire_lines.traffic.assignment import assign
    from desire_lines.traffic.contracao import contrair

    rel = {'etapas': {}, 'args': vars(args).copy()}

    def _salvar():
        if args.saida_json:
            with open(args.saida_json, 'w', encoding='utf-8') as fh:
                json.dump(rel, fh, ensure_ascii=False, indent=2, default=str)

    bbox, limite, desc_area = _resolver_area(args, QgsGeometry)
    rel['area'] = {'bbox_4674': bbox, 'descricao': desc_area}
    print(f'[area] {desc_area}', flush=True)

    # --- 1. download (sem cache / com cache) -------------------------------
    cache_dir = os.path.expanduser(args.cache_dir)
    if args.limpar_cache and os.path.isdir(cache_dir):
        shutil.rmtree(cache_dir)
    tinha_cache = os.path.isdir(cache_dir) and bool(os.listdir(cache_dir))
    os.makedirs(cache_dir, exist_ok=True)

    def _baixar():
        for tentativa in range(1, args.tentativas_overpass + 1):
            try:
                return _baixar_uma_vez()
            except RuntimeError as err:
                if 'Overpass' not in str(err) or tentativa == args.tentativas_overpass:
                    raise
                espera = min(300, 30 * 2 ** (tentativa - 1))
                print(f'[overpass] tentativa {tentativa} falhou ({err}); '
                      f'nova tentativa em {espera}s', flush=True)
                rel.setdefault('falhas_overpass', []).append(str(err))
                rel['espera_overpass_s'] = rel.get('espera_overpass_s', 0) + espera
                time.sleep(espera)

    def _baixar_uma_vez():
        return malha_osm.baixar_malha_osm(
            limite=limite, bbox=None if limite is not None else bbox,
            bbox_crs=QgsCrs('EPSG:4674'),
            raio_consolidacao_m=args.raio_consolidacao_m,
            cache_dir=cache_dir)

    if tinha_cache:
        rel['etapas']['download_sem_cache'] = {
            'nao_medido': 'cache pré-existente em ' + cache_dir
                          + ' (use --limpar-cache para medir)'}
        print('[download] cache pré-existente: "sem cache" não medido.', flush=True)
    else:
        print('[download] sem cache (consulta ao Overpass)...', flush=True)
        (camada, rel_osm), med = _executar(_baixar)
        med['tempo_sem_esperas_s'] = med['tempo_s'] - rel.get('espera_overpass_s', 0)
        rel['etapas']['download_sem_cache'] = {**med, 'tempos_internos_s': rel_osm['tempos_s']}
        print(f"[download] sem cache: {med['tempo_s']:.1f}s", flush=True)
        _salvar()
        del camada

    print('[download] com cache...', flush=True)
    (camada, rel_osm), med = _executar(_baixar)
    rel['etapas']['download_com_cache'] = {**med, 'tempos_internos_s': rel_osm['tempos_s']}
    cons = rel_osm['consolidacao']
    rel['malha'] = {
        'crs': rel_osm['crs'], 'ways': rel_osm['ways'], 'nos_osm': rel_osm['nos_osm'],
        'arcos_total': rel_osm['arcos_total'],
        'arcos_nao_veiculares': rel_osm['arcos_nao_veiculares'],
        'fora_do_limite': rel_osm['fora_do_limite'],
        'consolidacao': {k: v for k, v in cons.items() if k != 'grupos'},
        'feicoes': rel_osm['feicoes'],
        'cache_origem': rel_osm['cache']['origem'],
        'atributos': rel_osm['atributos'],
    }
    print(f"[download] com cache: {med['tempo_s']:.1f}s; consolidação nós "
          f"{cons['nos_antes']}->{cons['nos_depois']}, arcos "
          f"{cons['arcos_antes']}->{cons['arcos_depois']}", flush=True)
    _salvar()

    if args.tracemalloc:
        print('[download] passe tracemalloc...', flush=True)
        (camada_t, _r), t_tm, pico = _pico_tracemalloc(_baixar)
        rel['etapas']['download_com_cache']['tracemalloc_pico_mib'] = pico
        rel['etapas']['download_com_cache']['tracemalloc_tempo_s'] = t_tm
        del camada_t, _r
        _salvar()

    # --- 2. leitura da camada ---------------------------------------------
    feicoes, med = _executar(lambda: list(camada.getFeatures()))
    rel['etapas']['leitura_camada'] = {**med, 'n_feicoes': len(feicoes)}
    print(f"[leitura] {len(feicoes)} feições em {med['tempo_s']:.1f}s", flush=True)
    crs_metrico = camada.crs()

    # --- 3. build_network --------------------------------------------------
    def _build():
        return network.build_network(feicoes, id_field='link_id')

    arcs_raw, med = _executar(_build)
    rel['etapas']['build_network'] = {**med, 'arcos': len(arcs_raw)}
    print(f"[build_network] {len(arcs_raw)} arcos em {med['tempo_s']:.1f}s", flush=True)
    if args.tracemalloc:
        del arcs_raw
        arcs_raw, _t, pico = _pico_tracemalloc(_build)
        rel['etapas']['build_network']['tracemalloc_pico_mib'] = pico
    del feicoes, camada
    gc.collect()
    _salvar()

    # --- 4. zonas, demanda e anchor_centroids ------------------------------
    pts_4674, grade = zonas_em_grade(bbox, args.zonas)
    xf = QgsTransform(QgsCrs('EPSG:4674'), crs_metrico, QgsProject.instance())
    centroides = []
    for x, y in pts_4674:
        p = xf.transform(QgsPointXY(x, y))
        centroides.append((p.x(), p.y()))
    proibidas = tuple(p for p in args.classes_proibidas.replace(';', ',').split(',') if p.strip())

    def _ancorar():
        return network.anchor_centroids(
            arcs_raw, centroides, max_dist_m=args.max_dist_m,
            classes_proibidas=proibidas, n_conectores=args.n_conectores)

    anc, med = _executar(_ancorar)
    net_arcs, conn_arcs, zone_node, rep_anc = anc
    nao_conectadas = sorted(rep_anc.get('unconnected') or [])
    rel['etapas']['anchor_centroids'] = {
        **med, 'zonas': len(centroides), 'grade': grade,
        'zonas_nao_conectadas': len(nao_conectadas),
        'arcos_reais': len(net_arcs), 'conectores': len(conn_arcs),
        'classes_proibidas': proibidas, 'max_dist_m': args.max_dist_m}
    print(f"[anchor] {len(centroides)} zonas, {len(nao_conectadas)} sem conector, "
          f"{len(conn_arcs)} conectores, {med['tempo_s']:.1f}s", flush=True)
    if args.tracemalloc:
        del anc
        anc, _t, pico = _pico_tracemalloc(_ancorar)
        rel['etapas']['anchor_centroids']['tracemalloc_pico_mib'] = pico
        net_arcs, conn_arcs, zone_node, rep_anc = anc
    del arcs_raw, anc
    gc.collect()
    arcs_all = net_arcs + conn_arcs
    del net_arcs, conn_arcs
    _salvar()
    if not zone_node:
        raise RuntimeError('Nenhuma zona ancorada; aumente --max-dist-m.')

    od_todos = demanda_gravitacional(centroides, args.demanda_total)
    od_pairs = [(o, d, v) for o, d, v in od_todos
                if o in zone_node and d in zone_node and o != d]
    rel['demanda'] = {
        'modelo': 'gravitacional 1/max(d,1km)^2, massas iguais',
        'total_vph_declarado': args.demanda_total,
        'total_vph_alocavel': sum(v for _o, _d, v in od_pairs),
        'pares': len(od_pairs)}
    del od_todos

    # --- 5. contração ------------------------------------------------------
    arcs_run = arcs_all
    if args.contracao:
        protegidos = set(zone_node.values())
        for arc in arcs_all:
            if arc.scope in network.VIRTUAL_SCOPES:
                protegidos.add(arc.from_node)
                protegidos.add(arc.to_node)

        def _contrair():
            return contrair(arcs_all, nos_protegidos=protegidos)

        (arcs_c, mapa), med = _executar(_contrair)
        rel['etapas']['contracao'] = {
            **med, 'arcos_antes': len(arcs_all), 'arcos_depois': len(arcs_c),
            'nos_removidos': mapa['nos_removidos']}
        print(f"[contracao] arcos {len(arcs_all)}->{len(arcs_c)} em {med['tempo_s']:.1f}s",
              flush=True)
        if args.tracemalloc:
            del arcs_c, mapa
            (arcs_c, mapa), _t, pico = _pico_tracemalloc(_contrair)
            rel['etapas']['contracao']['tracemalloc_pico_mib'] = pico
        del mapa
        arcs_run = arcs_c
        _salvar()

    # --- 6. build_graph ----------------------------------------------------
    graph, med = _executar(lambda: graph_mod.build_graph(arcs_run))
    rel['etapas']['build_graph'] = {**med, 'arcos': len(arcs_run),
                                    'nos': len(graph.adjacency)}
    print(f"[build_graph] {len(graph.adjacency)} nós em {med['tempo_s']:.1f}s", flush=True)
    if args.tracemalloc:
        del graph
        graph, _t, pico = _pico_tracemalloc(lambda: graph_mod.build_graph(arcs_run))
        rel['etapas']['build_graph']['tracemalloc_pico_mib'] = pico
    _salvar()

    # --- 7. BFW ------------------------------------------------------------
    def _bfw(max_iter, gap_tol, limite_s, marcas):
        def _progresso(it, mx):
            marcas.append(time.perf_counter())
            if limite_s is not None and marcas[-1] - marcas[0] > limite_s:
                raise OrcamentoEsgotado()
        return assign(graph, arcs=arcs_run, od_pairs=od_pairs, zone_node=zone_node,
                      method='bfw', max_iter=max_iter, gap_tol=gap_tol,
                      progress=_progresso)

    print(f'[bfw] max_iter={args.max_iter} gap_tol={args.gap_tol} '
          f'orçamento={args.limite_bfw_s}s...', flush=True)
    marcas = [time.perf_counter()]
    gc.collect()
    _zerar_pico_rss()
    status = 'concluido'
    stats = {}
    hist = []
    _fl = None
    try:
        _fl, hist, stats = _bfw(args.max_iter, args.gap_tol, args.limite_bfw_s, marcas)
    except OrcamentoEsgotado:
        status = 'orcamento_de_tempo_esgotado'
    total = time.perf_counter() - marcas[0]
    tempos = [marcas[i + 1] - marcas[i] for i in range(len(marcas) - 1)]
    rel['etapas']['bfw'] = {
        'status': status,
        'iteracoes': len(tempos),
        'tempo_total_s': total,
        'tempo_iter_medio_s': (sum(tempos) / len(tempos)) if tempos else None,
        'tempo_iter_min_s': min(tempos) if tempos else None,
        'tempo_iter_max_s': max(tempos) if tempos else None,
        'tempo_primeira_iter_s': tempos[0] if tempos else None,
        'rss_pico_mib': _mib(_status_kb('VmHWM')),
        'rss_fim_mib': _mib(_status_kb('VmRSS')),
        'gap_final': (stats or {}).get('gap') if stats else (hist[-1].get('gap') if hist else None),
        'max_iter': args.max_iter, 'gap_tol': args.gap_tol,
        'limite_bfw_s': args.limite_bfw_s,
        'nao_alocados_inalcancaveis': (stats or {}).get('unreachable'),
        'tempos_iter_s': tempos[:50],
    }
    print(f"[bfw] {status}: {len(tempos)} iter em {total:.1f}s", flush=True)
    _salvar()

    if args.tracemalloc and args.iter_memoria > 0:
        marcas_m = [time.perf_counter()]
        gc.collect()
        tracemalloc.start()
        try:
            _bfw(args.iter_memoria, 0.0, None, marcas_m)
            _a, pico = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        rel['etapas']['bfw']['tracemalloc_pico_mib'] = pico / MIB
        rel['etapas']['bfw']['tracemalloc_iteracoes'] = args.iter_memoria
        _salvar()
    return rel


# ---------------------------------------------------------------------------
# Saída
# ---------------------------------------------------------------------------

def _f(v, casas=1):
    if v is None:
        return 'n/m'
    if isinstance(v, float):
        return f'{v:.{casas}f}'
    return str(v)


def formatar_markdown(rel, versoes):
    et = rel['etapas']
    a = rel['args']
    m = rel.get('malha', {})
    cons = m.get('consolidacao', {})
    linhas = [
        f"# Benchmark RM OSM — {versoes['data']}", '',
        '| Item | Valor |', '|---|---|',
        f"| Data | {versoes['data']} |",
        f"| Máquina | {versoes['nproc']} CPUs; {_f(versoes['mem_gb'], 1)} GiB RAM; {versoes['cpu']} |",
        f"| Python / QGIS / GISBR | {versoes['python']} / {versoes['qgis']} / {versoes['gisbr']} |",
        f"| Recorte | {rel['area']['descricao']} |",
        f"| Overpass/consolidação | raio {a['raio_consolidacao_m']} m; cache origem na 2ª chamada: {m.get('cache_origem')} |",
        f"| Nós OSM / ways | {m.get('nos_osm')} / {m.get('ways')} |",
        f"| Consolidação nós | {cons.get('nos_antes')} -> {cons.get('nos_depois')} |",
        f"| Consolidação arcos | {cons.get('arcos_antes')} -> {cons.get('arcos_depois')} |",
        f"| Zonas | {a['zonas']} (grade {et['anchor_centroids'].get('grade')}); "
        f"{et['anchor_centroids']['zonas_nao_conectadas']} sem conector (max_dist {a['max_dist_m']} m) |",
        f"| Demanda | {rel['demanda']['modelo']}; total declarado {a['demanda_total']} veíc/h; "
        f"{rel['demanda']['pares']} pares |",
        f"| BFW (padrão do painel) | max_iter {a['max_iter']}, gap_tol {a['gap_tol']}; "
        f"orçamento {a['limite_bfw_s']} s; contração {'ligada' if a['contracao'] else 'desligada'} |",
        '', '| Etapa | Tempo (s) | Pico RSS (MiB) | Pico tracemalloc (MiB) | Observação |',
        '|---|---|---|---|---|']

    def lin(nome, chave, obs=''):
        e = et.get(chave)
        if not e or 'nao_medido' in e:
            linhas.append(f"| {nome} | n/m | n/m | n/m | {(e or {}).get('nao_medido', 'não executada')} |")
            return
        linhas.append(f"| {nome} | {_f(e.get('tempo_s'))} | {_f(e.get('rss_pico_mib'), 0)} | "
                      f"{_f(e.get('tracemalloc_pico_mib'), 0)} | {obs} |")

    def obs_dl(chave):
        e = et.get(chave) or {}
        ti = e.get('tempos_internos_s')
        if not ti:
            return ''
        return ', '.join(f'{k} {v:.1f}' for k, v in ti.items())

    sc = et.get('download_sem_cache') or {}
    extra = ''
    if 'tempo_sem_esperas_s' in sc:
        extra = (f"{len(rel.get('falhas_overpass', []))} tentativas falhas (servidor Overpass), "
                 f"espera total {rel.get('espera_overpass_s', 0)} s; sem esperas: "
                 f"{sc['tempo_sem_esperas_s']:.1f} s; ")
    lin('download sem cache', 'download_sem_cache', extra + obs_dl('download_sem_cache'))
    lin('download com cache', 'download_com_cache',
        obs_dl('download_com_cache') + ' (tracemalloc em passe separado)')
    lin('leitura da camada', 'leitura_camada', f"{et['leitura_camada']['n_feicoes']} feições")
    lin('build_network', 'build_network', f"{et['build_network']['arcos']} arcos dirigidos")
    ac = et['anchor_centroids']
    lin('anchor_centroids', 'anchor_centroids',
        f"{ac['arcos_reais']} arcos reais + {ac['conectores']} conectores; "
        f"classes proibidas {','.join(ac['classes_proibidas'])}")
    if 'contracao' in et:
        c = et['contracao']
        lin('contração', 'contracao',
            f"arcos {c['arcos_antes']} -> {c['arcos_depois']} ({c['nos_removidos']} nós removidos)")
    bg = et['build_graph']
    lin('build_graph', 'build_graph', f"{bg['arcos']} arcos, {bg['nos']} nós")
    b = et['bfw']
    linhas.append(
        f"| BFW ({b['status']}) | {_f(b['tempo_total_s'])} | {_f(b['rss_pico_mib'], 0)} | "
        f"{_f(b.get('tracemalloc_pico_mib'), 0)} | {b['iteracoes']} iterações; "
        f"iter média {_f(b['tempo_iter_medio_s'], 2)} s (1ª {_f(b['tempo_primeira_iter_s'], 2)}, "
        f"mín {_f(b['tempo_iter_min_s'], 2)}, máx {_f(b['tempo_iter_max_s'], 2)}); "
        f"gap final {b['gap_final']}; tracemalloc sobre {b.get('tracemalloc_iteracoes')} iterações |")
    return '\n'.join(linhas) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--recorte', choices=sorted(BBOX_RECORTES), default='rm',
                    help="'rm' (RMBH) ou 'bh' (município de Belo Horizonte).")
    ap.add_argument('--bbox', type=float, nargs=4, metavar=('XMIN', 'YMIN', 'XMAX', 'YMAX'),
                    help='bbox em EPSG:4674 (graus); substitui --recorte.')
    ap.add_argument('--sem-poligono', action='store_true',
                    help='não tenta o polígono da RM via GISBR; usa o bbox declarado.')
    ap.add_argument('--zonas', type=int, default=200, help='nº de zonas em grade (padrão 200).')
    ap.add_argument('--max-iter', type=int, default=MAX_ITER_PAINEL,
                    help='iterações BFW (padrão do painel: 500).')
    ap.add_argument('--gap-tol', type=float, default=GAP_TOL_PAINEL,
                    help='tolerância de gap (padrão do painel: 1e-4).')
    ap.add_argument('--limite-bfw-s', type=float, default=1800.0,
                    help='orçamento de tempo do BFW em segundos (padrão 1800).')
    ap.add_argument('--contracao', dest='contracao', action='store_true', default=True,
                    help='contrai nós de grau 2 (padrão do painel: ligada).')
    ap.add_argument('--sem-contracao', dest='contracao', action='store_false')
    ap.add_argument('--raio-consolidacao-m', type=float, default=20.0)
    ap.add_argument('--max-dist-m', type=float, default=MAX_DIST_PAINEL_M,
                    help='distância máx. centróide-link (padrão do painel: 5000 m).')
    ap.add_argument('--classes-proibidas', default=CLASSES_PROIBIDAS_PADRAO)
    ap.add_argument('--n-conectores', type=int, default=1)
    ap.add_argument('--demanda-total', type=float, default=150000.0,
                    help='demanda gravitacional total em veíc/h (padrão 150000).')
    ap.add_argument('--cache-dir', default=CACHE_PADRAO)
    ap.add_argument('--tentativas-overpass', type=int, default=6,
                    help='tentativas do download (o GISBR não tenta o próximo mirror após '
                         'erro do servidor com HTTP 200); espera 30 s * 2^n, máx. 300 s.')
    ap.add_argument('--limpar-cache', action='store_true',
                    help='apaga o cache do benchmark antes (necessário p/ medir "sem cache").')
    ap.add_argument('--sem-tracemalloc', dest='tracemalloc', action='store_false', default=True,
                    help='pula os passes de tracemalloc (mais rápido).')
    ap.add_argument('--iter-memoria', type=int, default=3,
                    help='iterações BFW do passe de tracemalloc (padrão 3).')
    ap.add_argument('--gisbr', default=GISBR_PADRAO, help='raiz do repo do GISBR.')
    ap.add_argument('--saida-json', default=None)
    ap.add_argument('--saida-md', default=None)
    args = ap.parse_args()

    rel = executar(args)

    from qgis.core import Qgis
    versoes = {
        'data': datetime.date.today().isoformat(),
        'nproc': os.cpu_count(),
        'mem_gb': _memoria_gb(),
        'cpu': _modelo_cpu(),
        'python': platform.python_version(),
        'qgis': Qgis.version(),
        'gisbr': _versao_gisbr(args.gisbr),
    }
    texto = formatar_markdown(rel, versoes)
    print('\n' + texto)
    if args.saida_md:
        with open(args.saida_md, 'w', encoding='utf-8') as fh:
            fh.write(texto)


if __name__ == '__main__':
    main()
