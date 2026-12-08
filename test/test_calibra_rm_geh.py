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


class ViaTest(unittest.TestCase):
    # arco 1: service a 3 m (sem nome); arco 2: avenida a 25 m; arco 3: rua residencial a 10 m
    CANDS = [(3.0, 'S', 1), (25.0, 'A', 2), (10.0, 'R', 3)]
    INFO = {1: ('', 'service'), 2: ('avenida amazonas', 'primary'), 3: ('rua x', 'residential')}

    def test_nome_vence_distancia(self):
        f, crit = cal.prefere_via(self.CANDS, self.INFO, 'avenida amazonas')
        self.assertEqual((crit, [c[2] for c in f]), ('nome', [2]))

    def test_sem_nome_casando_vale_a_classe_mais_alta(self):
        f, crit = cal.prefere_via(self.CANDS, self.INFO, 'zzz')
        self.assertEqual((crit, [c[2] for c in f]), ('classe', [2]))

    def test_sem_coluna_via_cai_em_classe_e_distancia(self):
        f, crit = cal.prefere_via(self.CANDS, self.INFO, '')
        self.assertEqual((crit, [c[2] for c in f]), ('classe', [2]))
        # mesma classe: fica tudo e a distância decide
        info = {1: ('', 'residential'), 2: ('', 'residential'), 3: ('', 'residential')}
        f, crit = cal.prefere_via(self.CANDS, info, '')
        self.assertEqual((crit, len(f)), ('distancia', 3))
        self.assertEqual(cal.calibration.selecionar_no_posto(f), [0])

    def test_link_abaixo_da_classe_base(self):
        self.assertLess(cal.rank_classe('trunk_link'), cal.rank_classe('trunk'))
        self.assertGreater(cal.rank_classe('trunk_link'), cal.rank_classe('primary'))

    def test_posto_na_via_de_servico_vai_para_a_avenida(self):
        # os três arcos andam no sentido 'afasta'; a via de serviço (mais perto) não vence
        ext = {i: ((100.0, 0.0), (200.0, 0.0)) for i in (1, 2, 3)}
        ids, crit, _ = cal.escolhe_arcos_posto(self.CANDS, ext, CENTRO, 'afasta',
                                               info=self.INFO, via='avenida amazonas')
        self.assertEqual((ids, crit), ([2], 'nome'))
        ids, crit, _ = cal.escolhe_arcos_posto(self.CANDS, ext, CENTRO, 'afasta',
                                               info=self.INFO, via='')
        self.assertEqual((ids, crit), ([2], 'classe'))

    def test_via_so_entre_arcos_no_sentido_certo(self):
        # avenida (arco 2) só aproxima; o pedido é afasta -> o nome não ressuscita o arco errado
        ext = {1: ((100.0, 0.0), (200.0, 0.0)), 2: ((200.0, 0.0), (100.0, 0.0)),
               3: ((100.0, 0.0), (200.0, 0.0))}
        ids, crit, _ = cal.escolhe_arcos_posto(self.CANDS, ext, CENTRO, 'afasta',
                                               info=self.INFO, via='avenida amazonas')
        self.assertEqual(ids, [3])  # sem nome casando: classe mais alta entre os que afastam
        self.assertEqual(crit, 'classe')

    def test_posto_de_soma_sem_sentido(self):
        ids, crit, _ = cal.escolhe_arcos_posto(self.CANDS, None, CENTRO, None,
                                               info=self.INFO, via='avenida amazonas')
        self.assertEqual((ids, crit), ([2], 'nome'))

    def test_le_contagens_via_opcional(self):
        with tempfile.TemporaryDirectory() as d:
            c = os.path.join(d, 'c.csv')
            with open(c, 'w', encoding='utf-8') as fh:
                fh.write('posto,x,y,volume,sentido,via\nA,-43.9,-19.9,1,afasta,avenida amazonas\n')
            self.assertEqual(cal.le_contagens(c)[0]['via'], 'avenida amazonas')
            with open(c, 'w', encoding='utf-8') as fh:
                fh.write('posto,x,y,volume\nA,-43.9,-19.9,1\n')
            r = cal.le_contagens(c)[0]
            self.assertEqual((r['via'], r['sentido']), ('', ''))


class NomeAproxESomaTest(unittest.TestCase):
    def test_grafia_diferente_casa_por_nome_aproximado(self):
        self.assertEqual(cal.nomes_casam('avenida tereza cristina', 'avenida teresa cristina'),
                         'nome_aprox')
        self.assertEqual(cal.nomes_casam('avenida teresa cristina', 'avenida teresa cristina'),
                         'nome')
        self.assertIsNone(cal.nomes_casam('rua aapore', 'avenida teresa cristina'))
        self.assertIsNone(cal.nomes_casam('', 'avenida teresa cristina'))

    def test_residencial_com_mesmo_nome_perde_para_trunk_aproximada(self):
        # caso do posto 321: residencial "teresa" (exata, 37 m) x trunk "tereza" (aprox., 8 m)
        cands = [(37.8, 'R', 1), (7.7, 'T', 2), (30.0, 'X', 3)]
        info = {1: ('avenida teresa cristina', 'residential'),
                2: ('avenida tereza cristina', 'trunk'), 3: ('rua lima duarte', 'residential')}
        f, crit = cal.prefere_via(cands, info, 'avenida teresa cristina')
        self.assertEqual(([c[2] for c in f], crit), ([2], 'nome_aprox'))

    def test_residencial_com_nome_vale_se_nenhuma_classe_alta_casa(self):
        cands = [(37.8, 'R', 1), (7.7, 'T', 2)]
        info = {1: ('avenida teresa cristina', 'residential'),
                2: ('avenida outra', 'trunk')}
        f, crit = cal.prefere_via(cands, info, 'avenida teresa cristina')
        self.assertEqual(([c[2] for c in f], crit), ([1], 'nome'))

    def test_soma_mao_dupla_do_mesmo_link(self):
        cands = [(4.0, 'L', 1), (4.0, 'L', 2)]
        ext = {1: ((100.0, 0.0), (200.0, 0.0)), 2: ((200.0, 0.0), (100.0, 0.0))}
        ids, crit = cal.escolhe_arcos_soma(cands, ext, CENTRO)
        self.assertEqual((sorted(ids), crit), ([1, 2], 'distancia'))

    def test_soma_pista_dupla_dois_links(self):
        cands = [(5.0, 'A', 1), (15.0, 'B', 2)]
        ext = {1: ((200.0, 0.0), (100.0, 0.0)), 2: ((100.0, 15.0), (200.0, 15.0))}
        ids, _c = cal.escolhe_arcos_soma(cands, ext, CENTRO)
        self.assertEqual(sorted(ids), [1, 2])

    def test_soma_sai_se_um_sentido_nao_acha_arco(self):
        cands = [(5.0, 'A', 1)]
        ext = {1: ((100.0, 0.0), (200.0, 0.0))}
        self.assertEqual(cal.escolhe_arcos_soma(cands, ext, CENTRO), ([], None))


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
