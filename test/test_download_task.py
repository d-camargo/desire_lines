# coding=utf-8
"""Testes de `traffic/download_task.py` — `MalhaDownloadTask` (D1).

`run()` é chamado direto, sem gerenciador de tarefas, com `baixar_malha`
mockado.
"""

import os
import tempfile
import unittest
from unittest.mock import patch

from test.utilities import get_qgis_app

QGIS_APP = get_qgis_app()

from qgis.core import (
    QgsCoordinateTransformContext,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsVectorLayer,
)

from desire_lines.traffic import malha_gisbr, malha_osm, oficiais
from desire_lines.traffic.download_task import MalhaDownloadTask
from desire_lines.traffic.outputs import _create_field

RELATORIO = {'uf': 'MG', 'fontes': [], 'costura': {}, 'feicoes': 2}
RELATORIO_OSM = {
    'fonte': 'osm',
    'crs': 'EPSG:31983',
    'consolidacao': {
        'raio_m': 20.0,
        'nos_antes': 6,
        'nos_depois': 4,
        'arcos_antes': 4,
        'arcos_depois': 2,
        'grupos': 1,
    },
    'atributos': {
        'total': 2,
        'sem_lanes': 1,
        'sem_maxspeed': 2,
        'por_classe': {},
    },
    'feicoes': 2,
}


def _osm_line_layer():
    layer = QgsVectorLayer('LineString?crs=EPSG:31983', 'malha_osm', 'memory')
    _tipo_qgis = {'Integer': 'int', 'Integer64': 'int64', 'Real': 'double'}
    fields = [_create_field(n, _tipo_qgis.get(t, 'string'))
              for n, t in malha_osm.ESQUEMA_OSM.items()]
    layer.dataProvider().addAttributes(fields)
    layer.updateFields()

    feats = []
    for idx, pts in enumerate(([(0, 0), (100, 0)], [(100, 0), (100, 100)]), start=1):
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY(
            [QgsPointXY(x, y) for x, y in pts]))
        feat['link_id'] = idx
        feat['osm_way_id'] = 1000 + idx
        feat['fonte'] = 'osm'
        feat['name'] = f'Rua {idx}'
        feat['classe_funcional'] = 'primary'
        feat['lanes'] = 2 if idx == 1 else None
        feat['vel_livre'] = None
        feat['mao_unica'] = 1
        feats.append(feat)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    return layer


def _line_layer():
    layer = QgsVectorLayer('LineString?crs=EPSG:31983', 'malha', 'memory')
    esquema = dict(oficiais.ESQUEMA_PADRONIZADO)
    esquema.update(oficiais.ESQUEMA_ORIGEM)
    _tipo_qgis = {'Integer': 'int', 'Integer64': 'int64', 'Real': 'double'}
    fields = [_create_field(n, _tipo_qgis.get(t, 'string'))
              for n, t in esquema.items()]
    layer.dataProvider().addAttributes(fields)
    layer.updateFields()

    feats = []
    for pts in ([(0, 0), (100, 0)], [(100, 0), (100, 100)]):
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY(
            [QgsPointXY(x, y) for x, y in pts]))
        feat['tipo_segmento'] = 'pista_dupla'
        feat['src_tipo_segmento'] = 'oficial'
        feat['lanes'] = 2
        feat['src_lanes'] = 'padrao'
        feat['urbano'] = 1
        feat['src_urbano'] = 'oficial'
        feats.append(feat)
    layer.dataProvider().addFeatures(feats)
    layer.updateExtents()
    return layer


class MalhaDownloadTaskTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out_path = os.path.join(self.tmp.name, 'out.gpkg')
        self.limite = QgsGeometry.fromWkt('POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))')
        self.ctx = QgsCoordinateTransformContext()
        self.task = MalhaDownloadTask(
            'download MG', 'MG', None, None, ['dnit_snv'], self.limite,
            self.ctx, self.out_path, 'malha_gisbr_mg')

    def test_run_writes_table_to_gpkg_and_returns_true(self):
        """Sucesso: grava a tabela no GPKG e guarda tabela/uri/relatorio, sem camada."""
        with patch('desire_lines.traffic.malha_gisbr.baixar_malha',
                   return_value=(_line_layer(), dict(RELATORIO))) as mock_baixar:
            self.assertTrue(self.task.run())

        args, kwargs = mock_baixar.call_args
        self.assertEqual(args, ('MG',))
        self.assertIsNone(kwargs['bbox'])
        self.assertIsNone(kwargs['bbox_crs'])
        self.assertEqual(kwargs['ids_fontes'], ['dnit_snv'])
        self.assertIs(kwargs['limite'], self.limite)
        self.assertIs(kwargs['transform_context'], self.ctx)

        self.assertEqual(self.task.tabela, 'malha_gisbr_mg')
        self.assertEqual(self.task.uri,
                         self.out_path + '|layername=malha_gisbr_mg')
        self.assertEqual(self.task.relatorio, RELATORIO)
        self.assertIsNone(self.task.erro)
        self.assertFalse(self.task.cancelado)
        written = QgsVectorLayer(self.task.uri, 'w', 'ogr')
        self.assertTrue(written.isValid())
        self.assertEqual(written.featureCount(), 2)
        # (f) o GPKG gravado por download_task reabre com as 35 colunas e com os src_* preservados
        names = [n for n in written.fields().names() if n != 'fid']
        esperados = list(oficiais.ESQUEMA_PADRONIZADO.keys()) + list(oficiais.ESQUEMA_ORIGEM.keys())
        self.assertEqual(names, esperados)
        self.assertEqual(len(names), 35)
        for f in written.getFeatures():
            self.assertEqual(f['tipo_segmento'], 'pista_dupla')
            self.assertEqual(f['src_tipo_segmento'], 'oficial')
            self.assertEqual(f['lanes'], 2)
            self.assertEqual(f['src_lanes'], 'padrao')
            self.assertEqual(f['urbano'], 1)
            self.assertEqual(f['src_urbano'], 'oficial')
        # A task não guarda QgsVectorLayer para a thread principal (D1).
        self.assertFalse(any(isinstance(v, QgsVectorLayer)
                             for v in vars(self.task).values()))

    def test_feedback_forwards_progress_and_cancel_to_the_task(self):
        """O feedback adaptador repassa setProgress e isCanceled à task."""
        seen = {}

        def _baixar(uf, **kwargs):
            feedback = kwargs['feedback']
            feedback.setProgress(42)
            seen['progress'] = self.task.progress()
            seen['canceled_before'] = feedback.isCanceled()
            with patch.object(self.task, 'isCanceled', return_value=True):
                seen['canceled_after'] = feedback.isCanceled()
            return _line_layer(), dict(RELATORIO)

        with patch('desire_lines.traffic.malha_gisbr.baixar_malha',
                   side_effect=_baixar):
            self.assertTrue(self.task.run())
        self.assertAlmostEqual(seen['progress'], 42.0)
        self.assertFalse(seen['canceled_before'])
        self.assertTrue(seen['canceled_after'])

    def test_exception_fills_erro_and_returns_false(self):
        """Outra exceção vira `erro` e `False`, sem escapar do run()."""
        with patch('desire_lines.traffic.malha_gisbr.baixar_malha',
                   side_effect=RuntimeError('Malha DNIT: falhou')):
            self.assertFalse(self.task.run())
        self.assertEqual(self.task.erro, 'Malha DNIT: falhou')
        self.assertFalse(self.task.cancelado)
        self.assertIsNone(self.task.uri)
        self.assertFalse(os.path.exists(self.out_path))

    def test_download_cancelado_marks_cancelado(self):
        """`DownloadCancelado` marca `cancelado`, não `erro`, e devolve `False`."""
        with patch('desire_lines.traffic.malha_gisbr.baixar_malha',
                   side_effect=malha_gisbr.DownloadCancelado('cancelado')):
            self.assertFalse(self.task.run())
        self.assertTrue(self.task.cancelado)
        self.assertIsNone(self.task.erro)
        self.assertIsNone(self.task.uri)

    def test_finished_emits_concluida_with_the_task(self):
        """`finished(ok)` emite `concluida(self)`."""
        received = []
        self.task.concluida.connect(received.append)
        self.task.finished(False)
        self.assertEqual(len(received), 1)
        self.assertIs(received[0], self.task)

    def test_run_osm_mode_calls_baixar_malha_osm_and_writes_gpkg(self):
        """Modo 'osm': chama malha_osm.baixar_malha_osm e grava malha_osm_* no GPKG."""
        task = MalhaDownloadTask(
            'download OSM MG', 'MG', None, None, [], self.limite,
            self.ctx, self.out_path, 'malha_osm_mg',
            tipo_malha='osm', raio_consolidacao_m=15.0)
        with patch('desire_lines.traffic.malha_osm.baixar_malha_osm',
                   return_value=(_osm_line_layer(), dict(RELATORIO_OSM))) as mock_osm, \
             patch('desire_lines.traffic.malha_gisbr.baixar_malha') as mock_oficial:
            self.assertTrue(task.run())

        mock_oficial.assert_not_called()
        mock_osm.assert_called_once()
        kwargs = mock_osm.call_args.kwargs
        self.assertIs(kwargs['limite'], self.limite)
        self.assertIsNone(kwargs['bbox'])
        self.assertIsNone(kwargs['bbox_crs'])
        self.assertEqual(kwargs['raio_consolidacao_m'], 15.0)
        self.assertIs(kwargs['transform_context'], self.ctx)
        self.assertIsNotNone(kwargs['feedback'])

        self.assertEqual(task.tipo_malha, 'osm')
        self.assertEqual(task.tabela, 'malha_osm_mg')
        self.assertEqual(task.uri, self.out_path + '|layername=malha_osm_mg')
        self.assertEqual(task.relatorio, RELATORIO_OSM)
        self.assertIsNone(task.erro)
        self.assertFalse(task.cancelado)

        written = QgsVectorLayer(task.uri, 'w', 'ogr')
        self.assertTrue(written.isValid())
        self.assertEqual(written.featureCount(), 2)
        names = [n for n in written.fields().names() if n != 'fid']
        self.assertEqual(names, list(malha_osm.ESQUEMA_OSM.keys()))
        self.assertFalse(any(isinstance(v, QgsVectorLayer)
                             for v in vars(task).values()))

    def test_run_osm_mode_cancel_and_error(self):
        """No modo 'osm', DownloadCancelado marca cancelado e exceção preenche erro."""
        task_cancel = MalhaDownloadTask(
            'download OSM', 'MG', None, None, [], self.limite,
            self.ctx, self.out_path, 'malha_osm_mg', tipo_malha='osm')
        with patch('desire_lines.traffic.malha_osm.baixar_malha_osm',
                   side_effect=malha_osm.DownloadCancelado('cancelado')):
            self.assertFalse(task_cancel.run())
        self.assertTrue(task_cancel.cancelado)
        self.assertIsNone(task_cancel.erro)

        task_err = MalhaDownloadTask(
            'download OSM', 'MG', None, None, [], self.limite,
            self.ctx, self.out_path, 'malha_osm_mg', tipo_malha='osm')
        with patch('desire_lines.traffic.malha_osm.baixar_malha_osm',
                   side_effect=RuntimeError('OSM/Overpass: timeout')):
            self.assertFalse(task_err.run())
        self.assertFalse(task_err.cancelado)
        self.assertEqual(task_err.erro, 'OSM/Overpass: timeout')

    def test_invalid_tipo_malha_raises_value_error(self):
        """tipo_malha fora de ('oficial', 'osm') levanta ValueError."""
        with self.assertRaises(ValueError):
            MalhaDownloadTask(
                'download', 'MG', None, None, [], self.limite,
                self.ctx, self.out_path, 'malha_x', tipo_malha='desconhecido')


if __name__ == '__main__':
    unittest.main()
