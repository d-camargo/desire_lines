# coding=utf-8
"""Equivalência entre o AoN do SciPy (aon_csgraph) e o AoN em Python puro.

Pula tudo se numpy/SciPy não estiverem disponíveis.
"""
import random
import unittest

from desire_lines.traffic import aon_csgraph, assignment
from desire_lines.traffic.graph import Graph
from desire_lines.traffic.network import Arc
from test.sioux_falls import load_link_records, load_trips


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

    def _aon_python(self, *args, **kwargs):
        antigo = assignment.AON_MOTOR
        assignment.AON_MOTOR = 'python'
        try:
            return assignment.aon_load(*args, **kwargs)
        finally:
            assignment.AON_MOTOR = antigo

    def test_mesmos_fluxos_e_estatisticas(self):
        arcs, od = _grade()
        f_py, s_py = self._aon_python(Graph(arcs), od_pairs=od)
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
        f_py, s_py = self._aon_python(Graph(arcs), custos=custos, od_pairs=od)
        f_sc, s_sc = aon_csgraph.aon_load(g, custos=custos, od_pairs=prep)
        self.assertEqual(s_py, s_sc)
        self.assertFluxos(f_py, f_sc)

    def test_zone_node_dict_e_formato_dict(self):
        arcs, od = _grade(seed=5)
        zonas = {('z', o): o for o, _, _ in od if isinstance(o, tuple) and len(o) == 2}
        od_dict = {}
        for o, d, f in od:
            od_dict[(('z', o), ('z', d))] = f
        f_py, s_py = self._aon_python(Graph(arcs), od_pairs=od_dict, zone_node=zonas)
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
        f_py, s_py = self._aon_python(Graph(arcs), od_pairs=od)
        self.assertEqual(s_py, s_sc)
        self.assertFluxos(f_py, f_sc)

    def test_vazio(self):
        arcs, _ = _grade()
        self.assertEqual(aon_csgraph.aon_load(Graph(arcs), od_pairs=[])[1]['allocated'], 0)

    def test_msa_com_motor_scipy(self):
        arcs, od = _grade(seed=11)
        antigo = assignment.AON_MOTOR
        resultados = {}
        try:
            for motor in ('python', 'scipy'):
                assignment.AON_MOTOR = motor
                fl, _hist, st = assignment.assign(
                    Graph(arcs), od_pairs=od, method='msa', max_iter=5, gap_tol=0.0)
                resultados[motor] = (fl, st['gap'])
        finally:
            assignment.AON_MOTOR = antigo
        self.assertFluxos(resultados['python'][0], resultados['scipy'][0])
        self.assertAlmostEqual(resultados['python'][1], resultados['scipy'][1], places=9)


def _sioux_falls():
    arcs = [
        Arc(
            ('a', i), i, rec['init_node'], rec['term_node'],
            rec['length'], rec['free_flow_time'], rec['capacity'],
            'rodoviario', {}, {}, [], True,
        )
        for i, rec in enumerate(load_link_records())
    ]
    return arcs, load_trips()


@unittest.skipUnless(aon_csgraph.DISPONIVEL, 'numpy/SciPy indisponíveis')
class SiouxFallsEmpatesTest(unittest.TestCase):
    """Referência Sioux Falls (t0 inteiros com empates de caminho mínimo)."""

    @classmethod
    def setUpClass(cls):
        cls.arcs, cls.od = _sioux_falls()

    def _com_motor(self, motor, fn):
        antigo = assignment.AON_MOTOR
        assignment.AON_MOTOR = motor
        try:
            return fn()
        finally:
            assignment.AON_MOTOR = antigo

    def test_aon_fluxo_livre_mesmas_stats_e_custo_total(self):
        f_py, s_py = self._com_motor(
            'python', lambda: assignment.aon_load(Graph(self.arcs), od_pairs=self.od))
        f_sc, s_sc = self._com_motor(
            'scipy', lambda: assignment.aon_load(Graph(self.arcs), od_pairs=self.od))
        self.assertEqual(s_py, s_sc)
        self.assertEqual(s_sc['allocated'], len(self.od))
        custo_py = sum(f * a.t0 for f, a in zip(f_py, self.arcs))
        custo_sc = sum(f * a.t0 for f, a in zip(f_sc, self.arcs))
        self.assertLessEqual(
            abs(custo_py - custo_sc), 1e-9 * max(1.0, abs(custo_py)))

    def test_fw_e_bfw_mesmo_gap_e_custo_sistema(self):
        for metodo in ('fw', 'bfw'):
            with self.subTest(metodo=metodo):
                res = {}
                for motor in ('python', 'scipy'):
                    fl, _hist, st = self._com_motor(
                        motor,
                        lambda: assignment.assign(
                            Graph(self.arcs), od_pairs=self.od,
                            method=metodo, max_iter=25, gap_tol=0.0))
                    tstt = sum(
                        f * assignment.bpr_time(a.t0, f, a.capacity)
                        for f, a in zip(fl, self.arcs))
                    res[motor] = (st['gap'], tstt)
                gap_py, tstt_py = res['python']
                gap_sc, tstt_sc = res['scipy']
                self.assertLessEqual(abs(gap_py - gap_sc), 5e-3)
                self.assertLessEqual(
                    abs(tstt_py - tstt_sc) / max(1.0, tstt_py), 5e-3)


if __name__ == '__main__':
    unittest.main()
