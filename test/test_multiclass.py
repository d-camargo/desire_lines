# coding=utf-8
"""Testes da alocação multiclasse em UCP (issue #4). Python puro, sem QGIS."""

import gc
import math
import unittest

from desire_lines.traffic import progresso
from desire_lines.traffic.assignment import aon_load, assign, bpr_time
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.multiclass import (
    PRESET_PNT,
    PRESET_PNT_K,
    Classe,
    aon_load_multi,
    aplicar_fator_k,
    assign_multiclasse,
    fator_conversao,
)
from desire_lines.traffic.network import Arc, build_network
from test.test_assignment import _rede_tres_rotas
from test.test_sioux_falls_ue import load_links_as_arcs, load_trips



def setUpModule():
    """Coleta o lixo cíclico de objetos Qt dos módulos anteriores aqui, num ponto seguro.

    Este módulo aloca muitas listas e desloca o disparo do coletor de lixo; sem
    isso, a coleta cai no meio de testes QGIS posteriores e destrói objetos Qt
    em ordem insegura (aborto intermitente com "corrupted size").
    """
    gc.collect()


def tearDownModule():
    gc.collect()


METODOS = ('aon', 'msa', 'fw', 'cfw', 'bfw')


def _sioux():
    arcs = load_links_as_arcs()
    return build_graph(arcs), arcs, load_trips()


class TestEquivalenciaClasseUnica(unittest.TestCase):
    """Uma classe com UCP = 1 reproduz `assignment.assign`."""

    def _comparar(self, graph_a, graph_b, arcs, pares, metodo, max_iter):
        ref, hist_ref, st_ref = assign(
            graph_a, arcs=arcs, od_pairs=pares, method=metodo, max_iter=max_iter, gap_tol=1e-9)
        got, hist, st = assign_multiclasse(
            graph_b, arcs=arcs, classes=[Classe('A', pares, 1.0, False)],
            method=metodo, max_iter=max_iter, gap_tol=1e-9)
        self.assertEqual(len(ref), len(got))
        for a, b in zip(ref, got):
            self.assertAlmostEqual(a, b, delta=1e-9)
        for a, b in zip(ref, st['fluxos_classe']['A']):
            self.assertAlmostEqual(a, b, delta=1e-9)
        self.assertEqual(len(hist_ref), len(hist))
        self.assertEqual(st['metodo'], metodo)
        self.assertEqual(st['classes'], [('A', 1.0, False)])

    def test_rede_pequena(self):
        for metodo in METODOS:
            with self.subTest(metodo=metodo):
                ga, pares = _rede_tres_rotas()
                gb, _ = _rede_tres_rotas()
                self._comparar(ga, gb, ga.arcs, pares, metodo, 12)

    def test_sioux_falls(self):
        # Sioux Falls tem t0 inteiros com empates de caminho mínimo; com
        # AON_MOTOR='scipy' em `assign` e `heapq` em `assign_multiclasse`,
        # os empates podem se resolver por arcos distintos na iteração 1.
        # Comparamos invariantes e custo total (t0 no AoN; TSTT nos métodos
        # iterativos, com iterações suficientes para convergir ao mesmo UE).
        iters_por_metodo = {'aon': 1, 'msa': 60, 'fw': 40, 'cfw': 30, 'bfw': 30}
        for metodo in METODOS:
            with self.subTest(metodo=metodo):
                ga, arcs, trips = _sioux()
                gb = build_graph(arcs)
                max_iter = iters_por_metodo[metodo]
                ref, hist_ref, st_ref = assign(
                    ga, arcs=arcs, od_pairs=trips, method=metodo,
                    max_iter=max_iter, gap_tol=1e-9)
                got, hist, st = assign_multiclasse(
                    gb, arcs=arcs, classes=[Classe('A', trips, 1.0, False)],
                    method=metodo, max_iter=max_iter, gap_tol=1e-9)
                self.assertEqual(len(ref), len(got))
                for a, b in zip(got, st['fluxos_classe']['A']):
                    self.assertAlmostEqual(a, b, delta=1e-9)
                self.assertEqual(len(hist_ref), len(hist))
                self.assertEqual(st['alocados'], st_ref['alocados'])
                self.assertEqual(st['metodo'], metodo)
                self.assertEqual(st['classes'], [('A', 1.0, False)])
                if metodo == 'aon':
                    c_ref = sum(f * arc.t0 for f, arc in zip(ref, arcs))
                    c_got = sum(f * arc.t0 for f, arc in zip(got, arcs))
                    self.assertAlmostEqual(c_ref, c_got, delta=1e-6)
                else:
                    tstt_ref = sum(
                        f * bpr_time(arc.t0, f, arc.capacity)
                        for f, arc in zip(ref, arcs))
                    tstt_got = sum(
                        f * bpr_time(arc.t0, f, arc.capacity)
                        for f, arc in zip(got, arcs))
                    self.assertLessEqual(
                        abs(tstt_ref - tstt_got) / tstt_ref, 0.01)


class TestDuasClasses(unittest.TestCase):
    """Duas classes (UCP 1 e 2) com a mesma matriz M."""

    def setUp(self):
        self.g, self.pares = _rede_tres_rotas()
        self.classes = [
            Classe('L', self.pares, 1.0, False),
            Classe('P', self.pares, 2.0, True),
        ]

    def test_total_igual_a_classe_unica_3m(self):
        pares3 = [(o, d, 3.0 * f) for o, d, f in self.pares]
        g2, _ = _rede_tres_rotas()
        ref, _h, _s = assign(g2, arcs=g2.arcs, od_pairs=pares3, method='bfw',
                             max_iter=300, gap_tol=1e-8)
        tot, _h, st = assign_multiclasse(self.g, arcs=self.g.arcs, classes=self.classes,
                                         method='bfw', max_iter=300, gap_tol=1e-8)
        for a, b in zip(ref, tot):
            self.assertAlmostEqual(a, b, delta=1e-6)
        self.assertLessEqual(st['gap'], 1e-8)

    def test_razao_e_conservacao(self):
        tot, _h, st = assign_multiclasse(self.g, arcs=self.g.arcs, classes=self.classes,
                                         method='bfw', max_iter=50, gap_tol=1e-8)
        xl = st['fluxos_classe']['L']
        xp = st['fluxos_classe']['P']
        for a, b, t in zip(xl, xp, tot):
            self.assertAlmostEqual(b, a, delta=1e-9)  # mesma matriz: x_P == x_L
            self.assertAlmostEqual(t, 3.0 * a, delta=1e-9)
        # conservação por nó
        (o, d, demanda), = self.pares
        for nome in ('L', 'P'):
            x = st['fluxos_classe'][nome]
            saldo = {}
            for arc, f in zip(self.g.arcs, x):
                saldo[arc.from_node] = saldo.get(arc.from_node, 0.0) + f
                saldo[arc.to_node] = saldo.get(arc.to_node, 0.0) - f
            for no, v in saldo.items():
                esperado = demanda if no == o else (-demanda if no == d else 0.0)
                self.assertAlmostEqual(v, esperado, delta=1e-6)

    def test_razao_com_demandas_diferentes(self):
        o, d, f = self.pares[0]
        classes = [Classe('L', [(o, d, f)], 1.0, False),
                   Classe('P', [(o, d, 0.25 * f)], 2.0, True)]
        _t, _h, st = assign_multiclasse(self.g, arcs=self.g.arcs, classes=classes,
                                        method='cfw', max_iter=30, gap_tol=1e-9)
        for a, b in zip(st['fluxos_classe']['L'], st['fluxos_classe']['P']):
            self.assertAlmostEqual(b, 0.25 * a, delta=1e-9)


class TestSiouxTresClasses(unittest.TestCase):
    def test_converge_e_fecha_demanda(self):
        g, arcs, trips = _sioux()
        fr = (0.7, 0.2, 0.1)
        ucps = (1.0, 2.0, 3.0)
        nomes = ('L', 'P_I', 'P_II')
        classes = [
            Classe(n, [(o, d, f * q) for o, d, f in trips], u, n != 'L')
            for n, q, u in zip(nomes, fr, ucps)
        ]
        tot, hist, st = assign_multiclasse(g, arcs=arcs, classes=classes, method='bfw',
                                           max_iter=300, gap_tol=1e-4)
        self.assertLessEqual(hist[-1]['gap'], 1e-4)
        self.assertEqual(st['allocated'], 3 * len(trips))
        # fecha: em cada nó, saldo (saída - chegada) == demanda emitida - recebida da classe
        for n, q in zip(nomes, fr):
            x = st['fluxos_classe'][n]
            saldo = {}
            for arc, f in zip(arcs, x):
                saldo[arc.from_node] = saldo.get(arc.from_node, 0.0) + f
                saldo[arc.to_node] = saldo.get(arc.to_node, 0.0) - f
            esperado = {}
            for o, d, f in trips:
                esperado[o] = esperado.get(o, 0.0) + q * f
                esperado[d] = esperado.get(d, 0.0) - q * f
            for no in saldo:
                self.assertAlmostEqual(saldo[no], esperado.get(no, 0.0), delta=1e-6 * 360600)
        total_ucp = [sum(u * st['fluxos_classe'][n][i] for u, n in zip(ucps, nomes))
                     for i in range(len(arcs))]
        for a_, b_ in zip(tot, total_ucp):
            self.assertAlmostEqual(a_, b_, delta=1e-6)


class TestAonMulti(unittest.TestCase):
    def test_contadores_por_classe(self):
        g, pares = _rede_tres_rotas()
        o, d, f = pares[0]
        classes = [
            Classe('A', [(o, d, f), (o, o, 5.0), (o, d, 0.0), ('x', d, 1.0)], 1.0, False),
            Classe('B', [(o, d, 2.0)], 2.0, True),
        ]
        fl, st = aon_load_multi(g, [a.t0 for a in g.arcs], classes)
        self.assertEqual(st['por_classe']['A'], {'allocated': 1, 'unreachable': 0, 'ignored': 3})
        self.assertEqual(st['por_classe']['B'], {'allocated': 1, 'unreachable': 0, 'ignored': 0})
        self.assertEqual(st['allocated'], 2)
        self.assertEqual(st['ignorados'], 3)

    def test_inalcancavel(self):
        a = Arc('a1', 'L1', (0, 0), (1, 0), 1, 1, 100, 'rodoviario', {}, {}, [])
        b = Arc('a2', 'L2', (5, 5), (6, 5), 1, 1, 100, 'rodoviario', {}, {}, [])
        g = build_graph([a, b])
        _f, st = aon_load_multi(g, None, [Classe('A', [((0, 0), (6, 5), 1.0)], 1.0, False)])
        self.assertEqual(st['unreachable'], 1)


class TestRegistroMulticlasse(unittest.TestCase):
    """`registro` (D2 da issue #6): por classe, fluxos = Σ pesos·AoN(custos, classe)."""

    def _classes(self, pares):
        o, d, f = pares[0]
        return [Classe('L', [(o, d, f)], 1.0, False),
                Classe('P', [(o, d, 0.4 * f)], 2.0, True)]

    def _confere(self, metodo):
        g, pares = _rede_tres_rotas()
        classes = self._classes(pares)
        registro = {}
        tot, hist, st = assign_multiclasse(g, arcs=g.arcs, classes=classes, method=metodo,
                                           max_iter=12, gap_tol=1e-12, registro=registro)
        pesos, custos = registro['pesos'], registro['custos']
        self.assertEqual(len(pesos), len(custos))
        self.assertAlmostEqual(sum(pesos), 1.0, delta=1e-9)
        for classe in classes:
            recomposto = [0.0] * len(g.arcs)
            for w, c in zip(pesos, custos):
                carga, _ = aon_load(g, custos=c, od_pairs=classe.od_pairs)
                for i, val in enumerate(carga):
                    recomposto[i] += w * val
            for f, r in zip(st['fluxos_classe'][classe.nome], recomposto):
                self.assertAlmostEqual(f, r, delta=1e-9 * max(abs(f), 1.0))

        # Sem registro, resultado idêntico
        g2, pares2 = _rede_tres_rotas()
        tot2, hist2, _ = assign_multiclasse(g2, arcs=g2.arcs, classes=self._classes(pares2),
                                            method=metodo, max_iter=12, gap_tol=1e-12)
        self.assertEqual(tot2, tot)
        self.assertEqual(hist2, hist)
        return registro

    def test_registro(self):
        for metodo in ('aon', 'msa', 'fw', 'cfw', 'bfw'):
            with self.subTest(metodo=metodo):
                registro = self._confere(metodo)
                if metodo == 'aon':
                    self.assertEqual(registro['pesos'], [1.0])
                else:
                    self.assertEqual(len(registro['pesos']), 12)


class TestValidacoes(unittest.TestCase):
    def test_fator_k(self):
        cl = [Classe('A', [(1, 2, 100.0)], 1.0, False), Classe('B', [(1, 2, 50.0)], 2.0, True)]
        novas = aplicar_fator_k(cl, 0.1)
        self.assertAlmostEqual(novas[0].od_pairs[0][2], 10.0)
        self.assertAlmostEqual(novas[1].od_pairs[0][2], 5.0)
        self.assertEqual(cl[0].od_pairs[0][2], 100.0)  # original intacto
        self.assertEqual(aplicar_fator_k(cl, 1.0)[0].od_pairs[0][2], 100.0)
        for ruim in (0, 0.0, -0.1, 1.01, None, 'x', float('nan')):
            with self.subTest(k=ruim):
                with self.assertRaises(ValueError):
                    aplicar_fator_k(cl, ruim)

    def test_classes_invalidas(self):
        g, pares = _rede_tres_rotas()
        for classes in ([], [Classe('A', pares, 0.0, False)], [Classe('A', pares, None, False)],
                        [Classe('A', pares, 1.0, False), Classe('A', pares, 1.0, False)]):
            with self.assertRaises(ValueError):
                assign_multiclasse(g, classes=classes, method='aon')
        with self.assertRaises(ValueError):
            assign_multiclasse(g, classes=[Classe('A', pares, 1.0, False)], method='xyz')

    def test_preset_pnt(self):
        self.assertEqual([p[0] for p in PRESET_PNT], ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II'])
        self.assertEqual(PRESET_PNT[0][1], 1.0)
        self.assertEqual(PRESET_PNT[1][1], 2.0)
        self.assertEqual(PRESET_PNT[2][1], 2.0)
        self.assertEqual(PRESET_PNT_K, 0.10)
        self.assertEqual([p[2] for p in PRESET_PNT], [False, True, True])


class TestFatorConversao(unittest.TestCase):
    """Conversão de entrada (fator K e divisão direcional D — issue #7)."""

    def test_ambos_none(self):
        self.assertIsNone(fator_conversao())
        self.assertIsNone(fator_conversao(None, None))

    def test_so_k(self):
        self.assertAlmostEqual(fator_conversao(k=0.10), 0.10)
        self.assertAlmostEqual(fator_conversao(0.08), 0.08)
        self.assertAlmostEqual(fator_conversao(k=1.0), 1.0)

    def test_so_d(self):
        self.assertAlmostEqual(fator_conversao(d=0.60), 0.60)
        self.assertAlmostEqual(fator_conversao(d=0.5), 0.5)
        self.assertAlmostEqual(fator_conversao(d=1.0), 1.0)

    def test_k_e_d(self):
        self.assertAlmostEqual(fator_conversao(k=0.10, d=0.60), 0.06)
        self.assertAlmostEqual(fator_conversao(0.10, 0.50), 0.05)
        self.assertAlmostEqual(fator_conversao(1.0, 1.0), 1.0)

    def test_k_invalido(self):
        for ruim in (0, 0.0, -0.1, 1.01, 'x', float('nan'), float('inf'), True, False):
            with self.subTest(k=ruim):
                with self.assertRaises(ValueError):
                    fator_conversao(k=ruim)
                with self.assertRaises(ValueError):
                    fator_conversao(k=ruim, d=0.60)

    def test_d_invalido(self):
        for ruim in (0, 0.0, -0.5, 0.49, 1.01, 'x', float('nan'), float('inf'), True, False):
            with self.subTest(d=ruim):
                with self.assertRaises(ValueError):
                    fator_conversao(d=ruim)
                with self.assertRaises(ValueError):
                    fator_conversao(k=0.10, d=ruim)

    def test_aceite_matriz_diaria_fator_k_igual_manual(self):
        """Critério de aceite (issue #7): matriz diária × K=0,10 == multiplicada à mão."""
        g_ref, pares_pico = _rede_tres_rotas()
        matriz_diaria = [(o, d, f * 10.0) for o, d, f in pares_pico]

        pares_k = aplicar_fator_k(
            [Classe('demanda', matriz_diaria, 1.0, False)], 0.10
        )[0].od_pairs
        pares_manual = [(o, d, f * 0.10) for o, d, f in matriz_diaria]

        g_k, _ = _rede_tres_rotas()
        vol_k, _, _ = assign(
            g_k, arcs=g_k.arcs, od_pairs=pares_k,
            method='bfw', max_iter=50, gap_tol=1e-9,
        )
        vol_manual, _, _ = assign(
            g_ref, arcs=g_ref.arcs, od_pairs=pares_manual,
            method='bfw', max_iter=50, gap_tol=1e-9,
        )

        self.assertEqual(len(vol_k), len(vol_manual))
        self.assertGreater(sum(vol_k), 0.0)
        for vk, vm in zip(vol_k, vol_manual):
            self.assertAlmostEqual(vk, vm, places=9)


class TestEquivalenciaCapacidadeDiariaVsK(unittest.TestCase):
    """Equivalência entre (capacidade horária + K=0,10) e (capacidade ×10, sem K)."""

    NO_A = (0.0, 0.0)
    NO_B = (10000.0, 0.0)
    NO_C = (5000.0, 3000.0)

    def _feicoes(self):
        return [
            {
                'id': 'L1',
                'geometry': [self.NO_A, self.NO_B],
                'attributes': {
                    'tempo_livre': 10.0,
                    'cap_h': 800.0,
                    'cap_d': 8000.0,
                    'mao_unica': True,
                    'funcao_atraso': 'bpr',
                },
            },
            {
                'id': 'L2',
                'geometry': [self.NO_A, self.NO_C],
                'attributes': {
                    'tempo_livre': 6.0,
                    'cap_h': 1000.0,
                    'cap_d': 10000.0,
                    'mao_unica': True,
                    'funcao_atraso': 'bpr',
                },
            },
            {
                'id': 'L3',
                'geometry': [self.NO_C, self.NO_B],
                'attributes': {
                    'tempo_livre': 6.0,
                    'cap_h': 1000.0,
                    'cap_d': 10000.0,
                    'mao_unica': True,
                    'funcao_atraso': 'bpr',
                },
            },
            {
                'id': 'L4',
                'geometry': [self.NO_A, self.NO_B],
                'attributes': {
                    'tempo_livre': 16.0,
                    'cap_h': 1500.0,
                    'cap_d': 15000.0,
                    'mao_unica': True,
                    'funcao_atraso': 'bpr',
                },
            },
        ]

    def _montar_redes(self, capacidade_em_ucp=False):
        feicoes = self._feicoes()
        arcs_a = build_network(
            feicoes,
            field_map={'capacidade': 'cap_h'},
            capacidade_em_ucp=capacidade_em_ucp,
        )
        arcs_b = build_network(
            feicoes,
            field_map={'capacidade': 'cap_d'},
            capacidade_em_ucp=capacidade_em_ucp,
            exigir_capacidade=True,
        )
        self.assertEqual(len(arcs_a), len(arcs_b))
        for aa, ab in zip(arcs_a, arcs_b):
            self.assertAlmostEqual(ab.capacity, 10.0 * aa.capacity, places=9)
        return build_graph(arcs_a), arcs_a, build_graph(arcs_b), arcs_b

    def _checar_equivalencia(self, fluxos_a, arcs_a, fluxos_b, arcs_b, metodo):
        self.assertEqual(len(fluxos_a), len(fluxos_b))
        self.assertGreater(sum(fluxos_a), 0.0)
        vcs_a = [f / arc.capacity for f, arc in zip(fluxos_a, arcs_a)]
        vcs_b = [f / arc.capacity for f, arc in zip(fluxos_b, arcs_b)]

        if metodo == 'bfw':
            # Garante congestionamento real e competição entre ao menos 2 rotas.
            self.assertGreater(max(vcs_a), 1.0)
            rotas_usadas = sum(
                1 for arc, f in zip(arcs_a, fluxos_a)
                if arc.from_node == self.NO_A and f > 0.0
            )
            self.assertGreaterEqual(rotas_usadas, 2)

        for i, (fa, fb, vca, vcb) in enumerate(zip(fluxos_a, fluxos_b, vcs_a, vcs_b)):
            self.assertTrue(
                math.isclose(fb, 10.0 * fa, rel_tol=1e-6, abs_tol=0.0),
                f"arco {i} ({metodo}): fluxo_B={fb!r} != 10*fluxo_A={10.0 * fa!r}",
            )
            self.assertTrue(
                math.isclose(vcb, vca, rel_tol=1e-6, abs_tol=0.0),
                f"arco {i} ({metodo}): vc_B={vcb!r} != vc_A={vca!r}",
            )

    def test_equivalencia_classe_unica(self):
        matriz_diaria = [(self.NO_A, self.NO_B, 30000.0)]
        pares_k = aplicar_fator_k(
            [Classe('demanda', matriz_diaria, 1.0, False)], 0.10
        )[0].od_pairs

        for metodo in ('aon', 'bfw'):
            with self.subTest(metodo=metodo):
                ga, arcs_a, gb, arcs_b = self._montar_redes(capacidade_em_ucp=False)
                fluxos_a, _, _ = assign(
                    ga, arcs=arcs_a, od_pairs=pares_k,
                    method=metodo, max_iter=100, gap_tol=1e-9,
                )
                fluxos_b, _, _ = assign(
                    gb, arcs=arcs_b, od_pairs=matriz_diaria,
                    method=metodo, max_iter=100, gap_tol=1e-9,
                )
                self._checar_equivalencia(fluxos_a, arcs_a, fluxos_b, arcs_b, metodo)

    def test_equivalencia_multiclasse_preset_pnt(self):
        demandas_diarias = {
            'Matriz_L': [(self.NO_A, self.NO_B, 15000.0)],
            'Matriz_P_I': [(self.NO_A, self.NO_B, 6000.0)],
            'Matriz_P_II': [(self.NO_A, self.NO_B, 3000.0)],
        }
        classes_diarias = [
            Classe(nome, demandas_diarias[nome], ucp, pesado)
            for nome, ucp, pesado in PRESET_PNT
        ]
        classes_k = aplicar_fator_k(classes_diarias, 0.10)

        for metodo in ('aon', 'bfw'):
            with self.subTest(metodo=metodo):
                ga, arcs_a, gb, arcs_b = self._montar_redes(capacidade_em_ucp=True)
                fluxos_a, _, stats_a = assign_multiclasse(
                    ga, arcs=arcs_a, classes=classes_k,
                    method=metodo, max_iter=100, gap_tol=1e-9,
                )
                fluxos_b, _, stats_b = assign_multiclasse(
                    gb, arcs=arcs_b, classes=classes_diarias,
                    method=metodo, max_iter=100, gap_tol=1e-9,
                )
                self._checar_equivalencia(fluxos_a, arcs_a, fluxos_b, arcs_b, metodo)
                for nome, _, _ in PRESET_PNT:
                    for i, (fa, fb) in enumerate(zip(
                        stats_a['fluxos_classe'][nome],
                        stats_b['fluxos_classe'][nome],
                    )):
                        self.assertTrue(
                            math.isclose(fb, 10.0 * fa, rel_tol=1e-6, abs_tol=0.0),
                            f"classe {nome} arco {i} ({metodo}): "
                            f"fluxo_B={fb!r} != 10*fluxo_A={10.0 * fa!r}",
                        )


class TestProgressoMulticlasse(unittest.TestCase):
    """Notificação de progresso com gap e cancelamento em `assign_multiclasse` (D3)."""

    def _montar(self):
        graph, pares = _rede_tres_rotas()
        classes = [
            Classe('L', pares, 1.0, False),
            Classe('P', [(o, d, 0.3 * f) for o, d, f in pares], 2.0, True),
        ]
        return graph, classes

    def test_progresso_aceita_gap_recebe_gap_do_historico(self):
        class GravadorGap:
            aceita_gap = True

            def __init__(self):
                self.chamadas = []

            def __call__(self, k, total, gap=None):
                self.chamadas.append((k, total, gap))

        for metodo in ('msa', 'fw', 'cfw', 'bfw'):
            with self.subTest(metodo=metodo):
                graph, classes = self._montar()
                gravador = GravadorGap()
                _, historico, _ = assign_multiclasse(
                    graph,
                    arcs=graph.arcs,
                    classes=classes,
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

        graph, classes = self._montar()
        eventos = []
        p = progresso.Progresso(
            etapa='Multiclasse',
            atualizar=lambda pct, txt: eventos.append((pct, txt)),
        )
        _, historico, _ = assign_multiclasse(
            graph,
            arcs=graph.arcs,
            classes=classes,
            method='bfw',
            max_iter=5,
            gap_tol=1e-12,
            progress=p,
        )
        self.assertEqual(len(eventos), len(historico))
        self.assertNotIn('gap', eventos[0][1])
        self.assertIn(f"{historico[1]['gap']:.2e}", eventos[1][1])

    def test_cancelado_na_segunda_iteracao_interrompe_assign_multiclasse(self):
        for metodo in ('msa', 'fw', 'cfw', 'bfw'):
            with self.subTest(metodo=metodo):
                graph, classes = self._montar()
                chamadas = []

                def on_progress(k, _total):
                    chamadas.append(k)
                    if k == 2:
                        raise progresso.Cancelado('cancelado na 2a iteracao')

                with self.assertRaises(progresso.Cancelado):
                    assign_multiclasse(
                        graph,
                        arcs=graph.arcs,
                        classes=classes,
                        method=metodo,
                        max_iter=10,
                        gap_tol=1e-12,
                        progress=on_progress,
                    )
                self.assertEqual(chamadas, [1, 2])


if __name__ == '__main__':
    unittest.main()
