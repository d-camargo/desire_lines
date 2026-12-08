# coding=utf-8
"""Equivalência entre o AoN do SciPy (aon_csgraph) e o AoN em Python puro.

Pula tudo se numpy/SciPy não estiverem disponíveis.
"""
import random
import unittest

from desire_lines.traffic import aon_csgraph, assignment
from desire_lines.traffic.graph import Graph
from desire_lines.traffic.network import Arc


def _arc(i, a, b, t0):
    return Arc(('a', i), i, a, b, 1.0, t0, 1000.0, 'rodoviario', {}, {}, [], True)


def _grade(lado=12, zonas=20, seed=7):
    rnd = random.Random(seed)
    arcs = []
    for x in range(lado):
        for y in range(lado):
            for dx, dy in ((1, 0), (0, 1)):
                if x + dx < lado and y + dy < lado:
                    arcs.append(_arc(len(arcs), (x, y), (x + dx, y + dy), rnd.uniform(0.5, 2)))
                    arcs.append(_arc(len(arcs), (x + dx, y + dy), (x, y), rnd.uniform(0.5, 2)))
    for _ in range(10):  # paralelos mais caros e mais baratos
        a = arcs[rnd.randrange(len(arcs))]
        arcs.append(_arc(len(arcs), a.from_node, a.to_node, a.t0 * rnd.choice((0.5, 3.0))))
    a = arcs[0]
    arcs.append(_arc(len(arcs), a.from_node, a.to_node, 0.0))  # custo zero
    arcs.append(_arc(len(arcs), ('ilha',), (0, 0), 1.0))       # nó só de saída
    nos = [(x, y) for x in range(lado) for y in range(lado)]
    zs = rnd.sample(nos, zonas)
    od = [(o, d, rnd.uniform(1, 30)) for o in zs for d in zs if o != d]
    od += [(zs[0], ('ilha',), 5.0), (zs[0], ('fora',), 5.0), (zs[1], zs[2], 0.0),
           (zs[3], zs[3], 9.0), (('fora',), zs[4], 2.0)]
    return arcs, od


@unittest.skipUnless(aon_csgraph.DISPONIVEL, 'numpy/SciPy indisponíveis')
class AonCsgraphTest(unittest.TestCase):

    def assertFluxos(self, a, b):
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, places=6)

    def test_mesmos_fluxos_e_estatisticas(self):
        arcs, od = _grade()
        f_py, s_py = assignment.aon_load(Graph(arcs), od_pairs=od)
        f_sc, s_sc = aon_csgraph.aon_load(Graph(arcs), od_pairs=od)
        self.assertEqual(s_py, s_sc)
        self.assertEqual(s_sc['unreachable'], 1)
        self.assertEqual(s_sc['ignored'], 4)
        self.assertFluxos(f_py, f_sc)

    def test_custos_novos_e_od_preparado(self):
        arcs, od = _grade(seed=3)
        rnd = random.Random(1)
        custos = [a.t0 * rnd.uniform(1, 4) for a in arcs]
        g = Graph(arcs)
        prep = aon_csgraph.ODPreparado(g, od)
        f_py, s_py = assignment.aon_load(Graph(arcs), custos=custos, od_pairs=od)
        f_sc, s_sc = aon_csgraph.aon_load(g, custos=custos, od_pairs=prep)
        self.assertEqual(s_py, s_sc)
        self.assertFluxos(f_py, f_sc)

    def test_zone_node_dict_e_formato_dict(self):
        arcs, od = _grade(seed=5)
        zonas = {('z', o): o for o, _, _ in od if isinstance(o, tuple) and len(o) == 2}
        od_dict = {}
        for o, d, f in od:
            od_dict[(('z', o), ('z', d))] = f
        f_py, s_py = assignment.aon_load(Graph(arcs), od_pairs=od_dict, zone_node=zonas)
        f_sc, s_sc = aon_csgraph.aon_load(Graph(arcs), od_pairs=od_dict, zone_node=zonas)
        self.assertEqual(s_py, s_sc)
        self.assertFluxos(f_py, f_sc)

    def test_lotes_pequenos(self):
        arcs, od = _grade(seed=9)
        antigo = aon_csgraph._MAX_CELULAS
        aon_csgraph._MAX_CELULAS = 1  # força uma origem por lote
        try:
            f_sc, s_sc = aon_csgraph.aon_load(Graph(arcs), od_pairs=od)
        finally:
            aon_csgraph._MAX_CELULAS = antigo
        f_py, s_py = assignment.aon_load(Graph(arcs), od_pairs=od)
        self.assertEqual(s_py, s_sc)
        self.assertFluxos(f_py, f_sc)

    def test_vazio(self):
        arcs, _ = _grade()
        self.assertEqual(aon_csgraph.aon_load(Graph(arcs), od_pairs=[])[1]['allocated'], 0)

    def test_msa_com_motor_scipy(self):
        arcs, od = _grade(seed=11)
        resultados = {}
        for motor in ('python', 'scipy'):
            assignment.AON_MOTOR = motor
            try:
                fl, _hist, st = assignment.assign(
                    Graph(arcs), od_pairs=od, method='msa', max_iter=5, gap_tol=0.0)
            finally:
                assignment.AON_MOTOR = 'python'
            resultados[motor] = (fl, st['gap'])
        self.assertFluxos(resultados['python'][0], resultados['scipy'][0])
        self.assertAlmostEqual(resultados['python'][1], resultados['scipy'][1], places=9)


if __name__ == '__main__':
    unittest.main()
