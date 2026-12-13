# coding=utf-8
"""Testes unitários para o SUE (traffic/sue.py): Dial (A2) e assign_sue (MSA)."""

import math
import unittest
from unittest import mock

from desire_lines.traffic import progresso
from desire_lines.traffic import sue
from desire_lines.traffic.assignment import (
    VALID_METHODS,
    aon_load,
    assign,
    bpr_time,
)
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.multiclass import Classe, assign_multiclasse
from desire_lines.traffic.network import Arc, CONNECTOR_LINK_ID
from desire_lines.traffic.sue import THETA_DEFAULT, assign_sue, dial_load


def _arco(arc_id, u, v, t0, cap=1000.0):
    return Arc(
        arc_id=arc_id,
        link_id=arc_id,
        from_node=u,
        to_node=v,
        length=max(float(t0), 0.0) * 1000.0,
        t0=t0,
        capacity=cap,
        scope='rodoviario',
        params={},
        sources={},
        geometry=[u, v],
    )


def _conferir_conservacao(test_case, graph, flows, od_alocados, delta=1e-9):
    """Confere conservação de fluxo em todos os nós da rede.

    Para cada nó n: sum(saída) - sum(entrada) == produção(n) - atração(n).
    """
    liquido_rede = {n: 0.0 for n in graph.nodes}
    for arc, f in zip(graph.arcs, flows):
        test_case.assertGreaterEqual(f, 0.0)
        liquido_rede[arc.from_node] += f
        liquido_rede[arc.to_node] -= f

    liquido_od = {n: 0.0 for n in graph.nodes}
    for u, v, d in od_alocados:
        liquido_od[u] += d
        liquido_od[v] -= d

    for n in graph.nodes:
        test_case.assertAlmostEqual(
            liquido_rede[n],
            liquido_od[n],
            delta=delta,
            msg=f"Conservação de fluxo violada no nó {n!r}",
        )


class TestDialDuasRotasParalelas(unittest.TestCase):
    """2 rotas paralelas sem congestionamento conferidas contra p1 = 1/(1+exp(θ(c1-c2)))."""

    def test_arcos_paralelos_diretos_formula_logit(self):
        n_a, n_b = (0.0, 0.0), (10.0, 0.0)
        c1, c2 = 10.0, 14.0
        demanda = 1000.0
        graph = build_graph([
            _arco('r1', n_a, n_b, c1),
            _arco('r2', n_a, n_b, c2),
        ])
        od = [(n_a, n_b, demanda)]

        for theta in (0.05, 0.2, 0.5, 1.0, 2.5):
            flows, stats = dial_load(graph, od_pairs=od, theta=theta)
            p1 = 1.0 / (1.0 + math.exp(theta * (c1 - c2)))
            self.assertAlmostEqual(flows[0], demanda * p1, places=9)
            self.assertAlmostEqual(flows[1], demanda * (1.0 - p1), places=9)
            self.assertAlmostEqual(flows[0] + flows[1], demanda, places=9)
            self.assertEqual(stats['allocated'], 1)
            self.assertEqual(stats['unreachable'], 0)
            self.assertEqual(stats['ignored'], 0)

    def test_diamante_duas_rotas_de_dois_arcos_formula_logit(self):
        n_o, n_a, n_b, n_d = (0.0, 0.0), (5.0, 5.0), (5.0, -5.0), (10.0, 0.0)
        # Rota norte: 4 + 6 = 10; rota sul: 5 + 9 = 14 (ambas eficientes: r(A)=4 < 10, r(B)=5 < 10)
        c1, c2 = 10.0, 14.0
        demanda = 800.0
        graph = build_graph([
            _arco('oa', n_o, n_a, 4.0),
            _arco('ad', n_a, n_d, 6.0),
            _arco('ob', n_o, n_b, 5.0),
            _arco('bd', n_b, n_d, 9.0),
        ])
        od = [(n_o, n_d, demanda)]

        for theta in (0.1, 0.35, 1.2):
            flows, _ = dial_load(graph, od_pairs=od, theta=theta)
            p1 = 1.0 / (1.0 + math.exp(theta * (c1 - c2)))
            self.assertAlmostEqual(flows[0], demanda * p1, places=9)
            self.assertAlmostEqual(flows[1], demanda * p1, places=9)
            self.assertAlmostEqual(flows[2], demanda * (1.0 - p1), places=9)
            self.assertAlmostEqual(flows[3], demanda * (1.0 - p1), places=9)

    def test_custos_sobrescritos_alteram_divisao_logit(self):
        n_a, n_b = (0.0, 0.0), (10.0, 0.0)
        demanda = 500.0
        graph = build_graph([
            _arco('r1', n_a, n_b, 10.0),
            _arco('r2', n_a, n_b, 20.0),
        ])
        od = [(n_a, n_b, demanda)]
        theta = 0.4

        # Inverte os custos via dict: agora r2 (8.0) é mais barata que r1 (15.0)
        flows, _ = dial_load(graph, custos={'r1': 15.0, 'r2': 8.0}, od_pairs=od, theta=theta)
        p1 = 1.0 / (1.0 + math.exp(theta * (15.0 - 8.0)))
        self.assertAlmostEqual(flows[0], demanda * p1, places=9)
        self.assertAlmostEqual(flows[1], demanda * (1.0 - p1), places=9)

        # Custos iguais via lista -> divisão 50/50
        flows_eq, _ = dial_load(graph, custos=[12.0, 12.0], od_pairs=od, theta=theta)
        self.assertAlmostEqual(flows_eq[0], demanda * 0.5, places=9)
        self.assertAlmostEqual(flows_eq[1], demanda * 0.5, places=9)


class TestDialLimitesTheta(unittest.TestCase):
    """Comportamento assintótico: θ muito grande ⇒ AoN; θ → 0 ⇒ divisão igual entre rotas eficientes."""

    def test_theta_muito_grande_coincide_com_aon(self):
        n_o, n_a, n_b, n_c, n_d = (
            (0.0, 0.0),
            (3.0, 3.0),
            (3.0, -3.0),
            (7.0, 0.0),
            (10.0, 0.0),
        )
        graph = build_graph([
            _arco('oa', n_o, n_a, 2.0),
            _arco('ac', n_a, n_c, 3.0),   # O->A->C = 5
            _arco('ob', n_o, n_b, 4.0),
            _arco('bc', n_b, n_c, 5.0),   # O->B->C = 9
            _arco('cd', n_c, n_d, 2.0),   # O->...->D via A = 7
            _arco('ad', n_a, n_d, 8.0),   # O->A->D = 10
            _arco('bd', n_b, n_d, 7.0),   # O->B->D = 11
        ])
        od = [
            (n_o, n_c, 300.0),
            (n_o, n_d, 700.0),
            (n_a, n_d, 250.0),
        ]

        aon_flows, aon_stats = aon_load(graph, od_pairs=od)
        for theta in (100.0, 1e6):
            dial_flows, dial_stats = dial_load(graph, od_pairs=od, theta=theta)
            for f_dial, f_aon in zip(dial_flows, aon_flows):
                self.assertAlmostEqual(f_dial, f_aon, places=9)
            self.assertEqual(dial_stats, aon_stats)

    def test_theta_tendendo_a_zero_divide_igualmente_entre_rotas_eficientes(self):
        n_o, n_a, n_b, n_c, n_d = (
            (0.0, 0.0),
            (4.0, 4.0),
            (4.0, 0.0),
            (4.0, -4.0),
            (10.0, 0.0),
        )
        # 3 rotas eficientes com custos distintos: 10, 15 e 22
        # (nós intermediários têm r(A)=3, r(B)=4, r(C)=6, todos < r(D)=10)
        graph = build_graph([
            _arco('oa', n_o, n_a, 3.0),
            _arco('ad', n_a, n_d, 7.0),   # custo 10
            _arco('ob', n_o, n_b, 4.0),
            _arco('bd', n_b, n_d, 11.0),  # custo 15
            _arco('oc', n_o, n_c, 6.0),
            _arco('cd', n_c, n_d, 16.0),  # custo 22
        ])
        demanda = 900.0
        od = [(n_o, n_d, demanda)]

        for theta in (0.0, 1e-9):
            flows, _ = dial_load(graph, od_pairs=od, theta=theta)
            for f in flows:
                self.assertAlmostEqual(f, demanda / 3.0, delta=1e-4)

    def test_theta_zero_ignora_rota_ineficiente(self):
        """Rota que passa por nó mais distante que o destino não é eficiente e recebe 0."""
        n_o, n_a, n_b, n_x, n_d = (
            (0.0, 0.0),
            (4.0, 4.0),
            (4.0, -4.0),
            (12.0, 8.0),
            (10.0, 0.0),
        )
        # r(O)=0, r(A)=3, r(B)=5, r(D)=10, r(X)=15 > r(D)=10 -> X->D é ineficiente
        graph = build_graph([
            _arco('oa', n_o, n_a, 3.0),
            _arco('ad', n_a, n_d, 7.0),   # eficiente (custo 10)
            _arco('ob', n_o, n_b, 5.0),
            _arco('bd', n_b, n_d, 9.0),   # eficiente (custo 14)
            _arco('ox', n_o, n_x, 15.0),
            _arco('xd', n_x, n_d, 1.0),   # ineficiente (r(X)=15 > r(D)=10)
        ])
        demanda = 600.0
        od = [(n_o, n_d, demanda)]

        for theta in (0.0, 1e-9):
            flows, _ = dial_load(graph, od_pairs=od, theta=theta)
            self.assertAlmostEqual(flows[0], 300.0, delta=1e-4)
            self.assertAlmostEqual(flows[1], 300.0, delta=1e-4)
            self.assertAlmostEqual(flows[2], 300.0, delta=1e-4)
            self.assertAlmostEqual(flows[3], 300.0, delta=1e-4)
            self.assertEqual(flows[4], 0.0)
            self.assertEqual(flows[5], 0.0)


class TestDialArcoCustoZero(unittest.TestCase):
    """Arcos de custo zero (conectores, intermediários, cadeias, mão dupla) não bloqueiam fluxo."""

    def test_conectores_custo_zero_nao_bloqueiam_e_preservam_logit(self):
        z1 = (CONNECTOR_LINK_ID, 'Z1')
        z2 = (CONNECTOR_LINK_ID, 'Z2')
        n_a, n_b = (0.0, 0.0), (10.0, 0.0)
        c1, c2 = 8.0, 12.0
        demanda = 1000.0
        theta = 0.5

        graph = build_graph([
            _arco('c_out', z1, n_a, 0.0),
            _arco('r1', n_a, n_b, c1),
            _arco('r2', n_a, n_b, c2),
            _arco('c_in', n_b, z2, 0.0),
        ])
        zone_node = {'Z1': z1, 'Z2': z2}
        flows, stats = dial_load(
            graph, od_pairs=[('Z1', 'Z2', demanda)], zone_node=zone_node, theta=theta
        )

        p1 = 1.0 / (1.0 + math.exp(theta * (c1 - c2)))
        self.assertAlmostEqual(flows[0], demanda, places=9)
        self.assertAlmostEqual(flows[1], demanda * p1, places=9)
        self.assertAlmostEqual(flows[2], demanda * (1.0 - p1), places=9)
        self.assertAlmostEqual(flows[3], demanda, places=9)
        self.assertEqual(stats['allocated'], 1)
        _conferir_conservacao(self, graph, flows, [(z1, z2, demanda)])

    def test_arco_custo_zero_no_meio_de_rota_nao_bloqueia(self):
        n_o, n_a, n_b, n_d = (0.0, 0.0), (3.0, 3.0), (6.0, 3.0), (10.0, 0.0)
        # Rota 1: O->A (3) -> B (0) -> D (7) => custo 10
        # Rota 2: O->D (13)                  => custo 13
        demanda = 400.0
        theta = 0.3
        graph = build_graph([
            _arco('oa', n_o, n_a, 3.0),
            _arco('ab_zero', n_a, n_b, 0.0),
            _arco('bd', n_b, n_d, 7.0),
            _arco('od', n_o, n_d, 13.0),
        ])
        od = [(n_o, n_d, demanda)]

        flows, _ = dial_load(graph, od_pairs=od, theta=theta)
        p1 = 1.0 / (1.0 + math.exp(theta * (10.0 - 13.0)))
        self.assertAlmostEqual(flows[0], demanda * p1, places=9)
        self.assertAlmostEqual(flows[1], demanda * p1, places=9)
        self.assertAlmostEqual(flows[2], demanda * p1, places=9)
        self.assertAlmostEqual(flows[3], demanda * (1.0 - p1), places=9)
        _conferir_conservacao(self, graph, flows, od)

    def test_cadeia_e_ciclo_custo_zero_sem_bloqueio_nem_loop(self):
        n_o, n_a, n_b, n_d = (0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0)
        demanda = 250.0
        # A <-> B ambos de custo 0: pela ordem de fechamento, apenas A -> B é eficiente
        graph = build_graph([
            _arco('oa', n_o, n_a, 0.0),
            _arco('ab', n_a, n_b, 0.0),
            _arco('ba', n_b, n_a, 0.0),
            _arco('bd', n_b, n_d, 0.0),
        ])
        od = [(n_o, n_d, demanda)]

        flows, stats = dial_load(graph, od_pairs=od, theta=0.5)
        self.assertAlmostEqual(flows[0], demanda, places=9)
        self.assertAlmostEqual(flows[1], demanda, places=9)
        self.assertEqual(flows[2], 0.0)
        self.assertAlmostEqual(flows[3], demanda, places=9)
        self.assertEqual(stats['allocated'], 1)
        _conferir_conservacao(self, graph, flows, od)


class TestDialConservacaoEMultiplosDestinos(unittest.TestCase):
    """Conservação de fluxo por nó e carregamento de todos os destinos da origem de uma vez."""

    @staticmethod
    def _grade_3x3():
        """Grade 3x3 bidirecional com custos variados."""
        nos = {(i, j): (float(i), float(j)) for i in range(3) for j in range(3)}
        arcos = []
        for i in range(3):
            for j in range(3):
                u = nos[(i, j)]
                if i + 1 < 3:
                    v = nos[(i + 1, j)]
                    c = 2.0 + 0.5 * i + 0.3 * j
                    arcos.append(_arco(f'h_{i}_{j}_fw', u, v, c))
                    arcos.append(_arco(f'h_{i}_{j}_bw', v, u, c + 0.2))
                if j + 1 < 3:
                    v = nos[(i, j + 1)]
                    c = 2.5 + 0.4 * i + 0.2 * j
                    arcos.append(_arco(f'v_{i}_{j}_fw', u, v, c))
                    arcos.append(_arco(f'v_{i}_{j}_bw', v, u, c + 0.1))
        return build_graph(arcos), nos

    def test_conservacao_por_no_multi_origem_multi_destino(self):
        graph, nos = self._grade_3x3()
        od = [
            (nos[(0, 0)], nos[(2, 2)], 500.0),
            (nos[(0, 0)], nos[(2, 0)], 200.0),
            (nos[(0, 0)], nos[(0, 2)], 150.0),
            (nos[(0, 0)], nos[(1, 1)], 100.0),
            (nos[(2, 0)], nos[(0, 2)], 320.0),
            (nos[(2, 2)], nos[(0, 0)], 410.0),
            (nos[(1, 0)], nos[(1, 2)], 180.0),
        ]

        for theta in (0.0, 0.2, 1.0, 50.0):
            flows, stats = dial_load(graph, od_pairs=od, theta=theta)
            self.assertEqual(stats['allocated'], len(od))
            self.assertEqual(stats['unreachable'], 0)
            self.assertEqual(stats['ignored'], 0)
            _conferir_conservacao(self, graph, flows, od, delta=1e-8)

    def test_todos_destinos_da_origem_em_um_unico_dijkstra(self):
        graph, nos = self._grade_3x3()
        # 5 destinos a partir de 2 origens distintas => exatamente 2 execuções de Dijkstra
        od = [
            (nos[(0, 0)], nos[(2, 2)], 100.0),
            (nos[(0, 0)], nos[(2, 0)], 200.0),
            (nos[(0, 0)], nos[(0, 2)], 300.0),
            (nos[(0, 0)], nos[(1, 2)], 150.0),
            (nos[(2, 2)], nos[(0, 0)], 250.0),
        ]

        with mock.patch.object(
            sue, '_dijkstra_fechamento', wraps=sue._dijkstra_fechamento
        ) as spy_dijkstra:
            flows_juntos, stats = dial_load(graph, od_pairs=od, theta=0.5)
            self.assertEqual(spy_dijkstra.call_count, 2)

        # Conferência por linearidade: carregar todos juntos == soma de carregar cada par separado
        soma_separados = [0.0] * len(graph.arcs)
        for par in od:
            f_par, _ = dial_load(graph, od_pairs=[par], theta=0.5)
            for i, val in enumerate(f_par):
                soma_separados[i] += val

        for f_junto, f_sep in zip(flows_juntos, soma_separados):
            self.assertAlmostEqual(f_junto, f_sep, delta=1e-9)
        self.assertEqual(stats['allocated'], len(od))


class TestDialContratoIgualAonLoad(unittest.TestCase):
    """stats, formatos de od_pairs, zone_node e validações de entrada."""

    def setUp(self):
        self.n_a, self.n_b, self.n_iso = (0.0, 0.0), (10.0, 0.0), (50.0, 50.0)
        self.graph = build_graph([
            _arco('r1', self.n_a, self.n_b, 10.0),
            _arco('r2', self.n_a, self.n_b, 15.0),
            _arco('to_iso', self.n_a, self.n_iso, 5.0),
        ])

    def test_stats_identico_ao_aon_load(self):
        od = [
            (self.n_a, self.n_b, 100.0),        # alocado
            (self.n_a, self.n_b, 50.0),         # alocado (mesmo par repetido)
            (self.n_iso, self.n_b, 80.0),       # inalcançável
            (self.n_a, self.n_a, 40.0),         # ignorado (origem == destino)
            (self.n_a, self.n_b, 0.0),          # ignorado (fluxo <= 0)
            (self.n_a, self.n_b, -10.0),        # ignorado (fluxo < 0)
            ((999.0, 999.0), self.n_b, 30.0),   # ignorado (origem fora do grafo)
            (self.n_a, (999.0, 999.0), 30.0),   # ignorado (destino fora do grafo)
        ]

        _, stats_aon = aon_load(self.graph, od_pairs=od)
        flows_dial, stats_dial = dial_load(self.graph, od_pairs=od, theta=0.5)

        self.assertEqual(stats_dial, stats_aon)
        self.assertEqual(stats_dial['allocated'], 2)
        self.assertEqual(stats_dial['unreachable'], 1)
        self.assertEqual(stats_dial['ignored'], 5)
        self.assertAlmostEqual(flows_dial[0] + flows_dial[1], 150.0, places=9)

    def test_od_vazio_e_formatos_suportados(self):
        flows_vazio, stats_vazio = dial_load(self.graph, od_pairs=[])
        _, stats_aon_vazio = aon_load(self.graph, od_pairs=[])
        self.assertEqual(flows_vazio, [0.0, 0.0, 0.0])
        self.assertEqual(stats_vazio, stats_aon_vazio)

        # dict {(o, d): flow}, tuplas ((o, d), flow) e zone_node callable
        zn = {0: self.n_a, 1: self.n_b}
        f_dict, _ = dial_load(self.graph, od_pairs={(0, 1): 200.0}, zone_node=zn, theta=0.3)
        f_nested, _ = dial_load(
            self.graph, od_pairs=[((0, 1), 200.0)], zone_node=lambda z: zn.get(z), theta=0.3
        )
        self.assertEqual(f_dict, f_nested)

    def test_theta_e_custos_invalidos_levantam(self):
        for bad_theta in (-0.1, -10.0, float('nan'), float('inf'), float('-inf')):
            with self.assertRaises(ValueError):
                dial_load(self.graph, od_pairs=[], theta=bad_theta)

        with self.assertRaises(ValueError):
            dial_load(self.graph, custos=[-1.0, 10.0, 5.0], od_pairs=[(self.n_a, self.n_b, 10.0)])


class TestAssignSueContrato(unittest.TestCase):
    """`assign_sue` e `assign(method='sue')`: contrato D10 (fluxos, historico, stats)."""

    def setUp(self):
        self.n_a, self.n_b = (0.0, 0.0), (10.0, 0.0)
        # 2 rotas paralelas congestionadas (v/c > 1 na rota principal)
        self.graph = build_graph([
            _arco('r1', self.n_a, self.n_b, 10.0, cap=800.0),
            _arco('r2', self.n_a, self.n_b, 14.0, cap=800.0),
        ])
        self.od = [(self.n_a, self.n_b, 1500.0)]

    def test_contrato_tripla_via_assign_e_direto(self):
        progress_calls = []
        fluxos, historico, stats = assign(
            self.graph, od_pairs=self.od, method='sue', theta=0.8, max_iter=12,
            progress=lambda k, m: progress_calls.append((k, m)),
        )

        # fluxos: lista de floats >= 0, um por arco, conservando a demanda
        self.assertIsInstance(fluxos, list)
        self.assertEqual(len(fluxos), len(self.graph.arcs))
        for f in fluxos:
            self.assertIsInstance(f, float)
            self.assertGreaterEqual(f, 0.0)
        self.assertAlmostEqual(sum(fluxos), 1500.0, places=6)

        # historico: 1 dict por iteração com {'iter', 'max_diff', 'gap'}
        self.assertIsInstance(historico, list)
        self.assertGreaterEqual(len(historico), 1)
        self.assertEqual(historico[0], {'iter': 1, 'max_diff': 0.0, 'gap': None})
        for idx, h in enumerate(historico, start=1):
            self.assertEqual(h['iter'], idx)
            self.assertIn('max_diff', h)
            self.assertIn('gap', h)

        # stats: contadores da carga + campos D10
        self.assertEqual(stats['method'], 'sue')
        self.assertEqual(stats['metodo'], 'sue')
        self.assertEqual(stats['iterations'], len(historico))
        self.assertEqual(stats['iteracoes'], len(historico))
        self.assertEqual(stats['gap'], historico[-1]['gap'])
        self.assertEqual(stats['allocated'], 1)
        self.assertEqual(stats['unreachable'], 0)
        self.assertEqual(stats['ignored'], 0)

        # progress(iter, max_iter) a cada iteração
        self.assertEqual(progress_calls[0], (1, 12))
        for k, total in progress_calls:
            self.assertEqual(total, 12)
            self.assertGreaterEqual(k, 1)

        # Chamada direta devolve o mesmo contrato
        fluxos_d, _historico_d, stats_d = assign_sue(
            self.graph, od_pairs=self.od, theta=0.8, max_iter=12
        )
        self.assertEqual(fluxos_d, fluxos)
        self.assertEqual(stats_d['metodo'], 'sue')
        self.assertEqual(stats_d['theta'], 0.8)

        # 'sue' é método de primeira classe em assign
        self.assertIn('sue', VALID_METHODS)

    def test_stats_theta_registrado(self):
        for theta in (0.25, 1.0, 7.5, 2):
            _, _, stats = assign(
                self.graph, od_pairs=self.od, method='sue', theta=theta, max_iter=5
            )
            self.assertIsInstance(stats['theta'], float)
            self.assertEqual(stats['theta'], float(theta))
            self.assertEqual(stats['theta_origem'], 'usuario')

        # assign_sue direto sem theta usa o THETA_DEFAULT e o registra
        _, _, stats = assign_sue(self.graph, od_pairs=self.od, max_iter=5)
        self.assertEqual(stats['theta'], THETA_DEFAULT)
        self.assertEqual(stats['theta_origem'], 'padrao')

    def test_sem_theta_positivo_assign_levanta_valueerror(self):
        for bad_theta in (None, 0, 0.0, -1, -0.5, 'abc', float('nan'),
                          float('inf'), float('-inf')):
            with self.assertRaises(ValueError):
                assign(self.graph, od_pairs=self.od, method='sue', theta=bad_theta)

        # método desconhecido continua sendo recusado
        with self.assertRaises(ValueError):
            assign(self.graph, od_pairs=self.od, method='bogus')

    def test_registro_nao_suportado_levanta_valueerror(self):
        with self.assertRaises(ValueError):
            assign(self.graph, od_pairs=self.od, method='sue', theta=1.0, registro={})
        with self.assertRaises(ValueError):
            assign_sue(self.graph, od_pairs=self.od, theta=1.0, registro={})

    def test_multiclasse_sue_classe_unica_levanta_valueerror(self):
        classes = [Classe('L', self.od, 1.0, False)]
        with self.assertRaises(ValueError) as ctx:
            assign_multiclasse(self.graph, classes=classes, method='sue')
        msg = str(ctx.exception).lower()
        self.assertIn('sue', msg)
        self.assertIn('classe única', msg)

    def test_gap_e_de_fluxo_formula_da_a2(self):
        """historico[k]['gap'] = Σ|y_k − x_k| / Σ x_k (gap de fluxo, não de Wardrop)."""
        fluxos, historico, _ = assign(
            self.graph, od_pairs=self.od, method='sue', theta=0.5, max_iter=2
        )

        # Replica as 2 iterações com as peças públicas (Dial + BPR)
        v1, _ = dial_load(self.graph, custos=[10.0, 14.0], od_pairs=self.od, theta=0.5)
        custos_2 = [
            bpr_time(10.0, v1[0], 800.0),
            bpr_time(14.0, v1[1], 800.0),
        ]
        y2, _ = dial_load(self.graph, custos=custos_2, od_pairs=self.od, theta=0.5)

        self.assertEqual(len(historico), 2)
        gap_esperado = sum(abs(y - x) for y, x in zip(y2, v1)) / sum(v1)
        self.assertAlmostEqual(historico[1]['gap'], gap_esperado, places=12)
        # x_2 = x_1 + (y_2 − x_1)/2 (MSA)
        for f, x, y in zip(fluxos, v1, y2):
            self.assertAlmostEqual(f, x + (y - x) / 2.0, places=12)


class TestAssignSueThetaGrandeConvergeParaBfw(unittest.TestCase):
    """θ grande ⇒ SUE (Dial + MSA) converge para o BFW (UE) na rede congestionada de 2 rotas."""

    def setUp(self):
        self.n_a, self.n_b = (0.0, 0.0), (10.0, 0.0)
        self.graph = build_graph([
            _arco('r1', self.n_a, self.n_b, 10.0, cap=800.0),
            _arco('r2', self.n_a, self.n_b, 12.0, cap=800.0),
        ])
        self.od = [(self.n_a, self.n_b, 1500.0)]

    def test_theta_grande_converge_para_bfw(self):
        flows_bfw, _, _ = assign(
            self.graph, od_pairs=self.od, method='bfw', max_iter=300, gap_tol=1e-9
        )
        flows_sue, _, stats_sue = assign(
            self.graph, od_pairs=self.od, method='sue', theta=20.0, max_iter=100
        )
        # Tolerância declarada: 15 veíc/h (~1% da demanda de 1500 veíc/h).
        # SUE(θ) → UE quando θ → ∞; com θ = 20 1/min e MSA em 100 iterações o
        # desvio observado é ~1,5 veíc/h (viés O(1/θ) + truncamento da MSA);
        # a tolerância declara margem de 10× para robustez entre plataformas.
        tolerancia = 15.0
        for f_sue, f_bfw in zip(flows_sue, flows_bfw):
            self.assertAlmostEqual(f_sue, f_bfw, delta=tolerancia)
        self.assertEqual(stats_sue['metodo'], 'sue')
        self.assertEqual(stats_sue['theta'], 20.0)

        # Contraste: θ moderado espalha o fluxo e NÃO reproduz o BFW
        flows_suave, _, _ = assign(
            self.graph, od_pairs=self.od, method='sue', theta=0.2, max_iter=100
        )
        desvio = max(abs(f - g) for f, g in zip(flows_suave, flows_bfw))
        self.assertGreater(desvio, 50.0)


class TestAssignSueEquilibrioLogitAMao(unittest.TestCase):
    """Ponto fixo SUE em 2 rotas paralelas congestionadas conferido contra bisseção à mão."""

    def setUp(self):
        self.n_a, self.n_b = (0.0, 0.0), (10.0, 0.0)
        self.t0_1 = 10.0
        self.t0_2 = 12.0
        self.cap = 800.0
        self.demanda = 1500.0
        self.graph = build_graph([
            _arco('r1', self.n_a, self.n_b, self.t0_1, cap=self.cap),
            _arco('r2', self.n_a, self.n_b, self.t0_2, cap=self.cap),
        ])
        self.od = [(self.n_a, self.n_b, self.demanda)]

    @staticmethod
    def _ponto_fixo_bissecao(t0_1, t0_2, cap, demanda, theta):
        """Resolve f1 = D / (1 + exp(θ · (t1(f1) - t2(D - f1)))) por bisseção em [0, D].

        BPR escrita à mão (alpha=0,15, beta=4), independente do código de
        produção — a referência do teste usa só `math.exp` e esta fórmula.
        """
        lo, hi = 0.0, demanda
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            t1 = t0_1 * (1.0 + 0.15 * (mid / cap) ** 4)
            t2 = t0_2 * (1.0 + 0.15 * ((demanda - mid) / cap) ** 4)
            alvo = demanda / (1.0 + math.exp(theta * (t1 - t2)))
            if mid < alvo:
                lo = mid
            else:
                hi = mid
        f1 = 0.5 * (lo + hi)
        return f1, demanda - f1

    def test_ponto_fixo_sue_duas_rotas_congestionadas_e_razao_logit(self):
        theta = 0.5
        f1_ref, f2_ref = self._ponto_fixo_bissecao(
            self.t0_1, self.t0_2, self.cap, self.demanda, theta
        )

        flows, _, stats = assign(
            self.graph,
            od_pairs=self.od,
            method='sue',
            theta=theta,
            max_iter=200,
            gap_tol=1e-6,
        )

        self.assertAlmostEqual(flows[0] + flows[1], self.demanda, places=6)
        self.assertEqual(stats['metodo'], 'sue')
        self.assertEqual(stats['theta'], theta)

        # Tolerância declarada: 0,01 veíc/h (< 0,001% da demanda de 1500 veíc/h).
        # Com θ = 0,5 e gap_tol = 1e-6 a MSA fecha em ~19 iterações com desvio
        # observado de ~1,4e-4 veíc/h frente à raiz da bisseção.
        tolerancia_fluxo = 1e-2
        self.assertAlmostEqual(flows[0], f1_ref, delta=tolerancia_fluxo)
        self.assertAlmostEqual(flows[1], f2_ref, delta=tolerancia_fluxo)

        # Conferência da razão logit nos tempos BPR de equilíbrio:
        # f1 / f2 == exp(-θ · (t1(f1) - t2(f2)))
        t1_eq = self.t0_1 * (1.0 + 0.15 * (flows[0] / self.cap) ** 4)
        t2_eq = self.t0_2 * (1.0 + 0.15 * (flows[1] / self.cap) ** 4)
        razao_observada = flows[0] / flows[1]
        razao_logit = math.exp(-theta * (t1_eq - t2_eq))
        self.assertAlmostEqual(razao_observada, razao_logit, delta=1e-4)
        # Diferente do UE determinístico, no SUE com θ finito t1_eq < t2_eq
        self.assertLess(t1_eq, t2_eq)

    def test_theta_tendendo_a_zero_divide_igualmente_com_t0_diferentes(self):
        theta = 1e-6
        flows, _, stats = assign(
            self.graph,
            od_pairs=self.od,
            method='sue',
            theta=theta,
        )

        self.assertAlmostEqual(flows[0] + flows[1], self.demanda, places=6)
        self.assertEqual(stats['metodo'], 'sue')
        self.assertEqual(stats['theta'], theta)

        # Tolerância declarada: 0,05 veíc/h (~0,003% da demanda de 1500 veíc/h).
        # Com θ = 1e-6 e Δt ≈ 2,2 min nos fluxos 750/750, o desvio teórico de
        # 1/(1 + exp(θ·Δt)) em relação a 0,5 é ~D·θ·|Δt|/4 ≈ 8e-4 veíc/h;
        # a tolerância dá margem folgada mantendo a verificação estreita.
        tolerancia = 0.05
        self.assertAlmostEqual(flows[0], 750.0, delta=tolerancia)
        self.assertAlmostEqual(flows[1], 750.0, delta=tolerancia)


class TestAssignSueProgresso(unittest.TestCase):
    """Notificação de progresso com gap e cancelamento na SUE (D3)."""

    def setUp(self):
        self.n_a, self.n_b = (0.0, 0.0), (10.0, 0.0)
        self.graph = build_graph([
            _arco('r1', self.n_a, self.n_b, 10.0, cap=800.0),
            _arco('r2', self.n_a, self.n_b, 14.0, cap=800.0),
        ])
        self.od = [(self.n_a, self.n_b, 1500.0)]

    def test_progresso_aceita_gap_recebe_gap_do_historico(self):
        class GravadorGap:
            aceita_gap = True

            def __init__(self):
                self.chamadas = []

            def __call__(self, k, total, gap=None):
                self.chamadas.append((k, total, gap))

        gravador = GravadorGap()
        _, historico, _ = assign(
            self.graph,
            od_pairs=self.od,
            method='sue',
            theta=0.8,
            max_iter=6,
            gap_tol=1e-12,
            progress=gravador,
        )
        self.assertEqual(len(gravador.chamadas), len(historico))
        self.assertGreater(len(historico), 2)
        self.assertEqual(
            [(k, g) for k, _, g in gravador.chamadas],
            [(h['iter'], h['gap']) for h in historico],
        )
        self.assertTrue(all(total == 6 for _, total, _ in gravador.chamadas))
        self.assertIsNone(gravador.chamadas[0][2])
        self.assertTrue(all(g is not None for _, _, g in gravador.chamadas[1:]))

        eventos = []
        p = progresso.Progresso(
            etapa='SUE',
            atualizar=lambda pct, txt: eventos.append((pct, txt)),
        )
        _, historico_p, _ = assign_sue(
            self.graph,
            od_pairs=self.od,
            theta=0.8,
            max_iter=5,
            gap_tol=1e-12,
            progress=p,
        )
        self.assertEqual(len(eventos), len(historico_p))
        self.assertNotIn('gap', eventos[0][1])
        self.assertIn(f"{historico_p[1]['gap']:.2e}", eventos[1][1])

    def test_cancelado_na_segunda_iteracao_interrompe_sue(self):
        chamadas = []

        def on_progress(k, _total):
            chamadas.append(k)
            if k == 2:
                raise progresso.Cancelado('cancelado na 2a iteracao')

        with self.assertRaises(progresso.Cancelado):
            assign(
                self.graph,
                od_pairs=self.od,
                method='sue',
                theta=0.8,
                max_iter=10,
                gap_tol=1e-12,
                progress=on_progress,
            )
        self.assertEqual(chamadas, [1, 2])


if __name__ == '__main__':
    unittest.main()
