# coding=utf-8
"""Testes unitários para o núcleo puro do modelo de demanda (demand.py — D2-D6)."""

import ast
import math
import unittest

from desire_lines.traffic import demand, skims
from desire_lines.traffic.assignment import assign
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.demand import (
    distribuir,
    calibrar,
    furness,
    impedancia,
    realimentar,
    tempo_medio,
)


def _custos_4z():
    """Custos simétricos de 4 zonas em linha (distintos o bastante para variar com beta)."""
    pos = {1: 0.0, 2: 0.1, 3: 0.3, 4: 0.7}
    return {(o, d): abs(pos[o] - pos[d]) for o in pos for d in pos if o != d}


def _custos_3x3():
    return {
        (1, 2): 0.2, (1, 3): 0.5,
        (2, 1): 0.2, (2, 3): 0.3,
        (3, 1): 0.5, (3, 2): 0.3,
    }


class TestSemQgis(unittest.TestCase):
    """Garante que demand.py é Python puro (D2)."""

    def test_demand_nao_importa_qgis_nem_pyqt(self):
        with open(demand.__file__, 'r', encoding='utf-8') as f:
            conteudo = f.read()
        self.assertNotIn('qgis', conteudo.lower())
        self.assertNotIn('pyqt', conteudo.lower())
        for node in ast.walk(ast.parse(conteudo)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(alias.name.startswith(('qgis', 'PyQt')))
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.assertFalse(node.module.startswith(('qgis', 'PyQt')))


class TestImpedancia(unittest.TestCase):
    """Valores das três funções de impedância (D3)."""

    def test_exponencial(self):
        self.assertAlmostEqual(impedancia(0.5, 'exponencial', 2.0), math.exp(-1.0))
        self.assertAlmostEqual(impedancia(0.0, 'exponencial', 2.0), 1.0)

    def test_potencia(self):
        self.assertAlmostEqual(impedancia(2.0, 'potencia', 2.0), 0.25)
        self.assertAlmostEqual(impedancia(0.5, 'potencia', 1.0), 2.0)

    def test_potencia_custo_nao_positivo_e_ignorado(self):
        self.assertEqual(impedancia(0.0, 'potencia', 2.0), 0.0)
        self.assertEqual(impedancia(-1.0, 'potencia', 2.0), 0.0)

    def test_gama_com_padrao_e_expoente_informado(self):
        self.assertAlmostEqual(impedancia(2.0, 'gama', 0.5), 2.0 ** -1.0 * math.exp(-1.0))
        self.assertAlmostEqual(
            impedancia(2.0, 'gama', 0.5, a=2.0), 2.0 ** -2.0 * math.exp(-1.0)
        )
        self.assertEqual(impedancia(0.0, 'gama', 0.5), 0.0)

    def test_funcao_invalida(self):
        with self.assertRaises(ValueError):
            impedancia(1.0, 'linear', 1.0)
        with self.assertRaises(ValueError):
            distribuir({1: 1}, {2: 1}, {(1, 2): 1.0}, 'linear', 1.0)


class TestFurness(unittest.TestCase):
    """Furness duplamente restrito (D4)."""

    def test_reproduz_margens_3x3(self):
        semente = {
            (1, 2): 1.0, (1, 3): 2.0,
            (2, 1): 3.0, (2, 3): 1.0,
            (3, 1): 2.0, (3, 2): 4.0,
        }
        prod = {1: 100.0, 2: 200.0, 3: 300.0}
        atr = {1: 250.0, 2: 150.0, 3: 200.0}
        matriz, info = furness(semente, prod, atr, tol=1e-9)

        self.assertTrue(info['convergiu'])
        self.assertLess(info['erro_margem'], 1e-9)
        self.assertFalse(info['atracoes_escaladas'])
        self.assertEqual(info['zonas_sem_par'], [])
        for z, v in prod.items():
            self.assertAlmostEqual(sum(t for (o, _d), t in matriz.items() if o == z), v, 4)
        for z, v in atr.items():
            self.assertAlmostEqual(sum(t for (_o, d), t in matriz.items() if d == z), v, 4)
        self.assertNotIn((1, 1), matriz)

    def test_atracoes_com_soma_diferente_sao_escaladas(self):
        semente = {(o, d): 1.0 for o in (1, 2, 3) for d in (1, 2, 3) if o != d}
        prod = {1: 100.0, 2: 100.0, 3: 100.0}
        atr = {1: 50.0, 2: 50.0, 3: 100.0}  # soma 200 != 300
        matriz, info = furness(semente, prod, atr, tol=1e-9)

        self.assertTrue(info['atracoes_escaladas'])
        self.assertTrue(info['convergiu'])
        self.assertAlmostEqual(sum(matriz.values()), 300.0, 4)
        self.assertAlmostEqual(
            sum(t for (_o, d), t in matriz.items() if d == 3), 150.0, 3
        )

    def test_zona_sem_par_e_relatada(self):
        semente = {(1, 2): 1.0, (2, 1): 1.0, (1, 3): 1.0, (2, 3): 1.0}
        prod = {1: 10.0, 2: 10.0, 3: 5.0}   # zona 3 não tem destino alcançável
        atr = {1: 5.0, 2: 10.0, 3: 5.0}
        matriz, info = furness(semente, prod, atr, tol=1e-9)

        self.assertIn(('origem', 3), info['zonas_sem_par'])
        self.assertTrue(all(o != 3 for (o, _d) in matriz))

    def test_zona_de_destino_sem_origem_e_relatada(self):
        semente = {(1, 2): 1.0, (2, 1): 1.0}
        matriz, info = furness(semente, {1: 10.0, 2: 10.0}, {1: 10.0, 2: 5.0, 3: 5.0})
        self.assertIn(('destino', 3), info['zonas_sem_par'])

    def test_max_iter_sem_convergir(self):
        semente = {(1, 2): 1.0, (1, 3): 5.0, (2, 1): 2.0, (2, 3): 1.0, (3, 1): 1.0, (3, 2): 7.0}
        _m, info = furness(
            semente, {1: 10.0, 2: 20.0, 3: 30.0}, {1: 35.0, 2: 15.0, 3: 10.0},
            max_iter=1, tol=1e-12,
        )
        self.assertFalse(info['convergiu'])
        self.assertEqual(info['iteracoes'], 1)


class TestDistribuir(unittest.TestCase):
    """Distribuição gravitacional (semente f(c) + Furness)."""

    def test_margens_e_monotonia_com_o_custo(self):
        prod = {1: 100.0, 2: 100.0, 3: 100.0}
        atr = {1: 100.0, 2: 100.0, 3: 100.0}
        matriz, info = distribuir(
            prod, atr, _custos_3x3(), 'exponencial', 3.0, tol=1e-10
        )
        self.assertTrue(info['convergiu'])
        self.assertAlmostEqual(sum(matriz.values()), 300.0, 4)
        # par mais barato recebe mais demanda
        self.assertGreater(matriz[(1, 2)], matriz[(1, 3)])

    def test_pares_sem_custo_ficam_com_zero(self):
        custos = {(1, 2): 0.2, (2, 1): 0.2, (1, 3): 0.4, (3, 1): 0.4}  # sem 2<->3
        matriz, _info = distribuir(
            {1: 10.0, 2: 10.0, 3: 10.0}, {1: 10.0, 2: 10.0, 3: 10.0},
            custos, 'potencia', 1.0,
        )
        self.assertEqual(matriz.get((2, 3), 0.0), 0.0)
        self.assertEqual(matriz.get((3, 2), 0.0), 0.0)
        self.assertEqual(matriz.get((1, 1), 0.0), 0.0)

    def test_beta_maior_reduz_tempo_medio(self):
        prod = {1: 100.0, 2: 100.0, 3: 100.0, 4: 100.0}
        custos = _custos_4z()
        tempos = []
        for beta in (0.5, 3.0, 10.0):
            m, _ = distribuir(prod, prod, custos, 'exponencial', beta, tol=1e-10)
            tempos.append(tempo_medio(m, custos))
        self.assertGreater(tempos[0], tempos[1])
        self.assertGreater(tempos[1], tempos[2])

    def test_gama_usa_expoente_a(self):
        prod = {1: 100.0, 2: 100.0, 3: 100.0}
        m1, _ = distribuir(prod, prod, _custos_3x3(), 'gama', 1.0, a=0.0, tol=1e-10)
        m2, _ = distribuir(prod, prod, _custos_3x3(), 'exponencial', 1.0, tol=1e-10)
        for par in m2:
            self.assertAlmostEqual(m1[par], m2[par], 4)


class TestTempoMedio(unittest.TestCase):
    def test_media_ponderada(self):
        matriz = {(1, 2): 30.0, (2, 1): 10.0}
        custos = {(1, 2): 0.2, (2, 1): 0.6}
        self.assertAlmostEqual(tempo_medio(matriz, custos), (30 * 0.2 + 10 * 0.6) / 40)

    def test_ignora_pares_sem_custo_e_matriz_vazia(self):
        self.assertAlmostEqual(
            tempo_medio({(1, 2): 10.0, (1, 3): 99.0}, {(1, 2): 0.5}), 0.5
        )
        self.assertEqual(tempo_medio({}, {}), 0.0)


class TestCalibrar(unittest.TestCase):
    """Calibração de beta pelo tempo médio (D5)."""

    def setUp(self):
        self.custos = _custos_4z()
        self.prod = {1: 120.0, 2: 80.0, 3: 150.0, 4: 50.0}
        self.atr = {1: 90.0, 2: 110.0, 3: 60.0, 4: 140.0}

    def _recupera(self, funcao, beta_real, a=1.0):
        obs, _ = distribuir(
            self.prod, self.atr, self.custos, funcao, beta_real, a, tol=1e-12
        )
        res = calibrar(obs, self.custos, funcao, a=a, tol=1e-9, max_iter=200)
        return obs, res

    def test_recupera_beta_exponencial(self):
        obs, res = self._recupera('exponencial', 3.0)
        self.assertTrue(res['convergiu'])
        self.assertAlmostEqual(res['beta'], 3.0, delta=0.02)
        self.assertAlmostEqual(
            res['tempo_medio_mod'], res['tempo_medio_obs'],
            delta=1e-6 * res['tempo_medio_obs'] + 1e-9,
        )
        self.assertAlmostEqual(res['tempo_medio_obs'], tempo_medio(obs, self.custos))

    def test_recupera_beta_potencia(self):
        _obs, res = self._recupera('potencia', 1.5)
        self.assertTrue(res['convergiu'])
        self.assertAlmostEqual(res['beta'], 1.5, delta=0.02)

    def test_recupera_beta_gama(self):
        _obs, res = self._recupera('gama', 2.0, a=0.5)
        self.assertTrue(res['convergiu'])
        self.assertAlmostEqual(res['beta'], 2.0, delta=0.05)

    def test_chaves_do_retorno(self):
        _obs, res = self._recupera('exponencial', 3.0)
        self.assertEqual(
            sorted(res),
            ['beta', 'convergiu', 'iteracoes', 'tempo_medio_mod', 'tempo_medio_obs'],
        )

    def test_tempo_acima_do_alcance_levanta_value_error(self):
        """Tempo observado maior que o do modelo sem fricção (beta -> 0) não é alcançável."""
        # margens uniformes (100 cada); observada só liga zonas distantes
        obs = {(1, 4): 100.0, (4, 1): 100.0, (2, 3): 100.0, (3, 2): 100.0}
        # tempo observado 0.45 h; sem fricção o modelo dá ~0.383 h
        with self.assertRaises(ValueError) as ctx:
            calibrar(obs, self.custos, 'exponencial')
        self.assertIn('fora do alcance', str(ctx.exception))

    def test_tempo_medio_modelado_proximo_do_observado_numa_matriz_arbitraria(self):
        obs = {(1, 2): 40.0, (2, 1): 40.0, (3, 4): 30.0, (4, 3): 30.0,
               (1, 3): 20.0, (3, 1): 20.0, (2, 4): 10.0, (4, 2): 10.0}
        res = calibrar(obs, self.custos, 'exponencial', tol=1e-6)
        self.assertTrue(res['convergiu'])
        self.assertLess(
            abs(res['tempo_medio_mod'] - res['tempo_medio_obs'])
            / res['tempo_medio_obs'], 1e-6,
        )
        self.assertGreater(res['beta'], 0)

    def test_matriz_sem_demanda_levanta_value_error(self):
        with self.assertRaises(ValueError):
            calibrar({}, self.custos, 'exponencial')

    def test_funcao_invalida(self):
        with self.assertRaises(ValueError):
            calibrar({(1, 2): 1.0}, self.custos, 'linear')


class TestRealimentar(unittest.TestCase):
    """Laço de realimentação por MSA (D6)."""

    def setUp(self):
        self.custos = _custos_4z()
        self.prod = {1: 120.0, 2: 80.0, 3: 150.0, 4: 50.0}
        self.atr = {1: 90.0, 2: 110.0, 3: 60.0, 4: 140.0}

    def test_custo_fixo_converge_cedo_para_a_matriz_de_distribuir(self):
        chamadas = []

        def alocar(matriz):
            chamadas.append(dict(matriz))
            return self.custos

        matriz, historico, info = realimentar(
            self.prod, self.atr, 'exponencial', 3.0, alocar, self.custos,
            tol=1e-6,
        )
        esperada, _ = distribuir(self.prod, self.atr, self.custos, 'exponencial', 3.0)

        self.assertTrue(info['convergiu'])
        self.assertLessEqual(info['iteracoes'], 2)
        self.assertEqual(len(historico), info['iteracoes'])
        self.assertLess(info['diferenca_final'], 1e-6)
        for par, v in esperada.items():
            self.assertAlmostEqual(matriz[par], v, 6)
        self.assertEqual(sorted(info), ['convergiu', 'diferenca_final', 'furness', 'iteracoes'])

    def test_custo_crescente_no_volume_diferenca_cai_e_converge(self):
        """BPR de brinquedo: custo do par sobe com a demanda total do par."""
        base = self.custos

        def alocar(matriz):
            return {
                par: c * (1.0 + 0.15 * (matriz.get(par, 0.0) / 50.0) ** 2)
                for par, c in base.items()
            }

        matriz, historico, info = realimentar(
            self.prod, self.atr, 'exponencial', 3.0, alocar, base,
            max_iter=60, tol=0.005,
        )
        self.assertTrue(info['convergiu'])
        difs = [h['diferenca'] for h in historico]
        self.assertLess(difs[-1], difs[1])
        self.assertLess(difs[-1], 0.005)
        self.assertAlmostEqual(sum(matriz.values()), sum(self.prod.values()), 3)

    def test_max_iter_atingido_nao_converge(self):
        base = self.custos

        def alocar(matriz):
            return {
                par: c * (1.0 + 0.5 * (matriz.get(par, 0.0) / 20.0) ** 2)
                for par, c in base.items()
            }

        _m, historico, info = realimentar(
            self.prod, self.atr, 'exponencial', 3.0, alocar, base,
            max_iter=3, tol=1e-12,
        )
        self.assertFalse(info['convergiu'])
        self.assertEqual(info['iteracoes'], 3)
        self.assertEqual(len(historico), 3)

    def test_callback_nao_e_chamado_apos_a_ultima_iteracao(self):
        chamadas = []

        def alocar(matriz):
            chamadas.append(1)
            return self.custos

        realimentar(
            self.prod, self.atr, 'exponencial', 3.0, alocar, self.custos,
            max_iter=1, tol=1e-12,
        )
        self.assertEqual(chamadas, [])


class TestRealimentarComAlocacaoReal(unittest.TestCase):
    """Integração com assignment.assign + skims.calcular_skims reais (rede pequena)."""

    def test_laco_na_rede_pequena(self):
        from test.test_skims import _build_small_network

        graph, arcs, zone_node = _build_small_network()
        producoes = {'A': 900.0, 'B': 300.0, 'C': 800.0}
        atracoes = {'A': 700.0, 'B': 400.0, 'C': 900.0}

        def alocar_e_skim(matriz):
            od = [(o, d, v) for (o, d), v in matriz.items()]
            fluxos, _hist, _stats = assign(
                graph, arcs=arcs, od_pairs=od, method='msa',
                zone_node=zone_node, max_iter=20, gap_tol=1e-3,
            )
            custos_arcos = skims.custos_equilibrio(arcs, fluxos, 'msa')
            linhas, _resumo = skims.calcular_skims(graph, custos_arcos, zone_node)
            return {
                (o, d): th for o, d, th, _tl, _dk, alc in linhas
                if alc and th is not None
            }

        semente = {(o, d): 1.0 for o in producoes for d in atracoes if o != d}
        obs, _ = furness(semente, producoes, atracoes, tol=1e-9)
        custos0 = alocar_e_skim(obs)
        cal = calibrar(obs, custos0, 'exponencial')
        self.assertTrue(cal['convergiu'])

        matriz, historico, info = realimentar(
            producoes, atracoes, 'exponencial', cal['beta'], alocar_e_skim,
            custos0, max_iter=15, tol=0.02,
        )
        self.assertTrue(info['convergiu'])
        self.assertLess(info['diferenca_final'], 0.02)
        self.assertAlmostEqual(sum(matriz.values()), sum(producoes.values()), 2)
        for z, v in producoes.items():
            self.assertAlmostEqual(
                sum(t for (o, _d), t in matriz.items() if o == z), v, delta=0.01 * v
            )
        self.assertTrue(all(o != d for (o, d) in matriz))


if __name__ == '__main__':
    unittest.main()
