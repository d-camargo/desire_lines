# coding=utf-8
import unittest
from unittest import mock
from desire_lines.traffic.network import Arc
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.assignment import (
    bpr_time,
    aon_load,
    assign_aon,
    assign_msa,
    assign_fw,
    assign_cfw,
    assign_bfw,
    assign,
    VALID_METHODS,
    _bpr_coeffs,
    _bpr_derivative,
    _cfw_alpha,
    _bfw_coefs,
)
from desire_lines.traffic import aon_csgraph
from desire_lines.traffic import assignment as assignment_mod
from desire_lines.traffic import progresso


class TestBprTime(unittest.TestCase):
    """Testes para a função bpr_time (passo 12)."""

    def test_bpr_time_zero_flow(self):
        """BPR em v=0 devolve t0."""
        self.assertEqual(bpr_time(10.0, 0, 1000), 10.0)

    def test_bpr_time_capacity_flow(self):
        """BPR em v=c devolve 1.15*t0 com alpha=0.15 e beta=4.0."""
        self.assertAlmostEqual(bpr_time(10.0, 1000, 1000), 11.5, places=5)

    def test_bpr_time_zero_capacity(self):
        """Trata c <= 0 de forma definida sem levantar exceção."""
        self.assertEqual(bpr_time(10.0, 0, 0), 10.0)
        t_congested = bpr_time(10.0, 100, 0)
        self.assertGreater(t_congested, 10.0)

    def test_bpr_time_custom_params(self):
        """Testa parâmetros alpha e beta personalizados."""
        res = bpr_time(20.0, 500, 1000, alpha=0.2, beta=2.0)
        # 20.0 * (1 + 0.2 * (0.5)^2) = 20.0 * (1 + 0.05) = 21.0
        self.assertAlmostEqual(res, 21.0, places=5)


class TestAonLoad(unittest.TestCase):
    """Testes para a função aon_load (passo 12)."""

    def setUp(self):
        """Monta uma rede diamante para testes.

        Nós: A=(0,0), B=(10,0), C=(5,5), D=(5,-5)
        Caminho 1 (norte): A -> C -> B (custo total t0 10.0 + 10.0 = 20.0)
        Caminho 2 (sul):   A -> D -> B (custo total t0 5.0 + 5.0 = 10.0)
        """
        self.nA = (0.0, 0.0)
        self.nB = (10.0, 0.0)
        self.nC = (5.0, 5.0)
        self.nD = (5.0, -5.0)

        # Arcos caminho norte
        self.arc1 = Arc("a1", "L1", self.nA, self.nC, 50.0, 10.0, 1000.0, "rodoviario", {}, {}, [])
        self.arc2 = Arc("a2", "L2", self.nC, self.nB, 50.0, 10.0, 1000.0, "rodoviario", {}, {}, [])

        # Arcos caminho sul (mais rápido a fluxo livre)
        self.arc3 = Arc("a3", "L3", self.nA, self.nD, 50.0, 5.0, 1000.0, "rodoviario", {}, {}, [])
        self.arc4 = Arc("a4", "L4", self.nD, self.nB, 50.0, 5.0, 1000.0, "rodoviario", {}, {}, [])

        self.arcs = [self.arc1, self.arc2, self.arc3, self.arc4]
        self.graph = build_graph(self.arcs)

    def test_aon_load_allocates_to_shortest_path(self):
        """`aon_load` põe todo o fluxo do par no caminho mínimo."""
        od_pairs = [(self.nA, self.nB, 500.0)]
        flows, stats = aon_load(self.graph, od_pairs=od_pairs)

        # Caminho sul (a3, a4) deve receber 500.0
        # Caminho norte (a1, a2) deve receber 0.0
        self.assertEqual(flows, [0.0, 0.0, 500.0, 500.0])
        self.assertEqual(stats['allocated'], 1)
        self.assertEqual(stats['unreachable'], 0)
        self.assertEqual(stats['ignored'], 0)

    def test_aon_load_unreachable_destination(self):
        """Conta pares sem rota sem levantar exceção."""
        n_isolated = (99.0, 99.0)
        # Adiciona um nó isolado criando um arco fake até ele sem volta
        isolated_arc = Arc("a_iso", "L_iso", self.nA, n_isolated, 10.0, 5.0, 1000.0, "rodoviario", {}, {}, [])
        graph = build_graph(self.arcs + [isolated_arc])

        # Par de n_isolated para nB (não há arco saindo de n_isolated)
        od_pairs = [(n_isolated, self.nB, 300.0)]
        flows, stats = aon_load(graph, od_pairs=od_pairs)

        self.assertEqual(stats['allocated'], 0)
        self.assertEqual(stats['unreachable'], 1)
        self.assertEqual(stats['ignored'], 0)

    def test_aon_load_ignored_pairs(self):
        """Pares com fluxo <= 0, origem == destino ou fora do grafo são ignorados."""
        od_pairs = [
            (self.nA, self.nA, 100.0),        # Origem == Destino
            (self.nA, self.nB, 0.0),          # Fluxo zero
            ((999.0, 999.0), self.nB, 50.0), # Nó origem fora do grafo
        ]
        flows, stats = aon_load(self.graph, od_pairs=od_pairs)
        self.assertEqual(stats['allocated'], 0)
        self.assertEqual(stats['unreachable'], 0)
        self.assertEqual(stats['ignored'], 3)
        self.assertEqual(sum(flows), 0.0)

    def test_aon_load_with_zone_node_dict(self):
        """Suporta zone_node como dict de mapeamento de centróide para nó da rede."""
        zone_node = {0: self.nA, 1: self.nB}
        od_pairs = [(0, 1, 250.0)]

        flows, stats = aon_load(self.graph, od_pairs=od_pairs, zone_node=zone_node)
        self.assertEqual(flows, [0.0, 0.0, 250.0, 250.0])
        self.assertEqual(stats['allocated'], 1)

    def test_aon_load_custom_custos(self):
        """Passando custos customizados altera a escolha de rota."""
        # Aumenta o custo do caminho sul (a3, a4) para 30.0 cada
        custos = {"a1": 10.0, "a2": 10.0, "a3": 30.0, "a4": 30.0}
        od_pairs = [(self.nA, self.nB, 400.0)]

        flows, stats = aon_load(self.graph, custos=custos, od_pairs=od_pairs)
        # Agora o caminho norte (a1, a2) é o mais rápido (20.0 < 60.0)
        self.assertEqual(flows, [400.0, 400.0, 0.0, 0.0])
        self.assertEqual(stats['allocated'], 1)


class TestAssign(unittest.TestCase):
    """Testes para a função assign, assign_aon e assign_msa (passo 13)."""

    def setUp(self):
        """Rede diamante:
        Caminho Norte (a1, a2): t0=10.0 + 10.0 = 20.0, capacidade=1000
        Caminho Sul (a3, a4): t0=5.0 + 5.0 = 10.0, capacidade=1000
        """
        self.nA = (0.0, 0.0)
        self.nB = (10.0, 0.0)
        self.nC = (5.0, 5.0)
        self.nD = (5.0, -5.0)

        self.arc1 = Arc("a1", "L1", self.nA, self.nC, 50.0, 10.0, 1000.0, "rodoviario", {}, {}, [])
        self.arc2 = Arc("a2", "L2", self.nC, self.nB, 50.0, 10.0, 1000.0, "rodoviario", {}, {}, [])
        self.arc3 = Arc("a3", "L3", self.nA, self.nD, 50.0, 5.0, 1000.0, "rodoviario", {}, {}, [])
        self.arc4 = Arc("a4", "L4", self.nD, self.nB, 50.0, 5.0, 1000.0, "rodoviario", {}, {}, [])

        self.arcs = [self.arc1, self.arc2, self.arc3, self.arc4]
        self.graph = build_graph(self.arcs)

    def test_assign_aon(self):
        """assign_aon aloca no caminho mais curto sem iteração de congestionamento."""
        od_pairs = [(self.nA, self.nB, 600.0)]
        flows, historico, stats = assign_aon(self.graph, od_pairs=od_pairs)

        self.assertEqual(flows, [0.0, 0.0, 600.0, 600.0])
        self.assertEqual(len(historico), 1)
        self.assertEqual(stats['method'], 'aon')
        self.assertIsNone(stats['gap'])

    def test_assign_msa_shifts_flow_under_congestion(self):
        """assign_msa distribui o tráfego entre rotas com o congestionamento BPR."""
        # Demanda alta (5000) congestionará o caminho sul
        od_pairs = [(self.nA, self.nB, 5000.0)]
        flows, historico, stats = assign_msa(self.graph, od_pairs=od_pairs, max_iter=5)

        self.assertGreater(len(historico), 1)
        self.assertEqual(stats['method'], 'msa')
        # Com o caminho sul muito congestionado na iter 1, a iter 2 coloca fluxo no caminho norte
        # Ambos os caminhos devem terminar com fluxo positivo
        self.assertGreater(flows[0], 0.0)
        self.assertGreater(flows[2], 0.0)
        self.assertAlmostEqual(sum(flows), 10000.0, places=2)  # 2 arcos por caminho * 5000 no total

    def test_assign_method_dispatch(self):
        """`assign` despacha corretamente entre métodos 'aon', 'msa' e 'fw' (D3, D10)."""
        od_pairs = [(self.nA, self.nB, 400.0)]

        flows_aon, hist_aon, stats_aon = assign(self.graph, od_pairs=od_pairs, method='aon')
        self.assertEqual(stats_aon['metodo'], 'aon')
        self.assertEqual(stats_aon['method'], 'aon')
        self.assertIsNone(stats_aon['gap'])
        self.assertEqual(stats_aon['iteracoes'], 1)
        # AoN concentra 100% no caminho barato (sul: a3, a4)
        self.assertEqual(flows_aon, [0.0, 0.0, 400.0, 400.0])

        flows_msa, hist_msa, stats_msa = assign(self.graph, od_pairs=od_pairs, method='msa', max_iter=3)
        self.assertEqual(stats_msa['metodo'], 'msa')
        self.assertEqual(stats_msa['method'], 'msa')

        flows_fw, hist_fw, stats_fw = assign(self.graph, od_pairs=od_pairs, method='fw', max_iter=3)
        self.assertEqual(stats_fw['metodo'], 'fw')
        self.assertEqual(stats_fw['method'], 'fw')

        # Mesmas chaves de stats em todos os métodos
        self.assertEqual(set(stats_aon.keys()), set(stats_msa.keys()))
        self.assertEqual(set(stats_msa.keys()), set(stats_fw.keys()))

    def test_assign_fw_two_parallel_routes_analytical_equilibrium(self):
        """FW converge para <= 0,5% do volume analítico em rede de 2 rotas paralelas em <= 50 it."""
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        # Rota 1: t0=23.0, cap=1000.0; Rota 2: t0=68.0, cap=1000.0
        # Demanda D = 3000.0 de nA para nB
        # Solução analítica de equilíbrio (BPR alpha=0.15, beta=4.0):
        # v1* = 2000.0, v2* = 1000.0
        # t1(2000) = 23.0 * (1 + 0.15 * (2000/1000)^4) = 23.0 * 3.4 = 78.2
        # t2(1000) = 68.0 * (1 + 0.15 * (1000/1000)^4) = 68.0 * 1.15 = 78.2
        # Tempos exatamente iguais a 78.2 minutos nas duas rotas.
        arc1 = Arc("a1", "L1", nA, nB, 10.0, 23.0, 1000.0, "rodoviario", {}, {}, [])
        arc2 = Arc("a2", "L2", nA, nB, 10.0, 68.0, 1000.0, "rodoviario", {}, {}, [])
        graph = build_graph([arc1, arc2])
        od_pairs = [(nA, nB, 3000.0)]

        flows_fw, historico_fw, stats_fw = assign_fw(graph, od_pairs=od_pairs, max_iter=50)

        v1_analitico = 2000.0
        v2_analitico = 1000.0
        err1 = abs(flows_fw[0] - v1_analitico) / v1_analitico
        err2 = abs(flows_fw[1] - v2_analitico) / v2_analitico

        self.assertLessEqual(err1, 0.005)  # <= 0,5 % do volume analítico
        self.assertLessEqual(err2, 0.005)  # <= 0,5 % do volume analítico
        self.assertLessEqual(stats_fw['iterations'], 50)

        # Tempos iguais nas duas rotas sob o fluxo encontrado
        t1 = bpr_time(23.0, flows_fw[0], 1000.0)
        t2 = bpr_time(68.0, flows_fw[1], 1000.0)
        self.assertAlmostEqual(t1, t2, delta=0.5)

    def test_assign_fw_gap_less_or_equal_msa(self):
        """Com o mesmo max_iter, o gap final do FW é <= o do MSA."""
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        arc1 = Arc("a1", "L1", nA, nB, 10.0, 23.0, 1000.0, "rodoviario", {}, {}, [])
        arc2 = Arc("a2", "L2", nA, nB, 10.0, 68.0, 1000.0, "rodoviario", {}, {}, [])
        graph = build_graph([arc1, arc2])
        od_pairs = [(nA, nB, 3000.0)]

        _, _, stats_fw = assign(graph, od_pairs=od_pairs, method='fw', max_iter=3, gap_tol=1e-9)
        _, _, stats_msa = assign(graph, od_pairs=od_pairs, method='msa', max_iter=3, gap_tol=1e-9)
        self.assertIsNotNone(stats_fw['gap'])
        self.assertIsNotNone(stats_msa['gap'])
        self.assertLessEqual(stats_fw['gap'], stats_msa['gap'])

        # Também na rede diamante com congestionamento
        od_diamond = [(self.nA, self.nB, 5000.0)]
        _, _, stats_fw_d = assign(self.graph, od_pairs=od_diamond, method='fw', max_iter=5, gap_tol=1e-9)
        _, _, stats_msa_d = assign(self.graph, od_pairs=od_diamond, method='msa', max_iter=5, gap_tol=1e-9)
        self.assertLessEqual(stats_fw_d['gap'], stats_msa_d['gap'])

    def test_assign_fw_contract_and_progress(self):
        """Contrato da tripla (flows, historico, stats) de FW é idêntico ao do MSA."""
        od_pairs = [(self.nA, self.nB, 2000.0)]
        progress_calls = []

        def on_progress(k, total):
            progress_calls.append((k, total))

        flows_fw, hist_fw, stats_fw = assign_fw(
            self.graph, od_pairs=od_pairs, max_iter=4, progress=on_progress
        )
        flows_msa, hist_msa, stats_msa = assign_msa(self.graph, od_pairs=od_pairs, max_iter=4)

        # 1. flows
        self.assertIsInstance(flows_fw, list)
        self.assertEqual(len(flows_fw), len(self.graph.arcs))
        self.assertTrue(all(isinstance(v, float) for v in flows_fw))

        # 2. historico
        self.assertIsInstance(hist_fw, list)
        self.assertGreaterEqual(len(hist_fw), 1)
        self.assertEqual(hist_fw[0]['iter'], 1)
        self.assertEqual(hist_fw[0]['max_diff'], 0.0)
        self.assertIsNone(hist_fw[0]['gap'])
        for h in hist_fw[1:]:
            self.assertIn('iter', h)
            self.assertIn('max_diff', h)
            self.assertIn('gap', h)

        # 3. stats
        self.assertIsInstance(stats_fw, dict)
        self.assertEqual(stats_fw['method'], 'fw')
        self.assertEqual(stats_fw['metodo'], 'fw')
        self.assertEqual(stats_fw['iterations'], len(hist_fw))
        self.assertEqual(stats_fw['iteracoes'], len(hist_fw))
        self.assertEqual(stats_fw['gap'], hist_fw[-1]['gap'])
        self.assertEqual(set(stats_fw.keys()), set(stats_msa.keys()))

        # 4. progress(k, max_iter)
        self.assertTrue(len(progress_calls) >= 1)
        self.assertEqual(progress_calls[0], (1, 4))
        for k, total in progress_calls:
            self.assertEqual(total, 4)
            self.assertGreaterEqual(k, 1)

    def test_assign_invalid_method_raises(self):
        """`assign` levanta ValueError com a lista de métodos válidos."""
        od_pairs = [(self.nA, self.nB, 400.0)]

        with self.assertRaises(ValueError) as ctx:
            assign(self.graph, od_pairs=od_pairs, method='bogus')

        for metodo in VALID_METHODS:
            self.assertIn(metodo, str(ctx.exception))

    def test_assign_bpr_beta_per_arc_shifts_equilibrium(self):
        """Duas rotas idênticas exceto params['bpr_beta'] em uma alteram o equilíbrio (D4).

        Arco com params={} recorre aos coeficientes globais.
        """
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        # 1. Caso base global: 2 rotas idênticas com params={}
        # Capacidade=1000.0, t0=10.0, demanda=3000.0
        arc1_glob = Arc("a1", "L1", nA, nB, 10.0, 10.0, 1000.0, "rodoviario", {}, {}, [])
        arc2_glob = Arc("a2", "L2", nA, nB, 10.0, 10.0, 1000.0, "rodoviario", {}, {}, [])
        graph_glob = build_graph([arc1_glob, arc2_glob])
        od_pairs = [(nA, nB, 3000.0)]

        flows_glob_fw, _, _ = assign_fw(graph_glob, od_pairs=od_pairs, max_iter=30)
        # Por simetria, no equilíbrio global de Frank-Wolfe cada rota recebe exatamente metade (1500)
        self.assertAlmostEqual(flows_glob_fw[0], 1500.0, delta=1.0)
        self.assertAlmostEqual(flows_glob_fw[1], 1500.0, delta=1.0)

        # 2. Rota 1 com bpr_beta=2.0 e Rota 2 com params={} (usa global beta=4.0)
        arc1_custom = Arc("a1", "L1", nA, nB, 10.0, 10.0, 1000.0, "rodoviario", {'bpr_beta': 2.0}, {}, [])
        arc2_default = Arc("a2", "L2", nA, nB, 10.0, 10.0, 1000.0, "rodoviario", {}, {}, [])
        graph_custom = build_graph([arc1_custom, arc2_default])

        flows_cust_fw, _, _ = assign_fw(graph_custom, od_pairs=od_pairs, max_iter=50)
        flows_cust_msa, _, _ = assign_msa(graph_custom, od_pairs=od_pairs, max_iter=50)

        # O equilíbrio muda significativamente em relação ao global:
        # Rota 1 penaliza menos o congestionamento (beta=2 < 4), logo atrai mais fluxo (> 1500)
        self.assertGreater(flows_cust_fw[0], flows_glob_fw[0] + 150.0)
        self.assertLess(flows_cust_fw[1], flows_glob_fw[1] - 150.0)
        self.assertGreater(flows_cust_msa[0], 1600.0)
        self.assertLess(flows_cust_msa[1], 1400.0)

        # Solução analítica com beta1=2 e beta2=4: v1* ≈ 1697.2, v2* ≈ 1302.8
        v1_analitico = 1697.225
        v2_analitico = 1302.775
        self.assertAlmostEqual(flows_cust_fw[0], v1_analitico, delta=15.0)
        self.assertAlmostEqual(flows_cust_fw[1], v2_analitico, delta=15.0)

        # 3. Arco com params={} usa o global:
        # Se passarmos beta=2.0 globalmente, arc2_default (params={}) adota beta=2.0.
        # Agora ambas as rotas têm beta efetivo 2.0 -> rede volta a ser simétrica -> 1500 cada!
        flows_same_beta, _, _ = assign_fw(
            graph_custom, od_pairs=od_pairs, beta=2.0, max_iter=30
        )
        self.assertAlmostEqual(flows_same_beta[0], 1500.0, delta=1.0)
        self.assertAlmostEqual(flows_same_beta[1], 1500.0, delta=1.0)


class TestBprCoeffs(unittest.TestCase):
    """Testes unitários para a função helper _bpr_coeffs (D4)."""

    def test_bpr_coeffs_empty_params_uses_global(self):
        """Arco com params={} ou sem a chave usa o valor global."""
        arc_empty = Arc("a1", "L1", (0, 0), (1, 0), 10.0, 5.0, 1000.0, "rodoviario", {}, {}, [])
        alphas, betas = _bpr_coeffs([arc_empty], alpha=0.15, beta=4.0)
        self.assertEqual(alphas, [0.15])
        self.assertEqual(betas, [4.0])

        # Com globais customizados
        alphas_cust, betas_cust = _bpr_coeffs([arc_empty], alpha=0.20, beta=6.0)
        self.assertEqual(alphas_cust, [0.20])
        self.assertEqual(betas_cust, [6.0])

    def test_bpr_coeffs_custom_params_overrides_global(self):
        """Arco com params definidos sobrescreve os coeficientes globais."""
        arc1 = Arc(
            "a1", "L1", (0, 0), (1, 0), 10.0, 5.0, 1000.0, "rodoviario",
            {'bpr_alpha': 0.25, 'bpr_beta': 2.0}, {}, []
        )
        arc2 = Arc(
            "a2", "L2", (0, 0), (1, 0), 10.0, 5.0, 1000.0, "rodoviario",
            {'bpr_beta': 5.0}, {}, []
        )
        arc3 = Arc("a3", "L3", (0, 0), (1, 0), 10.0, 5.0, 1000.0, "rodoviario", {}, {}, [])

        alphas, betas = _bpr_coeffs([arc1, arc2, arc3], alpha=0.15, beta=4.0)
        self.assertEqual(alphas, [0.25, 0.15, 0.15])
        self.assertEqual(betas, [2.0, 5.0, 4.0])


def _rede_duas_rotas():
    """Duas rotas paralelas com equilíbrio analítico: v1* = 2000, v2* = 1000 (t = 78,2)."""
    nA = (0.0, 0.0)
    nB = (10.0, 0.0)
    arc1 = Arc("a1", "L1", nA, nB, 10.0, 23.0, 1000.0, "rodoviario", {}, {}, [])
    arc2 = Arc("a2", "L2", nA, nB, 10.0, 68.0, 1000.0, "rodoviario", {}, {}, [])
    return build_graph([arc1, arc2]), [(nA, nB, 3000.0)]


def _rede_tres_rotas():
    """Três rotas paralelas e uma rota de dois arcos: exige mais de duas iterações."""
    nA, nB, nC = (0.0, 0.0), (10.0, 0.0), (5.0, 5.0)

    def arco(i, u, v, t0, cap):
        return Arc("a%d" % i, "L%d" % i, u, v, 10.0, t0, cap, "rodoviario", {}, {}, [])

    arcs = [
        arco(1, nA, nB, 10.0, 800.0),
        arco(2, nA, nB, 14.0, 1000.0),
        arco(3, nA, nB, 20.0, 1500.0),
        arco(4, nA, nC, 5.0, 600.0),
        arco(5, nC, nB, 6.0, 900.0),
    ]
    return build_graph(arcs), [(nA, nB, 6000.0)]


class TestConjugadoBiconjugado(unittest.TestCase):
    """Testes do Frank-Wolfe conjugado (CFW) e biconjugado (BFW) (issue #3)."""

    def test_bpr_derivative(self):
        """Derivada analítica do BPR; zero para v <= 0 ou beta == 0; c <= 0 usa 1e-6."""
        # t0*alpha*beta*v^(beta-1)/c^beta = 10*0.15*4*(0.5^3)/1000 ... com c=1000, v=500
        self.assertAlmostEqual(_bpr_derivative(10.0, 500.0, 1000.0), 10.0 * 0.15 * 4.0 * 500.0 ** 3 / 1000.0 ** 4)
        self.assertEqual(_bpr_derivative(10.0, 0.0, 1000.0), 0.0)
        self.assertEqual(_bpr_derivative(10.0, 100.0, 1000.0, beta=0.0), 0.0)
        self.assertGreater(_bpr_derivative(10.0, 1.0, 0.0), 0.0)

    def test_equilibrio_analitico_cfw_bfw(self):
        """CFW e BFW chegam ao equilíbrio de Wardrop (tempos iguais) e batem com o FW em 1e-4."""
        graph, od = _rede_duas_rotas()
        f_fw, _, _ = assign(graph, od_pairs=od, method='fw', max_iter=50, gap_tol=1e-9)
        for metodo in ('cfw', 'bfw'):
            flows, _, stats = assign(graph, od_pairs=od, method=metodo, max_iter=50, gap_tol=1e-9)
            self.assertEqual(stats['metodo'], metodo)
            t1 = bpr_time(23.0, flows[0], 1000.0)
            t2 = bpr_time(68.0, flows[1], 1000.0)
            self.assertAlmostEqual(t1, t2, delta=1e-6)
            self.assertAlmostEqual(flows[0], 2000.0, delta=1e-4 * 2000.0)
            for i in range(2):
                self.assertAlmostEqual(flows[i], f_fw[i], delta=1e-4 * max(f_fw[i], 1.0))

    def test_tres_rotas_cfw_bfw_convergem(self):
        """Na rede de 3 rotas o CFW e o BFW atingem gap 1e-6 e coincidem entre si."""
        graph, od = _rede_tres_rotas()
        f_cfw, _, st_cfw = assign(graph, od_pairs=od, method='cfw', max_iter=100, gap_tol=1e-6)
        f_bfw, _, st_bfw = assign(graph, od_pairs=od, method='bfw', max_iter=100, gap_tol=1e-6)
        self.assertLessEqual(st_cfw['gap'], 1e-6)
        self.assertLessEqual(st_bfw['gap'], 1e-6)
        for a, b in zip(f_cfw, f_bfw):
            self.assertAlmostEqual(a, b, delta=1e-2 * max(a, 1.0))

    def test_cfw_alpha_limitado(self):
        """α do CFW fica em [0, 0,99999], inclusive com den == 0."""
        x = [0.0, 0.0]
        h = [1.0, 1.0]
        # den == 0 (y == s_prev) -> α = 0
        self.assertEqual(_cfw_alpha(x, [1.0, 0.0], [1.0, 0.0], h), 0.0)
        # num=2, den=1 -> 2 -> limita em 0,99999
        self.assertEqual(_cfw_alpha([0.0], [2.0], [1.0], [1.0]), 0.99999)
        # num=-3, den=-4 -> 0,75 (dentro do intervalo)
        self.assertAlmostEqual(_cfw_alpha([0.0], [3.0], [-1.0], [1.0]), 0.75)
        # num=2, den=-2 -> -1 -> limita em 0
        self.assertEqual(_cfw_alpha([0.0], [1.0], [2.0], [1.0]), 0.0)
        # H todo zero -> den == 0 -> α = 0
        self.assertEqual(_cfw_alpha([0.0], [3.0], [-1.0], [0.0]), 0.0)

    def test_bfw_coefs_somam_um(self):
        """β0 + β1 + β2 == 1 e todos os coeficientes são >= 0; denominadores nulos dão FW puro."""
        x = [1.0, 2.0, 3.0]
        y = [3.0, 1.0, 2.0]
        s = [2.0, 2.0, 2.0]
        s_prev = [1.0, 3.0, 2.0]
        h = [0.5, 1.0, 2.0]
        b0, b1, b2 = _bfw_coefs(x, y, s, s_prev, 0.3, h)
        self.assertAlmostEqual(b0 + b1 + b2, 1.0)
        self.assertGreater(b0, 0.0)
        self.assertGreaterEqual(b1, 0.0)
        self.assertGreaterEqual(b2, 0.0)
        # H nulo: todos os produtos internos são 0 -> μ = ν = 0 -> direção = y
        self.assertEqual(_bfw_coefs(x, y, s, s_prev, 0.3, [0.0, 0.0, 0.0]), (1.0, 0.0, 0.0))

    def test_assign_bfw_contrato(self):
        """`assign(method='bfw')` devolve a tripla e stats['metodo'] == 'bfw'."""
        graph, od = _rede_tres_rotas()
        self.assertIn('cfw', VALID_METHODS)
        self.assertIn('bfw', VALID_METHODS)
        flows, historico, stats = assign(graph, od_pairs=od, method='bfw', max_iter=6, gap_tol=1e-9)
        self.assertEqual(len(flows), len(graph.arcs))
        self.assertEqual(stats['metodo'], 'bfw')
        self.assertEqual(stats['method'], 'bfw')
        self.assertEqual(stats['iteracoes'], len(historico))
        self.assertEqual(stats['gap'], historico[-1]['gap'])
        flows_c, historico_c, stats_c = assign_cfw(graph, od_pairs=od, max_iter=6, gap_tol=1e-9)
        self.assertEqual(stats_c['metodo'], 'cfw')
        flows_b, _, _ = assign_bfw(graph, od_pairs=od, max_iter=6, gap_tol=1e-9)
        self.assertEqual(len(flows_b), len(flows_c))

    def test_historico_direcao_sequencia(self):
        """Histórico traz 'passo' e 'direcao': FW, CFW, BFW...; o CFW nunca usa BFW; o FW tem 'fw'."""
        graph, od = _rede_tres_rotas()
        _, hist_b, _ = assign_bfw(graph, od_pairs=od, max_iter=8, gap_tol=1e-12)
        self.assertEqual([h['direcao'] for h in hist_b[1:4]], ['fw', 'cfw', 'bfw'])
        _, hist_c, _ = assign_cfw(graph, od_pairs=od, max_iter=8, gap_tol=1e-12)
        self.assertEqual([h['direcao'] for h in hist_c[1:4]], ['fw', 'cfw', 'cfw'])
        _, hist_f, _ = assign_fw(graph, od_pairs=od, max_iter=8, gap_tol=1e-12)
        self.assertTrue(all(h['direcao'] == 'fw' for h in hist_f[1:]))
        for h in hist_b[1:] + hist_c[1:] + hist_f[1:]:
            self.assertIn('passo', h)
            self.assertGreaterEqual(h['passo'], 0.0)
            self.assertLessEqual(h['passo'], 1.0)

    def test_reinicio_quando_passo_zero(self):
        """Se a busca linear devolve λ == 0 numa direção conjugada, a iteração é refeita com FW."""
        graph, od = _rede_tres_rotas()
        real = assignment_mod._line_search_fw
        chamadas = []

        def falsa(*args, **kwargs):
            chamadas.append(1)
            # 1ª chamada = iteração 2 (FW); 2ª = iteração 3 (CFW) -> força λ = 0
            if len(chamadas) == 2:
                return 0.0
            return real(*args, **kwargs)

        with mock.patch.object(assignment_mod, '_line_search_fw', falsa):
            _, hist, _ = assign_bfw(graph, od_pairs=od, max_iter=6, gap_tol=1e-12)
        dirs = [h['direcao'] for h in hist[1:]]
        # iteração 3 reiniciada como FW; a 4 volta a ser CFW; a 5 já é BFW
        self.assertEqual(dirs[:4], ['fw', 'fw', 'cfw', 'bfw'])
        self.assertGreater(hist[2]['passo'], 0.0)


def _rede_rotas_concorrentes():
    """Duas rotas concorrentes O→A→D e O→B→D, mais um par O→A que só usa a primeira."""
    nO, nA, nB, nD = (0.0, 0.0), (5.0, 5.0), (5.0, -5.0), (10.0, 0.0)

    def arco(i, u, v, t0, cap):
        return Arc("a%d" % i, "L%d" % i, u, v, 10.0, t0, cap, "rodoviario", {}, {}, [])

    arcs = [
        arco(1, nO, nA, 10.0, 1000.0),
        arco(2, nA, nD, 12.0, 1200.0),
        arco(3, nO, nB, 15.0, 1500.0),
        arco(4, nB, nD, 14.0, 1100.0),
    ]
    return build_graph(arcs), [(nO, nD, 3000.0), (nO, nA, 600.0)]


class TestRegistroPesos(unittest.TestCase):
    """`registro` (D2 da issue #6): fluxos = Σ pesos·AoN(custos), com Σ pesos == 1."""

    def _confere(self, metodo, **kw):
        graph, od = _rede_rotas_concorrentes()
        registro = {}
        flows, hist, _ = assign(graph, od_pairs=od, method=metodo, registro=registro, **kw)
        pesos = registro['pesos']
        custos = registro['custos']
        self.assertEqual(len(pesos), len(custos))
        self.assertAlmostEqual(sum(pesos), 1.0, delta=1e-9)
        for c in custos:
            self.assertEqual(len(c), len(graph.arcs))
        recomposto = [0.0] * len(graph.arcs)
        for w, c in zip(pesos, custos):
            carga, _ = aon_load(graph, custos=c, od_pairs=od)
            for i, val in enumerate(carga):
                recomposto[i] += w * val
        for f, r in zip(flows, recomposto):
            self.assertAlmostEqual(f, r, delta=1e-9 * max(abs(f), 1.0))

        # Sem registro, fluxos idênticos aos da chamada com registro
        graph2, od2 = _rede_rotas_concorrentes()
        flows_sem, hist_sem, _ = assign(graph2, od_pairs=od2, method=metodo, **kw)
        self.assertEqual(flows_sem, flows)
        self.assertEqual(hist_sem, hist)
        return flows, registro

    def test_registro_aon(self):
        flows, registro = self._confere('aon')
        self.assertEqual(registro['pesos'], [1.0])

    def test_registro_msa(self):
        flows, registro = self._confere('msa', max_iter=12, gap_tol=1e-12)
        self.assertEqual(len(registro['pesos']), 12)
        # As duas rotas concorrentes recebem fluxo
        self.assertGreater(flows[0], 600.0)
        self.assertGreater(flows[2], 0.0)

    def test_registro_fw(self):
        self._confere('fw', max_iter=12, gap_tol=1e-12)

    def test_registro_cfw(self):
        self._confere('cfw', max_iter=12, gap_tol=1e-12)

    def test_registro_bfw(self):
        self._confere('bfw', max_iter=12, gap_tol=1e-12)

    def test_registro_saida_pelo_gap_tem_peso_zero(self):
        """A carga AoN da iteração que sai pelo gap entra com peso 0."""
        for metodo in ('fw', 'cfw', 'bfw'):
            flows, registro = self._confere(metodo, max_iter=50, gap_tol=0.05)
            self.assertLess(len(registro['pesos']), 50)
            self.assertEqual(registro['pesos'][-1], 0.0)

    def test_registro_com_reinicio_bfw(self):
        """O reinício (λ == 0 na direção conjugada) mantém a recomposição exata."""
        real = assignment_mod._line_search_fw
        chamadas = []

        def falsa(*args, **kwargs):
            chamadas.append(1)
            if len(chamadas) == 2:
                return 0.0
            return real(*args, **kwargs)

        with mock.patch.object(assignment_mod, '_line_search_fw', falsa):
            graph, od = _rede_rotas_concorrentes()
            registro = {}
            flows, hist, _ = assign_bfw(graph, od_pairs=od, max_iter=8, gap_tol=1e-12,
                                        registro=registro)
        self.assertEqual(hist[2]['direcao'], 'fw')
        self.assertAlmostEqual(sum(registro['pesos']), 1.0, delta=1e-9)
        recomposto = [0.0] * len(flows)
        for w, c in zip(registro['pesos'], registro['custos']):
            carga, _ = aon_load(graph, custos=c, od_pairs=od)
            for i, val in enumerate(carga):
                recomposto[i] += w * val
        for f, r in zip(flows, recomposto):
            self.assertAlmostEqual(f, r, delta=1e-9 * max(abs(f), 1.0))


class TestMotorAon(unittest.TestCase):
    """Seleção do motor AoN padrão ('scipy') e volta automática para Python puro."""

    def test_padrao_e_scipy(self):
        self.assertEqual(assignment_mod.AON_MOTOR, 'scipy')
        esperado = 'scipy' if aon_csgraph.DISPONIVEL else 'python'
        self.assertEqual(assignment_mod.motor_aon_efetivo(), esperado)

    def test_volta_automatica_sem_scipy(self):
        graph, od = _rede_rotas_concorrentes()
        with mock.patch.object(aon_csgraph, 'DISPONIVEL', False):
            self.assertEqual(assignment_mod.motor_aon_efetivo(), 'python')
            f_aon_fb, s_aon_fb = aon_load(graph, od_pairs=od)
            f_msa_fb, h_msa_fb, s_msa_fb = assign(
                graph, od_pairs=od, method='msa', max_iter=5, gap_tol=0.0
            )

        graph2, od2 = _rede_rotas_concorrentes()
        with mock.patch.object(assignment_mod, 'AON_MOTOR', 'python'):
            f_aon_py, s_aon_py = aon_load(graph2, od_pairs=od2)
            f_msa_py, h_msa_py, s_msa_py = assign(
                graph2, od_pairs=od2, method='msa', max_iter=5, gap_tol=0.0
            )

        self.assertEqual(f_aon_fb, f_aon_py)
        self.assertEqual(s_aon_fb, s_aon_py)
        self.assertEqual(f_msa_fb, f_msa_py)
        self.assertEqual(h_msa_fb, h_msa_py)
        self.assertEqual(s_msa_fb, s_msa_py)

    def test_motor_python_explicito_mesmo_com_scipy(self):
        with mock.patch.object(assignment_mod, 'AON_MOTOR', 'python'):
            self.assertEqual(assignment_mod.motor_aon_efetivo(), 'python')
            with mock.patch.object(aon_csgraph, 'DISPONIVEL', True):
                self.assertEqual(assignment_mod.motor_aon_efetivo(), 'python')


class TestProgressoAssignment(unittest.TestCase):
    """Notificação de progresso com gap e cancelamento em `assignment.py` (D3)."""

    def test_progresso_aceita_gap_recebe_gap_do_historico_msa_e_bfw(self):
        class GravadorGap:
            aceita_gap = True

            def __init__(self):
                self.chamadas = []

            def __call__(self, k, total, gap=None):
                self.chamadas.append((k, total, gap))

        for metodo in ('msa', 'bfw'):
            with self.subTest(metodo=metodo):
                graph, od = _rede_tres_rotas()
                gravador = GravadorGap()
                _, historico, _ = assign(
                    graph,
                    od_pairs=od,
                    method=metodo,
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

        # Também integra com `progresso.Progresso` real
        graph, od = _rede_tres_rotas()
        eventos = []
        p = progresso.Progresso(
            etapa='BFW',
            atualizar=lambda pct, txt: eventos.append((pct, txt)),
        )
        _, historico, _ = assign(
            graph, od_pairs=od, method='bfw', max_iter=5, gap_tol=1e-12, progress=p
        )
        self.assertEqual(len(eventos), len(historico))
        self.assertNotIn('gap', eventos[0][1])
        self.assertIn(f"{historico[1]['gap']:.2e}", eventos[1][1])

    def test_cancelado_na_segunda_iteracao_interrompe_assign(self):
        for metodo in ('msa', 'fw', 'cfw', 'bfw'):
            with self.subTest(metodo=metodo):
                graph, od = _rede_tres_rotas()
                chamadas = []

                def on_progress(k, _total):
                    chamadas.append(k)
                    if k == 2:
                        raise progresso.Cancelado('cancelado na 2a iteracao')

                with self.assertRaises(progresso.Cancelado):
                    assign(
                        graph,
                        od_pairs=od,
                        method=metodo,
                        max_iter=10,
                        gap_tol=1e-12,
                        progress=on_progress,
                    )
                self.assertEqual(chamadas, [1, 2])


if __name__ == '__main__':
    unittest.main()
