# coding=utf-8
"""Testes unitários para o núcleo puro do modelo de demanda (demand.py — D2-D6)."""

import ast
import math
import unittest

from desire_lines.traffic import demand
from desire_lines.traffic.demand import (
    distribuir,
    furness,
    impedancia,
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


if __name__ == '__main__':
    unittest.main()
