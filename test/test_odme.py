# coding=utf-8
"""Testes unitários para o núcleo puro de ODME (odme.py — D1, D2)."""

import ast
import math
import time
import unittest

from desire_lines.traffic import calibration, odme
from desire_lines.traffic.assignment import assign
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.network import Arc
from desire_lines.traffic.odme import (
    caminhos_aon,
    estimar_matriz,
    incidencia_postos,
    spiess,
)
from test.sioux_falls import load_link_records, load_trips


def _make_arc(arc_id, link_id, from_node, to_node, t0, forward=True, capacity=1000.0):
    """Cria um Arc mínimo para os testes topológicos de ODME."""
    return Arc(
        arc_id=arc_id,
        link_id=link_id,
        from_node=from_node,
        to_node=to_node,
        length=50.0,
        t0=t0,
        capacity=capacity,
        scope='rodoviario',
        params={},
        sources={},
        geometry=[from_node, to_node],
        forward=forward,
    )


class TestSemQgis(unittest.TestCase):
    """Garante que odme.py é Python puro e não importa nem menciona qgis (D2)."""

    def test_odme_nao_contem_qgis(self):
        """Confere texto bruto e AST de importações no padrão de test_calibration.py."""
        with open(odme.__file__, 'r', encoding='utf-8') as f:
            conteudo = f.read()

        self.assertNotIn('qgis', conteudo.lower())

        tree = ast.parse(conteudo)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(alias.name.startswith('qgis'))
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    self.assertFalse(node.module.startswith('qgis'))


class TestCaminhosAon(unittest.TestCase):
    """Testes de caminhos_aon sobre grafo pequeno feito à mão."""

    def setUp(self):
        """Monta uma rede diamante com um nó isolado de destino só de chegada.

        Norte: A -> C -> B (custo 10 + 10 = 20) — arcos 0, 1
        Sul:   A -> D -> B (custo  5 +  5 = 10) — arcos 2, 3
        Ramo só de ida: A -> E (custo 3)        — arco 4 (E não tem saída)
        """
        self.nA = (0.0, 0.0)
        self.nB = (10.0, 0.0)
        self.nC = (5.0, 5.0)
        self.nD = (5.0, -5.0)
        self.nE = (0.0, -10.0)

        self.arcs = [
            _make_arc('a1', 'L1', self.nA, self.nC, 10.0),  # índice 0
            _make_arc('a2', 'L2', self.nC, self.nB, 10.0),  # índice 1
            _make_arc('a3', 'L3', self.nA, self.nD, 5.0),   # índice 2
            _make_arc('a4', 'L4', self.nD, self.nB, 5.0),   # índice 3
            _make_arc('a5', 'L5', self.nA, self.nE, 3.0),   # índice 4
        ]
        self.graph = build_graph(self.arcs)

    def test_devolve_indices_do_caminho_minimo(self):
        """Retorna a lista de índices de arco do caminho mínimo e reage a custos."""
        t0 = [arc.t0 for arc in self.arcs]
        od_pairs = [
            (self.nA, self.nB, 100.0),
            (self.nA, self.nE, 50.0),
        ]
        caminhos = caminhos_aon(self.graph, t0, od_pairs)
        self.assertEqual(caminhos, [[2, 3], [4]])

        # Encarece o caminho sul: rota mínima muda para o norte (arcos 0, 1)
        custos_alt = [10.0, 10.0, 30.0, 30.0, 3.0]
        caminhos_alt = caminhos_aon(self.graph, custos_alt, od_pairs)
        self.assertEqual(caminhos_alt, [[0, 1], [4]])

    def test_inalcancavel_origem_igual_destino_e_ignorados_retornam_none(self):
        """Par inalcançável, origem == destino, nó fora do grafo ou demanda 0 -> None."""
        t0 = [arc.t0 for arc in self.arcs]
        fora = (999.0, 999.0)
        od_pairs = [
            (self.nA, self.nB, 100.0),  # alcançável -> [2, 3]
            (self.nE, self.nB, 80.0),   # inalcançável (E não tem saída) -> None
            (self.nA, self.nA, 50.0),   # origem == destino -> None
            (fora, self.nB, 40.0),      # origem fora do grafo -> None
            (self.nA, fora, 40.0),      # destino fora do grafo -> None
            (self.nA, self.nB, 0.0),    # demanda zero (ignorado) -> None
        ]
        caminhos = caminhos_aon(self.graph, t0, od_pairs)
        self.assertEqual(caminhos, [[2, 3], None, None, None, None, None])

    def test_demanda_negativa_levanta_value_error(self):
        """Demanda negativa na entrada levanta ValueError (D2)."""
        t0 = [arc.t0 for arc in self.arcs]
        with self.assertRaises(ValueError):
            caminhos_aon(self.graph, t0, [(self.nA, self.nB, -5.0)])


class TestIncidenciaPostos(unittest.TestCase):
    """Testes de incidencia_postos com arcos bidirecionais (fw + bw)."""

    def test_posto_com_dois_arcos_fw_bw_conta_um_quando_caminho_usa_um(self):
        """Posto bidirecional (fw+bw) conta 1 para um caminho que usa só fw (ou só bw)."""
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        nC = (20.0, 0.0)

        # Link L1 bidirecional (arcos 0=fw, 1=bw) e link L2 bidirecional (arcos 2=fw, 3=bw)
        arcs = [
            _make_arc(('L1', 'fw'), 'L1', nA, nB, 5.0, forward=True),   # 0
            _make_arc(('L1', 'bw'), 'L1', nB, nA, 5.0, forward=False),  # 1
            _make_arc(('L2', 'fw'), 'L2', nB, nC, 5.0, forward=True),   # 2
            _make_arc(('L2', 'bw'), 'L2', nC, nB, 5.0, forward=False),  # 3
        ]
        g = build_graph(arcs)
        t0 = [arc.t0 for arc in arcs]

        od_pairs = [
            (nA, nC, 100.0),  # usa [0, 2] (fw de L1 e fw de L2)
            (nC, nA, 50.0),   # usa [3, 1] (bw de L2 e bw de L1)
            (nB, nC, 40.0),   # usa [2] (só L2; não cruza o posto de L1)
            (nA, nA, 10.0),   # caminho None
        ]
        caminhos = caminhos_aon(g, t0, od_pairs)
        self.assertEqual(caminhos, [[0, 2], [3, 1], [2], None])

        # Posto 0 em L1 (fw=0 e bw=1), Posto 1 em L2 (fw=2 e bw=3)
        postos_arcos = [{0, 1}, {2, 3}]
        inc = incidencia_postos(caminhos, postos_arcos)

        self.assertEqual(
            inc,
            [
                {0: 1, 1: 1},  # A->C: 1 arco do posto 0 (fw) e 1 do posto 1 (fw)
                {0: 1, 1: 1},  # C->A: 1 arco do posto 0 (bw) e 1 do posto 1 (bw)
                {1: 1},        # B->C: apenas posto 1 (posto 0 omitido por ser 0)
                {},            # caminho None -> vazio
            ],
        )

    def test_caminho_usando_dois_arcos_do_mesmo_posto_conta_dois(self):
        """Se um caminho usa 2 arcos do conjunto de um mesmo posto, P[od, p] == 2."""
        caminhos = [[0, 1, 2]]
        postos_arcos = [{0, 2}]
        self.assertEqual(incidencia_postos(caminhos, postos_arcos), [{0: 2}])


class TestSpiess(unittest.TestCase):
    """Testes do laço interno de Spiess (D1, D2)."""

    def test_a_um_posto_dois_pares_alvo_dobro_preserva_razao(self):
        """(a) 1 posto, 2 pares, alvo = 2x volume: soma converge e razão é preservada."""
        demandas = [100.0, 200.0]
        incidencia = [{0: 1}, {0: 1}]
        alvos = [600.0]

        novas, hist = spiess(demandas, incidencia, alvos, max_iter=10)

        self.assertAlmostEqual(sum(novas), 600.0, places=5)
        self.assertAlmostEqual(novas[1] / novas[0], 200.0 / 100.0, places=6)
        self.assertAlmostEqual(novas[0], 200.0, places=5)
        self.assertAlmostEqual(novas[1], 400.0, places=5)
        self.assertGreaterEqual(len(hist), 1)
        self.assertAlmostEqual(hist[-1]['z'], 0.0, places=6)
        # Entrada original não é mutada
        self.assertEqual(demandas, [100.0, 200.0])

    def test_b_par_sem_posto_demanda_inalterada(self):
        """(b) par cujo caminho não passa por nenhum posto mantém demanda inalterada."""
        demandas = [100.0, 75.5]
        incidencia = [{0: 1}, {}]
        alvos = [250.0]

        novas, _hist = spiess(demandas, incidencia, alvos, max_iter=10)

        self.assertAlmostEqual(novas[0], 250.0, places=5)
        self.assertEqual(novas[1], 75.5)

    def test_c_demanda_zero_continua_zero(self):
        """(c) célula com demanda inicial zero permanece exatamente zero."""
        demandas = [100.0, 0.0]
        incidencia = [{0: 1}, {0: 1}]
        alvos = [300.0]

        novas, _hist = spiess(demandas, incidencia, alvos, max_iter=10)

        self.assertAlmostEqual(novas[0], 300.0, places=5)
        self.assertEqual(novas[1], 0.0)

    def test_d_nenhuma_demanda_negativa_com_alvo_zero(self):
        """(d) com alvo 0, o passo limitado mantém todas as demandas >= 0."""
        demandas = [100.0, 200.0]
        incidencia = [{0: 1}, {0: 1}]
        alvos = [0.0]

        novas, hist = spiess(demandas, incidencia, alvos, max_iter=15, tol=0.0)

        self.assertTrue(all(d >= 0.0 for d in novas))
        # Pelo limite de 0.9 por iteração, demandas positivas nunca chegam a negativo
        self.assertTrue(all(d > 0.0 for d in novas))
        self.assertLess(sum(novas), 1e-6)
        self.assertEqual(len(hist), 15)

    def test_e_z_nao_cresce_entre_iteracoes(self):
        """(e) Z é monotonicamente não crescente ao longo das iterações."""
        # Dois postos acoplados com metas opostas forçam múltiplas iterações
        demandas = [100.0, 100.0, 100.0]
        incidencia = [
            {0: 1},         # só posto 0
            {0: 1, 1: 1},   # postos 0 e 1
            {1: 1},         # só posto 1
        ]
        alvos = [450.0, 150.0]

        z_inicial = 0.5 * ((200.0 - 450.0) ** 2 + (200.0 - 150.0) ** 2)
        novas, hist = spiess(demandas, incidencia, alvos, max_iter=20, tol=1e-9)

        self.assertGreater(len(hist), 2)
        for item in hist:
            self.assertEqual(set(item.keys()), {'iter', 'z', 'lambda'})

        self.assertLessEqual(hist[0]['z'], z_inicial)
        for anterior, atual in zip(hist, hist[1:]):
            self.assertLessEqual(atual['z'], anterior['z'])

        # Volumes finais se aproximam dos alvos
        v0 = novas[0] + novas[1]
        v1 = novas[1] + novas[2]
        self.assertAlmostEqual(v0, 450.0, delta=1.0)
        self.assertAlmostEqual(v1, 150.0, delta=1.0)

    def test_f_entradas_invalidas_levantam_value_error(self):
        """(f) entradas inválidas de D2 levantam ValueError."""
        # Nenhum posto (alvos vazio)
        with self.assertRaises(ValueError):
            spiess([100.0], [{}], [])

        # max_iter < 1 ou bool
        for bad_iter in (0, -3, True, False, 1.5):
            with self.assertRaises(ValueError):
                spiess([100.0], [{0: 1}], [100.0], max_iter=bad_iter)

        # Demanda negativa ou inválida
        for bad_dem in (-1.0, -0.001, float('nan'), float('inf'), True):
            with self.assertRaises(ValueError):
                spiess([bad_dem], [{0: 1}], [100.0])

        # Alvo negativo ou inválido
        for bad_alvo in (-10.0, float('nan'), float('inf'), False):
            with self.assertRaises(ValueError):
                spiess([100.0], [{0: 1}], [bad_alvo])

        # Tamanhos divergentes entre demandas e incidencia
        with self.assertRaises(ValueError):
            spiess([100.0, 50.0], [{0: 1}], [100.0])

        # Índice de posto fora do tamanho de alvos (alvos incompatível com postos)
        with self.assertRaises(ValueError):
            spiess([100.0], [{1: 1}], [100.0])
        with self.assertRaises(ValueError):
            spiess([100.0], [{-1: 1}], [100.0])

        # tol negativo
        with self.assertRaises(ValueError):
            spiess([100.0], [{0: 1}], [100.0], tol=-1e-6)


class TestEstimarMatriz(unittest.TestCase):
    """Testes do laço externo bi-nível estimar_matriz (D1, D2)."""

    def _rmse_postos(self, flows, postos_arcos, alvos):
        """Calcula %RMSE usando calibration.resumo sobre os volumes nos postos."""
        resultados = []
        for arcos_posto, alvo in zip(postos_arcos, alvos):
            v_p = sum(flows[i] for i in arcos_posto)
            g = calibration.geh(v_p, alvo)
            resultados.append({
                'contagem': alvo,
                'modelado': v_p,
                'geh': g,
                'faixa': calibration.faixa_geh(g),
            })
        return calibration.resumo(resultados)['rmse_pct']

    def test_arvore_pequena_todos_links_contados_aon_reproduz_contagens(self):
        """Rede-árvore com todos os links contados reproduz contagens AoN (%RMSE < 1%)."""
        # Árvore em Y: A --L1-- B --L2-- C e B --L3-- D (3 links direcionados)
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        nC = (20.0, 5.0)
        nD = (20.0, -5.0)

        arcs = [
            _make_arc('a1', 'L1', nA, nB, 5.0),  # 0
            _make_arc('a2', 'L2', nB, nC, 4.0),  # 1
            _make_arc('a3', 'L3', nB, nD, 6.0),  # 2
        ]
        graph = build_graph(arcs)

        matriz_verdadeira = [
            (nA, nB, 100.0),
            (nA, nC, 220.0),
            (nA, nD, 160.0),
            (nB, nC, 90.0),
            (nB, nD, 130.0),
            (nC, nD, 0.0),  # célula zero deve permanecer zero
        ]
        flows_true, _, _ = assign(graph, arcs=arcs, od_pairs=matriz_verdadeira, method='aon')
        postos_arcos = [{0}, {1}, {2}]
        alvos = [flows_true[0], flows_true[1], flows_true[2]]

        # Semente perturbada com o mesmo padrão de zeros
        semente = [
            (nA, nB, 60.0),
            (nA, nC, 310.0),
            (nA, nD, 80.0),
            (nB, nC, 140.0),
            (nB, nD, 70.0),
            (nC, nD, 0.0),
        ]

        progresso = []
        od_est, flows_est, hist, stats = estimar_matriz(
            graph,
            arcs,
            semente,
            postos_arcos,
            alvos,
            method='aon',
            max_outer=5,
            max_inner=20,
            progress=lambda k, m: progresso.append((k, m)),
        )

        self.assertGreaterEqual(len(hist), 1)
        self.assertLessEqual(len(hist), 5)
        self.assertEqual(progresso, [(i + 1, 5) for i in range(len(hist))])
        self.assertEqual(stats['method'], 'aon')

        # %RMSE final < 1 % e consistente com calibration.resumo
        rmse_final = self._rmse_postos(flows_est, postos_arcos, alvos)
        self.assertIsNotNone(rmse_final)
        self.assertLess(rmse_final, 1.0)
        self.assertAlmostEqual(hist[-1]['rmse_pct'], rmse_final, places=6)

        # Célula zero da semente continua exatamente zero
        self.assertEqual(od_est[-1], (nC, nD, 0.0))

        # Histórico monotonicamente não crescente
        for anterior, atual in zip(hist, hist[1:]):
            self.assertLessEqual(atual['rmse_pct'], anterior['rmse_pct'])
            self.assertLessEqual(atual['z'], anterior['z'])

    def test_msa_rotas_alternativas_historico_monotonico_e_tolerancia(self):
        """Com method='msa' em rotas alternativas, %RMSE final <= inicial e monotônico."""
        # Diamante com duas rotas concorrentes entre A e B (capacidade limitada -> split MSA)
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        nC = (5.0, 5.0)
        nD = (5.0, -5.0)

        arcs = [
            _make_arc('a1', 'L1', nA, nC, 5.0, capacity=500.0),  # 0 (norte)
            _make_arc('a2', 'L2', nC, nB, 5.0, capacity=500.0),  # 1 (norte)
            _make_arc('a3', 'L3', nA, nD, 6.0, capacity=500.0),  # 2 (sul)
            _make_arc('a4', 'L4', nD, nB, 6.0, capacity=500.0),  # 3 (sul)
        ]
        graph = build_graph(arcs)
        assign_kw = {'max_iter': 20, 'gap_tol': 1e-4}

        matriz_verdadeira = [
            (nA, nB, 1100.0),
            (nA, nC, 200.0),
            (nA, nD, 250.0),
        ]
        flows_true, _, _ = assign(
            graph, arcs=arcs, od_pairs=matriz_verdadeira, method='msa', **assign_kw
        )
        # Confirma que a rede de fato divide fluxo entre as duas rotas no MSA
        self.assertGreater(flows_true[1], 0.0)
        self.assertGreater(flows_true[3], 0.0)

        postos_arcos = [{0}, {2}]
        alvos = [flows_true[0], flows_true[2]]

        semente = [(o, d, dem * 0.6) for o, d, dem in matriz_verdadeira]
        flows_ini, _, _ = assign(
            graph, arcs=arcs, od_pairs=semente, method='msa', **assign_kw
        )
        rmse_inicial = self._rmse_postos(flows_ini, postos_arcos, alvos)

        od_est, flows_est, hist, stats = estimar_matriz(
            graph,
            arcs,
            semente,
            postos_arcos,
            alvos,
            method='msa',
            max_outer=6,
            max_inner=10,
            assign_kwargs=assign_kw,
        )

        self.assertEqual(stats['method'], 'msa')
        self.assertGreaterEqual(len(hist), 1)
        self.assertLessEqual(len(hist), 6)
        for idx, item in enumerate(hist, start=1):
            self.assertEqual(set(item.keys()), {'outer', 'rmse_pct', 'z'})
            self.assertEqual(item['outer'], idx)

        rmse_final = self._rmse_postos(flows_est, postos_arcos, alvos)
        self.assertAlmostEqual(hist[-1]['rmse_pct'], rmse_final, places=6)
        self.assertLessEqual(rmse_final, rmse_inicial)
        self.assertLessEqual(hist[0]['rmse_pct'], rmse_inicial)

        # Histórico monotonicamente não crescente no laço externo
        for anterior, atual in zip(hist, hist[1:]):
            self.assertLessEqual(atual['rmse_pct'], anterior['rmse_pct'])
            self.assertLessEqual(atual['z'], anterior['z'])

        # Todas as demandas estimadas continuam finitas e >= 0
        self.assertTrue(all(math.isfinite(d) and d >= 0.0 for _, _, d in od_est))

    def test_bfw_rotas_alternativas_roda_e_rmse_nao_piora(self):
        """Com method='bfw' em rotas alternativas, o ODME roda e o %RMSE final <= inicial."""
        nA, nB, nC, nD = (0.0, 0.0), (10.0, 0.0), (5.0, 5.0), (5.0, -5.0)
        arcs = [
            _make_arc('a1', 'L1', nA, nC, 5.0, capacity=500.0),
            _make_arc('a2', 'L2', nC, nB, 5.0, capacity=500.0),
            _make_arc('a3', 'L3', nA, nD, 6.0, capacity=500.0),
            _make_arc('a4', 'L4', nD, nB, 6.0, capacity=500.0),
        ]
        graph = build_graph(arcs)
        assign_kw = {'max_iter': 20, 'gap_tol': 1e-4}
        matriz_verdadeira = [(nA, nB, 1100.0), (nA, nC, 200.0), (nA, nD, 250.0)]
        flows_true, _, _ = assign(
            graph, arcs=arcs, od_pairs=matriz_verdadeira, method='bfw', **assign_kw
        )
        postos_arcos = [{0}, {2}]
        alvos = [flows_true[0], flows_true[2]]
        semente = [(o, d, dem * 0.6) for o, d, dem in matriz_verdadeira]
        flows_ini, _, _ = assign(
            graph, arcs=arcs, od_pairs=semente, method='bfw', **assign_kw
        )
        rmse_inicial = self._rmse_postos(flows_ini, postos_arcos, alvos)

        od_est, flows_est, hist, stats = estimar_matriz(
            graph, arcs, semente, postos_arcos, alvos,
            method='bfw', max_outer=6, max_inner=10, assign_kwargs=assign_kw,
        )
        self.assertEqual(stats['method'], 'bfw')
        self.assertGreaterEqual(len(hist), 1)
        rmse_final = self._rmse_postos(flows_est, postos_arcos, alvos)
        self.assertLessEqual(rmse_final, rmse_inicial)
        self.assertTrue(all(math.isfinite(d) and d >= 0.0 for _, _, d in od_est))

    def test_parada_por_tolerancia_relativa_d1(self):
        """Para antes de max_outer quando a melhoria relativa do %RMSE fica < 0,1 %."""
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        arcs = [_make_arc('a1', 'L1', nA, nB, 5.0)]
        graph = build_graph(arcs)

        # Em 1 arco único, Spiess converge em 1 iteração externa -> não precisa rodar 10
        semente = [(nA, nB, 100.0)]
        _od_est, _flows, hist, _stats = estimar_matriz(
            graph,
            arcs,
            semente,
            [{0}],
            [250.0],
            method='aon',
            max_outer=10,
            max_inner=10,
        )
        self.assertLess(len(hist), 10)
        self.assertAlmostEqual(hist[-1]['rmse_pct'], 0.0, places=5)

    def test_saida_paralela_a_entrada_preserva_ordem_tamanho_e_nos(self):
        """Saída tem mesmo tamanho, mesma ordem e preserva (nó_o, nó_d) de cada par."""
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        nC = (20.0, 0.0)
        nE = (0.0, -10.0)
        fora = (999.0, 999.0)

        arcs = [
            _make_arc('a1', 'L1', nA, nB, 5.0),  # 0 (contado)
            _make_arc('a2', 'L2', nB, nC, 5.0),  # 1 (não contado)
            _make_arc('a3', 'L3', nA, nE, 3.0),  # 2 (não contado, E sem saída)
        ]
        graph = build_graph(arcs)

        entrada = [
            (nB, nC, 42.0),     # não passa pelo posto 0 -> inalterado
            (nA, nA, 15.0),     # origem == destino -> inalterado
            (nA, nC, 100.0),    # passa pelo posto 0 -> ajustado
            (nE, nC, 33.0),     # inalcançável -> inalterado
            (nA, nB, 0.0),      # demanda zero -> permanece zero
            (fora, nB, 25.0),   # nó fora do grafo -> inalterado
            (nA, nB, 50.0),     # passa pelo posto 0 -> ajustado
        ]
        entrada_copia = list(entrada)

        od_est, _flows, _hist, _stats = estimar_matriz(
            graph,
            arcs,
            entrada,
            [{0}],
            [300.0],
            method='aon',
            max_outer=3,
            max_inner=10,
        )

        # Entrada não é mutada
        self.assertEqual(entrada, entrada_copia)
        # Mesmo tamanho e mesmos nós na mesma ordem
        self.assertEqual(len(od_est), len(entrada))
        self.assertEqual(
            [(o, d) for o, d, _ in od_est],
            [(o, d) for o, d, _ in entrada],
        )
        # Pares sem posto / ignorados / zero ficam intactos
        self.assertEqual(od_est[0][2], 42.0)
        self.assertEqual(od_est[1][2], 15.0)
        self.assertEqual(od_est[3][2], 33.0)
        self.assertEqual(od_est[4][2], 0.0)
        self.assertEqual(od_est[5][2], 25.0)
        # Pares que cruzam o posto 0 sobem preservando a proporção 2:1
        self.assertAlmostEqual(od_est[2][2] + od_est[6][2], 300.0, places=4)
        self.assertAlmostEqual(od_est[2][2] / od_est[6][2], 2.0, places=5)

    def test_sioux_falls_contagens_sinteticas_aon_reduz_rmse_abaixo_10_pct(self):
        """Sioux Falls: ~10 links contados, semente 0.7x referência -> %RMSE < 10%."""
        t_ini = time.monotonic()

        records = load_link_records()
        arcs = [
            Arc(
                arc_id=(rec['init_node'], rec['term_node']),
                link_id=(rec['init_node'], rec['term_node']),
                from_node=rec['init_node'],
                to_node=rec['term_node'],
                length=rec['length'],
                t0=rec['free_flow_time'],
                capacity=rec['capacity'],
                scope='rodoviario',
                params={},
                sources={},
                geometry=[],
                forward=True,
            )
            for rec in records
        ]
        graph = build_graph(arcs)
        trips_ref = load_trips()

        flows_ref, _, _ = assign(graph, arcs=arcs, od_pairs=trips_ref, method='aon')
        ativos = [i for i, v in enumerate(flows_ref) if v > 0.0]
        # Seleciona 10 links espaçados entre os ativos
        passo = max(1, len(ativos) // 10)
        indices_postos = ativos[::passo][:10]
        self.assertEqual(len(indices_postos), 10)

        postos_arcos = [{i} for i in indices_postos]
        alvos = [flows_ref[i] for i in indices_postos]

        semente = [(o, d, dem * 0.7) for o, d, dem in trips_ref]
        od_est, flows_est, hist, stats = estimar_matriz(
            graph,
            arcs,
            semente,
            postos_arcos,
            alvos,
            method='aon',
            max_outer=5,
            max_inner=10,
        )

        duracao = time.monotonic() - t_ini
        self.assertLess(duracao, 5.0, f"Teste Sioux Falls excedeu 5 s: {duracao:.2f} s")

        self.assertEqual(len(od_est), len(semente))
        self.assertEqual(stats['method'], 'aon')
        rmse_final = self._rmse_postos(flows_est, postos_arcos, alvos)
        self.assertIsNotNone(rmse_final)
        self.assertLess(rmse_final, 10.0)
        self.assertAlmostEqual(hist[-1]['rmse_pct'], rmse_final, places=6)

    def test_entradas_invalidas_levantam_value_error(self):
        """Entradas inválidas de D2 levantam ValueError em estimar_matriz."""
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        arcs = [_make_arc('a1', 'L1', nA, nB, 5.0)]
        graph = build_graph(arcs)
        od = [(nA, nB, 100.0)]

        # Nenhum posto
        with self.assertRaises(ValueError):
            estimar_matriz(graph, arcs, od, [], [])

        # alvos com tamanho diferente de postos_arcos
        with self.assertRaises(ValueError):
            estimar_matriz(graph, arcs, od, [{0}], [100.0, 200.0])

        # max_outer < 1 ou bool
        for bad in (0, -1, True, False, 1.5):
            with self.assertRaises(ValueError):
                estimar_matriz(graph, arcs, od, [{0}], [100.0], max_outer=bad)

        # max_inner < 1 ou bool
        for bad in (0, -2, True, False, 2.5):
            with self.assertRaises(ValueError):
                estimar_matriz(graph, arcs, od, [{0}], [100.0], max_inner=bad)

        # Demanda negativa
        with self.assertRaises(ValueError):
            estimar_matriz(graph, arcs, [(nA, nB, -10.0)], [{0}], [100.0])

        # Alvo negativo
        with self.assertRaises(ValueError):
            estimar_matriz(graph, arcs, od, [{0}], [-5.0])

        # Método desconhecido
        with self.assertRaises(ValueError):
            estimar_matriz(graph, arcs, od, [{0}], [100.0], method='invalido')

        # Índice de arco fora do intervalo
        with self.assertRaises(ValueError):
            estimar_matriz(graph, arcs, od, [{5}], [100.0])


if __name__ == '__main__':
    unittest.main()
