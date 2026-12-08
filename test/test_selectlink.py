# coding=utf-8
"""Testes unitários para análise de arco selecionado (selectlink.py — D3)."""

import ast
import unittest

from desire_lines.traffic import network, selectlink
from desire_lines.traffic.assignment import assign
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.multiclass import Classe, assign_multiclasse
from desire_lines.traffic.network import Arc, CONNECTOR_LINK_ID


def _rede_duas_rotas():
    """Rede pequena com duas rotas concorrentes (O→A→D e O→B→D), um arco sem uso
    e dois pares OD: (O, D) disputa as duas rotas e (O, A) usa apenas a primeira.

    Índices dos arcos:
      0: O→A (t0=10, cap=1000)
      1: A→D (t0=12, cap=1200)
      2: O→B (t0=15, cap=1500)
      3: B→D (t0=14, cap=1100)
      4: O→D direto caro (t0=500, cap=1000) — arco sem uso
    """
    nO = (0.0, 0.0)
    nA = (5.0, 5.0)
    nB = (5.0, -5.0)
    nD = (10.0, 0.0)

    def arco(i, u, v, t0, cap):
        return Arc("a%d" % i, "L%d" % i, u, v, 1000.0, t0, cap, "rodoviario", {}, {}, [u, v])

    arcs = [
        arco(0, nO, nA, 10.0, 1000.0),
        arco(1, nA, nD, 12.0, 1200.0),
        arco(2, nO, nB, 15.0, 1500.0),
        arco(3, nB, nD, 14.0, 1100.0),
        arco(4, nO, nD, 500.0, 1000.0),
    ]
    od = [(nO, nD, 3000.0), (nO, nA, 600.0)]
    return build_graph(arcs), od, {'O': nO, 'A': nA, 'B': nB, 'D': nD}


class TestSemQgis(unittest.TestCase):
    """Garante que selectlink.py é Python puro e não importa nem menciona qgis."""

    def test_selectlink_nao_contem_qgis(self):
        with open(selectlink.__file__, 'r', encoding='utf-8') as f:
            conteudo = f.read()

        self.assertNotIn('qgis', conteudo.lower())

        tree = ast.parse(conteudo)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(alias.name.lower().startswith('qgis'))
            elif isinstance(node, ast.ImportFrom):
                mod = (node.module or '').lower()
                self.assertFalse(mod.startswith('qgis'))


class TestSelectLinkClasseUnica(unittest.TestCase):
    """Critérios de aceite em classe única (AoN, MSA, FW, CFW, BFW)."""

    def test_equilibrio_conservacao_em_msa_fw_cfw_bfw(self):
        """Para MSA, FW, CFW e BFW, Σ demanda_sel == fluxos[arco] e fluxos_sl[arco] == fluxos[arco]."""
        for metodo in ('msa', 'fw', 'cfw', 'bfw'):
            with self.subTest(metodo=metodo):
                graph, od, nos = _rede_duas_rotas()
                registro = {}
                fluxos, _hist, _st = assign(
                    graph, od_pairs=od, method=metodo,
                    max_iter=15, gap_tol=1e-12, registro=registro,
                )

                # Ambas as rotas concorrentes devem receber fluxo positivo
                self.assertGreater(fluxos[0], 600.0)
                self.assertGreater(fluxos[1], 0.0)
                self.assertGreater(fluxos[2], 0.0)
                self.assertGreater(fluxos[3], 0.0)
                self.assertEqual(fluxos[4], 0.0)

                for arco_idx in (0, 1, 2, 3):
                    fluxos_sl, submatriz, stats = selectlink.analisar(
                        graph, registro, [arco_idx], od_pairs=od,
                    )
                    soma_sub = sum(dem for _, _, dem in submatriz)
                    self.assertAlmostEqual(soma_sub, fluxos[arco_idx], delta=1e-6)
                    self.assertAlmostEqual(fluxos_sl[arco_idx], fluxos[arco_idx], delta=1e-6)
                    self.assertAlmostEqual(stats['demanda_total_sel'], fluxos[arco_idx], delta=1e-6)

                # Checagens estruturais: arco 0 (O→A) carrega (O, A) inteiro + fração de (O, D)
                fluxos_sl0, sub0, _ = selectlink.analisar(graph, registro, [0], od_pairs=od)
                mapa0 = {(o, d): dem for o, d, dem in sub0}
                self.assertEqual(set(mapa0.keys()), {(nos['O'], nos['A']), (nos['O'], nos['D'])})
                self.assertAlmostEqual(mapa0[(nos['O'], nos['A'])], 600.0, delta=1e-6)
                self.assertAlmostEqual(mapa0[(nos['O'], nos['D'])], fluxos[1], delta=1e-6)
                self.assertAlmostEqual(fluxos_sl0[1], fluxos[1], delta=1e-6)
                self.assertEqual(fluxos_sl0[2], 0.0)
                self.assertEqual(fluxos_sl0[3], 0.0)

                # Arco 1 (A→D) carrega somente a fração de (O, D) na rota 1 (não (O, A))
                fluxos_sl1, sub1, _ = selectlink.analisar(graph, registro, [1], od_pairs=od)
                mapa1 = {(o, d): dem for o, d, dem in sub1}
                self.assertEqual(set(mapa1.keys()), {(nos['O'], nos['D'])})
                self.assertAlmostEqual(fluxos_sl1[0], fluxos[1], delta=1e-6)
                self.assertAlmostEqual(fluxos_sl1[1], fluxos[1], delta=1e-6)
                self.assertEqual(fluxos_sl1[2], 0.0)

                # Arco 2 (O→B) carrega somente a fração de (O, D) na rota 2
                fluxos_sl2, sub2, _ = selectlink.analisar(graph, registro, [2], od_pairs=od)
                mapa2 = {(o, d): dem for o, d, dem in sub2}
                self.assertEqual(set(mapa2.keys()), {(nos['O'], nos['D'])})
                self.assertAlmostEqual(mapa2[(nos['O'], nos['D'])], fluxos[2], delta=1e-6)
                self.assertAlmostEqual(fluxos_sl2[3], fluxos[3], delta=1e-6)
                self.assertEqual(fluxos_sl2[0], 0.0)

    def test_dois_arcos_em_serie_nao_contam_em_dobro(self):
        """Selecionar dois arcos em série da mesma rota contabiliza cada viagem uma só vez."""
        for metodo in ('msa', 'fw', 'bfw'):
            with self.subTest(metodo=metodo):
                graph, od, nos = _rede_duas_rotas()
                registro = {}
                fluxos, _hist, _st = assign(
                    graph, od_pairs=od, method=metodo,
                    max_iter=15, gap_tol=1e-12, registro=registro,
                )

                # Série O→A (0) e A→D (1): (O, D) passa pelos dois, mas não dobra
                fluxos_sl01, sub01, _ = selectlink.analisar(
                    graph, registro, [0, 1], od_pairs=od,
                )
                mapa01 = {(o, d): dem for o, d, dem in sub01}
                self.assertAlmostEqual(mapa01[(nos['O'], nos['A'])], 600.0, delta=1e-6)
                self.assertAlmostEqual(mapa01[(nos['O'], nos['D'])], fluxos[1], delta=1e-6)
                self.assertAlmostEqual(
                    sum(dem for _, _, dem in sub01), fluxos[0], delta=1e-6,
                )
                self.assertAlmostEqual(fluxos_sl01[0], fluxos[0], delta=1e-6)
                self.assertAlmostEqual(fluxos_sl01[1], fluxos[1], delta=1e-6)

                # Série O→B (2) e B→D (3): resultado idêntico ao de selecionar só o arco 2
                fluxos_sl2, sub2, _ = selectlink.analisar(graph, registro, [2], od_pairs=od)
                fluxos_sl23, sub23, _ = selectlink.analisar(graph, registro, [2, 3], od_pairs=od)
                self.assertEqual(len(sub2), len(sub23))
                for (_, _, d2), (_, _, d23) in zip(sub2, sub23):
                    self.assertAlmostEqual(d2, d23, delta=1e-9)
                for f2, f23 in zip(fluxos_sl2, fluxos_sl23):
                    self.assertAlmostEqual(f2, f23, delta=1e-9)

                # Índice repetido [1, 1] também não dobra
                fluxos_sl1, sub1, _ = selectlink.analisar(graph, registro, [1], od_pairs=od)
                fluxos_sl11, sub11, _ = selectlink.analisar(graph, registro, [1, 1], od_pairs=od)
                self.assertEqual(sub1, sub11)
                self.assertEqual(fluxos_sl1, fluxos_sl11)

                # Corte paralelo [1, 3] (um arco de cada rota): soma total de (O, D) == 3000
                _f_cut, sub_cut, _ = selectlink.analisar(graph, registro, [1, 3], od_pairs=od)
                self.assertAlmostEqual(sum(dem for _, _, dem in sub_cut), 3000.0, delta=1e-6)

    def test_arco_sem_uso_devolve_submatriz_vazia(self):
        """Arco com fluxo zero produz submatriz vazia e fluxos_sl zerados."""
        graph, od, _nos = _rede_duas_rotas()
        registro = {}
        fluxos, _hist, _st = assign(
            graph, od_pairs=od, method='bfw', max_iter=12, gap_tol=1e-12, registro=registro,
        )
        self.assertEqual(fluxos[4], 0.0)

        fluxos_sl, submatriz, stats = selectlink.analisar(
            graph, registro, [4], od_pairs=od,
        )
        self.assertEqual(submatriz, [])
        self.assertEqual(fluxos_sl, [0.0] * len(graph.arcs))
        self.assertEqual(stats['pares'], 0)
        self.assertEqual(stats['demanda_total_sel'], 0.0)

    def test_aon_par_inteiro_numa_rota(self):
        """Sob AoN, cada par vai integralmente na rota de menor tempo livre."""
        graph, od, nos = _rede_duas_rotas()
        registro = {}
        fluxos, _hist, _st = assign(graph, od_pairs=od, method='aon', registro=registro)

        # Rota O→A→D (22 min) < O→B→D (29 min): todo (O, D) = 3000 vai pela rota 1
        fluxos_sl1, sub1, _ = selectlink.analisar(graph, registro, [1], od_pairs=od)
        self.assertEqual(sub1, [(nos['O'], nos['D'], 3000.0)])
        self.assertAlmostEqual(fluxos_sl1[0], 3000.0, delta=1e-6)
        self.assertAlmostEqual(fluxos_sl1[1], 3000.0, delta=1e-6)
        self.assertEqual(fluxos_sl1[2], 0.0)

        # Arco 0 (O→A) leva os dois pares inteiros (600 + 3000 = 3600)
        fluxos_sl0, sub0, _ = selectlink.analisar(graph, registro, [0], od_pairs=od)
        self.assertAlmostEqual(sum(d for _, _, d in sub0), fluxos[0], delta=1e-6)
        self.assertAlmostEqual(fluxos_sl0[0], 3600.0, delta=1e-6)

        # Rota O→B→D não é usada sob AoN → submatriz vazia
        fluxos_sl2, sub2, _ = selectlink.analisar(graph, registro, [2], od_pairs=od)
        self.assertEqual(sub2, [])
        self.assertEqual(fluxos_sl2, [0.0] * len(graph.arcs))

    def test_zone_node_preserva_ids_e_custos_originais(self):
        """Com zone_node, submatriz preserva os IDs das zonas e graph.costs não é mutado."""
        graph, _od, nos = _rede_duas_rotas()
        zone_node = {'Z_O': nos['O'], 'Z_A': nos['A'], 'Z_D': nos['D']}
        od_zonas = [('Z_O', 'Z_D', 3000.0), ('Z_O', 'Z_A', 600.0)]
        registro = {}
        fluxos, _hist, _st = assign(
            graph, od_pairs=od_zonas, zone_node=zone_node,
            method='fw', max_iter=10, gap_tol=1e-12, registro=registro,
        )

        graph.reset_costs()
        custos_antes = list(graph.costs)
        chamadas_prog = []
        fluxos_sl, submatriz, stats = selectlink.analisar(
            graph, registro, [0], od_pairs=od_zonas, zone_node=zone_node,
            progress=lambda k, tot: chamadas_prog.append((k, tot)),
        )
        self.assertEqual(graph.costs, custos_antes)
        self.assertEqual(len(chamadas_prog), len(registro['custos']))
        self.assertEqual({(o, d) for o, d, _ in submatriz}, {('Z_O', 'Z_A'), ('Z_O', 'Z_D')})
        self.assertAlmostEqual(sum(d for _, _, d in submatriz), fluxos[0], delta=1e-6)
        self.assertAlmostEqual(fluxos_sl[0], fluxos[0], delta=1e-6)
        self.assertEqual(stats['arcos_sel'], [0])

    def test_saida_pelo_gap_pula_iteracao_peso_zero(self):
        """Iteração de saída pelo gap (peso 0) não altera o resultado e é pulada."""
        graph, od, _nos = _rede_duas_rotas()
        registro = {}
        fluxos, _hist, _st = assign(
            graph, od_pairs=od, method='bfw', max_iter=40, gap_tol=0.05, registro=registro,
        )
        self.assertEqual(registro['pesos'][-1], 0.0)

        fluxos_sl, submatriz, stats = selectlink.analisar(
            graph, registro, [1], od_pairs=od,
        )
        self.assertAlmostEqual(sum(d for _, _, d in submatriz), fluxos[1], delta=1e-6)
        self.assertAlmostEqual(fluxos_sl[1], fluxos[1], delta=1e-6)
        self.assertLess(stats['iteracoes_ativas'], len(registro['pesos']))


class TestSelectLinkMulticlasse(unittest.TestCase):
    """Critérios de aceite em alocação multiclasse com UCPs distintos."""

    def _classes(self, nos):
        return [
            Classe(
                'Leves',
                [(nos['O'], nos['D'], 1500.0), (nos['O'], nos['A'], 400.0)],
                1.0,
                False,
            ),
            Classe(
                'Pesados',
                [(nos['O'], nos['D'], 600.0), (nos['O'], nos['A'], 100.0)],
                2.5,
                True,
            ),
        ]

    def test_multiclasse_ucp_diferentes(self):
        """Σ_c ucp_c·demanda_sel_c == fluxos_ucp[arco] e igualdade por classe."""
        for metodo in ('aon', 'msa', 'fw', 'cfw', 'bfw'):
            with self.subTest(metodo=metodo):
                graph, _od, nos = _rede_duas_rotas()
                classes = self._classes(nos)
                registro = {}
                fluxos_ucp, _hist, st_assign = assign_multiclasse(
                    graph, arcs=graph.arcs, classes=classes, method=metodo,
                    max_iter=15, gap_tol=1e-12, registro=registro,
                )

                arcos_testar = (0, 1) if metodo == 'aon' else (0, 1, 2, 3)
                if metodo != 'aon':
                    self.assertGreater(fluxos_ucp[1], 0.0)
                    self.assertGreater(fluxos_ucp[2], 0.0)

                for arco_idx in arcos_testar:
                    fluxos_sl, submatriz, stats = selectlink.analisar(
                        graph, registro, [arco_idx], classes=classes,
                    )

                    # Critério central: Σ_c ucp_c · demanda_sel_c == fluxos_ucp[arco]
                    soma_ucp_classes = 0.0
                    for c in classes:
                        dem_c = sum(d for _, _, d in stats['submatriz_classe'][c.nome])
                        self.assertAlmostEqual(
                            dem_c, st_assign['fluxos_classe'][c.nome][arco_idx], delta=1e-6,
                        )
                        self.assertAlmostEqual(
                            stats['fluxos_classe'][c.nome][arco_idx],
                            st_assign['fluxos_classe'][c.nome][arco_idx],
                            delta=1e-6,
                        )
                        soma_ucp_classes += c.ucp * dem_c

                    self.assertAlmostEqual(soma_ucp_classes, fluxos_ucp[arco_idx], delta=1e-6)
                    self.assertAlmostEqual(
                        sum(d for _, _, d in submatriz), fluxos_ucp[arco_idx], delta=1e-6,
                    )
                    self.assertAlmostEqual(fluxos_sl[arco_idx], fluxos_ucp[arco_idx], delta=1e-6)

                # Arco sem uso em multiclasse → submatriz e submatrizes por classe vazias
                fluxos_sl_idle, sub_idle, st_idle = selectlink.analisar(
                    graph, registro, [4], classes=classes,
                )
                self.assertEqual(sub_idle, [])
                self.assertEqual(fluxos_sl_idle, [0.0] * len(graph.arcs))
                for c in classes:
                    self.assertEqual(st_idle['submatriz_classe'][c.nome], [])

    def test_multiclasse_arcos_em_serie_nao_dobram(self):
        """Dois arcos em série em multiclasse não contam nenhuma classe em dobro."""
        graph, _od, nos = _rede_duas_rotas()
        classes = self._classes(nos)
        registro = {}
        fluxos_ucp, _hist, _st = assign_multiclasse(
            graph, arcs=graph.arcs, classes=classes, method='bfw',
            max_iter=15, gap_tol=1e-12, registro=registro,
        )
        fluxos_sl, submatriz, stats = selectlink.analisar(
            graph, registro, [0, 1], classes=classes,
        )
        self.assertAlmostEqual(sum(d for _, _, d in submatriz), fluxos_ucp[0], delta=1e-6)
        self.assertAlmostEqual(fluxos_sl[0], fluxos_ucp[0], delta=1e-6)
        self.assertAlmostEqual(fluxos_sl[1], fluxos_ucp[1], delta=1e-6)
        soma_ucp = sum(
            c.ucp * sum(d for _, _, d in stats['submatriz_classe'][c.nome])
            for c in classes
        )
        self.assertAlmostEqual(soma_ucp, fluxos_ucp[0], delta=1e-6)


def _rede_duas_subzonas():
    """Rede da decisão 6: zona O com 2 sub-zonas de conector em rotas distintas até D.

    A demanda de O se divide meio a meio entre as sub-zonas
    (network.expandir_od_conectores); cada rota tem um arco exclusivo
    (0 para subO0, 2 para subO1) e ambas compartilham o arco 4 de chegada.

    Índices dos arcos:
      0: subO0→A (t0=10)   1: A→D (t0=12)   — rota da sub-zona 0
      2: subO1→B (t0=15)   3: B→D (t0=14)   — rota da sub-zona 1
      4: D→subD (t0=0,6, conector de chegada, comum às duas)
    """
    subO0 = (CONNECTOR_LINK_ID, 'O', 0)
    subO1 = (CONNECTOR_LINK_ID, 'O', 1)
    subD = (CONNECTOR_LINK_ID, 'D', 0)
    nA = (5.0, 5.0)
    nB = (5.0, -5.0)
    nD = (10.0, 0.0)

    def arco(i, u, v, t0, cap, scope="rodoviario"):
        return Arc("a%d" % i, "L%d" % i, u, v, 1000.0, t0, cap, scope, {}, {}, [u, v])

    arcs = [
        arco(0, subO0, nA, 10.0, 1000.0),
        arco(1, nA, nD, 12.0, 1200.0),
        arco(2, subO1, nB, 15.0, 1500.0),
        arco(3, nB, nD, 14.0, 1100.0),
        arco(4, nD, subD, 0.6, 999999.0, CONNECTOR_LINK_ID),
    ]
    conectores = {'O': [subO0, subO1], 'D': [subD]}
    return build_graph(arcs), arcs, conectores


class TestSelectLinkConectoresPorZona(unittest.TestCase):
    """Select-link com demanda expandida nas sub-zonas de conector (decisão 6)."""

    def _preparar(self):
        """Expande (O, D, 3000) nas sub-zonas, roda AoN e devolve o registro."""
        graph, arcs, conectores = _rede_duas_subzonas()
        od = network.expandir_od_conectores(
            [('O', 'D', 3000.0)], conectores)
        registro = {}
        fluxos, _hist, _st = assign(
            graph, od_pairs=od, method='aon', registro=registro,
        )
        return graph, arcs, conectores, od, fluxos, registro

    def test_k2_demanda_divide_meio_a_meio_e_total_conserva(self):
        """k=2: 3000 vira dois sub-pares de 1500 e o arco comum leva os 3000."""
        graph, _arcs, conectores, od, fluxos, _reg = self._preparar()
        subO0, subO1, subD = conectores['O'][0], conectores['O'][1], conectores['D'][0]

        self.assertEqual(
            od,
            [(subO0, subD, 1500.0), (subO1, subD, 1500.0)],
        )
        # cada rota exclusiva leva metade; o total (arco comum) se conserva
        self.assertAlmostEqual(fluxos[0], 1500.0, delta=1e-9)
        self.assertAlmostEqual(fluxos[1], 1500.0, delta=1e-9)
        self.assertAlmostEqual(fluxos[2], 1500.0, delta=1e-9)
        self.assertAlmostEqual(fluxos[3], 1500.0, delta=1e-9)
        self.assertAlmostEqual(fluxos[4], 3000.0, delta=1e-9)

    def test_k2_submatriz_reagregada_por_zona_soma(self):
        """k=2: submatriz volta por par de zonas (soma dos sub-pares que usam o arco)."""
        graph, _arcs, conectores, od, _fluxos, registro = self._preparar()
        subO0, _subO1, subD = conectores['O'][0], conectores['O'][1], conectores['D'][0]

        # Arco exclusivo da sub-zona 0: só o sub-par dela passa — reagregado, 1500
        fluxos_sl, submatriz, stats = selectlink.analisar(
            graph, registro, [0], od_pairs=od, conectores_por_zona=conectores,
        )
        self.assertEqual(submatriz, [('O', 'D', 1500.0)])
        self.assertAlmostEqual(fluxos_sl[0], 1500.0, delta=1e-6)
        self.assertEqual(stats['pares'], 1)
        self.assertAlmostEqual(stats['demanda_total_sel'], 1500.0, delta=1e-6)

        # Sem o mapa, o comportamento atual: rótulos de sub-zona
        _f_sm, sub_sm, _st_sm = selectlink.analisar(
            graph, registro, [0], od_pairs=od,
        )
        self.assertEqual(sub_sm, [(subO0, subD, 1500.0)])

        # Arco comum às duas sub-zonas: a soma reagrega os dois sub-pares (3000)
        fluxos_sl4, sub4, stats4 = selectlink.analisar(
            graph, registro, [4], od_pairs=od, conectores_por_zona=conectores,
        )
        self.assertEqual(sub4, [('O', 'D', 3000.0)])
        self.assertAlmostEqual(fluxos_sl4[4], 3000.0, delta=1e-6)
        self.assertAlmostEqual(stats4['demanda_total_sel'], 3000.0, delta=1e-6)

        # Arco exclusivo da sub-zona 1: também 1500 reagregado por zona
        fluxos_sl2, sub2, _st2 = selectlink.analisar(
            graph, registro, [2], od_pairs=od, conectores_por_zona=conectores,
        )
        self.assertEqual(sub2, [('O', 'D', 1500.0)])
        self.assertAlmostEqual(fluxos_sl2[2], 1500.0, delta=1e-6)

    def test_k2_multiclasse_submatriz_por_classe_reagregada(self):
        """k=2 multiclasse: submatriz total e por classe voltam reagregadas por zona."""
        graph, arcs, conectores, od, _fluxos, _reg = self._preparar()
        classes = [
            Classe('carros', od, 1.0, False),
            Classe('pesados', od, 2.0, True),
        ]
        registro = {}
        assign_multiclasse(
            graph, arcs=arcs, classes=classes, method='aon', registro=registro,
        )

        fluxos_sl, submatriz, stats = selectlink.analisar(
            graph, registro, [0], classes=classes, conectores_por_zona=conectores,
        )
        # submatriz total em UCP (1500 * 1 + 1500 * 2 = 4500); por classe, em veículos
        self.assertEqual(submatriz, [('O', 'D', 4500.0)])
        self.assertEqual(stats['submatriz_classe']['carros'], [('O', 'D', 1500.0)])
        self.assertEqual(stats['submatriz_classe']['pesados'], [('O', 'D', 1500.0)])
        self.assertAlmostEqual(fluxos_sl[0], 4500.0, delta=1e-6)


class TestSelectLinkValidacoes(unittest.TestCase):
    """Validações de entrada (arcos_sel vazio/fora da faixa, registro, demanda)."""

    def setUp(self):
        self.graph, self.od, self.nos = _rede_duas_rotas()
        self.registro = {}
        assign(self.graph, od_pairs=self.od, method='aon', registro=self.registro)

    def test_arcos_sel_vazio_ou_fora_da_faixa_levanta_value_error(self):
        n = len(self.graph.arcs)
        invalidos = [
            [],
            (),
            set(),
            None,
            [-1],
            [n],
            [n + 10],
            [0, n],
            [True],
            ['a0'],
            '0',
        ]
        for arcos_sel in invalidos:
            with self.subTest(arcos_sel=arcos_sel):
                with self.assertRaises(ValueError):
                    selectlink.analisar(
                        self.graph, self.registro, arcos_sel, od_pairs=self.od,
                    )

    def test_demanda_ausente_ou_ambigua_levanta_value_error(self):
        cl = [Classe('L', self.od, 1.0, False)]
        with self.assertRaises(ValueError):
            selectlink.analisar(self.graph, self.registro, [0])
        with self.assertRaises(ValueError):
            selectlink.analisar(self.graph, self.registro, [0], od_pairs=self.od, classes=cl)

    def test_registro_invalido_levanta_value_error(self):
        for reg in (
            None,
            {},
            {'custos': [], 'pesos': []},
            {'custos': [[1.0] * len(self.graph.arcs)], 'pesos': [1.0, 0.0]},
            {'custos': [[1.0, 2.0]], 'pesos': [1.0]},
            {'custos': [[1.0] * len(self.graph.arcs)], 'pesos': [float('nan')]},
        ):
            with self.subTest(registro=reg):
                with self.assertRaises(ValueError):
                    selectlink.analisar(self.graph, reg, [0], od_pairs=self.od)


if __name__ == '__main__':
    unittest.main()
