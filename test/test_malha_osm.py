# coding=utf-8
"""Testes da borda QGIS para download da malha urbana OSM (traffic/malha_osm.py).

Usa dublês dos módulos do GISBR (``gisbr.core.connectors.osm`` e
``gisbr.core.osm_topologia``) injetados em ``sys.modules``, sem acesso de rede.
"""

import inspect
import json
import os
from pathlib import Path
import tempfile
import time
import types
import unittest
from unittest.mock import MagicMock, patch

from test.utilities import get_qgis_app

QGIS_APP = get_qgis_app()

from qgis.core import (
    NULL,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCoordinateTransformContext,
    QgsGeometry,
    QgsPointXY,
    QgsProject,
)

from desire_lines.traffic import malha_osm
from desire_lines.traffic.malha_gisbr import DownloadCancelado
from desire_lines.traffic.malha_osm import (
    ESQUEMA_OSM,
    OVERPASS_CACHE_TTL_DIAS,
    baixar_malha_osm,
)
from desire_lines.traffic.network import build_network
from desire_lines.traffic.params import CAPACIDADE_POR_FAIXA_CLASSE, PADRAO_POR_CLASSE

UTM = QgsCoordinateReferenceSystem('EPSG:32723')
SIRGAS = QgsCoordinateReferenceSystem('EPSG:4674')
E0, N0 = 500000.0, 7800000.0

_ONEWAY_DIRETO = {'yes', 'true', '1'}
_ONEWAY_INVERSO = {'-1', 'reverse'}
_ONEWAY_AMBOS = {'no', 'false', '0'}
_HIGHWAY_VEICULAR = {
    'motorway', 'motorway_link', 'trunk', 'trunk_link', 'primary',
    'primary_link', 'secondary', 'secondary_link', 'tertiary',
    'tertiary_link', 'unclassified', 'residential', 'living_street',
    'service', 'road', 'track',
}


def _utm_para_4674(x, y):
    tx = QgsCoordinateTransform(UTM, SIRGAS, QgsProject.instance())
    pt = tx.transform(QgsPointXY(E0 + x, N0 + y))
    return (pt.x(), pt.y())


def _fake_sentido(arco):
    """Espelho de ``gisbr.core.osm_topologia.sentido``."""
    oneway = str(arco.get('oneway') or '').strip().lower()
    if oneway in _ONEWAY_DIRETO:
        return 'direto'
    if oneway in _ONEWAY_INVERSO:
        return 'inverso'
    if oneway in _ONEWAY_AMBOS:
        return 'ambos'
    junction = str(arco.get('junction') or '').strip().lower()
    highway = str(arco.get('highway') or '').strip().lower()
    if junction in ('roundabout', 'circular') or highway == 'motorway':
        return 'direto'
    return 'ambos'


def _fake_constroi_arcos(ways, nodes_dict):
    """Espelho fiel de ``gisbr.core.osm_topologia.constroi_arcos`` para testes."""
    contagem = {}
    n_orfaos = 0
    ways_filtrados = []
    for way in ways:
        nos = []
        for nid in (way.get('nodes') or []):
            if nid in nodes_dict:
                nos.append(nid)
            else:
                n_orfaos += 1
        ways_filtrados.append((way, nos))
        for nid in nos:
            contagem[nid] = contagem.get(nid, 0) + 1

    arcos = []
    descartados = {}
    arc_id = 1
    for way, nos in ways_filtrados:
        if len(nos) < 2:
            continue
        tags = way.get('tags') or {}
        hw = str(tags.get('highway') or '')
        if hw == 'construction':
            descartados[hw] = descartados.get(hw, 0) + 1
            continue
        veicular = hw in _HIGHWAY_VEICULAR
        pedestre = hw in ('footway', 'pedestrian') or veicular

        quebras = {0, len(nos) - 1}
        for i, nid in enumerate(nos):
            if contagem.get(nid, 0) >= 2:
                quebras.add(i)
        quebras_ord = sorted(quebras)

        seq = 0
        for idx in range(len(quebras_ord) - 1):
            seg = nos[quebras_ord[idx]:quebras_ord[idx + 1] + 1]
            if len(seg) < 2:
                continue
            arcos.append({
                'arc_id': arc_id,
                'way_id': way.get('id'),
                'seq': seq,
                'from_node': seg[0],
                'to_node': seg[-1],
                'nodes': seg,
                'coords': [nodes_dict[n] for n in seg],
                'highway': hw,
                'name': str(tags.get('name') or ''),
                'oneway': str(tags.get('oneway') or ''),
                'junction': str(tags.get('junction') or ''),
                'maxspeed': str(tags.get('maxspeed') or ''),
                'bridge': '',
                'tunnel': '',
                'layer': '',
                'veicular': veicular,
                'pedestre': pedestre,
            })
            arc_id += 1
            seq += 1
    return arcos, n_orfaos, descartados


class _FakeOverpassError(Exception):
    pass


def _mock_gisbr_osm(payload=None, fetch_side_effect=None):
    """Injeta módulos falsos ``gisbr.core.connectors.osm`` e ``gisbr.core.osm_topologia``."""
    osm_mod = types.ModuleType('gisbr.core.connectors.osm')
    osm_mod.OverpassError = _FakeOverpassError

    mock_fetch = MagicMock()
    if fetch_side_effect is not None:
        mock_fetch.side_effect = fetch_side_effect
    else:
        mock_fetch.return_value = payload
    osm_mod.fetch_overpass_json = mock_fetch

    def _load_cache(cache_path):
        p = Path(cache_path)
        if not p.exists():
            return None
        try:
            data = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or 'elements' not in data:
            return None
        return data

    def _save_cache(data, cache_path):
        p = Path(cache_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return p

    osm_mod.load_overpass_cache = MagicMock(side_effect=_load_cache)
    osm_mod.save_overpass_cache = MagicMock(side_effect=_save_cache)

    topo_mod = types.ModuleType('gisbr.core.osm_topologia')
    topo_mod.constroi_arcos = MagicMock(side_effect=_fake_constroi_arcos)
    topo_mod.sentido = MagicMock(side_effect=_fake_sentido)

    modules = {
        'gisbr': types.ModuleType('gisbr'),
        'gisbr.core': types.ModuleType('gisbr.core'),
        'gisbr.core.connectors': types.ModuleType('gisbr.core.connectors'),
        'gisbr.core.connectors.osm': osm_mod,
        'gisbr.core.osm_topologia': topo_mod,
    }
    mocks = {
        'osm': osm_mod,
        'topo': topo_mod,
        'fetch': mock_fetch,
        'load_cache': osm_mod.load_overpass_cache,
        'save_cache': osm_mod.save_overpass_cache,
        'constroi_arcos': topo_mod.constroi_arcos,
        'sentido': topo_mod.sentido,
        'OverpassError': _FakeOverpassError,
    }
    return patch.dict('sys.modules', modules), mocks


def _payload_urbano_sintetico():
    """Payload Overpass sintético com cruzamento de pistas duplas, oneway=-1,
    via sem tags, passarela não-veicular e via fora do polígono de limite.
    """
    nos_utm = {
        # Cruzamento de pistas duplas: 4 junções num quadrado 15 m x 15 m
        1: (-7.5, 7.5),
        2: (7.5, 7.5),
        3: (-7.5, -7.5),
        4: (7.5, -7.5),
        # 4 aproximações externas (100 m do centro)
        10: (-100.0, -7.5),
        11: (100.0, -7.5),
        20: (100.0, 7.5),
        21: (-100.0, 7.5),
        30: (-7.5, 100.0),
        31: (-7.5, -100.0),
        40: (7.5, -100.0),
        41: (7.5, 100.0),
        # Via oneway=-1 (com lanes e maxspeed explícitos)
        50: (200.0, 0.0),
        51: (400.0, 0.0),
        # Via secundária mão dupla sem lanes e com maxspeed=BR:urban (não numérico)
        61: (400.0, 200.0),
        # Calçadão não-veicular (footway)
        70: (200.0, 100.0),
        71: (250.0, 100.0),
        # Via veicular fora do polígono de limite (mas dentro do bbox do limite em L)
        80: (300.0, 400.0),
        81: (450.0, 400.0),
    }
    elements = []
    for nid, (x, y) in nos_utm.items():
        lon, lat = _utm_para_4674(x, y)
        elements.append({'type': 'node', 'id': nid, 'lon': lon, 'lat': lat})

    ways = [
        # 4 ways formando cruzamento de pistas duplas (8 aproximações + 4 arcos internos = 12 arcos)
        {
            'type': 'way',
            'id': 100,
            'nodes': [10, 3, 4, 11],
            'tags': {'highway': 'primary', 'name': 'Av. Leste', 'oneway': 'yes', 'lanes': '2', 'maxspeed': '60'},
        },
        {
            'type': 'way',
            'id': 101,
            'nodes': [20, 2, 1, 21],
            'tags': {'highway': 'primary', 'name': 'Av. Oeste', 'oneway': 'yes', 'lanes': '2', 'maxspeed': '60'},
        },
        {
            'type': 'way',
            'id': 102,
            'nodes': [30, 1, 3, 31],
            'tags': {'highway': 'primary', 'name': 'Av. Sul', 'oneway': 'yes', 'lanes': '2', 'maxspeed': '60'},
        },
        {
            'type': 'way',
            'id': 103,
            'nodes': [40, 4, 2, 41],
            'tags': {'highway': 'primary', 'name': 'Av. Norte', 'oneway': 'yes', 'lanes': '2', 'maxspeed': '60'},
        },
        # Via oneway=-1 (geometria invertida, mao_unica=1)
        {
            'type': 'way',
            'id': 200,
            'nodes': [50, 51],
            'tags': {'highway': 'secondary', 'name': 'Rua Contramão', 'oneway': '-1', 'lanes': '2', 'maxspeed': '50'},
        },
        # Via mão dupla sem lanes e maxspeed não numérico -> NULL na camada
        {
            'type': 'way',
            'id': 300,
            'nodes': [51, 61],
            'tags': {'highway': 'tertiary', 'name': 'Rua Sem Dados', 'maxspeed': 'BR:urban'},
        },
        # Via não veicular (footway) -> filtrada
        {
            'type': 'way',
            'id': 400,
            'nodes': [70, 71],
            'tags': {'highway': 'footway', 'name': 'Calçadão'},
        },
        # Via veicular fora do polígono em L -> filtrada pelo limite
        {
            'type': 'way',
            'id': 500,
            'nodes': [80, 81],
            'tags': {'highway': 'residential', 'name': 'Rua Fora'},
        },
    ]
    elements.extend(ways)
    return {'version': 0.6, 'elements': elements}


def _poligono_em_l_4674():
    """Polígono em L em EPSG:4674 cobrindo [-150..500]x[-150..250] e [-150..150]x[250..500].

    A via 500 em (300..450, 400) cai dentro do bbox do L, mas fora do polígono.
    """
    pts_utm = [
        (-150.0, -150.0),
        (500.0, -150.0),
        (500.0, 250.0),
        (150.0, 250.0),
        (150.0, 500.0),
        (-150.0, 500.0),
        (-150.0, -150.0),
    ]
    poly = QgsGeometry.fromPolygonXY([[QgsPointXY(E0 + x, N0 + y) for x, y in pts_utm]])
    poly.transform(QgsCoordinateTransform(UTM, SIRGAS, QgsProject.instance()))
    return poly


class TestBaixarMalhaOsm(unittest.TestCase):
    """Testes de ``malha_osm.baixar_malha_osm`` com GISBR substituído."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_campos_contagens_consolidacao_e_filtro_limite(self):
        """Valida camada, esquema, filtro pelo limite, consolidação antes/depois e build_network."""
        payload = _payload_urbano_sintetico()
        limite = _poligono_em_l_4674()
        p, mocks = _mock_gisbr_osm(payload=payload)

        with p:
            camada, rel = baixar_malha_osm(
                limite=limite,
                raio_consolidacao_m=20.0,
                cache_dir=self.tmp.name,
            )

        # Camada válida, em CRS métrico (mesma convenção de malha_gisbr.baixar_malha)
        self.assertTrue(camada.isValid())
        self.assertTrue(camada.crs().isValid())
        self.assertFalse(camada.crs().isGeographic())
        self.assertEqual(camada.crs().authid(), rel['crs'])
        self.assertEqual(camada.fields().names(), list(ESQUEMA_OSM.keys()))

        # Contagens:
        # 12 arcos do cruzamento + way 200 (1) + way 300 (1) + way 400 (1 footway) + way 500 (1 fora) = 16 arcos
        # Veiculares: 15 (1 não-veicular excluído)
        # Dentro do limite em L: 14 (1 fora do limite excluído)
        # Consolidação do cruzamento: 15 nós -> 12 nós (4 junções colapsam em 1), 14 arcos -> 10 arcos
        self.assertEqual(rel['arcos_total'], 16)
        self.assertEqual(rel['arcos_nao_veiculares'], 1)
        self.assertEqual(rel['fora_do_limite'], 1)

        cons = rel['consolidacao']
        self.assertEqual(cons['raio_m'], 20.0)
        self.assertEqual(cons['nos_antes'], 15)
        self.assertEqual(cons['nos_depois'], 12)
        self.assertEqual(cons['arcos_antes'], 14)
        self.assertEqual(cons['arcos_depois'], 10)
        self.assertEqual(rel['feicoes'], 10)
        self.assertEqual(camada.featureCount(), 10)

        feats = list(camada.getFeatures())
        way_ids = {f['osm_way_id'] for f in feats}
        self.assertNotIn(400, way_ids)  # footway excluído
        self.assertNotIn(500, way_ids)  # fora do polígono L excluído
        self.assertTrue(all(f['fonte'] == 'osm' for f in feats))

        # Way 200 (oneway=-1): mao_unica=1, lanes=2, vel_livre=50.0, geometria invertida (x decresce)
        f200 = next(f for f in feats if f['osm_way_id'] == 200)
        self.assertEqual(f200['classe_funcional'], 'secondary')
        self.assertEqual(f200['name'], 'Rua Contramão')
        self.assertEqual(f200['mao_unica'], 1)
        self.assertEqual(f200['lanes'], 2)
        self.assertAlmostEqual(f200['vel_livre'], 50.0)
        pts200 = f200.geometry().asPolyline()
        self.assertGreater(pts200[0].x(), pts200[-1].x())

        # Way 300 (sem lanes e maxspeed='BR:urban'): lanes e vel_livre ficam NULL, mao_unica=0
        f300 = next(f for f in feats if f['osm_way_id'] == 300)
        self.assertEqual(f300['classe_funcional'], 'tertiary')
        self.assertEqual(f300['mao_unica'], 0)
        self.assertIn(f300['lanes'], (None, NULL))
        self.assertIn(f300['vel_livre'], (None, NULL))

        # Relatório de atributos e tempos
        self.assertEqual(rel['atributos']['total'], 10)
        self.assertEqual(rel['atributos']['sem_lanes'], 1)
        self.assertEqual(rel['atributos']['sem_maxspeed'], 1)
        for fase in ('download', 'topologia', 'filtro', 'consolidacao', 'camada', 'total'):
            self.assertIn(fase, rel['tempos_s'])
            self.assertGreaterEqual(rel['tempos_s'][fase], 0.0)

        # Integração direta da camada com network.build_network (proveniência oficial vs padrao)
        arcs = build_network(list(camada.getFeatures()))
        # 9 links mão única (8 aproximações + way 200) + 1 link mão dupla (way 300 -> 2 arcos) = 11 arcos
        self.assertEqual(len(arcs), 11)
        self.assertTrue(all(a.scope == 'urbano' for a in arcs))
        arcs_tert = [a for a in arcs if a.params['classe_funcional'] == 'tertiary']
        self.assertEqual(len(arcs_tert), 2)
        self.assertEqual(arcs_tert[0].sources['lanes'], 'padrao')
        self.assertEqual(arcs_tert[0].sources['vel_livre'], 'padrao')
        self.assertEqual(arcs_tert[0].params['lanes'], PADRAO_POR_CLASSE['tertiary']['lanes'])
        self.assertAlmostEqual(
            arcs_tert[0].capacity,
            CAPACIDADE_POR_FAIXA_CLASSE['tertiary'] * PADRAO_POR_CLASSE['tertiary']['lanes'],
        )
        arcs_sec = [a for a in arcs if a.params['classe_funcional'] == 'secondary']
        self.assertEqual(len(arcs_sec), 1)
        self.assertEqual(arcs_sec[0].sources['lanes'], 'oficial')
        self.assertEqual(arcs_sec[0].sources['vel_livre'], 'oficial')

        # GISBR foi chamado com o bbox do limite
        mocks['fetch'].assert_called_once()
        mocks['constroi_arcos'].assert_called_once()

    def test_cache_por_hash_do_bbox_e_ttl_30_dias(self):
        """Cache por hash do bbox reutiliza payload por até 30 dias e reconsulta após expirar."""
        payload = _payload_urbano_sintetico()
        bbox_utm = (E0 - 150.0, N0 - 150.0, E0 + 500.0, N0 + 500.0)
        p, mocks = _mock_gisbr_osm(payload=payload)

        with p:
            # 1ª chamada: consulta Overpass e grava cache
            _, rel1 = baixar_malha_osm(
                bbox=bbox_utm,
                bbox_crs='EPSG:32723',
                cache_dir=self.tmp.name,
            )
            self.assertEqual(mocks['fetch'].call_count, 1)
            self.assertEqual(rel1['cache']['origem'], 'overpass')
            self.assertEqual(rel1['cache']['ttl_dias'], OVERPASS_CACHE_TTL_DIAS)
            cache_path = Path(rel1['cache']['caminho'])
            self.assertTrue(cache_path.exists())

            # 2ª chamada com o mesmo bbox: lê do cache sem chamar Overpass
            _, rel2 = baixar_malha_osm(
                bbox=bbox_utm,
                bbox_crs='EPSG:32723',
                cache_dir=self.tmp.name,
            )
            self.assertEqual(mocks['fetch'].call_count, 1)
            self.assertEqual(rel2['cache']['origem'], 'cache')
            self.assertEqual(rel2['cache']['caminho'], str(cache_path))

            # Bbox diferente -> hash diferente -> chama Overpass de novo
            bbox_outro = (E0 - 200.0, N0 - 200.0, E0 + 600.0, N0 + 600.0)
            _, rel3 = baixar_malha_osm(
                bbox=bbox_outro,
                bbox_crs='EPSG:32723',
                cache_dir=self.tmp.name,
            )
            self.assertEqual(mocks['fetch'].call_count, 2)
            self.assertNotEqual(rel3['cache']['caminho'], str(cache_path))

            # Expirando o cache (> 30 dias): reconsulta Overpass
            antigo = time.time() - (OVERPASS_CACHE_TTL_DIAS + 2) * 86400
            os.utime(cache_path, (antigo, antigo))
            _, rel4 = baixar_malha_osm(
                bbox=bbox_utm,
                bbox_crs='EPSG:32723',
                cache_dir=self.tmp.name,
            )
            self.assertEqual(mocks['fetch'].call_count, 3)
            self.assertEqual(rel4['cache']['origem'], 'overpass')

            # Cache expirado + OverpassError -> fallback para cache expirado com aviso
            os.utime(cache_path, (antigo, antigo))
            mocks['fetch'].side_effect = mocks['OverpassError']('504 Gateway Timeout')
            feedback = MagicMock()
            feedback.isCanceled.return_value = False
            camada_fb, rel5 = baixar_malha_osm(
                bbox=bbox_utm,
                bbox_crs='EPSG:32723',
                cache_dir=self.tmp.name,
                feedback=feedback,
            )
            self.assertTrue(camada_fb.isValid())
            self.assertEqual(rel5['cache']['origem'], 'cache_expirado')
            self.assertTrue(feedback.pushWarning.called)

    def test_overpass_erro_sem_cache_levanta_runtime_error(self):
        """Falha do Overpass sem cache local levanta RuntimeError claro."""
        p, mocks = _mock_gisbr_osm(
            fetch_side_effect=_FakeOverpassError('servidor indisponível'),
        )
        with p:
            with self.assertRaises(RuntimeError) as ctx:
                baixar_malha_osm(
                    bbox=(-44.0, -20.0, -43.9, -19.9),
                    cache_dir=self.tmp.name,
                )
        self.assertIn('Overpass', str(ctx.exception))
        self.assertIn('servidor indisponível', str(ctx.exception))

    def test_gisbr_sem_modulos_osm_levanta_erro_claro(self):
        """Ausência do GisBR ou dos módulos OSM levanta RuntimeError explicativo."""
        # 1. GisBR completamente ausente
        with patch.dict(
            'sys.modules',
            {
                'gisbr': None,
                'gisbr.core': None,
                'gisbr.core.connectors': None,
                'gisbr.core.connectors.osm': None,
                'gisbr.core.osm_topologia': None,
            },
        ):
            with self.assertRaises(RuntimeError) as ctx:
                baixar_malha_osm(bbox=(-44.0, -20.0, -43.9, -19.9), cache_dir=self.tmp.name)
            msg = str(ctx.exception)
            self.assertIn('GisBR', msg)
            self.assertIn('https://github.com/d-camargo/gisbr', msg)

        # 2. GisBR presente, mas sem gisbr.core.osm_topologia
        with patch.dict(
            'sys.modules',
            {
                'gisbr': types.ModuleType('gisbr'),
                'gisbr.core': types.ModuleType('gisbr.core'),
                'gisbr.core.connectors': types.ModuleType('gisbr.core.connectors'),
                'gisbr.core.connectors.osm': types.ModuleType('gisbr.core.connectors.osm'),
                'gisbr.core.osm_topologia': None,
            },
        ):
            with self.assertRaises(RuntimeError) as ctx:
                baixar_malha_osm(bbox=(-44.0, -20.0, -43.9, -19.9), cache_dir=self.tmp.name)
            msg = str(ctx.exception)
            self.assertIn('osm_topologia', msg)
            self.assertIn('GisBR', msg)

    def test_cancelamento_levanta_download_cancelado(self):
        """feedback.isCanceled() == True levanta DownloadCancelado."""
        payload = _payload_urbano_sintetico()
        p, mocks = _mock_gisbr_osm(payload=payload)

        # Cancelado logo no início: nem chama Overpass
        fb_inicio = MagicMock()
        fb_inicio.isCanceled.return_value = True
        with p:
            with self.assertRaises(DownloadCancelado):
                baixar_malha_osm(
                    bbox=(-44.0, -20.0, -43.9, -19.9),
                    feedback=fb_inicio,
                    cache_dir=self.tmp.name,
                )
        mocks['fetch'].assert_not_called()

        # Cancelado no meio (após download, antes da topologia)
        fb_meio = MagicMock()
        fb_meio.isCanceled.side_effect = [False, False, False, True]
        with p:
            with self.assertRaises(DownloadCancelado):
                baixar_malha_osm(
                    bbox=(-44.0, -20.0, -43.9, -19.9),
                    feedback=fb_meio,
                    cache_dir=self.tmp.name,
                )

    def test_validacao_parametros_e_thread_safety(self):
        """Sem limite nem bbox -> ValueError; sem QgsProject.instance() no corpo."""
        p, _ = _mock_gisbr_osm(payload={'version': 0.6, 'elements': []})
        with p:
            with self.assertRaises(ValueError):
                baixar_malha_osm(cache_dir=self.tmp.name)

            # transform_context explícito funciona sem tocar o projeto
            ctx = QgsCoordinateTransformContext()
            camada, rel = baixar_malha_osm(
                bbox=(-44.0, -20.0, -43.9, -19.9),
                transform_context=ctx,
                cache_dir=self.tmp.name,
            )
            self.assertTrue(camada.isValid())
            self.assertEqual(camada.featureCount(), 0)
            self.assertEqual(rel['feicoes'], 0)

        src = inspect.getsource(malha_osm.baixar_malha_osm)
        self.assertNotIn('QgsProject.instance()', src)


if __name__ == '__main__':
    unittest.main()
