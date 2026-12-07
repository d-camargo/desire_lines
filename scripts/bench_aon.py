# coding=utf-8
"""Compara o AoN em Python puro (heapq) com o protótipo SciPy (aon_csgraph).

Roda fora do QGIS: `python scripts/bench_aon.py` (precisa de numpy e SciPy;
se o pacote `qgis` não existir, passe um stub no PYTHONPATH).

Cenários: Sioux Falls (TNTP) e grades sintéticas com custos aleatórios
contínuos (sem empates de caminho), arcos paralelos, arcos de custo 0 e um nó
ilhado, para exercitar as estatísticas de pares inalcançáveis/ignorados.
"""

import csv
import os
import random
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'desire_lines'))
sys.path.insert(0, os.path.join(AQUI, '..'))

import numpy as np  # noqa: E402
from traffic import assignment, aon_csgraph  # noqa: E402
from traffic.graph import Graph  # noqa: E402
from traffic.network import Arc  # noqa: E402


def _arc(i, a, b, t0, cap):
    return Arc(('a', i), i, a, b, 1.0, t0, cap, 'rodoviario', {}, {}, [], True)


def sioux_falls():
    base = os.path.join(AQUI, '..', 'test', 'data', 'sioux_falls')
    arcs = []
    with open(os.path.join(base, 'links.csv'), encoding='utf-8') as f:
        for i, r in enumerate(csv.DictReader(f)):
            arcs.append(_arc(i, int(r['init_node']), int(r['term_node']),
                             float(r['free_flow_time']), float(r['capacity'])))
    od = []
    with open(os.path.join(base, 'trips.csv'), encoding='utf-8') as f:
        for r in csv.DictReader(f):
            od.append((int(r['origin']), int(r['destination']), float(r['demand'])))
    return arcs, od


def grade(lado, zonas, seed=1):
    rnd = random.Random(seed)
    arcs = []

    def add(a, b, t0):
        arcs.append(_arc(len(arcs), a, b, t0, rnd.uniform(800, 3000)))

    for x in range(lado):
        for y in range(lado):
            for dx, dy in ((1, 0), (0, 1)):
                if x + dx < lado and y + dy < lado:
                    t = rnd.uniform(0.5, 2.0)
                    add((x, y), (x + dx, y + dy), t)
                    add((x + dx, y + dy), (x, y), t * rnd.uniform(0.9, 1.1))
    # arcos paralelos (um mais caro, outro mais barato) e alguns de custo 0
    for _ in range(lado):
        a = arcs[rnd.randrange(len(arcs))]
        add(a.from_node, a.to_node, a.t0 * rnd.choice((0.5, 2.0)))
    for _ in range(lado // 4):
        a = arcs[rnd.randrange(len(arcs))]
        add(a.from_node, a.to_node, 0.0)
    # nó ilhado: só sai dele, ninguém chega
    add(('ilha',), (0, 0), 1.0)

    nos = [(x, y) for x in range(lado) for y in range(lado)]
    zs = rnd.sample(nos, zonas)
    od = [(o, d, rnd.uniform(1, 50)) for o in zs for d in zs if o != d]
    od += [(zs[0], ('ilha',), 10.0),      # inalcançável
           (zs[0], ('fora',), 10.0),      # destino fora do grafo -> ignorado
           (zs[1], zs[2], 0.0)]           # fluxo zero -> ignorado
    return arcs, od


def cronometra(fn, rep=1):
    melhor = float('inf')
    out = None
    for _ in range(rep):
        t = time.perf_counter()
        out = fn()
        melhor = min(melhor, time.perf_counter() - t)
    return melhor, out


def compara_aon(nome, arcs, od, rep=3):
    g1, g2 = Graph(arcs), Graph(arcs)
    t_py, (f_py, s_py) = cronometra(lambda: assignment.aon_load(g1, od_pairs=od), rep)
    aon_csgraph.aon_load(g2, od_pairs=od)  # aquece o cache da topologia
    t_sc, (f_sc, s_sc) = cronometra(lambda: aon_csgraph.aon_load(g2, od_pairs=od), rep)
    f_py, f_sc = np.array(f_py), np.array(f_sc)
    c = np.array(g1.costs)
    custo_py, custo_sc = float(f_py @ c), float(f_sc @ c)
    assert s_py == s_sc, (s_py, s_sc)
    assert abs(custo_py - custo_sc) <= 1e-9 * max(1.0, custo_py), (custo_py, custo_sc)
    dif = float(np.abs(f_py - f_sc).max())
    nos = len(g1.adjacency)
    print(f"{nome:<28} {nos:>7} {len(arcs):>7} {len(od):>9} "
          f"{t_py:>9.3f} {t_sc:>9.3f} {t_py / t_sc:>7.1f}x  dif.máx={dif:.2e}")
    return t_py, t_sc


def compara_fw(nome, arcs, od, metodo='fw', iters=10):
    res = {}
    for motor in ('python', 'scipy'):
        assignment.AON_MOTOR = motor
        g = Graph(arcs)
        t, (fl, hist, st) = cronometra(lambda: assignment.assign(
            g, od_pairs=od, method=metodo, max_iter=iters, gap_tol=0.0))
        res[motor] = (t, np.array(fl), st.get('gap'))
    assignment.AON_MOTOR = 'python'
    (tp, fp, gp), (ts, fs, gs) = res['python'], res['scipy']
    rel = float(np.abs(fp - fs).max() / max(1.0, fp.max()))
    print(f"{nome:<28} {metodo.upper()}x{iters}: python {tp:7.2f}s  scipy {ts:7.2f}s  "
          f"{tp / ts:5.1f}x  gap {gp:.2e} / {gs:.2e}  dif.rel.máx={rel:.1e}")


if __name__ == '__main__':
    print(f"{'cenário (AoN)':<28} {'nós':>7} {'arcos':>7} {'pares OD':>9} "
          f"{'python s':>9} {'scipy s':>9} {'ganho':>8}")
    compara_aon('Sioux Falls', *sioux_falls(), rep=20)
    casos = [('grade 30x30, 100 zonas', 30, 100),
             ('grade 70x70, 300 zonas', 70, 300),
             ('grade 120x120, 600 zonas', 120, 600)]
    for nome, lado, z in casos:
        compara_aon(nome, *grade(lado, z), rep=1)
    print()
    compara_fw('Sioux Falls', *sioux_falls(), metodo='fw', iters=50)
    compara_fw('grade 70x70, 300 zonas', *grade(70, 300), metodo='msa', iters=10)
