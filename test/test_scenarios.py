# coding=utf-8
"""Testes de indicadores e comparação de cenários (scenarios.py).

Módulo em Python puro: sem import qgis.
"""

import unittest

from desire_lines.traffic import scenarios
from desire_lines.traffic.scenarios import (
    indicadores,
    diferenca_indicadores,
    comparar,
    resumo_mudancas,
    maiores_variacoes,
    slug,
    INDICADORES,
)
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.assignment import assign, bpr_time
from test.test_sioux_falls_ue import load_links_as_arcs, load_trips


def reg(arc_id, volume=0.0, vc=0.0, los='A', comp_m=1000.0, tempo_h=0.0,
        atraso_h=0.0, escopo='rodoviario', link_id=None, sentido='fw'):
    """Monta um registro mínimo."""
    return {
        'arc_id': arc_id, 'link_id': link_id if link_id is not None else arc_id,
        'sentido': sentido, 'comp_m': comp_m, 'volume': volume, 'vc': vc,
        'los': los, 'tempo_h': tempo_h, 'atraso_h': atraso_h, 'escopo': escopo,
    }


class TestIndicadores(unittest.TestCase):

    def test_tres_arcos_a_mao(self):
        regs = [
            reg('a', volume=100.0, vc=0.5, los='B', comp_m=1000.0,
                tempo_h=0.02, atraso_h=0.01, escopo='urbano'),
            reg('b', volume=200.0, vc=1.2, los='F', comp_m=2000.0,
                tempo_h=0.05, atraso_h=0.03),
            reg('c', volume=None, vc=None, los='Z', comp_m=500.0,
                tempo_h=0.01, atraso_h=None),
        ]
        ind = indicadores(regs)
        self.assertEqual(ind['n_arcos'], 3)
        self.assertAlmostEqual(ind['extensao_km'], 3.5)
        self.assertAlmostEqual(ind['veic_km'], 500.0)
        self.assertAlmostEqual(ind['veic_h'], 12.0)
        self.assertAlmostEqual(ind['atraso_veic_h'], 7.0)
        self.assertAlmostEqual(ind['vel_media_kmh'], 500.0 / 12.0)
        self.assertAlmostEqual(ind['km_vc_acima_1'], 2.0)
        self.assertAlmostEqual(ind['vc_max'], 1.2)
        self.assertEqual(ind['arcos_urbanos'], 1)
        por_los = ind['extensao_por_los']
        self.assertAlmostEqual(por_los['B'], 1.0)
        self.assertAlmostEqual(por_los['F'], 2.0)
        self.assertAlmostEqual(por_los['A'], 0.0)
        self.assertAlmostEqual(por_los['?'], 0.5)

    def test_sem_los_desconhecido_nao_cria_chave(self):
        ind = indicadores([reg('a', los='A')])
        self.assertNotIn('?', ind['extensao_por_los'])
        self.assertEqual(list(ind['extensao_por_los']), list(scenarios.LOS_ORDEM))

    def test_veic_h_zero_da_velocidade_none(self):
        ind = indicadores([reg('a', volume=0.0, tempo_h=0.02)])
        self.assertIsNone(ind['vel_media_kmh'])
        self.assertEqual(indicadores([])['n_arcos'], 0)

    def test_ordem_dos_indicadores(self):
        self.assertEqual(
            [c for c, _, _ in INDICADORES],
            ['extensao_km', 'veic_km', 'veic_h', 'atraso_veic_h',
             'vel_media_kmh', 'km_vc_acima_1', 'vc_max'])

    def test_diferenca_indicadores(self):
        base = indicadores([reg('a', volume=100.0, tempo_h=0.1, comp_m=1000.0)])
        prop = indicadores([reg('a', volume=150.0, tempo_h=0.1, comp_m=1000.0)])
        difs = {d['chave']: d for d in diferenca_indicadores(base, prop)}
        self.assertEqual(len(difs), 7)
        self.assertAlmostEqual(difs['veic_km']['delta'], 50.0)
        self.assertAlmostEqual(difs['veic_km']['delta_pct'], 50.0)
        # base 0 -> delta_pct None
        self.assertAlmostEqual(difs['atraso_veic_h']['delta'], 0.0)
        self.assertIsNone(difs['atraso_veic_h']['delta_pct'])
        self.assertIsNone(difs['vc_max']['delta_pct'])


class TestComparar(unittest.TestCase):

    def setUp(self):
        self.base = [
            reg('1', volume=100.0, vc=0.5, los='B'),
            reg('2', volume=0.0, vc=0.0, los='A'),
            reg('3', volume=50.0, vc=0.3, los='A', comp_m=700.0),
        ]
        self.prop = [
            reg('1', volume=150.0, vc=0.95, los='E'),
            reg('2', volume=10.0, vc=0.1, los='A'),
            reg('4', volume=80.0, vc=0.4, los='B', comp_m=300.0),
        ]

    def test_tres_status(self):
        linhas = {l['arc_id']: l for l in comparar(self.base, self.prop)}
        self.assertEqual(set(linhas), {'1', '2', '3', '4'})
        l1 = linhas['1']
        self.assertEqual(l1['status'], 'ambos')
        self.assertAlmostEqual(l1['dvol'], 50.0)
        self.assertAlmostEqual(l1['dvol_pct'], 50.0)
        self.assertAlmostEqual(l1['dvc'], 0.45)
        self.assertEqual((l1['los_base'], l1['los_prop']), ('B', 'E'))
        l3 = linhas['3']
        self.assertEqual(l3['status'], 'so_base')
        self.assertAlmostEqual(l3['vol_prop'], 0.0)
        self.assertAlmostEqual(l3['dvol'], -50.0)
        self.assertIsNone(l3['dvol_pct'])
        self.assertIsNone(l3['vc_prop'])
        self.assertIsNone(l3['dvc'])
        self.assertEqual(l3['los_prop'], '')
        self.assertAlmostEqual(l3['comp_m'], 700.0)
        l4 = linhas['4']
        self.assertEqual(l4['status'], 'so_proposto')
        self.assertAlmostEqual(l4['vol_base'], 0.0)
        self.assertAlmostEqual(l4['dvol'], 80.0)
        self.assertIsNone(l4['dvol_pct'])
        self.assertIsNone(l4['vc_base'])
        self.assertEqual(l4['los_base'], '')
        self.assertAlmostEqual(l4['comp_m'], 300.0)

    def test_vol_base_zero_dvol_pct_none(self):
        linhas = {l['arc_id']: l for l in comparar(self.base, self.prop)}
        self.assertAlmostEqual(linhas['2']['dvol'], 10.0)
        self.assertIsNone(linhas['2']['dvol_pct'])

    def test_ordem_estavel_por_arc_id(self):
        ids = [l['arc_id'] for l in comparar(self.prop, self.base)]
        self.assertEqual(ids, sorted(ids))

    def test_duplicado_levanta(self):
        with self.assertRaises(ValueError) as cm:
            comparar(self.base + [reg('1')], self.prop)
        self.assertIn('base', str(cm.exception))
        self.assertIn('1', str(cm.exception))
        with self.assertRaises(ValueError) as cm:
            comparar(self.base, self.prop + [reg('4')])
        self.assertIn('proposto', str(cm.exception))
        self.assertIn('4', str(cm.exception))

    def test_mudanca_los_tres_sentidos_e_novo_removido(self):
        base = [reg('p', los='B'), reg('m', los='D'), reg('i', los='C'),
                reg('u', los='Z'), reg('r', los='A')]
        prop = [reg('p', los='E'), reg('m', los='A'), reg('i', los='C'),
                reg('u', los='F'), reg('n', los='A')]
        m = {l['arc_id']: l['mudanca_los'] for l in comparar(base, prop)}
        self.assertEqual(m['p'], 'piorou')
        self.assertEqual(m['m'], 'melhorou')
        self.assertEqual(m['i'], 'igual')
        self.assertEqual(m['u'], 'igual')  # LOS desconhecido conta como igual
        self.assertEqual(m['n'], 'novo')
        self.assertEqual(m['r'], 'removido')

    def test_resumo_mudancas(self):
        base = [reg('p', los='B', comp_m=1000.0), reg('r', los='A', comp_m=400.0)]
        prop = [reg('p', los='E', comp_m=1000.0), reg('n', los='A', comp_m=250.0)]
        res = resumo_mudancas(comparar(base, prop))
        self.assertEqual(res['piorou'], {'n': 1, 'km': 1.0})
        self.assertEqual(res['novo'], {'n': 1, 'km': 0.25})
        self.assertEqual(res['removido'], {'n': 1, 'km': 0.4})
        self.assertEqual(res['melhorou'], {'n': 0, 'km': 0.0})

    def test_maiores_variacoes_com_empate(self):
        linhas = [
            {'arc_id': 'c', 'dvol': -30.0},
            {'arc_id': 'b', 'dvol': 30.0},
            {'arc_id': 'a', 'dvol': 5.0},
            {'arc_id': 'd', 'dvol': 100.0},
        ]
        top = maiores_variacoes(linhas, 3)
        self.assertEqual([l['arc_id'] for l in top], ['d', 'b', 'c'])
        self.assertEqual(len(maiores_variacoes(linhas, 10)), 4)


class TestSlug(unittest.TestCase):

    def test_exemplo(self):
        self.assertEqual(slug('Proposto – Duplicação BR-040!'),
                         'proposto_duplicacao_br_040')

    def test_vazio_e_limite(self):
        self.assertEqual(slug(''), '')
        self.assertEqual(slug(None), '')
        self.assertEqual(slug('  !!  '), '')
        self.assertEqual(slug('a' * 50), 'a' * 30)
        self.assertEqual(slug('abc def', max_len=4), 'abc')


class TestSiouxFallsConsistencia(unittest.TestCase):

    def test_veic_h_bate_com_tstt(self):
        arcs = load_links_as_arcs()
        graph = build_graph(arcs)
        flows, _, _ = assign(graph, arcs=arcs, od_pairs=load_trips(),
                             method='fw', max_iter=50, gap_tol=1e-9)
        regs = []
        tstt = 0.0
        for arc, v in zip(arcs, flows):
            t = bpr_time(arc.t0, v, arc.capacity, alpha=0.15, beta=4.0)
            tstt += v * t
            regs.append(reg(str(arc.arc_id), volume=v, vc=v / arc.capacity,
                            comp_m=arc.length, tempo_h=t / 60.0))
        ind = indicadores(regs)
        self.assertAlmostEqual(ind['veic_h'] * 60.0 / tstt, 1.0, delta=1e-9)
        # referência publicada de TSTT de Sioux Falls
        self.assertLess(abs(ind['veic_h'] * 60.0 - 7480225.34) / 7480225.34, 0.01)


if __name__ == '__main__':
    unittest.main()
