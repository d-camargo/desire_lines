# coding=utf-8
"""Testes unitários para o módulo de funções de atraso volume-tempo (vdf.py)."""

import math
import unittest

from desire_lines.traffic import vdf
from desire_lines.traffic.assignment import bpr_time, _bpr_derivative
from desire_lines.traffic.network import Arc
from desire_lines.traffic.params import PARAMS, resolve


def _arco(arc_id, params=None):
    return Arc(
        arc_id,
        arc_id,
        (0.0, 0.0),
        (1000.0, 0.0),
        1000.0,
        10.0,
        1000.0,
        'rodoviario',
        params or {},
        {},
        [],
    )


class TestBpr(unittest.TestCase):
    """BPR em vdf.py deve ser idêntica a assignment.bpr_time e _bpr_derivative."""

    def test_bpr_identica_a_assignment_bpr_time(self):
        casos = [
            (10.0, 0.0, 1000.0, 0.15, 4.0),
            (10.0, -50.0, 1000.0, 0.15, 4.0),
            (10.0, 500.0, 1000.0, 0.15, 4.0),
            (10.0, 1000.0, 1000.0, 0.15, 4.0),
            (10.0, 1500.0, 1000.0, 0.15, 4.0),
            (10.0, 100.0, 0.0, 0.15, 4.0),
            (10.0, 0.0, 0.0, 0.15, 4.0),
            (20.0, 750.0, 1200.0, 0.3, 2.5),
            (5.0, 800.0, 1000.0, 0.15, 0.0),
        ]
        for t0, v, c, alpha, beta in casos:
            self.assertEqual(
                vdf.bpr(t0, v, c, alpha=alpha, beta=beta),
                bpr_time(t0, v, c, alpha=alpha, beta=beta),
            )
            self.assertEqual(
                vdf.bpr_derivada(t0, v, c, alpha=alpha, beta=beta),
                _bpr_derivative(t0, v, c, alpha=alpha, beta=beta),
            )

    def test_bpr_derivada_contra_diferenca_finita(self):
        t0, c = 12.0, 1000.0
        h = 1e-4
        for alpha, beta in ((0.15, 4.0), (0.3, 2.5), (0.5, 1.0)):
            for x in (0.2, 0.8, 1.0, 1.2, 1.8):
                v = x * c
                num = (
                    vdf.bpr(t0, v + h, c, alpha=alpha, beta=beta)
                    - vdf.bpr(t0, v - h, c, alpha=alpha, beta=beta)
                ) / (2.0 * h)
                ana = vdf.bpr_derivada(t0, v, c, alpha=alpha, beta=beta)
                self.assertAlmostEqual(ana, num, places=6)


class TestConica(unittest.TestCase):
    """Função cônica de Spiess (1990): valores conferidos à mão e derivada."""

    def test_valores_conferidos_a_mao(self):
        t0, c = 10.0, 1000.0
        for alpha in (2.0, 4.0, 6.0):
            # t(0) = t0
            self.assertEqual(vdf.conica(t0, 0.0, c, alpha=alpha), t0)
            self.assertEqual(vdf.conica(t0, -10.0, c, alpha=alpha), t0)
            # Limite lateral v -> 0+ coincide com t0
            self.assertAlmostEqual(vdf.conica(t0, 1e-9, c, alpha=alpha), t0, places=9)
            # t(c) = 2 * t0
            self.assertAlmostEqual(vdf.conica(t0, c, c, alpha=alpha), 2.0 * t0, places=12)

        # Pontos exatos em x = 2 (triplas pitagóricas):
        # alpha = 2 => beta = 1.5, sqrt(2^2 + 1.5^2) = 2.5 => f(2) = 2 + 2.5 + 2 - 1.5 = 5
        self.assertAlmostEqual(vdf.conica(t0, 2.0 * c, c, alpha=2.0), 5.0 * t0, places=12)
        # alpha = 4 => beta = 7/6, sqrt(4^2 + (7/6)^2) = 25/6 => f(2) = 2 + 25/6 + 4 - 7/6 = 9
        self.assertAlmostEqual(vdf.conica(t0, 2.0 * c, c, alpha=4.0), 9.0 * t0, places=12)

    def test_alpha_invalido_levanta(self):
        for bad in (1.0, 0.5, 0.0, -2.0):
            with self.assertRaises(ValueError):
                vdf.conica(10.0, 500.0, 1000.0, alpha=bad)
            with self.assertRaises(ValueError):
                vdf.conica_derivada(10.0, 500.0, 1000.0, alpha=bad)

    def test_capacidade_zero_sem_excecao(self):
        self.assertEqual(vdf.conica(10.0, 0.0, 0.0), 10.0)
        self.assertGreater(vdf.conica(10.0, 100.0, 0.0), 10.0)
        self.assertGreater(vdf.conica_derivada(10.0, 100.0, 0.0), 0.0)

    def test_conica_derivada_contra_diferenca_finita(self):
        t0, c = 10.0, 1000.0
        h = 1e-4
        for alpha in (1.5, 2.0, 4.0, 8.0):
            # Em x = 1 (v = c), a derivada exata é t0 * alpha / c
            self.assertAlmostEqual(
                vdf.conica_derivada(t0, c, c, alpha=alpha),
                t0 * alpha / c,
                places=12,
            )
            # Diferença finita à direita em v = 0
            fd0 = (vdf.conica(t0, h, c, alpha=alpha) - vdf.conica(t0, 0.0, c, alpha=alpha)) / h
            self.assertAlmostEqual(
                vdf.conica_derivada(t0, 0.0, c, alpha=alpha), fd0, places=6
            )
            for x in (0.1, 0.5, 1.0, 1.2, 2.0):
                v = x * c
                num = (
                    vdf.conica(t0, v + h, c, alpha=alpha)
                    - vdf.conica(t0, v - h, c, alpha=alpha)
                ) / (2.0 * h)
                ana = vdf.conica_derivada(t0, v, c, alpha=alpha)
                self.assertAlmostEqual(ana, num, places=6)


class TestAkcelik(unittest.TestCase):
    """Função de Akçelik (1991): valores conferidos à mão e derivada."""

    def test_valores_conferidos_a_mao(self):
        t0, c, j, t = 10.0, 1000.0, 0.1, 1.0
        # t(0) = t0
        self.assertEqual(vdf.akcelik(t0, 0.0, c, j=j, t=t), t0)
        self.assertEqual(vdf.akcelik(t0, -5.0, c, j=j, t=t), t0)
        self.assertAlmostEqual(vdf.akcelik(t0, 1e-9, c, j=j, t=t), t0, places=9)

        # Ponto x = 1.2 (v = 1200, c = 1000, j = 0.1, T = 1.0 h):
        # atraso_h = 0.25 * 1.0 * (0.2 + sqrt(0.04 + 8 * 0.1 * 1.2 / 1000))
        # atraso_min = 60 * atraso_h = 15 * (0.2 + sqrt(0.04096))
        esperado_x12 = 10.0 + 15.0 * (0.2 + math.sqrt(0.04096))
        self.assertAlmostEqual(
            vdf.akcelik(t0, 1200.0, c, j=j, t=t),
            esperado_x12,
            places=12,
        )

        # Em x = 1.0: atraso_min = 60 * sqrt(J * T / (2 * c))
        esperado_x10 = t0 + 60.0 * math.sqrt(j * t / (2.0 * c))
        self.assertAlmostEqual(
            vdf.akcelik(t0, c, c, j=j, t=t),
            esperado_x10,
            places=12,
        )

        # Limite determinístico J = 0: sem atraso até x = 1, linear 30*T*(x-1) acima
        self.assertEqual(vdf.akcelik(t0, 800.0, c, j=0.0, t=t), t0)
        self.assertEqual(vdf.akcelik(t0, 1000.0, c, j=0.0, t=t), t0)
        self.assertAlmostEqual(vdf.akcelik(t0, 1200.0, c, j=0.0, t=t), t0 + 6.0, places=12)

    def test_parametros_invalidos_levantam(self):
        with self.assertRaises(ValueError):
            vdf.akcelik(10.0, 500.0, 1000.0, j=-0.1, t=1.0)
        with self.assertRaises(ValueError):
            vdf.akcelik(10.0, 500.0, 1000.0, j=0.1, t=0.0)
        with self.assertRaises(ValueError):
            vdf.akcelik(10.0, 500.0, 1000.0, j=0.1, t=-1.0)
        with self.assertRaises(ValueError):
            vdf.akcelik_derivada(10.0, 500.0, 1000.0, j=-0.1, t=1.0)
        with self.assertRaises(ValueError):
            vdf.akcelik_derivada(10.0, 500.0, 1000.0, j=0.1, t=0.0)

    def test_capacidade_zero_sem_excecao(self):
        self.assertEqual(vdf.akcelik(10.0, 0.0, 0.0), 10.0)
        self.assertGreater(vdf.akcelik(10.0, 100.0, 0.0), 10.0)
        self.assertGreater(vdf.akcelik_derivada(10.0, 100.0, 0.0), 0.0)

    def test_akcelik_derivada_contra_diferenca_finita(self):
        t0, c = 10.0, 1000.0
        h = 1e-4
        for j, t in ((0.1, 1.0), (0.4, 0.5), (1.6, 2.0)):
            # Em v = 0, a derivada à direita vale 60 * J / c^2
            self.assertAlmostEqual(
                vdf.akcelik_derivada(t0, 0.0, c, j=j, t=t),
                60.0 * j / (c * c),
                places=12,
            )
            fd0 = (vdf.akcelik(t0, h, c, j=j, t=t) - vdf.akcelik(t0, 0.0, c, j=j, t=t)) / h
            self.assertAlmostEqual(
                vdf.akcelik_derivada(t0, 0.0, c, j=j, t=t), fd0, places=6
            )
            for x in (0.1, 0.5, 0.95, 1.0, 1.2, 2.0):
                v = x * c
                num = (
                    vdf.akcelik(t0, v + h, c, j=j, t=t)
                    - vdf.akcelik(t0, v - h, c, j=j, t=t)
                ) / (2.0 * h)
                ana = vdf.akcelik_derivada(t0, v, c, j=j, t=t)
                self.assertAlmostEqual(ana, num, places=6)

        # J = 0
        self.assertEqual(vdf.akcelik_derivada(t0, 500.0, c, j=0.0, t=1.0), 0.0)
        self.assertAlmostEqual(
            vdf.akcelik_derivada(t0, 1200.0, c, j=0.0, t=1.0), 30.0 / c, places=12
        )


class TestEspecificacoesEDespacho(unittest.TestCase):
    """especificacoes, tempo, derivada e fallback de valor desconhecido para bpr."""

    def test_especificacoes_por_arco_e_despacho(self):
        arcos = [
            _arco('a1', {}),
            _arco('a2', {'funcao_atraso': 'bpr', 'bpr_alpha': 0.25, 'bpr_beta': 2.0}),
            _arco('a3', {'funcao_atraso': 'Cônica', 'conica_alpha': 3.5}),
            _arco('a4', {'funcao_atraso': 'Akçelik', 'akcelik_j': 0.4, 'akcelik_t': 0.5}),
        ]
        specs = vdf.especificacoes(arcos, alpha=0.2, beta=3.0)
        self.assertEqual(
            specs,
            [
                ('bpr', 0.2, 3.0),
                ('bpr', 0.25, 2.0),
                ('conica', 3.5),
                ('akcelik', 0.4, 0.5),
            ],
        )

        t0, v, c = 10.0, 1200.0, 1000.0
        self.assertEqual(vdf.tempo(specs[0], t0, v, c), vdf.bpr(t0, v, c, 0.2, 3.0))
        self.assertEqual(vdf.derivada(specs[0], t0, v, c), vdf.bpr_derivada(t0, v, c, 0.2, 3.0))
        self.assertEqual(vdf.tempo(specs[1], t0, v, c), vdf.bpr(t0, v, c, 0.25, 2.0))
        self.assertEqual(vdf.tempo(specs[2], t0, v, c), vdf.conica(t0, v, c, 3.5))
        self.assertEqual(vdf.derivada(specs[2], t0, v, c), vdf.conica_derivada(t0, v, c, 3.5))
        self.assertEqual(vdf.tempo(specs[3], t0, v, c), vdf.akcelik(t0, v, c, 0.4, 0.5))
        self.assertEqual(vdf.derivada(specs[3], t0, v, c), vdf.akcelik_derivada(t0, v, c, 0.4, 0.5))

    def test_valor_desconhecido_cai_em_bpr(self):
        arcos = [
            _arco('a1', {'funcao_atraso': 'davidson'}),
            _arco('a2', {'funcao_atraso': '  '}),
            _arco('a3', {'funcao_atraso': None}),
            _arco('a4', {'funcao_atraso': 'desconhecida', 'bpr_alpha': 0.3, 'bpr_beta': 2.0}),
        ]
        specs = vdf.especificacoes(arcos, alpha=0.15, beta=4.0)
        self.assertEqual(specs[0], ('bpr', 0.15, 4.0))
        self.assertEqual(specs[1], ('bpr', 0.15, 4.0))
        self.assertEqual(specs[2], ('bpr', 0.15, 4.0))
        self.assertEqual(specs[3], ('bpr', 0.3, 2.0))

        # Também no despacho direto com spec desconhecida
        t0, v, c = 10.0, 1200.0, 1000.0
        self.assertEqual(vdf.tempo(('desconhecida',), t0, v, c), vdf.bpr(t0, v, c))
        self.assertEqual(vdf.derivada(('desconhecida',), t0, v, c), vdf.bpr_derivada(t0, v, c))

    def test_parametros_numericos_invalidos_caem_no_padrao(self):
        arcos = [
            _arco('c1', {'funcao_atraso': 'conica', 'conica_alpha': 1.0}),
            _arco('c2', {'funcao_atraso': 'conica', 'conica_alpha': 'ruim'}),
            _arco('k1', {'funcao_atraso': 'akcelik', 'akcelik_j': -1.0, 'akcelik_t': 0.0}),
            _arco('k2', {'funcao_atraso': 'akcelik', 'akcelik_j': float('nan'), 'akcelik_t': 'x'}),
        ]
        specs = vdf.especificacoes(arcos)
        self.assertEqual(specs[0], ('conica', vdf.CONICA_ALPHA_DEFAULT))
        self.assertEqual(specs[1], ('conica', vdf.CONICA_ALPHA_DEFAULT))
        self.assertEqual(specs[2], ('akcelik', vdf.AKCELIK_J_DEFAULT, vdf.AKCELIK_T_DEFAULT))
        self.assertEqual(specs[3], ('akcelik', vdf.AKCELIK_J_DEFAULT, vdf.AKCELIK_T_DEFAULT))


class TestCatalogoEPainelVdf(unittest.TestCase):
    """Parâmetros VDF presentes em params.PARAMS e na aba Alocação do painel."""

    def test_parametros_no_catalogo_e_resolve(self):
        for chave in ('funcao_atraso', 'conica_alpha', 'akcelik_j', 'akcelik_t'):
            self.assertIn(chave, PARAMS)
            self.assertIn(chave, PARAMS[chave]['campos_candidatos'])

        val, orig = resolve(feature={})
        self.assertEqual(val['funcao_atraso'], 'bpr')
        self.assertEqual(val['conica_alpha'], 4.0)
        self.assertEqual(val['akcelik_j'], 0.2)
        self.assertEqual(val['akcelik_t'], 1.0)
        for chave in ('funcao_atraso', 'conica_alpha', 'akcelik_j', 'akcelik_t'):
            self.assertEqual(orig[chave], 'padrao')

        val, orig = resolve(feature={
            'vdf': 'akcelik',
            'alpha_conica': 3.0,
            'j_akcelik': 0.4,
            't_akcelik': 2.0,
        })
        self.assertEqual(val['funcao_atraso'], 'akcelik')
        self.assertEqual(val['conica_alpha'], 3.0)
        self.assertEqual(val['akcelik_j'], 0.4)
        self.assertEqual(val['akcelik_t'], 2.0)
        for chave in ('funcao_atraso', 'conica_alpha', 'akcelik_j', 'akcelik_t'):
            self.assertEqual(orig[chave], 'oficial')

    def test_assignment_param_keys_contem_vdf(self):
        from desire_lines.traffic_panel import TrafficAssignmentPanel

        for chave in ('funcao_atraso', 'conica_alpha', 'akcelik_j', 'akcelik_t'):
            self.assertIn(chave, TrafficAssignmentPanel.ASSIGNMENT_PARAM_KEYS)


class TestEquilibrioComVdfPorArco(unittest.TestCase):
    """`funcao_atraso` por arco entra no custo do equilíbrio (rede de 2 rotas)."""

    @staticmethod
    def _rede(params_rota2):
        from desire_lines.traffic.graph import build_graph

        n_a, n_b = (0.0, 0.0), (10.0, 0.0)
        # Duas rotas paralelas idênticas: t0 = 10 min, c = 1000 veíc/h
        arc1 = Arc('r1', 'L1', n_a, n_b, 10.0, 10.0, 1000.0, 'rodoviario', {}, {}, [])
        arc2 = Arc('r2', 'L2', n_a, n_b, 10.0, 10.0, 1000.0, 'rodoviario',
                   params_rota2, {}, [])
        return build_graph([arc1, arc2]), [(n_a, n_b, 2000.0)]

    def test_conica_num_arco_muda_a_divisao(self):
        from desire_lines.traffic.assignment import assign

        demanda = 2000.0

        # Referência: BPR nas duas rotas -> divisão simétrica 1000/1000
        graph, od = self._rede({})
        fluxos_bpr, _, _ = assign(graph, od_pairs=od, method='bfw',
                                  max_iter=200, gap_tol=1e-8)
        self.assertAlmostEqual(fluxos_bpr[0], 1000.0, delta=1.0)
        self.assertAlmostEqual(fluxos_bpr[1], 1000.0, delta=1.0)

        # Rota 2 com função cônica (alpha = 4): t(c) = 2·t0, mais íngreme que a BPR
        graph, od = self._rede({'funcao_atraso': 'conica', 'conica_alpha': 4.0})
        fluxos, _, _ = assign(graph, od_pairs=od, method='bfw',
                              max_iter=200, gap_tol=1e-8)

        # Equilíbrio à mão: bisseção em v1 de bpr(10, v1) = conica(10, D - v1)
        lo, hi = 0.0, demanda
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            dif = vdf.bpr(10.0, mid, 1000.0) - vdf.conica(10.0, demanda - mid, 1000.0, 4.0)
            if dif < 0.0:
                lo = mid
            else:
                hi = mid
        v1_esperado = 0.5 * (lo + hi)

        self.assertGreater(v1_esperado, 1050.0)  # a divisão muda de fato
        self.assertAlmostEqual(fluxos[0], v1_esperado, delta=2.0)
        self.assertAlmostEqual(fluxos[0] + fluxos[1], demanda, delta=1e-6)
        self.assertAlmostEqual(
            vdf.bpr(10.0, fluxos[0], 1000.0),
            vdf.conica(10.0, fluxos[1], 1000.0, 4.0),
            delta=0.05,
        )


if __name__ == '__main__':
    unittest.main()
