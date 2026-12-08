# coding=utf-8
"""Funções puras de scripts/calibra_rm_geh.py (casamento direcional, fator global, leitura)."""
import importlib.util
import math
import os
import tempfile
import unittest

_CAMINHO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'scripts', 'calibra_rm_geh.py')
_spec = importlib.util.spec_from_file_location('calibra_rm_geh', _CAMINHO)
cal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cal)

CENTRO = (0.0, 0.0)


class SentidoTest(unittest.TestCase):
    def test_afasta_e_aproxima(self):
        # arco 0 vai de 100 a 200 do centro (afasta); arco 1 volta (aproxima)
        ext = [((100.0, 0.0), (200.0, 0.0)), ((200.0, 0.0), (100.0, 0.0))]
        self.assertEqual(cal.indices_no_sentido(ext, CENTRO, 'afasta'), [0])
        self.assertEqual(cal.indices_no_sentido(ext, CENTRO, 'aproxima'), [1])

    def test_distancia_igual_nao_entra(self):
        ext = [((100.0, 0.0), (0.0, 100.0))]
        self.assertEqual(cal.indices_no_sentido(ext, CENTRO, 'afasta'), [])
        self.assertEqual(cal.indices_no_sentido(ext, CENTRO, 'aproxima'), [])

    def test_modo_invalido(self):
        with self.assertRaises(ValueError):
            cal.indices_no_sentido([], CENTRO, 'norte')

    def test_escolhe_arcos_mesmo_link(self):
        # mesmo link (fw=10, bw=11) a 5 m; outro link (12) a 30 m, também afasta, mais longe
        cands = [(5.0, 'L1', 10), (5.0, 'L1', 11), (30.0, 'L2', 12)]
        ext = {10: ((100.0, 0.0), (200.0, 0.0)), 11: ((200.0, 0.0), (100.0, 0.0)),
               12: ((100.0, 0.0), (200.0, 0.0))}
        self.assertEqual(cal.escolhe_arcos_direcionais(cands, ext, CENTRO, 'afasta'), [10])
        self.assertEqual(cal.escolhe_arcos_direcionais(cands, ext, CENTRO, 'aproxima'), [11])

    def test_pista_dupla_links_paralelos_mao_unica(self):
        # link A (arco 1) a 5 m, só aproxima; link B (arco 2) a 15 m, só afasta.
        cands = [(5.0, 'A', 1), (15.0, 'B', 2)]
        ext = {1: ((200.0, 0.0), (100.0, 0.0)), 2: ((100.0, 15.0), (200.0, 15.0))}
        self.assertEqual(cal.escolhe_arcos_direcionais(cands, ext, CENTRO, 'afasta'), [2])
        self.assertEqual(cal.escolhe_arcos_direcionais(cands, ext, CENTRO, 'aproxima'), [1])

    def test_empate_do_mesmo_link_soma(self):
        cands = [(5.0, 'A', 1), (5.5, 'A', 2), (9.0, 'B', 3)]
        ext = {i: ((100.0, 0.0), (200.0, 0.0)) for i in (1, 2, 3)}
        self.assertEqual(cal.escolhe_arcos_direcionais(cands, ext, CENTRO, 'afasta'), [1, 2])

    def test_nenhum_no_sentido_devolve_vazio(self):
        cands = [(5.0, 'L1', 10)]
        ext = {10: ((100.0, 0.0), (200.0, 0.0))}
        self.assertEqual(cal.escolhe_arcos_direcionais(cands, ext, CENTRO, 'aproxima'), [])
        self.assertEqual(cal.escolhe_arcos_direcionais([], ext, CENTRO, 'afasta'), [])


class NumericoTest(unittest.TestCase):
    def test_fator_global_minimos_quadrados(self):
        # c = 2 m exato => k = 2
        self.assertAlmostEqual(cal.fator_global([(10.0, 20.0), (30.0, 60.0)]), 2.0)
        # Σmc/Σm² = (1*2 + 2*5)/(1+4) = 2.4
        self.assertAlmostEqual(cal.fator_global([(1.0, 2.0), (2.0, 5.0)]), 2.4)

    def test_fator_global_invalido(self):
        with self.assertRaises(ValueError):
            cal.fator_global([(0.0, 5.0)])
        with self.assertRaises(ValueError):
            cal.fator_global([(1.0, 0.0)])

    def test_distancia_ponto_polilinha(self):
        linha = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)]
        self.assertAlmostEqual(cal.distancia_ponto_polilinha((5.0, 3.0), linha), 3.0)
        self.assertAlmostEqual(cal.distancia_ponto_polilinha((13.0, 14.0), linha), 5.0)
        self.assertTrue(math.isinf(cal.distancia_ponto_polilinha((0.0, 0.0), [])))

    def test_linhas_resumo_soma_dos_dois_sentidos(self):
        # posto de soma: candidatos (dist, link, índice) -> fluxo fw + bw do mesmo link
        ca = [(2.0, 'L1', 0), (2.0, 'L1', 1), (40.0, 'L2', 2)]
        postos = [{'posto': 'a', 'contado': 100.0,
                   'modelado_fn': lambda v: cal.calibration.volume_no_posto(
                       [(d, l, v[i]) for d, l, i in ca])}]
        linhas = cal.linhas_resumo(postos, [30.0, 50.0, 900.0])
        self.assertEqual(linhas[0]['modelado'], 80.0)
        self.assertAlmostEqual(linhas[0]['geh'], cal.calibration.geh(80.0, 100.0))
        escalado = cal.linhas_resumo(postos, [30.0, 50.0, 900.0], fator=1.25)
        self.assertEqual(escalado[0]['modelado'], 100.0)
        self.assertEqual(escalado[0]['faixa'], 'A')


class LeituraTest(unittest.TestCase):
    def test_parse_zonas(self):
        self.assertEqual(cal.parse_zonas('/x/z.gpkg|pontos_ue'), ('/x/z.gpkg', 'pontos_ue'))
        self.assertEqual(cal.parse_zonas('/x/z.gpkg'), ('/x/z.gpkg', 'pontos_ue'))

    def test_le_contagens_e_od(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, 'c.csv')
            with open(c, 'w', encoding='utf-8') as fh:
                fh.write('posto,x,y,volume,sentido\nA,-43.9,-19.9,120,afasta\nB,-43.8,-19.8,50,\n')
            r = cal.le_contagens(c)
            self.assertEqual([x['sentido'] for x in r], ['afasta', ''])
            self.assertEqual(r[0]['volume'], 120.0)
            o = os.path.join(d, 'o.csv')
            with open(o, 'w', encoding='utf-8') as fh:
                fh.write('origem,destino,autos\n1,2,0.17\n3,4,2.15\n')
            self.assertEqual(cal.le_od(o), [(1, 2, 0.17), (3, 4, 2.15)])


if __name__ == '__main__':
    unittest.main()
