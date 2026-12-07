# coding=utf-8
"""Testes unitários para leitura de restrições OSM (traffic/restricoes_osm.py, A10.3)."""

import json
import math
import os
from pathlib import Path
import tempfile
import unittest

from desire_lines.traffic.assignment import assign
from desire_lines.traffic.graph import build_graph
from desire_lines.traffic.movimentos import expandir
from desire_lines.traffic.network import (
    Arc,
    CONNECTOR_LINK_ID,
    MOVIMENTO_SCOPE,
    build_directed_arcs,
)
from desire_lines.traffic.restricoes_osm import (
    TIPOS_ACEITOS,
    TIPOS_EXCLUSIVOS,
    TIPOS_PROIBICAO,
    TOL_ANG_PADRAO_GRAUS,
    TOL_VIA_PADRAO_M,
    ler_arquivo,
    regras_de_restricoes,
)


def _montar_xml(nodes, ways, relations):
    """Gera texto OSM XML a partir de dicionários simples de nós, ways e relações."""
    linhas = ['<?xml version="1.0" encoding="UTF-8"?>', '<osm version="0.6">']
    for n in nodes:
        linhas.append(f'  <node id="{n["id"]}" lat="{n["lat"]}" lon="{n["lon"]}"/>')
    for w in ways:
        linhas.append(f'  <way id="{w["id"]}">')
        for nd in w['nodes']:
            linhas.append(f'    <nd ref="{nd}"/>')
        for k, v in (w.get('tags') or {}).items():
            linhas.append(f'    <tag k="{k}" v="{v}"/>')
        linhas.append('  </way>')
    for r in relations:
        linhas.append(f'  <relation id="{r["id"]}">')
        for m in r.get('members', []):
            linhas.append(
                f'    <member type="{m["type"]}" ref="{m["ref"]}" role="{m["role"]}"/>'
            )
        for k, v in (r.get('tags') or {}).items():
            linhas.append(f'    <tag k="{k}" v="{v}"/>')
        linhas.append('  </relation>')
    linhas.append('</osm>')
    return '\n'.join(linhas)


def _montar_json(nodes, ways, relations):
    """Gera texto Overpass JSON equivalente para os mesmos nós, ways e relações."""
    elements = []
    for n in nodes:
        elements.append({
            'type': 'node',
            'id': n['id'],
            'lat': n['lat'],
            'lon': n['lon'],
        })
    for w in ways:
        el = {'type': 'way', 'id': w['id'], 'nodes': list(w['nodes'])}
        if w.get('tags'):
            el['tags'] = dict(w['tags'])
        elements.append(el)
    for r in relations:
        el = {
            'type': 'relation',
            'id': r['id'],
            'members': [dict(m) for m in r.get('members', [])],
        }
        if r.get('tags'):
            el['tags'] = dict(r['tags'])
        elements.append(el)
    return json.dumps({'version': 0.6, 'elements': elements}, ensure_ascii=False)


def _cruzamento_base():
    """Cruzamento em '+' centrado no nó 2 com 4 ways chegando/saindo nas extremidades.

        4 (N)
        | way 20: [2, 4]
    1 --2-- 3 (E)
    w10     w30: [3, 2] (digitalizada ao contrário de propósito)
        | way 40: [2, 5]
        5 (S)
    """
    nodes = [
        {'id': 1, 'lat': -23.5500, 'lon': -46.6400},
        {'id': 2, 'lat': -23.5500, 'lon': -46.6300},
        {'id': 3, 'lat': -23.5500, 'lon': -46.6200},
        {'id': 4, 'lat': -23.5400, 'lon': -46.6300},
        {'id': 5, 'lat': -23.5600, 'lon': -46.6300},
    ]
    ways = [
        {'id': 10, 'nodes': [1, 2], 'tags': {'highway': 'primary'}},
        {'id': 20, 'nodes': [2, 4], 'tags': {'highway': 'secondary'}},
        {'id': 30, 'nodes': [3, 2], 'tags': {'highway': 'primary'}},
        {'id': 40, 'nodes': [2, 5], 'tags': {'highway': 'secondary'}},
    ]
    return nodes, ways


class TestRestricoesOsm(unittest.TestCase):
    """Testes para ler_arquivo (OSM XML e Overpass JSON, A10.3)."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmpdir = Path(self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def _gravar(self, nome, conteudo):
        caminho = self.tmpdir / nome
        caminho.write_text(conteudo, encoding='utf-8')
        return caminho

    def test_mesmo_cruzamento_xml_e_json_produzem_mesmas_restricoes(self):
        """Um cruzamento em XML e o mesmo em JSON produzem exatamente as mesmas restrições."""
        nodes, ways = _cruzamento_base()
        relations = [
            {
                'id': 100,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_left_turn'},
            },
            {
                'id': 101,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 30, 'role': 'to'},
                ],
                'tags': {
                    'type': 'restriction',
                    'restriction:motorcar': 'only_straight_on',
                },
            },
        ]

        arq_xml = self._gravar('cruzamento.osm', _montar_xml(nodes, ways, relations))
        arq_json = self._gravar('cruzamento.json', _montar_json(nodes, ways, relations))

        res_xml, avisos_xml = ler_arquivo(str(arq_xml))
        res_json, avisos_json = ler_arquivo(arq_json)

        self.assertEqual(avisos_xml, [])
        self.assertEqual(avisos_json, [])
        self.assertEqual(res_xml, res_json)
        self.assertEqual(len(res_xml), 2)

        r0, r1 = res_xml
        # no_left_turn: de=10, via=2, para=20
        self.assertEqual(r0['relation_id'], 100)
        self.assertEqual(r0['tipo'], 'no_left_turn')
        self.assertEqual(r0['de'], 10)
        self.assertEqual(r0['via'], 2)
        self.assertEqual(r0['para'], 20)
        self.assertEqual(r0['via_coord'], (-46.6300, -23.5500))
        self.assertEqual(r0['de_coords'], [(-46.6400, -23.5500), (-46.6300, -23.5500)])
        self.assertEqual(r0['para_coords'], [(-46.6300, -23.5500), (-46.6300, -23.5400)])

        # only_straight_on: de=10, via=2, para=30 (way 30 invertida -> orientada saindo de via)
        self.assertEqual(r1['relation_id'], 101)
        self.assertEqual(r1['tipo'], 'only_straight_on')
        self.assertEqual(r1['de'], 10)
        self.assertEqual(r1['via'], 2)
        self.assertEqual(r1['para'], 30)
        self.assertEqual(r1['via_coord'], (-46.6300, -23.5500))
        self.assertEqual(r1['de_coords'], [(-46.6400, -23.5500), (-46.6300, -23.5500)])
        self.assertEqual(r1['para_coords'], [(-46.6300, -23.5500), (-46.6200, -23.5500)])

    def test_precedencia_motorcar_e_filtragem_outros_modais(self):
        """A tag restriction prevalece sobre restriction:motorcar; outros modais e não-restrições são ignorados sem aviso."""
        nodes, ways = _cruzamento_base()
        relations = [
            # Ambos presentes: restriction prevalece
            {
                'id': 200,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {
                    'type': 'restriction',
                    'restriction': 'no_u_turn',
                    'restriction:motorcar': 'no_left_turn',
                },
            },
            # Apenas outro modal (bicycle): ignorada silenciosamente
            {
                'id': 201,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 40, 'role': 'to'},
                ],
                'tags': {
                    'type': 'restriction',
                    'restriction:bicycle': 'no_right_turn',
                },
            },
            # except=motorcar: não se aplica a carros -> ignorada silenciosamente
            {
                'id': 202,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 40, 'role': 'to'},
                ],
                'tags': {
                    'type': 'restriction',
                    'restriction': 'no_right_turn',
                    'except': 'bicycle;motorcar',
                },
            },
            # except=bicycle;psv: ainda se aplica a carros -> mantida
            {
                'id': 203,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 40, 'role': 'to'},
                ],
                'tags': {
                    'type': 'restriction',
                    'restriction': 'no_right_turn',
                    'except': 'bicycle;psv',
                },
            },
            # Relação que não é restrição: ignorada silenciosamente
            {
                'id': 204,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': ''},
                ],
                'tags': {'type': 'route', 'route': 'bus'},
            },
        ]

        arq = self._gravar('modais.osm', _montar_xml(nodes, ways, relations))
        restricoes, avisos = ler_arquivo(arq)

        self.assertEqual(avisos, [])
        self.assertEqual([(r['relation_id'], r['tipo'], r['para']) for r in restricoes], [
            (200, 'no_u_turn', 20),
            (203, 'no_right_turn', 40),
        ])

    def test_todos_os_tipos_aceitos(self):
        """Todos os tipos de TIPOS_ACEITOS (incluindo retorno no mesmo link) são lidos sem aviso."""
        self.assertEqual(TIPOS_ACEITOS, TIPOS_PROIBICAO | TIPOS_EXCLUSIVOS)
        nodes, ways = _cruzamento_base()
        relations = []
        for idx, tipo in enumerate(sorted(TIPOS_ACEITOS), start=300):
            para = 10 if 'u_turn' in tipo else 20
            relations.append({
                'id': idx,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': para, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': tipo},
            })

        arq = self._gravar('todos_tipos.json', _montar_json(nodes, ways, relations))
        restricoes, avisos = ler_arquivo(arq)

        self.assertEqual(avisos, [])
        self.assertEqual({r['tipo'] for r in restricoes}, TIPOS_ACEITOS)

    def test_overpass_json_out_geom(self):
        """Overpass JSON com geometria embutida nos membros (out geom;) produz o mesmo resultado."""
        payload = {
            'version': 0.6,
            'elements': [
                {
                    'type': 'relation',
                    'id': 100,
                    'members': [
                        {
                            'type': 'way',
                            'ref': 10,
                            'role': 'from',
                            'geometry': [
                                {'lat': -23.5500, 'lon': -46.6400},
                                {'lat': -23.5500, 'lon': -46.6300},
                            ],
                        },
                        {
                            'type': 'node',
                            'ref': 2,
                            'role': 'via',
                            'lat': -23.5500,
                            'lon': -46.6300,
                        },
                        {
                            'type': 'way',
                            'ref': 20,
                            'role': 'to',
                            'geometry': [
                                {'lat': -23.5400, 'lon': -46.6300},
                                {'lat': -23.5500, 'lon': -46.6300},
                            ],
                        },
                    ],
                    'tags': {'type': 'restriction', 'restriction': 'no_left_turn'},
                }
            ],
        }
        arq = self._gravar('out_geom.json', json.dumps(payload))
        restricoes, avisos = ler_arquivo(arq)

        self.assertEqual(avisos, [])
        self.assertEqual(len(restricoes), 1)
        r = restricoes[0]
        self.assertEqual(r['de'], 10)
        self.assertEqual(r['via'], 2)
        self.assertEqual(r['para'], 20)
        self.assertEqual(r['tipo'], 'no_left_turn')
        self.assertEqual(r['via_coord'], (-46.6300, -23.5500))
        self.assertEqual(r['de_coords'], [(-46.6400, -23.5500), (-46.6300, -23.5500)])
        self.assertEqual(r['para_coords'], [(-46.6300, -23.5500), (-46.6300, -23.5400)])

    def test_aviso_via_way(self):
        """Relação com membro 'via' do tipo way é ignorada com aviso específico."""
        nodes, ways = _cruzamento_base()
        relations = [
            {
                'id': 401,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'way', 'ref': 30, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_u_turn'},
            }
        ]
        for ext, texto in (
            ('via_way.osm', _montar_xml(nodes, ways, relations)),
            ('via_way.json', _montar_json(nodes, ways, relations)),
        ):
            with self.subTest(arquivo=ext):
                arq = self._gravar(ext, texto)
                restricoes, avisos = ler_arquivo(arq)
                self.assertEqual(restricoes, [])
                self.assertEqual(len(avisos), 1)
                self.assertIn('401', avisos[0])
                self.assertIn('via', avisos[0].lower())
                self.assertIn('way', avisos[0].lower())

    def test_aviso_membro_ausente_na_relacao(self):
        """Relação sem membro obrigatório (from, via ou to) é ignorada com aviso."""
        nodes, ways = _cruzamento_base()
        casos = [
            (410, [{'type': 'node', 'ref': 2, 'role': 'via'}, {'type': 'way', 'ref': 20, 'role': 'to'}], 'from'),
            (411, [{'type': 'way', 'ref': 10, 'role': 'from'}, {'type': 'way', 'ref': 20, 'role': 'to'}], 'via'),
            (412, [{'type': 'way', 'ref': 10, 'role': 'from'}, {'type': 'node', 'ref': 2, 'role': 'via'}], 'to'),
        ]
        for rel_id, members, papel in casos:
            with self.subTest(papel=papel):
                relations = [{
                    'id': rel_id,
                    'members': members,
                    'tags': {'type': 'restriction', 'restriction': 'no_left_turn'},
                }]
                arq = self._gravar(f'ausente_{papel}.osm', _montar_xml(nodes, ways, relations))
                restricoes, avisos = ler_arquivo(arq)
                self.assertEqual(restricoes, [])
                self.assertEqual(len(avisos), 1)
                self.assertIn(str(rel_id), avisos[0])
                self.assertIn('ausente', avisos[0].lower())
                self.assertIn(papel, avisos[0].lower())

    def test_aviso_membro_ausente_no_arquivo(self):
        """Relação que referencia way ou node ausente no arquivo gera aviso de membro ausente."""
        nodes, ways = _cruzamento_base()
        relations = [
            # to way 999 não existe no arquivo
            {
                'id': 420,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 999, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_left_turn'},
            },
            # via node 888 não existe no arquivo
            {
                'id': 421,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 888, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_right_turn'},
            },
        ]
        arq = self._gravar('ref_ausente.json', _montar_json(nodes, ways, relations))
        restricoes, avisos = ler_arquivo(arq)

        self.assertEqual(restricoes, [])
        self.assertEqual(len(avisos), 2)
        self.assertIn('420', avisos[0])
        self.assertIn('ausente', avisos[0].lower())
        self.assertIn('999', avisos[0])
        self.assertIn('421', avisos[1])
        self.assertIn('ausente', avisos[1].lower())
        self.assertIn('888', avisos[1])

    def test_aviso_via_fora_da_extremidade(self):
        """Nó 'via' no meio de uma way não partida ou desconectado dela gera aviso."""
        nodes, _ = _cruzamento_base()
        # way 10 passa direto pelo nó 2 sem partir: [1, 2, 3]
        # way 20 tem extremidade em 2: [2, 4]
        # way 50 não contém o nó 2: [4, 5]
        ways = [
            {'id': 10, 'nodes': [1, 2, 3]},
            {'id': 20, 'nodes': [2, 4]},
            {'id': 50, 'nodes': [4, 5]},
        ]
        relations = [
            # via=2 no interior de from (way 10)
            {
                'id': 430,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_left_turn'},
            },
            # via=2 no interior de to (way 10)
            {
                'id': 431,
                'members': [
                    {'type': 'way', 'ref': 20, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 10, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_right_turn'},
            },
            # via=2 não pertence a to (way 50)
            {
                'id': 432,
                'members': [
                    {'type': 'way', 'ref': 20, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 50, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'only_straight_on'},
            },
        ]

        for ext, texto in (
            ('via_meio.osm', _montar_xml(nodes, ways, relations)),
            ('via_meio.json', _montar_json(nodes, ways, relations)),
        ):
            with self.subTest(arquivo=ext):
                arq = self._gravar(ext, texto)
                restricoes, avisos = ler_arquivo(arq)
                self.assertEqual(restricoes, [])
                self.assertEqual(len(avisos), 3)
                for aviso, rid in zip(avisos, ('430', '431', '432')):
                    self.assertIn(rid, aviso)
                    self.assertIn('extremidade', aviso.lower())

    def test_aviso_tipo_desconhecido(self):
        """Tipo fora de TIPOS_ACEITOS ou tag restriction ausente gera aviso e ignora relação."""
        nodes, ways = _cruzamento_base()
        relations = [
            {
                'id': 440,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_turn_on_red'},
            },
            {
                'id': 441,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction:motorcar': 'no_entry'},
            },
            {
                'id': 442,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction'},
            },
        ]

        arq = self._gravar('tipo_desc.osm', _montar_xml(nodes, ways, relations))
        restricoes, avisos = ler_arquivo(arq)

        self.assertEqual(restricoes, [])
        self.assertEqual(len(avisos), 3)
        self.assertIn('440', avisos[0])
        self.assertIn('desconhecido', avisos[0].lower())
        self.assertIn('no_turn_on_red', avisos[0])
        self.assertIn('441', avisos[1])
        self.assertIn('desconhecido', avisos[1].lower())
        self.assertIn('no_entry', avisos[1])
        self.assertIn('442', avisos[2])
        self.assertIn('ausente', avisos[2].lower())

    def test_relacao_invalida_nao_descarta_relacao_valida(self):
        """No mesmo arquivo, relações válidas são mantidas enquanto inválidas só geram aviso."""
        nodes, ways = _cruzamento_base()
        relations = [
            {
                'id': 500,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'way', 'ref': 30, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_u_turn'},
            },
            {
                'id': 501,
                'members': [
                    {'type': 'way', 'ref': 10, 'role': 'from'},
                    {'type': 'node', 'ref': 2, 'role': 'via'},
                    {'type': 'way', 'ref': 20, 'role': 'to'},
                ],
                'tags': {'type': 'restriction', 'restriction': 'no_left_turn'},
            },
        ]
        arq = self._gravar('misto.json', _montar_json(nodes, ways, relations))
        restricoes, avisos = ler_arquivo(arq)

        self.assertEqual(len(avisos), 1)
        self.assertEqual(len(restricoes), 1)
        self.assertEqual(restricoes[0]['relation_id'], 501)
        self.assertEqual(restricoes[0]['tipo'], 'no_left_turn')

    def test_erros_de_arquivo_e_formato(self):
        """Arquivo inexistente, vazio ou malformado levanta exceção clara."""
        with self.assertRaises(FileNotFoundError):
            ler_arquivo(self.tmpdir / 'nao_existe.osm')

        for nome, conteudo in (
            ('vazio.osm', '   \n'),
            ('xml_ruim.osm', '<osm><unclosed>'),
            ('xml_raiz_errada.xml', '<gpx version="1.1"></gpx>'),
            ('json_ruim.json', '{invalido'),
            ('json_sem_elements.json', '{"version": 0.6}'),
            ('texto_plano.txt', 'nao e xml nem json'),
        ):
            with self.subTest(arquivo=nome):
                arq = self._gravar(nome, conteudo)
                with self.assertRaises(ValueError):
                    ler_arquivo(os.fspath(arq))


def _cruzamento_4_bracos_metrico():
    """Cruzamento em '+' centrado em C=(100, 100) em coordenadas métricas (4 braços bidirecionais).

           N (100, 200)
           | 'N'
    O -----C----- L (200, 100)
    (0,100)| 'S'
           S (100, 0)
    """
    c = (100.0, 100.0)
    o = (0.0, 100.0)
    l = (200.0, 100.0)
    n = (100.0, 200.0)
    s = (100.0, 0.0)
    arcs = []
    for lid, p1, p2 in [('O', o, c), ('L', c, l), ('N', c, n), ('S', s, c)]:
        fw, bw = build_directed_arcs(lid, [p1, p2], feature={'vel_livre': 60.0})
        arcs.extend([fw, bw])
    return arcs, {'C': c, 'O': o, 'L': l, 'N': n, 'S': s}


class TestRegrasDeRestricoes(unittest.TestCase):
    """Testes para regras_de_restricoes e integração ponta a ponta (A10.3)."""

    def test_no_left_turn_cruzamento_4_bracos_gera_exatamente_par_certo(self):
        """no_left_turn em cruzamento de 4 braços métricos gera 1 regra do par exato com origem='osm'."""
        arcs, nos = _cruzamento_4_bracos_metrico()
        # Chegando de Oeste ('O', 'fw') e virando à esquerda para Norte ('N', 'fw'),
        # com nó 'via' deslocado ~2.2 m dentro de tol_m=15 m.
        via_deslocado = (102.0, 99.0)
        restricoes = [
            {
                'relation_id': 701,
                'tipo': 'no_left_turn',
                'via_coord': via_deslocado,
                'de_coords': [(0.0, 100.0), via_deslocado],
                'para_coords': [via_deslocado, (100.0, 200.0)],
            }
        ]

        regras, avisos = regras_de_restricoes(restricoes, arcs)
        self.assertEqual(avisos, [])
        self.assertEqual(regras, [
            {
                'de': ('O', 'fw'),
                'para': ('N', 'fw'),
                'proibido': True,
                'origem': 'osm',
                'no': nos['C'],
            }
        ])

    def test_only_straight_on_proibe_esquerda_direita_e_retorno_daquele_braco(self):
        """only_straight_on vindo de Oeste proíbe esquerda (N), direita (S) e retorno (O), preservando L."""
        arcs, nos = _cruzamento_4_bracos_metrico()
        restricoes = [
            {
                'relation_id': 702,
                'tipo': 'only_straight_on',
                'via_coord': nos['C'],
                'de_coords': [nos['O'], nos['C']],
                'para_coords': [nos['C'], nos['L']],
            }
        ]

        regras, avisos = regras_de_restricoes(restricoes, arcs)
        self.assertEqual(avisos, [])
        self.assertEqual(len(regras), 3)
        self.assertTrue(all(r['de'] == ('O', 'fw') for r in regras))
        self.assertTrue(all(r['proibido'] is True for r in regras))
        self.assertTrue(all(r['origem'] == 'osm' for r in regras))
        self.assertTrue(all(r['no'] == nos['C'] for r in regras))
        self.assertEqual(
            {r['para'] for r in regras},
            {('N', 'fw'), ('S', 'bw'), ('O', 'bw')},
        )
        # Saída reta ('L', 'fw') permanece permitida
        self.assertNotIn(('L', 'fw'), {r['para'] for r in regras})

    def test_no_u_turn_e_geometria_curva_usam_tangentes_no_no(self):
        """no_u_turn casa retorno no mesmo braço e geometria curva usa tangente junto ao nó."""
        c = (100.0, 100.0)
        # Arco curvo chegando ao nó C pelo Sul (tangente final +y, embora corda seja nordeste)
        a_curvo = Arc(
            arc_id=('CURVO', 'fw'),
            link_id='CURVO',
            from_node=(0.0, 0.0),
            to_node=c,
            length=200.0,
            t0=0.2,
            capacity=1800.0,
            scope='urbano',
            params={},
            sources={},
            geometry=[(0.0, 0.0), (100.0, 0.0), c],
            forward=True,
        )
        a_curvo_bw = Arc(
            arc_id=('CURVO', 'bw'),
            link_id='CURVO',
            from_node=c,
            to_node=(0.0, 0.0),
            length=200.0,
            t0=0.2,
            capacity=1800.0,
            scope='urbano',
            params={},
            sources={},
            geometry=[c, (100.0, 0.0), (0.0, 0.0)],
            forward=False,
        )
        a_norte_fw, _ = build_directed_arcs('N', [c, (100.0, 200.0)], feature={'vel_livre': 60.0})
        a_leste_fw, _ = build_directed_arcs('L', [c, (200.0, 100.0)], feature={'vel_livre': 60.0})
        # Conector virtual no mesmo nó deve ser ignorado
        a_conn = Arc(
            arc_id=('conector-0', 'fw'),
            link_id=CONNECTOR_LINK_ID,
            from_node=c,
            to_node=(100.0, 110.0),
            length=10.0,
            t0=0.0,
            capacity=999999.0,
            scope=CONNECTOR_LINK_ID,
            params={},
            sources={},
            geometry=[c, (100.0, 110.0)],
            forward=True,
        )
        arcs = [a_curvo, a_curvo_bw, a_norte_fw, a_leste_fw, a_conn]

        restricoes = [
            {
                'relation_id': 703,
                'tipo': 'no_u_turn',
                'via_coord': c,
                'de_coords': [(100.0, 20.0), c],
                'para_coords': [c, (100.0, 20.0)],
            },
            {
                'relation_id': 704,
                'tipo': 'only_right_turn',
                'via_coord': c,
                'de_coords': [(100.0, 20.0), c],
                'para_coords': [c, (200.0, 100.0)],
            },
        ]

        regras, avisos = regras_de_restricoes(restricoes, arcs)
        self.assertEqual(avisos, [])
        # no_u_turn proíbe CURVO_fw -> CURVO_bw; only_right_turn (L) proíbe N e CURVO_bw
        # (deduplicado) e nunca inclui o conector virtual.
        self.assertEqual(
            [(r['de'], r['para'], r['origem']) for r in regras],
            [
                (('CURVO', 'fw'), ('CURVO', 'bw'), 'osm'),
                (('CURVO', 'fw'), ('N', 'fw'), 'osm'),
            ],
        )

    def test_ponta_a_ponta_regras_expandir_assign_aon_e_bfw_desvia_fluxo(self):
        """regras_de_restricoes -> expandir -> assign (AoN e BFW) desvia 100% do fluxo da conversão proibida."""
        arcs, nos = _cruzamento_4_bracos_metrico()
        # Rota alternativa por Leste ligando L(200,100) diretamente a N(100,200) (~141.4 m):
        # - Direta proibida O -> C -> N: 200 m
        # - Alternativa O -> C -> L -> N: ~341.4 m (mais curta que qualquer retorno em S ou L: 400 m)
        alt_fw, alt_bw = build_directed_arcs(
            'ALT', [nos['L'], nos['N']], feature={'vel_livre': 60.0}
        )
        arcs_rede = arcs + [alt_fw, alt_bw]

        demanda = 400.0
        od = [(nos['O'], nos['N'], demanda)]

        # Sem restrição: 100% do fluxo faz a conversão à esquerda direta O -> N
        g_livre = build_graph(arcs_rede)
        fluxos_livre, _, _ = assign(g_livre, arcs_rede, od_pairs=od, method='aon')
        por_id_livre = {a.arc_id: f for a, f in zip(arcs_rede, fluxos_livre)}
        self.assertAlmostEqual(por_id_livre[('O', 'fw')], demanda, places=6)
        self.assertAlmostEqual(por_id_livre[('N', 'fw')], demanda, places=6)
        self.assertAlmostEqual(por_id_livre[('L', 'fw')], 0.0, places=6)
        self.assertAlmostEqual(por_id_livre[('ALT', 'fw')], 0.0, places=6)

        # Com restrição OSM no_left_turn O -> N em C
        restricoes = [
            {
                'relation_id': 801,
                'tipo': 'no_left_turn',
                'via_coord': nos['C'],
                'de_coords': [nos['O'], nos['C']],
                'para_coords': [nos['C'], nos['N']],
            }
        ]
        regras, avisos_osm = regras_de_restricoes(restricoes, arcs_rede)
        self.assertEqual(avisos_osm, [])
        self.assertEqual(len(regras), 1)

        exp_arcs, avisos_exp = expandir(arcs_rede, controles=None, regras=regras)
        self.assertEqual(avisos_exp, [])

        # Movimento O_fw -> N_fw não existe na rede expandida
        movs = [a for a in exp_arcs if a.scope == MOVIMENTO_SCOPE]
        self.assertFalse(
            any(
                m.params.get('de_arc_id') == ('O', 'fw')
                and m.params.get('para_arc_id') == ('N', 'fw')
                for m in movs
            )
        )

        for metodo in ('aon', 'bfw'):
            with self.subTest(metodo=metodo):
                g_exp = build_graph(exp_arcs)
                fluxos, _, stats = assign(
                    g_exp,
                    exp_arcs,
                    od_pairs=od,
                    method=metodo,
                    max_iter=50,
                    gap_tol=1e-9,
                )
                self.assertEqual(stats['allocated'], 1)
                self.assertEqual(stats['unreachable'], 0)
                por_id = {a.arc_id: f for a, f in zip(exp_arcs, fluxos)}
                # Todo o fluxo entra por O, evita N_fw (conversão proibida) e segue pela alternativa L -> ALT
                self.assertAlmostEqual(por_id[('O', 'fw')], demanda, places=5)
                self.assertAlmostEqual(por_id[('N', 'fw')], 0.0, places=5)
                self.assertAlmostEqual(por_id[('L', 'fw')], demanda, places=5)
                self.assertAlmostEqual(por_id[('ALT', 'fw')], demanda, places=5)

    def test_via_fora_da_tolerancia_gera_aviso_e_nenhuma_regra(self):
        """Nó via além de tol_m de qualquer nó da malha gera aviso e nenhuma regra."""
        arcs, _ = _cruzamento_4_bracos_metrico()
        via_longe = (150.0, 100.0)  # 50 m de C=(100, 100) e 50 m de L=(200, 100)
        restricoes = [
            {
                'relation_id': 901,
                'tipo': 'no_left_turn',
                'via_coord': via_longe,
                'de_coords': [(0.0, 100.0), via_longe],
                'para_coords': [via_longe, (150.0, 200.0)],
            }
        ]

        regras, avisos = regras_de_restricoes(restricoes, arcs, tol_m=TOL_VIA_PADRAO_M)
        self.assertEqual(regras, [])
        self.assertEqual(len(avisos), 1)
        self.assertIn('901', avisos[0])
        self.assertIn('via', avisos[0].lower())
        self.assertIn('tolerância', avisos[0].lower())

        # Tolerância mais estrita (5 m) rejeita deslocamento de 6 m
        via_6m = (106.0, 100.0)
        regras_estritas, avisos_estritos = regras_de_restricoes(
            [{
                'relation_id': 902,
                'tipo': 'no_left_turn',
                'via_coord': via_6m,
                'de_coords': [(0.0, 100.0), via_6m],
                'para_coords': [via_6m, (106.0, 200.0)],
            }],
            arcs,
            tol_m=5.0,
        )
        self.assertEqual(regras_estritas, [])
        self.assertEqual(len(avisos_estritos), 1)
        self.assertIn('902', avisos_estritos[0])

    def test_angulo_fora_da_tolerancia_gera_aviso_e_nenhuma_regra(self):
        """Vetor de chegada ou saída fora de tol_ang_graus gera aviso e nenhuma regra."""
        arcs, nos = _cruzamento_4_bracos_metrico()
        c = nos['C']
        self.assertEqual(TOL_ANG_PADRAO_GRAUS, 45.0)
        # Vetores diagonais ficam a 45° do braço ortogonal mais próximo (0°/90°/180°/270°): fora de uma tolerância explícita de 30° (o padrão do módulo é 45°, no qual a diagonal casaria)
        diag_d = 100.0 / math.sqrt(2.0)

        casos = [
            # Chegada a 45° (sudoeste -> C), saída exata para Norte
            (
                'de_fora',
                {
                    'relation_id': 911,
                    'tipo': 'no_left_turn',
                    'via_coord': c,
                    'de_coords': [(c[0] - diag_d, c[1] - diag_d), c],
                    'para_coords': [c, nos['N']],
                },
            ),
            # Chegada exata de Oeste, saída a 45° (C -> nordeste)
            (
                'para_fora',
                {
                    'relation_id': 912,
                    'tipo': 'no_left_turn',
                    'via_coord': c,
                    'de_coords': [nos['O'], c],
                    'para_coords': [c, (c[0] + diag_d, c[1] + diag_d)],
                },
            ),
            # only_straight_on com saída fora da tolerância NÃO deve proibir todos os arcos
            (
                'only_para_fora',
                {
                    'relation_id': 913,
                    'tipo': 'only_straight_on',
                    'via_coord': c,
                    'de_coords': [nos['O'], c],
                    'para_coords': [c, (c[0] + diag_d, c[1] + diag_d)],
                },
            ),
        ]

        for nome, restr in casos:
            with self.subTest(caso=nome):
                regras, avisos = regras_de_restricoes(
                    [restr], arcs, tol_ang_graus=30.0
                )
                self.assertEqual(regras, [])
                self.assertEqual(len(avisos), 1)
                self.assertIn(str(restr['relation_id']), avisos[0])
                self.assertIn('sem casamento', avisos[0].lower())

        # Desvio de 20° dentro do padrão tol_ang_graus=45° casa corretamente
        ang_20 = math.radians(20.0)
        regras_ok, avisos_ok = regras_de_restricoes(
            [{
                'relation_id': 914,
                'tipo': 'no_left_turn',
                'via_coord': c,
                'de_coords': [nos['O'], c],
                'para_coords': [c, (c[0] + 100.0 * math.sin(ang_20), c[1] + 100.0 * math.cos(ang_20))],
            }],
            arcs,
        )
        self.assertEqual(avisos_ok, [])
        self.assertEqual(len(regras_ok), 1)
        self.assertEqual(regras_ok[0]['para'], ('N', 'fw'))

    def test_entradas_vazias_e_tolerancias_invalidas(self):
        """Lista vazia devolve ([], []); tolerâncias inválidas levantam ValueError."""
        arcs, _ = _cruzamento_4_bracos_metrico()
        self.assertEqual(regras_de_restricoes([], arcs), ([], []))
        self.assertEqual(regras_de_restricoes(None, arcs), ([], []))

        for kw in (
            {'tol_m': -1.0},
            {'tol_m': float('nan')},
            {'tol_m': True},
            {'tol_ang_graus': -5.0},
            {'tol_ang_graus': float('inf')},
            {'tol_ang_graus': False},
        ):
            with self.subTest(kwargs=kw):
                with self.assertRaises(ValueError):
                    regras_de_restricoes([], arcs, **kw)


if __name__ == '__main__':
    unittest.main()
