# coding=utf-8
"""Testes unitários para o módulo urbano OSM (traffic/osm_urbano.py, decisões 2 e 4)."""

import math
import unittest

from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.network import build_network, calculate_free_flow_time
from desire_lines.traffic.osm_urbano import (
    MPH_PARA_KMH,
    arcos_para_feicoes,
    consolidar_intersecoes,
    faixas_por_sentido,
    parse_maxspeed,
    tags_por_way,
)
from desire_lines.traffic.params import CAPACIDADE_POR_FAIXA_CLASSE, PADRAO_POR_CLASSE


def _sentido_osm(arco):
    """Espelho fiel de ``gisbr.core.osm_topologia.sentido`` para testes sem GisBR."""
    oneway = str(arco.get('oneway') or '').strip().lower()
    if oneway in ('yes', 'true', '1'):
        return 'direto'
    if oneway in ('-1', 'reverse'):
        return 'inverso'
    if oneway in ('no', 'false', '0'):
        return 'ambos'
    junction = str(arco.get('junction') or '').strip().lower()
    highway = str(arco.get('highway') or '').strip().lower()
    if junction in ('roundabout', 'circular') or highway == 'motorway':
        return 'direto'
    return 'ambos'


def _payload_sintetico():
    """Payload Overpass sintético cobrindo os cenários da decisão 2."""
    return {
        'version': 0.6,
        'elements': [
            {'type': 'node', 'id': 1, 'lat': -19.92, 'lon': -43.94},
            {'type': 'node', 'id': 2, 'lat': -19.92, 'lon': -43.93},
            # Way 10: oneway=-1 com lanes e maxspeed explícitos
            {
                'type': 'way',
                'id': 10,
                'nodes': [1, 2],
                'tags': {
                    'highway': 'secondary',
                    'name': 'Rua Contramão',
                    'oneway': '-1',
                    'lanes': '2',
                    'maxspeed': '50',
                },
            },
            # Way 20: rotatória sem tag oneway (mão única implícita)
            {
                'type': 'way',
                'id': 20,
                'nodes': [2, 3],
                'tags': {
                    'highway': 'secondary',
                    'junction': 'roundabout',
                    'lanes': '2',
                    'maxspeed': '40 km/h',
                },
            },
            # Way 30: mão dupla com lanes ímpar (3 -> 1 por sentido) e maxspeed=40 mph
            {
                'type': 'way',
                'id': 30,
                'nodes': [3, 4],
                'tags': {
                    'highway': 'primary',
                    'name': 'Av. Três Faixas',
                    'lanes': '3',
                    'maxspeed': '40 mph',
                },
            },
            # Way 40: mão dupla com lanes:forward e maxspeed=BR:urban (não numérico -> None)
            {
                'type': 'way',
                'id': 40,
                'nodes': [4, 5],
                'tags': {
                    'highway': 'tertiary',
                    'name': 'Rua Assimétrica',
                    'lanes': '3',
                    'lanes:forward': '2',
                    'maxspeed': 'BR:urban',
                },
            },
            # Way 50: via sem lanes e sem maxspeed (nem name)
            {
                'type': 'way',
                'id': 50,
                'nodes': [5, 6],
                'tags': {
                    'highway': 'primary',
                },
            },
            # Way 60: via sem bloco tags
            {
                'type': 'way',
                'id': 60,
                'nodes': [6, 7],
            },
            # Relação (deve ser ignorada por tags_por_way)
            {
                'type': 'relation',
                'id': 900,
                'members': [],
                'tags': {'type': 'restriction', 'restriction': 'no_left_turn'},
            },
        ],
    }


class TestTagsPorWay(unittest.TestCase):
    """Testes de extração de tags por way a partir de JSON Overpass."""

    def test_extrai_apenas_ways_e_copia_tags(self):
        payload = _payload_sintetico()
        mapa = tags_por_way(payload)

        self.assertEqual(set(mapa.keys()), {10, 20, 30, 40, 50, 60})
        self.assertEqual(mapa[10]['oneway'], '-1')
        self.assertEqual(mapa[20]['junction'], 'roundabout')
        self.assertEqual(mapa[30]['maxspeed'], '40 mph')
        self.assertEqual(mapa[40]['lanes:forward'], '2')
        self.assertEqual(mapa[60], {})

        # Mutar o retorno não altera o payload original
        mapa[10]['lanes'] = '99'
        way10 = next(el for el in payload['elements'] if el.get('id') == 10)
        self.assertEqual(way10['tags']['lanes'], '2')

    def test_payload_vazio_ou_invalido(self):
        self.assertEqual(tags_por_way(None), {})
        self.assertEqual(tags_por_way({}), {})
        self.assertEqual(tags_por_way({'elements': None}), {})
        self.assertEqual(
            tags_por_way({'elements': ['invalido', {'type': 'way', 'id': 'abc'}]}),
            {},
        )


class TestParseMaxspeed(unittest.TestCase):
    """Testes de parsing de velocidade máxima OSM em km/h."""

    def test_kmh_numerico_e_sufixos(self):
        self.assertAlmostEqual(parse_maxspeed('60'), 60.0)
        self.assertAlmostEqual(parse_maxspeed(' 80 '), 80.0)
        self.assertAlmostEqual(parse_maxspeed('50 km/h'), 50.0)
        self.assertAlmostEqual(parse_maxspeed('60kmh'), 60.0)
        self.assertAlmostEqual(parse_maxspeed('70 KPH'), 70.0)
        self.assertAlmostEqual(parse_maxspeed(60), 60.0)
        self.assertAlmostEqual(parse_maxspeed(45.5), 45.5)
        self.assertAlmostEqual(parse_maxspeed('45,5 km/h'), 45.5)

    def test_mph_convertido(self):
        self.assertAlmostEqual(parse_maxspeed('40 mph'), 40.0 * MPH_PARA_KMH)
        self.assertAlmostEqual(parse_maxspeed('40mph'), 40.0 * 1.609)
        self.assertAlmostEqual(parse_maxspeed('30 MPH'), 30.0 * 1.609)

    def test_nao_numerico_e_invalidos_retornam_none(self):
        for invalido in (
            'BR:urban',
            'BR:rural',
            'none',
            'signals',
            'walk',
            'variable',
            '20 knots',
            '',
            '   ',
            None,
            True,
            False,
            0,
            '0',
            -60,
            '-60',
            float('nan'),
            float('inf'),
        ):
            self.assertIsNone(parse_maxspeed(invalido), f'Esperado None para {invalido!r}')


class TestFaixasPorSentido(unittest.TestCase):
    """Testes de cálculo de faixas por sentido a partir de tags OSM."""

    def test_mao_dupla_impar_e_par(self):
        self.assertEqual(faixas_por_sentido({'lanes': '3'}, 'ambos'), 1)
        self.assertEqual(faixas_por_sentido({'lanes': '1'}, 'ambos'), 1)
        self.assertEqual(faixas_por_sentido({'lanes': '5'}, 'ambos'), 2)
        self.assertEqual(faixas_por_sentido({'lanes': '4'}, 'ambos'), 2)

    def test_mao_unica_direto_e_inverso(self):
        self.assertEqual(faixas_por_sentido({'lanes': '3'}, 'direto'), 3)
        self.assertEqual(faixas_por_sentido({'lanes': '2'}, 'inverso'), 2)

    def test_lanes_forward_e_backward(self):
        self.assertEqual(faixas_por_sentido({'lanes': '3', 'lanes:forward': '2'}, 'ambos'), 2)
        self.assertEqual(faixas_por_sentido({'lanes:forward': '2'}, 'ambos'), 2)
        self.assertEqual(faixas_por_sentido({'lanes': '3', 'lanes:forward': '2'}, 'direto'), 2)
        self.assertEqual(
            faixas_por_sentido({'lanes:forward': '1', 'lanes:backward': '2'}, 'inverso'),
            2,
        )
        self.assertEqual(
            faixas_por_sentido({'lanes:forward': '2', 'lanes:backward': '2'}, 'ambos'),
            2,
        )
        self.assertEqual(
            faixas_por_sentido({'lanes:forward': '3', 'lanes:backward': '1'}, 'ambos'),
            2,
        )

    def test_ausente_invalido_e_sentido_invalido(self):
        self.assertIsNone(faixas_por_sentido({}, 'ambos'))
        self.assertIsNone(faixas_por_sentido(None, 'direto'))
        self.assertIsNone(faixas_por_sentido({'lanes': 'abc'}, 'ambos'))
        self.assertIsNone(faixas_por_sentido({'lanes': '0'}, 'direto'))
        self.assertIsNone(faixas_por_sentido({'lanes': '2.5'}, 'direto'))
        with self.assertRaises(ValueError):
            faixas_por_sentido({'lanes': '2'}, 'desconhecido')


class TestArcosParaFeicoesEBuildNetwork(unittest.TestCase):
    """Testes de conversão de arcos sintéticos e integração com network.build_network."""

    def _arcos_sinteticos(self):
        """Arcos no formato produzido por ``gisbr.core.osm_topologia.constroi_arcos``."""
        return [
            {
                'arc_id': 1,
                'way_id': 10,
                'coords': [(0.0, 0.0), (1000.0, 0.0)],
                'highway': 'secondary',
                'name': 'Rua Contramão',
                'oneway': '-1',
                'junction': '',
                'maxspeed': '50',
                'veicular': True,
            },
            {
                'arc_id': 2,
                'way_id': 20,
                'coords': [(1000.0, 0.0), (1100.0, 100.0)],
                'highway': 'secondary',
                'name': '',
                'oneway': '',
                'junction': 'roundabout',
                'maxspeed': '40 km/h',
                'veicular': True,
            },
            {
                'arc_id': 3,
                'way_id': 30,
                'coords': [(1100.0, 100.0), (2100.0, 100.0)],
                'highway': 'primary',
                'name': 'Av. Três Faixas',
                'oneway': '',
                'junction': '',
                'maxspeed': '40 mph',
                'veicular': True,
            },
            {
                'arc_id': 4,
                'way_id': 40,
                'coords': [(2100.0, 100.0), (3100.0, 100.0)],
                'highway': 'tertiary',
                'name': 'Rua Assimétrica',
                'oneway': '',
                'junction': '',
                'maxspeed': 'BR:urban',
                'veicular': True,
            },
            {
                'arc_id': 5,
                'way_id': 50,
                'coords': [(3100.0, 100.0), (4100.0, 100.0)],
                'highway': 'primary',
                'name': '',
                'oneway': '',
                'junction': '',
                'maxspeed': '',
                'veicular': True,
            },
            # Arco não veicular (pedestre) deve ser ignorado
            {
                'arc_id': 99,
                'way_id': 999,
                'coords': [(0.0, 0.0), (50.0, 0.0)],
                'highway': 'footway',
                'name': 'Calçadão',
                'oneway': '',
                'junction': '',
                'maxspeed': '',
                'veicular': False,
            },
        ]

    def test_arcos_para_feicoes_casos_e_relatorio(self):
        tags_map = tags_por_way(_payload_sintetico())
        feicoes, rel = arcos_para_feicoes(self._arcos_sinteticos(), tags_map, _sentido_osm)

        self.assertEqual(len(feicoes), 5)
        por_id = {f['attributes']['link_id']: f for f in feicoes}

        chaves_esperadas = {
            'link_id', 'osm_way_id', 'name', 'classe_funcional',
            'lanes', 'vel_livre', 'mao_unica',
        }
        for f in feicoes:
            self.assertEqual(set(f['attributes'].keys()), chaves_esperadas)

        # 1) oneway=-1 -> geometria invertida, mao_unica=True, lanes=2 (sem dividir)
        f1 = por_id[1]
        self.assertEqual(f1['geometry'], [(1000.0, 0.0), (0.0, 0.0)])
        self.assertTrue(f1['attributes']['mao_unica'])
        self.assertEqual(f1['attributes']['lanes'], 2)
        self.assertAlmostEqual(f1['attributes']['vel_livre'], 50.0)
        self.assertEqual(f1['attributes']['osm_way_id'], 10)
        self.assertEqual(f1['attributes']['name'], 'Rua Contramão')

        # 2) Rotatória sem oneway -> mao_unica=True, geometria preservada, lanes=2, name=None
        f2 = por_id[2]
        self.assertEqual(f2['geometry'], [(1000.0, 0.0), (1100.0, 100.0)])
        self.assertTrue(f2['attributes']['mao_unica'])
        self.assertEqual(f2['attributes']['lanes'], 2)
        self.assertAlmostEqual(f2['attributes']['vel_livre'], 40.0)
        self.assertIsNone(f2['attributes']['name'])

        # 3) Mão dupla com lanes ímpar (3 -> 1) e maxspeed=40 mph
        f3 = por_id[3]
        self.assertFalse(f3['attributes']['mao_unica'])
        self.assertEqual(f3['attributes']['lanes'], 1)
        self.assertAlmostEqual(f3['attributes']['vel_livre'], 40.0 * 1.609)

        # 4) lanes:forward=2 em mão dupla e maxspeed=BR:urban -> vel_livre=None
        f4 = por_id[4]
        self.assertFalse(f4['attributes']['mao_unica'])
        self.assertEqual(f4['attributes']['lanes'], 2)
        self.assertIsNone(f4['attributes']['vel_livre'])

        # 5) Sem lanes e sem maxspeed -> ambos None
        f5 = por_id[5]
        self.assertFalse(f5['attributes']['mao_unica'])
        self.assertIsNone(f5['attributes']['lanes'])
        self.assertIsNone(f5['attributes']['vel_livre'])
        self.assertIsNone(f5['attributes']['name'])

        # Relatório consolidado e por classe
        self.assertEqual(rel['total'], 5)
        self.assertEqual(rel['sem_lanes'], 1)
        self.assertEqual(rel['sem_maxspeed'], 2)
        self.assertEqual(
            rel['por_classe'],
            {
                'secondary': {'total': 2, 'sem_lanes': 0, 'sem_maxspeed': 0},
                'primary': {'total': 2, 'sem_lanes': 1, 'sem_maxspeed': 1},
                'tertiary': {'total': 1, 'sem_lanes': 0, 'sem_maxspeed': 1},
            },
        )

    def test_integracao_build_network_proveniencia_padrao_e_oficial(self):
        tags_map = tags_por_way(_payload_sintetico())
        feicoes, _ = arcos_para_feicoes(self._arcos_sinteticos(), tags_map, _sentido_osm)

        arcs = build_network(feicoes)
        # Links 1 e 2 são mão única (1 arco cada); links 3, 4, 5 são mão dupla (2 arcos cada)
        self.assertEqual(len(arcs), 8)

        por_link = {}
        for arc in arcs:
            por_link.setdefault(arc.link_id, []).append(arc)

        # Link 1 (oneway=-1): 1 arco invertido (1000,0) -> (0,0), lanes e vel_livre 'oficial'
        self.assertEqual(len(por_link[1]), 1)
        a1 = por_link[1][0]
        self.assertEqual(a1.from_node, (1000.0, 0.0))
        self.assertEqual(a1.to_node, (0.0, 0.0))
        self.assertEqual(a1.scope, 'urbano')
        self.assertEqual(a1.params['lanes'], 2)
        self.assertEqual(a1.sources['lanes'], 'oficial')
        self.assertAlmostEqual(a1.params['vel_livre'], 50.0)
        self.assertEqual(a1.sources['vel_livre'], 'oficial')
        self.assertAlmostEqual(a1.capacity, CAPACIDADE_POR_FAIXA_CLASSE['secondary'] * 2)

        # Link 2 (rotatória sem oneway): 1 arco direto, oficial
        self.assertEqual(len(por_link[2]), 1)
        a2 = por_link[2][0]
        self.assertEqual(a2.from_node, (1000.0, 0.0))
        self.assertEqual(a2.to_node, (1100.0, 100.0))
        self.assertEqual(a2.params['lanes'], 2)
        self.assertEqual(a2.sources['lanes'], 'oficial')
        self.assertAlmostEqual(a2.params['vel_livre'], 40.0)
        self.assertEqual(a2.sources['vel_livre'], 'oficial')

        # Link 3 (lanes ímpar + 40 mph): 2 arcos, lanes=1 oficial, vel_livre=64.36 oficial
        self.assertEqual(len(por_link[3]), 2)
        a3 = por_link[3][0]
        self.assertEqual(a3.params['lanes'], 1)
        self.assertEqual(a3.sources['lanes'], 'oficial')
        self.assertAlmostEqual(a3.params['vel_livre'], 40.0 * 1.609)
        self.assertEqual(a3.sources['vel_livre'], 'oficial')
        self.assertAlmostEqual(a3.t0, calculate_free_flow_time(1000.0, 40.0 * 1.609))

        # Link 4 (lanes:forward=2 + BR:urban): lanes oficial (2), vel_livre padrao (tertiary=40)
        self.assertEqual(len(por_link[4]), 2)
        a4 = por_link[4][0]
        self.assertEqual(a4.params['lanes'], 2)
        self.assertEqual(a4.sources['lanes'], 'oficial')
        self.assertAlmostEqual(a4.params['vel_livre'], PADRAO_POR_CLASSE['tertiary']['vel_livre'])
        self.assertEqual(a4.sources['vel_livre'], 'padrao')

        # Link 5 (sem lanes nem maxspeed): ambos caem no padrão de primary com proveniência 'padrao'
        self.assertEqual(len(por_link[5]), 2)
        a5 = por_link[5][0]
        self.assertEqual(a5.scope, 'urbano')
        self.assertEqual(a5.params['lanes'], PADRAO_POR_CLASSE['primary']['lanes'])
        self.assertEqual(a5.sources['lanes'], 'padrao')
        self.assertAlmostEqual(a5.params['vel_livre'], PADRAO_POR_CLASSE['primary']['vel_livre'])
        self.assertEqual(a5.sources['vel_livre'], 'padrao')
        self.assertEqual(a5.sources['classe_funcional'], 'oficial')
        self.assertAlmostEqual(
            a5.capacity,
            CAPACIDADE_POR_FAIXA_CLASSE['primary'] * PADRAO_POR_CLASSE['primary']['lanes'],
        )


def _cruzamento_duas_pistas_duplas():
    """Constrói cruzamento sintético de duas pistas duplas (4 junções a 15 m).

    Aproximações de 100 m em mão única (pistas separadas por 15 m):
    - Oeste -> Leste (y = -7.5): 10 -> 3 -> 4 -> 21
    - Leste -> Oeste (y = +7.5): 20 -> 2 -> 1 -> 11
    - Norte -> Sul   (x = -7.5): 30 -> 1 -> 3 -> 41
    - Sul -> Norte   (x = +7.5): 40 -> 4 -> 2 -> 31
    """
    coords_por_no = {
        # 4 nós de junção formando quadrado de 15 m x 15 m
        1: (-7.5, 7.5),   # NW
        2: (7.5, 7.5),    # NE
        3: (-7.5, -7.5),  # SW
        4: (7.5, -7.5),   # SE
        # 8 extremidades das quatro aproximações (pares opostos também a 15 m entre si,
        # porém sem arco ligando-os diretamente)
        10: (-100.0, -7.5),  # W_in
        11: (-100.0, 7.5),   # W_out
        20: (100.0, 7.5),    # E_in
        21: (100.0, -7.5),   # E_out
        30: (-7.5, 100.0),   # N_in
        31: (7.5, 100.0),    # N_out
        40: (7.5, -100.0),   # S_in
        41: (-7.5, -100.0),  # S_out
    }

    pares = [
        # 8 arcos de aproximação (92.5 m)
        (1, 100, 10, 3),
        (2, 100, 4, 21),
        (3, 101, 20, 2),
        (4, 101, 1, 11),
        (5, 102, 30, 1),
        (6, 102, 3, 41),
        (7, 103, 40, 4),
        (8, 103, 2, 31),
        # 4 arcos internos do cruzamento (15.0 m)
        (9, 100, 3, 4),
        (10, 103, 4, 2),
        (11, 101, 2, 1),
        (12, 102, 1, 3),
    ]

    arcos = [
        {
            'arc_id': arc_id,
            'way_id': way_id,
            'no_inicio': u,
            'no_fim': v,
            'coords': [coords_por_no[u], coords_por_no[v]],
            'highway': 'primary',
            'oneway': 'yes',
            'lanes': '2',
            'maxspeed': '60',
            'veicular': True,
        }
        for arc_id, way_id, u, v in pares
    ]
    return arcos, coords_por_no


class TestConsolidarIntersecoes(unittest.TestCase):
    """Testes de consolidação de interseções complexas (decisão 4)."""

    def test_cruzamento_duas_pistas_duplas_vira_um_no(self):
        arcos, coords_por_no = _cruzamento_duas_pistas_duplas()
        coords_originais = [list(a['coords']) for a in arcos]

        consolidados, rel = consolidar_intersecoes(arcos, coords_por_no, raio_m=20.0)

        self.assertEqual(rel['nos_antes'], 12)
        self.assertEqual(rel['nos_depois'], 9)
        self.assertEqual(rel['arcos_antes'], 12)
        self.assertEqual(rel['arcos_depois'], 8)
        self.assertEqual(len(consolidados), 8)

        # Os 4 nós de junção (1, 2, 3, 4) viram um único grupo canônico (id 1)
        grupos = rel['grupos']
        self.assertEqual(grupos[1], 1)
        self.assertEqual(grupos[2], 1)
        self.assertEqual(grupos[3], 1)
        self.assertEqual(grupos[4], 1)

        # As 8 pontas externas permanecem intactas e distintas entre si
        for externo in (10, 11, 20, 21, 30, 31, 40, 41):
            self.assertEqual(grupos[externo], externo)

        # Arcos internos (9..12) foram removidos; os 8 externos convergem no centróide (0, 0)
        ids_restantes = {a['arc_id'] for a in consolidados}
        self.assertEqual(ids_restantes, {1, 2, 3, 4, 5, 6, 7, 8})
        for arco in consolidados:
            if arco['no_inicio'] == 1:
                self.assertEqual(arco['coords'][0], (0.0, 0.0))
                self.assertEqual(arco['coords'][-1], coords_por_no[arco['no_fim']])
            else:
                self.assertEqual(arco['no_fim'], 1)
                self.assertEqual(arco['coords'][0], coords_por_no[arco['no_inicio']])
                self.assertEqual(arco['coords'][-1], (0.0, 0.0))

        # Entrada não é mutada
        self.assertEqual(len(arcos), 12)
        self.assertEqual([a['coords'] for a in arcos], coords_originais)

    def test_caminho_minimo_build_graph_passa_pelo_no_unico_sem_atalho_falso(self):
        arcos, coords_por_no = _cruzamento_duas_pistas_duplas()

        # Viaduto desconexo passando a apenas 5 m do centro (não deve fundir com o cruzamento)
        coords_por_no[50] = (-100.0, 5.0)
        coords_por_no[51] = (0.0, 5.0)
        coords_por_no[52] = (100.0, 5.0)
        arcos.extend([
            {
                'arc_id': 50,
                'way_id': 500,
                'no_inicio': 50,
                'no_fim': 51,
                'coords': [coords_por_no[50], coords_por_no[51]],
                'highway': 'primary',
                'oneway': 'yes',
                'lanes': '2',
                'maxspeed': '60',
                'veicular': True,
            },
            {
                'arc_id': 51,
                'way_id': 500,
                'no_inicio': 51,
                'no_fim': 52,
                'coords': [coords_por_no[51], coords_por_no[52]],
                'highway': 'primary',
                'oneway': 'yes',
                'lanes': '2',
                'maxspeed': '60',
                'veicular': True,
            },
        ])

        consolidados, rel = consolidar_intersecoes(arcos, coords_por_no, raio_m=20.0)
        self.assertEqual(rel['grupos'][51], 51)
        self.assertNotEqual(rel['grupos'][51], rel['grupos'][1])

        feicoes, _ = arcos_para_feicoes(consolidados, sentido_fn=_sentido_osm)
        net_arcs = build_network(feicoes)
        grafo = build_graph(net_arcs)

        no_unico = (0.0, 0.0)
        self.assertTrue(grafo.has_node(no_unico))
        for canto in ((-7.5, 7.5), (7.5, 7.5), (-7.5, -7.5), (7.5, -7.5)):
            self.assertFalse(grafo.has_node(canto))

        entradas = [
            (-100.0, -7.5),  # Oeste
            (100.0, 7.5),    # Leste
            (-7.5, 100.0),   # Norte
            (7.5, -100.0),   # Sul
        ]
        saidas = [
            (100.0, -7.5),   # Leste
            (-100.0, 7.5),   # Oeste
            (7.5, 100.0),    # Norte
            (-7.5, -100.0),  # Sul
        ]

        # Todo caminho mínimo entre qualquer aproximação de entrada e de saída
        # passa pelo nó único em exatamente 2 arcos (~200 m), sem atalho falso.
        for orig in entradas:
            for dest in saidas:
                caminho, custo = grafo.path_to(orig, dest)
                self.assertIsNotNone(caminho, f'Caminho ausente de {orig} para {dest}')
                self.assertEqual(len(caminho), 2)
                self.assertEqual(caminho[0].from_node, orig)
                self.assertEqual(caminho[0].to_node, no_unico)
                self.assertEqual(caminho[1].from_node, no_unico)
                self.assertEqual(caminho[1].to_node, dest)
                comprimento_total = caminho[0].length + caminho[1].length
                self.assertGreater(comprimento_total, 190.0)
                self.assertGreater(custo, 0.0)

        # Sem atalho falso em contramão (de saída para entrada)
        for saida in saidas:
            for entrada in entradas:
                caminho, _ = grafo.path_to(saida, entrada)
                self.assertIsNone(caminho)

        # Sem atalho falso do viaduto desconexo para qualquer aproximação do cruzamento
        for dest in saidas:
            caminho, _ = grafo.path_to((-100.0, 5.0), dest)
            self.assertIsNone(caminho)
        caminho_viaduto, _ = grafo.path_to((-100.0, 5.0), (100.0, 5.0))
        self.assertIsNotNone(caminho_viaduto)
        self.assertEqual([a.to_node for a in caminho_viaduto], [(0.0, 5.0), (100.0, 5.0)])

    def test_trechos_curtos_encadeados_avenida_longa_respeitam_diametro(self):
        # Avenida de 180 m com 12 trechos curtos de 15 m (cada um <= raio_m=20 m)
        for passo in (15.0, 10.0):
            n_trechos = int(180.0 / passo)
            coords_por_no = {i: (i * passo, 0.0) for i in range(n_trechos + 1)}
            arcos = [
                {
                    'arc_id': i + 1,
                    'way_id': 200,
                    'no_inicio': i,
                    'no_fim': i + 1,
                    'coords': [coords_por_no[i], coords_por_no[i + 1]],
                    'highway': 'primary',
                    'oneway': 'yes',
                    'lanes': '2',
                    'maxspeed': '60',
                    'veicular': True,
                }
                for i in range(n_trechos)
            ]

            raio_m = 20.0
            diametro_max = 2.0 * raio_m
            consolidados, rel = consolidar_intersecoes(arcos, coords_por_no, raio_m=raio_m)

            # Não colapsa a avenida inteira em 1 nó
            self.assertGreater(rel['nos_depois'], 2)
            self.assertNotEqual(rel['grupos'][0], rel['grupos'][n_trechos])

            # Nenhum grupo excede o diâmetro (2 * raio_m)
            por_grupo = {}
            for nid, gid in rel['grupos'].items():
                por_grupo.setdefault(gid, []).append(nid)
            for gid, mems in por_grupo.items():
                for i, na in enumerate(mems):
                    xa, ya = coords_por_no[na]
                    for nb in mems[i + 1:]:
                        xb, yb = coords_por_no[nb]
                        self.assertLessEqual(
                            math.hypot(xa - xb, ya - yb),
                            diametro_max + 1e-9,
                            f'Grupo {gid} excedeu diâmetro {diametro_max} m (passo={passo})',
                        )

            # A avenida continua conectada de ponta a ponta no grafo
            feicoes, _ = arcos_para_feicoes(consolidados, sentido_fn=_sentido_osm)
            grafo = build_graph(build_network(feicoes))
            ini_pt = consolidados[0]['coords'][0]
            fim_pt = consolidados[-1]['coords'][-1]
            caminho, _ = grafo.path_to(
                (round(ini_pt[0], 3), round(ini_pt[1], 3)),
                (round(fim_pt[0], 3), round(fim_pt[1], 3)),
            )
            self.assertIsNotNone(caminho)
            self.assertEqual(len(caminho), len(consolidados))

    def test_nos_acima_do_raio_ficam_intactos(self):
        coords_por_no = {
            1: (0.0, 0.0),
            2: (20.1, 0.0),   # 20.1 m > 20.0 m
            3: (45.1, 0.0),   # 25.0 m > 20.0 m
            4: (45.1, 30.0),  # 30.0 m > 20.0 m
        }
        arcos = [
            {
                'arc_id': 1,
                'way_id': 300,
                'no_inicio': 1,
                'no_fim': 2,
                'coords': [coords_por_no[1], coords_por_no[2]],
                'highway': 'secondary',
                'veicular': True,
            },
            {
                'arc_id': 2,
                'way_id': 300,
                'no_inicio': 2,
                'no_fim': 3,
                'coords': [coords_por_no[2], coords_por_no[3]],
                'highway': 'secondary',
                'veicular': True,
            },
            {
                'arc_id': 3,
                'way_id': 301,
                'no_inicio': 3,
                'no_fim': 4,
                'coords': [coords_por_no[3], coords_por_no[4]],
                'highway': 'secondary',
                'veicular': True,
            },
        ]

        consolidados, rel = consolidar_intersecoes(arcos, coords_por_no, raio_m=20.0)

        self.assertEqual(rel['nos_antes'], 4)
        self.assertEqual(rel['nos_depois'], 4)
        self.assertEqual(rel['arcos_antes'], 3)
        self.assertEqual(rel['arcos_depois'], 3)
        self.assertEqual(rel['grupos'], {1: 1, 2: 2, 3: 3, 4: 4})
        for orig, cons in zip(arcos, consolidados):
            self.assertEqual(cons['no_inicio'], orig['no_inicio'])
            self.assertEqual(cons['no_fim'], orig['no_fim'])
            self.assertEqual(cons['coords'], orig['coords'])

        # No limite exato (20.0 m <= raio_m), funde
        coords_limite = {1: (0.0, 0.0), 2: (20.0, 0.0), 3: (100.0, 0.0)}
        arcos_limite = [
            {'arc_id': 1, 'no_inicio': 1, 'no_fim': 2, 'coords': [(0.0, 0.0), (20.0, 0.0)]},
            {'arc_id': 2, 'no_inicio': 2, 'no_fim': 3, 'coords': [(20.0, 0.0), (100.0, 0.0)]},
        ]
        cons_lim, rel_lim = consolidar_intersecoes(arcos_limite, coords_limite, raio_m=20.0)
        self.assertEqual(rel_lim['nos_depois'], 2)
        self.assertEqual(rel_lim['arcos_depois'], 1)
        self.assertEqual(rel_lim['grupos'][1], rel_lim['grupos'][2])
        self.assertEqual(cons_lim[0]['coords'][0], (10.0, 0.0))

    def test_casos_borda_formatos_e_validacao(self):
        # Entrada vazia
        cons_vazio, rel_vazio = consolidar_intersecoes([], {})
        self.assertEqual(cons_vazio, [])
        self.assertEqual(
            rel_vazio,
            {
                'nos_antes': 0,
                'nos_depois': 0,
                'arcos_antes': 0,
                'arcos_depois': 0,
                'grupos': {},
            },
        )

        # raio_m inválido
        for invalido in (-1.0, float('nan'), float('inf'), True, 'abc'):
            with self.assertRaises(ValueError):
                consolidar_intersecoes([], {}, raio_m=invalido)

        # raio_m == 0 desativa consolidação
        arcos, coords_por_no = _cruzamento_duas_pistas_duplas()
        cons_zero, rel_zero = consolidar_intersecoes(arcos, coords_por_no, raio_m=0.0)
        self.assertEqual(rel_zero['nos_antes'], 12)
        self.assertEqual(rel_zero['nos_depois'], 12)
        self.assertEqual(rel_zero['arcos_depois'], 12)
        self.assertEqual(len(cons_zero), 12)

        # Passarela de pedestres (veicular=False) atravessando canteiro de 10 m
        # não deve fundir as duas pistas veiculares
        coords_pass = {
            1: (0.0, 0.0),
            2: (100.0, 0.0),
            3: (0.0, 10.0),
            4: (100.0, 10.0),
        }
        arcos_pass = [
            {'arc_id': 1, 'u': 1, 'v': 2, 'coords': [(0.0, 0.0), (100.0, 0.0)], 'veicular': True},
            {'arc_id': 2, 'u': 3, 'v': 4, 'coords': [(0.0, 10.0), (100.0, 10.0)], 'veicular': True},
            {'arc_id': 3, 'u': 1, 'v': 3, 'coords': [(0.0, 0.0), (0.0, 10.0)], 'veicular': False},
        ]
        _, rel_pass = consolidar_intersecoes(arcos_pass, coords_pass, raio_m=20.0)
        self.assertEqual(rel_pass['nos_depois'], 4)
        self.assertNotEqual(rel_pass['grupos'][1], rel_pass['grupos'][3])

        # Arco em ferradura longo (110 m) cujas pontas ficam a 10 m não colapsa
        coords_loop = {1: (0.0, 0.0), 2: (10.0, 0.0)}
        arcos_loop = [
            {
                'arc_id': 1,
                'nodes': [1, 99, 98, 2],
                'coords': [(0.0, 0.0), (0.0, 50.0), (10.0, 50.0), (10.0, 0.0)],
                'veicular': True,
            },
        ]
        cons_loop, rel_loop = consolidar_intersecoes(arcos_loop, coords_loop, raio_m=20.0)
        self.assertEqual(rel_loop['nos_depois'], 2)
        self.assertEqual(rel_loop['arcos_depois'], 1)
        self.assertEqual(len(cons_loop), 1)

        # Fallback por coordenadas quando arcos só trazem 'coords' (sem chaves de ID de nó)
        coords_fb = {10: (0.0, 0.0), 20: (10.0, 0.0), 30: (100.0, 0.0)}
        arcos_fb = [
            {'arc_id': 1, 'coords': [(0.0, 0.0), (10.0, 0.0)], 'veicular': True},
            {'arc_id': 2, 'coords': [(10.0, 0.0), (100.0, 0.0)], 'veicular': True},
        ]
        cons_fb, rel_fb = consolidar_intersecoes(arcos_fb, coords_fb, raio_m=20.0)
        self.assertEqual(rel_fb['nos_antes'], 3)
        self.assertEqual(rel_fb['nos_depois'], 2)
        self.assertEqual(rel_fb['arcos_depois'], 1)
        self.assertEqual(rel_fb['grupos'][10], 10)
        self.assertEqual(rel_fb['grupos'][20], 10)
        self.assertEqual(rel_fb['grupos'][30], 30)
        self.assertEqual(cons_fb[0]['coords'], [(5.0, 0.0), (100.0, 0.0)])


if __name__ == '__main__':
    unittest.main()
