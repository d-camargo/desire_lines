#!/usr/bin/env python3
# coding=utf-8
"""Benchmark de desempenho e memória em rede grande — perfil OSM (sem QGIS).

Gera uma grade bidirecional sintética parametrizável com cadeias de nós de
grau 2 entre interseções (perfil típico de malhas OSM urbanas; padrão:
123×123 interseções com 5 segmentos por corredor = 150.060 links / 300.120
arcos dirigidos reais e 120.048 nós intermediários de grau 2), zonas em grade
e matriz OD sintética, e mede tempo de parede (sem overhead de `tracemalloc`)
e pico de memória (`tracemalloc`, em passe dedicado por etapa) de:

- ``network.build_network``;
- ``network.anchor_centroids``;
- ``graph.build_graph``;
- 1 Dijkstra completo (``Graph.shortest_paths`` a partir da zona 0);
- 1 iteração BFW completa (iteração 4, direção ``'bfw'``, com VDF + AoN +
  derivada + coeficientes BFW + busca linear + atualização de fluxos).

Imprime os dados da máquina, data, versão do Python, tamanho da rede e tabela
Markdown para registro em ``docs/referencia/metodos.md`` §5 e
``docs/referencia/metodos.en.md`` §5.

Uso (da raiz do repo, sem internet e sem QGIS):
    python3 scripts/bench_rede_grande.py
"""

import argparse
import datetime
import gc
import os
import platform
import sys
import time
import tracemalloc

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from desire_lines.traffic.assignment import assign  # noqa: E402
from desire_lines.traffic.contracao import contrair  # noqa: E402
from desire_lines.traffic.graph import build_graph  # noqa: E402
from desire_lines.traffic.network import (  # noqa: E402
    VIRTUAL_SCOPES, anchor_centroids, build_network,
)

LADO_PADRAO = 123
SEGMENTOS_PADRAO = 5
ESPACAMENTO_SUBLINK_M = 100.0
PASSO_ARTERIAL = 4
ZONAS_LADO_PADRAO = 4
DEMANDA_PAR_VPH = 200.0
MIB = 1024.0 * 1024.0


def gerar_grade_osm(
    lado=LADO_PADRAO,
    segmentos=SEGMENTOS_PADRAO,
    espacamento_sublink_m=ESPACAMENTO_SUBLINK_M,
    zonas_lado=ZONAS_LADO_PADRAO,
    demanda_par=DEMANDA_PAR_VPH,
):
    """Gera feições OSM sintéticas em grade com cadeias de nós de grau 2, zonas e OD.

    Cada corredor entre duas interseções adjacentes é subdividido em
    ``segmentos`` links com os mesmos atributos funcionais (produzindo
    ``segmentos - 1`` nós intermediários de grau 2 por corredor). Corredores
    múltiplos de ``PASSO_ARTERIAL`` recebem classe ``'secondary'`` (2 faixas,
    60 km/h) e os demais ``'tertiary'`` (1 faixa, 40 km/h), todos mão dupla.

    Returns:
        tuple: ``(feicoes, centroides, od_pairs, meta)``
    """
    if lado < 2:
        raise ValueError(f"lado deve ser >= 2 (recebido: {lado}).")
    if segmentos < 1:
        raise ValueError(f"segmentos deve ser >= 1 (recebido: {segmentos}).")
    if espacamento_sublink_m <= 0.0:
        raise ValueError(
            f"espacamento_sublink_m deve ser > 0 (recebido: {espacamento_sublink_m})."
        )
    if zonas_lado < 2:
        raise ValueError(f"zonas_lado deve ser >= 2 (recebido: {zonas_lado}).")
    if demanda_par <= 0.0:
        raise ValueError(f"demanda_par deve ser > 0 (recebido: {demanda_par}).")

    sub = float(espacamento_sublink_m)
    esp = sub * segmentos

    def _attrs_corredor(idx_linha):
        if idx_linha % PASSO_ARTERIAL == 0:
            return {
                'classe_funcional': 'secondary',
                'lanes': 2,
                'vel_livre': 60.0,
                'mao_unica': False,
            }
        return {
            'classe_funcional': 'tertiary',
            'lanes': 1,
            'vel_livre': 40.0,
            'mao_unica': False,
        }

    feicoes = []
    link_id = 0

    # Corredores horizontais
    for j in range(lado):
        y = j * esp
        attrs = _attrs_corredor(j)
        for i in range(lado - 1):
            x_base = i * esp
            for s in range(segmentos):
                link_id += 1
                x0 = x_base + s * sub
                x1 = x0 + sub
                feicoes.append({
                    'link_id': link_id,
                    'geometry': [(x0, y), (x1, y)],
                    'attributes': attrs,
                })

    # Corredores verticais
    for i in range(lado):
        x = i * esp
        attrs = _attrs_corredor(i)
        for j in range(lado - 1):
            y_base = j * esp
            for s in range(segmentos):
                link_id += 1
                y0 = y_base + s * sub
                y1 = y0 + sub
                feicoes.append({
                    'link_id': link_id,
                    'geometry': [(x, y0), (x, y1)],
                    'attributes': attrs,
                })

    # Zonas distribuídas uniformemente em grade (deslocamento interior ao 1º sub-link
    # para exercitar projeção e divisão de link sem ambiguidade em anchor_centroids).
    margem = max(0, (lado - 1) // (2 * zonas_lado))
    span = (lado - 1) - 2 * margem
    if span >= zonas_lado - 1:
        indices = [
            margem + round(z * span / (zonas_lado - 1))
            for z in range(zonas_lado)
        ]
    else:
        indices = [
            round(z * (lado - 1) / (zonas_lado - 1))
            for z in range(zonas_lado)
        ]

    centroides = []
    for ni in indices:
        dx = 0.3 * sub if ni < lado - 1 else -0.3 * sub
        for nj in indices:
            dy = 0.1 * sub if nj < lado - 1 else -0.1 * sub
            centroides.append((ni * esp + dx, nj * esp + dy))

    n_zonas = len(centroides)
    od_pairs = [
        (o, d, float(demanda_par))
        for o in range(n_zonas)
        for d in range(n_zonas)
        if o != d
    ]

    n_intersecoes = lado * lado
    n_corredores = 2 * lado * (lado - 1)
    n_nos_grau2 = n_corredores * (segmentos - 1)
    n_nos_totais = n_intersecoes + n_nos_grau2

    meta = {
        'lado': lado,
        'segmentos': segmentos,
        'espacamento_sublink_m': sub,
        'espacamento_intersecao_m': esp,
        'n_intersecoes': n_intersecoes,
        'n_corredores': n_corredores,
        'n_nos_grau2_intermediarios': n_nos_grau2,
        'n_nos_grade': n_nos_totais,
        'n_feicoes': len(feicoes),
        'n_zonas': n_zonas,
        'n_pares_od': len(od_pairs),
        'demanda_par': float(demanda_par),
    }
    return feicoes, centroides, od_pairs, meta


def _medir_tempo(fn):
    """Executa ``fn()`` sem `tracemalloc` e devolve ``(resultado, segundos)``."""
    gc.collect()
    t0 = time.perf_counter()
    res = fn()
    dt = time.perf_counter() - t0
    return res, dt


def _medir_pico_memoria(fn):
    """Executa ``fn()`` sob `tracemalloc` e devolve ``(resultado, pico_mib)``."""
    gc.collect()
    tracemalloc.start()
    try:
        res = fn()
        _atual, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return res, pico / MIB


def _rodar_bfw_iteracao(graph, arcs, od_pairs, zone_node, max_iter=4, medir_mem=False):
    """Executa ``max_iter`` iterações de BFW e mede tempo ou pico de memória da última.

    Quando ``medir_mem=True``, inicia ``tracemalloc`` antes de ``assign`` e chama
    ``tracemalloc.reset_peak()`` ao fim da penúltima iteração: o pico devolvido
    reflete o estado ativo do BFW somado às alocações da última iteração.
    """
    marcas = [time.perf_counter()]
    pico_bytes = None

    def _progresso(it, mx):
        nonlocal pico_bytes
        marcas.append(time.perf_counter())
        if medir_mem:
            if it == mx - 1:
                tracemalloc.reset_peak()
            elif it == mx:
                _atual, pico_bytes = tracemalloc.get_traced_memory()

    gc.collect()
    if medir_mem:
        tracemalloc.start()
    try:
        _flows, hist, stats = assign(
            graph,
            arcs=arcs,
            od_pairs=od_pairs,
            zone_node=zone_node,
            method='bfw',
            max_iter=max_iter,
            gap_tol=0.0,
            progress=_progresso,
        )
    finally:
        if medir_mem:
            tracemalloc.stop()

    if len(marcas) < max_iter + 1:
        raise RuntimeError(
            f"Esperadas {max_iter} iterações no BFW, obtidas {len(marcas) - 1}."
        )
    if stats.get('unreachable', 0) != 0:
        raise RuntimeError(
            f"Pares inalcançáveis no BFW: {stats['unreachable']}."
        )

    tempos = [marcas[i + 1] - marcas[i] for i in range(max_iter)]
    return {
        'tempo_iter_s': tempos[-1],
        'tempos_s': tempos,
        'pico_mib': (pico_bytes / MIB) if pico_bytes is not None else None,
        'direcao': hist[-1].get('direcao'),
        'allocated': stats['allocated'],
    }


def _modelo_cpu():
    """Lê o nome da CPU em ``/proc/cpuinfo`` (Linux) ou cai para ``platform.processor()``."""
    try:
        with open('/proc/cpuinfo', 'r', encoding='utf-8') as fh:
            for linha in fh:
                if linha.startswith('model name'):
                    return linha.split(':', 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def _memoria_gb():
    """Lê a memória total do sistema em GiB em ``/proc/meminfo`` (Linux)."""
    try:
        with open('/proc/meminfo', 'r', encoding='utf-8') as fh:
            for linha in fh:
                if linha.startswith('MemTotal:'):
                    kb = int(linha.split()[1])
                    return kb / (1024.0 * 1024.0)
    except (OSError, ValueError, IndexError):
        pass
    return None


def executar_benchmark(
    lado=LADO_PADRAO,
    segmentos=SEGMENTOS_PADRAO,
    espacamento_sublink_m=ESPACAMENTO_SUBLINK_M,
    zonas_lado=ZONAS_LADO_PADRAO,
    demanda_par=DEMANDA_PAR_VPH,
):
    """Executa todas as medições de tempo e pico de memória e devolve o relatório."""
    feicoes, centroides, od_pairs, meta = gerar_grade_osm(
        lado=lado,
        segmentos=segmentos,
        espacamento_sublink_m=espacamento_sublink_m,
        zonas_lado=zonas_lado,
        demanda_par=demanda_par,
    )
    max_dist_m = meta['espacamento_intersecao_m']

    # 1. build_network
    arcs_raw, t_build_net = _medir_tempo(lambda: build_network(feicoes))
    n_arcos_reais_brutos = len(arcs_raw)
    del arcs_raw
    arcs_raw, mem_build_net = _medir_pico_memoria(lambda: build_network(feicoes))
    del feicoes
    gc.collect()

    # 2. anchor_centroids
    anc_res, t_anchor = _medir_tempo(
        lambda: anchor_centroids(arcs_raw, centroides, max_dist_m=max_dist_m)
    )
    del anc_res
    anc_res, mem_anchor = _medir_pico_memoria(
        lambda: anchor_centroids(arcs_raw, centroides, max_dist_m=max_dist_m)
    )
    net_arcs, conn_arcs, zone_node, report = anc_res
    if report['unconnected']:
        raise RuntimeError(f"Zonas desconectadas em anchor_centroids: {report['unconnected']}")
    if report['fallback']:
        raise RuntimeError(f"Fallback inesperado em anchor_centroids: {report['fallback']}")

    arcs_all = net_arcs + conn_arcs
    n_arcos_reais = len(net_arcs)
    n_conectores = len(conn_arcs)
    del arcs_raw, net_arcs, conn_arcs, anc_res
    gc.collect()

    # 3. build_graph
    graph, t_build_graph = _medir_tempo(lambda: build_graph(arcs_all))
    del graph
    graph, mem_build_graph = _medir_pico_memoria(lambda: build_graph(arcs_all))
    n_nos_grafo = len(graph.adjacency)

    # 4. 1 Dijkstra completo (a partir da zona 0)
    origem = zone_node[0]
    (dist, _pred), t_dijkstra = _medir_tempo(lambda: graph.shortest_paths(origem))
    faltando = [z for z, no in zone_node.items() if no not in dist]
    if faltando:
        raise RuntimeError(f"Zonas inalcançáveis no Dijkstra: {faltando}")
    del dist, _pred
    (dist, _pred), mem_dijkstra = _medir_pico_memoria(lambda: graph.shortest_paths(origem))
    del dist, _pred
    gc.collect()

    # 5. 1 iteração BFW (iteração 4, direção 'bfw')
    bfw_t = _rodar_bfw_iteracao(graph, arcs_all, od_pairs, zone_node, max_iter=4, medir_mem=False)
    bfw_m = _rodar_bfw_iteracao(graph, arcs_all, od_pairs, zone_node, max_iter=4, medir_mem=True)

    # 6. Com contração (decisão 8): contrair + build_graph + 1 iteração BFW
    # na malha contraída; nós das zonas e pontas de arcos virtuais protegidos
    # (mesma regra do painel).
    protegidos = set(zone_node.values())
    for arc in arcs_all:
        if arc.scope in VIRTUAL_SCOPES:
            protegidos.add(arc.from_node)
            protegidos.add(arc.to_node)
    (arcs_c, mapa), t_contrair = _medir_tempo(
        lambda: contrair(arcs_all, nos_protegidos=protegidos))
    del arcs_c, mapa
    (arcs_c, mapa), mem_contrair = _medir_pico_memoria(
        lambda: contrair(arcs_all, nos_protegidos=protegidos))
    graph_c, t_graph_c = _medir_tempo(lambda: build_graph(arcs_c))
    del graph_c
    graph_c, mem_graph_c = _medir_pico_memoria(lambda: build_graph(arcs_c))
    n_nos_grafo_c = len(graph_c.adjacency)
    (dist, _pred), t_dijkstra_c = _medir_tempo(lambda: graph_c.shortest_paths(origem))
    del dist, _pred
    (dist, _pred), mem_dijkstra_c = _medir_pico_memoria(
        lambda: graph_c.shortest_paths(origem))
    del dist, _pred
    gc.collect()
    bfw_ct = _rodar_bfw_iteracao(
        graph_c, arcs_c, od_pairs, zone_node, max_iter=4, medir_mem=False)
    bfw_cm = _rodar_bfw_iteracao(
        graph_c, arcs_c, od_pairs, zone_node, max_iter=4, medir_mem=True)

    meta.update({
        'n_arcos_contraidos': len(arcs_c),
        'n_nos_grafo_contraido': n_nos_grafo_c,
        'n_nos_removidos': mapa['nos_removidos'],
        'n_arcos_reais_brutos': n_arcos_reais_brutos,
        'n_arcos_reais': n_arcos_reais,
        'n_conectores': n_conectores,
        'n_arcos_totais': len(arcs_all),
        'n_nos_grafo': n_nos_grafo,
        'bfw_direcao': bfw_t['direcao'],
        'bfw_tempos_s': bfw_t['tempos_s'],
    })
    medicoes = {
        'build_network': {'tempo_s': t_build_net, 'pico_mib': mem_build_net},
        'anchor_centroids': {'tempo_s': t_anchor, 'pico_mib': mem_anchor},
        'build_graph': {'tempo_s': t_build_graph, 'pico_mib': mem_build_graph},
        'dijkstra': {'tempo_s': t_dijkstra, 'pico_mib': mem_dijkstra},
        'bfw_iter': {'tempo_s': bfw_t['tempo_iter_s'], 'pico_mib': bfw_m['pico_mib']},
        'contrair': {'tempo_s': t_contrair, 'pico_mib': mem_contrair},
        'build_graph_c': {'tempo_s': t_graph_c, 'pico_mib': mem_graph_c},
        'dijkstra_c': {'tempo_s': t_dijkstra_c, 'pico_mib': mem_dijkstra_c},
        'bfw_iter_c': {
            'tempo_s': bfw_ct['tempo_iter_s'], 'pico_mib': bfw_cm['pico_mib']},
    }
    return meta, medicoes


def main():
    parser = argparse.ArgumentParser(
        description='Benchmark de rede grande — perfil OSM (sem internet, sem QGIS).'
    )
    parser.add_argument(
        '--lado', type=int, default=LADO_PADRAO,
        help='Número de interseções por lado da grade (padrão: 123 -> 300.120 arcos reais).',
    )
    parser.add_argument(
        '--segmentos', type=int, default=SEGMENTOS_PADRAO,
        help='Sub-links por corredor entre interseções (padrão: 5 -> 4 nós de grau 2 por corredor).',
    )
    parser.add_argument(
        '--espacamento-sublink', type=float, default=ESPACAMENTO_SUBLINK_M,
        help='Comprimento de cada sub-link em metros (padrão: 100.0).',
    )
    parser.add_argument(
        '--zonas-lado', type=int, default=ZONAS_LADO_PADRAO,
        help='Número de zonas por lado da grade OD (padrão: 4 -> 16 zonas).',
    )
    parser.add_argument(
        '--demanda', type=float, default=DEMANDA_PAR_VPH,
        help='Demanda por par OD em veíc/h (padrão: 200.0).',
    )
    args = parser.parse_args()

    meta, med = executar_benchmark(
        lado=args.lado,
        segmentos=args.segmentos,
        espacamento_sublink_m=args.espacamento_sublink,
        zonas_lado=args.zonas_lado,
        demanda_par=args.demanda,
    )

    hoje = datetime.date.today().isoformat()
    cpu = _modelo_cpu()
    ncpus = os.cpu_count() or 1
    mem_gb = _memoria_gb()
    mem_txt = f'{mem_gb:.1f} GiB RAM' if mem_gb is not None else 'RAM n/d'
    py_ver = platform.python_version()
    sistema = f'{platform.system()} {platform.release()} ({platform.machine()})'

    pct_grau2 = 100.0 * meta['n_nos_grau2_intermediarios'] / meta['n_nos_grade']

    print(f'Data: {hoje}')
    print(f'Máquina: {cpu} ({ncpus} vCPU, {mem_txt}), {sistema}, Python {py_ver}')
    print(
        f'Rede: grade {meta["lado"]}x{meta["lado"]} interseções '
        f'({meta["n_intersecoes"]} interseções, '
        f'{meta["segmentos"]} segmentos/corredor -> '
        f'{meta["n_nos_grau2_intermediarios"]} nós intermediários de grau 2 '
        f'[{pct_grau2:.1f}% dos {meta["n_nos_grade"]} nós da grade]), '
        f'{meta["n_feicoes"]} feições -> {meta["n_arcos_reais_brutos"]} arcos dirigidos '
        f'({meta["n_arcos_reais"]} reais pós-ancoragem + {meta["n_conectores"]} conectores '
        f'= {meta["n_arcos_totais"]} arcos no grafo, {meta["n_nos_grafo"]} nós no grafo), '
        f'{meta["n_zonas"]} zonas ({meta["n_pares_od"]} pares OD a {meta["demanda_par"]:g} veíc/h)'
    )
    print()
    print('| Etapa | Tempo (s) | Pico de memória (`tracemalloc`, MiB) |')
    print('|---|---:|---:|')
    linhas = [
        ('`build_network`', med['build_network']),
        ('`anchor_centroids`', med['anchor_centroids']),
        ('`build_graph`', med['build_graph']),
        ('1 Dijkstra (`shortest_paths`)', med['dijkstra']),
        (
            f'1 iteração BFW (it. 4, dir. `{meta["bfw_direcao"]}`)',
            med['bfw_iter'],
        ),
    ]
    for nome, vals in linhas:
        print(f'| {nome} | {vals["tempo_s"]:.2f} | {vals["pico_mib"]:.1f} |')
    print()
    print(
        f'Com contração: {meta["n_arcos_totais"]} -> {meta["n_arcos_contraidos"]} arcos, '
        f'{meta["n_nos_grafo"]} -> {meta["n_nos_grafo_contraido"]} nós no grafo '
        f'({meta["n_nos_removidos"]} nós removidos)'
    )
    print('| Etapa (com contração) | Tempo (s) | Pico de memória (`tracemalloc`, MiB) |')
    print('|---|---:|---:|')
    for nome, chave in (
        ('`contrair`', 'contrair'),
        ('`build_graph` (contraído)', 'build_graph_c'),
        ('1 Dijkstra (contraído)', 'dijkstra_c'),
        ('1 iteração BFW (contraído)', 'bfw_iter_c'),
    ):
        vals = med[chave]
        print(f'| {nome} | {vals["tempo_s"]:.2f} | {vals["pico_mib"]:.1f} |')
    print()
    print(
        'Tempos BFW por iteração (s, sem tracemalloc): '
        f'{[round(t, 3) for t in meta["bfw_tempos_s"]]}'
    )


if __name__ == '__main__':
    main()
