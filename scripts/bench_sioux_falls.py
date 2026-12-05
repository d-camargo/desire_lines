#!/usr/bin/env python3
# coding=utf-8
"""Benchmark dos métodos de alocação (MSA, FW, CFW, BFW) em Sioux Falls.

Para cada método mede as iterações até gap relativo <= 1e-3, 1e-4 e 1e-5 (teto de
5000), o tempo de parede, e, no ponto 1e-4, o erro médio e máximo por link contra
`test/data/sioux_falls/flow_ue.csv` e o TSTT. Uma segunda tabela (erro x gap) mostra
o erro contra a referência quando o gap vai a zero. Imprime tabelas Markdown.

Uso (da raiz do repo):
    python3 scripts/bench_sioux_falls.py
"""

import os
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from desire_lines.traffic.assignment import assign, bpr_time  # noqa: E402
from desire_lines.traffic.graph import build_graph  # noqa: E402
from test.test_sioux_falls_ue import (  # noqa: E402
    load_links_as_arcs,
    load_reference_flow,
    load_trips,
)

METODOS = ('msa', 'fw', 'cfw', 'bfw')
TOLERANCIAS = (1e-3, 1e-4, 1e-5)
TETO = 5000
TOL_QUALIDADE = 1e-4


# Segunda tabela (erro x gap): (método, max_iter, gap-alvo). O último caso do FW
# roda 3000 iterações sem critério de parada (gap_tol 0).
ERRO_X_GAP = (
    ('bfw', TETO, 1e-4),
    ('bfw', TETO, 1e-5),
    ('bfw', TETO, 1e-6),
    ('fw', TETO, 1e-4),
    ('fw', 3000, 0.0),
)


def rodar(arcs, trips, metodo, gap_tol, max_iter=TETO):
    """Roda um método até gap <= gap_tol (ou o teto) e devolve (fluxos, stats, segundos)."""
    graph = build_graph(arcs)
    t = time.perf_counter()
    flows, _hist, stats = assign(
        graph, arcs=arcs, od_pairs=trips, method=metodo, max_iter=max_iter, gap_tol=gap_tol
    )
    return flows, stats, time.perf_counter() - t


def qualidade(arcs, flows, ref):
    """Erro relativo médio e máximo por link e TSTT dos fluxos."""
    erros = []
    tstt = 0.0
    for i, arc in enumerate(arcs):
        vol_ref, _ = ref[(arc.from_node, arc.to_node)]
        erros.append(abs(flows[i] - vol_ref) / vol_ref)
        tstt += flows[i] * bpr_time(arc.t0, flows[i], arc.capacity)
    return sum(erros) / len(erros), max(erros), tstt


def main():
    arcs = load_links_as_arcs()
    trips = load_trips()
    ref = load_reference_flow()
    tstt_ref = sum(vol * cost for vol, cost in ref.values())

    print('| Método | Gap-alvo | Iterações | Tempo (s) | Erro médio | Erro máx | TSTT |')
    print('|---|---|---|---|---|---|---|')
    for metodo in METODOS:
        for tol in TOLERANCIAS:
            flows, stats, seg = rodar(arcs, trips, metodo, tol)
            its = stats['iteracoes']
            atingiu = stats['gap'] is not None and stats['gap'] <= tol
            its_txt = str(its) if atingiu else '>{}'.format(TETO)
            if tol == TOL_QUALIDADE:
                medio, maximo, tstt = qualidade(arcs, flows, ref)
                extra = '{:.3f}% | {:.3f}% | {:.0f}'.format(medio * 100, maximo * 100, tstt)
            else:
                extra = '— | — | —'
            print('| {} | {:g} | {} | {:.2f} | {} |'.format(metodo.upper(), tol, its_txt, seg, extra))
    print()
    print('| Método | Iterações | Gap final | Erro médio / máx. vs referência |')
    print('|---|---|---|---|')
    for metodo, max_iter, tol in ERRO_X_GAP:
        flows, stats, _seg = rodar(arcs, trips, metodo, tol, max_iter=max_iter)
        medio, maximo, _tstt = qualidade(arcs, flows, ref)
        print('| {} | {} | {:.1e} | {:.3f}% / {:.3f}% |'.format(
            metodo.upper(), stats['iteracoes'], stats['gap'], medio * 100, maximo * 100))
    print()
    print('TSTT de referência (flow_ue.csv): {:.0f}'.format(tstt_ref))


if __name__ == '__main__':
    main()
