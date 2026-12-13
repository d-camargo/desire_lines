# coding=utf-8
"""Testes unitários para o núcleo puro de ODME (odme.py — D1, D2)."""

import ast
import math
import time
import unittest
from unittest import mock

from desire_lines.traffic import calibration, odme, progresso
from desire_lines.traffic.assignment import assign
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.multiclass import Classe, assign_multiclasse
from desire_lines.traffic.network import Arc
from desire_lines.traffic.odme import (
    caminhos_aon,
    estimar_matriz,
    estimar_matriz_multiclasse,
    incidencia_multiclasse,
    incidencia_postos,
    observacoes_cobertas,
    spiess,
    volumes_observacoes,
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


class TestIncidenciaMulticlasse(unittest.TestCase):
    """Testes de incidencia_multiclasse (D1, D2)."""

    def setUp(self):
        self.nA = (0.0, 0.0)
        self.nB = (10.0, 0.0)
        self.nC = (20.0, 0.0)
        self.nE = (0.0, -10.0)
        # Link L1 bidirecional (arcos 0=fw, 1=bw); Link L2 bidirecional (2=fw, 3=bw)
        self.caminhos = {
            (self.nA, self.nC): [0, 2],  # usa fw de L1 e fw de L2
            (self.nC, self.nA): [3, 1],  # usa bw de L2 e bw de L1
            (self.nB, self.nC): [2],     # usa apenas L2
            (self.nE, self.nC): None,    # inalcançável
        }

    def test_exportadas_no_all(self):
        """incidencia_multiclasse e volumes_observacoes constam em odme.__all__."""
        self.assertIn('incidencia_multiclasse', odme.__all__)
        self.assertIn('volumes_observacoes', odme.__all__)

    def test_duas_classes_dois_pares_posto_fw_bw_e_agregada(self):
        """2 classes × 2 pares, posto fw+bw: incidência 1 só nas obs da classe; agregada incide nas duas."""
        classes = [
            Classe('L', [(self.nA, self.nC, 100.0), (self.nB, self.nC, 40.0)], 1.0, False),
            Classe('P', [(self.nA, self.nC, 20.0), (self.nC, self.nA, 15.0)], 2.0, True),
        ]
        observacoes = [
            ({0, 1}, {'L'}, 100.0),       # obs 0: posto L1 (fw+bw), só L
            ({0, 1}, {'P'}, 35.0),        # obs 1: posto L1 (fw+bw), só P
            ({2, 3}, {'L', 'P'}, 175.0),  # obs 2: posto L2 (fw+bw), agregada L+P
        ]

        variaveis, inc = incidencia_multiclasse(classes, self.caminhos, observacoes)

        self.assertEqual(variaveis, [(0, 0), (0, 1), (1, 0), (1, 1)])
        self.assertEqual(
            inc,
            [
                {0: 1, 2: 1},  # (L, A->C): cruza L1 (obs 0) e L2 (obs 2); não incide em obs 1
                {2: 1},        # (L, B->C): cruza só L2 (obs 2)
                {1: 1, 2: 1},  # (P, A->C): cruza L1 (obs 1) e L2 (obs 2); não incide em obs 0
                {1: 1, 2: 1},  # (P, C->A): usa bw de L2 e bw de L1 -> 1 em obs 1 e 1 em obs 2
            ],
        )

    def test_classe_fora_de_toda_observacao_e_par_inalcancavel(self):
        """Classe fora de toda observação e par inalcançável (None) recebem incidência vazia."""
        classes = [
            Classe('L', [(self.nA, self.nC, 100.0), (self.nE, self.nC, 30.0)], 1.0, False),
            Classe('M', [(self.nA, self.nC, 50.0)], 1.5, False),
        ]
        observacoes = [({0, 1}, {'L'}, 100.0)]

        variaveis, inc = incidencia_multiclasse(classes, self.caminhos, observacoes)

        self.assertEqual(variaveis, [(0, 0), (0, 1), (1, 0)])
        self.assertEqual(
            inc,
            [
                {0: 1},  # (L, A->C)
                {},      # (L, E->C): caminho None -> vazia
                {},      # (M, A->C): classe M fora de toda observação -> vazia
            ],
        )

    def test_entradas_invalidas_levantam_value_error(self):
        """Entradas inválidas de D2 levantam ValueError em incidencia_multiclasse."""
        c_l = Classe('L', [(self.nA, self.nC, 100.0)], 1.0, False)
        c_p = Classe('P', [(self.nA, self.nC, 20.0)], 2.0, True)
        classes = [c_l, c_p]

        # classes vazia ou nome repetido
        with self.assertRaises(ValueError):
            incidencia_multiclasse([], self.caminhos, [({0}, {'L'}, 10.0)])
        with self.assertRaises(ValueError):
            incidencia_multiclasse([c_l, c_l], self.caminhos, [({0}, {'L'}, 10.0)])

        # nenhuma observação
        with self.assertRaises(ValueError):
            incidencia_multiclasse(classes, self.caminhos, [])

        # classe desconhecida na observação
        with self.assertRaises(ValueError):
            incidencia_multiclasse(classes, self.caminhos, [({0}, {'X'}, 10.0)])

        # observação sem arcos ou sem classes
        with self.assertRaises(ValueError):
            incidencia_multiclasse(classes, self.caminhos, [(set(), {'L'}, 10.0)])
        with self.assertRaises(ValueError):
            incidencia_multiclasse(classes, self.caminhos, [({0}, set(), 10.0)])
        with self.assertRaises(ValueError):
            incidencia_multiclasse(classes, self.caminhos, [({0}, 'L', 10.0)])

        # índice de arco inválido (negativo / bool / float)
        for bad_arc in (-1, True, 0.5):
            with self.assertRaises(ValueError):
                incidencia_multiclasse(classes, self.caminhos, [({bad_arc}, {'L'}, 10.0)])

        # alvo negativo ou não finito
        for bad_alvo in (-1.0, float('nan'), float('inf'), False):
            with self.assertRaises(ValueError):
                incidencia_multiclasse(classes, self.caminhos, [({0}, {'L'}, bad_alvo)])

        # demanda negativa ou não finita
        for bad_dem in (-5.0, float('nan'), float('inf'), True):
            c_bad = Classe('L', [(self.nA, self.nC, bad_dem)], 1.0, False)
            with self.assertRaises(ValueError):
                incidencia_multiclasse([c_bad], self.caminhos, [({0}, {'L'}, 10.0)])


class TestVolumesObservacoes(unittest.TestCase):
    """Testes de volumes_observacoes (D1, D2)."""

    def test_soma_apenas_classes_cobertas_e_arcos_do_posto(self):
        """volumes_observacoes soma somente as classes cobertas nos arcos da observação."""
        fluxos_classe = {
            'L': [100.0, 40.0, 120.0, 30.0],
            'P_I': [10.0, 5.0, 15.0, 2.0],
            'P_II': [8.0, 4.0, 6.0, 1.0],
        }
        observacoes = [
            ({0, 1}, {'L'}, 150.0),                # só L em L1 (fw+bw): 100 + 40 = 140
            ({0, 1}, {'P_I', 'P_II'}, 30.0),       # agregada P_I+P_II em L1: 10+5+8+4 = 27
            ({2}, {'L', 'P_I', 'P_II'}, 140.0),    # total no arco 2: 120 + 15 + 6 = 141
            ([0, 0, 1], ['L', 'L'], 140.0),        # duplicatas não contam em dobro
        ]

        vols = volumes_observacoes(fluxos_classe, observacoes)

        self.assertEqual(len(vols), 4)
        self.assertAlmostEqual(vols[0], 140.0, places=9)
        self.assertAlmostEqual(vols[1], 27.0, places=9)
        self.assertAlmostEqual(vols[2], 141.0, places=9)
        self.assertAlmostEqual(vols[3], 140.0, places=9)

    def test_entradas_invalidas_levantam_value_error(self):
        """Entradas inválidas levantam ValueError em volumes_observacoes."""
        fluxos = {
            'L': [10.0, 20.0],
            'P': [5.0, 15.0],
        }

        # fluxos_classe vazio ou vetores de tamanhos diferentes
        with self.assertRaises(ValueError):
            volumes_observacoes({}, [({0}, {'L'}, 10.0)])
        with self.assertRaises(ValueError):
            volumes_observacoes({'L': [1.0, 2.0], 'P': [1.0]}, [({0}, {'L'}, 10.0)])

        # nenhuma observação
        with self.assertRaises(ValueError):
            volumes_observacoes(fluxos, [])

        # classe desconhecida
        with self.assertRaises(ValueError):
            volumes_observacoes(fluxos, [({0}, {'X'}, 10.0)])

        # observação sem arcos ou sem classes
        with self.assertRaises(ValueError):
            volumes_observacoes(fluxos, [(set(), {'L'}, 10.0)])
        with self.assertRaises(ValueError):
            volumes_observacoes(fluxos, [({0}, set(), 10.0)])

        # índice de arco fora do intervalo [0, 1]
        for bad_arc in (-1, 2, 10, True):
            with self.assertRaises(ValueError):
                volumes_observacoes(fluxos, [({bad_arc}, {'L'}, 10.0)])

        # alvo negativo ou não finito
        for bad_alvo in (-1.0, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                volumes_observacoes(fluxos, [({0}, {'L'}, bad_alvo)])


class TestEstimarMatrizMulticlasse(unittest.TestCase):
    """Testes do laço externo multiclasse estimar_matriz_multiclasse (D1, D2)."""

    def _rmse_observacoes(self, fluxos_classe, observacoes):
        """Calcula %RMSE sobre um subconjunto de observações usando calibration.resumo."""
        vols = volumes_observacoes(fluxos_classe, observacoes)
        resultados = []
        for v_o, (_arcos, _cls, alvo) in zip(vols, observacoes):
            g = calibration.geh(v_o, alvo)
            resultados.append({
                'contagem': alvo,
                'modelado': v_o,
                'geh': g,
                'faixa': calibration.faixa_geh(g),
            })
        return calibration.resumo(resultados)['rmse_pct']

    def _rede_diamante(self):
        """Diamante com rotas alternativas (capacidade limitada -> split no BFW)."""
        nA, nB, nC, nD = (0.0, 0.0), (10.0, 0.0), (5.0, 5.0), (5.0, -5.0)
        arcs = [
            _make_arc('a1', 'L1', nA, nC, 5.0, capacity=500.0),  # 0 (norte)
            _make_arc('a2', 'L2', nC, nB, 5.0, capacity=500.0),  # 1 (norte)
            _make_arc('a3', 'L3', nA, nD, 6.0, capacity=500.0),  # 2 (sul)
            _make_arc('a4', 'L4', nD, nB, 6.0, capacity=500.0),  # 3 (sul)
        ]
        return arcs, (nA, nB, nC, nD)

    def test_exportada_no_all(self):
        """estimar_matriz_multiclasse consta em odme.__all__."""
        self.assertIn('estimar_matriz_multiclasse', odme.__all__)

    def test_regressao_uma_classe_aon_e_bfw(self):
        """1 classe (UCP=1) reproduz estimar_matriz (rel_tol 1e-9) em AoN e BFW."""
        arcs, (nA, nB, nC, nD) = self._rede_diamante()
        matriz_verdadeira = [
            (nA, nB, 1100.0),
            (nA, nC, 200.0),
            (nA, nD, 250.0),
            (nC, nD, 0.0),
        ]
        semente = [
            (nA, nB, 660.0),
            (nA, nC, 120.0),
            (nA, nD, 150.0),
            (nC, nD, 0.0),
        ]
        postos_arcos = [{0}, {2}]

        for metodo in ('aon', 'bfw'):
            with self.subTest(method=metodo):
                g_ref = build_graph(arcs)
                assign_kw = {'max_iter': 20, 'gap_tol': 1e-6, 'alpha': 0.15, 'beta': 4.0}
                flows_true, _, _ = assign(
                    g_ref, arcs=arcs, od_pairs=matriz_verdadeira, method=metodo, **assign_kw
                )
                alvos = [flows_true[0], flows_true[2]]

                od_ref, flows_ref, hist_ref, stats_ref = estimar_matriz(
                    build_graph(arcs),
                    arcs,
                    semente,
                    postos_arcos,
                    alvos,
                    method=metodo,
                    max_outer=5,
                    max_inner=10,
                    assign_kwargs=assign_kw,
                )

                observacoes = [
                    (arcos_p, {'t'}, alvo)
                    for arcos_p, alvo in zip(postos_arcos, alvos)
                ]
                classes_est, flows_ucp, hist_multi, stats_multi = estimar_matriz_multiclasse(
                    build_graph(arcs),
                    arcs,
                    [Classe('t', semente, 1.0, False)],
                    observacoes,
                    method=metodo,
                    max_outer=5,
                    max_inner=10,
                    assign_kwargs=assign_kw,
                )

                self.assertEqual(len(classes_est), 1)
                self.assertEqual(classes_est[0].nome, 't')
                self.assertEqual(stats_multi['method'], stats_ref['method'])

                # Demandas iguais com tolerância relativa 1e-9
                self.assertEqual(len(classes_est[0].od_pairs), len(od_ref))
                for (o_m, d_m, t_m), (o_r, d_r, t_r) in zip(classes_est[0].od_pairs, od_ref):
                    self.assertEqual((o_m, d_m), (o_r, d_r))
                    if t_r == 0.0:
                        self.assertEqual(t_m, 0.0)
                    else:
                        self.assertTrue(
                            math.isclose(t_m, t_r, rel_tol=1e-9, abs_tol=0.0),
                            f"{metodo}: {t_m} != {t_r}",
                        )

                # Fluxos finais iguais
                for f_m, f_r in zip(flows_ucp, flows_ref):
                    self.assertTrue(math.isclose(f_m, f_r, rel_tol=1e-9, abs_tol=1e-9))

                # Mesmo histórico de rmse_pct
                self.assertEqual(len(hist_multi), len(hist_ref))
                for h_m, h_r in zip(hist_multi, hist_ref):
                    self.assertEqual(h_m['outer'], h_r['outer'])
                    self.assertTrue(
                        math.isclose(
                            h_m['rmse_pct'], h_r['rmse_pct'], rel_tol=1e-9, abs_tol=1e-9
                        ),
                        f"{metodo} outer {h_m['outer']}: {h_m['rmse_pct']} != {h_r['rmse_pct']}",
                    )

    def test_regressao_uma_classe_com_zone_node(self):
        """assign_kwargs['zone_node'] encaminhado reproduz estimar_matriz e preserva IDs de zona."""
        arcs, (nA, nB, nC, nD) = self._rede_diamante()
        zone_node = {'ZA': nA, 'ZB': nB, 'ZC': nC, 'ZD': nD}
        semente = [('ZA', 'ZB', 400.0), ('ZA', 'ZC', 100.0), ('ZA', 'ZD', 120.0)]
        postos_arcos = [{0}, {2}]
        alvos = [700.0, 200.0]
        assign_kw = {'max_iter': 15, 'gap_tol': 1e-5, 'zone_node': zone_node}

        od_ref, _f_ref, hist_ref, _s_ref = estimar_matriz(
            build_graph(arcs), arcs, semente, postos_arcos, alvos,
            method='bfw', max_outer=4, max_inner=10, assign_kwargs=assign_kw,
        )
        obs = [(arcos_p, {'t'}, alvo) for arcos_p, alvo in zip(postos_arcos, alvos)]
        cls_est, _f_m, hist_m, _s_m = estimar_matriz_multiclasse(
            build_graph(arcs), arcs, [Classe('t', semente, 1.0, False)], obs,
            method='bfw', max_outer=4, max_inner=10, assign_kwargs=assign_kw,
        )

        self.assertEqual(
            [(o, d) for o, d, _ in cls_est[0].od_pairs],
            [('ZA', 'ZB'), ('ZA', 'ZC'), ('ZA', 'ZD')],
        )
        for (_o1, _d1, t_m), (_o2, _d2, t_r) in zip(cls_est[0].od_pairs, od_ref):
            self.assertTrue(math.isclose(t_m, t_r, rel_tol=1e-9, abs_tol=1e-9))
        self.assertEqual(len(hist_m), len(hist_ref))
        for h_m, h_r in zip(hist_m, hist_ref):
            self.assertTrue(
                math.isclose(h_m['rmse_pct'], h_r['rmse_pct'], rel_tol=1e-9, abs_tol=1e-9)
            )

    def test_duas_classes_sinteticas_reduz_rmse_e_distancia_por_classe(self):
        """2 classes sintéticas: %RMSE cai nas duas e soma |t - t_verd| diminui em cada classe."""
        # Árvore com 4 links direcionados: A -> B -> C, B -> D, C -> E
        nA, nB, nC, nD, nE = (0.0, 0.0), (10.0, 0.0), (20.0, 5.0), (20.0, -5.0), (30.0, 5.0)
        arcs = [
            _make_arc('a1', 'L1', nA, nB, 5.0),  # 0
            _make_arc('a2', 'L2', nB, nC, 4.0),  # 1
            _make_arc('a3', 'L3', nB, nD, 6.0),  # 2
            _make_arc('a4', 'L4', nC, nE, 3.0),  # 3
        ]
        graph = build_graph(arcs)

        verd_L = [
            (nA, nB, 120.0),
            (nA, nC, 200.0),
            (nA, nD, 150.0),
            (nA, nE, 180.0),
            (nB, nC, 90.0),
            (nB, nD, 110.0),
            (nC, nE, 80.0),
            (nD, nE, 0.0),  # célula zero
        ]
        verd_P = [
            (nA, nB, 30.0),
            (nA, nC, 60.0),
            (nA, nD, 45.0),
            (nA, nE, 50.0),
            (nB, nC, 25.0),
            (nB, nD, 35.0),
            (nC, nE, 20.0),
            (nD, nE, 0.0),  # célula zero
        ]
        classes_verd = [
            Classe('L', verd_L, 1.0, False),
            Classe('P', verd_P, 2.0, True),
        ]
        _tot_v, _h_v, stats_verd = assign_multiclasse(
            graph, arcs=arcs, classes=classes_verd, method='aon'
        )
        fc_verd = stats_verd['fluxos_classe']

        obs_L = [({i}, {'L'}, fc_verd['L'][i]) for i in range(len(arcs))]
        obs_P = [({i}, {'P'}, fc_verd['P'][i]) for i in range(len(arcs))]
        observacoes = obs_L + obs_P

        # Perturbações distintas por classe preservando o padrão de zeros
        fatores_L = [0.60, 0.65, 0.55, 0.70, 0.60, 0.55, 0.65, 1.0]
        fatores_P = [1.50, 1.40, 1.60, 1.35, 1.45, 1.55, 1.40, 1.0]
        sem_L = [(o, d, t * f) for (o, d, t), f in zip(verd_L, fatores_L)]
        sem_P = [(o, d, t * f) for (o, d, t), f in zip(verd_P, fatores_P)]
        classes_sem = [
            Classe('L', sem_L, 1.0, False),
            Classe('P', sem_P, 2.0, True),
        ]

        _tot_i, _h_i, stats_ini = assign_multiclasse(
            graph, arcs=arcs, classes=classes_sem, method='aon'
        )
        rmse_L_ini = self._rmse_observacoes(stats_ini['fluxos_classe'], obs_L)
        rmse_P_ini = self._rmse_observacoes(stats_ini['fluxos_classe'], obs_P)
        dist_L_ini = sum(abs(s[2] - v[2]) for s, v in zip(sem_L, verd_L))
        dist_P_ini = sum(abs(s[2] - v[2]) for s, v in zip(sem_P, verd_P))

        classes_est, _flows_ucp, hist, stats_est = estimar_matriz_multiclasse(
            graph, arcs, classes_sem, observacoes, method='aon', max_outer=5, max_inner=20
        )

        self.assertGreaterEqual(len(hist), 1)
        rmse_L_fim = self._rmse_observacoes(stats_est['fluxos_classe'], obs_L)
        rmse_P_fim = self._rmse_observacoes(stats_est['fluxos_classe'], obs_P)
        dist_L_fim = sum(abs(e[2] - v[2]) for e, v in zip(classes_est[0].od_pairs, verd_L))
        dist_P_fim = sum(abs(e[2] - v[2]) for e, v in zip(classes_est[1].od_pairs, verd_P))

        # %RMSE cai nas duas classes
        self.assertLess(rmse_L_fim, rmse_L_ini)
        self.assertLess(rmse_P_fim, rmse_P_ini)
        self.assertLess(rmse_L_fim, 1.0)
        self.assertLess(rmse_P_fim, 1.0)

        # Distância à verdadeira diminui em cada classe
        self.assertLess(dist_L_fim, dist_L_ini)
        self.assertLess(dist_P_fim, dist_P_ini)

        # Zeros preservados em ambas as classes
        self.assertEqual(classes_est[0].od_pairs[-1], (nD, nE, 0.0))
        self.assertEqual(classes_est[1].od_pairs[-1], (nD, nE, 0.0))

    def test_agregada_pi_pii_fecha_contagem_e_preserva_razao(self):
        """3 classes (L, P_I, P_II): agregada P_I+P_II fecha (< 1%) e preserva razão P_I/P_II."""
        # Árvore em Y: A -> B, B -> C, B -> D (todos os links contados)
        nA, nB, nC, nD = (0.0, 0.0), (10.0, 0.0), (20.0, 5.0), (20.0, -5.0)
        arcs = [
            _make_arc('a1', 'L1', nA, nB, 5.0),  # 0
            _make_arc('a2', 'L2', nB, nC, 4.0),  # 1
            _make_arc('a3', 'L3', nB, nD, 6.0),  # 2
        ]
        graph = build_graph(arcs)

        pares_base = [(nA, nB), (nA, nC), (nA, nD), (nB, nC), (nB, nD)]
        verd_L = [(o, d, v) for (o, d), v in zip(pares_base, [100.0, 220.0, 160.0, 90.0, 130.0])]
        verd_PI = [(o, d, v) for (o, d), v in zip(pares_base, [20.0, 50.0, 35.0, 15.0, 25.0])]
        verd_PII = [(o, d, v) for (o, d), v in zip(pares_base, [10.0, 30.0, 25.0, 10.0, 20.0])]

        _tot_v, _h_v, stats_verd = assign_multiclasse(
            graph,
            arcs=arcs,
            classes=[
                Classe('L', verd_L, 1.0, False),
                Classe('P_I', verd_PI, 2.0, True),
                Classe('P_II', verd_PII, 2.0, True),
            ],
            method='aon',
        )
        fc_verd = stats_verd['fluxos_classe']

        observacoes = []
        alvos_pesados = []
        alvos_leves = []
        for i in range(len(arcs)):
            cont_leves = fc_verd['L'][i]
            cont_pesados = fc_verd['P_I'][i] + fc_verd['P_II'][i]
            alvos_leves.append(cont_leves)
            alvos_pesados.append(cont_pesados)
            observacoes.append(({i}, {'L'}, cont_leves))
            observacoes.append(({i}, {'P_I', 'P_II'}, cont_pesados))

        # Semente perturbada com razões P_I/P_II conhecidas e distintas por par
        sem_L = [(o, d, v) for (o, d), v in zip(pares_base, [60.0, 300.0, 90.0, 130.0, 75.0])]
        sem_PI = [(o, d, v) for (o, d), v in zip(pares_base, [12.0, 20.0, 24.0, 9.0, 18.0])]
        sem_PII = [(o, d, v) for (o, d), v in zip(pares_base, [8.0, 30.0, 12.0, 18.0, 6.0])]
        razoes_semente = [pi[2] / pii[2] for pi, pii in zip(sem_PI, sem_PII)]

        classes_sem = [
            Classe('L', sem_L, 1.0, False),
            Classe('P_I', sem_PI, 2.0, True),
            Classe('P_II', sem_PII, 2.0, True),
        ]

        classes_est, _flows_ucp, _hist, stats_est = estimar_matriz_multiclasse(
            graph, arcs, classes_sem, observacoes, method='aon', max_outer=5, max_inner=25
        )
        fc_est = stats_est['fluxos_classe']

        # v_pesados fecha com a contagem em cada link (erro relativo < 1%)
        for i in range(len(arcs)):
            v_pesados = fc_est['P_I'][i] + fc_est['P_II'][i]
            erro_rel = abs(v_pesados - alvos_pesados[i]) / alvos_pesados[i]
            self.assertLess(erro_rel, 0.01, f"Link {i}: erro relativo {erro_rel:.4f}")
            erro_rel_l = abs(fc_est['L'][i] - alvos_leves[i]) / alvos_leves[i]
            self.assertLess(erro_rel_l, 0.01, f"Link {i} (L): erro relativo {erro_rel_l:.4f}")

        # Razão P_I / P_II de cada par é exatamente a da semente
        est_PI = classes_est[1].od_pairs
        est_PII = classes_est[2].od_pairs
        for idx, razao_esp in enumerate(razoes_semente):
            self.assertAlmostEqual(est_PI[idx][2] / est_PII[idx][2], razao_esp, places=6)

    def test_invariantes_zero_classe_sem_obs_nao_negativa_e_saida_paralela(self):
        """Zero fica zero, classe sem obs não muda, demandas >= 0 e saída paralela à entrada."""
        nA, nB, nC, nE = (0.0, 0.0), (10.0, 0.0), (20.0, 0.0), (0.0, -10.0)
        fora = (999.0, 999.0)
        arcs = [
            _make_arc('a1', 'L1', nA, nB, 5.0),  # 0 (contado)
            _make_arc('a2', 'L2', nB, nC, 5.0),  # 1 (não contado)
            _make_arc('a3', 'L3', nA, nE, 3.0),  # 2 (não contado, E sem saída)
        ]
        graph = build_graph(arcs)

        pares_L = [
            (nB, nC, 42.0),   # não cruza posto 0 -> inalterado
            (nA, nC, 100.0),  # cruza posto 0 -> ajustado
            (nA, nB, 0.0),    # célula zero -> permanece 0 mesmo com P > 0 no mesmo par
            (nE, nC, 18.0),   # inalcançável -> inalterado
            (fora, nB, 25.0), # nó fora do grafo -> inalterado
        ]
        pares_P = [
            (nA, nB, 30.0),   # demanda positiva em P para o par que é zero em L
            (nA, nC, 0.0),    # célula zero em P
        ]
        pares_M = [
            (nA, nB, 55.0),   # classe sem nenhuma observação -> não muda
            (nA, nC, 77.5),
        ]
        entrada = [
            Classe('L', list(pares_L), 1.0, False),
            Classe('P', list(pares_P), 2.0, True),
            Classe('M', list(pares_M), 1.5, False),
        ]
        entrada_snapshot = [
            (c.nome, list(c.od_pairs), c.ucp, c.pesado) for c in entrada
        ]

        # Obs com alvo > 0 para L e alvo == 0 para P (testa não negatividade)
        observacoes = [
            ({0}, {'L'}, 250.0),
            ({0}, {'P'}, 0.0),
        ]
        progresso = []
        classes_est, _flows, hist, _stats = estimar_matriz_multiclasse(
            graph,
            arcs,
            entrada,
            observacoes,
            method='aon',
            max_outer=3,
            max_inner=15,
            progress=lambda k, m: progresso.append((k, m)),
        )

        # Entrada não é mutada
        self.assertEqual(
            [(c.nome, list(c.od_pairs), c.ucp, c.pesado) for c in entrada],
            entrada_snapshot,
        )
        # Progress chamado corretamente
        self.assertEqual(progresso, [(i + 1, 3) for i in range(len(hist))])

        # Saída paralela à entrada: ordem de classes, metadados e ordem/nós dos pares
        self.assertEqual([c.nome for c in classes_est], ['L', 'P', 'M'])
        self.assertEqual([c.ucp for c in classes_est], [1.0, 2.0, 1.5])
        self.assertEqual([c.pesado for c in classes_est], [False, True, False])
        for c_est, c_in in zip(classes_est, entrada):
            self.assertEqual(len(c_est.od_pairs), len(c_in.od_pairs))
            self.assertEqual(
                [(o, d) for o, d, _ in c_est.od_pairs],
                [(o, d) for o, d, _ in c_in.od_pairs],
            )
            # Nenhuma demanda negativa e todas finitas
            self.assertTrue(all(math.isfinite(t) and t >= 0.0 for _, _, t in c_est.od_pairs))

        # Células zero continuam exatamente zero por classe
        self.assertEqual(classes_est[0].od_pairs[2][2], 0.0)
        self.assertEqual(classes_est[1].od_pairs[1][2], 0.0)

        # Pares de L que não cruzam posto 0 ficam intactos; A->C sobe para 250
        self.assertEqual(classes_est[0].od_pairs[0][2], 42.0)
        self.assertAlmostEqual(classes_est[0].od_pairs[1][2], 250.0, places=4)
        self.assertEqual(classes_est[0].od_pairs[3][2], 18.0)
        self.assertEqual(classes_est[0].od_pairs[4][2], 25.0)

        # Alvo 0 reduz P sem ficar negativo
        self.assertGreaterEqual(classes_est[1].od_pairs[0][2], 0.0)
        self.assertLess(classes_est[1].od_pairs[0][2], 1e-3)

        # Classe M (sem observação) não muda em nada
        self.assertEqual(classes_est[2].od_pairs, pares_M)

    def test_entradas_invalidas_levantam_value_error(self):
        """Entradas inválidas de D2 levantam ValueError em estimar_matriz_multiclasse."""
        nA, nB = (0.0, 0.0), (10.0, 0.0)
        arcs = [_make_arc('a1', 'L1', nA, nB, 5.0)]
        graph = build_graph(arcs)
        c_l = Classe('L', [(nA, nB, 100.0)], 1.0, False)
        c_p = Classe('P', [(nA, nB, 20.0)], 2.0, True)
        classes = [c_l, c_p]
        obs_ok = [({0}, {'L'}, 100.0)]

        # classes vazia ou nome repetido
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, arcs, [], obs_ok)
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, arcs, [c_l, c_l], obs_ok)

        # UCP inválida (<= 0 ou NaN)
        for bad_ucp in (0.0, -1.0, float('nan')):
            c_bad_ucp = Classe('L', [(nA, nB, 100.0)], bad_ucp, False)
            with self.assertRaises(ValueError):
                estimar_matriz_multiclasse(graph, arcs, [c_bad_ucp], obs_ok)

        # nenhuma observação
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, arcs, classes, [])

        # observação sem arcos, sem classes ou classe desconhecida
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, arcs, classes, [(set(), {'L'}, 100.0)])
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, arcs, classes, [({0}, set(), 100.0)])
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, arcs, classes, [({0}, {'X'}, 100.0)])

        # índice de arco fora do intervalo [0, 0] ou bool
        for bad_arc in (-1, 1, 5, True):
            with self.assertRaises(ValueError):
                estimar_matriz_multiclasse(graph, arcs, classes, [({bad_arc}, {'L'}, 100.0)])

        # alvo negativo ou não finito
        for bad_alvo in (-1.0, float('nan'), float('inf'), False):
            with self.assertRaises(ValueError):
                estimar_matriz_multiclasse(graph, arcs, classes, [({0}, {'L'}, bad_alvo)])

        # demanda negativa ou não finita
        for bad_dem in (-5.0, float('nan'), float('inf'), True):
            c_bad = Classe('L', [(nA, nB, bad_dem)], 1.0, False)
            with self.assertRaises(ValueError):
                estimar_matriz_multiclasse(graph, arcs, [c_bad], obs_ok)

        # max_outer / max_inner < 1 ou bool / float
        for bad_n in (0, -1, True, False, 1.5):
            with self.assertRaises(ValueError):
                estimar_matriz_multiclasse(graph, arcs, classes, obs_ok, max_outer=bad_n)
            with self.assertRaises(ValueError):
                estimar_matriz_multiclasse(graph, arcs, classes, obs_ok, max_inner=bad_n)

        # método desconhecido
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, arcs, classes, obs_ok, method='invalido')

        # arcs com tamanho diferente de graph.arcs
        with self.assertRaises(ValueError):
            estimar_matriz_multiclasse(graph, [], classes, obs_ok)


class TestProgressoOdme(unittest.TestCase):
    """Repasse de progresso interno e cancelamento na ODME simples e multiclasse (D4)."""

    def _rede_diamante(self):
        nA = (0.0, 0.0)
        nB = (10.0, 0.0)
        nC = (5.0, 5.0)
        nD = (5.0, -5.0)
        arcs = [
            _make_arc('a1', 'L1', nA, nC, 5.0, capacity=500.0),
            _make_arc('a2', 'L2', nC, nB, 5.0, capacity=500.0),
            _make_arc('a3', 'L3', nA, nD, 6.0, capacity=500.0),
            _make_arc('a4', 'L4', nD, nB, 6.0, capacity=500.0),
        ]
        graph = build_graph(arcs)
        return graph, arcs, (nA, nB, nC, nD)

    def _cenario_simples(self):
        graph, arcs, (nA, nB, nC, nD) = self._rede_diamante()
        assign_kw = {'max_iter': 8, 'gap_tol': 1e-12}
        matriz_verdadeira = [
            (nA, nB, 1100.0),
            (nA, nC, 200.0),
            (nA, nD, 250.0),
        ]
        flows_true, _, _ = assign(
            graph, arcs=arcs, od_pairs=matriz_verdadeira, method='msa', **assign_kw
        )
        postos_arcos = [{0}, {2}]
        alvos = [flows_true[0], flows_true[2]]
        semente = [(o, d, dem * 0.6) for o, d, dem in matriz_verdadeira]
        return graph, arcs, semente, postos_arcos, alvos

    def _cenario_multiclasse(self):
        graph, arcs, (nA, nB, nC, nD) = self._rede_diamante()
        assign_kw = {'max_iter': 8, 'gap_tol': 1e-12}
        pares_L = [
            (nA, nB, 700.0),
            (nA, nC, 150.0),
            (nA, nD, 180.0),
        ]
        pares_P = [
            (nA, nB, 200.0),
            (nA, nC, 40.0),
            (nA, nD, 50.0),
        ]
        classes_true = [
            Classe('L', pares_L, 1.0, False),
            Classe('P', pares_P, 2.0, True),
        ]
        _, _, stats_true = assign_multiclasse(
            graph, arcs=arcs, classes=classes_true, method='bfw', **assign_kw
        )
        fc = stats_true['fluxos_classe']
        observacoes = [
            ({0}, {'L'}, fc['L'][0]),
            ({0}, {'P'}, fc['P'][0]),
            ({2}, {'L', 'P'}, fc['L'][2] + fc['P'][2]),
        ]
        semente = [
            Classe('L', [(o, d, dem * 0.6) for o, d, dem in pares_L], 1.0, False),
            Classe('P', [(o, d, dem * 0.6) for o, d, dem in pares_P], 2.0, True),
        ]
        return graph, arcs, semente, observacoes

    def _verificar_chamadas_progresso(self, chamadas, max_outer, n_outer):
        """Confere rótulos internos e monotonicidade de pct em cada iteração externa."""
        iniciais = [
            (pct, txt) for pct, txt in chamadas
            if '· alocação inicial' in txt
        ]
        self.assertGreater(len(iniciais), 1)
        for (p0, _), (p1, _) in zip(iniciais, iniciais[1:]):
            self.assertGreaterEqual(p1, p0)

        self.assertGreaterEqual(n_outer, 1)
        for outer in range(1, n_outer + 1):
            tag = f'{outer}/{max_outer}'
            da_iteracao = [(pct, txt) for pct, txt in chamadas if tag in txt]
            internas = [
                (pct, txt) for pct, txt in da_iteracao
                if 'alocação ' in txt and 'alocação inicial' not in txt
            ]
            self.assertGreater(len(internas), 1, f'sem chamadas internas em {tag}')
            for (p0, _), (p1, _) in zip(da_iteracao, da_iteracao[1:]):
                self.assertGreaterEqual(p1, p0, f'percentual decresceu em {tag}: {da_iteracao}')

    def test_progresso_interno_odme_simples(self):
        graph, arcs, semente, postos_arcos, alvos = self._cenario_simples()
        chamadas = []
        p = progresso.Progresso(
            etapa='ODME',
            atualizar=lambda pct, txt: chamadas.append((pct, txt)),
        )
        progress_extra = lambda *_a, **_kw: self.fail('progress em assign_kwargs não deve ser chamado')
        assign_kw = {'max_iter': 8, 'gap_tol': 1e-12, 'progress': progress_extra}

        max_outer = 4
        _od, _flows, hist, _stats = estimar_matriz(
            graph,
            arcs,
            semente,
            postos_arcos,
            alvos,
            method='msa',
            max_outer=max_outer,
            max_inner=10,
            assign_kwargs=assign_kw,
            progress=p,
        )

        # assign_kwargs original não foi mutado
        self.assertIs(assign_kw['progress'], progress_extra)
        self._verificar_chamadas_progresso(chamadas, max_outer, len(hist))

    def test_progresso_interno_odme_multiclasse(self):
        graph, arcs, semente, observacoes = self._cenario_multiclasse()
        chamadas = []
        p = progresso.Progresso(
            etapa='ODME',
            atualizar=lambda pct, txt: chamadas.append((pct, txt)),
        )
        progress_extra = lambda *_a, **_kw: self.fail('progress em assign_kwargs não deve ser chamado')
        assign_kw = {'max_iter': 8, 'gap_tol': 1e-12, 'progress': progress_extra}

        max_outer = 4
        _cls, _flows, hist, _stats = estimar_matriz_multiclasse(
            graph,
            arcs,
            semente,
            observacoes,
            method='bfw',
            max_outer=max_outer,
            max_inner=10,
            assign_kwargs=assign_kw,
            progress=p,
        )

        self.assertIs(assign_kw['progress'], progress_extra)
        self._verificar_chamadas_progresso(chamadas, max_outer, len(hist))

    def test_cancelado_em_alocacao_interna_interrompe_estimar_matriz(self):
        for alvo_texto in ('alocação inicial 2/', '1/4 · alocação 2/'):
            with self.subTest(alvo=alvo_texto):
                graph, arcs, semente, postos_arcos, alvos = self._cenario_simples()
                chamadas = []
                cancelar = [False]

                def sink(pct, txt):
                    chamadas.append((pct, txt))
                    if alvo_texto in txt:
                        cancelar[0] = True

                p = progresso.Progresso(
                    etapa='ODME',
                    atualizar=sink,
                    cancelado=lambda: cancelar[0],
                )

                with self.assertRaises(progresso.Cancelado):
                    estimar_matriz(
                        graph,
                        arcs,
                        semente,
                        postos_arcos,
                        alvos,
                        method='msa',
                        max_outer=4,
                        max_inner=10,
                        assign_kwargs={'max_iter': 8, 'gap_tol': 1e-12},
                        progress=p,
                    )

                self.assertTrue(cancelar[0])
                self.assertIn(alvo_texto, chamadas[-1][1])

    def test_cancelado_em_alocacao_interna_interrompe_estimar_matriz_multiclasse(self):
        for alvo_texto in ('alocação inicial 2/', '1/4 · alocação 2/'):
            with self.subTest(alvo=alvo_texto):
                graph, arcs, semente, observacoes = self._cenario_multiclasse()
                chamadas = []
                cancelar = [False]

                def sink(pct, txt):
                    chamadas.append((pct, txt))
                    if alvo_texto in txt:
                        cancelar[0] = True

                p = progresso.Progresso(
                    etapa='ODME',
                    atualizar=sink,
                    cancelado=lambda: cancelar[0],
                )

                with self.assertRaises(progresso.Cancelado):
                    estimar_matriz_multiclasse(
                        graph,
                        arcs,
                        semente,
                        observacoes,
                        method='bfw',
                        max_outer=4,
                        max_inner=10,
                        assign_kwargs={'max_iter': 8, 'gap_tol': 1e-12},
                        progress=p,
                    )

                self.assertTrue(cancelar[0])
                self.assertIn(alvo_texto, chamadas[-1][1])

    def test_retentativa_recebe_progresso_interno(self):
        graph, arcs, semente, postos_arcos, alvos = self._cenario_simples()
        chamadas_simples = []
        p_simples = progresso.Progresso(
            etapa='ODME',
            atualizar=lambda pct, txt: chamadas_simples.append((pct, txt)),
        )
        chamadas_por_assign = []
        orig_assign = odme.assignment.assign

        def fake_assign(*args, **kwargs):
            antes = len(chamadas_simples)
            flows, hist, stats = orig_assign(*args, **kwargs)
            chamadas_por_assign.append(
                (kwargs.get('progress'), chamadas_simples[antes:])
            )
            if len(chamadas_por_assign) == 2:
                # Força piora na 1ª candidata para acionar retentativa em outer=1
                flows = [f * 10.0 for f in flows]
            return flows, hist, stats

        with mock.patch.object(odme.assignment, 'assign', side_effect=fake_assign):
            estimar_matriz(
                graph,
                arcs,
                semente,
                postos_arcos,
                alvos,
                method='msa',
                max_outer=1,
                max_inner=10,
                assign_kwargs={'max_iter': 3, 'gap_tol': 1e-12},
                progress=p_simples,
            )

        self.assertGreaterEqual(len(chamadas_por_assign), 3)
        prog_retentativa, eventos_retentativa = chamadas_por_assign[2]
        self.assertIsNotNone(prog_retentativa)
        self.assertGreaterEqual(len(eventos_retentativa), 1)
        self.assertTrue(
            all('1/1 · alocação ' in txt for _, txt in eventos_retentativa)
        )

        # Mesmo teste para estimar_matriz_multiclasse
        graph_m, arcs_m, semente_m, observacoes_m = self._cenario_multiclasse()
        chamadas_mc = []
        p_mc = progresso.Progresso(
            etapa='ODME',
            atualizar=lambda pct, txt: chamadas_mc.append((pct, txt)),
        )
        chamadas_por_assign_mc = []
        orig_assign_mc = odme.multiclass.assign_multiclasse

        def fake_assign_mc(*args, **kwargs):
            antes = len(chamadas_mc)
            flows, hist, stats = orig_assign_mc(*args, **kwargs)
            chamadas_por_assign_mc.append(
                (kwargs.get('progress'), chamadas_mc[antes:])
            )
            if len(chamadas_por_assign_mc) == 2:
                stats = dict(stats)
                stats['fluxos_classe'] = {
                    k: [v * 10.0 for v in vec]
                    for k, vec in stats['fluxos_classe'].items()
                }
            return flows, hist, stats

        with mock.patch.object(
            odme.multiclass, 'assign_multiclasse', side_effect=fake_assign_mc
        ):
            estimar_matriz_multiclasse(
                graph_m,
                arcs_m,
                semente_m,
                observacoes_m,
                method='bfw',
                max_outer=1,
                max_inner=10,
                assign_kwargs={'max_iter': 3, 'gap_tol': 1e-12},
                progress=p_mc,
            )

        self.assertGreaterEqual(len(chamadas_por_assign_mc), 3)
        prog_retentativa_mc, eventos_retentativa_mc = chamadas_por_assign_mc[2]
        self.assertIsNotNone(prog_retentativa_mc)
        self.assertGreaterEqual(len(eventos_retentativa_mc), 1)
        self.assertTrue(
            all('1/1 · alocação ' in txt for _, txt in eventos_retentativa_mc)
        )


if __name__ == '__main__':
    unittest.main()


class TestObservacoesCobertas(unittest.TestCase):
    """Regra de exclusão de observações cobertas por linhas mais detalhadas."""

    def test_total_coberta_por_leves_e_pesados(self):
        linhas = [
            (['L', 'P'], ['A', 'B']),
            (['L'], ['A', 'B']),
            (['P'], ['A']),
        ]
        res = observacoes_cobertas(linhas)
        self.assertEqual(res[0], {'A'})  # B não tem pesados: total fica
        self.assertEqual(res[1], set())
        self.assertEqual(res[2], set())

    def test_total_so_com_leves_fica(self):
        res = observacoes_cobertas([(['L', 'P'], ['A']), (['L'], ['A'])])
        self.assertEqual(res, [set(), set()])

    def test_pesados_coberta_por_p1_e_p2(self):
        linhas = [
            (['P1', 'P2'], ['A', 'B']),
            (['P1'], ['A', 'B']),
            (['P2'], ['A']),
        ]
        res = observacoes_cobertas(linhas)
        self.assertEqual(res[0], {'A'})

    def test_posto_so_com_total_fica(self):
        res = observacoes_cobertas([(['L', 'P'], ['A']), (['L'], ['B']), (['P'], ['B'])])
        self.assertEqual(res[0], set())

    def test_mesmas_classes_nao_se_cobrem(self):
        res = observacoes_cobertas([(['L', 'P'], ['A']), (['P', 'L'], ['A'])])
        self.assertEqual(res, [set(), set()])

    def test_cobertura_transitiva_e_pesados_dentro_do_total(self):
        linhas = [
            (['L', 'P1', 'P2'], ['A']),
            (['L'], ['A']),
            (['P1', 'P2'], ['A']),
            (['P1'], ['A']),
            (['P2'], ['A']),
        ]
        res = observacoes_cobertas(linhas)
        self.assertEqual(res[0], {'A'})
        self.assertEqual(res[2], {'A'})
        self.assertEqual(res[1:2] + res[3:], [set(), set(), set()])

    def test_sem_linhas(self):
        self.assertEqual(observacoes_cobertas([]), [])
