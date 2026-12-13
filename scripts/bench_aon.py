# coding=utf-8
"""Compara o AoN em Python puro (heapq) com o motor SciPy (aon_csgraph).

Roda fora do QGIS (instala stub mínimo de `qgis.core` se ausente; precisa de
numpy e SciPy):
    python3 scripts/bench_aon.py --trabalhadores 1
    python3 scripts/bench_aon.py --trabalhadores 2

Para medir o pico de memória (`RUSAGE_SELF` do pai + `RUSAGE_CHILDREN` após
`encerrar_trabalhadores()`, em MiB), execute cada modo em um processo novo.

Cenários: Sioux Falls (TNTP) e grades sintéticas com custos aleatórios
contínuos (sem empates de caminho), arcos paralelos, arcos de custo 0 e um nó
ilhado, para exercitar as estatísticas de pares inalcançáveis/ignorados.

Medição registrada (2026-12-13):
- Máquina: AMD EPYC 9354P (2 vCPU), 7,8 GiB RAM, Linux 6.8.0-147-generic x86_64
- Versões: Python 3.12.3, NumPy 1.26.4, SciPy 1.17.1
- Executor aquecido antes da cronometragem em `--trabalhadores 2`; cada modo em
  processo dedicado (`/home/diego/projects/sci-team/.venv/bin/python3`).

Cenário                      Python (s)   SciPy 1t (s)   SciPy 2t (s)   2t vs 1t   max |Δ 1t-2t|
------------------------------------------------------------------------------------------------
Sioux Falls (AoN, rep=20)         0.001          0.001          0.001      1.00x        0.00e+00
grade 30x30, 100 zonas (AoN)      0.186          0.038          0.036      1.06x        5.46e-12
grade 70x70, 300 zonas (AoN)      4.303          0.674          0.409      1.65x        7.28e-11
grade 120x120, 600 zonas (AoN)   32.089          4.826          2.503      1.93x        2.33e-10
Sioux Falls (FWx50)               0.12           0.10           0.11       0.91x        0.00e+00
grade 70x70, 300 zonas (MSAx10)  56.77           7.79           4.34       1.79x        2.91e-11

- `np.allclose` entre os fluxos de 1 e 2 trabalhadores: True em todos os 6 cenários
  (Sioux Falls e grade 30x30 ficam abaixo de `_MIN_CELULAS_PARALELO`, portanto
  rodam em serial nos dois modos).
- Pico de memória (`resource.getrusage`, pai + filhos após `encerrar_trabalhadores()`):
  - `--trabalhadores 1`: pai 321.4 MiB + filhos  38.9 MiB = 360.3 MiB
    (os 38.9 MiB de filhos vêm do subprocesso auxiliar do `import scipy`)
  - `--trabalhadores 2`: pai 323.5 MiB + filhos 134.5 MiB = 458.0 MiB
"""

import argparse
import csv
import os
import random
import resource
import sys
import time
import types

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, '..', 'desire_lines'))
sys.path.insert(0, os.path.join(AQUI, '..'))


def _garantir_stub_qgis():
    """Instala um stub mínimo de `qgis.core` quando o script roda fora do QGIS."""
    try:
        import qgis  # noqa: F401
    except ImportError:
        q = types.ModuleType('qgis')
        qc = types.ModuleType('qgis.core')
        for nome in (
            'QgsVectorLayer', 'QgsFeature', 'QgsGeometry', 'QgsPointXY',
            'QgsField', 'QgsRuleBasedRenderer', 'QgsLineSymbol',
            'QgsCategorizedSymbolRenderer', 'QgsRendererCategory',
            'QgsMarkerSymbol', 'NULL',
        ):
            setattr(qc, nome, None)
        q.core = qc
        sys.modules['qgis'] = q
        sys.modules['qgis.core'] = qc


_garantir_stub_qgis()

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


def aquecer_executor():
    """Aquece o executor de trabalhadores (spawn + import de numpy/SciPy)."""
    trab = aon_csgraph.AON_TRABALHADORES
    if trab <= 1:
        return
    ex = aon_csgraph._executor()
    mat = aon_csgraph.csr_matrix((1, 1), dtype=np.float64)
    vazio_i = np.empty(0, dtype=np.int64)
    vazio_f = np.empty(0, dtype=np.float64)
    futuros = [
        ex.submit(
            aon_csgraph.dl_aon_trabalhador.carrega_origens,
            mat, vazio_i, vazio_i, 0, vazio_i, vazio_i, vazio_i, vazio_f,
        )
        for _ in range(trab)
    ]
    for fut in futuros:
        fut.result()


def pico_memoria_mib():
    """Retorna (pai_mib, filhos_mib, total_mib) via `resource.getrusage`.

    Deve ser chamada após `aon_csgraph.encerrar_trabalhadores()`, para que
    `RUSAGE_CHILDREN` contabilize os processos filhos encerrados.
    """
    divisor = (1024.0 * 1024.0) if sys.platform == 'darwin' else 1024.0
    pai = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor
    filhos = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / divisor
    return pai, filhos, pai + filhos


def compara_aon(nome, arcs, od, rep=3):
    g1, g2 = Graph(arcs), Graph(arcs)
    antigo = assignment.AON_MOTOR
    assignment.AON_MOTOR = 'python'
    try:
        t_py, (f_py, s_py) = cronometra(lambda: assignment.aon_load(g1, od_pairs=od), rep)
    finally:
        assignment.AON_MOTOR = antigo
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
    return t_py, t_sc, f_sc


def compara_fw(nome, arcs, od, metodo='fw', iters=10):
    antigo = assignment.AON_MOTOR
    res = {}
    try:
        for motor in ('python', 'scipy'):
            assignment.AON_MOTOR = motor
            g = Graph(arcs)
            t, (fl, hist, st) = cronometra(lambda: assignment.assign(
                g, od_pairs=od, method=metodo, max_iter=iters, gap_tol=0.0))
            res[motor] = (t, np.array(fl), st.get('gap'))
    finally:
        assignment.AON_MOTOR = antigo
    (tp, fp, gp), (ts, fs, gs) = res['python'], res['scipy']
    rel = float(np.abs(fp - fs).max() / max(1.0, fp.max()))
    print(f"{nome:<28} {metodo.upper()}x{iters}: python {tp:7.2f}s  scipy {ts:7.2f}s  "
          f"{tp / ts:5.1f}x  gap {gp:.2e} / {gs:.2e}  dif.rel.máx={rel:.1e}")
    return tp, ts, fs


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Compara o AoN em Python puro com aon_csgraph (SciPy).')
    parser.add_argument(
        '--trabalhadores', type=int, choices=(1, 2),
        default=aon_csgraph.AON_TRABALHADORES,
        help='Número de trabalhadores em aon_csgraph.AON_TRABALHADORES (1 ou 2).')
    parser.add_argument(
        '--salvar-fluxos', metavar='ARQUIVO', default=None,
        help='Salva os vetores de fluxo SciPy em .npz para conferência entre modos.')
    args = parser.parse_args(argv)

    aon_csgraph.AON_TRABALHADORES = args.trabalhadores
    if args.trabalhadores > 1:
        aquecer_executor()

    fluxos = {}
    print(f"# trabalhadores={aon_csgraph.AON_TRABALHADORES}")
    print(f"{'cenário (AoN)':<28} {'nós':>7} {'arcos':>7} {'pares OD':>9} "
          f"{'python s':>9} {'scipy s':>9} {'ganho':>8}")
    _, _, fluxos['sioux_falls_aon'] = compara_aon('Sioux Falls', *sioux_falls(), rep=20)
    casos = [('grade 30x30, 100 zonas', 'grade_30x30_100', 30, 100),
             ('grade 70x70, 300 zonas', 'grade_70x70_300', 70, 300),
             ('grade 120x120, 600 zonas', 'grade_120x120_600', 120, 600)]
    for nome, chave, lado, z in casos:
        _, _, fluxos[chave] = compara_aon(nome, *grade(lado, z), rep=1)
    print()
    _, _, fluxos['sioux_falls_fw50'] = compara_fw(
        'Sioux Falls', *sioux_falls(), metodo='fw', iters=50)
    _, _, fluxos['grade_70x70_msa10'] = compara_fw(
        'grade 70x70, 300 zonas', *grade(70, 300), metodo='msa', iters=10)

    aon_csgraph.encerrar_trabalhadores()
    pai, filhos, total = pico_memoria_mib()
    print(f"\nPico de memória (trabalhadores={aon_csgraph.AON_TRABALHADORES}): "
          f"pai {pai:.1f} MiB + filhos {filhos:.1f} MiB = {total:.1f} MiB")

    if args.salvar_fluxos:
        np.savez(args.salvar_fluxos, **fluxos)


if __name__ == '__main__':
    main()
