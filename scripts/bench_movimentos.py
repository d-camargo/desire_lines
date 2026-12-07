#!/usr/bin/env python3
# coding=utf-8
"""Benchmark da expansão seletiva de interseções (`traffic/movimentos.py`, A3/A10).

Gera uma grade bidirecional sintética no tamanho documentado em `metodos.md` §5
(~50 mil arcos direcionados; padrão 112x112 nós = 49.728 arcos reais), aplica
controle `semaforo` a **todos** os nós da grade (pior caso da expansão) nos dois
modos — penalidade fixa (`atraso_fluxo=False`) e com aproximações Akçelik
(`atraso_fluxo=True`) — e mede:

- o tempo de `movimentos.expandir` e a contagem de arcos/nós nos três cenários;
- o tempo de `build_graph` nos três cenários;
- o tempo de **uma iteração completa** de BFW (iteração 4, direção `'bfw'`, com
  VDF + AoN + derivada + coeficientes BFW + busca linear) e de SUE (iteração 2,
  com VDF + Dial + atualização MSA, `theta = 1,0`) na rede expandida (penalidade
  fixa e com aproximações Akçelik) contra a rede sem expansão.

Imprime os dados da máquina, a data e tabela Markdown para registro em
`docs/referencia/metodos.md` §5.

Uso (da raiz do repo, com o Python do QGIS):
    python3 scripts/bench_movimentos.py
"""

import argparse
import datetime
import os
import platform
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from desire_lines.traffic.assignment import assign  # noqa: E402
from desire_lines.traffic.graph import build_graph  # noqa: E402
from desire_lines.traffic.movimentos import expandir  # noqa: E402
from desire_lines.traffic.network import (  # noqa: E402
    Arc,
    CONNECTOR_CAPACITY_VPH,
    CONNECTOR_FFS_KMH,
    CONNECTOR_LINK_ID,
    MOVIMENTO_SCOPE,
    calculate_free_flow_time,
)

LADO_PADRAO = 112
ESPACAMENTO_M = 500.0
VEL_LIVRE_KMH = 60.0
CAPACIDADE_VPH = 1800.0
ZONAS_LADO_PADRAO = 4
DEMANDA_PAR_VPH = 200.0
THETA_SUE_PADRAO = 1.0


def gerar_grade(lado=LADO_PADRAO, zonas_lado=ZONAS_LADO_PADRAO, demanda_par=DEMANDA_PAR_VPH):
    """Constrói grade bidirecional `lado x lado` com conectores de centróide e matriz OD.

    Returns:
        tuple: ``(arcs_base, nos_grade, zone_node, od_pairs, n_arcos_reais, n_conectores)``
    """
    t0_link = calculate_free_flow_time(ESPACAMENTO_M, VEL_LIVRE_KMH)
    nos_grade = [
        (float(i * ESPACAMENTO_M), float(j * ESPACAMENTO_M))
        for i in range(lado)
        for j in range(lado)
    ]

    arcs_reais = []
    link_id = 0
    for i in range(lado):
        for j in range(lado):
            u = (float(i * ESPACAMENTO_M), float(j * ESPACAMENTO_M))
            if i + 1 < lado:
                v = (float((i + 1) * ESPACAMENTO_M), float(j * ESPACAMENTO_M))
                link_id += 1
                arcs_reais.append(Arc(
                    (link_id, 'fw'), link_id, u, v,
                    ESPACAMENTO_M, t0_link, CAPACIDADE_VPH, 'urbano',
                    {}, {}, [u, v], True,
                ))
                arcs_reais.append(Arc(
                    (link_id, 'bw'), link_id, v, u,
                    ESPACAMENTO_M, t0_link, CAPACIDADE_VPH, 'urbano',
                    {}, {}, [v, u], False,
                ))
            if j + 1 < lado:
                v = (float(i * ESPACAMENTO_M), float((j + 1) * ESPACAMENTO_M))
                link_id += 1
                arcs_reais.append(Arc(
                    (link_id, 'fw'), link_id, u, v,
                    ESPACAMENTO_M, t0_link, CAPACIDADE_VPH, 'urbano',
                    {}, {}, [u, v], True,
                ))
                arcs_reais.append(Arc(
                    (link_id, 'bw'), link_id, v, u,
                    ESPACAMENTO_M, t0_link, CAPACIDADE_VPH, 'urbano',
                    {}, {}, [v, u], False,
                ))

    passo = max(1, lado // zonas_lado)
    nos_zonas = []
    for zi in range(zonas_lado):
        for zj in range(zonas_lado):
            ni = min(lado - 1, zi * passo + passo // 2)
            nj = min(lado - 1, zj * passo + passo // 2)
            nos_zonas.append((float(ni * ESPACAMENTO_M), float(nj * ESPACAMENTO_M)))

    dist_conn_m = 10.0
    t_conn = calculate_free_flow_time(dist_conn_m, CONNECTOR_FFS_KMH)
    zone_node = {}
    conn_arcs = []
    for z, no in enumerate(nos_zonas):
        zn = (CONNECTOR_LINK_ID, z)
        zone_node[z] = zn
        conn_arcs.append(Arc(
            (f'{CONNECTOR_LINK_ID}-{z}', 'fw'), CONNECTOR_LINK_ID, zn, no,
            dist_conn_m, t_conn, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID,
            {}, {}, [no, no], True,
        ))
        conn_arcs.append(Arc(
            (f'{CONNECTOR_LINK_ID}-{z}', 'bw'), CONNECTOR_LINK_ID, no, zn,
            dist_conn_m, t_conn, CONNECTOR_CAPACITY_VPH, CONNECTOR_LINK_ID,
            {}, {}, [no, no], False,
        ))

    n_zonas = len(nos_zonas)
    od_pairs = [
        (o, d, float(demanda_par))
        for o in range(n_zonas)
        for d in range(n_zonas)
        if o != d
    ]
    return arcs_reais + conn_arcs, nos_grade, zone_node, od_pairs, len(arcs_reais), len(conn_arcs)


def medir_iteracao(graph, arcs, od_pairs, zone_node, method, max_iter, theta=None):
    """Executa `max_iter` iterações e devolve o tempo da última iteração + metadados."""
    marcas = [time.perf_counter()]

    def _progresso(_it, _mx):
        marcas.append(time.perf_counter())

    _flows, hist, stats = assign(
        graph,
        arcs=arcs,
        od_pairs=od_pairs,
        zone_node=zone_node,
        method=method,
        max_iter=max_iter,
        gap_tol=0.0,
        theta=theta,
        progress=_progresso,
    )
    if len(marcas) < max_iter + 1:
        raise RuntimeError(
            f"Esperadas {max_iter} iterações em {method}, obtidas {len(marcas) - 1}."
        )
    if stats.get('unreachable', 0) != 0:
        raise RuntimeError(
            f"Pares inalcançáveis em {method}: {stats['unreachable']}."
        )
    tempos = [marcas[i + 1] - marcas[i] for i in range(max_iter)]
    return {
        'tempo_iter_s': tempos[-1],
        'tempos_s': tempos,
        'direcao': hist[-1].get('direcao'),
        'allocated': stats['allocated'],
    }


def _modelo_cpu():
    """Lê o nome da CPU em `/proc/cpuinfo` (Linux) ou cai para `platform.processor()`."""
    try:
        with open('/proc/cpuinfo', 'r', encoding='utf-8') as fh:
            for linha in fh:
                if linha.startswith('model name'):
                    return linha.split(':', 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def _memoria_gb():
    """Lê a memória total do sistema em GiB em `/proc/meminfo` (Linux)."""
    try:
        with open('/proc/meminfo', 'r', encoding='utf-8') as fh:
            for linha in fh:
                if linha.startswith('MemTotal:'):
                    kb = int(linha.split()[1])
                    return kb / (1024.0 * 1024.0)
    except (OSError, ValueError, IndexError):
        pass
    return None


def main():
    parser = argparse.ArgumentParser(description='Benchmark da expansão de interseções (A3/A10).')
    parser.add_argument('--lado', type=int, default=LADO_PADRAO,
                        help='Número de nós por lado da grade (padrão: 112 -> 49.728 arcos reais).')
    parser.add_argument('--zonas-lado', type=int, default=ZONAS_LADO_PADRAO,
                        help='Número de zonas por lado da grade OD (padrão: 4 -> 16 zonas).')
    parser.add_argument('--demanda', type=float, default=DEMANDA_PAR_VPH,
                        help='Demanda por par OD em veíc/h (padrão: 200).')
    parser.add_argument('--theta', type=float, default=THETA_SUE_PADRAO,
                        help='Parâmetro theta (1/min) do SUE (padrão: 1.0).')
    args = parser.parse_args()

    arcs_base, nos_grade, zone_node, od_pairs, n_reais, n_conn = gerar_grade(
        lado=args.lado, zonas_lado=args.zonas_lado, demanda_par=args.demanda,
    )
    controles = {no: 'semaforo' for no in nos_grade}

    t0 = time.perf_counter()
    arcs_exp, avisos = expandir(arcs_base, controles=controles)
    t_expandir = time.perf_counter() - t0
    if avisos:
        raise RuntimeError(f"Avisos inesperados em expandir: {avisos[:3]}")

    t0 = time.perf_counter()
    arcs_akc, avisos_akc = expandir(arcs_base, controles=controles, atraso_fluxo=True)
    t_expandir_akc = time.perf_counter() - t0
    if avisos_akc:
        raise RuntimeError(
            f"Avisos inesperados em expandir (atraso_fluxo=True): {avisos_akc[:3]}"
        )

    n_movs = sum(1 for a in arcs_exp if a.scope == MOVIMENTO_SCOPE)
    n_aprox_akc = sum(
        1 for a in arcs_akc
        if a.scope == MOVIMENTO_SCOPE and a.params.get('movimento') == 'aproximacao'
    )
    n_movs_akc = sum(
        1 for a in arcs_akc
        if a.scope == MOVIMENTO_SCOPE and a.params.get('movimento') != 'aproximacao'
    )

    t0 = time.perf_counter()
    g_base = build_graph(arcs_base)
    t_grafo_base = time.perf_counter() - t0

    t0 = time.perf_counter()
    g_exp = build_graph(arcs_exp)
    t_grafo_exp = time.perf_counter() - t0

    t0 = time.perf_counter()
    g_akc = build_graph(arcs_akc)
    t_grafo_akc = time.perf_counter() - t0

    # BFW: iteração 4 executa a direção biconjugada ('bfw');
    # SUE: iteração 2 executa uma iteração completa (VDF + Dial + MSA).
    bfw_base = medir_iteracao(g_base, arcs_base, od_pairs, zone_node, 'bfw', max_iter=4)
    bfw_exp = medir_iteracao(g_exp, arcs_exp, od_pairs, zone_node, 'bfw', max_iter=4)
    bfw_akc = medir_iteracao(g_akc, arcs_akc, od_pairs, zone_node, 'bfw', max_iter=4)
    sue_base = medir_iteracao(
        g_base, arcs_base, od_pairs, zone_node, 'sue', max_iter=2, theta=args.theta,
    )
    sue_exp = medir_iteracao(
        g_exp, arcs_exp, od_pairs, zone_node, 'sue', max_iter=2, theta=args.theta,
    )
    sue_akc = medir_iteracao(
        g_akc, arcs_akc, od_pairs, zone_node, 'sue', max_iter=2, theta=args.theta,
    )

    hoje = datetime.date.today().isoformat()
    cpu = _modelo_cpu()
    ncpus = os.cpu_count() or 1
    mem_gb = _memoria_gb()
    mem_txt = f'{mem_gb:.1f} GiB RAM' if mem_gb is not None else 'RAM n/d'
    py_ver = platform.python_version()
    sistema = f'{platform.system()} {platform.release()} ({platform.machine()})'

    print(f'Data: {hoje}')
    print(f'Máquina: {cpu} ({ncpus} vCPU, {mem_txt}), {sistema}, Python {py_ver}')
    print(
        f'Grade: {args.lado}x{args.lado} nós ({len(nos_grade)} interseções, todas sob `semaforo`), '
        f'{n_reais} arcos reais, {len(zone_node)} zonas ({n_conn} conectores, {len(od_pairs)} pares OD)'
    )
    print()
    print(
        '| Grandeza | Sem expansão | Com expansão (`semaforo` em 100% dos nós) '
        '| Com expansão + aproximações Akçelik | Fator vs. base (fixa / Akçelik) |'
    )
    print('|---|---|---|---|---|')
    print(
        f'| Arcos totais (reais + conectores + movimentos + aproximações) '
        f'| {len(arcs_base)} ({n_reais} + {n_conn} + 0 + 0) '
        f'| {len(arcs_exp)} ({n_reais} + {n_conn} + {n_movs} + 0) '
        f'| {len(arcs_akc)} ({n_reais} + {n_conn} + {n_movs_akc} + {n_aprox_akc}) '
        f'| {len(arcs_exp) / len(arcs_base):.2f}x / {len(arcs_akc) / len(arcs_base):.2f}x |'
    )
    print(
        f'| Nós no grafo | {len(g_base.adjacency)} | {len(g_exp.adjacency)} '
        f'| {len(g_akc.adjacency)} '
        f'| {len(g_exp.adjacency) / len(g_base.adjacency):.2f}x / '
        f'{len(g_akc.adjacency) / len(g_base.adjacency):.2f}x |'
    )
    print(
        f'| `movimentos.expandir` | — | {t_expandir:.2f} s | {t_expandir_akc:.2f} s '
        f'| — ({t_expandir_akc / t_expandir:.2f}x vs. fixa) |'
    )
    print(
        f'| `build_graph` | {t_grafo_base:.2f} s | {t_grafo_exp:.2f} s | {t_grafo_akc:.2f} s '
        f'| {t_grafo_exp / t_grafo_base:.2f}x / {t_grafo_akc / t_grafo_base:.2f}x |'
    )
    print(
        f'| 1 iteração BFW (it. 4, dir. `{bfw_base["direcao"]}`/`{bfw_exp["direcao"]}`/`{bfw_akc["direcao"]}`) '
        f'| {bfw_base["tempo_iter_s"]:.2f} s | {bfw_exp["tempo_iter_s"]:.2f} s '
        f'| {bfw_akc["tempo_iter_s"]:.2f} s '
        f'| {bfw_exp["tempo_iter_s"] / bfw_base["tempo_iter_s"]:.2f}x / '
        f'{bfw_akc["tempo_iter_s"] / bfw_base["tempo_iter_s"]:.2f}x |'
    )
    print(
        f'| 1 iteração SUE (it. 2, theta={args.theta:g}) '
        f'| {sue_base["tempo_iter_s"]:.2f} s | {sue_exp["tempo_iter_s"]:.2f} s '
        f'| {sue_akc["tempo_iter_s"]:.2f} s '
        f'| {sue_exp["tempo_iter_s"] / sue_base["tempo_iter_s"]:.2f}x / '
        f'{sue_akc["tempo_iter_s"] / sue_base["tempo_iter_s"]:.2f}x |'
    )
    print()
    print(
        'Tempos por iteração (s) — '
        f'BFW base: {[round(t, 3) for t in bfw_base["tempos_s"]]}, '
        f'BFW exp: {[round(t, 3) for t in bfw_exp["tempos_s"]]}, '
        f'BFW akc: {[round(t, 3) for t in bfw_akc["tempos_s"]]}, '
        f'SUE base: {[round(t, 3) for t in sue_base["tempos_s"]]}, '
        f'SUE exp: {[round(t, 3) for t in sue_exp["tempos_s"]]}, '
        f'SUE akc: {[round(t, 3) for t in sue_akc["tempos_s"]]}'
    )


if __name__ == '__main__':
    main()
