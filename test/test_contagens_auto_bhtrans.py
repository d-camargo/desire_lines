# coding=utf-8
"""Agregação das contagens de autos por hora-pico (scripts/prepara_contagens_bhtrans.py)."""
import datetime as dt
import importlib.util
import os
import unittest

_CAMINHO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        'scripts', 'prepara_contagens_bhtrans.py')
_spec = importlib.util.spec_from_file_location('prepara_contagens_bhtrans', _CAMINHO)
prep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prep)

# Abril/2023: dia 4 = terça, 5 = quarta, 6 = quinta (Santa), 7 = sexta, 8 = sábado,
# 11 = terça, 12 = quarta, 13 = quinta, 18 = terça.
DIAS_UTEIS = ['2023-04-04', '2023-04-05', '2023-04-11', '2023-04-12', '2023-04-13']


def _linhas(posto, dias, hora, vol, faixas=2):
    return [{'posto': posto, 'data': d, 'hora': str(hora), 'volume_total': str(vol),
             'volume_auto': str(vol), 'volume_moto': '0', 'volume_pesado': '0',
             'n_faixas_vistas': str(faixas)} for d in dias]


def _posto(pid, end, sentido, lat=-19.9, lon=-43.9, endereco='Av. Amazonas nº 7800'):
    return {'posto_id': pid, 'id_endereco': end, 'sentido': sentido, 'endereco': endereco,
            'lat': str(lat), 'lon': str(lon)}


class ContagensAutoTest(unittest.TestCase):
    def test_dois_sentidos_somam_e_sentido_vazio(self):
        vol = (_linhas('1_a-b', DIAS_UTEIS, 7, 100) + _linhas('1_b-a', DIAS_UTEIS, 7, 40))
        postos = {'1_a-b': _posto('1_a-b', '1', 'Betânia/Barreiro', -19.9, -43.9),
                  '1_b-a': _posto('1_b-a', '1', 'Barreiro/Betânia', -19.92, -43.92)}
        linhas, rel = prep.agrega_contagens_auto(vol, postos, 7)
        self.assertEqual(len(linhas), 1)
        nome, x, y, v, s, via = linhas[0]
        self.assertEqual((nome, v, s), ('1', 140, ''))
        self.assertAlmostEqual(x, -43.91)
        self.assertAlmostEqual(y, -19.91)
        self.assertEqual(rel['enderecos_dois_sentidos'], 1)

    def test_sentido_unico_centro_bairro(self):
        vol = (_linhas('2_centro-bairro', DIAS_UTEIS, 17, 50)
               + _linhas('3_bairro-centro', DIAS_UTEIS, 17, 70)
               + _linhas('4_x-y', DIAS_UTEIS, 17, 10))
        postos = {'2_centro-bairro': _posto('2_centro-bairro', '2', 'Centro/Bairro'),
                  '3_bairro-centro': _posto('3_bairro-centro', '3', 'Bairro/Centro'),
                  '4_x-y': _posto('4_x-y', '4', 'Savassi / Sta. Efigênia')}
        linhas, rel = prep.agrega_contagens_auto(vol, postos, 17)
        por = {l[0]: l for l in linhas}
        self.assertEqual(por['2_centro-bairro'][4], 'afasta')
        self.assertEqual(por['3_bairro-centro'][4], 'aproxima')
        self.assertNotIn('4_x-y', por)
        self.assertEqual([p for p, _s in rel['sentido_unico_excluido']], ['4_x-y'])

    def test_mediana_exclui_quinta_santa_fim_de_semana_e_faixa_parcial(self):
        postos = {'5_centro-bairro': _posto('5_centro-bairro', '5', 'Centro/Bairro')}
        vol = _linhas('5_centro-bairro', DIAS_UTEIS, 7, 100)
        vol += _linhas('5_centro-bairro', ['2023-04-06'], 7, 9999)   # Quinta Santa
        vol += _linhas('5_centro-bairro', ['2023-04-08'], 7, 9999)   # sábado
        vol += _linhas('5_centro-bairro', ['2023-04-18'], 7, 1, faixas=1)  # radar parcial
        vol += _linhas('5_centro-bairro', ['2023-04-19'], 7, 120)
        vol += _linhas('5_centro-bairro', ['2023-04-04'], 8, 9999)   # outra hora
        linhas, rel = prep.agrega_contagens_auto(
            vol, postos, 7, excluir={dt.date(2023, 4, 6)})
        self.assertEqual(len(linhas), 1)
        self.assertEqual(linhas[0][3], 100)  # mediana de 100x5 e 120
        self.assertEqual(rel['dias_parciais_descartados'], 1)

    def test_minimo_de_quatro_dias(self):
        postos = {'6_centro-bairro': _posto('6_centro-bairro', '6', 'Centro/Bairro')}
        vol = _linhas('6_centro-bairro', DIAS_UTEIS[:3], 7, 80)
        linhas, rel = prep.agrega_contagens_auto(vol, postos, 7)
        self.assertEqual(linhas, [])
        self.assertEqual(rel['sem_dias_minimos'], [('6_centro-bairro', 3)])
        vol = _linhas('6_centro-bairro', DIAS_UTEIS[:4], 7, 80)
        linhas, _ = prep.agrega_contagens_auto(vol, postos, 7)
        self.assertEqual(len(linhas), 1)


class NormalizaViaTest(unittest.TestCase):
    def test_normaliza(self):
        n = prep.normaliza_via
        self.assertEqual(n('Av. Amazonas nº 7800'), 'avenida amazonas')
        self.assertEqual(n('Av. Presidente Antônio Carlos, oposto ao nº 2.862'),
                         'avenida presidente antonio carlos')
        self.assertEqual(n('Av. Raja Gabaglia, esquina com Rua Yvon Magalhães Pinto'),
                         'avenida raja gabaglia')
        self.assertEqual(n('R. Sergipe 100'), 'rua sergipe')
        self.assertEqual(n('Avenida Afonso Pena'), 'avenida afonso pena')
        self.assertEqual(n(''), '')

    def test_via_vai_para_a_linha(self):
        vol = _linhas('7_centro-bairro', DIAS_UTEIS, 7, 50)
        postos = {'7_centro-bairro': _posto('7_centro-bairro', '7', 'Centro/Bairro')}
        linhas, _ = prep.agrega_contagens_auto(vol, postos, 7)
        self.assertEqual(linhas[0][5], 'avenida amazonas')


if __name__ == '__main__':
    unittest.main()
