# coding=utf-8
"""Dialog test.

.. note:: This program is free software; you can redistribute it and/or modify
     it under the terms of the GNU General Public License as published by
     the Free Software Foundation; either version 2 of the License, or
     (at your option) any later version.

"""

__author__ = 'dg.camargo@proton.me'
__date__ = '2024-07-13'
__copyright__ = 'Copyright 2024, Diego Camargo'

import os
import shutil
import tempfile
import unittest
from unittest.mock import patch, MagicMock

from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QFont
from qgis.PyQt.QtWidgets import QDialogButtonBox, QDialog, QScrollArea, QApplication

from desire_lines.traffic_panel import HighwayPanel, UrbanPanel
from desire_lines.traffic import assignment, network
from desire_lines.traffic import params as traffic_params

from .utilities import get_qgis_app
QGIS_APP = get_qgis_app()

# Two links forming an L, in a metric CRS, with a centroid near each end.
ROADS = [
    {'id': 1, 'geometry': [(0, 0), (100, 0)]},
    {'id': 2, 'geometry': [(100, 0), (100, 100)]},
]
CENTROIDS = [(0.0, 1.0), (100.0, 99.0)]


class _PanelTestBase(unittest.TestCase):
    """Fixtures and helpers shared by the Highway and Urban panel tests (#31)."""

    PANEL_CLS = HighwayPanel
    # Output-table prefix of the panel under test ('' highway, 'urb_' urban).
    PREF = ''

    def setUp(self):
        """Runs before each test."""
        self.dialog = self.PANEL_CLS(None)
        self.addCleanup(sip.delete, self.dialog)

    # --- D1/D2/D9: download button and source list ---------------------------

    RELATORIO = {
        'uf': 'MG', 'bbox_4674': (1.0, 2.0, 3.0, 4.0), 'crs': 'EPSG:31983',
        'fontes': [{'id': 'dnit_snv', 'nome': 'Malha DNIT', 'baixadas': 3,
                    'nulas': 0, 'fora_do_recorte': 0, 'limpeza': {},
                    'removidas_inteiras': 0, 'aparadas': 0,
                    'metros_removidos': 0.0, 'linhas': 3, 'vazia': False}],
        'costura': {'no_no': 0, 't': 0, 'total': 0, 'costuradas': 0},
        'feicoes': 3,
    }

    def _run_download_to_task(self, mock_fontes, sources=None):
        """Call run_download with addTask mocked; return the task and the mock app (D1)."""
        mock_fontes.return_value = sources or [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic_panel.QgsApplication') as mock_app:
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')
            self.dialog.run_download()
            button_enabled = self.dialog.taDownloadNetwork.isEnabled()
        add_task = mock_app.taskManager.return_value.addTask
        add_task.assert_called_once()
        return add_task.call_args[0][0], button_enabled

    def _finish_task(self, task, baixar_kwargs):
        """Run the task inline (no task manager) and emit finished, with iface mocked (D1)."""
        from qgis.core import QgsProject, QgsVectorLayer
        loaded = []

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            QgsProject.instance().addMapLayers([lyr])
            self.addCleanup(
                lambda: QgsProject.instance().removeMapLayers([lyr.id()]))
            loaded.append(lyr)
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic.malha_gisbr.baixar_malha',
                   **baixar_kwargs) as mock_baixar:
            ok = task.run()
            task.finished(ok)
            button_enabled = self.dialog.taDownloadNetwork.isEnabled()
        return ok, mock_baixar, loaded, button_enabled

    def _done_task(self, **kwargs):
        from types import SimpleNamespace
        fields = {'cancelado': False, 'erro': None, 'uri': None,
                  'tabela': 'malha_gisbr_mg', 'relatorio': None}
        fields.update(kwargs)
        return SimpleNamespace(**fields)

    # --- Issue #12: urban OSM download mode ---------------------------------

    RELATORIO_OSM = {
        'fonte': 'osm',
        'bbox_4674': (-44.0, -20.0, -43.9, -19.9),
        'crs': 'EPSG:31983',
        'consolidacao': {
            'raio_m': 20.0,
            'nos_antes': 120,
            'nos_depois': 95,
            'arcos_antes': 180,
            'arcos_depois': 160,
            'grupos': 12,
        },
        'atributos': {
            'total': 160,
            'sem_lanes': 14,
            'sem_maxspeed': 22,
            'por_classe': {},
        },
        'feicoes': 160,
        'tempos_s': {
            'download': 1.2,
            'topologia': 0.3,
            'filtro': 0.1,
            'consolidacao': 0.4,
            'camada': 0.2,
            'total': 2.2,
        },
    }

    # --- D1/D4: metric working CRS ------------------------------------------

    # Sioux Falls area (UTM zone 14N): an L of two links and a centroid near
    # each end, all in EPSG:4326.
    GEO_LINES = [
        [(-96.770, 43.610), (-96.760, 43.610)],
        [(-96.760, 43.610), (-96.760, 43.620)],
    ]
    GEO_CENTROIDS = [(-96.7701, 43.6101), (-96.7601, 43.6199)]

    @staticmethod
    def _point_layer(authid, points):
        """Memory Point layer in ``authid`` with integer field ``id``."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        layer = QgsVectorLayer(
            'Point?crs={}&field=id:integer'.format(authid), 'centroids', 'memory')
        feats = []
        for zid, x, y in points:
            feat = QgsFeature(layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat['id'] = zid
            feats.append(feat)
        layer.dataProvider().addFeatures(feats)
        layer.updateExtents()
        return layer

    @staticmethod
    def _line_layer(authid, lines):
        """Memory LineString layer in ``authid`` with one feature per line."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        layer = QgsVectorLayer('LineString?crs={}'.format(authid), 'roads', 'memory')
        feats = []
        for line in lines:
            feat = QgsFeature()
            feat.setGeometry(QgsGeometry.fromPolylineXY(
                [QgsPointXY(x, y) for x, y in line]))
            feats.append(feat)
        layer.dataProvider().addFeatures(feats)
        layer.updateExtents()
        return layer

    @staticmethod
    def _to_crs(points, src, dst):
        from qgis.core import (QgsCoordinateReferenceSystem,
                               QgsCoordinateTransform, QgsPointXY, QgsProject)
        xform = QgsCoordinateTransform(QgsCoordinateReferenceSystem(src),
                                       QgsCoordinateReferenceSystem(dst),
                                       QgsProject.instance())
        return [(p.x(), p.y()) for p in
                (xform.transform(QgsPointXY(x, y)) for x, y in points)]

    def _run_assignment_with_gap(self, final_gap, gap_tol, method_index=4):
        """Roda run_assignment numa rede mínima com o gap final dublado em `final_gap`."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer
        from desire_lines.traffic import assignment as assignment_mod

        road_layer = self._line_layer('EPSG:32614', [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ])
        cent_layer = QgsVectorLayer('Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
        c_feats = []
        for zid, (x, y) in [(1, (700000.0, 4830005.0)), (2, (700100.0, 4830050.0))]:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        matrix_layer = QgsVectorLayer('None?field=origem:int&field=destino:int&field=fluxo:double', 'od', 'memory')
        m_feat = QgsFeature(matrix_layer.fields())
        m_feat.setAttribute('origem', 1)
        m_feat.setAttribute('destino', 2)
        m_feat.setAttribute('fluxo', 100.0)
        matrix_layer.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers([road_layer.id(), cent_layer.id(), matrix_layer.id()]))

        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(road_layer)
        self.dialog.taCentroidsCombo.setLayer(cent_layer)
        self.dialog.taZoneIdField.setField('zone_id')
        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('origem')
        self.dialog.taDestField.setField('destino')
        self.dialog.taValueField.setField('fluxo')
        self.dialog.taMethod.setCurrentIndex(method_index)
        self.dialog.taGapTol.setValue(gap_tol)

        published_layers = []

        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published_layers.append(layer)
            return layer

        self.dialog._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in published_layers]))

        real_assign = assignment_mod.assign

        def falso_assign(*args, **kwargs):
            flows, historico, stats = real_assign(*args, **kwargs)
            stats['gap'] = final_gap
            return flows, historico, stats

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch.object(assignment_mod, 'assign', falso_assign):
            self.dialog.run_assignment()

    def _create_calib_assign_layer(self, crs='EPSG:31983', with_volume=True):
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        fields_def = 'field=link_id:string'
        if with_volume:
            fields_def += '&field=volume:double'
        layer = QgsVectorLayer('LineString?crs={}&{}'.format(crs, fields_def), 'assign_layer', 'memory')
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(500000.0, 7400000.0),
            QgsPointXY(501000.0, 7400000.0),
        ]))
        feat['link_id'] = 'L1'
        if with_volume:
            feat['volume'] = 500.0
        layer.dataProvider().addFeatures([feat])
        layer.updateExtents()
        return layer

    def _create_calib_posts_layer(self, crs='EPSG:31983', count=500.0):
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        layer = QgsVectorLayer('Point?crs={}&field=contagem:double&field=posto_id:string'.format(crs), 'posts_layer', 'memory')
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(500500.0, 7400050.0)))
        feat['contagem'] = count
        feat['posto_id'] = 'P1'
        layer.dataProvider().addFeatures([feat])
        layer.updateExtents()
        return layer

    # --- D5: export calibrated OD matrix button in calibration tab ----------

    @staticmethod
    def _create_od_matrix_layer(rows, fields=('orig_id', 'dest_id', 'demanda_h')):
        """Create an in-memory no-geometry OD matrix layer with given field names."""
        from qgis.core import QgsFeature, QgsVectorLayer
        o_fld, d_fld, v_fld = fields
        uri = f'None?field={o_fld}:int&field={d_fld}:int&field={v_fld}:double'
        layer = QgsVectorLayer(uri, 'od_matrix', 'memory')
        feats = []
        for o_val, d_val, v_val in rows:
            feat = QgsFeature(layer.fields())
            feat.setAttribute(o_fld, o_val)
            feat.setAttribute(d_fld, d_val)
            if v_val is not None:
                feat.setAttribute(v_fld, v_val)
            feats.append(feat)
        layer.dataProvider().addFeatures(feats)
        return layer

    # --- D3, D5 (ODME): UI widgets, enabling rule and run_odme() ------------

    @staticmethod
    def _create_sioux_falls_centroids_layer(crs_auth='EPSG:32614'):
        """Create an in-memory point layer with the 24 Sioux Falls centroids."""
        from qgis.core import (
            QgsCoordinateReferenceSystem,
            QgsCoordinateTransform,
            QgsFeature,
            QgsGeometry,
            QgsPointXY,
            QgsProject,
            QgsVectorLayer,
        )
        from test import sioux_falls

        layer = QgsVectorLayer(
            f'Point?crs={crs_auth}&field=zone_id:int',
            'sioux_falls_centroids',
            'memory',
        )
        src_crs = QgsCoordinateReferenceSystem('EPSG:4326')
        dst_crs = QgsCoordinateReferenceSystem(crs_auth)
        xform = QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance())
        feats = []
        for nid, (x, y) in sorted(sioux_falls.load_nodes().items()):
            pt = xform.transform(QgsPointXY(x, y))
            feat = QgsFeature(layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(pt))
            feat.setAttribute('zone_id', nid)
            feats.append(feat)
        layer.dataProvider().addFeatures(feats)
        layer.updateExtents()
        return layer

    @staticmethod
    def _create_posts_layer(points_and_counts, crs_auth='EPSG:32614',
                            count_field='contagem', id_field='posto_id'):
        """Create an in-memory point layer of traffic count posts."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

        uri = f'Point?crs={crs_auth}&field={id_field}:string&field={count_field}:double'
        layer = QgsVectorLayer(uri, 'count_posts', 'memory')
        feats = []
        for pid, (x, y), val in points_and_counts:
            feat = QgsFeature(layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute(id_field, pid)
            feat.setAttribute(count_field, float(val))
            feats.append(feat)
        layer.dataProvider().addFeatures(feats)
        layer.updateExtents()
        return layer

    # --- Demand classes, matrix unit and K (issue #4) -----------------------

    def _multiclass_setup(self, with_p2=True):
        """Rede, centroides e matriz larga PNT no projeto; combos do painel apontados."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

        road_layer = self._line_layer('EPSG:32614', [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ])
        cent_layer = QgsVectorLayer('Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
        c_feats = []
        for zid, (x, y) in [(1, (700000.0, 4830005.0)), (2, (700100.0, 4830050.0))]:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()

        campos = 'field=origem:int&field=destino:int&field=Matriz_L:double&field=Matriz_P_I:double'
        if with_p2:
            campos += '&field=Matriz_P_II:double'
        matrix_layer = QgsVectorLayer('None?' + campos, 'od', 'memory')
        m_feat = QgsFeature(matrix_layer.fields())
        m_feat.setAttribute('origem', 1)
        m_feat.setAttribute('destino', 2)
        m_feat.setAttribute('Matriz_L', 1000.0)
        m_feat.setAttribute('Matriz_P_I', 200.0)
        if with_p2:
            m_feat.setAttribute('Matriz_P_II', 100.0)
        matrix_layer.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers(
            [road_layer.id(), cent_layer.id(), matrix_layer.id()]))
        d = self.dialog
        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(road_layer)
        d.taCentroidsCombo.setLayer(cent_layer)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(matrix_layer)
        d.taOriginField.setField('origem')
        d.taDestField.setField('destino')
        return matrix_layer

    # --- Importação das matrizes por classe (issue #4) ----------------------

    def _import_xlsx(self, abas, escolhidos=None):
        """Importa um XLSX sintético pelo botão, com diálogo e gravação dublados."""
        from qgis.core import QgsProject
        from test.xlsx_sintetico import escrever_xlsx
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        caminho = os.path.join(tmpdir, 'pnt.xlsx')
        escrever_xlsx(caminho, abas)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        publicadas = []

        def _write(layer, table):
            QgsProject.instance().addMapLayer(layer)
            publicadas.append((layer, table))
            return layer
        d._write_layer_to_gpkg = MagicMock(side_effect=_write)
        self.addCleanup(lambda: QgsProject.instance().removeMapLayers(
            [l.id() for l, _t in publicadas]))
        with patch('desire_lines.traffic_panel.QFileDialog.getOpenFileNames',
                   return_value=(escolhidos or [caminho], '')):
            d.taImportClassMatrices.click()
        return publicadas

    PNT_GRADE = lambda self, a, b, c: [['O/D', 1, 2], [1, a, b], [2, c, None]]

    # --- Counts by class UI for multiclass ODME (issue #19, D3) -------------

    def _multiclass_counts_layer(self, fields=('cont_leves', 'cont_pesados', 'cont_total'),
                                 name='count_posts_mc'):
        from qgis.core import QgsProject, QgsVectorLayer
        field_spec = '&'.join(
            ['field=posto_id:string'] + [f'field={f}:double' for f in fields]
        )
        layer = QgsVectorLayer(f'Point?crs=EPSG:32614&{field_spec}', name, 'memory')
        project = QgsProject.instance()
        project.addMapLayers([layer])
        self.addCleanup(lambda: project.removeMapLayers([layer.id()]))
        return layer

    # --- Multiclass ODME and K factor end-to-end (issue #19, D4-D6) ---------

    def _create_multiclass_posts_layer(
        self, points_and_values, count_fields, crs_auth='EPSG:32614',
        id_field='posto_id', name='count_posts_mc',
    ):
        """Create an in-memory point layer with multiple numeric count columns."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

        field_spec = '&'.join(
            [f'field={id_field}:string']
            + [f'field={f}:double' for f in count_fields]
        )
        layer = QgsVectorLayer(f'Point?crs={crs_auth}&{field_spec}', name, 'memory')
        feats = []
        for pid, (x, y), vals_map in points_and_values:
            feat = QgsFeature(layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute(id_field, pid)
            for fname in count_fields:
                v = vals_map.get(fname)
                if v is not None:
                    feat.setAttribute(fname, float(v))
            feats.append(feat)
        layer.dataProvider().addFeatures(feats)
        layer.updateExtents()
        return layer

    def _setup_sioux_falls_multiclass_odme(
        self,
        class_defs,
        count_defs,
        seed_scale=0.7,
        unit='hora',
        k_val=None,
        count_scale=1.0,
        null_first_post_field=None,
    ):
        """Prepare Sioux Falls multiclass ODME inputs and reference counts.

        Args:
            class_defs: list of (field_name, ucp, heavy, share_of_ref_trips).
            count_defs: list of (count_field, [class_names]).
            seed_scale: multiplier applied to the reference OD matrix.
            unit: 'hora' or 'dia'.
            k_val: K factor when unit == 'dia'.
            count_scale: multiplier from peak-hour model flow to count values.
            null_first_post_field: optional count_field left NULL on post 0.

        Returns:
            dict with layers, reference/seed rows, and expected post counts.
        """
        from qgis.core import QgsProject
        from desire_lines.traffic import counts, multiclass, outputs
        from test import sioux_falls

        sioux_falls.init_processing()
        project = QgsProject.instance()

        sf_roads = sioux_falls.road_layer('EPSG:32614', tntp_attrs=True)
        sf_cents = self._create_sioux_falls_centroids_layer('EPSG:32614')
        ref_trips = sioux_falls.load_trips()

        # When unit is daily, scale input OD demands by 1/K so K * daily == ref_trips
        input_scale = (1.0 / k_val) if (unit == 'dia' and k_val) else 1.0
        class_names = [c[0] for c in class_defs]
        ref_linhas = [
            (
                o,
                d,
                {name: dem * share * input_scale for name, _u, _h, share in class_defs},
            )
            for o, d, dem in ref_trips
        ]
        seed_linhas = [
            (
                o,
                d,
                {
                    name: dem * share * input_scale * seed_scale
                    for name, _u, _h, share in class_defs
                },
            )
            for o, d, dem in ref_trips
        ]
        ref_matrix = self.dialog._build_class_matrix_layer(
            ref_linhas, class_names, layer_name='sf_ref_mc'
        )
        seed_matrix = self.dialog._build_class_matrix_layer(
            seed_linhas, class_names, layer_name='sf_seed_mc'
        )
        base_layers = [sf_roads, sf_cents, ref_matrix, seed_matrix]
        project.addMapLayers(base_layers)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in base_layers]))

        d = self.dialog
        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(sf_roads)
        d.taCentroidsCombo.setLayer(sf_cents)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(ref_matrix)
        d.taOriginField.setField('Origem')
        d.taDestField.setField('Destino')
        d.taMethod.setCurrentIndex(0)  # AoN

        d.taClassTable.setRowCount(0)
        for name, ucp, heavy, _share in class_defs:
            d._add_class_row(name, '{:g}'.format(ucp), heavy)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData(unit))
        if k_val is not None:
            d.taPeakFactorK.setValue(k_val)

        specs = d._validate_class_inputs()
        self.assertIsNotNone(specs)
        g_ref, arcs_ref, _zn_ref, classes_ref, _unm = d._prepare_assignment(
            class_specs=specs
        )
        if unit == 'dia' and k_val:
            classes_ref = multiclass.aplicar_fator_k(classes_ref, k_val)
        flows_ref, _, stats_ref = multiclass.assign_multiclasse(
            g_ref, arcs=arcs_ref, classes=classes_ref, method='aon'
        )
        ref_assign_layer = outputs.flows_to_layer(
            arcs_ref, flows_ref, stats=stats_ref, crs=d.traffic_crs
        )

        # Pick ~10 distinct link midpoints with positive total volume
        cand_points = []
        seen_midpoints = set()
        for feat in ref_assign_layer.getFeatures():
            if (feat['volume'] or 0.0) <= 0.0:
                continue
            geom = feat.geometry()
            mid = geom.interpolate(geom.length() * 0.5).asPoint()
            key = (round(mid.x(), 1), round(mid.y(), 1))
            if key in seen_midpoints:
                continue
            seen_midpoints.add(key)
            cand_points.append((mid.x(), mid.y()))
        step = max(1, len(cand_points) // 10)
        chosen_pts = cand_points[::step][:10]
        self.assertEqual(len(chosen_pts), 10)

        probe_layer = self._create_posts_layer(
            [(f'P{i+1}', pt, 1.0) for i, pt in enumerate(chosen_pts)],
            crs_auth=d.traffic_crs.authid(),
        )
        ref_matched, _ = counts.casar_postos(
            assign_layer=ref_assign_layer,
            posts_layer=probe_layer,
            count_field='contagem',
            id_field='posto_id',
            max_dist_m=200.0,
            fator=1.0,
            transform_context=project.transformContext(),
        )
        arc_idx_by_id = {str(arc.arc_id): idx for idx, arc in enumerate(arcs_ref)}
        fluxos_ref_cls = stats_ref['fluxos_classe']

        posts_rows = []
        for i, r in enumerate(ref_matched):
            if r['faixa'] == 'sem_link':
                continue
            indices = {
                arc_idx_by_id[aid]
                for aid in (r.get('arc_ids') or [])
                if aid in arc_idx_by_id
            }
            if not indices:
                continue
            vals = {}
            for count_field, row_classes in count_defs:
                vol = sum(
                    fluxos_ref_cls[cname][idx]
                    for cname in row_classes
                    for idx in indices
                )
                vals[count_field] = vol * count_scale
            if any(v > 0.0 for v in vals.values()):
                posts_rows.append((r['posto'], chosen_pts[i], vals))
        self.assertGreaterEqual(len(posts_rows), 8)
        if null_first_post_field is not None:
            posts_rows[0][2][null_first_post_field] = None

        count_fields = [cf for cf, _cls in count_defs]
        posts_layer = self._create_multiclass_posts_layer(
            posts_rows, count_fields, crs_auth=d.traffic_crs.authid()
        )
        project.addMapLayers([posts_layer])
        self.addCleanup(lambda: project.removeMapLayers([posts_layer.id()]))

        # Switch panel to seed matrix and configure counts-by-class table
        d.taMatrixCombo.setLayer(seed_matrix)
        d.taOriginField.setField('Origem')
        d.taDestField.setField('Destino')
        d.taCountsCombo.setLayer(posts_layer)
        d.taPostIdField.setField('posto_id')
        d.taOdmeCountTable.setRowCount(0)
        for count_field, row_classes in count_defs:
            d._add_odme_count_row(count_field, row_classes)
        d.taOdmeOuterIter.setValue(5)
        d.taOdmeInnerIter.setValue(10)
        d._update_traffic_tab_state()

        return {
            'ref_linhas': ref_linhas,
            'seed_linhas': seed_linhas,
            'posts_rows': posts_rows,
            'posts_layer': posts_layer,
            'seed_matrix': seed_matrix,
        }

    # --- Scenarios (issue #2) ------------------------------------------

    def _prepared_assignment(self):
        """Rede e pares OD mínimos, no formato de retorno de _prepare_assignment."""
        g, arcs, zone_node, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, zone_keys=[1, 2],
            max_dist_m=50.0)
        od_pairs, unmatched = self.dialog.read_od_pairs(
            [{'origem': 1, 'destino': 2, 'fluxo': 500}], zone_node,
            origin_field='origem', dest_field='destino', value_field='fluxo')
        return g, arcs, zone_node, od_pairs, unmatched

    def _run_assignment_headless(self, scenario_name, tmpdir):
        """Roda run_assignment sem iface, com _write_layer_to_gpkg dublado."""
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        self.dialog.taScenarioName.setText(scenario_name)
        self.dialog.taMethod.setCurrentIndex(0)
        self.dialog._write_layer_to_gpkg = MagicMock(return_value=None)
        self.dialog._prepare_assignment = MagicMock(
            return_value=self._prepared_assignment())
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri') as mock_write:
            self.dialog.run_assignment()
        return mock_write

    def _scenario_layers(self, drop_field=None):
        """Duas camadas de alocação (base e proposto) no projeto."""
        from qgis.core import QgsProject
        from desire_lines.traffic import outputs
        g, arcs, _zn, od_pairs, _u = self._prepared_assignment()
        flows, _h, stats = assignment.assign(
            g, arcs, od_pairs, method='aon', max_iter=1, gap_tol=0.01)
        layers = []
        for nome, fator in (('cen_base', 1.0), ('cen_prop', 1.5)):
            layer = outputs.flows_to_layer(
                arcs, [f * fator for f in flows], stats=stats,
                crs='EPSG:31983', layer_name=nome)
            if drop_field and nome == 'cen_prop':
                idx = layer.fields().indexFromName(drop_field)
                layer.dataProvider().deleteAttributes([idx])
                layer.updateFields()
            QgsProject.instance().addMapLayer(layer)
            self.addCleanup(QgsProject.instance().removeMapLayer, layer.id())
            layers.append(layer)
        return layers

    # --- Skim matrices (D3, D4) ----------------------------------------

    def _run_assignment_for_skim(self, skim_checked=False, extra_zone=None,
                                 scenario_name='', method_index=4):
        """Roda run_assignment para testar gravação de <table>_skim (D3, D4).

        ``extra_zone`` pode ser ``None`` (2 zonas conectadas), ``'connected'``
        (3ª zona na mesma componente) ou ``'disconnected'`` (3ª zona ancorada
        numa componente desconexa da rede).
        """
        from qgis.core import (
            QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
        )

        lines = [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ]
        cent_specs = [
            (1, (700000.0, 4830005.0)),
            (2, (700100.0, 4830050.0)),
        ]
        if extra_zone == 'connected':
            cent_specs.append((3, (700100.0, 4830095.0)))
        elif extra_zone == 'disconnected':
            lines.append([(701000.0, 4830000.0), (701100.0, 4830000.0)])
            cent_specs.append((3, (701000.0, 4830005.0)))

        road_layer = self._line_layer('EPSG:32614', lines)
        cent_layer = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
        c_feats = []
        for zid, (x, y) in cent_specs:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()

        matrix_layer = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=fluxo:double',
            'od', 'memory')
        m_feat = QgsFeature(matrix_layer.fields())
        m_feat.setAttribute('origem', 1)
        m_feat.setAttribute('destino', 2)
        m_feat.setAttribute('fluxo', 100.0)
        matrix_layer.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers(
            [road_layer.id(), cent_layer.id(), matrix_layer.id()]))

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(road_layer)
        self.dialog.taCentroidsCombo.setLayer(cent_layer)
        self.dialog.taZoneIdField.setField('zone_id')
        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('origem')
        self.dialog.taDestField.setField('destino')
        self.dialog.taValueField.setField('fluxo')
        self.dialog.taMethod.setCurrentIndex(method_index)
        self.dialog.taScenarioName.setText(scenario_name)
        self.dialog.taSkimCheck.setChecked(skim_checked)

        published = []

        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published.append((table, layer))
            return layer

        self.dialog._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for _t, lyr in published]))

        captured = {}
        real_prepare = self.dialog._prepare_assignment

        def _spy_prepare(*args, **kwargs):
            res = real_prepare(*args, **kwargs)
            if res is not None:
                captured['zone_node'] = res[2]
            return res

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch.object(self.dialog, '_prepare_assignment', side_effect=_spy_prepare):
            self.dialog.run_assignment()

        return published, captured.get('zone_node', {})

    # --- Contração de nós de grau 2 na alocação (D8, passo 12) -----------

    def _run_assignment_contracao(self, contrair, method_index, multiclass=False,
                                  exportar_gmns=False):
        """Roda run_assignment numa rede em laço com cadeias de grau 2.

        Duas rotas entre as zonas 1 e 2: A (4 trechos retos, 400 m) e B (por
        cima, 4 trechos, 600 m); os nós intermediários das duas têm grau 2.
        Devolve ``(published, resumo, mensagem)``, onde ``published`` é
        ``{tabela: camada}``.
        """
        from qgis.core import (
            QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
        )

        y0, y1 = 4830000.0, 4830100.0
        x0 = 700000.0
        lines = [
            [(x0 + 100.0 * i, y0), (x0 + 100.0 * (i + 1), y0)] for i in range(4)
        ]
        lines += [
            [(x0, y0), (x0, y1)],
            [(x0, y1), (x0 + 200.0, y1)],
            [(x0 + 200.0, y1), (x0 + 400.0, y1)],
            [(x0 + 400.0, y1), (x0 + 400.0, y0)],
        ]
        road_layer = self._line_layer('EPSG:32614', lines)
        cent_layer = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
        c_feats = []
        for zid, (x, y) in [(1, (x0, y0 - 5.0)), (2, (x0 + 400.0, y0 - 5.0))]:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()
        matrix_layer = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=fluxo:double'
            '&field=Matriz_L:double&field=Matriz_P_I:double&field=Matriz_P_II:double',
            'od', 'memory')
        m_feat = QgsFeature(matrix_layer.fields())
        for nome, val in (('origem', 1), ('destino', 2), ('fluxo', 4000.0),
                          ('Matriz_L', 3000.0), ('Matriz_P_I', 400.0),
                          ('Matriz_P_II', 200.0)):
            m_feat.setAttribute(nome, val)
        matrix_layer.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers(
            [road_layer.id(), cent_layer.id(), matrix_layer.id()]))
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(road_layer)
        d.taCentroidsCombo.setLayer(cent_layer)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(matrix_layer)
        d.taOriginField.setField('origem')
        d.taDestField.setField('destino')
        d.taValueField.setField('fluxo')
        d.taMethod.setCurrentIndex(method_index)
        d.taMaxIter.setValue(30)
        d.taContractCheck.setChecked(contrair)
        d.taExportGmnsCheck.setChecked(exportar_gmns)
        self._ultimo_tmpdir = tmpdir
        if multiclass:
            d.taClassPnt.click()

        published = {}
        summaries = {}

        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published[table] = layer
            return layer

        def _mock_gpkg(layer, path, table, ctx):
            summaries[table] = layer
            return 'uri'

        d._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for lyr in published.values()]))
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   side_effect=_mock_gpkg):
            d.run_assignment()
        # 'warning' = gap alvo não atingido (SUE com poucas iterações); não é erro.
        self.assertIn(d.last_message[0], ('success', 'warning'), d.last_message)
        resumo = [t for t in summaries if t.endswith('_resumo')]
        self.assertEqual(len(resumo), 1)
        rows = {f['chave']: f['valor'] for f in summaries[resumo[0]].getFeatures()}
        layer = [lyr for t, lyr in published.items() if not t.endswith('_skim')][0]
        return layer, rows, d.last_message[1]

    @staticmethod
    def _saida_por_arco(layer):
        """Linhas numéricas da camada de saída, na ordem das feições."""
        from qgis.core import NULL
        out = []
        for feat in layer.getFeatures():
            row = [feat.geometry().asWkt(3)]
            for fld in layer.fields():
                val = feat[fld.name()]
                if isinstance(val, float):
                    row.append(val)
                elif val == NULL:
                    row.append(None)
            out.append(row)
        return out

    def _assert_saidas_iguais(self, a, b):
        self.assertEqual(len(a), len(b))
        for ra, rb in zip(a, b):
            self.assertEqual(ra[0], rb[0])
            self.assertEqual(len(ra), len(rb))
            for va, vb in zip(ra[1:], rb[1:]):
                if va is None or vb is None:
                    self.assertEqual(va, vb)
                else:
                    self.assertAlmostEqual(va, vb, delta=1e-6 * max(1.0, abs(va)))

    # --- GMNS: importar e exportar pelo painel (D9, passo 15) --------------

    GMNS_FIXTURE = os.path.join(
        os.path.dirname(__file__), 'data', 'gmns_osm2gmns')

    def _mock_write_publicando(self):
        """Mocka ``_write_layer_to_gpkg``: registra a camada no projeto e a devolve."""
        from qgis.core import QgsProject
        project = QgsProject.instance()
        published = {}

        def _write(layer, table):
            project.addMapLayer(layer)
            published[table] = layer
            return layer

        self.dialog._write_layer_to_gpkg = MagicMock(side_effect=_write)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for lyr in published.values()]))
        return published

    @staticmethod
    def _escreve_gmns_sintetico(pasta):
        """T com 4 nós em graus; link 5 só para bicicleta; 3 regras de movimento."""
        import csv as _csv
        nos = [(1, -43.950, -19.920), (2, -43.940, -19.920),
               (3, -43.940, -19.910), (4, -43.930, -19.920)]
        with open(os.path.join(pasta, 'node.csv'), 'w', newline='') as fh:
            w = _csv.writer(fh)
            w.writerow(['node_id', 'x_coord', 'y_coord'])
            w.writerows(nos)
        links = [  # id, de, para, directed, free_speed, lanes, capacity, allowed_uses
            (1, 1, 2, 1, 50, 2, 900, 'auto'), (2, 2, 3, 1, 40, 1, 800, 'auto'),
            (3, 2, 4, 1, 60, 2, 900, 'auto'), (4, 2, 1, 1, 50, 2, 900, 'auto'),
            (5, 3, 4, 1, 20, 1, 500, 'bike'),
        ]
        with open(os.path.join(pasta, 'link.csv'), 'w', newline='') as fh:
            w = _csv.writer(fh)
            w.writerow(['link_id', 'from_node_id', 'to_node_id', 'directed',
                        'free_speed', 'lanes', 'capacity', 'allowed_uses'])
            w.writerows(links)
        with open(os.path.join(pasta, 'movement.csv'), 'w', newline='') as fh:
            w = _csv.writer(fh)
            w.writerow(['mvmt_id', 'node_id', 'ib_link_id', 'ob_link_id',
                        'penalty', 'prohibited'])
            w.writerow([1, 2, 1, 2, '', 1])       # proibição
            w.writerow([2, 2, 1, 3, 15, 0])       # penalidade
            w.writerow([3, 2, 1, 99, '', 1])      # link inexistente: descartada

    # --- Select link analysis (D4, D5) ---------------------------------

    def _setup_select_link(self, scenario_name='Base', method_index=4):
        """Prepara rede, centróides, matriz e camada de alocação para testes de select-link."""
        published, zone_node = self._run_assignment_for_skim(
            skim_checked=False, scenario_name=scenario_name,
            method_index=method_index,
        )
        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        assign_table, assign_layer = published[0]
        self.assertEqual(self.dialog.taCalibAssignCombo.currentLayer(), assign_layer)
        return assign_table, assign_layer, zone_node

    # --- Gravity demand model (issue #8, D7) ------------------------------

    GRAVITY_DEMAND = {
        (1, 2): 300.0, (2, 1): 280.0, (2, 3): 600.0,
        (3, 2): 580.0, (1, 3): 40.0, (3, 1): 50.0,
    }

    def _gravity_setup(self, demand=None, with_fields=False, prod_attr=None,
                       road_lines=None, cent_pos=None):
        """Rede, 3 centroides e matriz OD completa; mocka a gravação no GPKG.

        Devolve a lista ``published`` de ``(tabela, camada)`` gravadas.
        """
        from qgis.core import (
            QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
        )

        road_layer = self._line_layer('EPSG:32614', road_lines or [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ])
        extra = '&field=prod:double&field=attr:double' if with_fields else ''
        cent_layer = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=zone_id:int' + extra, 'centroids', 'memory')
        prod_attr = prod_attr or {}
        c_feats = []
        for zid, (x, y) in (cent_pos or [(1, (700000.0, 4830005.0)),
                                         (2, (700100.0, 4830050.0)),
                                         (3, (700100.0, 4830095.0))]):
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            if with_fields:
                p, a = prod_attr.get(zid, (None, None))
                feat.setAttribute('prod', p)
                feat.setAttribute('attr', a)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()

        matrix_layer = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=fluxo:double',
            'od', 'memory')
        m_feats = []
        for (o, d), v in (demand or self.GRAVITY_DEMAND).items():
            feat = QgsFeature(matrix_layer.fields())
            feat.setAttribute('origem', o)
            feat.setAttribute('destino', d)
            feat.setAttribute('fluxo', v)
            m_feats.append(feat)
        matrix_layer.dataProvider().addFeatures(m_feats)

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers(
            [road_layer.id(), cent_layer.id(), matrix_layer.id()]))

        d = self.dialog
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(road_layer)
        d.taCentroidsCombo.setLayer(cent_layer)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(matrix_layer)
        d.taOriginField.setField('origem')
        d.taDestField.setField('destino')
        d.taValueField.setField('fluxo')
        d.taMethod.setCurrentIndex(0)  # AoN: custos fixos, laço converge em 2

        published = []

        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published.append((table, layer))
            return layer

        d._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for _t, lyr in published]))
        return published

    def _run_gravity(self):
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_gravity_model()

    @staticmethod
    def _layer_matrix(layer):
        return {(f['origem'], f['destino']): f['demanda']
                for f in layer.getFeatures()}

    def _gravity_com_cadeias(self, contrair, feedback, method_index):
        """Gravidade na rede em laço com cadeias de grau 2; devolve ``{(o, d): demanda}``."""
        y0, y1, x0 = 4830000.0, 4830100.0, 700000.0
        lines = [[(x0 + 100.0 * i, y0), (x0 + 100.0 * (i + 1), y0)] for i in range(4)]
        lines += [
            [(x0, y0), (x0, y1)], [(x0, y1), (x0 + 200.0, y1)],
            [(x0 + 200.0, y1), (x0 + 400.0, y1)], [(x0 + 400.0, y1), (x0 + 400.0, y0)],
        ]
        published = self._gravity_setup(
            road_lines=lines,
            cent_pos=[(1, (x0, y0 - 5.0)), (2, (x0 + 400.0, y0 - 5.0)),
                      (3, (x0 + 200.0, y1 + 5.0))])
        d = self.dialog
        d.taMethod.setCurrentIndex(method_index)
        d.taContractCheck.setChecked(contrair)
        d.taGravityFeedback.setChecked(feedback)
        mapas = []
        original = d._contrair_para_alocacao

        def _espia(*args, **kwargs):
            resultado = original(*args, **kwargs)
            mapas.append(resultado[2])
            return resultado

        d._contrair_para_alocacao = _espia
        self._run_gravity()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual([t for t, _l in published], [self.PREF + 'matriz_od_gravidade'])
        # A contração de fato aconteceu (ou não) conforme a caixa.
        self.assertEqual(len(mapas), 1)
        self.assertEqual(mapas[0] is not None, contrair)
        return self._layer_matrix(published[0][1])

    # --- Controle de interseções e conversões (issue #9, passo 8) -----------

    def _intersection_setup(self, demand=100.0):
        """Rede em Y/losango com interseção C=(700100, 4830000) e duas rotas C -> D.

        Links com ``link_id`` explícito:
        - ``L_in``:   (700000, 4830000) -> C (100 m)
        - ``L_fast``: C -> (700200, 4830000) (100 m, direto em frente)
        - ``L_alt1``: C -> (700100, 4830150) (150 m, dobra à esquerda)
        - ``L_alt2``: (700100, 4830150) -> (700200, 4830000) (~180 m)

        Centróides: zona 1 em (700000, 4830000) e zona 2 em (700200, 4830000).
        """
        from qgis.core import (
            QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
        )

        road = QgsVectorLayer(
            'LineString?crs=EPSG:32614&field=link_id:string&field=vel_livre:double',
            'malha_inter', 'memory')
        segs = [
            ('L_in', [(700000.0, 4830000.0), (700100.0, 4830000.0)], 60.0),
            ('L_fast', [(700100.0, 4830000.0), (700200.0, 4830000.0)], 60.0),
            ('L_alt1', [(700100.0, 4830000.0), (700100.0, 4830150.0)], 60.0),
            ('L_alt2', [(700100.0, 4830150.0), (700200.0, 4830000.0)], 60.0),
        ]
        r_feats = []
        for lid, pts, vel in segs:
            feat = QgsFeature(road.fields())
            feat.setGeometry(QgsGeometry.fromPolylineXY(
                [QgsPointXY(x, y) for x, y in pts]))
            feat.setAttribute('link_id', lid)
            feat.setAttribute('vel_livre', vel)
            r_feats.append(feat)
        road.dataProvider().addFeatures(r_feats)
        road.updateExtents()

        cent = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=zone_id:int', 'cent_inter', 'memory')
        c_feats = []
        for zid, (x, y) in [(1, (700000.0, 4830000.0)), (2, (700200.0, 4830000.0))]:
            feat = QgsFeature(cent.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent.dataProvider().addFeatures(c_feats)
        cent.updateExtents()

        od = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=fluxo:double',
            'od_inter', 'memory')
        m_feat = QgsFeature(od.fields())
        m_feat.setAttribute('origem', 1)
        m_feat.setAttribute('destino', 2)
        m_feat.setAttribute('fluxo', float(demand))
        od.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road, cent, od])
        self.addCleanup(project.removeAllMapLayers)

        d = self.dialog
        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(road)
        d.taIdField.setField('link_id')
        d.taCentroidsCombo.setLayer(cent)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(od)
        d.taOriginField.setField('origem')
        d.taDestField.setField('destino')
        d.taValueField.setField('fluxo')
        d.taMethod.setCurrentIndex(0)  # AoN
        d.taScenarioName.setText('')
        d.taIntersectionsCombo.setLayer(None)
        d.taTurnsCombo.setLayer(None)
        d.taOsmRestrictionsFile.setFilePath('')
        d.taIntersectionFlowDelayCheck.setChecked(False)

        published = []
        d._write_layer_to_gpkg = lambda layer, table: (
            published.append((table, layer)) or layer)
        return published, (700100.0, 4830000.0)

    def _class_table_urban_setup(self):
        """Prepara rede urbana (1 link secondary de 1000 m), centróides, matriz OD e posto."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

        d = self.dialog
        project = QgsProject.instance()

        road = QgsVectorLayer(
            'LineString?crs=EPSG:31983&field=link_id:string&field=classe_funcional:string',
            'malha_urb_cls', 'memory',
        )
        rf = QgsFeature(road.fields())
        rf.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(300000.0, 7400000.0),
            QgsPointXY(301000.0, 7400000.0),
        ]))
        rf.setAttributes(['L1', 'secondary'])
        road.dataProvider().addFeatures([rf])
        road.updateExtents()

        cents = QgsVectorLayer(
            'Point?crs=EPSG:31983&field=zone_id:int', 'cents_cls', 'memory',
        )
        c_feats = []
        for zid, x in ((1, 300000.0), (2, 301000.0)):
            cf = QgsFeature(cents.fields())
            cf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, 7400000.0)))
            cf.setAttributes([zid])
            c_feats.append(cf)
        cents.dataProvider().addFeatures(c_feats)
        cents.updateExtents()

        matrix = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=fluxo:double',
            'od_cls', 'memory',
        )
        mf = QgsFeature(matrix.fields())
        mf.setAttributes([1, 2, 500.0])
        matrix.dataProvider().addFeatures([mf])

        posts = QgsVectorLayer(
            'Point?crs=EPSG:31983&field=posto:string&field=vmd:double',
            'postos_cls', 'memory',
        )
        pf = QgsFeature(posts.fields())
        pf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(300500.0, 7400000.0)))
        pf.setAttributes(['P1', 500.0])
        posts.dataProvider().addFeatures([pf])
        posts.updateExtents()

        layers = [road, cents, matrix, posts]
        project.addMapLayers(layers)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in layers]))

        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(road)
        d.taIdField.setField('link_id')
        d.taCentroidsCombo.setLayer(cents)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(matrix)
        d.taOriginField.setField('origem')
        d.taDestField.setField('destino')
        d.taValueField.setField('fluxo')
        d.taCountsCombo.setLayer(posts)
        d.taCountField.setField('vmd')
        d.taPostIdField.setField('posto')
        d.taMethod.setCurrentIndex(4)  # BFW
        d.taMaxIter.setValue(20)
        d.taOdmeOuterIter.setValue(2)
        d.taOdmeInnerIter.setValue(5)

        published = []

        def _fake_write(mem, tbl):
            project.addMapLayer(mem)
            self.addCleanup(lambda lid=mem.id(): project.removeMapLayers([lid]))
            published.append((tbl, mem))
            return mem

        d._write_layer_to_gpkg = _fake_write
        return published


class TrafficAssignmentPanelTest(_PanelTestBase):
    """Highway panel (HighwayPanel): official network, no urban-only inputs."""

    PANEL_CLS = HighwayPanel


    def test_all_tab_pages_are_resizable_scroll_areas(self):
        """All 5 pages of taTabs are (or contain) a QScrollArea with widgetResizable (D4)."""
        tabs = self.dialog.taTabs
        self.assertEqual(tabs.count(), 5)
        for i in range(tabs.count()):
            page = tabs.widget(i)
            scroll = page if isinstance(page, QScrollArea) else page.findChild(QScrollArea)
            self.assertIsNotNone(scroll)
            self.assertIsInstance(scroll, QScrollArea)
            self.assertTrue(scroll.widgetResizable())

    def test_hcm_params_group_tab_placement(self):
        """Each tab page contains its own group and action button, and no other (D3, D4)."""
        tabs = self.dialog.taTabs
        pairs = [
            (self.dialog.taNetworkGroup, self.dialog.taDownloadNetwork),
            (self.dialog.taParamsGroup, self.dialog.taRunCapacity),
            (self.dialog.taAssignGroup, self.dialog.taRunAssign),
            (self.dialog.taCalibGroup, self.dialog.taRunCalibration),
            (self.dialog.taScenGroup, self.dialog.taScenRunButton),
        ]
        for page_idx in range(tabs.count()):
            page = tabs.widget(page_idx)
            for pair_idx, (group, button) in enumerate(pairs):
                if page_idx == pair_idx:
                    self.assertTrue(page.isAncestorOf(group))
                    self.assertTrue(page.isAncestorOf(button))
                else:
                    self.assertFalse(page.isAncestorOf(group))
                    self.assertFalse(page.isAncestorOf(button))
            if page_idx == 2:
                self.assertTrue(page.isAncestorOf(self.dialog.taAssignParamsGroup))
            else:
                self.assertFalse(page.isAncestorOf(self.dialog.taAssignParamsGroup))

    def test_ffs_mirror_synchronizes_both_ways_and_single_override(self):
        """Changing FFS value, Fix or field in either tab updates the other, and _traffic_overrides emits vel_livre once (D2)."""
        from qgis.core import QgsProject, QgsVectorLayer

        cap_ed, cap_fix, cap_fld = self.dialog._traffic_param_widgets['vel_livre']
        asg_ed, asg_fix, asg_fld = self.dialog._traffic_param_mirrors['vel_livre']

        # Value sync: Capacity -> Assignment -> Capacity
        cap_ed.setValue(110.0)
        self.assertAlmostEqual(asg_ed.value(), 110.0)
        asg_ed.setValue(95.0)
        self.assertAlmostEqual(cap_ed.value(), 95.0)

        # Fix sync: Capacity -> Assignment
        cap_fix.setChecked(True)
        self.assertTrue(asg_fix.isChecked())
        overrides = self.dialog._traffic_overrides()
        self.assertEqual(list(overrides.keys()), ['vel_livre'])
        self.assertAlmostEqual(overrides['vel_livre'], 95.0)

        # Fix sync: Assignment -> Capacity (off and back on)
        asg_fix.setChecked(False)
        self.assertFalse(cap_fix.isChecked())
        self.assertNotIn('vel_livre', self.dialog._traffic_overrides())
        asg_fix.setChecked(True)
        self.assertTrue(cap_fix.isChecked())
        overrides = self.dialog._traffic_overrides()
        self.assertEqual(list(overrides.keys()), ['vel_livre'])
        self.assertAlmostEqual(overrides['vel_livre'], 95.0)

        # Layer propagation and field sync in both directions
        layer = QgsVectorLayer(
            'LineString?crs=EPSG:31983&field=vel_a:double&field=vel_b:double',
            'roads_ffs', 'memory',
        )
        project = QgsProject.instance()
        project.addMapLayers([layer])
        self.addCleanup(lambda: project.removeMapLayers([layer.id()]))
        self.dialog.taNetworkCombo.setLayer(layer)
        self.assertIs(cap_fld.layer(), layer)
        self.assertIs(asg_fld.layer(), layer)

        cap_fld.setField('vel_a')
        self.assertEqual(asg_fld.currentField(), 'vel_a')
        self.assertEqual(self.dialog._traffic_field_map(), {'vel_livre': 'vel_a'})

        asg_fld.setField('vel_b')
        self.assertEqual(cap_fld.currentField(), 'vel_b')
        self.assertEqual(self.dialog._traffic_field_map(), {'vel_livre': 'vel_b'})

        cap_fld.setField('')
        self.assertEqual(asg_fld.currentField(), '')
        self.assertEqual(self.dialog._traffic_field_map(), {})

    def test_output_file_is_outside_tabs(self):
        """taOutputFile is shared outside taTabs and not inside any tab page (D4)."""
        tabs = self.dialog.taTabs
        output_file = self.dialog.taOutputFile
        self.assertFalse(tabs.isAncestorOf(output_file))
        for i in range(tabs.count()):
            page = tabs.widget(i)
            self.assertFalse(page.isAncestorOf(output_file))

    def test_tab_titles_untranslated(self):
        """The 5 tab titles are Network, Capacity, Assignment, Calibration, Scenarios without translation (D4)."""
        tabs = self.dialog.taTabs
        titles = [tabs.tabText(i) for i in range(tabs.count())]
        self.assertEqual(titles, ['Network', 'Capacity', 'Assignment', 'Calibration', 'Scenarios'])

    def test_scroll_area_overflow_and_last_param_reachable(self):
        """When resized small, scroll inner height exceeds viewport and vbar max > 0."""
        self.dialog.resize(400, 300)
        self.dialog.show()
        self.dialog.taTabs.setCurrentIndex(1)
        QApplication.processEvents()

        scroll = self.dialog.tabParamsScroll
        inner = scroll.widget()
        self.assertIsNotNone(inner)

        visible_height = scroll.viewport().height()
        self.assertGreater(inner.sizeHint().height(), visible_height)

        cap_keys = [
            k for k in traffic_params.PARAMS
            if k not in self.dialog.ASSIGNMENT_PARAM_KEYS
            or k in self.dialog.SHARED_PARAM_KEYS
        ]
        last_param_key = cap_keys[-1]
        self.assertIn(last_param_key, self.dialog._traffic_param_widgets)
        editor, fix_check, field_combo = self.dialog._traffic_param_widgets[last_param_key]
        self.assertIsNotNone(editor)
        self.assertIsNotNone(fix_check)
        self.assertIsNotNone(field_combo)
        self.assertTrue(self.dialog.taParamsGroup.isAncestorOf(editor))

        self.assertGreater(scroll.verticalScrollBar().maximum(), 0)

    def test_hcm_params_grid_lanes_combo_ratio_at_900px(self):
        """(a) em 900 px, o combo de lanes tem >= 25% de taParamsGroup."""
        self.dialog.resize(900, 600)
        self.dialog.taTabs.setCurrentIndex(1)
        self.dialog.show()
        QApplication.processEvents()
        _editor, _fix, combo_lanes = self.dialog._traffic_param_widgets['lanes']
        gw = self.dialog.taParamsGroup.width()
        cw = combo_lanes.width()
        self.assertGreaterEqual(cw / gw, 0.25)

    def test_hcm_params_grid_combo_expands_at_1400px(self):
        """(b) o combo e mais largo em 1400 px que em 900 px."""
        self.dialog.resize(900, 600)
        self.dialog.taTabs.setCurrentIndex(1)
        self.dialog.show()
        QApplication.processEvents()
        _editor, _fix, combo_lanes = self.dialog._traffic_param_widgets['lanes']
        width_900 = combo_lanes.width()

        self.dialog.resize(1400, 600)
        self.dialog.taTabs.setCurrentIndex(1)
        self.dialog.show()
        QApplication.processEvents()
        self.assertGreater(combo_lanes.width(), width_900)

    def test_hcm_params_grid_fits_viewport_at_450px(self):
        """(c) em 450 px, taParamsGroup.width() <= tabParamsScroll.viewport().width()"""
        if self.dialog.font().pointSize() > 10:
            self.dialog.setFont(QFont(self.dialog.font().family(), 9))
        self.dialog.resize(450, 600)
        self.dialog.taTabs.setCurrentIndex(1)
        self.dialog.show()
        QApplication.processEvents()
        self.assertLessEqual(
            self.dialog.taParamsGroup.width(),
            self.dialog.tabParamsScroll.viewport().width()
        )

    def test_hcm_params_grid_headers_row_0(self):
        """(d) a linha 0 tem os 4 cabeçalhos (D5)."""
        self.dialog.taTabs.setCurrentIndex(1)
        self.dialog.show()
        QApplication.processEvents()
        grid = self.dialog.taParamsGrid
        expected = [
            self.dialog.tr('Parameter'),
            self.dialog.tr('Value where there is no data'),
            self.dialog.tr('Fix'),
            self.dialog.tr('Layer field'),
        ]
        for col, title in enumerate(expected):
            item = grid.itemAtPosition(0, col)
            self.assertIsNotNone(item)
            widget = item.widget()
            self.assertIsNotNone(widget)
            self.assertEqual(widget.text(), title)
            self.assertTrue(widget.font().bold())

    def test_buttons_start_disabled(self):
        """With no layer selected neither action is available (step 17)."""
        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(None)
        self.dialog._update_traffic_tab_state()
        self.assertFalse(self.dialog.taRunCapacity.isEnabled())
        self.assertFalse(self.dialog.taRunAssign.isEnabled())

    def test_default_method_is_bfw_and_enables_iteration_fields(self):
        """Painel novo vem com 'bfw', 500 iterações, gap 1e-4 e iter/gap habilitados."""
        self.assertEqual(self.dialog.taMethod.currentIndex(), 4)
        self.assertEqual(self.dialog._traffic_method(), 'bfw')
        self.assertTrue(self.dialog.taMaxIter.isEnabled())
        self.assertTrue(self.dialog.taGapTol.isEnabled())
        self.assertEqual(self.dialog.taMaxIter.value(), 500)
        self.assertEqual(self.dialog.taMaxIter.maximum(), 5000)
        self.assertAlmostEqual(self.dialog.taGapTol.value(), 0.0001)
        self.assertEqual(self.dialog.taGapTol.decimals(), 6)
        self.assertAlmostEqual(self.dialog.taGapTol.minimum(), 0.000001)

    def test_aon_disables_iteration_fields(self):
        """Switching the method combo to AoN greys out iterations/gap (D5, D10)."""
        self.dialog.taMethod.setCurrentIndex(1)          # MSA
        self.assertEqual(self.dialog._traffic_method(), 'msa')
        self.assertTrue(self.dialog.taMaxIter.isEnabled())
        self.assertTrue(self.dialog.taGapTol.isEnabled())
        self.dialog.taMethod.setCurrentIndex(0)          # AoN
        self.assertEqual(self.dialog._traffic_method(), 'aon')
        self.assertFalse(self.dialog.taMaxIter.isEnabled())
        self.assertFalse(self.dialog.taGapTol.isEnabled())
        self.dialog.taMethod.setCurrentIndex(2)          # FW
        self.assertEqual(self.dialog._traffic_method(), 'fw')
        self.assertTrue(self.dialog.taMaxIter.isEnabled())
        self.assertTrue(self.dialog.taGapTol.isEnabled())

    def test_gisbr_warning_shown_when_missing(self):
        """The GisBR warning is visible and the download option is off (D6)."""
        with patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=False):
            self.dialog._update_traffic_tab_state()
            self.assertTrue(self.dialog.taGisbrWarning.isVisible()
                            or not self.dialog.isVisible())
            self.assertFalse(self.dialog.taNetFromGisbr.isEnabled())
            self.assertTrue(self.dialog.taNetFromLayer.isChecked())

    def test_build_traffic_network_builds_graph(self):
        """The graph gets one arc pair per link/anchor piece plus one per centroid (step 18)."""
        g, arcs, zone_node, unconnected = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, max_dist_m=50.0)
        # 6 directed road arcs (L2 is split at the anchor of centroid 1)
        # + 4 connectors
        self.assertEqual(len(g.arcs), 10)
        self.assertEqual(len(arcs), 10)
        self.assertEqual(len(zone_node), 2)
        self.assertEqual(unconnected, [])
        for node in ((0.0, 0.0), (100.0, 0.0), (100.0, 100.0)):
            self.assertTrue(g.has_node(node), node)
        # zones route from their virtual nodes (D2)
        for node in zone_node.values():
            self.assertTrue(g.has_node(node), node)

    def test_zone_keys_label_the_zone_node_map(self):
        """zone_node is keyed by the traffic id, not by the list index."""
        _g, _arcs, zone_node, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, zone_keys=[7, 9],
            max_dist_m=50.0)
        self.assertEqual(sorted(zone_node), [7, 9])

    def test_edge_case_gisbr_network_failure(self):
        """A failed GisBR download is reported, not raised (step 19)."""
        with patch('desire_lines.traffic.gisbr_bridge.fetch_road_network',
                   side_effect=RuntimeError("Connection refused")):
            g, arcs, _zn, _unc = self.dialog.build_traffic_network(
                fetch_gisbr=True)
        self.assertIsNone(g)
        self.assertEqual(arcs, [])
        self.assertEqual(self.dialog.last_message[0], 'critical')

    def test_edge_case_empty_road_network(self):
        """An empty network after clipping is reported, not raised (step 19)."""
        g, arcs, _zn, _unc = self.dialog.build_traffic_network(road_layer=[])
        self.assertIsNone(g)
        self.assertEqual(arcs, [])
        self.assertEqual(self.dialog.last_message[0], 'critical')

    def test_edge_case_invalid_capacity_drops_the_arc(self):
        """A non-positive capacity drops the arc and warns (step 19).

        It is never replaced by a stand-in value: a made-up capacity would
        surface as a real v/c and a real LOS F on what is actually missing data.
        """
        built = network.build_network(ROADS)
        built[0].capacity = 0.0
        with patch('desire_lines.traffic.network.build_network',
                   return_value=built):
            g, arcs, _zn, _unc = self.dialog.build_traffic_network(
                road_layer=ROADS, centroids=CENTROIDS, max_dist_m=50.0)
        self.assertIsNotNone(g)
        self.assertTrue(all(a.capacity > 0.0 for a in arcs))
        self.assertEqual(self.dialog.last_message[0], 'warning')

    def test_all_capacities_invalid_is_critical(self):
        """With no usable arc left the run stops with a critical message."""
        built = network.build_network(ROADS)
        for arc in built:
            arc.capacity = 0.0
        with patch('desire_lines.traffic.network.build_network',
                   return_value=built):
            g, arcs, _zn, _unc = self.dialog.build_traffic_network(
                road_layer=ROADS, centroids=CENTROIDS, max_dist_m=50.0)
        self.assertIsNone(g)
        self.assertEqual(arcs, [])
        self.assertEqual(self.dialog.last_message[0], 'critical')

    def test_edge_case_unconnected_centroids(self):
        """Centroids out of reach are reported, not raised (step 19)."""
        g, _arcs, zone_node, unconnected = self.dialog.build_traffic_network(
            road_layer=ROADS[:1], centroids=[(500.0, 500.0)], max_dist_m=10.0)
        self.assertIsNotNone(g)
        self.assertEqual(unconnected, [0])
        self.assertEqual(zone_node, {})
        self.assertEqual(self.dialog.last_message[0], 'critical')

    def test_edge_case_unmatched_od_demand(self):
        """OD rows with unknown zone ids are counted, not raised (step 19)."""
        _g, _arcs, zone_node, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, max_dist_m=50.0)
        od_pairs, unmatched = self.dialog.read_od_pairs(
            [{'origem': 999, 'destino': 888, 'fluxo': 100}], zone_node,
            origin_field='origem', dest_field='destino', value_field='fluxo')
        self.assertEqual(od_pairs, [])
        self.assertEqual(unmatched, 1)

    def test_read_od_pairs_maps_zones_to_nodes(self):
        """Matching rows become (origin node, dest node, demand) triples."""
        _g, _arcs, zone_node, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, zone_keys=[1, 2],
            max_dist_m=50.0)
        od_pairs, unmatched = self.dialog.read_od_pairs(
            [{'origem': 1, 'destino': 2, 'fluxo': 250}], zone_node,
            origin_field='origem', dest_field='destino', value_field='fluxo')
        self.assertEqual(unmatched, 0)
        self.assertEqual(od_pairs,
                         [(zone_node[1], zone_node[2], 250.0)])

    def test_both_methods_run_over_the_same_network(self):
        """AoN and MSA share the network and differ only in the result (D10)."""
        g, arcs, zone_node, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, zone_keys=[1, 2],
            max_dist_m=50.0)
        od_pairs, _ = self.dialog.read_od_pairs(
            [{'origem': 1, 'destino': 2, 'fluxo': 500}], zone_node,
            origin_field='origem', dest_field='destino', value_field='fluxo')
        for method in ('aon', 'msa'):
            flows, _hist, stats = assignment.assign(
                g, arcs, od_pairs, method=method, max_iter=5, gap_tol=0.01)
            self.assertEqual(stats['metodo'], method)
            self.assertEqual(len(flows), len(arcs))
            self.assertEqual(stats['allocated'], 1)
        self.assertIsNotNone(self.dialog._provenance_note(arcs))

    def test_output_path_strips_layername(self):
        """_output_path strips pipe-layername suffix from file path (D6)."""
        self.dialog.taOutputFile.setFilePath('/tmp/x/out.gpkg|layername=alocacao')
        self.assertEqual(self.dialog._output_path(), '/tmp/x/out.gpkg')

    def test_output_path_strips_layername_without_extension(self):
        """_output_path strips pipe-layername and appends .gpkg if missing (D6)."""
        self.dialog.taOutputFile.setFilePath('/tmp/x/out|layername=a')
        self.assertEqual(self.dialog._output_path(), '/tmp/x/out.gpkg')

    def test_publish_traffic_layer_defaults_table_to_mem_name(self):
        """_publish_traffic_layer with table=None passes mem.name() to _write_layer_to_gpkg (D6)."""
        self.dialog._write_layer_to_gpkg = MagicMock(return_value=None)
        self.dialog._publish_traffic_layer(
            arcs=[], flows=[], stats={'metodo': 'msa'}, crs=None, table=None)
        self.dialog._write_layer_to_gpkg.assert_called_once()
        self.assertEqual(
            self.dialog._write_layer_to_gpkg.call_args[0][1], 'alocacao_msa')

    def test_panel_has_no_clip_to_centroids(self):
        """The panel no longer has taClipToCentroids (D5)."""
        self.assertFalse(hasattr(self.dialog, 'taClipToCentroids'))

    def test_recorte_tipo_has_six_items_with_d5_data(self):
        """taRecorteTipo has 6 items with D5 data."""
        combo = self.dialog.taRecorteTipo
        self.assertEqual(combo.count(), 6)
        datas = [combo.itemData(i) for i in range(combo.count())]
        self.assertEqual(datas, ['centroides', 'uf', 'rm', 'micro', 'meso', 'macsaud'])

    @patch('desire_lines.traffic_panel.gisbr_bridge.listar_recortes')
    def test_reload_recortes_populates_ta_recorte(self, mock_listar):
        """With listar_recortes mocked, choosing 'rm' with UF 'MG' populates taRecorte."""
        mock_listar.return_value = [('04501', 'Grande BH'), ('04502', 'Vale do Aço')]
        self.dialog.taUf.setText('MG')
        rm_idx = self.dialog.taRecorteTipo.findData('rm')
        self.dialog.taRecorteTipo.setCurrentIndex(rm_idx)

        mock_listar.assert_called_with('rm', 'MG')
        self.assertEqual(self.dialog.taRecorte.count(), 2)
        self.assertEqual(self.dialog.taRecorte.itemData(0), '04501')
        self.assertEqual(self.dialog.taRecorte.itemText(0), 'Grande BH')

    @patch('desire_lines.traffic_panel.gisbr_bridge.extensao_recorte')
    def test_gisbr_bbox_decides_bbox_for_uf_and_micro(self, mock_extensao):
        """_gisbr_bbox returns (None, None) for 'uf', the region tuple in 4674 and the centroids' box+CRS (D7)."""
        uf_idx = self.dialog.taRecorteTipo.findData('uf')
        self.dialog.taRecorteTipo.setCurrentIndex(uf_idx)
        self.assertEqual(self.dialog._gisbr_bbox(CENTROIDS, 50.0), (None, None))

        mock_extensao.return_value = (100.0, 200.0, 300.0, 400.0)
        micro_idx = self.dialog.taRecorteTipo.findData('micro')
        self.dialog.taRecorteTipo.setCurrentIndex(micro_idx)
        self.dialog.taRecorte.clear()
        self.dialog.taRecorte.addItem('Microrregião de BH', '3101')
        self.dialog.taRecorte.setCurrentIndex(0)

        bbox, crs = self.dialog._gisbr_bbox(CENTROIDS, 50.0)
        mock_extensao.assert_called_with('micro', '3101')
        self.assertEqual(bbox, (100.0, 200.0, 300.0, 400.0))
        self.assertEqual(crs, 'EPSG:4674')

        cent_idx = self.dialog.taRecorteTipo.findData('centroides')
        self.dialog.taRecorteTipo.setCurrentIndex(cent_idx)
        bbox, crs = self.dialog._gisbr_bbox(CENTROIDS, 50.0, 'EPSG:31983')
        self.assertEqual(bbox, self.dialog._traffic_bbox(CENTROIDS, 50.0))
        self.assertEqual(crs, 'EPSG:31983')

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_tab_state_regional_recorte_controls_and_readiness(self, mock_fontes):
        """taRecorte is enabled only with GisBR + regional type; readiness follows the layer (D1, D2)."""
        mock_fontes.return_value = [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        with patch('desire_lines.traffic.gisbr_bridge.is_available', return_value=True):
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')

            # Non-regional (uf): taRecorte disabled, download button ready,
            # but the runs still need a layer
            self.dialog.taRecorteTipo.setCurrentIndex(self.dialog.taRecorteTipo.findData('uf'))
            self.dialog._update_traffic_tab_state()
            self.assertFalse(self.dialog.taRecorte.isEnabled())
            self.assertFalse(self.dialog.taLabelRecorte.isEnabled())
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())
            self.assertFalse(self.dialog.taRunCapacity.isEnabled())

            # Regional (rm) with empty taRecorte: taRecorte enabled, button NOT ready
            self.dialog.taRecorte.clear()
            self.dialog.taRecorteTipo.setCurrentIndex(self.dialog.taRecorteTipo.findData('rm'))
            self.dialog._update_traffic_tab_state()
            self.assertTrue(self.dialog.taRecorte.isEnabled())
            self.assertTrue(self.dialog.taLabelRecorte.isEnabled())
            self.assertFalse(self.dialog.taDownloadNetwork.isEnabled())
            self.assertFalse(self.dialog.taRunCapacity.isEnabled())

            # Regional with item selected in taRecorte: download button ready
            self.dialog.taRecorte.addItem('Grande BH', '04501')
            self.dialog.taRecorte.setCurrentIndex(0)
            self.dialog._update_traffic_tab_state()
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())

    @patch('desire_lines.traffic_panel.gisbr_bridge.limite_recorte',
           side_effect=RuntimeError('Falha ao obter recorte'))
    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_limite_recorte_error_pushes_critical_message(
            self, mock_fontes, mock_limite):
        """RuntimeError in limite_recorte during the download produces a critical message, no task (D2)."""
        mock_fontes.return_value = [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        mock_iface = MagicMock()
        with patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic_panel.QgsApplication') as mock_app, \
             patch('desire_lines.traffic.malha_gisbr.baixar_malha') as mock_baixar:
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')
            self.dialog.taRecorteTipo.setCurrentIndex(self.dialog.taRecorteTipo.findData('rm'))
            self.dialog.taRecorte.addItem('Grande BH', '04501')
            self.dialog.taRecorte.setCurrentIndex(0)

            self.dialog.run_download()
            mock_baixar.assert_not_called()
            mock_app.taskManager.return_value.addTask.assert_not_called()
            self.assertIsNone(self.dialog._download_task)
            self.assertEqual(self.dialog.last_message[0], 'critical')
            self.assertIn('Falha ao obter recorte', self.dialog.last_message[1])

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_reload_sources_repopulates_on_uf_change(self, mock_fontes):
        """The source list repopulates when the UF changes; items are checked and carry the id (D2)."""
        mock_fontes.return_value = [
            {'id': 'dnit_snv', 'nome': 'Malha DNIT'},
            {'id': 'der_mg_rodovias', 'nome': 'DER-MG'},
        ]
        self.dialog.taUf.setText('MG')
        mock_fontes.assert_called_with('MG')
        self.assertEqual(self.dialog.taSources.count(), 2)
        first = self.dialog.taSources.item(0)
        self.assertEqual(first.text(), 'Malha DNIT')
        self.assertEqual(first.data(Qt.ItemDataRole.UserRole), 'dnit_snv')
        self.assertEqual(first.checkState(), Qt.CheckState.Checked)

        mock_fontes.return_value = [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        self.dialog.taUf.setText('SP')
        mock_fontes.assert_called_with('SP')
        self.assertEqual(self.dialog.taSources.count(), 1)

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_download_button_disabled_without_checked_source(self, mock_fontes):
        """The download button is disabled while no source is checked (D2)."""
        mock_fontes.return_value = [
            {'id': 'dnit_snv', 'nome': 'Malha DNIT'},
            {'id': 'der_mg_rodovias', 'nome': 'DER-MG'},
        ]
        with patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True):
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')
            self.dialog._update_traffic_tab_state()
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())

            for row in range(self.dialog.taSources.count()):
                self.dialog.taSources.item(row).setCheckState(
                    Qt.CheckState.Unchecked)
            self.assertFalse(self.dialog.taDownloadNetwork.isEnabled())

            self.dialog.taSources.item(0).setCheckState(Qt.CheckState.Checked)
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_run_download_selects_layer_and_marks_from_layer(self, mock_fontes):
        """run_download -> task.run -> concluida loads the GPKG table, selects it and marks taNetFromLayer (D1, D3)."""
        import os
        import tempfile
        from desire_lines.traffic import oficiais
        from desire_lines.traffic.outputs import _create_field

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out_path = os.path.join(tmp.name, 'out.gpkg')
        self.dialog.taOutputFile.setFilePath(out_path)
        layer = self._line_layer('EPSG:31983', self.GEO_LINES)
        _tipo_qgis = {'Integer': 'int', 'Integer64': 'int64', 'Real': 'double'}
        layer.dataProvider().addAttributes([
            _create_field(n, _tipo_qgis.get(t, 'string'))
            for n, t in oficiais.ESQUEMA_PADRONIZADO.items()
        ])
        layer.updateFields()

        task, _enabled = self._run_download_to_task(mock_fontes, [
            {'id': 'dnit_snv', 'nome': 'Malha DNIT'},
            {'id': 'der_mg_rodovias', 'nome': 'DER-MG'},
        ])
        self.assertIs(self.dialog._download_task, task)
        ok, mock_baixar, loaded, button_enabled = self._finish_task(
            task, {'return_value': (layer, dict(self.RELATORIO))})

        self.assertTrue(ok)
        mock_baixar.assert_called_once()
        self.assertEqual(mock_baixar.call_args[0][0], 'MG')
        self.assertEqual(mock_baixar.call_args[1]['ids_fontes'],
                         ['dnit_snv', 'der_mg_rodovias'])
        self.assertIsNone(mock_baixar.call_args[1]['bbox'])
        self.assertIsNone(mock_baixar.call_args[1]['limite'])
        self.assertEqual(task.uri, out_path + '|layername=malha_gisbr_mg')
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].featureCount(), 2)
        # (d) o GPKG gravado por download_task reabre com o mesmo esquema
        names = [n for n in loaded[0].fields().names() if n != 'fid']
        self.assertEqual(names, list(oficiais.ESQUEMA_PADRONIZADO.keys()))
        self.assertIs(self.dialog.taNetworkCombo.currentLayer(), loaded[0])
        self.assertTrue(self.dialog.taNetFromLayer.isChecked())
        self.assertFalse(self.dialog.taNetFromGisbr.isChecked())
        self.assertIsNone(self.dialog._download_task)
        self.assertEqual(self.dialog.last_message[0], 'success')

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_run_download_error_is_critical(self, mock_fontes):
        """A baixar_malha failure in the task becomes a critical message with the error text (D1, D8)."""
        task, _enabled = self._run_download_to_task(mock_fontes)
        ok, _mock, loaded, button_enabled = self._finish_task(
            task, {'side_effect': RuntimeError('Malha DNIT: falhou')})
        self.assertFalse(ok)
        self.assertEqual(loaded, [])
        self.assertIsNone(self.dialog._download_task)
        self.assertTrue(button_enabled)
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('Malha DNIT: falhou', self.dialog.last_message[1])

    @patch('desire_lines.traffic_panel.gisbr_bridge.limite_uf')
    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_run_download_runs_in_background(self, mock_fontes, mock_limite):
        """run_download hands a task to the task manager, never calls baixar_malha itself and disables the button (D1, D2)."""
        from qgis.core import QgsGeometry
        poligono = QgsGeometry.fromWkt('POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))')
        mock_limite.return_value = poligono
        self.dialog.taRecorteTipo.setCurrentIndex(
            self.dialog.taRecorteTipo.findData('uf'))
        with patch('desire_lines.traffic.malha_gisbr.baixar_malha') as mock_baixar:
            task, button_enabled = self._run_download_to_task(mock_fontes)
        mock_baixar.assert_not_called()
        mock_limite.assert_called_once_with('MG')
        self.assertIs(self.dialog._download_task, task)
        self.assertIs(task.limite, poligono)
        self.assertEqual(task.tabela, 'malha_gisbr_mg')
        self.assertEqual(task.ids_fontes, ['dnit_snv'])
        self.assertFalse(button_enabled)
        self.assertEqual(self.dialog.last_message[0], 'info')

    @patch('desire_lines.traffic_panel.gisbr_bridge.limite_uf',
           side_effect=RuntimeError('SP: limite indisponível'))
    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_run_download_boundary_failure_is_critical(self, mock_fontes, _mock_limite):
        """A failure resolving the boundary is critical and no task is created (D1, D2)."""
        mock_fontes.return_value = [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        self.dialog.taRecorteTipo.setCurrentIndex(
            self.dialog.taRecorteTipo.findData('uf'))
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic_panel.QgsApplication') as mock_app:
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('SP')
            self.dialog.run_download()
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())
        mock_app.taskManager.return_value.addTask.assert_not_called()
        self.assertIsNone(self.dialog._download_task)
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('SP: limite indisponível', self.dialog.last_message[1])

    def test_on_download_concluido_success_selects_layer(self):
        """A successful task loads its URI, selects it in taNetworkCombo and marks taNetFromLayer (D1)."""
        from qgis.core import QgsProject
        layer = self._line_layer('EPSG:31983', self.GEO_LINES)
        QgsProject.instance().addMapLayers([layer])
        self.addCleanup(lambda: QgsProject.instance().removeMapLayers([layer.id()]))
        self.dialog._download_task = object()
        mock_iface = MagicMock()
        mock_iface.addVectorLayer.return_value = layer
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog._on_download_concluido(self._done_task(
                uri='/tmp/out.gpkg|layername=malha_gisbr_mg',
                relatorio=dict(self.RELATORIO)))
        mock_iface.addVectorLayer.assert_called_once_with(
            '/tmp/out.gpkg|layername=malha_gisbr_mg', 'malha_gisbr_mg', 'ogr')
        self.assertIsNone(self.dialog._download_task)
        self.assertIs(self.dialog.taNetworkCombo.currentLayer(), layer)
        self.assertTrue(self.dialog.taNetFromLayer.isChecked())
        self.assertEqual(self.dialog.last_message[0], 'success')

    def test_on_download_concluido_error_is_critical(self):
        """A failed task is a critical message with its error text, nothing loaded (D1)."""
        self.dialog._download_task = object()
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog._on_download_concluido(
                self._done_task(erro='Malha DNIT: timeout'))
        mock_iface.addVectorLayer.assert_not_called()
        self.assertIsNone(self.dialog._download_task)
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('Malha DNIT: timeout', self.dialog.last_message[1])

    def test_on_download_concluido_cancelled_is_info(self):
        """A cancelled task is an info message and publishes nothing (D1)."""
        from qgis.core import QgsProject
        before = len(QgsProject.instance().mapLayers())
        self.dialog._download_task = object()
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog._on_download_concluido(self._done_task(cancelado=True))
        mock_iface.addVectorLayer.assert_not_called()
        self.assertEqual(len(QgsProject.instance().mapLayers()), before)
        self.assertIsNone(self.dialog._download_task)
        self.assertEqual(self.dialog.last_message[0], 'info')

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_download_button_disabled_while_task_runs(self, mock_fontes):
        """_update_traffic_tab_state keeps the button disabled while _download_task exists (D1)."""
        mock_fontes.return_value = [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        with patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True):
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')
            self.dialog._update_traffic_tab_state()
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())
            self.dialog._download_task = object()
            self.dialog._update_traffic_tab_state()
            self.assertFalse(self.dialog.taDownloadNetwork.isEnabled())

    def test_run_capacity_does_not_call_gisbr_with_radio_marked(self):
        """With the GISBR radio marked, run_capacity still works on the layer only (D1)."""
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.gisbr_bridge.fetch_road_network') as mock_fetch, \
             patch('desire_lines.traffic.malha_gisbr.baixar_malha') as mock_baixar, \
             patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')
            self.dialog.run_capacity()
        mock_fetch.assert_not_called()
        mock_baixar.assert_not_called()
        self.assertEqual(self.dialog.last_message[0], 'critical')

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_highway_panel_official_mode_enables_sources_and_download(self, mock_fontes):
        """Highway scope: network type fixed on 'oficial' — sources enabled, download needs only a UF (#31)."""
        mock_fontes.return_value = [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        with patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic.gisbr_bridge.osm_disponivel',
                   return_value=False):
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')
            self.assertEqual(self.dialog._malha_tipo(), 'oficial')
            self.assertTrue(self.dialog.taSources.isEnabled())
            self.assertTrue(self.dialog.taLabelSources.isEnabled())
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())

    def test_malha_tipo_has_oficial_and_osm(self):
        """taMalhaTipo exposes 'oficial' (default) and 'osm' (decisão 3)."""
        combo = self.dialog.taMalhaTipo
        self.assertEqual(combo.count(), 2)
        datas = [combo.itemData(i) for i in range(combo.count())]
        self.assertEqual(datas, ['oficial', 'osm'])
        self.assertEqual(self.dialog._malha_tipo(), 'oficial')

    @patch('desire_lines.traffic_panel.QgsMessageLog.logMessage')
    def test_report_download_osm_logs_consolidation_attrs_and_times(self, mock_log):
        """_report_download with fonte='osm' reports nodes/arcs before/after, missing lanes/maxspeed, and logs phases."""
        self.dialog._report_download(dict(self.RELATORIO_OSM), 'malha_osm_mg')
        level, text = self.dialog.last_message
        self.assertEqual(level, 'warning')
        self.assertIn('160 segment(s)', text)
        self.assertIn('malha_osm_mg', text)
        self.assertIn('nodes 120 → 95', text)
        self.assertIn('arcs 180 → 160', text)
        self.assertIn('14 without lanes', text)
        self.assertIn('22 without maxspeed', text)

        logged = [call[0][0] for call in mock_log.call_args_list]
        self.assertEqual(len(logged), 3)
        self.assertIn('radius 20 m', logged[0])
        self.assertIn('12 cluster(s)', logged[0])
        self.assertIn('14 without lanes, 22 without maxspeed', logged[1])
        self.assertIn('total 2.2s', logged[2])

        # With zero missing attributes, message bar level is 'success'
        rel_ok = dict(self.RELATORIO_OSM)
        rel_ok['atributos'] = {'total': 160, 'sem_lanes': 0, 'sem_maxspeed': 0, 'por_classe': {}}
        self.dialog._report_download(rel_ok, 'malha_osm_mg')
        self.assertEqual(self.dialog.last_message[0], 'success')

    def test_pt_osm_download_translations_compiled(self):
        """New OSM download strings exist in DesireLines_pt.qm and format cleanly."""
        import os
        from qgis.PyQt.QtCore import QCoreApplication, QTranslator

        qm_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        self.assertTrue(translator.load(qm_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        self.assertEqual(
            QCoreApplication.translate('DesireLinesTrafficPanel', 'Network type'),
            'Tipo de malha')
        self.assertEqual(
            QCoreApplication.translate('TrafficAssignmentPanel', 'Official highway (SNV/DER)'),
            'Rodoviária oficial (SNV/DER)')
        self.assertEqual(
            QCoreApplication.translate('TrafficAssignmentPanel', 'Urban OSM (Overpass)'),
            'Urbana OSM (Overpass)')
        msg = QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'OSM urban network downloaded: {feicoes} segment(s) into {table} — '
            'consolidation: nodes {nos_antes} → {nos_depois}, arcs {arcos_antes} → {arcos_depois}; '
            'missing attributes: {sem_lanes} without lanes, {sem_maxspeed} without maxspeed'
        ).format(
            feicoes=160, table='malha_osm_mg',
            nos_antes=120, nos_depois=95,
            arcos_antes=180, arcos_depois=160,
            sem_lanes=14, sem_maxspeed=22,
        )
        self.assertIn('Malha urbana OSM baixada: 160 trecho(s) em malha_osm_mg', msg)
        self.assertIn('nós 120 → 95', msg)
        self.assertIn('arcos 180 → 160', msg)
        self.assertIn('14 sem lanes, 22 sem maxspeed', msg)

    def test_geographic_layer_is_reprojected_to_utm(self):
        """A 4326 layer and 4326 centroids end up in UTM 14N, in metres (D1, D4)."""
        from qgis.core import QgsCoordinateReferenceSystem
        from test.sioux_falls import init_processing
        init_processing()
        layer = self._line_layer('EPSG:4326', self.GEO_LINES)
        with patch.object(network, 'reproject_layer',
                          wraps=network.reproject_layer) as spy:
            g, _arcs, zone_node, unconnected = self.dialog.build_traffic_network(
                road_layer=layer, centroids=self.GEO_CENTROIDS, zone_keys=[1, 2],
                max_dist_m=50.0,
                centroids_crs=QgsCoordinateReferenceSystem('EPSG:4326'))
        spy.assert_called_once()
        self.assertEqual(self.dialog.traffic_crs.authid(), 'EPSG:32614')
        self.assertIsNotNone(g)
        self.assertEqual(unconnected, [])
        # Anchors are the orthogonal projections on the links: zone 1 clamps
        # to the L corner, zone 2 falls on L2 short of its top node (D1).
        expected = self._to_crs(
            [(-96.770, 43.610), (-96.760, 43.6199)], 'EPSG:4326', 'EPSG:32614')
        for key, (ex, ey) in zip((1, 2), expected):
            x, y = self.dialog.traffic_anchors[key]
            self.assertGreater(abs(x), 1000.0)      # metres, not degrees
            self.assertAlmostEqual(x, ex, delta=1.0)
            self.assertAlmostEqual(y, ey, delta=1.0)

    def test_metric_layer_is_not_reprojected(self):
        """A layer already in a projected CRS is used as is (D1)."""
        layer = self._line_layer('EPSG:32614', [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ])
        with patch.object(network, 'reproject_layer') as mock_reproject:
            g, _arcs, zone_node, _unc = self.dialog.build_traffic_network(
                road_layer=layer, centroids=[(700000.0, 4830001.0)],
                max_dist_m=50.0)
        mock_reproject.assert_not_called()
        self.assertIsNotNone(g)
        self.assertEqual(self.dialog.traffic_crs.authid(), 'EPSG:32614')
        # The centroid projects exactly onto the link start: end anchor, no split
        self.assertEqual(self.dialog.traffic_anchors,
                         {0: (700000.0, 4830000.0)})

    def test_clip_buffer_uses_centroids_in_work_crs(self):
        """With clip_buffer_m, clip_and_clean gets a bbox in the working CRS (D4)."""
        from qgis.core import QgsCoordinateReferenceSystem
        from test.sioux_falls import init_processing
        init_processing()
        layer = self._line_layer('EPSG:4326', self.GEO_LINES)
        with patch.object(network, 'clip_and_clean',
                          side_effect=lambda lyr, bbox: lyr) as mock_clip:
            self.dialog.build_traffic_network(
                road_layer=layer, centroids=self.GEO_CENTROIDS,
                max_dist_m=50.0, clip_buffer_m=100.0,
                centroids_crs=QgsCoordinateReferenceSystem('EPSG:4326'))
        mock_clip.assert_called_once()
        clipped_layer, bbox = mock_clip.call_args[0]
        self.assertEqual(clipped_layer.crs().authid(), 'EPSG:32614')
        pts = self._to_crs(self.GEO_CENTROIDS, 'EPSG:4326', 'EPSG:32614')
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        for got, want in zip(bbox, (min(xs) - 100.0, min(ys) - 100.0,
                                    max(xs) + 100.0, max(ys) + 100.0)):
            self.assertAlmostEqual(got, want, delta=0.01)

    # --- D3: centroid anchor warnings in panel -------------------------------

    def test_d3_message_unconnected_centroids(self):
        """Centroids out of reach produce a warning with max distance and zone ids (D3)."""
        roads = [{'id': 1, 'geometry': [(0.0, 0.0), (100.0, 0.0)]}]
        centroids = [(50.0, 5.0), (500.0, 500.0)]
        with patch.object(self.dialog, '_push_message',
                          wraps=self.dialog._push_message) as mock_push:
            _g, _arcs, zone_node, unconnected = self.dialog.build_traffic_network(
                road_layer=roads, centroids=centroids,
                zone_keys=['Z_OK', 'Z_LOST'], max_dist_m=50.0)

        self.assertEqual(unconnected, ['Z_LOST'])
        self.assertEqual(list(zone_node), ['Z_OK'])
        self.assertEqual(self.dialog.last_message[0], 'warning')
        expected_msg = (
            '1 centroid(s) not connected to the highway network '
            '(nothing within 50 m): zones Z_LOST.'
        )
        self.assertIn(expected_msg, self.dialog.last_message[1])
        mock_push.assert_called_with(expected_msg)

    def test_d3_message_far_connectors(self):
        """Connectors longer than CONNECTOR_WARN_M produce a warning listing the zones (D3)."""
        roads = [{'id': 'L1', 'geometry': [(0.0, 0.0), (10000.0, 0.0)]}]
        centroids = [(5000.0, 1500.0)]
        with patch.object(self.dialog, '_push_message',
                          wraps=self.dialog._push_message) as mock_push:
            _g, _arcs, _zn, _unc = self.dialog.build_traffic_network(
                road_layer=roads, centroids=centroids,
                zone_keys=['Z_FAR'], max_dist_m=5000.0)

        self.assertEqual(self.dialog.last_message[0], 'warning')
        expected_msg = (
            '1 connector(s) longer than 1000 m: zones Z_FAR. '
            'Check the centroids or the network clip.'
        )
        self.assertIn(expected_msg, self.dialog.last_message[1])
        mock_push.assert_called_with(expected_msg)

    def test_d3_message_shared_node(self):
        """Zones anchored to the same node produce a warning (D3)."""
        roads = [{'id': 1, 'geometry': [(0.0, 0.0), (100.0, 0.0)]}]
        centroids = [(-10.0, 0.0), (-20.0, 0.0)]
        with patch.object(self.dialog, '_push_message',
                          wraps=self.dialog._push_message) as mock_push:
            _g, _arcs, _zn, _unc = self.dialog.build_traffic_network(
                road_layer=roads, centroids=centroids,
                zone_keys=['ZA', 'ZB'], max_dist_m=50.0)

        self.assertEqual(self.dialog.last_message[0], 'warning')
        expected_msg = (
            'Zones ZA, ZB are anchored to the same network node; '
            'trips between them use only the connectors.'
        )
        self.assertIn(expected_msg, self.dialog.last_message[1])
        mock_push.assert_called_with(expected_msg)

    def test_d3_message_shared_link(self):
        """Zones anchored at distinct points of the same link produce an info message (D3)."""
        roads = [{'id': 'BR-101', 'geometry': [(0.0, 0.0), (1000.0, 0.0)]}]
        centroids = [(200.0, 10.0), (800.0, 10.0)]
        with patch.object(self.dialog, '_push_message',
                          wraps=self.dialog._push_message) as mock_push:
            _g, _arcs, _zn, _unc = self.dialog.build_traffic_network(
                road_layer=roads, centroids=centroids,
                zone_keys=['Z_WEST', 'Z_EAST'], max_dist_m=50.0)

        self.assertEqual(self.dialog.last_message[0], 'info')
        expected_msg = 'Zones Z_WEST, Z_EAST are anchored to the same highway link (BR-101).'
        self.assertIn(expected_msg, self.dialog.last_message[1])
        mock_push.assert_called_with(expected_msg, level='info')

    def test_d3_message_fallback_ambiguous(self):
        """Ambiguous link projection falls back to the nearest node and warns (D3)."""
        roads = [
            {'id': 1, 'geometry': [(0.0, 0.0), (1000.0, 0.0)]},
            {'id': 2, 'geometry': [(500.0, 100.0), (1000.0, 100.0)]},
        ]
        centroids = [(600.0, 50.0)]
        with patch.object(self.dialog, '_push_message',
                          wraps=self.dialog._push_message) as mock_push:
            _g, _arcs, _zn, _unc = self.dialog.build_traffic_network(
                road_layer=roads, centroids=centroids,
                zone_keys=['Z_AMBIG'], max_dist_m=5000.0)

        self.assertEqual(self.dialog.last_message[0], 'warning')
        expected_msg = (
            '1 centroid(s) anchored to the nearest node because '
            'the nearest link was ambiguous: zones Z_AMBIG.'
        )
        self.assertIn(expected_msg, self.dialog.last_message[1])
        mock_push.assert_called_with(expected_msg)

    def test_d3_message_zone_ids_truncated_with_ellipsis(self):
        """More than 10 zone ids are truncated with '…' (D3)."""
        roads = [{'id': 1, 'geometry': [(0.0, 0.0), (100.0, 0.0)]}]
        centroids = [(-float(i), 0.0) for i in range(1, 13)]
        keys = [f'Z{i}' for i in range(1, 13)]
        self.dialog.build_traffic_network(
            road_layer=roads, centroids=centroids,
            zone_keys=keys, max_dist_m=50.0)

        self.assertEqual(self.dialog.last_message[0], 'warning')
        self.assertIn('Z1, Z2, Z3, Z4, Z5, Z6, Z7, Z8, Z9, Z10, …',
                      self.dialog.last_message[1])
        self.assertNotIn('Z11', self.dialog.last_message[1])

    def test_d3_message_shared_node_max_five_groups(self):
        """Shared node warnings are capped at 5 groups (D3)."""
        roads = [
            {'id': i, 'geometry': [(float(i * 1000), 0.0), (float(i * 1000 + 100), 0.0)]}
            for i in range(6)
        ]
        centroids = []
        for i in range(6):
            x = float(i * 1000)
            centroids.extend([(x - 5.0, 0.0), (x - 10.0, 0.0)])
        keys = [f'Z{k}' for k in range(12)]

        with patch.object(self.dialog, '_push_message',
                          wraps=self.dialog._push_message) as mock_push:
            self.dialog.build_traffic_network(
                road_layer=roads, centroids=centroids,
                zone_keys=keys, max_dist_m=50.0)

        shared_node_calls = [
            call for call in mock_push.call_args_list
            if 'same network node' in call[0][0]
        ]
        self.assertEqual(len(shared_node_calls), 5)

    def test_d8_coords_crs_mismatch_blocks_build_network(self):
        """Malha lon/lat rotulada EPSG:31983 emite critical e bloqueia processamento (D8)."""
        layer = self._line_layer('EPSG:31983', self.GEO_LINES)
        with patch.object(network, 'reproject_layer') as mock_reproject, \
             patch.object(network, 'clip_and_clean') as mock_clip:
            ret = self.dialog.build_traffic_network(
                road_layer=layer,
                centroids=self.GEO_CENTROIDS,
            )

        self.assertEqual(ret, (None, [], {}, []))
        mock_reproject.assert_not_called()
        mock_clip.assert_not_called()
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('EPSG:31983', self.dialog.last_message[1])

    def test_d8_coords_crs_mismatch_valid_4326_has_no_critical(self):
        """Malha 4326 com coordenadas lon/lat válidas não emite mensagem critical (D8)."""
        from qgis.core import QgsCoordinateReferenceSystem
        from test.sioux_falls import init_processing
        init_processing()
        self.dialog.last_message = None
        layer = self._line_layer('EPSG:4326', self.GEO_LINES)
        ret = self.dialog.build_traffic_network(
            road_layer=layer,
            centroids=self.GEO_CENTROIDS,
            centroids_crs=QgsCoordinateReferenceSystem('EPSG:4326'),
            max_dist_m=50.0,
        )
        self.assertNotEqual(ret, (None, [], {}, []))
        if self.dialog.last_message is not None:
            self.assertNotEqual(self.dialog.last_message[0], 'critical')

    def test_d2_mapped_capacity_field_reaches_the_arcs(self):
        """Campo `cap_x` mapeado no combo de capacidade chega aos arcos (D2)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        layer = QgsVectorLayer('LineString?crs=EPSG:32614&field=cap_x:double',
                               'roads', 'memory')
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY(
            [QgsPointXY(700000.0, 4830000.0), QgsPointXY(700100.0, 4830000.0)]))
        feat.setAttribute('cap_x', 1234.0)
        layer.dataProvider().addFeatures([feat])
        layer.updateExtents()

        _editor, _fix, field_combo = self.dialog._traffic_param_widgets['capacidade']
        field_combo.setLayer(layer)
        field_combo.setField('cap_x')
        self.assertEqual(self.dialog._traffic_field_map(), {'capacidade': 'cap_x'})

        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=layer, overrides=self.dialog._traffic_overrides(),
            field_map=self.dialog._traffic_field_map())
        self.assertEqual(len(arcs), 2)
        for arc in arcs:
            self.assertEqual(arc.capacity, 1234.0)
            self.assertEqual(arc.sources['capacidade'], 'oficial')

    def test_d4_run_assignment_success_message_counts_only_highway_arcs(self):
        """Num run_assignment com centroides, o número na mensagem de sucesso é igual ao de feições publicadas (D4)."""
        import re
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

        road_layer = self._line_layer('EPSG:32614', [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ])

        cent_layer = QgsVectorLayer('Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
        c_feats = []
        for zid, (x, y) in [(1, (700000.0, 4830005.0)), (2, (700100.0, 4830050.0))]:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()

        matrix_layer = QgsVectorLayer('None?field=origem:int&field=destino:int&field=fluxo:double', 'od', 'memory')
        m_feat = QgsFeature(matrix_layer.fields())
        m_feat.setAttribute('origem', 1)
        m_feat.setAttribute('destino', 2)
        m_feat.setAttribute('fluxo', 100.0)
        matrix_layer.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers([road_layer.id(), cent_layer.id(), matrix_layer.id()]))

        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(road_layer)
        self.dialog.taCentroidsCombo.setLayer(cent_layer)
        self.dialog.taZoneIdField.setField('zone_id')
        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('origem')
        self.dialog.taDestField.setField('destino')
        self.dialog.taValueField.setField('fluxo')

        published_layers = []
        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published_layers.append(layer)
            return layer

        self.dialog._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in published_layers]))

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_assignment()

        self.assertEqual(self.dialog.last_message[0], 'success')
        self.assertEqual(len(published_layers), 1)
        published_layer = published_layers[0]
        self.assertEqual(self.dialog.taCalibAssignCombo.currentLayer(), published_layer)

        # Centroides criam conectores na malha; feições publicadas não os incluem
        self.assertGreater(published_layer.featureCount(), 0)

        match = re.search(r'over (\d+) arcs', self.dialog.last_message[1])
        self.assertIsNotNone(match)
        reported_arcs = int(match.group(1))

        self.assertEqual(reported_arcs, published_layer.featureCount())

    def test_methods_cfw_bfw_in_combo_behave_like_fw(self):
        """O combo traz CFW (3), BFW (4) e SUE (5); CFW e BFW habilitam iterações e gap como o FW."""
        self.assertEqual(
            self.dialog.TRAFFIC_METHODS, ('aon', 'msa', 'fw', 'cfw', 'bfw', 'sue'))
        self.assertEqual(self.dialog.taMethod.count(), 6)
        for idx, mid in ((3, 'cfw'), (4, 'bfw')):
            self.dialog.taMethod.setCurrentIndex(idx)
            self.assertEqual(self.dialog._traffic_method(), mid)
            self.assertTrue(self.dialog.taMaxIter.isEnabled())
            self.assertTrue(self.dialog.taGapTol.isEnabled())
        self.assertIn('CFW', self.dialog.taMethod.itemText(3))
        self.assertIn('BFW', self.dialog.taMethod.itemText(4))

    def test_gap_target_not_reached_warns(self):
        """Gap final > gap-alvo: a mensagem final é 'warning' com o aviso de convergência."""
        self._run_assignment_with_gap(final_gap=0.05, gap_tol=0.001)
        level, text = self.dialog.last_message
        self.assertEqual(level, 'warning')
        self.assertIn('gap target not reached', text)
        self.assertIn('increase the iterations', text)

    def test_gap_target_reached_stays_success(self):
        """Gap final <= gap-alvo: a mensagem segue 'success', sem o aviso."""
        self._run_assignment_with_gap(final_gap=0.0005, gap_tol=0.001)
        level, text = self.dialog.last_message
        self.assertEqual(level, 'success')
        self.assertNotIn('gap target not reached', text)

    @patch('desire_lines.traffic_panel.QgsMessageLog.logMessage')
    def test_report_download_separates_removed_trimmed_stitched(self, mock_log):
        """Synthetic report with removidas_inteiras=5, aparadas=3, costuradas=7 separates counts and logs stitching and times (D5)."""
        relatorio = {
            'feicoes': 100,
            'fontes': [
                {'id': 'dnit_snv', 'nome': 'Malha DNIT', 'removidas_inteiras': 5,
                 'aparadas': 3, 'linhas': 10, 'baixadas': 18,
                 'fora_do_recorte': 0, 'metros_removidos': 120.0},
            ],
            'costura': {'no_no': 4, 't': 3, 'costuradas': 7},
            'tempos_s': {
                'download': {'dnit_snv': 1.5},
                'juncao': 0.8,
                'costura': 0.4,
                'camada': 0.2,
                'total': 2.9,
            },
        }
        self.dialog._report_download(relatorio, 'malha_gisbr_sp')
        self.assertEqual(self.dialog.last_message[0], 'warning')
        self.assertIn('5 removed as duplicates, 3 trimmed, 7 stitched',
                      self.dialog.last_message[1])

        # Message Log: per-source line, stitching line, and phase times line (D5)
        logged = [call[0][0] for call in mock_log.call_args_list]
        self.assertEqual(len(logged), 3)
        self.assertIn('Malha DNIT: 10 segment(s) kept', logged[0])
        self.assertIn('4 node-to-node', logged[1])
        self.assertIn('3 T', logged[1])
        self.assertIn('Phase times', logged[2])
        self.assertIn('dnit_snv: 1.5s', logged[2])
        self.assertIn('merge 0.8s', logged[2])
        self.assertIn('stitch 0.4s', logged[2])
        self.assertIn('layer 0.2s', logged[2])
        self.assertIn('total 2.9s', logged[2])

    @patch('desire_lines.traffic_panel.QgsMessageLog.logMessage')
    def test_report_download_with_preenchidos_logs_hcm_fields(self, mock_log):
        """(e) _report_download com preenchidos loga a linha nova."""
        relatorio = {
            'feicoes': 10,
            'fontes': [
                {'id': 'dnit_snv', 'nome': 'Malha DNIT', 'removidas_inteiras': 0,
                 'aparadas': 0, 'linhas': 10, 'baixadas': 10,
                 'fora_do_recorte': 0, 'metros_removidos': 0.0},
            ],
            'costura': {'no_no': 0, 't': 0, 'costuradas': 0},
            'preenchidos': {'tipo_segmento': 10, 'pavimentado': 10, 'urbano': 3},
        }
        self.dialog._report_download(relatorio, 'malha_gisbr_sp')
        logged = [call[0][0] for call in mock_log.call_args_list]
        self.assertTrue(any('HCM fields filled from the official data: tipo_segmento 10, pavimentado 10, urbano 3' in msg for msg in logged))

    @patch('desire_lines.traffic_panel.QgsMessageLog.logMessage')
    def test_report_download_with_padrao_logs_default_fields(self, mock_log):
        """_report_download com padrao={'lanes': 5} loga linha com 'lanes 5'; sem padrao nao aparece."""
        relatorio = {
            'feicoes': 10,
            'fontes': [
                {'id': 'dnit_snv', 'nome': 'Malha DNIT', 'removidas_inteiras': 0,
                 'aparadas': 0, 'linhas': 10, 'baixadas': 10,
                 'fora_do_recorte': 0, 'metros_removidos': 0.0},
            ],
            'costura': {'no_no': 0, 't': 0, 'costuradas': 0},
            'padrao': {'lanes': 5},
        }
        self.dialog._report_download(relatorio, 'malha_gisbr_sp')
        logged = [call[0][0] for call in mock_log.call_args_list]
        self.assertTrue(any('HCM fields filled with default values (no data in the source): lanes 5' in msg for msg in logged))

        mock_log.reset_mock()
        relatorio_sem_padrao = {
            'feicoes': 10,
            'fontes': [
                {'id': 'dnit_snv', 'nome': 'Malha DNIT', 'removidas_inteiras': 0,
                 'aparadas': 0, 'linhas': 10, 'baixadas': 10,
                 'fora_do_recorte': 0, 'metros_removidos': 0.0},
            ],
            'costura': {'no_no': 0, 't': 0, 'costuradas': 0},
        }
        self.dialog._report_download(relatorio_sem_padrao, 'malha_gisbr_sp')
        logged_sem = [call[0][0] for call in mock_log.call_args_list]
        self.assertFalse(any('HCM fields filled with default values' in msg for msg in logged_sem))

    def test_report_download_sums_counts_across_sources(self):
        """removidas_inteiras and aparadas are summed across all sources in the message bar (D5)."""
        relatorio = {
            'feicoes': 200,
            'fontes': [
                {'id': 'dnit', 'nome': 'DNIT', 'removidas_inteiras': 2, 'aparadas': 1},
                {'id': 'der', 'nome': 'DER', 'removidas_inteiras': 3, 'aparadas': 2},
            ],
            'costura': {'no_no': 2, 't': 5, 'costuradas': 7},
        }
        self.dialog._report_download(relatorio, 'malha_gisbr_mg')
        self.assertEqual(self.dialog.last_message[0], 'warning')
        self.assertIn('5 removed as duplicates, 3 trimmed, 7 stitched',
                      self.dialog.last_message[1])

    def test_calibration_button_disabled_without_posts_layer(self):
        """taRunCalibration fica desabilitado sem camada de postos ou camada de alocação ou campo de contagem (D5)."""
        from qgis.core import QgsProject
        project = QgsProject.instance()
        assign_layer = self._create_calib_assign_layer()
        posts_layer = self._create_calib_posts_layer()
        project.addMapLayers([assign_layer, posts_layer])
        self.addCleanup(lambda: project.removeMapLayers([assign_layer.id(), posts_layer.id()]))

        self.dialog.taCalibAssignCombo.setLayer(assign_layer)
        self.dialog.taCountsCombo.setLayer(None)
        self.dialog._update_traffic_tab_state()
        self.assertFalse(self.dialog.taRunCalibration.isEnabled())

        self.dialog.taCountsCombo.setLayer(posts_layer)
        self.dialog.taCountField.setField('contagem')
        self.dialog._update_traffic_tab_state()
        self.assertTrue(self.dialog.taRunCalibration.isEnabled())

        self.dialog.taCalibAssignCombo.setLayer(None)
        self.dialog._update_traffic_tab_state()
        self.assertFalse(self.dialog.taRunCalibration.isEnabled())

    def test_run_calibration_missing_volume_field_critical(self):
        """Camada de alocação sem o campo 'volume' resulta em mensagem critical (D5)."""
        from qgis.core import QgsProject
        project = QgsProject.instance()
        assign_layer = self._create_calib_assign_layer(with_volume=False)
        posts_layer = self._create_calib_posts_layer()
        project.addMapLayers([assign_layer, posts_layer])
        self.addCleanup(lambda: project.removeMapLayers([assign_layer.id(), posts_layer.id()]))

        self.dialog.taCalibAssignCombo.setLayer(assign_layer)
        self.dialog.taCountsCombo.setLayer(posts_layer)
        self.dialog.taCountField.setField('contagem')

        self.dialog.run_calibration()
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('volume', self.dialog.last_message[1])

    def test_run_calibration_success_dnit_met(self):
        """Cenário que atende critério DNIT: mensagem success contendo 'met', e calibracao_geh com N feições (D5)."""
        from qgis.core import QgsProject, QgsVectorLayer

        tmpdir = tempfile.mkdtemp()
        gpkg_path = os.path.join(tmpdir, 'out.gpkg')
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))

        self.dialog.taOutputFile.setFilePath(gpkg_path)

        project = QgsProject.instance()
        assign_layer = self._create_calib_assign_layer()
        posts_layer = self._create_calib_posts_layer(count=500.0)
        project.addMapLayers([assign_layer, posts_layer])
        self.addCleanup(lambda: project.removeMapLayers([assign_layer.id(), posts_layer.id()]))

        self.dialog.taCalibAssignCombo.setLayer(assign_layer)
        self.dialog.taCountsCombo.setLayer(posts_layer)
        self.dialog.taCountField.setField('contagem')
        self.dialog.taPostIdField.setField('posto_id')

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda: project.removeMapLayers([lyr.id()]))
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_calibration()

        self.assertEqual(self.dialog.last_message[0], 'success')
        self.assertIn('met', self.dialog.last_message[1])
        self.assertNotIn('not met', self.dialog.last_message[1])

        calib_layers = project.mapLayersByName('calibracao_geh')
        self.assertEqual(len(calib_layers), 1)
        self.assertEqual(calib_layers[0].featureCount(), 1)

    def test_run_calibration_warning_dnit_not_met(self):
        """Cenário que não atende critério DNIT: mensagem warning com 'not met' (D5)."""
        from qgis.core import QgsProject, QgsVectorLayer

        tmpdir = tempfile.mkdtemp()
        gpkg_path = os.path.join(tmpdir, 'out.gpkg')
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))

        self.dialog.taOutputFile.setFilePath(gpkg_path)

        project = QgsProject.instance()
        assign_layer = self._create_calib_assign_layer()
        posts_layer = self._create_calib_posts_layer(count=100.0)
        project.addMapLayers([assign_layer, posts_layer])
        self.addCleanup(lambda: project.removeMapLayers([assign_layer.id(), posts_layer.id()]))

        self.dialog.taCalibAssignCombo.setLayer(assign_layer)
        self.dialog.taCountsCombo.setLayer(posts_layer)
        self.dialog.taCountField.setField('contagem')
        self.dialog.taPostIdField.setField('posto_id')

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda: project.removeMapLayers([lyr.id()]))
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_calibration()

        self.assertEqual(self.dialog.last_message[0], 'warning')
        self.assertIn('not met', self.dialog.last_message[1])

    def test_run_assignment_leaves_calib_assign_combo_pointing_to_published_layer(self):
        """run_assignment com o caminho de teste existente deixa taCalibAssignCombo apontando para a camada publicada (D5)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

        road_layer = self._line_layer('EPSG:32614', [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ])

        cent_layer = QgsVectorLayer('Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
        c_feats = []
        for zid, (x, y) in [(1, (700000.0, 4830005.0)), (2, (700100.0, 4830050.0))]:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()

        matrix_layer = QgsVectorLayer('None?field=origem:int&field=destino:int&field=fluxo:double', 'od', 'memory')
        m_feat = QgsFeature(matrix_layer.fields())
        m_feat.setAttribute('origem', 1)
        m_feat.setAttribute('destino', 2)
        m_feat.setAttribute('fluxo', 100.0)
        matrix_layer.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers([road_layer.id(), cent_layer.id(), matrix_layer.id()]))

        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(road_layer)
        self.dialog.taCentroidsCombo.setLayer(cent_layer)
        self.dialog.taZoneIdField.setField('zone_id')
        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('origem')
        self.dialog.taDestField.setField('destino')
        self.dialog.taValueField.setField('fluxo')

        published_layers = []
        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published_layers.append(layer)
            return layer

        self.dialog._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in published_layers]))

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_assignment()

        self.assertEqual(len(published_layers), 1)
        self.assertEqual(self.dialog.taCalibAssignCombo.currentLayer(), published_layers[0])

    def test_d5_regression_bug_standard_schema_untouched_panel_is_official(self):
        """(a) regressão do bug: camada com esquema padronizado e tipo_segmento='pista_dupla', painel intocado -> oficial (D5)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        from desire_lines.traffic import oficiais
        _tipo_qgis = {'Integer': 'int', 'Integer64': 'int64', 'Real': 'double'}
        fields_def = '&'.join(
            f'field={n}:{_tipo_qgis.get(t, "string")}'
            for n, t in oficiais.ESQUEMA_PADRONIZADO.items()
        )
        layer = QgsVectorLayer(f'LineString?crs=EPSG:31983&{fields_def}', 'roads', 'memory')
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(0.0, 0.0), QgsPointXY(100.0, 0.0)]))
        feat.setAttribute('tipo_segmento', 'pista_dupla')
        layer.dataProvider().addFeatures([feat])
        layer.updateExtents()

        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=layer,
            overrides=self.dialog._traffic_overrides(),
            field_map=self.dialog._traffic_field_map(),
            defaults=self.dialog._traffic_defaults(),
        )
        self.assertTrue(len(arcs) > 0)
        for arc in arcs:
            self.assertEqual(arc.params['tipo_segmento'], 'pista_dupla')
            self.assertEqual(arc.sources['tipo_segmento'], 'oficial')

    def test_d5_regression_bug_raw_tipopista_dup_untouched_panel_is_official(self):
        """(b) idem com o campo bruto TipoPista='DUP' -> oficial (D5)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        layer = QgsVectorLayer('LineString?crs=EPSG:31983&field=TipoPista:string', 'roads', 'memory')
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(0.0, 0.0), QgsPointXY(100.0, 0.0)]))
        feat.setAttribute('TipoPista', 'DUP')
        layer.dataProvider().addFeatures([feat])
        layer.updateExtents()

        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=layer,
            overrides=self.dialog._traffic_overrides(),
            field_map=self.dialog._traffic_field_map(),
            defaults=self.dialog._traffic_defaults(),
        )
        self.assertTrue(len(arcs) > 0)
        for arc in arcs:
            self.assertEqual(arc.params['tipo_segmento'], 'pista_dupla')
            self.assertEqual(arc.sources['tipo_segmento'], 'oficial')

    def test_d5_fix_checkbox_wins_over_data_and_is_user(self):
        """(c) Fix em '2_faixas' vence o dado e é marcado 'usuario' (D5)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
        layer = QgsVectorLayer('LineString?crs=EPSG:31983&field=tipo_segmento:string', 'roads', 'memory')
        feat = QgsFeature(layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(0.0, 0.0), QgsPointXY(100.0, 0.0)]))
        feat.setAttribute('tipo_segmento', 'pista_dupla')
        layer.dataProvider().addFeatures([feat])
        layer.updateExtents()

        editor, fix_check, _combo = self.dialog._traffic_param_widgets['tipo_segmento']
        editor.setText('2_faixas')
        fix_check.setChecked(True)

        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=layer,
            overrides=self.dialog._traffic_overrides(),
            field_map=self.dialog._traffic_field_map(),
            defaults=self.dialog._traffic_defaults(),
        )
        self.assertTrue(len(arcs) > 0)
        for arc in arcs:
            self.assertEqual(arc.params['tipo_segmento'], '2_faixas')
            self.assertEqual(arc.sources['tipo_segmento'], 'usuario')

    def test_d5_defaults_without_fix_goes_to_defaults_not_overrides(self):
        """(d) pct_veic_pesados=35 sem Fix vai para defaults e não para overrides (D5)."""
        editor, fix_check, _combo = self.dialog._traffic_param_widgets['pct_veic_pesados']
        editor.setValue(35.0)
        self.assertFalse(fix_check.isChecked())

        overrides = self.dialog._traffic_overrides()
        defaults = self.dialog._traffic_defaults()

        self.assertNotIn('pct_veic_pesados', overrides)
        self.assertIn('pct_veic_pesados', defaults)
        self.assertEqual(defaults['pct_veic_pesados'], 35.0)

    def test_d5_editor_at_default_value_in_neither_overrides_nor_defaults(self):
        """(e) editor no padrão não aparece em nenhum dos dois (D5)."""
        overrides = self.dialog._traffic_overrides()
        defaults = self.dialog._traffic_defaults()
        self.assertEqual(overrides, {})
        self.assertEqual(defaults, {})

        _editor, fix_check, _combo = self.dialog._traffic_param_widgets['pct_veic_pesados']
        self.assertFalse(fix_check.isChecked())
        self.assertNotIn('pct_veic_pesados', overrides)
        self.assertNotIn('pct_veic_pesados', defaults)

    def test_d5_provenance_note_shows_four_origins(self):
        """_provenance_note exibe oficial, complementar, padrão e usuário (D5)."""
        from desire_lines.traffic.network import Arc
        arc = Arc((1, 'fw'), 1, (0, 0), (1, 0), 100.0, 1.0, 1000.0, 'rodoviario', {},
                  {'lanes': 'oficial', 'vel_livre': 'complementar',
                   'terreno': 'padrao', 'pct_veic_pesados': 'usuario'},
                  [(0, 0), (1, 0)])
        note = self.dialog._provenance_note([arc])
        self.assertIn('1 official', note)
        self.assertIn('1 complementary', note)
        self.assertIn('1 default', note)
        self.assertIn('1 set by the user', note)

    # --- D6: complementary layer in capacity tab (step 7) ------------------

    def test_d6_compl_group_tab_placement(self):
        """(c) taComplGroup fica na página do índice 1 do taTabs (D6)."""
        tabs = self.dialog.taTabs
        self.assertEqual(tabs.count(), 5)
        capacity_page = tabs.widget(1)
        self.assertTrue(capacity_page.isAncestorOf(self.dialog.taComplGroup))

        for idx in (0, 2, 3):
            self.assertFalse(tabs.widget(idx).isAncestorOf(self.dialog.taComplGroup))

        self.assertTrue(self.dialog.taComplCombo.allowEmptyLayer())
        self.assertIsNone(self.dialog.taComplCombo.currentLayer())
        self.assertEqual(self.dialog.taComplMaxDist.value(), 30.0)
        self.assertEqual(self.dialog.taComplMaxDist.minimum(), 0.0)
        self.assertEqual(self.dialog.taComplMaxDist.maximum(), 1000.0)
        self.assertEqual(self.dialog.taComplMaxDist.suffix(), ' m')

    def test_d6_standardized_dup_with_memory_osm_complementar(self):
        """(a) malha padronizada DUP + OSM de memória com lanes=3, oneway=yes -> capacidade_hcm com src_lanes='complementar' e capacidade maior que com 2 faixas (D6)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer, QgsProject
        from desire_lines.traffic import hcm, outputs

        road_layer = QgsVectorLayer('LineString?crs=EPSG:31983&field=id:int&field=TipoPista:string', 'roads', 'memory')
        feat = QgsFeature(road_layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(500000.0, 7400000.0),
            QgsPointXY(501000.0, 7400000.0),
        ]))
        feat['id'] = 1
        feat.setAttribute('TipoPista', 'DUP')
        road_layer.dataProvider().addFeatures([feat])
        road_layer.updateExtents()

        osm_layer = QgsVectorLayer('LineString?crs=EPSG:31983&field=lanes:int&field=oneway:string', 'compl_osm', 'memory')
        feat_osm = QgsFeature(osm_layer.fields())
        feat_osm.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(500000.0, 7400010.0),
            QgsPointXY(501000.0, 7400010.0),
        ]))
        feat_osm['lanes'] = 3
        feat_osm['oneway'] = 'yes'
        osm_layer.dataProvider().addFeatures([feat_osm])
        osm_layer.updateExtents()

        project = QgsProject.instance()
        project.addMapLayers([road_layer, osm_layer])
        self.addCleanup(lambda: project.removeMapLayers([road_layer.id(), osm_layer.id()]))

        self.dialog.taNetworkCombo.setLayer(road_layer)
        self.dialog.taComplCombo.setLayer(osm_layer)

        cap_2_faixas, _ = hcm.segment_capacity({'tipo_segmento': 'pista_dupla', 'lanes': 2})

        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=road_layer,
            overrides=self.dialog._traffic_overrides(),
            field_map=self.dialog._traffic_field_map(),
            defaults=self.dialog._traffic_defaults(),
        )
        self.assertEqual(len(arcs), 1)
        arc = arcs[0]
        self.assertEqual(arc.sources['lanes'], 'complementar')
        self.assertEqual(arc.params['lanes'], 3)
        self.assertGreater(arc.capacity, cap_2_faixas)

        cap_layer = outputs.flows_to_layer(
            arcs, [0.0] * len(arcs), stats={'metodo': 'capacidade'},
            crs=road_layer.crs(), layer_name='capacidade_hcm',
        )
        f = next(cap_layer.getFeatures())
        self.assertEqual(f['src_lanes'], 'complementar')
        self.assertGreater(f['capacidade'], cap_2_faixas)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_capacity()
        self.assertEqual(self.dialog.last_message[0], 'success')
        self.assertIn('1 links with complementary data', self.dialog.last_message[1])

    def test_d6_empty_combo_matches_step_5(self):
        """(b) combo vazio -> igual ao passo 5 (D6)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer, QgsProject

        road_layer = QgsVectorLayer('LineString?crs=EPSG:31983&field=id:int&field=TipoPista:string', 'roads', 'memory')
        feat = QgsFeature(road_layer.fields())
        feat.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(500000.0, 7400000.0),
            QgsPointXY(501000.0, 7400000.0),
        ]))
        feat['id'] = 1
        feat.setAttribute('TipoPista', 'DUP')
        road_layer.dataProvider().addFeatures([feat])
        road_layer.updateExtents()

        project = QgsProject.instance()
        project.addMapLayers([road_layer])
        self.addCleanup(lambda: project.removeMapLayers([road_layer.id()]))

        self.dialog.taNetworkCombo.setLayer(road_layer)
        self.dialog.taComplCombo.setLayer(None)

        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=road_layer,
            overrides=self.dialog._traffic_overrides(),
            field_map=self.dialog._traffic_field_map(),
            defaults=self.dialog._traffic_defaults(),
        )
        self.assertTrue(len(arcs) > 0)
        for arc in arcs:
            self.assertEqual(arc.params['tipo_segmento'], 'pista_dupla')
            self.assertEqual(arc.sources['tipo_segmento'], 'oficial')
            self.assertEqual(arc.sources['lanes'], 'padrao')
            self.assertEqual(arc.params['lanes'], 2)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_capacity()
        self.assertEqual(self.dialog.last_message[0], 'success')
        self.assertNotIn('links with complementary data', self.dialog.last_message[1])

    def test_d6_runtime_error_becomes_critical_message(self):
        """RuntimeError do cruzamento espacial vira critical, sem except mudo (D6)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

        road_layer = QgsVectorLayer('LineString?crs=EPSG:4326&field=id:int', 'roads_geo', 'memory')
        compl_layer = QgsVectorLayer('LineString?crs=EPSG:4326&field=lanes:int', 'compl', 'memory')

        with patch('desire_lines.aon.pick_metric_crs', return_value=(None, None)):
            res = self.dialog.build_traffic_network(
                road_layer=road_layer,
                compl_layer=compl_layer,
            )
        self.assertEqual(res, (None, [], {}, []))
        self.assertEqual(self.dialog.last_message[0], 'critical')

    # --- D4: connector speed and capacity in assignment tab -----------------

    def test_d4_connector_widgets_in_assignment_tab_with_defaults(self):
        """taConnSpeed e taConnCapacity existem na aba Alocação com defaults 999 e 999999 (D4)."""
        tabs = self.dialog.taTabs
        assignment_page = tabs.widget(2)
        self.assertTrue(assignment_page.isAncestorOf(self.dialog.taConnSpeed))
        self.assertTrue(assignment_page.isAncestorOf(self.dialog.taConnCapacity))
        self.assertTrue(self.dialog.taAssignGroup.isAncestorOf(self.dialog.taConnSpeed))
        self.assertTrue(self.dialog.taAssignGroup.isAncestorOf(self.dialog.taConnCapacity))
        for idx in (0, 1, 3):
            self.assertFalse(tabs.widget(idx).isAncestorOf(self.dialog.taConnSpeed))
            self.assertFalse(tabs.widget(idx).isAncestorOf(self.dialog.taConnCapacity))
        self.assertEqual(self.dialog.taConnSpeed.value(), 999.0)
        self.assertEqual(self.dialog.taConnCapacity.value(), 999999.0)

    def test_d4_build_traffic_network_forwards_connector_params(self):
        """build_traffic_network repassa connector_ffs_kmh e connector_capacity_vph aos conectores (D4)."""
        _g, default_arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS,
            centroids=CENTROIDS,
            max_dist_m=50.0,
        )
        default_conns = [a for a in default_arcs if a.scope == network.CONNECTOR_LINK_ID]
        self.assertEqual(len(default_conns), 4)
        for arc in default_conns:
            expected_t0 = network.calculate_free_flow_time(arc.length, network.CONNECTOR_FFS_KMH)
            self.assertAlmostEqual(arc.t0, expected_t0)
            self.assertEqual(arc.capacity, network.CONNECTOR_CAPACITY_VPH)

        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS,
            centroids=CENTROIDS,
            max_dist_m=50.0,
            connector_ffs_kmh=50,
            connector_capacity_vph=1234,
        )
        conn_arcs = [a for a in arcs if a.scope == network.CONNECTOR_LINK_ID]
        self.assertEqual(len(conn_arcs), 4)
        for arc in conn_arcs:
            expected_t0 = network.calculate_free_flow_time(arc.length, 50)
            self.assertAlmostEqual(arc.t0, expected_t0)
            self.assertEqual(arc.capacity, 1234.0)

    def test_d6_build_traffic_network_n_conectores_e_subzonas(self):
        """build_traffic_network com n_conectores=2: sub-zonas e mapa por zona; k=1 mantém o contrato."""
        roads = [
            {'id': 1, 'geometry': [(0, 0), (100, 0)]},
            {'id': 2, 'geometry': [(100, 0), (100, 100)]},
        ]
        # Z0 no cotovelo projeta nos dois links; Z1 só no link 1 (max 50 m)
        centroids = [(95.0, 5.0), (0.0, -10.0)]
        kwargs = dict(
            road_layer=roads,
            centroids=centroids,
            zone_keys=['Z0', 'Z1'],
            max_dist_m=50.0,
        )

        _g, arcs_k1, zone_node_k1, _unc = self.dialog.build_traffic_network(
            **kwargs)
        # Contrato de sempre: nó virtual 2-tupla e traffic_conectores_zona None
        self.assertEqual(
            zone_node_k1,
            {'Z0': (network.CONNECTOR_LINK_ID, 0),
             'Z1': (network.CONNECTOR_LINK_ID, 1)})
        self.assertIsNone(self.dialog.traffic_conectores_zona)
        self.assertEqual(
            sorted(str(a.arc_id) for a in arcs_k1
                   if a.scope == network.CONNECTOR_LINK_ID),
            sorted(["('conector-0', 'fw')", "('conector-0', 'bw')",
                    "('conector-1', 'fw')", "('conector-1', 'bw')"]))

        _g, arcs_k2, zone_node_k2, _unc2 = self.dialog.build_traffic_network(
            n_conectores=2, **kwargs)
        self.assertEqual(
            zone_node_k2,
            {'Z0': (network.CONNECTOR_LINK_ID, 0, 0),
             'Z1': (network.CONNECTOR_LINK_ID, 1, 0)})
        self.assertEqual(
            self.dialog.traffic_conectores_zona,
            {'Z0': [(network.CONNECTOR_LINK_ID, 0, 0),
                    (network.CONNECTOR_LINK_ID, 0, 1)],
             'Z1': [(network.CONNECTOR_LINK_ID, 1, 0)]})
        self.assertEqual(
            sorted(str(a.arc_id) for a in arcs_k2
                   if a.scope == network.CONNECTOR_LINK_ID),
            sorted(["('conector-0-0', 'fw')", "('conector-0-0', 'bw')",
                    "('conector-0-1', 'fw')", "('conector-0-1', 'bw')",
                    "('conector-1-0', 'fw')", "('conector-1-0', 'bw')"]))

        # Nova rodada com o padrão k=1 reseta o mapa de sub-zonas
        _g, _arcs, _zn, _unc3 = self.dialog.build_traffic_network(**kwargs)
        self.assertIsNone(self.dialog.traffic_conectores_zona)

    def test_d6_build_traffic_network_repassa_classes_proibidas(self):
        """classes_proibidas desvia a âncora do link proibido para a via local."""
        roads = [
            {'id': 'mw', 'geometry': [(0, 0), (100, 0)],
             'highway': 'motorway'},
            {'id': 'local', 'geometry': [(0, 30), (100, 30)],
             'highway': 'residential'},
        ]
        _g, arcs, _zn, _unc = self.dialog.build_traffic_network(
            road_layer=roads, centroids=[(50.0, 5.0)],
            zone_keys=['Z'], max_dist_m=50.0,
            classes_proibidas=('motorway',),
        )
        conn_fw = next(a for a in arcs
                       if a.scope == network.CONNECTOR_LINK_ID and a.forward)
        self.assertEqual(conn_fw.to_node, (50.0, 30.0))

    def test_d5_export_calibrated_od_starts_disabled(self):
        """taExportCalibratedOd começa desabilitado, após taRunCalibration, com tooltip de D5."""
        self.assertIsNone(self.dialog._last_calib_factor)
        self.assertFalse(self.dialog.taExportCalibratedOd.isEnabled())

        calib_page = self.dialog.taTabs.widget(3)
        self.assertTrue(calib_page.isAncestorOf(self.dialog.taExportCalibratedOd))
        layout = self.dialog.taCalibButtonsLayout
        run_idx = layout.indexOf(self.dialog.taRunCalibration)
        exp_idx = layout.indexOf(self.dialog.taExportCalibratedOd)
        self.assertEqual(exp_idx, run_idx + 1)
        self.assertEqual(
            self.dialog.taExportCalibratedOd.toolTip(),
            'OD matrix of the Assignment tab multiplied by the factor of the '
            'last calibration. With MSA/Frank-Wolfe the assigned volumes are '
            'not exactly proportional to the demand — re-run the assignment '
            'to check.',
        )

    def test_d5_export_calibrated_od_enabled_with_factor_and_matrix(self):
        """Com _last_calib_factor definido e matriz-tabela com os três campos, o botão habilita (D5)."""
        from qgis.core import QgsProject

        matrix_layer = self._create_od_matrix_layer([(1, 2, 100.0)])
        project = QgsProject.instance()
        project.addMapLayers([matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers([matrix_layer.id()]))

        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('orig_id')
        self.dialog.taDestField.setField('dest_id')
        self.dialog.taValueField.setField('demanda_h')
        self.dialog._update_traffic_tab_state()
        self.assertFalse(self.dialog.taExportCalibratedOd.isEnabled())

        self.dialog._last_calib_factor = 1.5
        self.dialog._update_traffic_tab_state()
        self.assertTrue(self.dialog.taExportCalibratedOd.isEnabled())

        self.dialog.taMatrixCombo.setLayer(None)
        self.dialog._update_traffic_tab_state()
        self.assertFalse(self.dialog.taExportCalibratedOd.isEnabled())

    def test_d5_export_calibrated_od_writes_csv_with_scaled_demand_and_field_names(self):
        """export_calibrated_od grava CSV com demanda × fator e nomes de campo da aba Alocação (D5)."""
        import csv
        from qgis.core import QgsProject

        matrix_layer = self._create_od_matrix_layer(
            [(1, 2, 100.0), (2, 3, 40.5), (3, 1, None)],
            fields=('zona_o', 'zona_d', 'fluxo_vph'),
        )
        project = QgsProject.instance()
        project.addMapLayers([matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers([matrix_layer.id()]))

        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('zona_o')
        self.dialog.taDestField.setField('zona_d')
        self.dialog.taValueField.setField('fluxo_vph')
        self.dialog._last_calib_factor = 1.25
        self.dialog._update_traffic_tab_state()
        self.assertTrue(self.dialog.taExportCalibratedOd.isEnabled())

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        csv_path = os.path.join(tmpdir, 'od_calibrada.csv')

        with patch('desire_lines.traffic_panel.QFileDialog.getSaveFileName',
                   return_value=(csv_path, 'CSV files (*.csv)')):
            self.dialog.export_calibrated_od()

        self.assertTrue(os.path.exists(csv_path))
        with open(csv_path, 'r', encoding='utf-8', newline='') as f:
            rows = list(csv.reader(f, delimiter=','))

        self.assertEqual(
            rows,
            [
                ['zona_o', 'zona_d', 'fluxo_vph'],
                ['1', '2', '125.0000'],
                ['2', '3', '50.6250'],
            ],
        )
        self.assertEqual(self.dialog.last_message[0], 'success')
        self.assertIn(csv_path, self.dialog.last_message[1])
        self.assertIn('2 pair(s)', self.dialog.last_message[1])
        self.assertIn('1.25', self.dialog.last_message[1])
        self.assertIn('1 row(s) ignored', self.dialog.last_message[1])

    def test_d5_export_calibrated_od_cancel_dialog_writes_nothing(self):
        """Cancelar o diálogo em export_calibrated_od não grava nada (D5)."""
        from qgis.core import QgsProject

        matrix_layer = self._create_od_matrix_layer([(1, 2, 100.0)])
        project = QgsProject.instance()
        project.addMapLayers([matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers([matrix_layer.id()]))

        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('orig_id')
        self.dialog.taDestField.setField('dest_id')
        self.dialog.taValueField.setField('demanda_h')
        self.dialog._last_calib_factor = 2.0
        self.dialog._update_traffic_tab_state()
        self.dialog.last_message = None

        with patch('desire_lines.traffic_panel.QFileDialog.getSaveFileName',
                   return_value=('', '')), \
             patch('desire_lines.traffic.calibration.escrever_matriz_od_csv') as mock_write:
            self.dialog.export_calibrated_od()

        mock_write.assert_not_called()
        self.assertIsNone(self.dialog.last_message)

    def test_d5_run_calibration_records_factor_and_enables_export(self):
        """run_calibration bem-sucedida grava _last_calib_factor e habilita taExportCalibratedOd (D5)."""
        from qgis.core import QgsProject, QgsVectorLayer

        tmpdir = tempfile.mkdtemp()
        gpkg_path = os.path.join(tmpdir, 'out.gpkg')
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(gpkg_path)

        project = QgsProject.instance()
        assign_layer = self._create_calib_assign_layer()
        posts_layer = self._create_calib_posts_layer(count=750.0)
        matrix_layer = self._create_od_matrix_layer([(1, 2, 100.0)])
        project.addMapLayers([assign_layer, posts_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers(
            [assign_layer.id(), posts_layer.id(), matrix_layer.id()]))

        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('orig_id')
        self.dialog.taDestField.setField('dest_id')
        self.dialog.taValueField.setField('demanda_h')

        self.dialog.taCalibAssignCombo.setLayer(assign_layer)
        self.dialog.taCountsCombo.setLayer(posts_layer)
        self.dialog.taCountField.setField('contagem')
        self.dialog.taPostIdField.setField('posto_id')
        self.dialog.taCalibFactor.setValue(1.5)

        self.assertFalse(self.dialog.taExportCalibratedOd.isEnabled())

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda: project.removeMapLayers([lyr.id()]))
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_calibration()

        self.assertAlmostEqual(self.dialog._last_calib_factor, 1.5)
        self.assertTrue(self.dialog.taExportCalibratedOd.isEnabled())

    def test_d5_export_calibrated_od_io_error_pushes_critical(self):
        """Erro de E/S ao gravar o CSV gera mensagem critical em vez de exceção silenciosa (D5)."""
        from qgis.core import QgsProject

        matrix_layer = self._create_od_matrix_layer([(1, 2, 100.0)])
        project = QgsProject.instance()
        project.addMapLayers([matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers([matrix_layer.id()]))

        self.dialog.taMatrixCombo.setLayer(matrix_layer)
        self.dialog.taOriginField.setField('orig_id')
        self.dialog.taDestField.setField('dest_id')
        self.dialog.taValueField.setField('demanda_h')
        self.dialog._last_calib_factor = 1.5

        with patch('desire_lines.traffic_panel.QFileDialog.getSaveFileName',
                   return_value=('/nonexistent_dir_xyz/od.csv', 'CSV files (*.csv)')):
            self.dialog.export_calibrated_od()

        self.assertEqual(self.dialog.last_message[0], 'critical')

    # --- D5 (ODME): _prepare_assignment, read_od_pairs(with_ids=...), _publish_traffic_layer(layer_name=...) ---

    def test_read_od_pairs_with_ids_returns_original_int_and_str_ids_and_unmatched(self):
        """read_od_pairs(with_ids=True) devolve ids originais (int e str) paralelos aos pares e conta não casados (D5)."""
        _g, _arcs, zone_node_int, _unc = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, zone_keys=[1, 2],
            max_dist_m=50.0)
        int_rows = [
            {'origem': 1, 'destino': 2, 'fluxo': 250},
            {'origem': 999, 'destino': 2, 'fluxo': 50},
            {'origem': 1, 'destino': 2, 'fluxo': 'invalido'},
            {'origem': 2, 'destino': 1, 'fluxo': 100},
        ]

        # Sem kwarg: dupla de sempre
        res_default = self.dialog.read_od_pairs(
            int_rows, zone_node_int,
            origin_field='origem', dest_field='destino', value_field='fluxo')
        self.assertEqual(len(res_default), 2)
        self.assertEqual(
            res_default[0],
            [(zone_node_int[1], zone_node_int[2], 250.0),
             (zone_node_int[2], zone_node_int[1], 100.0)],
        )
        self.assertEqual(res_default[1], 2)

        # Com with_ids=True e ids int
        od_pairs, unmatched, od_ids = self.dialog.read_od_pairs(
            int_rows, zone_node_int,
            origin_field='origem', dest_field='destino', value_field='fluxo',
            with_ids=True)
        self.assertEqual(od_pairs, res_default[0])
        self.assertEqual(unmatched, 2)
        self.assertEqual(od_ids, [(1, 2), (2, 1)])
        for o_id, d_id in od_ids:
            self.assertIsInstance(o_id, int)
            self.assertIsInstance(d_id, int)

        # Com with_ids=True e ids str numéricos (preserva str original, sem coagir)
        str_num_rows = [
            {'origem': '01', 'destino': '02', 'fluxo': 40},
            {'origem': '99', 'destino': '02', 'fluxo': 10},
        ]
        pairs_snum, unm_snum, ids_snum = self.dialog.read_od_pairs(
            str_num_rows, zone_node_int,
            origin_field='origem', dest_field='destino', value_field='fluxo',
            with_ids=True)
        self.assertEqual(pairs_snum, [(zone_node_int[1], zone_node_int[2], 40.0)])
        self.assertEqual(unm_snum, 1)
        self.assertEqual(ids_snum, [('01', '02')])
        self.assertIsInstance(ids_snum[0][0], str)
        self.assertIsInstance(ids_snum[0][1], str)

        # Com with_ids=True e ids str textuais
        _g2, _arcs2, zone_node_str, _unc2 = self.dialog.build_traffic_network(
            road_layer=ROADS, centroids=CENTROIDS, zone_keys=['ZA', 'ZB'],
            max_dist_m=50.0)
        str_rows = [
            {'origem': 'ZA', 'destino': 'ZB', 'fluxo': 80},
            {'origem': 'ZZ', 'destino': 'ZB', 'fluxo': 15},
        ]
        pairs_str, unm_str, ids_str = self.dialog.read_od_pairs(
            str_rows, zone_node_str,
            origin_field='origem', dest_field='destino', value_field='fluxo',
            with_ids=True)
        self.assertEqual(pairs_str, [(zone_node_str['ZA'], zone_node_str['ZB'], 80.0)])
        self.assertEqual(unm_str, 1)
        self.assertEqual(ids_str, [('ZA', 'ZB')])
        self.assertIsInstance(ids_str[0][0], str)
        self.assertIsInstance(ids_str[0][1], str)

        # Matriz None
        self.assertEqual(self.dialog.read_od_pairs(None, zone_node_int), ([], 0))
        self.assertEqual(
            self.dialog.read_od_pairs(None, zone_node_int, with_ids=True),
            ([], 0, []),
        )

    def test_publish_traffic_layer_accepts_optional_layer_name(self):
        """_publish_traffic_layer aceita layer_name opcional e mantém comportamento quando None (D5)."""
        self.dialog._write_layer_to_gpkg = MagicMock(return_value=None)
        self.dialog._publish_traffic_layer(
            arcs=[], flows=[], stats={'metodo': 'fw'}, crs=None,
            layer_name='alocacao_odme')
        self.dialog._write_layer_to_gpkg.assert_called_once()
        mem_layer, table_name = self.dialog._write_layer_to_gpkg.call_args[0]
        self.assertEqual(table_name, 'alocacao_odme')
        self.assertEqual(mem_layer.name(), 'alocacao_odme')

        self.dialog._write_layer_to_gpkg.reset_mock()
        self.dialog._publish_traffic_layer(
            arcs=[], flows=[], stats={'metodo': 'msa'}, crs=None,
            table=None, layer_name=None)
        self.dialog._write_layer_to_gpkg.assert_called_once()
        self.assertEqual(
            self.dialog._write_layer_to_gpkg.call_args[0][1], 'alocacao_msa')

    def test_prepare_assignment_builds_network_reads_od_and_preserves_early_returns(self):
        """_prepare_assignment monta rede e lê matriz, com os mesmos erros e retornos antecipados (D5)."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

        road_layer = self._line_layer('EPSG:32614', [
            [(700000.0, 4830000.0), (700100.0, 4830000.0)],
            [(700100.0, 4830000.0), (700100.0, 4830100.0)],
        ])
        empty_cent = QgsVectorLayer('Point?crs=EPSG:32614&field=zone_id:int', 'empty_cent', 'memory')
        cent_layer = QgsVectorLayer('Point?crs=EPSG:32614&field=zone_id:int', 'centroids', 'memory')
        c_feats = []
        for zid, (x, y) in [(1, (700000.0, 4830005.0)), (2, (700100.0, 4830050.0))]:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()

        bad_matrix = self._create_od_matrix_layer([(99, 100, 50.0)], fields=('origem', 'destino', 'fluxo'))
        ok_matrix = self._create_od_matrix_layer([(1, 2, 100.0), (99, 2, 5.0)], fields=('origem', 'destino', 'fluxo'))

        project = QgsProject.instance()
        layers = [road_layer, empty_cent, cent_layer, bad_matrix, ok_matrix]
        project.addMapLayers(layers)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in layers]))

        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(road_layer)

        # 1. Centroides vazios -> critical e None
        self.dialog.taCentroidsCombo.setLayer(empty_cent)
        self.dialog.taZoneIdField.setField('zone_id')
        self.assertIsNone(self.dialog._prepare_assignment())
        self.assertEqual(
            self.dialog.last_message,
            ('critical', 'The centroids layer has no usable geometry.'),
        )

        # 2. Nenhum par OD casa com centroides -> critical e None
        self.dialog.taCentroidsCombo.setLayer(cent_layer)
        self.dialog.taZoneIdField.setField('zone_id')
        self.dialog.taMatrixCombo.setLayer(bad_matrix)
        self.dialog.taOriginField.setField('origem')
        self.dialog.taDestField.setField('destino')
        self.dialog.taValueField.setField('fluxo')
        self.assertIsNone(self.dialog._prepare_assignment())
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('No OD pair matches the connected centroids', self.dialog.last_message[1])

        # 3. Fluxo válido: sem with_ids e com with_ids=True
        self.dialog.taMatrixCombo.setLayer(ok_matrix)
        self.dialog.taOriginField.setField('origem')
        self.dialog.taDestField.setField('destino')
        self.dialog.taValueField.setField('fluxo')

        prepared = self.dialog._prepare_assignment()
        self.assertIsNotNone(prepared)
        self.assertEqual(len(prepared), 5)
        g, arcs, zone_node, od_pairs, unmatched = prepared
        self.assertIsNotNone(g)
        self.assertGreater(len(arcs), 0)
        self.assertEqual(sorted(zone_node), [1, 2])
        self.assertEqual(od_pairs, [(zone_node[1], zone_node[2], 100.0)])
        self.assertEqual(unmatched, 1)

        prepared_ids = self.dialog._prepare_assignment(with_ids=True)
        self.assertIsNotNone(prepared_ids)
        self.assertEqual(len(prepared_ids), 6)
        _g2, _arcs2, zn2, pairs2, unm2, od_ids = prepared_ids
        self.assertEqual(pairs2, [(zn2[1], zn2[2], 100.0)])
        self.assertEqual(unm2, 1)
        self.assertEqual(od_ids, [(1, 2)])

    def test_odme_widgets_in_calibration_tab_with_defaults_and_tooltip(self):
        """taOdmeGroup e taRunOdme ficam só na aba Calibração, com defaults 5/10 e tooltip de D5."""
        tabs = self.dialog.taTabs
        calib_page = tabs.widget(3)
        self.assertTrue(calib_page.isAncestorOf(self.dialog.taOdmeGroup))
        self.assertTrue(calib_page.isAncestorOf(self.dialog.taRunOdme))
        self.assertTrue(self.dialog.taOdmeGroup.isAncestorOf(self.dialog.taOdmeOuterIter))
        self.assertTrue(self.dialog.taOdmeGroup.isAncestorOf(self.dialog.taOdmeInnerIter))
        for idx in (0, 1, 2):
            self.assertFalse(tabs.widget(idx).isAncestorOf(self.dialog.taOdmeGroup))
            self.assertFalse(tabs.widget(idx).isAncestorOf(self.dialog.taRunOdme))

        self.assertEqual(self.dialog.taOdmeOuterIter.value(), 5)
        self.assertEqual(self.dialog.taOdmeOuterIter.minimum(), 1)
        self.assertEqual(self.dialog.taOdmeOuterIter.maximum(), 50)
        self.assertEqual(self.dialog.taOdmeInnerIter.value(), 10)
        self.assertEqual(self.dialog.taOdmeInnerIter.minimum(), 1)
        self.assertEqual(self.dialog.taOdmeInnerIter.maximum(), 100)

        layout = self.dialog.taCalibButtonsLayout
        exp_idx = layout.indexOf(self.dialog.taExportCalibratedOd)
        odme_idx = layout.indexOf(self.dialog.taRunOdme)
        self.assertEqual(odme_idx, exp_idx + 1)
        self.assertEqual(
            self.dialog.taRunOdme.toolTip(),
            'Adjusts the Assignment-tab OD matrix so that assigned volumes '
            'match the counts (Spiess gradient). Empty cells stay empty and '
            'pairs that cross no count post are unchanged. Writes table '
            'matriz_od_odme and layer alocacao_odme.',
        )

    def test_odme_button_enabling_rule_with_sioux_falls_fixtures(self):
        """taRunOdme começa desabilitado e habilita com entradas de Alocação + postos + campo de contagem, sem exigir taCalibAssignCombo (D5)."""
        from qgis.core import QgsProject
        from test import sioux_falls

        self.assertFalse(self.dialog.taRunOdme.isEnabled())

        sf_roads = sioux_falls.road_layer('EPSG:32614', tntp_attrs=True)
        sf_cents = self._create_sioux_falls_centroids_layer('EPSG:32614')
        sf_matrix = self._create_od_matrix_layer(
            sioux_falls.load_trips()[:10],
            fields=('zona_orig', 'zona_dest', 'viagens_h'),
        )
        sf_posts = self._create_posts_layer(
            [('P1', (682000.0, 4820000.0), 1000.0)],
            crs_auth='EPSG:32614',
        )

        project = QgsProject.instance()
        layers = [sf_roads, sf_cents, sf_matrix, sf_posts]
        project.addMapLayers(layers)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in layers]))

        # Entradas da aba Alocação sem postos -> ainda desabilitado
        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(sf_roads)
        self.dialog.taCentroidsCombo.setLayer(sf_cents)
        self.dialog.taZoneIdField.setField('zone_id')
        self.dialog.taMatrixCombo.setLayer(sf_matrix)
        self.dialog.taOriginField.setField('zona_orig')
        self.dialog.taDestField.setField('zona_dest')
        self.dialog.taValueField.setField('viagens_h')
        self.dialog.taCalibAssignCombo.setLayer(None)
        self.dialog.taCountsCombo.setLayer(None)
        self.dialog._update_traffic_tab_state()
        self.assertTrue(self.dialog.taRunAssign.isEnabled())
        self.assertFalse(self.dialog.taRunOdme.isEnabled())

        # Adiciona postos + campo de contagem (sem taCalibAssignCombo) -> habilita
        self.dialog.taCountsCombo.setLayer(sf_posts)
        self.dialog.taCountField.setField('contagem')
        self.dialog._update_traffic_tab_state()
        self.assertIsNone(self.dialog.taCalibAssignCombo.currentLayer())
        self.assertFalse(self.dialog.taRunCalibration.isEnabled())
        self.assertTrue(self.dialog.taRunOdme.isEnabled())

        # Remove a matriz -> desabilita
        self.dialog.taMatrixCombo.setLayer(None)
        self.dialog._update_traffic_tab_state()
        self.assertFalse(self.dialog.taRunOdme.isEnabled())

    def test_odme_sioux_falls_end_to_end_factor_invariance_and_reload(self):
        """Ponta a ponta em Sioux Falls: alocacao_odme, matriz_od_odme, %RMSE antes->depois, fator=2 (D3) e recarga no taMatrixCombo."""
        from qgis.core import QgsProject, QgsVectorLayer, Qgis
        from desire_lines.traffic import assignment, counts, outputs
        from test import sioux_falls

        sioux_falls.init_processing()

        tmpdir = tempfile.mkdtemp()
        gpkg_path = os.path.join(tmpdir, 'odme_sf.gpkg')
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(gpkg_path)

        sf_roads = sioux_falls.road_layer('EPSG:32614', tntp_attrs=True)
        sf_cents = self._create_sioux_falls_centroids_layer('EPSG:32614')
        ref_trips = sioux_falls.load_trips()
        seed_trips = [(o, d, dem * 0.7) for o, d, dem in ref_trips]
        fields = ('zona_orig', 'zona_dest', 'viagens_h')
        ref_matrix = self._create_od_matrix_layer(ref_trips, fields=fields)
        seed_matrix = self._create_od_matrix_layer(seed_trips, fields=fields)

        project = QgsProject.instance()
        base_layers = [sf_roads, sf_cents, ref_matrix, seed_matrix]
        project.addMapLayers(base_layers)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in base_layers]))

        # Configura painel para AoN e calcula volumes de referência para montar ~10 postos
        self.dialog.taNetFromLayer.setChecked(True)
        self.dialog.taNetworkCombo.setLayer(sf_roads)
        self.dialog.taCentroidsCombo.setLayer(sf_cents)
        self.dialog.taZoneIdField.setField('zone_id')
        self.dialog.taMatrixCombo.setLayer(ref_matrix)
        self.dialog.taOriginField.setField('zona_orig')
        self.dialog.taDestField.setField('zona_dest')
        self.dialog.taValueField.setField('viagens_h')
        self.dialog.taMethod.setCurrentIndex(0)  # AoN

        g_ref, arcs_ref, _zn_ref, od_ref, _unm_ref = self.dialog._prepare_assignment()
        flows_ref, _, stats_ref = assignment.assign(
            g_ref, arcs_ref, od_ref, method='aon'
        )
        ref_assign_layer = outputs.flows_to_layer(
            arcs_ref, flows_ref, stats=stats_ref, crs=self.dialog.traffic_crs
        )

        # Escolhe ~10 links distintos com volume > 0 nos pontos médios
        cand_points = []
        seen_midpoints = set()
        for feat in ref_assign_layer.getFeatures():
            if (feat['volume'] or 0.0) <= 0.0:
                continue
            geom = feat.geometry()
            mid = geom.interpolate(geom.length() * 0.5).asPoint()
            key = (round(mid.x(), 1), round(mid.y(), 1))
            if key in seen_midpoints:
                continue
            seen_midpoints.add(key)
            cand_points.append((mid.x(), mid.y()))
        step = max(1, len(cand_points) // 10)
        chosen_pts = cand_points[::step][:10]
        self.assertEqual(len(chosen_pts), 10)

        probe_layer = self._create_posts_layer(
            [(f'P{i+1}', pt, 1.0) for i, pt in enumerate(chosen_pts)],
            crs_auth=self.dialog.traffic_crs.authid(),
        )
        ref_matched, _ = counts.casar_postos(
            assign_layer=ref_assign_layer,
            posts_layer=probe_layer,
            count_field='contagem',
            id_field='posto_id',
            max_dist_m=200.0,
            fator=1.0,
            transform_context=project.transformContext(),
        )
        posts_data_f1 = [
            (r['posto'], chosen_pts[i], r['modelado'])
            for i, r in enumerate(ref_matched)
            if r['faixa'] != 'sem_link' and r['modelado'] > 0.0
        ]
        self.assertGreaterEqual(len(posts_data_f1), 8)

        posts_f1 = self._create_posts_layer(
            posts_data_f1, crs_auth=self.dialog.traffic_crs.authid()
        )
        posts_f2 = self._create_posts_layer(
            [(pid, pt, val * 2.0) for pid, pt, val in posts_data_f1],
            crs_auth=self.dialog.traffic_crs.authid(),
        )
        project.addMapLayers([posts_f1, posts_f2])
        self.addCleanup(lambda: project.removeMapLayers([posts_f1.id(), posts_f2.id()]))

        # Configura matriz semente (0.7x) e postos com fator=1
        self.dialog.taMatrixCombo.setLayer(seed_matrix)
        self.dialog.taOriginField.setField('zona_orig')
        self.dialog.taDestField.setField('zona_dest')
        self.dialog.taValueField.setField('viagens_h')
        self.dialog.taCountsCombo.setLayer(posts_f1)
        self.dialog.taCountField.setField('contagem')
        self.dialog.taPostIdField.setField('posto_id')
        self.dialog.taCalibFactor.setValue(1.0)
        self.dialog.taOdmeOuterIter.setValue(5)
        self.dialog.taOdmeInnerIter.setValue(10)

        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_odme()

        # Saídas alocacao_odme e matriz_od_odme presentes e válidas
        self.assertIn('alocacao_odme', added_layers)
        self.assertIn('matriz_od_odme', added_layers)
        aloc_layer = added_layers['alocacao_odme']
        mat_layer_f1 = added_layers['matriz_od_odme']
        self.assertTrue(aloc_layer.isValid())
        self.assertTrue(mat_layer_f1.isValid())
        self.assertEqual(self.dialog.taCalibAssignCombo.currentLayer(), aloc_layer)

        # matriz_od_odme não tem geometria e preserva os mesmos nomes de campo da entrada
        no_geom = (
            Qgis.GeometryType.Null
            if hasattr(Qgis, 'GeometryType')
            else 4
        )
        self.assertEqual(mat_layer_f1.geometryType(), no_geom)
        mat_field_names = [f.name() for f in mat_layer_f1.fields()]
        for fname in fields:
            self.assertIn(fname, mat_field_names)

        # Total de viagens sobe em relação à semente (0.7x)
        seed_total = sum(d for _, _, d in seed_trips)
        rows_f1 = {
            (int(f['zona_orig']), int(f['zona_dest'])): float(f['viagens_h'])
            for f in mat_layer_f1.getFeatures()
        }
        self.assertEqual(len(rows_f1), len(seed_trips))
        self.assertGreater(sum(rows_f1.values()), seed_total)

        # Mensagem success/warning contém %RMSE antes -> depois
        level, msg = self.dialog.last_message
        self.assertIn(level, ('success', 'warning'))
        self.assertIn('%RMSE', msg)
        self.assertIn('→', msg)

        # D3: fator=2 e contagens x 2 produzem a mesma matriz estimada
        gpkg_path_f2 = os.path.join(tmpdir, 'odme_sf_f2.gpkg')
        self.dialog.taOutputFile.setFilePath(gpkg_path_f2)
        self.dialog.taCountsCombo.setLayer(posts_f2)
        self.dialog.taCountField.setField('contagem')
        self.dialog.taCalibFactor.setValue(2.0)
        added_layers.clear()

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_odme()

        self.assertIn('matriz_od_odme', added_layers)
        mat_layer_f2 = added_layers['matriz_od_odme']
        rows_f2 = {
            (int(f['zona_orig']), int(f['zona_dest'])): float(f['viagens_h'])
            for f in mat_layer_f2.getFeatures()
        }
        self.assertEqual(set(rows_f2.keys()), set(rows_f1.keys()))
        for pair, val1 in rows_f1.items():
            self.assertAlmostEqual(rows_f2[pair], val1, places=4)

        # Recarregar matriz_od_odme no taMatrixCombo e rodar run_assignment funciona
        gpkg_path_re = os.path.join(tmpdir, 'odme_reload.gpkg')
        self.dialog.taOutputFile.setFilePath(gpkg_path_re)
        self.dialog.taMatrixCombo.setLayer(mat_layer_f1)
        self.dialog.taOriginField.setField('zona_orig')
        self.dialog.taDestField.setField('zona_dest')
        self.dialog.taValueField.setField('viagens_h')
        self.dialog._update_traffic_tab_state()
        self.assertEqual(self.dialog.taMatrixCombo.currentLayer(), mat_layer_f1)
        self.assertTrue(self.dialog.taRunAssign.isEnabled())

        added_layers.clear()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_assignment()

        self.assertEqual(self.dialog.last_message[0], 'success')
        self.assertIn('alocacao_aon', added_layers)
        self.assertTrue(added_layers['alocacao_aon'].isValid())

    def test_classes_default_is_single_class(self):
        """Tabela vazia = classe única: taValueField ativo, unidade veh/h e K desabilitado."""
        d = self.dialog
        self.assertEqual(d.taClassTable.rowCount(), 0)
        self.assertFalse(d._is_multiclass())
        self.assertTrue(d.taValueField.isEnabled())
        self.assertEqual(d.taMatrixUnit.currentData(), 'hora')
        self.assertFalse(d.taPeakFactorK.isEnabled())
        self.assertEqual(d.taClassTable.columnCount(), 3)
        for nome in ('taClassAdd', 'taClassRemove', 'taClassPnt'):
            self.assertTrue(hasattr(d, nome))
        self.assertTrue(d.taAssignGroup.isAncestorOf(d.taMatrixUnit))
        self.assertTrue(d.taClassGroup.isAncestorOf(d.taClassTable))

    def test_classes_add_remove_toggle_multiclass_mode(self):
        d = self.dialog
        d.taClassAdd.click()
        self.assertTrue(d._is_multiclass())
        self.assertFalse(d.taValueField.isEnabled())
        d.taClassRemove.click()
        self.assertFalse(d._is_multiclass())
        self.assertTrue(d.taValueField.isEnabled())

    def test_pnt_preset_fills_rows_unit_and_k(self):
        """O preset PNT cria as 3 linhas (UCP 1/2/2, pesado em P_I e P_II), veh/dia e K = 0,10."""
        from desire_lines.traffic import multiclass
        self._multiclass_setup(with_p2=False)
        d = self.dialog
        d.taClassPnt.click()
        specs = d._class_specs()
        self.assertEqual([x['ucp'] for x in specs], [1.0, 2.0, 2.0])
        self.assertEqual([x['heavy'] for x in specs], [False, True, True])
        # Campos casados pelo nome; Matriz_P_II não existe na camada: fica vazio
        self.assertEqual([x['field'] for x in specs], ['Matriz_L', 'Matriz_P_I', ''])
        self.assertEqual(d.taMatrixUnit.currentData(), 'dia')
        self.assertAlmostEqual(d.taPeakFactorK.value(), multiclass.PRESET_PNT_K)
        self.assertTrue(d.taPeakFactorK.isEnabled())
        self.assertFalse(d.taValueField.isEnabled())
        self.assertTrue(d._ucp_is_preset() and d._k_is_preset())
        # editar um valor ou adicionar linha tira o "preset em uso"
        d.taClassTable.cellWidget(1, 1).setText('2.5')
        self.assertFalse(d._ucp_is_preset())

    def test_run_blocks_on_empty_pce_naming_the_row(self):
        self._multiclass_setup()
        d = self.dialog
        d.taClassPnt.click()
        d.taClassTable.cellWidget(1, 1).setText('')
        d._prepare_assignment = MagicMock()
        d.run_assignment()
        d._prepare_assignment.assert_not_called()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('row 2', d.last_message[1])
        self.assertIn('Matriz_P_I', d.last_message[1])

    def test_run_blocks_on_repeated_or_empty_field(self):
        self._multiclass_setup()
        d = self.dialog
        d.taClassPnt.click()
        d._prepare_assignment = MagicMock()
        d.taClassTable.cellWidget(1, 0).setField('Matriz_L')
        d.run_assignment()
        self.assertIn('more than once', d.last_message[1])
        d.taClassTable.cellWidget(1, 0).setField('')
        d.run_assignment()
        self.assertIn('row 2', d.last_message[1])
        self.assertIn('no field', d.last_message[1])
        d._prepare_assignment.assert_not_called()

    def test_daily_unit_requires_k(self):
        d = self.dialog
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        self.assertTrue(d.taPeakFactorK.isEnabled())
        d._prepare_assignment = MagicMock()
        d.taPeakFactorK.setValue(0.0)
        d.run_assignment()
        d._prepare_assignment.assert_not_called()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('K', d.last_message[1])

    def test_single_class_daily_unit_scales_by_k(self):
        """Classe única com veh/dia: a demanda é multiplicada por K antes de alocar."""
        import tempfile
        from desire_lines.traffic import outputs
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(0)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.1)
        d._write_layer_to_gpkg = MagicMock(return_value=None)
        d._prepare_assignment = MagicMock(return_value=self._prepared_assignment())
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri') as mock_write:
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        regs, _g = outputs.registros_da_camada(d._last_assignment_mem)
        self.assertAlmostEqual(max(r['volume'] for r in regs), 50.0)
        self.assertIn('K = 0.1', d.last_message[1])
        self.assertIn('1/K = 10', d.last_message[1])
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertEqual(meta['unidade_matriz'], 'veh/day (AADT)')
        self.assertAlmostEqual(meta['fator_k'], 0.1)
        self.assertEqual(meta['fator_k_origem'], 'usuario')

    def test_multiclass_end_to_end_with_preset(self):
        """Matrizes por classe + preset PNT: camada com vol_*, volume em veículos e resumo com 'padrao'."""
        import tempfile
        from qgis.core import QgsProject
        from desire_lines.traffic import outputs
        self._multiclass_setup()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(4)
        d.taClassPnt.click()
        self.assertTrue(d.taRunAssign.isEnabled())

        published = []
        def _mock_write(layer, table):
            QgsProject.instance().addMapLayer(layer)
            published.append(layer)
            return layer
        d._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: QgsProject.instance().removeMapLayers([l.id() for l in published]))
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri') as mock_write:
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        msg = d.last_message[1]
        self.assertIn('PNT preset (DNIT)', msg)
        self.assertIn('Matriz_P_I: 2', msg)
        self.assertIn('1/K = 10', msg)
        layer = published[0]
        nomes = [f.name() for f in layer.fields()]
        for campo in ('vol_matriz_l', 'vol_matriz_p_i', 'vol_matriz_p_ii',
                      'volume_ucp', 'pct_pesados_mod'):
            self.assertIn(campo, nomes)
        feats = list(layer.getFeatures())
        # K = 0.1 sobre 1000 + 200 + 100 veículos/dia; UCP 1, 2, 2
        total_veic = max(f['volume'] for f in feats)
        self.assertAlmostEqual(total_veic, 130.0, places=6)
        self.assertAlmostEqual(max(f['volume_ucp'] for f in feats), 100.0 + 2 * 20.0 + 2 * 10.0)
        top = max(feats, key=lambda f: f['volume'])
        self.assertAlmostEqual(top['pct_pesados_mod'], 100.0 * 30.0 / 130.0)
        # capacidade em UCP/h: proveniência 'multiclasse' nos arcos publicados
        self.assertEqual(top['src_pct_veic_pesados'], 'multiclasse')
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertEqual(meta['ucp_origem'], 'padrao')
        self.assertEqual(meta['fator_k_origem'], 'padrao')
        self.assertEqual(meta['unidade_matriz'], 'veh/day (AADT)')
        self.assertIn('Matriz_P_I:2', meta['classes'])

    def test_multiclass_edited_ucp_is_user_provenance(self):
        import tempfile
        from qgis.core import QgsProject
        from desire_lines.traffic import outputs
        self._multiclass_setup()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(0)
        d.taClassPnt.click()
        d.taClassTable.cellWidget(2, 1).setText('3')
        d._write_layer_to_gpkg = MagicMock(return_value=None)
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri') as mock_write:
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertNotIn('PNT preset', d.last_message[1])
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertEqual(meta['ucp_origem'], 'usuario')

    def test_odme_multiclass_validates_classes_and_count_rows(self):
        d = self.dialog
        d.taClassAdd.click()
        d._prepare_assignment = MagicMock()
        d.run_odme()
        d._prepare_assignment.assert_not_called()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('row 1', d.last_message[1])

        # Classes válidas mas tabela de contagens por classe vazia -> warning antes de preparar
        self._multiclass_setup()
        d.taClassPnt.click()
        d.taOdmeCountTable.setRowCount(0)
        d.run_odme()
        d._prepare_assignment.assert_not_called()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('Counts by class', d.last_message[1])

    def test_odme_daily_unit_requires_k(self):
        d = self.dialog
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.0)
        d._prepare_assignment = MagicMock()
        d.run_odme()
        d._prepare_assignment.assert_not_called()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('K', d.last_message[1])

    def test_read_od_pairs_value_fields(self):
        zone_node = {1: 'a', 2: 'b'}
        rows = [
            {'o': 1, 'd': 2, 'L': 10, 'P': 2},
            {'o': 1, 'd': 9, 'L': 5, 'P': 1},       # zona desconhecida
            {'o': 2, 'd': 1, 'L': 7, 'P': None},     # demanda de P inválida
        ]
        pares, unmatched = self.dialog.read_od_pairs(
            rows, zone_node, origin_field='o', dest_field='d', value_fields=['L', 'P'])
        self.assertEqual(pares['L'], [('a', 'b', 10.0), ('b', 'a', 7.0)])
        self.assertEqual(pares['P'], [('a', 'b', 2.0)])
        self.assertEqual(unmatched, 2)

    def test_read_od_pairs_value_fields_with_ids(self):
        """value_fields + with_ids=True devolve ids originais (int e str) paralelos por campo (D6)."""
        zone_node_int = {1: 'a', 2: 'b', 3: 'c'}
        int_rows = [
            {'o': 1, 'd': 2, 'L': 10, 'P': 2},
            {'o': 1, 'd': 9, 'L': 5, 'P': 1},        # zona desconhecida
            {'o': 2, 'd': 1, 'L': 7, 'P': None},      # demanda de P inválida
            {'o': 3, 'd': 1, 'L': 'x', 'P': 4},       # demanda de L inválida
        ]
        # Sem with_ids: dupla de sempre
        res_default = self.dialog.read_od_pairs(
            int_rows, zone_node_int, origin_field='o', dest_field='d',
            value_fields=['L', 'P'])
        self.assertEqual(len(res_default), 2)

        # Com with_ids=True e ids int: linha inválida num campo some só daquele campo
        by_field, unmatched, ids_by_field = self.dialog.read_od_pairs(
            int_rows, zone_node_int, origin_field='o', dest_field='d',
            value_fields=['L', 'P'], with_ids=True)
        self.assertEqual(by_field, res_default[0])
        self.assertEqual(unmatched, 3)
        self.assertEqual(by_field['L'], [('a', 'b', 10.0), ('b', 'a', 7.0)])
        self.assertEqual(ids_by_field['L'], [(1, 2), (2, 1)])
        self.assertEqual(by_field['P'], [('a', 'b', 2.0), ('c', 'a', 4.0)])
        self.assertEqual(ids_by_field['P'], [(1, 2), (3, 1)])
        for field in ('L', 'P'):
            self.assertEqual(len(by_field[field]), len(ids_by_field[field]))
            for o_id, d_id in ids_by_field[field]:
                self.assertIsInstance(o_id, int)
                self.assertIsInstance(d_id, int)

        # Com with_ids=True e ids str numéricos (preserva str original)
        str_num_rows = [
            {'o': '01', 'd': '02', 'L': 12, 'P': 'invalido'},
            {'o': '02', 'd': '01', 'L': 3, 'P': 6},
        ]
        by_snum, unm_snum, ids_snum = self.dialog.read_od_pairs(
            str_num_rows, zone_node_int, origin_field='o', dest_field='d',
            value_fields=['L', 'P'], with_ids=True)
        self.assertEqual(unm_snum, 1)
        self.assertEqual(by_snum['L'], [('a', 'b', 12.0), ('b', 'a', 3.0)])
        self.assertEqual(ids_snum['L'], [('01', '02'), ('02', '01')])
        self.assertEqual(by_snum['P'], [('b', 'a', 6.0)])
        self.assertEqual(ids_snum['P'], [('02', '01')])
        for field in ('L', 'P'):
            for o_id, d_id in ids_snum[field]:
                self.assertIsInstance(o_id, str)
                self.assertIsInstance(d_id, str)

        # Com with_ids=True e ids str textuais
        zone_node_str = {'ZA': 'a', 'ZB': 'b'}
        str_rows = [
            {'o': 'ZA', 'd': 'ZB', 'L': 8, 'P': 1},
            {'o': 'ZZ', 'd': 'ZB', 'L': 9, 'P': 2},
            {'o': 'ZB', 'd': 'ZA', 'L': None, 'P': 5},
        ]
        by_str, unm_str, ids_str = self.dialog.read_od_pairs(
            str_rows, zone_node_str, origin_field='o', dest_field='d',
            value_fields=['L', 'P'], with_ids=True)
        self.assertEqual(unm_str, 2)
        self.assertEqual(by_str['L'], [('a', 'b', 8.0)])
        self.assertEqual(ids_str['L'], [('ZA', 'ZB')])
        self.assertEqual(by_str['P'], [('a', 'b', 1.0), ('b', 'a', 5.0)])
        self.assertEqual(ids_str['P'], [('ZA', 'ZB'), ('ZB', 'ZA')])
        for field in ('L', 'P'):
            for o_id, d_id in ids_str[field]:
                self.assertIsInstance(o_id, str)
                self.assertIsInstance(d_id, str)

        # Matriz None com value_fields
        self.assertEqual(
            self.dialog.read_od_pairs(None, zone_node_int, value_fields=['L', 'P']),
            ({'L': [], 'P': []}, 0),
        )
        self.assertEqual(
            self.dialog.read_od_pairs(
                None, zone_node_int, value_fields=['L', 'P'], with_ids=True),
            ({'L': [], 'P': []}, 0, {'L': [], 'P': []}),
        )

    def test_prepare_assignment_multiclass_with_ids(self):
        """_prepare_assignment(with_ids=True, class_specs=...) devolve 6-tupla com ids_by_field (D6)."""
        self._multiclass_setup()
        d = self.dialog
        d.taClassPnt.click()
        specs = d._class_specs()

        prepared_no_ids = d._prepare_assignment(class_specs=specs)
        self.assertIsNotNone(prepared_no_ids)
        self.assertEqual(len(prepared_no_ids), 5)

        prepared = d._prepare_assignment(with_ids=True, class_specs=specs)
        self.assertIsNotNone(prepared)
        self.assertEqual(len(prepared), 6)
        g, arcs, zone_node, classes, unmatched, ids_by_field = prepared
        self.assertIsNotNone(g)
        self.assertGreater(len(arcs), 0)
        self.assertEqual(sorted(zone_node), [1, 2])
        self.assertEqual([c.nome for c in classes], ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II'])
        self.assertEqual(unmatched, 0)
        self.assertEqual(ids_by_field, {
            'Matriz_L': [(1, 2)],
            'Matriz_P_I': [(1, 2)],
            'Matriz_P_II': [(1, 2)],
        })

    def test_build_class_matrix_layer_applies_layer_name(self):
        """_build_class_matrix_layer usa 'matriz_od_classes' por padrão e aplica layer_name (D6)."""
        linhas = [(1, 2, {'L': 10.0, 'P': 2.0}), (2, 1, {'L': 5.0})]
        default_layer = self.dialog._build_class_matrix_layer(linhas, ['L', 'P'])
        self.assertEqual(default_layer.name(), 'matriz_od_classes')
        self.assertEqual(default_layer.featureCount(), 2)

        custom_layer = self.dialog._build_class_matrix_layer(
            linhas, ['L', 'P'], layer_name='matriz_od_odme')
        self.assertEqual(custom_layer.name(), 'matriz_od_odme')
        self.assertEqual(custom_layer.featureCount(), 2)
        self.assertEqual([f.name() for f in custom_layer.fields()],
                         ['Origem', 'Destino', 'L', 'P'])

    def test_matrix_layer_change_keeps_class_fields(self):
        matrix = self._multiclass_setup()
        d = self.dialog
        d.taClassPnt.click()
        d._traffic_matrix_changed()
        self.assertEqual([x['field'] for x in d._class_specs()],
                         ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II'])

    def test_import_xlsx_pnt_applies_preset_and_runs(self):
        """XLSX no formato da PNT: tabela longa, tabela de classes = preset, proveniência 'padrao'."""
        import tempfile
        from desire_lines.traffic import multiclass, outputs
        self._multiclass_setup()
        publicadas = self._import_xlsx([
            ('Centroides', [['Node_ID', 'Centroide'], [1, 'A'], [2, 'B']]),
            ('Matriz_L', self.PNT_GRADE(5, 1000, 10)),
            ('Matriz_P_I', self.PNT_GRADE(1, 200, None)),
            ('Matriz_P_II', self.PNT_GRADE(None, 100, 2)),
        ])
        d = self.dialog
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertIn('intrazonal', d.last_message[1])
        self.assertEqual(len(publicadas), 1)
        layer, tabela = publicadas[0]
        self.assertEqual(tabela, 'matriz_od_classes')
        nomes = [f.name() for f in layer.fields()]
        self.assertEqual(nomes, ['Origem', 'Destino', 'Matriz_L', 'Matriz_P_I', 'Matriz_P_II'])
        self.assertEqual(layer.featureCount(), 3)
        self.assertEqual(d.taMatrixCombo.currentLayer(), layer)
        self.assertEqual(d.taOriginField.currentField(), 'Origem')
        self.assertEqual(d.taDestField.currentField(), 'Destino')
        specs = d._class_specs()
        self.assertEqual([x['field'] for x in specs], ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II'])
        self.assertEqual([x['ucp'] for x in specs], [1.0, 2.0, 2.0])
        self.assertEqual([x['heavy'] for x in specs], [False, True, True])
        self.assertEqual(d.taMatrixUnit.currentData(), 'dia')
        self.assertAlmostEqual(d.taPeakFactorK.value(), multiclass.PRESET_PNT_K)
        self.assertTrue(d._ucp_is_preset() and d._k_is_preset())
        self.assertTrue(d.taRunAssign.isEnabled())

        # alocação ponta a ponta sobre a tabela importada
        d.taMethod.setCurrentIndex(0)
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri') as mock_write:
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertIn('PNT preset (DNIT)', d.last_message[1])
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertEqual(meta['ucp_origem'], 'padrao')

    def test_import_xlsx_unknown_names_leave_pce_empty(self):
        self._multiclass_setup()
        self._import_xlsx([('Leves', self.PNT_GRADE(5, 1, 1)), ('Pesados', self.PNT_GRADE(1, 1, 1))])
        d = self.dialog
        specs = d._class_specs()
        self.assertEqual([x['field'] for x in specs], ['Leves', 'Pesados'])
        self.assertEqual([x['ucp'] for x in specs], [None, None])
        self.assertFalse(d._preset_pnt)
        self.assertEqual(d.taMatrixUnit.currentData(), 'hora')
        d._prepare_assignment = MagicMock()
        d.run_assignment()
        d._prepare_assignment.assert_not_called()
        self.assertIn('PCE', d.last_message[1])

    def test_import_xlsx_missing_zone_is_warning(self):
        self._multiclass_setup()
        self._import_xlsx([
            ('Matriz_L', self.PNT_GRADE(5, 1, 1)),
            ('Matriz_P_I', [['O/D', 1, 3], [1, 1, 1], [3, 1, 1]]),
            ('Matriz_P_II', self.PNT_GRADE(1, 1, 1)),
        ])
        self.assertEqual(self.dialog.last_message[0], 'warning')
        self.assertIn('missing', self.dialog.last_message[1])

    def test_import_csv_uses_file_name_as_class(self):
        from qgis.core import QgsProject
        self._multiclass_setup()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        a = os.path.join(tmpdir, 'Matriz_L.csv')
        b = os.path.join(tmpdir, 'Matriz_P_I.csv')
        with open(a, 'w') as fh:
            fh.write('O/D;1;2\n1;5;10\n2;1;\n')
        with open(b, 'w') as fh:
            fh.write('O/D;1;2\n1;;3\n2;;\n')
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        publicadas = []
        def _write(layer, table):
            QgsProject.instance().addMapLayer(layer)
            publicadas.append(layer)
            return layer
        d._write_layer_to_gpkg = MagicMock(side_effect=_write)
        self.addCleanup(lambda: QgsProject.instance().removeMapLayers([l.id() for l in publicadas]))
        with patch('desire_lines.traffic_panel.QFileDialog.getOpenFileNames',
                   return_value=([a, b], '')):
            d.taImportClassMatrices.click()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual([x['field'] for x in d._class_specs()], ['Matriz_L', 'Matriz_P_I'])
        self.assertEqual(publicadas[0].featureCount(), 3)
        self.assertFalse(d._preset_pnt)

    def test_import_rejects_mixed_selection(self):
        d = self.dialog
        d._write_layer_to_gpkg = MagicMock()
        with patch('desire_lines.traffic_panel.QFileDialog.getOpenFileNames',
                   return_value=(['/x/a.xlsx', '/x/b.csv'], '')):
            d.taImportClassMatrices.click()
        self.assertEqual(d.last_message[0], 'critical')
        d._write_layer_to_gpkg.assert_not_called()

    def test_import_unreadable_file_is_critical(self):
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        ruim = os.path.join(tmpdir, 'x.xlsx')
        with open(ruim, 'wb') as fh:
            fh.write(b'nope')
        d = self.dialog
        d._write_layer_to_gpkg = MagicMock()
        with patch('desire_lines.traffic_panel.QFileDialog.getOpenFileNames',
                   return_value=([ruim], '')):
            d.taImportClassMatrices.click()
        self.assertEqual(d.last_message[0], 'critical')
        d._write_layer_to_gpkg.assert_not_called()

    def test_odme_class_group_placement_and_enable_follows_multiclass(self):
        """taOdmeClassGroup fica só na aba Calibração abaixo de taOdmeGroup, desabilitado em classe única e habilitado com classes (D3)."""
        d = self.dialog
        tabs = d.taTabs
        calib_page = tabs.widget(3)
        self.assertTrue(calib_page.isAncestorOf(d.taOdmeClassGroup))
        self.assertTrue(d.taOdmeClassGroup.isAncestorOf(d.taOdmeCountTable))
        self.assertTrue(d.taOdmeClassGroup.isAncestorOf(d.taOdmeCountAdd))
        self.assertTrue(d.taOdmeClassGroup.isAncestorOf(d.taOdmeCountRemove))
        for idx in (0, 1, 2, 4):
            self.assertFalse(tabs.widget(idx).isAncestorOf(d.taOdmeClassGroup))

        # Posicionado logo abaixo de taOdmeGroup
        odme_idx = d.tabCalibrationLayout.indexOf(d.taOdmeGroup)
        cls_idx = d.tabCalibrationLayout.indexOf(d.taOdmeClassGroup)
        self.assertEqual(cls_idx, odme_idx + 1)

        # Rótulos, hint e tooltips de D3
        self.assertEqual(d.taOdmeClassGroup.title(), 'Counts by class (multiclass ODME)')
        self.assertEqual(d.taOdmeCountTable.columnCount(), 2)
        self.assertEqual(d.taOdmeCountTable.horizontalHeaderItem(0).text(), 'Count field')
        self.assertEqual(d.taOdmeCountTable.horizontalHeaderItem(1).text(), 'Classes')
        self.assertEqual(d.taOdmeCountAdd.text(), 'Add count field')
        self.assertEqual(d.taOdmeCountRemove.text(), 'Remove')
        self.assertEqual(
            d.taOdmeClassHint.text(),
            'One row per count field. Tick the classes the count covers '
            '(e.g. heavy counts = P_I + P_II; total = all classes). '
            'The aggregation is never inferred.',
        )
        self.assertTrue(bool(d.taOdmeCountTable.toolTip()))

        # Classe única -> grupo desabilitado; com classe -> habilitado; ao remover -> desabilitado
        self.assertFalse(d.taOdmeClassGroup.isEnabled())
        d.taClassAdd.click()
        self.assertTrue(d.taOdmeClassGroup.isEnabled())
        d.taClassRemove.click()
        self.assertFalse(d.taOdmeClassGroup.isEnabled())

    def test_odme_count_combos_sync_with_classes_and_counts_layer(self):
        """Checkable combo acompanha adição/remoção/troca/preset/importação preservando marcações; combos de campo seguem taCountsCombo (D3)."""
        from qgis.gui import QgsCheckableComboBox, QgsFieldComboBox
        from desire_lines.traffic import outputs

        self._multiclass_setup()
        # Acrescenta uma coluna extra na matriz para testar adição/troca de classe
        matrix = self.dialog.taMatrixCombo.currentLayer()
        matrix.dataProvider().addAttributes([outputs._create_field('Matriz_Extra', 'double')])
        matrix.updateFields()

        posts_a = self._multiclass_counts_layer(('cont_leves', 'cont_pesados', 'cont_total'), 'posts_a')
        posts_b = self._multiclass_counts_layer(('cont_leves', 'cont_outro'), 'posts_b')

        d = self.dialog
        d.taClassPnt.click()
        d.taCountsCombo.setLayer(posts_a)
        d.taOdmeCountAdd.click()
        d.taOdmeCountAdd.click()
        self.assertEqual(d.taOdmeCountTable.rowCount(), 2)

        fld0 = d.taOdmeCountTable.cellWidget(0, 0)
        cls0 = d.taOdmeCountTable.cellWidget(0, 1)
        fld1 = d.taOdmeCountTable.cellWidget(1, 0)
        cls1 = d.taOdmeCountTable.cellWidget(1, 1)
        self.assertIsInstance(fld0, QgsFieldComboBox)
        self.assertIsInstance(cls0, QgsCheckableComboBox)

        # Apenas campos numéricos da camada de postos (posto_id string fica fora)
        fld_items = [fld0.itemText(i) for i in range(fld0.count())]
        self.assertNotIn('posto_id', fld_items)
        self.assertIn('cont_leves', fld_items)
        self.assertIn('cont_pesados', fld_items)

        # Itens iniciais refletem as 3 classes PNT
        self.assertEqual(
            [cls0.itemText(i) for i in range(cls0.count())],
            ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II'],
        )
        fld0.setField('cont_leves')
        cls0.setCheckedItems(['Matriz_L'])
        fld1.setField('cont_pesados')
        cls1.setCheckedItems(['Matriz_P_I', 'Matriz_P_II'])

        # Adicionar nova classe preserva marcações existentes e inclui a nova classe
        d.taClassAdd.click()
        d.taClassTable.cellWidget(3, 0).setField('Matriz_Extra')
        self.assertEqual(
            [cls0.itemText(i) for i in range(cls0.count())],
            ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II', 'Matriz_Extra'],
        )
        self.assertEqual(cls0.checkedItems(), ['Matriz_L'])
        self.assertEqual(cls1.checkedItems(), ['Matriz_P_I', 'Matriz_P_II'])

        # Remover Matriz_P_II (linha 2) atualiza itens e preserva demais marcações
        d.taClassTable.setCurrentCell(2, 0)
        d.taClassRemove.click()
        self.assertEqual(
            [cls1.itemText(i) for i in range(cls1.count())],
            ['Matriz_L', 'Matriz_P_I', 'Matriz_Extra'],
        )
        self.assertEqual(cls0.checkedItems(), ['Matriz_L'])
        self.assertEqual(cls1.checkedItems(), ['Matriz_P_I'])

        # Trocar taCountsCombo preserva campo que existe na nova camada e limpa o ausente
        d.taCountsCombo.setLayer(posts_b)
        self.assertIs(fld0.layer(), posts_b)
        self.assertIs(fld1.layer(), posts_b)
        self.assertEqual(fld0.currentField(), 'cont_leves')
        self.assertEqual(fld1.currentField(), '')

        # Importação de classes via _fill_classes_from_import atualiza itens preservando marcações
        d._fill_classes_from_import(['Matriz_L', 'Matriz_P_II'])
        self.assertEqual(
            [cls0.itemText(i) for i in range(cls0.count())],
            ['Matriz_L', 'Matriz_P_II'],
        )
        self.assertEqual(cls0.checkedItems(), ['Matriz_L'])
        self.assertEqual(cls1.checkedItems(), [])

    def test_validate_odme_count_rows(self):
        """_validate_odme_count_rows recusa tabela vazia, linha sem campo, campo repetido e linha sem classe; aceita válidas (D3)."""
        self._multiclass_setup()
        posts = self._multiclass_counts_layer()
        d = self.dialog
        d.taClassPnt.click()
        d.taCountsCombo.setLayer(posts)

        # Tabela vazia -> None + warning
        self.assertIsNone(d._validate_odme_count_rows())
        self.assertEqual(d.last_message[0], 'warning')

        # Linha 1 sem campo -> None + warning citando row 1
        d.taOdmeCountAdd.click()
        d.taOdmeCountTable.cellWidget(0, 1).setCheckedItems(['Matriz_L'])
        self.assertIsNone(d._validate_odme_count_rows())
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('row 1', d.last_message[1])

        # Linha 1 com campo, linha 2 repetindo o mesmo campo -> None + warning citando campo e row 2
        d.taOdmeCountTable.cellWidget(0, 0).setField('cont_leves')
        d.taOdmeCountAdd.click()
        d.taOdmeCountTable.cellWidget(1, 0).setField('cont_leves')
        d.taOdmeCountTable.cellWidget(1, 1).setCheckedItems(['Matriz_P_I', 'Matriz_P_II'])
        self.assertIsNone(d._validate_odme_count_rows())
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('cont_leves', d.last_message[1])
        self.assertIn('row 2', d.last_message[1])

        # Linha 2 com campo distinto mas sem classe marcada -> None + warning citando row 2 e campo
        d.taOdmeCountTable.cellWidget(1, 0).setField('cont_pesados')
        d.taOdmeCountTable.cellWidget(1, 1).deselectAllOptions()
        self.assertIsNone(d._validate_odme_count_rows())
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('row 2', d.last_message[1])
        self.assertIn('cont_pesados', d.last_message[1])

        # Linhas válidas (incluindo linha agregada e contagem total = todas as classes)
        d.taOdmeCountTable.cellWidget(1, 1).setCheckedItems(['Matriz_P_I', 'Matriz_P_II'])
        d.taOdmeCountAdd.click()
        d.taOdmeCountTable.cellWidget(2, 0).setField('cont_total')
        d.taOdmeCountTable.cellWidget(2, 1).setCheckedItems(
            ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II'])
        validated = d._validate_odme_count_rows()
        self.assertEqual(
            validated,
            [
                ('cont_leves', ['Matriz_L']),
                ('cont_pesados', ['Matriz_P_I', 'Matriz_P_II']),
                ('cont_total', ['Matriz_L', 'Matriz_P_I', 'Matriz_P_II']),
            ],
        )

    def test_odme_button_enabling_rule_multiclass(self):
        """Em multiclasse taRunOdme exige entradas da Alocação + camada de postos + >=1 linha em taOdmeCountTable (sem exigir taCountField) (D3)."""
        self._multiclass_setup()
        posts = self._multiclass_counts_layer()
        d = self.dialog
        d.taClassPnt.click()
        d.taCalibAssignCombo.setLayer(None)
        d.taCountsCombo.setLayer(None)
        d._update_traffic_tab_state()

        self.assertTrue(d.taRunAssign.isEnabled())
        self.assertTrue(d.taOdmeClassGroup.isEnabled())
        self.assertFalse(d.taRunOdme.isEnabled())

        # Postos selecionados sem taCountField e 0 linhas -> ainda desabilitado
        d.taCountsCombo.setLayer(posts)
        d.taCountField.setField('')
        d._update_traffic_tab_state()
        self.assertFalse(d.taRunOdme.isEnabled())

        # Adiciona 1 linha -> habilita (mesmo sem taCountField e sem taCalibAssignCombo)
        d.taOdmeCountAdd.click()
        self.assertTrue(d.taRunOdme.isEnabled())

        # Remove a linha -> desabilita
        d.taOdmeCountRemove.click()
        self.assertEqual(d.taOdmeCountTable.rowCount(), 0)
        self.assertFalse(d.taRunOdme.isEnabled())

        # Com linha, mas sem camada de postos -> desabilita
        d.taOdmeCountAdd.click()
        self.assertTrue(d.taRunOdme.isEnabled())
        d.taCountsCombo.setLayer(None)
        self.assertFalse(d.taRunOdme.isEnabled())

        # Com camada de postos, mas sem camada de matriz -> desabilita
        d.taCountsCombo.setLayer(posts)
        self.assertTrue(d.taRunOdme.isEnabled())
        d.taMatrixCombo.setLayer(None)
        self.assertFalse(d.taRunOdme.isEnabled())

    def test_vol_fields_by_class_maps_names_accents_and_duplicate_slugs(self):
        """_vol_fields_by_class mapeia cada classe para vol_<slug> igual a outputs._campos_classes, incl. acentos e colisões (D2)."""
        from qgis.core import QgsProject, QgsVectorLayer
        from desire_lines.traffic import outputs

        d = self.dialog
        # Tabela de classes vazia -> mapa vazio
        self.assertEqual(d._vol_fields_by_class(), {})

        # Preset PNT
        self._multiclass_setup()
        d.taClassPnt.click()
        self.assertEqual(
            d._vol_fields_by_class(),
            {
                'Matriz_L': 'vol_matriz_l',
                'Matriz_P_I': 'vol_matriz_p_i',
                'Matriz_P_II': 'vol_matriz_p_ii',
            },
        )

        # Nomes com acento, espaços/hífen e colisões de slug (+ linha vazia ignorada)
        cls_names = ['Ônibus', 'Caminhão', 'Caminhao', 'Pesado A', 'Pesado-A']
        matrix = QgsVectorLayer('None?field=origem:int&field=destino:int', 'od_accents', 'memory')
        matrix.dataProvider().addAttributes(
            [outputs._create_field(name, 'double') for name in cls_names]
        )
        matrix.updateFields()
        project = QgsProject.instance()
        project.addMapLayers([matrix])
        self.addCleanup(lambda: project.removeMapLayers([matrix.id()]))

        d.taMatrixCombo.setLayer(matrix)
        d.taClassTable.setRowCount(0)
        d._add_class_row('', '1.0', False)  # linha em branco ignorada
        for name in cls_names:
            d._add_class_row(name, '1.0', False)

        mapping = d._vol_fields_by_class()
        self.assertEqual(
            mapping,
            {
                'Ônibus': 'vol_onibus',
                'Caminhão': 'vol_caminhao',
                'Caminhao': 'vol_caminhao_2',
                'Pesado A': 'vol_pesado_a',
                'Pesado-A': 'vol_pesado_a_2',
            },
        )
        self.assertEqual(list(mapping.keys()), cls_names)

    def test_calibration_button_enabling_rule_multiclass_and_single_class(self):
        """taRunCalibration habilita em multiclasse com tabela preenchida mesmo sem taCountField; classe única inalterado (D6)."""
        from qgis.core import QgsProject

        self._multiclass_setup()
        assign_layer = self._create_calib_assign_layer()
        posts = self._multiclass_counts_layer()
        project = QgsProject.instance()
        project.addMapLayers([assign_layer])
        self.addCleanup(lambda: project.removeMapLayers([assign_layer.id()]))

        d = self.dialog
        d.taClassPnt.click()
        d.taCalibAssignCombo.setLayer(assign_layer)
        d.taCountsCombo.setLayer(posts)
        d.taCountField.setField('')
        d._update_traffic_tab_state()

        # Multiclasse, sem taCountField e tabela vazia -> desabilitado
        self.assertFalse(d.taRunCalibration.isEnabled())

        # Adiciona 1 linha em taOdmeCountTable sem taCountField -> habilita
        d.taOdmeCountAdd.click()
        self.assertEqual(d.taCountField.currentField(), '')
        self.assertTrue(d.taRunCalibration.isEnabled())

        # Sem camada de alocação -> desabilita
        d.taCalibAssignCombo.setLayer(None)
        self.assertFalse(d.taRunCalibration.isEnabled())
        d.taCalibAssignCombo.setLayer(assign_layer)
        self.assertTrue(d.taRunCalibration.isEnabled())

        # Sem camada de postos -> desabilita
        d.taCountsCombo.setLayer(None)
        self.assertFalse(d.taRunCalibration.isEnabled())
        d.taCountsCombo.setLayer(posts)
        d.taCountField.setField('')
        d._update_traffic_tab_state()
        self.assertTrue(d.taRunCalibration.isEnabled())

        # Remove a linha -> desabilita (sem taCountField)
        d.taOdmeCountRemove.click()
        self.assertEqual(d.taOdmeCountTable.rowCount(), 0)
        self.assertFalse(d.taRunCalibration.isEnabled())

        # Multiclasse com tabela vazia mas taCountField preenchido -> habilita (volume total)
        d.taCountField.setField('cont_total')
        self.assertTrue(d.taRunCalibration.isEnabled())

        # Classe única inalterado: linhas residuais na tabela de contagens não habilitam sem taCountField
        d.taOdmeCountAdd.click()
        d.taClassTable.setRowCount(0)
        d.taCountField.setField('')
        d._update_traffic_tab_state()
        self.assertFalse(d.taRunCalibration.isEnabled())

        d.taCountField.setField('cont_total')
        self.assertTrue(d.taRunCalibration.isEnabled())

        d.taCalibAssignCombo.setLayer(None)
        self.assertFalse(d.taRunCalibration.isEnabled())
        d.taCalibAssignCombo.setLayer(assign_layer)
        d.taCountsCombo.setLayer(None)
        self.assertFalse(d.taRunCalibration.isEnabled())

    def _setup_multiclass_calib_fixture(self, include_vol_p=True):
        """Setup 2 classes (L, P), multiclass assign layer and posts layer for calibration tests."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

        project = QgsProject.instance()
        matrix = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=L:double&field=P:double',
            'od_calib_mc',
            'memory',
        )
        assign_fields = 'field=link_id:string&field=volume:double&field=vol_l:double'
        if include_vol_p:
            assign_fields += '&field=vol_p:double'
        assign_layer = QgsVectorLayer(
            f'LineString?crs=EPSG:31983&{assign_fields}',
            'alocacao_mc',
            'memory',
        )
        f1 = QgsFeature(assign_layer.fields())
        f1.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(500000.0, 7400000.0),
            QgsPointXY(501000.0, 7400000.0),
        ]))
        f1['link_id'] = 'L1'
        f1['volume'] = 150.0
        f1['vol_l'] = 100.0
        if include_vol_p:
            f1['vol_p'] = 50.0

        f2 = QgsFeature(assign_layer.fields())
        f2.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(500000.0, 7405000.0),
            QgsPointXY(501000.0, 7405000.0),
        ]))
        f2['link_id'] = 'L2'
        f2['volume'] = 50.0
        f2['vol_l'] = 40.0
        if include_vol_p:
            f2['vol_p'] = 10.0

        assign_layer.dataProvider().addFeatures([f1, f2])
        assign_layer.updateExtents()

        posts_layer = self._create_multiclass_posts_layer(
            [
                # P1 tem leves, pesados e total (total propositalmente ruim p/ testar exclusão do resumo total)
                ('P1', (500500.0, 7400020.0), {'leves': 200.0, 'pesados': 100.0, 'total': 1000.0}),
                # P2 tem apenas total (não coberto -> entra no resumo total)
                ('P2', (500500.0, 7405020.0), {'total': 100.0}),
            ],
            count_fields=('leves', 'pesados', 'total'),
            crs_auth='EPSG:31983',
            id_field='posto_id',
            name='postos_calib_mc',
        )

        project.addMapLayers([matrix, assign_layer, posts_layer])
        self.addCleanup(lambda: project.removeMapLayers(
            [matrix.id(), assign_layer.id(), posts_layer.id()]
        ))

        d = self.dialog
        d.taMatrixCombo.setLayer(matrix)
        d.taClassTable.setRowCount(0)
        d._add_class_row('L', '1.0', False)
        d._add_class_row('P', '2.0', True)
        d._refresh_odme_count_classes()
        d.taCalibAssignCombo.setLayer(assign_layer)
        d.taCountsCombo.setLayer(posts_layer)
        d.taCountField.setField('')
        d.taPostIdField.setField('posto_id')
        d.taCalibFactor.setValue(2.0)
        d.taOdmeCountTable.setRowCount(0)
        d._add_odme_count_row('leves', ['L'])
        d._add_odme_count_row('pesados', ['P'])
        d._add_odme_count_row('total', ['L', 'P'])
        d._update_traffic_tab_state()
        return assign_layer, posts_layer

    def test_run_calibration_multiclass_layers_modeled_volumes_and_covered_total_summary(self):
        """Multiclasse com leves(L), pesados(P), total(L+P): 3 camadas calibracao_geh_<campo>, modelado = soma(vol_*)*fator, resumo por linha+total excluindo coberto do total mas mantendo na camada total (D3, D4, D5, D7)."""
        from qgis.core import QgsProject, QgsVectorLayer

        tmpdir = tempfile.mkdtemp()
        gpkg_path = os.path.join(tmpdir, 'calib_mc.gpkg')
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(gpkg_path)

        self._setup_multiclass_calib_fixture(include_vol_p=True)

        project = QgsProject.instance()
        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic_panel.QgsMessageLog.logMessage') as mock_log:
            self.dialog.run_calibration()

        # Três camadas no projeto e gravadas no GPKG
        expected = ('calibracao_geh_leves', 'calibracao_geh_pesados', 'calibracao_geh_total')
        self.assertEqual(set(added_layers.keys()), set(expected))
        for table_name in expected:
            gpkg_lyr = QgsVectorLayer(f'{gpkg_path}|layername={table_name}', table_name, 'ogr')
            self.assertTrue(gpkg_lyr.isValid(), f'Camada {table_name} ausente no GPKG')

        # Volumes modelados = soma dos vol_* × fator (2.0)
        leves_by_posto = {
            f['posto']: (f['contagem'], f['modelado'], f['faixa'])
            for f in added_layers['calibracao_geh_leves'].getFeatures()
        }
        self.assertEqual(set(leves_by_posto.keys()), {'P1'})
        self.assertAlmostEqual(leves_by_posto['P1'][1], 200.0, places=5)
        self.assertEqual(leves_by_posto['P1'][2], 'A')

        pesados_by_posto = {
            f['posto']: (f['contagem'], f['modelado'], f['faixa'])
            for f in added_layers['calibracao_geh_pesados'].getFeatures()
        }
        self.assertEqual(set(pesados_by_posto.keys()), {'P1'})
        self.assertAlmostEqual(pesados_by_posto['P1'][1], 100.0, places=5)
        self.assertEqual(pesados_by_posto['P1'][2], 'A')

        # Camada total contém P1 (mesmo coberto por leves+pesados) e P2
        total_by_posto = {
            f['posto']: (f['contagem'], f['modelado'], f['faixa'])
            for f in added_layers['calibracao_geh_total'].getFeatures()
        }
        self.assertEqual(set(total_by_posto.keys()), {'P1', 'P2'})
        self.assertAlmostEqual(total_by_posto['P1'][1], 300.0, places=5)
        self.assertEqual(total_by_posto['P1'][2], 'D')
        self.assertAlmostEqual(total_by_posto['P2'][1], 100.0, places=5)
        self.assertEqual(total_by_posto['P2'][2], 'A')

        # Mensagem: resumo por linha + total (P1 em total não entra no resumo total -> 3 obs, 100% A, DNIT met)
        level, msg = self.dialog.last_message
        self.assertEqual(level, 'success')
        self.assertIn('3 observation(s)', msg)
        self.assertIn('leves (L):', msg)
        self.assertIn('pesados (P):', msg)
        self.assertIn('total (L+P):', msg)
        self.assertIn('A 50.0%', msg)
        self.assertIn('total: A 100.0% · A+B 100.0% · %RMSE 0.0%', msg)
        self.assertIn('met', msg)
        self.assertNotIn('not met', msg)
        self.assertNotIn('excluded from total summary', msg)
        logged = [call.args[0] for call in mock_log.call_args_list]
        self.assertIn(
            'total: 1 post(s) excluded from total summary (covered by finer counts)',
            logged,
        )
        self.assertAlmostEqual(self.dialog._last_calib_factor, 2.0)

    def test_run_calibration_multiclass_missing_vol_class_column_critical(self):
        """Camada alocada sem vol_<classe> gera critical nomeando a coluna e não cria nenhuma camada (D3, D7)."""
        tmpdir = tempfile.mkdtemp()
        gpkg_path = os.path.join(tmpdir, 'calib_missing.gpkg')
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(gpkg_path)

        self._setup_multiclass_calib_fixture(include_vol_p=False)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_calibration()

        level, msg = self.dialog.last_message
        self.assertEqual(level, 'critical')
        self.assertIn('vol_p', msg)
        mock_iface.addVectorLayer.assert_not_called()
        self.assertFalse(os.path.exists(gpkg_path))

    def test_run_calibration_multiclass_invalid_table_exits_without_layer(self):
        """Tabela de contagens por classe inválida (campo vazio, sem classe ou campo duplicado) sai com warning e sem camada (D3, D7)."""
        tmpdir = tempfile.mkdtemp()
        gpkg_path = os.path.join(tmpdir, 'calib_invalid.gpkg')
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(gpkg_path)

        self._setup_multiclass_calib_fixture(include_vol_p=True)
        d = self.dialog
        mock_iface = MagicMock()

        # Caso 1: linha sem campo de contagem
        d.taOdmeCountTable.cellWidget(1, 0).setField('')
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_calibration()
        self.assertEqual(d.last_message[0], 'warning')
        mock_iface.addVectorLayer.assert_not_called()
        self.assertFalse(os.path.exists(gpkg_path))

        # Caso 2: campo duplicado
        d.taOdmeCountTable.cellWidget(1, 0).setField('leves')
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_calibration()
        self.assertEqual(d.last_message[0], 'warning')
        mock_iface.addVectorLayer.assert_not_called()
        self.assertFalse(os.path.exists(gpkg_path))

        # Caso 3: linha sem nenhuma classe marcada
        d.taOdmeCountTable.cellWidget(1, 0).setField('pesados')
        d.taOdmeCountTable.cellWidget(1, 1).deselectAllOptions()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_calibration()
        self.assertEqual(d.last_message[0], 'warning')
        mock_iface.addVectorLayer.assert_not_called()
        self.assertFalse(os.path.exists(gpkg_path))

    def test_odme_multiclass_total_row_covered_is_left_out_of_fit(self):
        """Linha total coberta por leves+pesados sai do ajuste mas segue no GEH e na mensagem (issue #19 b)."""
        from qgis.core import QgsProject, QgsVectorLayer
        from desire_lines.traffic import odme as odme_mod

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_cov.gpkg'))

        class_defs = [
            ('Leves', 1.0, False, 0.8),
            ('Pesados', 2.0, True, 0.2),
        ]
        count_defs = [
            ('cont_leves', ['Leves']),
            ('cont_pesados', ['Pesados']),
            ('cont_total', ['Leves', 'Pesados']),
        ]
        fx = self._setup_sioux_falls_multiclass_odme(
            class_defs, count_defs, seed_scale=0.7, unit='hora', count_scale=1.0
        )
        self.dialog.taCalibFactor.setValue(1.0)
        n_postos = len(fx['posts_rows'])

        project = QgsProject.instance()
        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        capturado = {}
        original = odme_mod.estimar_matriz_multiclasse

        def _spy(g, arcs, classes, observacoes, **kwargs):
            capturado['observacoes'] = list(observacoes)
            return original(g, arcs, classes, observacoes, **kwargs)

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch.object(odme_mod, 'estimar_matriz_multiclasse', side_effect=_spy):
            self.dialog.run_odme()

        obs = capturado['observacoes']
        classes_obs = [tuple(o[1]) for o in obs]
        # Nenhuma observação da linha total entra no ajuste
        self.assertNotIn(('Leves', 'Pesados'), classes_obs)
        self.assertEqual(len(obs), 2 * n_postos)

        # Total segue no GEH de diagnóstico, com todos os postos
        self.assertIn('calibracao_geh_odme_cont_total', added_layers)
        self.assertEqual(
            added_layers['calibracao_geh_odme_cont_total'].featureCount(), n_postos
        )

        level, msg = self.dialog.last_message
        self.assertIn(f'{n_postos} observation(s)'.replace(str(n_postos), str(2 * n_postos)), msg)
        self.assertIn('cont_total: %d post(s) left out of the fit' % n_postos, msg)

    def test_odme_sioux_falls_multiclass_two_classes_and_reload(self):
        """2 classes (UCP 1 e 2) em Sioux Falls: alocacao_odme, matriz_od_odme_classes, GEH por linha, %RMSE cai e recarga funciona (D4, D6)."""
        from qgis.core import (
            Qgis,
            QgsCategorizedSymbolRenderer,
            QgsProject,
            QgsVectorLayer,
        )
        from desire_lines.traffic import calibration

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_mc.gpkg'))

        class_defs = [
            ('Leves', 1.0, False, 0.8),
            ('Pesados', 2.0, True, 0.2),
        ]
        count_defs = [
            ('cont_leves', ['Leves']),
            ('cont_pesados', ['Pesados']),
        ]
        fx = self._setup_sioux_falls_multiclass_odme(
            class_defs, count_defs, seed_scale=0.7, unit='hora', count_scale=1.0
        )
        self.dialog.taCalibFactor.setValue(1.0)
        self.assertTrue(self.dialog.taRunOdme.isEnabled())

        project = QgsProject.instance()
        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_odme()

        # Camadas esperadas: alocacao_odme, matriz_od_odme_classes e 1 GEH por linha
        self.assertIn('alocacao_odme', added_layers)
        self.assertIn('matriz_od_odme_classes', added_layers)
        self.assertIn('calibracao_geh_odme_cont_leves', added_layers)
        self.assertIn('calibracao_geh_odme_cont_pesados', added_layers)

        aloc = added_layers['alocacao_odme']
        mat = added_layers['matriz_od_odme_classes']
        self.assertTrue(aloc.isValid())
        self.assertTrue(mat.isValid())
        self.assertEqual(self.dialog.taCalibAssignCombo.currentLayer(), aloc)
        aloc_fields = [f.name() for f in aloc.fields()]
        for col in ('vol_leves', 'vol_pesados', 'volume_ucp', 'pct_pesados_mod'):
            self.assertIn(col, aloc_fields)

        no_geom = Qgis.GeometryType.Null if hasattr(Qgis, 'GeometryType') else 4
        self.assertEqual(mat.geometryType(), no_geom)
        mat_fields = [f.name() for f in mat.fields()]
        for col in ('Origem', 'Destino', 'Leves', 'Pesados'):
            self.assertIn(col, mat_fields)
        self.assertEqual(mat.featureCount(), len(fx['seed_linhas']))

        # Totais por classe sobem em relação à semente 0.7x
        for cname in ('Leves', 'Pesados'):
            seed_tot = sum(vals[cname] for _o, _d, vals in fx['seed_linhas'])
            est_tot = sum(float(f[cname]) for f in mat.getFeatures())
            self.assertGreater(est_tot, seed_tot)

        # %RMSE por linha cai a partir de 30% (semente = 0.7 * referência)
        for tname in ('calibracao_geh_odme_cont_leves', 'calibracao_geh_odme_cont_pesados'):
            geh_lyr = added_layers[tname]
            self.assertTrue(geh_lyr.isValid())
            self.assertIsInstance(geh_lyr.renderer(), QgsCategorizedSymbolRenderer)
            res = calibration.resumo([
                {
                    'contagem': float(f['contagem']),
                    'modelado': float(f['modelado']),
                    'geh': f['geh'],
                    'faixa': f['faixa'],
                }
                for f in geh_lyr.getFeatures()
            ])
            self.assertIsNotNone(res['rmse_pct'])
            self.assertLess(res['rmse_pct'], 15.0)

        # Mensagem success/warning com antes -> depois por linha e total
        level, msg = self.dialog.last_message
        self.assertIn(level, ('success', 'warning'))
        self.assertIn('cont_leves (Leves): %RMSE', msg)
        self.assertIn('cont_pesados (Pesados): %RMSE', msg)
        self.assertIn('total: %RMSE', msg)
        self.assertIn('→', msg)
        self.assertIn('DNIT criterion:', msg)

        # Recarregar matriz_od_odme_classes no taMatrixCombo e rodar run_assignment multiclasse
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_mc_reload.gpkg'))
        self.dialog.taMatrixCombo.setLayer(mat)
        self.dialog.taOriginField.setField('Origem')
        self.dialog.taDestField.setField('Destino')
        self.dialog._update_traffic_tab_state()
        self.assertEqual(
            [s['field'] for s in self.dialog._class_specs()],
            ['Leves', 'Pesados'],
        )
        self.assertTrue(self.dialog.taRunAssign.isEnabled())

        added_layers.clear()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_assignment()

        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        self.assertIn('alocacao_aon', added_layers)
        reloaded_aloc = added_layers['alocacao_aon']
        self.assertTrue(reloaded_aloc.isValid())
        self.assertIn('vol_leves', [f.name() for f in reloaded_aloc.fields()])
        self.assertIn('vol_pesados', [f.name() for f in reloaded_aloc.fields()])

    def test_odme_sioux_falls_multiclass_aggregated_row_and_null_post(self):
        """Linha agregada (P_I + P_II) fecha com a contagem e posto nulo num campo é pulado sem erro (D4, D6)."""
        from qgis.core import QgsProject, QgsVectorLayer
        from desire_lines.traffic import calibration

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_agg.gpkg'))

        class_defs = [
            ('Leves', 1.0, False, 0.65),
            ('P_I', 2.0, True, 0.20),
            ('P_II', 2.0, True, 0.15),
        ]
        count_defs = [
            ('cont_leves', ['Leves']),
            ('cont_pesados', ['P_I', 'P_II']),
        ]
        fx = self._setup_sioux_falls_multiclass_odme(
            class_defs,
            count_defs,
            seed_scale=0.7,
            unit='hora',
            count_scale=1.0,
            null_first_post_field='cont_leves',
        )
        self.dialog.taCalibFactor.setValue(1.0)

        project = QgsProject.instance()
        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_odme()

        level, msg = self.dialog.last_message
        self.assertIn(level, ('success', 'warning'), msg)
        self.assertIn('cont_pesados (P_I+P_II): %RMSE', msg)

        geh_leves = added_layers['calibracao_geh_odme_cont_leves']
        geh_pesados = added_layers['calibracao_geh_odme_cont_pesados']
        # Posto 0 tinha cont_leves=NULL: 1 feição a menos na camada de leves
        self.assertEqual(geh_leves.featureCount(), len(fx['posts_rows']) - 1)
        self.assertEqual(geh_pesados.featureCount(), len(fx['posts_rows']))

        res_pesados = calibration.resumo([
            {
                'contagem': float(f['contagem']),
                'modelado': float(f['modelado']),
                'geh': f['geh'],
                'faixa': f['faixa'],
            }
            for f in geh_pesados.getFeatures()
        ])
        self.assertIsNotNone(res_pesados['rmse_pct'])
        self.assertLess(res_pesados['rmse_pct'], 15.0)

    def test_odme_sioux_falls_multiclass_daily_unit_k_and_factor_warning(self):
        """veh/dia com K=0.1 e fator=1/K devolve matriz em veh/dia e cita unidade/K/fator; com fator=1 emite aviso D5."""
        from qgis.core import QgsProject, QgsVectorLayer

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_dia.gpkg'))

        class_defs = [
            ('Leves', 1.0, False, 0.8),
            ('Pesados', 2.0, True, 0.2),
        ]
        count_defs = [
            ('cont_leves', ['Leves']),
            ('cont_pesados', ['Pesados']),
        ]
        k_val = 0.1
        fx = self._setup_sioux_falls_multiclass_odme(
            class_defs,
            count_defs,
            seed_scale=0.7,
            unit='dia',
            k_val=k_val,
            count_scale=1.0 / k_val,  # contagens diárias = fluxo hora-pico * (1/K)
        )
        self.dialog.taCalibFactor.setValue(1.0 / k_val)  # 10.0

        project = QgsProject.instance()
        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_odme()

        level, msg = self.dialog.last_message
        self.assertIn(level, ('success', 'warning'), msg)
        self.assertIn('veh/day (AADT)', msg)
        self.assertIn('K = 0.1', msg)
        self.assertIn('factor = 10', msg)
        self.assertNotIn('for daily counts use 1/K', msg)

        mat = added_layers['matriz_od_odme_classes']
        for cname in ('Leves', 'Pesados'):
            ref_tot = sum(vals[cname] for _o, _d, vals in fx['ref_linhas'])
            seed_tot = sum(vals[cname] for _o, _d, vals in fx['seed_linhas'])
            est_tot = sum(float(f[cname]) for f in mat.getFeatures())
            # Mesma ordem de grandeza da entrada diária (próximo da referência diária, > semente)
            self.assertGreater(est_tot, seed_tot)
            self.assertLess(abs(est_tot - ref_tot) / ref_tot, 0.25)

        # Com fator = 1 e unidade veh/dia: não bloqueia e traz o aviso de D5
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_dia_f1.gpkg'))
        self.dialog.taCalibFactor.setValue(1.0)
        added_layers.clear()

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_odme()

        level_f1, msg_f1 = self.dialog.last_message
        self.assertIn(level_f1, ('success', 'warning'), msg_f1)
        self.assertIn('veh/day (AADT)', msg_f1)
        self.assertIn('K = 0.1', msg_f1)
        self.assertIn('factor = 1', msg_f1)
        self.assertIn(
            'counts compared as peak-hour volumes (factor 1); '
            'for daily counts use 1/K = 10',
            msg_f1,
        )

    def test_odme_single_class_daily_unit_k_and_factor_warning(self):
        """Classe única com veh/dia e K=0.1: saída em veh/dia, nota K/fator e aviso D5 com fator=1."""
        from qgis.core import QgsProject, QgsVectorLayer
        from desire_lines.traffic import assignment, counts, outputs
        from test import sioux_falls

        sioux_falls.init_processing()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        self.dialog.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_sc_dia.gpkg'))

        k_val = 0.1
        sf_roads = sioux_falls.road_layer('EPSG:32614', tntp_attrs=True)
        sf_cents = self._create_sioux_falls_centroids_layer('EPSG:32614')
        ref_trips_h = sioux_falls.load_trips()
        ref_trips_d = [(o, d, dem / k_val) for o, d, dem in ref_trips_h]
        seed_trips_d = [(o, d, dem * 0.7) for o, d, dem in ref_trips_d]
        fields = ('zona_orig', 'zona_dest', 'viagens_d')
        ref_matrix = self._create_od_matrix_layer(ref_trips_h, fields=fields)
        seed_matrix = self._create_od_matrix_layer(seed_trips_d, fields=fields)

        project = QgsProject.instance()
        base_layers = [sf_roads, sf_cents, ref_matrix, seed_matrix]
        project.addMapLayers(base_layers)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in base_layers]))

        d = self.dialog
        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(sf_roads)
        d.taCentroidsCombo.setLayer(sf_cents)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(ref_matrix)
        d.taOriginField.setField('zona_orig')
        d.taDestField.setField('zona_dest')
        d.taValueField.setField('viagens_d')
        d.taMethod.setCurrentIndex(0)  # AoN

        g_ref, arcs_ref, _zn, od_ref, _unm = d._prepare_assignment()
        flows_ref, _, stats_ref = assignment.assign(g_ref, arcs_ref, od_ref, method='aon')
        ref_assign_layer = outputs.flows_to_layer(
            arcs_ref, flows_ref, stats=stats_ref, crs=d.traffic_crs
        )

        cand_points = []
        seen = set()
        for feat in ref_assign_layer.getFeatures():
            if (feat['volume'] or 0.0) <= 0.0:
                continue
            geom = feat.geometry()
            mid = geom.interpolate(geom.length() * 0.5).asPoint()
            key = (round(mid.x(), 1), round(mid.y(), 1))
            if key in seen:
                continue
            seen.add(key)
            cand_points.append((mid.x(), mid.y()))
        step = max(1, len(cand_points) // 10)
        chosen_pts = cand_points[::step][:10]

        probe_layer = self._create_posts_layer(
            [(f'P{i+1}', pt, 1.0) for i, pt in enumerate(chosen_pts)],
            crs_auth=d.traffic_crs.authid(),
        )
        ref_matched, _ = counts.casar_postos(
            assign_layer=ref_assign_layer,
            posts_layer=probe_layer,
            count_field='contagem',
            id_field='posto_id',
            max_dist_m=200.0,
            fator=1.0,
            transform_context=project.transformContext(),
        )
        posts_daily = self._create_posts_layer(
            [
                (r['posto'], chosen_pts[i], r['modelado'] / k_val)
                for i, r in enumerate(ref_matched)
                if r['faixa'] != 'sem_link' and r['modelado'] > 0.0
            ],
            crs_auth=d.traffic_crs.authid(),
        )
        project.addMapLayers([posts_daily])
        self.addCleanup(lambda: project.removeMapLayers([posts_daily.id()]))

        d.taMatrixCombo.setLayer(seed_matrix)
        d.taOriginField.setField('zona_orig')
        d.taDestField.setField('zona_dest')
        d.taValueField.setField('viagens_d')
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(k_val)
        d.taCountsCombo.setLayer(posts_daily)
        d.taCountField.setField('contagem')
        d.taPostIdField.setField('posto_id')
        d.taCalibFactor.setValue(1.0 / k_val)
        d.taOdmeOuterIter.setValue(5)
        d.taOdmeInnerIter.setValue(10)

        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_odme()

        level, msg = d.last_message
        self.assertIn(level, ('success', 'warning'), msg)
        self.assertIn('veh/day (AADT)', msg)
        self.assertIn('K = 0.1', msg)
        self.assertIn('factor = 10', msg)
        self.assertNotIn('for daily counts use 1/K', msg)

        mat = added_layers['matriz_od_odme']
        ref_tot = sum(dem for _o, _d, dem in ref_trips_d)
        seed_tot = sum(dem for _o, _d, dem in seed_trips_d)
        est_tot = sum(float(f['viagens_d']) for f in mat.getFeatures())
        self.assertGreater(est_tot, seed_tot)
        self.assertLess(abs(est_tot - ref_tot) / ref_tot, 0.25)

        # Fator = 1 com unidade veh/dia -> aviso de D5
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_sc_dia_f1.gpkg'))
        d.taCalibFactor.setValue(1.0)
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_odme()

        level_f1, msg_f1 = d.last_message
        self.assertIn(level_f1, ('success', 'warning'), msg_f1)
        self.assertIn(
            'counts compared as peak-hour volumes (factor 1); '
            'for daily counts use 1/K = 10',
            msg_f1,
        )

    def test_scenario_name_sets_table_name(self):
        """Com nome de cenário a tabela vira alocacao_<metodo>_<slug>; sem nome, alocacao_<metodo>."""
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        self._run_assignment_headless('Proposto – Duplicação!', tmpdir)
        self.assertEqual(self.dialog.last_message[0], 'success')
        self.assertEqual(
            self.dialog._write_layer_to_gpkg.call_args[0][1],
            'alocacao_aon_proposto_duplicacao')
        self._run_assignment_headless('', tmpdir)
        self.assertEqual(
            self.dialog._write_layer_to_gpkg.call_args[0][1], 'alocacao_aon')

    def test_assignment_writes_resumo_table(self):
        """A tabela <tabela>_resumo é gravada no GPKG e a mensagem traz veh·h e veh·km."""
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        mock_write = self._run_assignment_headless('base', tmpdir)
        mock_write.assert_called_once()
        args = mock_write.call_args[0]
        self.assertEqual(args[0].name(), 'alocacao_aon_base_resumo')
        self.assertEqual(args[1], os.path.join(tmpdir, 'out.gpkg'))
        self.assertEqual(args[2], 'alocacao_aon_base_resumo')
        self.assertIn('veh·h', self.dialog.last_message[1])
        self.assertIn('veh·km', self.dialog.last_message[1])

    def test_scenario_comparison_builds_five_page_layout(self):
        """Comparação headless com duas camadas cria o layout de 5 páginas."""
        from qgis.core import QgsProject
        base, prop = self._scenario_layers()
        self.dialog.taScenBaseCombo.setLayer(base)
        self.dialog.taScenPropCombo.setLayer(prop)
        self.dialog.taOutputFile.setFilePath(
            os.path.join(tempfile.mkdtemp(), 'out.gpkg'))
        self.dialog._write_layer_to_gpkg = MagicMock(return_value=None)
        self.dialog.run_scenario_comparison()
        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        layout = self.dialog.last_scenario_layout
        self.assertIsNotNone(layout)
        self.assertEqual(layout.pageCollection().pageCount(), 5)
        self.assertEqual(
            self.dialog._write_layer_to_gpkg.call_args[0][1],
            'comparacao_cen_base_x_cen_prop')
        self.assertIsNotNone(
            QgsProject.instance().layoutManager().layoutByName(layout.name()))
        QgsProject.instance().layoutManager().removeLayout(layout)
        for lyr in QgsProject.instance().mapLayersByName('LOS change — cen_base × cen_prop'):
            QgsProject.instance().removeMapLayer(lyr.id())
        for lyr in QgsProject.instance().mapLayersByName('Δ volume — cen_base × cen_prop'):
            QgsProject.instance().removeMapLayer(lyr.id())

    def test_scenario_comparison_same_layer_warns(self):
        """A mesma camada nos dois combos só gera warning, sem layout."""
        base, _prop = self._scenario_layers()
        self.dialog.taScenBaseCombo.setLayer(base)
        self.dialog.taScenPropCombo.setLayer(base)
        self.dialog.last_scenario_layout = None
        self.dialog.run_scenario_comparison()
        self.assertEqual(self.dialog.last_message[0], 'warning')
        self.assertIsNone(self.dialog.last_scenario_layout)

    def test_scenario_comparison_missing_fields_is_critical(self):
        """Camada sem os campos do registro dá critical citando a camada."""
        base, prop = self._scenario_layers(drop_field='vc')
        self.dialog.taScenBaseCombo.setLayer(base)
        self.dialog.taScenPropCombo.setLayer(prop)
        self.dialog.run_scenario_comparison()
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('cen_prop', self.dialog.last_message[1])
        self.assertIsNone(self.dialog.last_scenario_layout)

    def test_skim_check_off_publishes_no_skim_layer(self):
        """(a) taSkimCheck começa desligado e, desligado, não cria camada _skim (D3, D4)."""
        self.assertTrue(self.dialog.taAssignGroup.isAncestorOf(self.dialog.taSkimCheck))
        self.assertFalse(self.dialog.taSkimCheck.isChecked())

        published, _zn = self._run_assignment_for_skim(skim_checked=False)
        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        self.assertEqual(len(published), 1)
        self.assertFalse(any(t.endswith('_skim') for t, _l in published))
        self.assertNotIn('_skim', self.dialog.last_message[1])

    def test_skim_check_on_publishes_skim_layer_and_message_note(self):
        """(b) taSkimCheck ligado publica <table>_skim com n*(n-1) linhas e nota na mensagem (D4)."""
        published, zone_node = self._run_assignment_for_skim(
            skim_checked=True, extra_zone='connected', scenario_name='Base')
        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        self.assertEqual(len(published), 2)
        assign_table, assign_layer = published[0]
        skim_table, skim_layer = published[1]
        self.assertEqual(assign_table, 'alocacao_bfw_base')
        self.assertEqual(skim_table, 'alocacao_bfw_base_skim')
        self.assertEqual(skim_layer.name(), 'alocacao_bfw_base_skim')
        self.assertFalse(skim_layer.isSpatial())
        n = len(zone_node)
        self.assertEqual(n, 3)
        self.assertEqual(skim_layer.featureCount(), n * (n - 1))
        self.assertEqual(
            [f.name() for f in skim_layer.fields()],
            ['origem', 'destino', 'tempo_h', 'tempo_livre_h', 'dist_km', 'alcancavel'],
        )
        self.assertEqual(self.dialog.taCalibAssignCombo.currentLayer(), assign_layer)
        msg = self.dialog.last_message[1]
        self.assertIn('alocacao_bfw_base_skim', msg)
        self.assertIn('6 pairs', msg)

    def test_skim_check_on_multiclass_publishes_skim_layer(self):
        """(b) Multiclasse com taSkimCheck ligado também publica <table>_skim e nota (D4)."""
        from qgis.core import QgsProject

        self._multiclass_setup()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(4)
        d.taClassPnt.click()
        d.taSkimCheck.setChecked(True)

        published = []

        def _mock_write(layer, table):
            QgsProject.instance().addMapLayer(layer)
            published.append((table, layer))
            return layer

        d._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: QgsProject.instance().removeMapLayers(
            [lyr.id() for _t, lyr in published]))

        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(len(published), 2)
        skim_table, skim_layer = published[1]
        self.assertEqual(skim_table, 'alocacao_bfw_skim')
        self.assertEqual(skim_layer.featureCount(), 2)  # 2 * (2 - 1)
        self.assertIn('alocacao_bfw_skim', d.last_message[1])
        self.assertIn('2 pairs', d.last_message[1])
        for feat in skim_layer.getFeatures():
            self.assertEqual(feat['alcancavel'], 1)
            self.assertGreaterEqual(feat['tempo_h'], feat['tempo_livre_h'])
            self.assertGreater(feat['tempo_h'], 0.0)

    def test_skim_layer_reread_by_read_od_pairs_preserves_values_and_counts_unreachable(self):
        """(c) Releitura da camada _skim por read_od_pairs devolve alcançáveis e conta inalcançáveis em unmatched (D4)."""
        from qgis.core import NULL

        published, zone_node = self._run_assignment_for_skim(
            skim_checked=True, extra_zone='disconnected')
        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        self.assertEqual(len(published), 2)
        skim_table, skim_layer = published[1]
        self.assertTrue(skim_table.endswith('_skim'))
        self.assertEqual(len(zone_node), 3)
        self.assertEqual(skim_layer.featureCount(), 6)  # 3 * (3 - 1)
        self.assertIn('6 pairs, 4 unreachable', self.dialog.last_message[1])

        feats = list(skim_layer.getFeatures())
        reachable_expected = {}
        unreachable_count = 0
        for feat in feats:
            if feat['alcancavel'] == 1:
                o, d = feat['origem'], feat['destino']
                reachable_expected[(zone_node[o], zone_node[d])] = float(feat['tempo_h'])
            else:
                self.assertEqual(feat['alcancavel'], 0)
                self.assertEqual(feat['tempo_h'], NULL)
                unreachable_count += 1
        self.assertEqual(len(reachable_expected), 2)
        self.assertEqual(unreachable_count, 4)

        od_pairs, unmatched = self.dialog.read_od_pairs(
            feats, zone_node,
            origin_field='origem', dest_field='destino', value_field='tempo_h')

        self.assertEqual(unmatched, unreachable_count)
        self.assertEqual(len(od_pairs), len(reachable_expected))
        for u, v, val in od_pairs:
            self.assertGreater(val, 0.0)
            self.assertIn((u, v), reachable_expected)
            self.assertAlmostEqual(val, reachable_expected[(u, v)], places=12)

    def test_skim_error_falls_into_run_assignment_except_as_critical(self):
        """Erro no cálculo do skim cai no except de run_assignment e gera mensagem critical (D4)."""
        with patch('desire_lines.traffic_panel.skims.calcular_skims',
                   side_effect=RuntimeError('boom skim')):
            self._run_assignment_for_skim(skim_checked=True)
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('boom skim', self.dialog.last_message[1])

    def test_select_link_button_placement_and_enablement(self):
        """taSelectLinkButton fica na aba Alocação e habilita com rede + matriz + camada de alocação (D4)."""
        from qgis.core import QgsProject, QgsVectorLayer

        d = self.dialog
        assign_page = d.taTabs.widget(2)
        self.assertTrue(assign_page.isAncestorOf(d.taSelectLinkButton))
        self.assertGreaterEqual(d.taAssignButtonsLayout.indexOf(d.taSelectLinkButton), 0)
        self.assertFalse(d.taSelectLinkButton.isEnabled())

        road = self._line_layer(
            'EPSG:32614',
            [[(700000.0, 4830000.0), (700100.0, 4830000.0)]],
        )
        cents = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=zone_id:int', 'cents_sl', 'memory')
        matrix = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=fluxo:double',
            'od_sl', 'memory')
        aloc = self._line_layer(
            'EPSG:32614',
            [[(700000.0, 4830000.0), (700100.0, 4830000.0)]],
        )
        project = QgsProject.instance()
        project.addMapLayers([road, cents, matrix, aloc])
        self.addCleanup(lambda: project.removeMapLayers(
            [road.id(), cents.id(), matrix.id(), aloc.id()]))

        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(road)
        d.taCentroidsCombo.setLayer(cents)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(matrix)
        d.taOriginField.setField('origem')
        d.taDestField.setField('destino')
        d.taValueField.setField('fluxo')
        d.taCalibAssignCombo.setLayer(None)
        d._update_traffic_tab_state()

        self.assertTrue(d.taRunAssign.isEnabled())
        self.assertFalse(d.taSelectLinkButton.isEnabled())

        d.taCalibAssignCombo.setLayer(aloc)
        self.assertTrue(d.taSelectLinkButton.isEnabled())

        d.taCalibAssignCombo.setLayer(None)
        self.assertFalse(d.taSelectLinkButton.isEnabled())

        d.taCalibAssignCombo.setLayer(aloc)
        d.taNetworkCombo.setLayer(None)
        self.assertFalse(d.taSelectLinkButton.isEnabled())

        d.taNetworkCombo.setLayer(road)
        d.taMatrixCombo.setLayer(None)
        self.assertFalse(d.taSelectLinkButton.isEnabled())

    def test_select_link_without_selection_warns_and_writes_nothing(self):
        """Sem arco nem posto selecionado, avisa na barra e não grava nada (D4/D5)."""
        _table, assign_layer, _zn = self._setup_select_link()
        assign_layer.removeSelection()

        write_mock = MagicMock()
        self.dialog._write_layer_to_gpkg = write_mock
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_select_link()

        self.assertEqual(self.dialog.last_message[0], 'warning')
        write_mock.assert_not_called()

    def test_select_link_with_selected_arc_writes_three_sl_tables_and_reports(self):
        """Com arco selecionado, grava <base>_sl, <base>_sl_matriz e <base>_sl_desejo e reporta (D4/D5)."""
        from qgis.core import QgsGraduatedSymbolRenderer, QgsProject

        assign_table, assign_layer, _zn = self._setup_select_link(
            scenario_name='Base', method_index=4)
        self.assertEqual(assign_table, 'alocacao_bfw_base')

        # Seleciona um arco com fluxo positivo na camada de alocação
        chosen = next(f for f in assign_layer.getFeatures() if (f['volume'] or 0.0) > 0.0)
        assign_layer.selectByIds([chosen.id()])

        project = QgsProject.instance()
        published = []

        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published.append((table, layer))
            return layer

        self.dialog._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for _t, lyr in published]))

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog.run_select_link()

        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        self.assertEqual(len(published), 3)
        names = [t for t, _l in published]
        self.assertEqual(
            names,
            [
                'alocacao_bfw_base_sl',
                'alocacao_bfw_base_sl_matriz',
                'alocacao_bfw_base_sl_desejo',
            ],
        )
        for name in names:
            self.assertTrue(name.startswith('alocacao_bfw_base_sl'))

        sl_arcs, sl_matrix, sl_desire = [l for _t, l in published]

        # Camada de arcos: exatamente 1 arco selecionado com volume_sl == 100 e pct_sl == 100
        # (estilizada com espessura graduada em volume_sl, D5)
        self.assertTrue(sl_arcs.isSpatial())
        sel_feats = [f for f in sl_arcs.getFeatures() if f['selecionado'] == 1]
        self.assertEqual(len(sel_feats), 1)
        self.assertEqual(sel_feats[0]['arc_id'], chosen['arc_id'])
        self.assertAlmostEqual(sel_feats[0]['volume_sl'], 100.0, places=5)
        self.assertAlmostEqual(sel_feats[0]['pct_sl'], 100.0, places=5)
        self.assertIsInstance(sl_arcs.renderer(), QgsGraduatedSymbolRenderer)
        self.assertEqual(sl_arcs.renderer().classAttribute(), 'volume_sl')

        # Submatriz OD: nós convertidos para IDs de zona (1 -> 2, demanda 100)
        self.assertFalse(sl_matrix.isSpatial())
        self.assertEqual([f.name() for f in sl_matrix.fields()], ['origem', 'destino', 'demanda'])
        mat_feats = list(sl_matrix.getFeatures())
        self.assertEqual(len(mat_feats), 1)
        self.assertEqual(mat_feats[0]['origem'], 1)
        self.assertEqual(mat_feats[0]['destino'], 2)
        self.assertAlmostEqual(mat_feats[0]['demanda'], 100.0, places=5)

        # Linhas de desejo: 1 linha com estilo graduado aplicado
        self.assertTrue(sl_desire.isSpatial())
        desire_feats = list(sl_desire.getFeatures())
        self.assertEqual(len(desire_feats), 1)
        self.assertEqual(desire_feats[0]['origem'], 1)
        self.assertEqual(desire_feats[0]['destino'], 2)
        self.assertAlmostEqual(desire_feats[0]['demanda'], 100.0, places=5)
        self.assertIsInstance(sl_desire.renderer(), QgsGraduatedSymbolRenderer)

        # Mensagem na barra reporta pares, demanda e nomes das três camadas
        msg = self.dialog.last_message[1]
        self.assertIn('1 OD pair', msg)
        self.assertIn('100.0', msg)
        for name in names:
            self.assertIn(name, msg)

    def test_select_link_with_selected_post_uses_casar_postos_arc_ids(self):
        """Com posto selecionado (e sem arco selecionado), usa os arc_ids de counts.casar_postos (D4/D5)."""
        from qgis.core import QgsProject
        from desire_lines.traffic import counts

        assign_table, assign_layer, _zn = self._setup_select_link(
            scenario_name='', method_index=4)
        self.assertEqual(assign_table, 'alocacao_bfw')
        assign_layer.removeSelection()

        # Cria camada de postos com um posto sobre o primeiro trecho e outro distante (não selecionado)
        posts_layer = self._create_posts_layer(
            [
                ('P1', (700050.0, 4830000.0), 100.0),
                ('P2', (705000.0, 4835000.0), 50.0),
            ],
            crs_auth='EPSG:32614',
        )
        project = QgsProject.instance()
        project.addMapLayers([posts_layer])
        self.addCleanup(lambda: project.removeMapLayers([posts_layer.id()]))
        self.dialog.taCountsCombo.setLayer(posts_layer)

        # Seleciona apenas o posto P1
        p1 = next(f for f in posts_layer.getFeatures() if f['posto_id'] == 'P1')
        posts_layer.selectByIds([p1.id()])

        published = []

        def _mock_write(layer, table):
            project.addMapLayer(layer)
            published.append((table, layer))
            return layer

        self.dialog._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for _t, lyr in published]))

        captured_arc_ids = []
        real_casar = counts.casar_postos

        def _spy_casar(*args, **kwargs):
            res, n_inv = real_casar(*args, **kwargs)
            for r in res:
                captured_arc_ids.extend(r.get('arc_ids') or [])
            return res, n_inv

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic_panel.counts.casar_postos',
                   side_effect=_spy_casar) as spy_casar:
            self.dialog.run_select_link()

        spy_casar.assert_called_once()
        # Só o posto selecionado foi enviado ao casar_postos
        self.assertEqual(spy_casar.call_args.kwargs['posts_layer'].featureCount(), 1)
        self.assertTrue(captured_arc_ids)

        self.assertEqual(self.dialog.last_message[0], 'success', self.dialog.last_message)
        self.assertEqual(
            [t for t, _l in published],
            ['alocacao_bfw_sl', 'alocacao_bfw_sl_matriz', 'alocacao_bfw_sl_desejo'],
        )
        sl_arcs, sl_matrix, sl_desire = [l for _t, l in published]
        sel_ids = {f['arc_id'] for f in sl_arcs.getFeatures() if f['selecionado'] == 1}
        self.assertEqual(sel_ids, set(captured_arc_ids))

        mat_feats = list(sl_matrix.getFeatures())
        self.assertEqual(len(mat_feats), 1)
        self.assertEqual(mat_feats[0]['origem'], 1)
        self.assertEqual(mat_feats[0]['destino'], 2)
        self.assertAlmostEqual(mat_feats[0]['demanda'], 100.0, places=5)
        self.assertEqual(sl_desire.featureCount(), 1)

    def test_select_link_multiclass_writes_per_class_volumes(self):
        """Select-link em modo multiclasse grava vol_sl_<classe> e reporta demanda em UCP (D4/D5)."""
        from qgis.core import QgsProject

        self._multiclass_setup()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(4)
        d.taClassPnt.click()

        project = QgsProject.instance()
        published_assign = []

        def _mock_write_assign(layer, table):
            project.addMapLayer(layer)
            published_assign.append((table, layer))
            return layer

        d._write_layer_to_gpkg = MagicMock(side_effect=_mock_write_assign)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for _t, lyr in published_assign]))
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()

        assign_layer = published_assign[0][1]
        chosen = next(f for f in assign_layer.getFeatures() if (f['volume_ucp'] or 0.0) > 0.0)
        assign_layer.selectByIds([chosen.id()])

        published_sl = []

        def _mock_write_sl(layer, table):
            project.addMapLayer(layer)
            published_sl.append((table, layer))
            return layer

        d._write_layer_to_gpkg = MagicMock(side_effect=_mock_write_sl)
        self.addCleanup(lambda: project.removeMapLayers(
            [lyr.id() for _t, lyr in published_sl]))

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_select_link()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(
            [t for t, _l in published_sl],
            ['alocacao_bfw_sl', 'alocacao_bfw_sl_matriz', 'alocacao_bfw_sl_desejo'],
        )
        sl_arcs = published_sl[0][1]
        field_names = [f.name() for f in sl_arcs.fields()]
        self.assertIn('vol_sl_matriz_l', field_names)
        self.assertIn('vol_sl_matriz_p_i', field_names)
        self.assertIn('vol_sl_matriz_p_ii', field_names)
        self.assertIn('PCE', d.last_message[1])

    # --- Period unit, two-way directional split D and _input_conversion (issue #7, D3) ---

    def test_matrix_unit_period_and_two_way_widgets_and_enabling(self):
        """Controles de período (N), fator K e two-way (D) no taAssignGrid sem colidir com skim (D3)."""
        d = self.dialog
        self.assertEqual(d.UNIT_PERIOD, 'periodo')
        self.assertEqual(d.UNIT_LABELS[d.UNIT_PERIOD], 'veh/period (N hours)')
        self.assertEqual(d.taMatrixUnit.count(), 3)
        self.assertEqual(
            [d.taMatrixUnit.itemData(i) for i in range(d.taMatrixUnit.count())],
            ['hora', 'dia', 'periodo'],
        )
        self.assertEqual(d.taMatrixUnit.itemText(2), d.tr('veh/period (N hours)'))

        for widget in (
            d.taLabelPeriodHours, d.taPeriodHours,
            d.taTwoWayCheck, d.taLabelDirSplit, d.taDirSplit,
            d.taSkimCheck,
        ):
            self.assertTrue(d.taAssignGroup.isAncestorOf(widget))

        # Sem colisão no taAssignGrid entre unidade/K, período N, two-way/D e skim
        grid = d.taAssignGrid
        pos_unit = grid.getItemPosition(grid.indexOf(d.taMatrixUnit))
        pos_n = grid.getItemPosition(grid.indexOf(d.taPeriodHours))
        pos_tw = grid.getItemPosition(grid.indexOf(d.taTwoWayCheck))
        pos_d = grid.getItemPosition(grid.indexOf(d.taDirSplit))
        pos_skim = grid.getItemPosition(grid.indexOf(d.taSkimCheck))
        self.assertGreater(pos_n[0], pos_unit[0])
        self.assertGreater(pos_tw[0], pos_unit[0])
        self.assertNotEqual(pos_skim[0], pos_n[0])
        self.assertNotEqual(pos_skim[0], pos_tw[0])
        self.assertNotEqual(pos_skim[0], pos_d[0])

        # Estado inicial: hora, two-way desligado -> K, N e D desabilitados
        self.assertFalse(d.taTwoWayCheck.isChecked())
        self.assertFalse(d.taPeakFactorK.isEnabled())
        self.assertFalse(d.taLabelPeakFactorK.isEnabled())
        self.assertFalse(d.taPeriodHours.isEnabled())
        self.assertFalse(d.taLabelPeriodHours.isEnabled())
        self.assertFalse(d.taDirSplit.isEnabled())
        self.assertFalse(d.taLabelDirSplit.isEnabled())

        # dia -> K habilitado, N desabilitado, D segue o checkbox
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        self.assertTrue(d.taPeakFactorK.isEnabled())
        self.assertTrue(d.taLabelPeakFactorK.isEnabled())
        self.assertFalse(d.taPeriodHours.isEnabled())
        self.assertFalse(d.taLabelPeriodHours.isEnabled())
        self.assertFalse(d.taDirSplit.isEnabled())

        # periodo -> K e N habilitados, D segue o checkbox
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        self.assertTrue(d.taPeakFactorK.isEnabled())
        self.assertTrue(d.taLabelPeakFactorK.isEnabled())
        self.assertTrue(d.taPeriodHours.isEnabled())
        self.assertTrue(d.taLabelPeriodHours.isEnabled())
        self.assertFalse(d.taDirSplit.isEnabled())

        # two-way ligado habilita D em qualquer unidade
        d.taTwoWayCheck.setChecked(True)
        self.assertTrue(d.taDirSplit.isEnabled())
        self.assertTrue(d.taLabelDirSplit.isEnabled())
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        self.assertFalse(d.taPeakFactorK.isEnabled())
        self.assertFalse(d.taPeriodHours.isEnabled())
        self.assertTrue(d.taDirSplit.isEnabled())
        self.assertTrue(d.taLabelDirSplit.isEnabled())

        # two-way desligado desabilita D
        d.taTwoWayCheck.setChecked(False)
        self.assertFalse(d.taDirSplit.isEnabled())
        self.assertFalse(d.taLabelDirSplit.isEnabled())

    def test_input_conversion_hour_without_two_way_returns_true_none(self):
        """Unidade hora sem two-way devolve (True, None) mesmo se houver valores antigos em K/N/D (D3)."""
        d = self.dialog
        self.assertEqual(d._input_conversion(), (True, None))

        d.taPeakFactorK.setValue(0.1)
        d.taPeriodHours.setValue(3.0)
        d.taDirSplit.setValue(0.6)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        d.taTwoWayCheck.setChecked(False)
        self.assertEqual(d._input_conversion(), (True, None))

    def test_input_conversion_blocks_missing_n_k_or_d_naming_field(self):
        """Período sem N ou sem K, dia sem K e two-way sem D bloqueiam com aviso nomeando o campo (D3)."""
        d = self.dialog

        # Período sem N (com K preenchido)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        d.taPeriodHours.setValue(0.0)
        d.taPeakFactorK.setValue(0.4)
        self.assertEqual(d._input_conversion(), (False, None))
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('N', d.last_message[1])

        # Período sem K (com N preenchido)
        d.taPeriodHours.setValue(3.0)
        d.taPeakFactorK.setValue(0.0)
        self.assertEqual(d._input_conversion(), (False, None))
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('K', d.last_message[1])

        # Dia sem K
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.0)
        self.assertEqual(d._input_conversion(), (False, None))
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('K', d.last_message[1])

        # Two-way sem D (0.0 e < 0.5) em hora
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        d.taTwoWayCheck.setChecked(True)
        for bad_d in (0.0, 0.4):
            d.taDirSplit.setValue(bad_d)
            self.assertEqual(d._input_conversion(), (False, None))
            self.assertEqual(d.last_message[0], 'warning')
            self.assertIn('D', d.last_message[1])

        # Dia com K válido + two-way sem D
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.1)
        d.taDirSplit.setValue(0.0)
        self.assertEqual(d._input_conversion(), (False, None))
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('D', d.last_message[1])

    def test_input_conversion_valid_combinations(self):
        """Combinações válidas de dia, período e two-way devolvem (True, conv) com fator K*D (D3)."""
        d = self.dialog

        # Dia sem two-way
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.1)
        d.taTwoWayCheck.setChecked(False)
        ok, conv = d._input_conversion()
        self.assertTrue(ok)
        self.assertEqual(conv['unidade'], 'dia')
        self.assertIsNone(conv['periodo_h'])
        self.assertAlmostEqual(conv['fator_k'], 0.1)
        self.assertIsNone(conv['fator_d'])
        self.assertAlmostEqual(conv['fator_conversao'], 0.1)

        # Período sem two-way
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        d.taPeriodHours.setValue(3.0)
        d.taPeakFactorK.setValue(0.4)
        ok, conv = d._input_conversion()
        self.assertTrue(ok)
        self.assertEqual(conv['unidade'], 'periodo')
        self.assertAlmostEqual(conv['periodo_h'], 3.0)
        self.assertAlmostEqual(conv['fator_k'], 0.4)
        self.assertIsNone(conv['fator_d'])
        self.assertAlmostEqual(conv['fator_conversao'], 0.4)

        # Hora com two-way
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(0.6)
        ok, conv = d._input_conversion()
        self.assertTrue(ok)
        self.assertEqual(conv['unidade'], 'hora')
        self.assertIsNone(conv['periodo_h'])
        self.assertIsNone(conv['fator_k'])
        self.assertAlmostEqual(conv['fator_d'], 0.6)
        self.assertAlmostEqual(conv['fator_conversao'], 0.6)

        # Período com two-way (K * D)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        d.taPeriodHours.setValue(4.0)
        d.taPeakFactorK.setValue(0.25)
        d.taDirSplit.setValue(0.6)
        ok, conv = d._input_conversion()
        self.assertTrue(ok)
        self.assertEqual(conv['unidade'], 'periodo')
        self.assertAlmostEqual(conv['periodo_h'], 4.0)
        self.assertAlmostEqual(conv['fator_k'], 0.25)
        self.assertAlmostEqual(conv['fator_d'], 0.6)
        self.assertAlmostEqual(conv['fator_conversao'], 0.15)

    # --- _input_conversion applied in the runs: total factor f and D4 keys (issue #7, D4) ---

    def test_hour_without_two_way_keeps_volumes_and_resumo(self):
        """(a) hora sem two-way: mesmos volumes e mesmo _resumo de antes, sem chave/nota nova (D4)."""
        from desire_lines.traffic import outputs
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        mock_write = self._run_assignment_headless('base', tmpdir)
        d = self.dialog
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertNotIn('matrix unit', d.last_message[1])
        regs, _g = outputs.registros_da_camada(d._last_assignment_mem)
        self.assertAlmostEqual(max(r['volume'] for r in regs), 500.0)
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        for chave in ('unidade_matriz', 'periodo_h', 'fator_k', 'fator_d',
                      'fator_conversao', 'fator_k_origem'):
            self.assertNotIn(chave, meta, chave)

    def test_single_class_daily_k_equals_manual_scaled_hour_matrix(self):
        """(b) classe única dia com K=0,10 aloca o mesmo que a demanda × 0,10 à mão em hora (D4)."""
        from desire_lines.traffic import outputs
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(0)

        # Rodada 1: dia + K = 0,10 (f = 0,10) sobre a demanda 500
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.10)
        d._write_layer_to_gpkg = MagicMock(return_value=None)
        d._prepare_assignment = MagicMock(return_value=self._prepared_assignment())
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        regs_dia, _g = outputs.registros_da_camada(d._last_assignment_mem)

        # Rodada 2: hora com a demanda multiplicada por 0,10 à mão
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        g, arcs, zone_node, od_pairs, unmatched = self._prepared_assignment()
        od_manual = [(o, dst, dem * 0.10) for o, dst, dem in od_pairs]
        d._prepare_assignment = MagicMock(
            return_value=(g, arcs, zone_node, od_manual, unmatched))
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        regs_hora, _g = outputs.registros_da_camada(d._last_assignment_mem)

        vols_dia = sorted(r['volume'] for r in regs_dia)
        vols_hora = sorted(r['volume'] for r in regs_hora)
        self.assertEqual(len(vols_dia), len(vols_hora))
        for vol_dia, vol_hora in zip(vols_dia, vols_hora):
            self.assertAlmostEqual(vol_dia, vol_hora, places=6)

    def test_period_two_way_scales_volumes_and_resumo(self):
        """(c) periodo N=3, K=0,4 e two-way D=0,6: volumes × 0,24 e _resumo com periodo_h, fator_d e fator_conversao (D4)."""
        from desire_lines.traffic import outputs
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(0)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        d.taPeriodHours.setValue(3.0)
        d.taPeakFactorK.setValue(0.4)
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(0.6)
        d._write_layer_to_gpkg = MagicMock(return_value=None)
        d._prepare_assignment = MagicMock(return_value=self._prepared_assignment())
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri') as mock_write:
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        regs, _g = outputs.registros_da_camada(d._last_assignment_mem)
        f = 0.4 * 0.6
        self.assertAlmostEqual(
            max(r['volume'] for r in regs), 500.0 * f, places=6)
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertEqual(meta['unidade_matriz'], 'veh/period (3 h)')
        self.assertAlmostEqual(meta['periodo_h'], 3.0)
        self.assertAlmostEqual(meta['fator_k'], 0.4)
        self.assertAlmostEqual(meta['fator_d'], 0.6)
        self.assertAlmostEqual(meta['fator_conversao'], f)
        self.assertIn('N = 3 h, K = 0.4, D = 0.6', d.last_message[1])
        self.assertIn('1/f = {:g}'.format(1.0 / f), d.last_message[1])

    def test_odme_two_way_returns_matrix_divided_by_f(self):
        """(d) ODME classe única com two-way: matriz_od_odme sai dividida por f = D (D4)."""
        from qgis.core import QgsProject, QgsVectorLayer
        from desire_lines.traffic import assignment, counts, outputs
        from test import sioux_falls

        sioux_falls.init_processing()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(lambda: shutil.rmtree(tmpdir, ignore_errors=True))
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_tw.gpkg'))

        d_val = 0.5
        sf_roads = sioux_falls.road_layer('EPSG:32614', tntp_attrs=True)
        sf_cents = self._create_sioux_falls_centroids_layer('EPSG:32614')
        ref_trips = sioux_falls.load_trips()
        fields = ('zona_orig', 'zona_dest', 'viagens_h')
        matrix_ref = self._create_od_matrix_layer(ref_trips, fields=fields)

        project = QgsProject.instance()
        base_layers = [sf_roads, sf_cents, matrix_ref]
        project.addMapLayers(base_layers)
        self.addCleanup(lambda: project.removeMapLayers([l.id() for l in base_layers]))

        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(sf_roads)
        d.taCentroidsCombo.setLayer(sf_cents)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(matrix_ref)
        d.taOriginField.setField('zona_orig')
        d.taDestField.setField('zona_dest')
        d.taValueField.setField('viagens_h')
        d.taMethod.setCurrentIndex(0)  # AoN

        # Postos com contagens iguais aos volumes da alocação de referência
        g_ref, arcs_ref, _zn, od_ref, _unm = d._prepare_assignment()
        flows_ref, _, stats_ref = assignment.assign(
            g_ref, arcs_ref, od_ref, method='aon')
        ref_assign_layer = outputs.flows_to_layer(
            arcs_ref, flows_ref, stats=stats_ref, crs=d.traffic_crs
        )
        cand_points = []
        seen = set()
        for feat in ref_assign_layer.getFeatures():
            if (feat['volume'] or 0.0) <= 0.0:
                continue
            geom = feat.geometry()
            mid = geom.interpolate(geom.length() * 0.5).asPoint()
            key = (round(mid.x(), 1), round(mid.y(), 1))
            if key in seen:
                continue
            seen.add(key)
            cand_points.append((mid.x(), mid.y()))
        step = max(1, len(cand_points) // 10)
        chosen_pts = cand_points[::step][:10]
        probe_layer = self._create_posts_layer(
            [(f'P{i+1}', pt, 1.0) for i, pt in enumerate(chosen_pts)],
            crs_auth=d.traffic_crs.authid(),
        )
        ref_matched, _ = counts.casar_postos(
            assign_layer=ref_assign_layer,
            posts_layer=probe_layer,
            count_field='contagem',
            id_field='posto_id',
            max_dist_m=200.0,
            fator=1.0,
            transform_context=project.transformContext(),
        )
        posts = self._create_posts_layer(
            [
                (r['posto'], chosen_pts[i], r['modelado'])
                for i, r in enumerate(ref_matched)
                if r['faixa'] != 'sem_link' and r['modelado'] > 0.0
            ],
            crs_auth=d.traffic_crs.authid(),
        )
        project.addMapLayers([posts])
        self.addCleanup(lambda: project.removeMapLayers([posts.id()]))

        d.taCountsCombo.setLayer(posts)
        d.taCountField.setField('contagem')
        d.taPostIdField.setField('posto_id')
        d.taCalibFactor.setValue(1.0)
        d.taOdmeOuterIter.setValue(5)
        d.taOdmeInnerIter.setValue(10)

        added_layers = {}

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            project.addMapLayers([lyr])
            self.addCleanup(lambda lid=lyr.id(): project.removeMapLayers([lid]))
            added_layers[name] = lyr
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer

        # Rodada A: hora sem two-way, semente 0,7×ref → matriz estimada em veh/h
        matrix_a = self._create_od_matrix_layer(
            [(o, dst, dem * 0.7) for o, dst, dem in ref_trips], fields=fields)
        project.addMapLayers([matrix_a])
        self.addCleanup(lambda: project.removeMapLayers([matrix_a.id()]))
        d.taMatrixCombo.setLayer(matrix_a)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        d.taTwoWayCheck.setChecked(False)
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_odme()
        self.assertIn('matriz_od_odme', added_layers)
        rows_a = {
            (int(f['zona_orig']), int(f['zona_dest'])): float(f['viagens_h'])
            for f in added_layers['matriz_od_odme'].getFeatures()
        }

        # Rodada B: hora com two-way D e semente 0,7×ref/D → mesma matriz de
        # trabalho (D × semente_B = 0,7×ref) e mesmos alvos: a otimização é a
        # mesma, então a matriz devolvida é a estimada dividida por f = D
        added_layers.clear()
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'odme_tw_b.gpkg'))
        matrix_b = self._create_od_matrix_layer(
            [(o, dst, dem * 0.7 / d_val) for o, dst, dem in ref_trips],
            fields=fields,
        )
        project.addMapLayers([matrix_b])
        self.addCleanup(lambda: project.removeMapLayers([matrix_b.id()]))
        d.taMatrixCombo.setLayer(matrix_b)
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(d_val)
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.run_odme()
        self.assertIn('matriz_od_odme', added_layers)
        level_b, msg_b = d.last_message
        self.assertIn(level_b, ('success', 'warning'), msg_b)
        self.assertIn('matrix unit: veh/h (peak hour), D = 0.5', msg_b)
        rows_b = {
            (int(f['zona_orig']), int(f['zona_dest'])): float(f['viagens_h'])
            for f in added_layers['matriz_od_odme'].getFeatures()
        }

        self.assertEqual(set(rows_b.keys()), set(rows_a.keys()))
        for pair, val_a in rows_a.items():
            self.assertAlmostEqual(rows_b[pair], val_a / d_val, places=4)

    # --- Apply 1/f to calibration factor button (issue #7, D5) ---

    def test_apply_calib_factor_button_enabling(self):
        """taApplyCalibFactor fica desabilitado em hora sem two-way e habilitado nos demais casos (D5)."""
        d = self.dialog
        self.assertTrue(d.taCalibGroup.isAncestorOf(d.taApplyCalibFactor))
        self.assertGreaterEqual(d.taCalibGrid.indexOf(d.taApplyCalibFactor), 0)

        # Estado inicial: hora sem two-way -> desabilitado
        self.assertEqual(d.taMatrixUnit.currentData(), 'hora')
        self.assertFalse(d.taTwoWayCheck.isChecked())
        self.assertFalse(d.taApplyCalibFactor.isEnabled())

        # dia -> habilitado
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        self.assertTrue(d.taApplyCalibFactor.isEnabled())

        # periodo -> habilitado
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        self.assertTrue(d.taApplyCalibFactor.isEnabled())

        # hora com two-way -> habilitado
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        self.assertFalse(d.taApplyCalibFactor.isEnabled())
        d.taTwoWayCheck.setChecked(True)
        self.assertTrue(d.taApplyCalibFactor.isEnabled())

        # hora sem two-way novamente -> desabilitado
        d.taTwoWayCheck.setChecked(False)
        self.assertFalse(d.taApplyCalibFactor.isEnabled())

    def test_apply_calib_factor_sets_inverse_f_with_message(self):
        """dia K=0,10 põe taCalibFactor=10 com mensagem; período + two-way usa 1/(K*D) (D5)."""
        d = self.dialog

        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.10)
        d.taTwoWayCheck.setChecked(False)
        d.taApplyCalibFactor.click()
        self.assertAlmostEqual(d.taCalibFactor.value(), 10.0, places=4)
        self.assertEqual(d.last_message[0], 'info')
        self.assertIn('1/f = 10', d.last_message[1])

        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        d.taPeriodHours.setValue(3.0)
        d.taPeakFactorK.setValue(0.4)
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(0.5)
        d.taApplyCalibFactor.click()
        self.assertAlmostEqual(d.taCalibFactor.value(), 5.0, places=4)
        self.assertEqual(d.last_message[0], 'info')
        self.assertIn('1/f = 5', d.last_message[1])

    def test_apply_calib_factor_missing_k_warns_and_keeps_field_intact(self):
        """K não informado emite aviso e mantém taCalibFactor intacto (D5)."""
        d = self.dialog
        d.taCalibFactor.setValue(2.5)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.0)
        d.taTwoWayCheck.setChecked(False)

        d.taApplyCalibFactor.click()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('K', d.last_message[1])
        self.assertAlmostEqual(d.taCalibFactor.value(), 2.5, places=4)

        # Two-way sem D também avisa e mantém o campo intacto
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(0.0)
        d.taApplyCalibFactor.click()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('D', d.last_message[1])
        self.assertAlmostEqual(d.taCalibFactor.value(), 2.5, places=4)

    # --- Capacity unit selector (issue #37, Decisões 3 e 7) -----------------

    def test_capacity_unit_default_is_hour_and_helper(self):
        """taCapacityUnit nasce em 'hora', sem colisão no taAssignGrid, com tooltip e _capacity_daily()."""
        d = self.dialog
        self.assertTrue(d.taAssignGroup.isAncestorOf(d.taLabelCapacityUnit))
        self.assertTrue(d.taAssignGroup.isAncestorOf(d.taCapacityUnit))
        self.assertEqual(d.taCapacityUnit.count(), 2)
        self.assertEqual(
            [d.taCapacityUnit.itemData(i) for i in range(d.taCapacityUnit.count())],
            ['hora', 'dia'],
        )
        self.assertEqual(d.taCapacityUnit.currentData(), 'hora')
        self.assertFalse(d._capacity_daily())

        tip = d.taCapacityUnit.toolTip()
        self.assertIn('veh/day', tip)
        self.assertIn('K', tip)
        self.assertIn('HCM', tip)

        # Sem sobreposição de célula no taAssignGrid
        grid = d.taAssignGrid
        cells = [
            grid.getItemPosition(grid.indexOf(w))[:2]
            for w in (
                d.taLabelPeriodHours, d.taPeriodHours,
                d.taLabelCapacityUnit, d.taCapacityUnit,
                d.taMatrixUnit, d.taPeakFactorK,
                d.taTwoWayCheck, d.taDirSplit, d.taSkimCheck,
            )
        ]
        self.assertEqual(len(cells), len(set(cells)))

        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        self.assertTrue(d._capacity_daily())
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('hora'))
        self.assertFalse(d._capacity_daily())

    def test_capacity_unit_daily_disables_k_and_gates_calib_button_on_two_way(self):
        """Com capacidade em 'dia', K e seu rótulo ficam desabilitados e taApplyCalibFactor segue two-way."""
        d = self.dialog
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taTwoWayCheck.setChecked(False)
        self.assertTrue(d.taPeakFactorK.isEnabled())
        self.assertTrue(d.taLabelPeakFactorK.isEnabled())
        self.assertTrue(d.taApplyCalibFactor.isEnabled())

        # Capacidade em dia -> K/rótulo desabilitados; botão 1/f desabilitado sem two-way
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        self.assertFalse(d.taPeakFactorK.isEnabled())
        self.assertFalse(d.taLabelPeakFactorK.isEnabled())
        self.assertFalse(d.taApplyCalibFactor.isEnabled())

        # Com two-way ligado -> botão 1/f habilita, K permanece desabilitado
        d.taTwoWayCheck.setChecked(True)
        self.assertFalse(d.taPeakFactorK.isEnabled())
        self.assertFalse(d.taLabelPeakFactorK.isEnabled())
        self.assertTrue(d.taApplyCalibFactor.isEnabled())

        # Mesmo com matriz em periodo, capacidade em dia mantém K desabilitado
        d.taTwoWayCheck.setChecked(False)
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('periodo'))
        self.assertFalse(d.taPeakFactorK.isEnabled())
        self.assertFalse(d.taLabelPeakFactorK.isEnabled())
        self.assertFalse(d.taApplyCalibFactor.isEnabled())

        # Voltando capacidade para hora -> K e botão 1/f voltam a habilitar
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('hora'))
        self.assertTrue(d.taPeakFactorK.isEnabled())
        self.assertTrue(d.taLabelPeakFactorK.isEnabled())
        self.assertTrue(d.taApplyCalibFactor.isEnabled())

    def test_pnt_preset_resets_capacity_unit_to_hour(self):
        """Preset PNT (botão e importação) força taCapacityUnit para 'hora' e reabilita K."""
        from desire_lines.traffic import multiclass
        self._multiclass_setup()
        d = self.dialog

        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        self.assertTrue(d._capacity_daily())
        d.taClassPnt.click()
        self.assertEqual(d.taCapacityUnit.currentData(), 'hora')
        self.assertFalse(d._capacity_daily())
        self.assertEqual(d.taMatrixUnit.currentData(), 'dia')
        self.assertTrue(d.taPeakFactorK.isEnabled())
        self.assertAlmostEqual(d.taPeakFactorK.value(), multiclass.PRESET_PNT_K)

        # Caminho da importação com as 3 classes PNT também força 'hora'
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        self.assertTrue(d._capacity_daily())
        applied = d._fill_classes_from_import(['Matriz_L', 'Matriz_P_I', 'Matriz_P_II'])
        self.assertTrue(applied)
        self.assertEqual(d.taCapacityUnit.currentData(), 'hora')
        self.assertFalse(d._capacity_daily())
        self.assertTrue(d.taPeakFactorK.isEnabled())

        tip = d.taClassPnt.toolTip()
        self.assertIn('veh/h', tip)
        self.assertIn('veh/day', tip)

    # --- Capacity unit gate, stats and notes (issue #37, Passo 4) -----------

    def test_capacity_daily_blocks_non_daily_matrix_with_message(self):
        """Capacidade 'dia' + matriz veh/h ou veh/period → bloqueado com aviso."""
        d = self.dialog
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))

        for bad_unit in ('hora', 'periodo'):
            d.last_message = None
            d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData(bad_unit))
            self.assertEqual(d._input_conversion(), (False, None))
            self.assertIsNotNone(d.last_message)
            self.assertEqual(d.last_message[0], 'warning')
            self.assertIn('veh/day', d.last_message[1])

    def test_capacity_daily_with_daily_matrix_returns_none_and_does_not_multiply(self):
        """Capacidade 'dia' + matriz veh/day sem two-way → conv None e nenhuma multiplicação."""
        from desire_lines.traffic import outputs
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taMethod.setCurrentIndex(0)

        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taTwoWayCheck.setChecked(False)

        # Mesmo com K=0 ou K=0.10 no spinbox desabilitado, devolve (True, None)
        for k_val in (0.0, 0.10):
            d.taPeakFactorK.setValue(k_val)
            self.assertEqual(d._input_conversion(), (True, None))

        # Alocação não multiplica a demanda (500 permanece 500, não 50)
        d.taPeakFactorK.setValue(0.10)
        d._write_layer_to_gpkg = MagicMock(return_value=None)
        d._prepare_assignment = MagicMock(return_value=self._prepared_assignment())
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        regs, _g = outputs.registros_da_camada(d._last_assignment_mem)
        self.assertAlmostEqual(max(r['volume'] for r in regs), 500.0, places=6)
        self.assertIn(
            'matrix unit: veh/day (AADT), capacity unit: veh/day (no K)',
            d.last_message[1],
        )
        self.assertNotIn('1/K', d.last_message[1])

    def test_capacity_daily_two_way_uses_only_d_and_sets_unidade_capacidade(self):
        """Capacidade 'dia' + two-way usa k=None, fator=D e conv['unidade_capacidade']; 'hora' idem."""
        d = self.dialog

        # Modo 'hora' com K=0.10 e D=0.6 -> unidade_capacidade == 'hora', fator == 0.06
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('hora'))
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.10)
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(0.6)
        ok, conv_h = d._input_conversion()
        self.assertTrue(ok)
        self.assertEqual(conv_h['unidade_capacidade'], 'hora')
        self.assertAlmostEqual(conv_h['fator_k'], 0.10)
        self.assertAlmostEqual(conv_h['fator_d'], 0.6)
        self.assertAlmostEqual(conv_h['fator_conversao'], 0.06)

        # Modo 'dia' com K=0.10 e D=0.6 -> k=None, fator=0.6 (só D), unidade_capacidade == 'dia'
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        ok, conv_d = d._input_conversion()
        self.assertTrue(ok)
        self.assertEqual(conv_d['unidade'], 'dia')
        self.assertEqual(conv_d['unidade_capacidade'], 'dia')
        self.assertIsNone(conv_d['periodo_h'])
        self.assertIsNone(conv_d['fator_k'])
        self.assertAlmostEqual(conv_d['fator_d'], 0.6)
        self.assertAlmostEqual(conv_d['fator_conversao'], 0.6)

        # Modo 'dia' com two-way mas D inválido -> bloqueado nomeando D
        d.taDirSplit.setValue(0.0)
        self.assertEqual(d._input_conversion(), (False, None))
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('D', d.last_message[1])

    def test_k_is_preset_false_in_daily_capacity_mode(self):
        """_k_is_preset() vira False quando taCapacityUnit muda para 'dia' (UCP segue preset)."""
        self._multiclass_setup()
        d = self.dialog
        d.taClassPnt.click()
        self.assertTrue(d._ucp_is_preset())
        self.assertTrue(d._k_is_preset())

        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        self.assertTrue(d._ucp_is_preset())
        self.assertFalse(d._k_is_preset())

    def test_annotate_stats_has_unidade_capacidade_in_both_modes_and_no_k_in_daily(self):
        """_annotate_stats grava unidade_capacidade nos dois modos e omite fator_k no 'dia'."""
        d = self.dialog

        # 1) Modo 'hora' sem two-way (conv None)
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('hora'))
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        d.taTwoWayCheck.setChecked(False)
        stats_h0 = d._annotate_stats({'metodo': 'aon'}, None, None)
        self.assertEqual(stats_h0['unidade_capacidade'], 'hora')
        self.assertNotIn('unidade_matriz', stats_h0)
        self.assertNotIn('fator_k', stats_h0)

        # 2) Modo 'hora' com matriz 'dia' e K=0.10
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.10)
        ok, conv_hk = d._input_conversion()
        self.assertTrue(ok)
        stats_hk = d._annotate_stats({'metodo': 'bfw'}, None, conv_hk)
        self.assertEqual(stats_hk['unidade_capacidade'], 'hora')
        self.assertEqual(stats_hk['unidade_matriz'], 'veh/day (AADT)')
        self.assertAlmostEqual(stats_hk['fator_k'], 0.10)
        self.assertIn('fator_k_origem', stats_hk)

        # 3) Modo 'dia' sem two-way (conv None, mesmo com K=0.10 no widget)
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        ok, conv_d0 = d._input_conversion()
        self.assertTrue(ok)
        self.assertIsNone(conv_d0)
        stats_d0 = d._annotate_stats({'metodo': 'bfw'}, None, conv_d0)
        self.assertEqual(stats_d0['unidade_capacidade'], 'dia')
        self.assertEqual(stats_d0['unidade_matriz'], 'veh/day (AADT)')
        self.assertNotIn('fator_k', stats_d0)
        self.assertNotIn('fator_k_origem', stats_d0)
        self.assertNotIn('fator_conversao', stats_d0)

        # 4) Modo 'dia' com two-way D=0.6
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(0.6)
        ok, conv_dd = d._input_conversion()
        self.assertTrue(ok)
        stats_dd = d._annotate_stats({'metodo': 'bfw'}, None, conv_dd)
        self.assertEqual(stats_dd['unidade_capacidade'], 'dia')
        self.assertEqual(stats_dd['unidade_matriz'], 'veh/day (AADT)')
        self.assertNotIn('fator_k', stats_dd)
        self.assertNotIn('fator_k_origem', stats_dd)
        self.assertAlmostEqual(stats_dd['fator_d'], 0.6)
        self.assertAlmostEqual(stats_dd['fator_conversao'], 0.6)

    def test_daily_notes_and_mode_dependent_volume_labels(self):
        """Notas e rótulos de volume respeitam o modo 'dia' sem alterar textos do modo 'hora'."""
        self._multiclass_setup()
        d = self.dialog
        d.taClassPnt.click()
        specs = d._validate_class_inputs()
        fake_stats = {'classes': [('Matriz_L', 1.0, False), ('Matriz_P_I', 1.5, True)]}

        # Modo 'hora' preservado intacto
        self.assertEqual(d.taMatrixUnit.itemText(0), 'veh/h (peak hour)')
        ok, conv_h = d._input_conversion()
        self.assertTrue(ok)
        notes_h = ' | '.join(d._class_notes(fake_stats, specs, conv_h))
        self.assertIn('capacity in PCE/h', notes_h)
        self.assertIn('matrix unit: veh/day (AADT), K = 0.1', notes_h)
        self.assertIn('for daily counts use calibration factor 1/K = 10', notes_h)
        self.assertIn('PNT preset (DNIT)', notes_h)
        self.assertIn('peak-hour modelled flows', d.taApplyCalibFactor.toolTip())

        # Modo 'dia' sem two-way
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        d.taTwoWayCheck.setChecked(False)
        self.assertEqual(
            d._conv_unit_note(None),
            'matrix unit: veh/day (AADT), capacity unit: veh/day (no K)',
        )
        notes_d = ' | '.join(d._class_notes(fake_stats, specs, None))
        self.assertIn('capacity in PCE/day', notes_d)
        self.assertNotIn('PCE/h', notes_d)
        self.assertIn(
            'matrix unit: veh/day (AADT), capacity unit: veh/day (no K)',
            notes_d,
        )
        self.assertNotIn('1/K', notes_d)
        self.assertNotIn('PNT preset (DNIT)', notes_d)
        self.assertIn('daily modelled flows', d.taApplyCalibFactor.toolTip())
        self.assertNotIn('peak-hour', d.taApplyCalibFactor.toolTip())

        # ODME notes em 'dia' sem two-way (multiclasse e classe única)
        for inc_h in (False, True):
            odme_d0 = ' | '.join(d._odme_unit_notes(None, 1.0, include_hour=inc_h))
            self.assertIn(
                'matrix unit: veh/day (AADT), capacity unit: veh/day (no K), factor = 1',
                odme_d0,
            )
            self.assertNotIn('veh/h', odme_d0)
            self.assertNotIn('peak hour', odme_d0)
            self.assertNotIn('peak-hour', odme_d0)

        # ODME notes em 'dia' com two-way D=0.5 e factor=1
        d.taTwoWayCheck.setChecked(True)
        d.taDirSplit.setValue(0.5)
        ok, conv_d = d._input_conversion()
        self.assertTrue(ok)
        self.assertEqual(
            d._conv_unit_note(conv_d),
            'matrix unit: veh/day (AADT), capacity unit: veh/day (no K), D = 0.5',
        )
        odme_dd = ' | '.join(d._odme_unit_notes(conv_d, 1.0, include_hour=True))
        self.assertIn(
            'counts compared as daily volumes (factor 1); '
            'for counts in the matrix unit use 1/f = 2',
            odme_dd,
        )
        self.assertNotIn('peak-hour', odme_dd)
        self.assertNotIn('1/K', odme_dd)

        # Caixa da unidade da matriz não muda no modo 'dia'
        self.assertEqual(d.taMatrixUnit.itemText(0), 'veh/h (peak hour)')

    # --- Daily capacity enforcement and E2E equivalence (issue #37, Passo 5) -

    def _daily_capacity_panel_setup(
        self, caps_by_id, single_demand=6000.0, pnt_demands=(4000.0, 600.0, 400.0)
    ):
        """Rede com 2 rotas paralelas (L1 direta, L2+L3 desvio), centróides e matriz OD."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer

        road_layer = QgsVectorLayer(
            'LineString?crs=EPSG:32614&field=link_id:string&field=capacidade:double',
            'roads_daily_cap', 'memory',
        )
        link_geoms = [
            ('L1', [(700000.0, 4830000.0), (701000.0, 4830000.0)]),
            ('L2', [(700000.0, 4830000.0), (700500.0, 4830300.0)]),
            ('L3', [(700500.0, 4830300.0), (701000.0, 4830000.0)]),
        ]
        r_feats = []
        for lid, pts in link_geoms:
            feat = QgsFeature(road_layer.fields())
            feat.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in pts]))
            feat.setAttribute('link_id', lid)
            cap_val = caps_by_id.get(lid)
            if cap_val is not None:
                feat.setAttribute('capacidade', float(cap_val))
            r_feats.append(feat)
        road_layer.dataProvider().addFeatures(r_feats)
        road_layer.updateExtents()

        cent_layer = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=zone_id:int', 'centroids_daily_cap', 'memory',
        )
        c_feats = []
        for zid, (x, y) in [(1, (700000.0, 4830000.0)), (2, (701000.0, 4830000.0))]:
            feat = QgsFeature(cent_layer.fields())
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            feat.setAttribute('zone_id', zid)
            c_feats.append(feat)
        cent_layer.dataProvider().addFeatures(c_feats)
        cent_layer.updateExtents()

        matrix_layer = QgsVectorLayer(
            'None?field=origem:int&field=destino:int&field=demanda:double'
            '&field=Matriz_L:double&field=Matriz_P_I:double&field=Matriz_P_II:double',
            'od_daily_cap', 'memory',
        )
        m_feat = QgsFeature(matrix_layer.fields())
        m_feat.setAttribute('origem', 1)
        m_feat.setAttribute('destino', 2)
        m_feat.setAttribute('demanda', float(single_demand))
        m_feat.setAttribute('Matriz_L', float(pnt_demands[0]))
        m_feat.setAttribute('Matriz_P_I', float(pnt_demands[1]))
        m_feat.setAttribute('Matriz_P_II', float(pnt_demands[2]))
        matrix_layer.dataProvider().addFeatures([m_feat])

        project = QgsProject.instance()
        project.addMapLayers([road_layer, cent_layer, matrix_layer])
        self.addCleanup(lambda: project.removeMapLayers(
            [road_layer.id(), cent_layer.id(), matrix_layer.id()]))

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d = self.dialog
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'out.gpkg'))
        d.taNetFromLayer.setChecked(True)
        d.taNetworkCombo.setLayer(road_layer)
        d.taIdField.setField('link_id')
        d.taCentroidsCombo.setLayer(cent_layer)
        d.taZoneIdField.setField('zone_id')
        d.taMatrixCombo.setLayer(matrix_layer)
        d.taOriginField.setField('origem')
        d.taDestField.setField('destino')
        d.taValueField.setField('demanda')
        d.taMethod.setCurrentIndex(d.TRAFFIC_METHODS.index('bfw'))
        d.taMaxIter.setValue(200)
        d.taGapTol.setValue(1e-6)
        d.taTwoWayCheck.setChecked(False)

        published = []

        def _mock_write(layer, table):
            published.append((table, layer))
            return layer

        d._write_layer_to_gpkg = MagicMock(side_effect=_mock_write)
        return road_layer, published

    def test_capacity_daily_missing_capacity_is_critical_and_publishes_nothing(self):
        """Link sem capacidade no modo 'dia' → mensagem crítica citando o id e nada publicado."""
        _road, published = self._daily_capacity_panel_setup(
            {'L1': 4000.0, 'L2': None, 'L3': 6000.0}, single_demand=6000.0,
        )
        d = self.dialog
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))

        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()

        self.assertIsNotNone(d.last_message)
        self.assertEqual(d.last_message[0], 'critical')
        self.assertIn('L2', d.last_message[1])
        self.assertEqual(published, [])

    def test_capacity_hour_regression_missing_capacity_uses_hcm_with_same_flows(self):
        """Regressão: na mesma camada com link sem capacidade, modo 'hora' mantém HCM e fluxos idênticos."""
        from desire_lines.traffic import assignment, graph

        road_layer, published = self._daily_capacity_panel_setup(
            {'L1': 400.0, 'L2': None, 'L3': 600.0}, single_demand=1000.0,
        )
        d = self.dialog

        # 1) Confirma que a mesma camada falha em modo 'dia'
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'critical')
        self.assertIn('L2', d.last_message[1])
        self.assertEqual(published, [])

        # 2) Em modo 'hora', a mesma camada roda normalmente com L2 no HCM
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('hora'))
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('hora'))
        with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                   return_value='uri'):
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(len(published), 1)
        layer = published[0][1]

        panel_by_arc = {
            (f['link_id'], f['sentido']): (
                float(f['volume']), float(f['capacidade']), f['src_capacidade']
            )
            for f in layer.getFeatures()
        }
        # Referência direta com network.build_network(..., exigir_capacidade=False)
        ref_arcs = network.build_network(
            list(road_layer.getFeatures()),
            overrides=d._traffic_overrides(),
            field_map=d._traffic_field_map(),
            defaults=d._traffic_defaults(),
            id_field='link_id',
            exigir_capacidade=False,
        )
        net_arcs, conn_arcs, node_by_idx, _rep = network.anchor_centroids(
            ref_arcs,
            [(700000.0, 4830000.0), (701000.0, 4830000.0)],
            max_dist_m=d.taMaxDist.value(),
            connector_ffs_kmh=d.taConnSpeed.value(),
            connector_capacity_vph=d.taConnCapacity.value(),
        )
        all_arcs = net_arcs + conn_arcs
        ref_flows, _hist, _stats = assignment.assign(
            graph.build_graph(all_arcs),
            all_arcs,
            [(node_by_idx[0], node_by_idx[1], 1000.0)],
            method='bfw',
            max_iter=200,
            gap_tol=1e-6,
        )
        ref_by_arc = {
            (arc.link_id, 'fw' if arc.forward else 'bw'): (float(flow), float(arc.capacity))
            for arc, flow in zip(all_arcs, ref_flows)
            if arc.scope not in network.VIRTUAL_SCOPES
        }

        self.assertEqual(set(panel_by_arc), set(ref_by_arc))
        for key, (ref_vol, ref_cap) in ref_by_arc.items():
            vol, cap, src = panel_by_arc[key]
            self.assertAlmostEqual(vol, ref_vol, places=6, msg=key)
            self.assertAlmostEqual(cap, ref_cap, places=6, msg=key)
            if key[0] == 'L2':
                self.assertEqual(src, 'padrao')
                self.assertGreater(cap, 0.0)
            else:
                self.assertEqual(src, 'oficial')

    def test_capacity_daily_end_to_end_scales_volumes_by_10_single_and_pnt(self):
        """Ponta a ponta: cap ×10 + 'dia' vs cap + K=0.10 → volumes ×10 (classe única e preset PNT)."""
        d = self.dialog
        caps_hour = {'L1': 400.0, 'L2': 600.0, 'L3': 600.0}
        caps_day = {k: v * 10.0 for k, v in caps_hour.items()}

        def _run_case(caps, daily_cap, pnt):
            _road, published = self._daily_capacity_panel_setup(
                caps, single_demand=6000.0, pnt_demands=(4000.0, 600.0, 400.0),
            )
            if pnt:
                d.taClassPnt.click()
                if daily_cap:
                    d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
            else:
                d.taClassTable.setRowCount(0)
                d._update_traffic_tab_state()
                d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
                if daily_cap:
                    d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
                else:
                    d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('hora'))
                    d.taPeakFactorK.setValue(0.10)
            with patch('desire_lines.traffic_panel.ui_common.write_layer_to_gpkg_file',
                       return_value='uri'):
                d.run_assignment()
            self.assertEqual(d.last_message[0], 'success', d.last_message)
            self.assertEqual(len(published), 1)
            return {
                (f['link_id'], f['sentido']): {
                    fld.name(): f[fld.name()] for fld in published[0][1].fields()
                }
                for f in published[0][1].getFeatures()
            }

        # 1) Classe única
        hour_single = _run_case(caps_hour, daily_cap=False, pnt=False)
        day_single = _run_case(caps_day, daily_cap=True, pnt=False)
        self.assertEqual(set(hour_single), set(day_single))
        # Confirma equilíbrio congestionado real (ambas as rotas com fluxo positivo)
        self.assertGreater(hour_single[('L1', 'fw')]['volume'], 100.0)
        self.assertGreater(hour_single[('L2', 'fw')]['volume'], 10.0)
        for key in hour_single:
            self.assertAlmostEqual(
                day_single[key]['volume'], 10.0 * hour_single[key]['volume'],
                places=2, msg=f'single volume {key}',
            )
            self.assertAlmostEqual(
                day_single[key]['vc'], hour_single[key]['vc'],
                places=4, msg=f'single vc {key}',
            )

        # 2) Preset PNT (multiclasse)
        hour_pnt = _run_case(caps_hour, daily_cap=False, pnt=True)
        day_pnt = _run_case(caps_day, daily_cap=True, pnt=True)
        self.assertEqual(set(hour_pnt), set(day_pnt))
        self.assertGreater(hour_pnt[('L1', 'fw')]['volume'], 100.0)
        self.assertGreater(hour_pnt[('L2', 'fw')]['volume'], 10.0)
        for key in hour_pnt:
            for col in ('volume', 'volume_ucp', 'vol_matriz_l', 'vol_matriz_p_i', 'vol_matriz_p_ii'):
                self.assertAlmostEqual(
                    day_pnt[key][col], 10.0 * hour_pnt[key][col],
                    places=2, msg=f'pnt {col} {key}',
                )
            self.assertAlmostEqual(
                day_pnt[key]['vc'], hour_pnt[key]['vc'],
                places=4, msg=f'pnt vc {key}',
            )

    def test_gravity_group_placement_and_button_state(self):
        """Grupo abaixo das classes; botão segue a aba; 'a' só em gama; laço só com realimentação."""
        d = self.dialog
        self.assertTrue(d.tabAllocationLayout.indexOf(d.taGravityGroup)
                        == d.tabAllocationLayout.indexOf(d.taClassGroup) + 1)
        self.assertEqual(d.taGravityGroup.title(), 'Demand model (gravity)')
        self.assertEqual(d.taGravityRun.text(), 'Run gravity model')
        self.assertFalse(d.taGravityRun.isEnabled())

        self._gravity_setup(with_fields=True)
        self.assertTrue(d.taGravityRun.isEnabled())
        self.assertEqual(d.taGravityProdField.layer(), d.taCentroidsCombo.currentLayer())
        self.assertEqual(d.taGravityAttrField.layer(), d.taCentroidsCombo.currentLayer())
        self.assertEqual(d.taGravityProdField.currentField(), '')

        self.assertFalse(d.taGravityShape.isEnabled())
        d.taGravityFunction.setCurrentIndex(d.taGravityFunction.findData('gama'))
        self.assertTrue(d.taGravityShape.isEnabled())
        d.taGravityFunction.setCurrentIndex(d.taGravityFunction.findData('potencia'))
        self.assertFalse(d.taGravityShape.isEnabled())

        self.assertFalse(d.taGravityMaxIter.isEnabled())
        self.assertFalse(d.taGravityTol.isEnabled())
        d.taGravityFeedback.setChecked(True)
        self.assertTrue(d.taGravityMaxIter.isEnabled())
        self.assertTrue(d.taGravityTol.isEnabled())

        d.taClassPnt.click()  # multiclasse
        self.assertFalse(d.taGravityRun.isEnabled())

    def test_gravity_refuses_multiclass(self):
        """Multiclasse: recusa com mensagem clara e não grava nada."""
        d = self.dialog
        published = self._gravity_setup()
        d.taClassAdd.click()
        self._run_gravity()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('single demand class', d.last_message[1])
        self.assertEqual(published, [])

    def test_gravity_reproduces_base_year_without_fields_or_feedback(self):
        """Sem campos nem realimentação: margens observadas, matriz relível e mensagem com beta."""
        d = self.dialog
        published = self._gravity_setup()
        self._run_gravity()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual([t for t, _l in published], [self.PREF + 'matriz_od_gravidade'])
        layer = published[0][1]
        self.assertFalse(layer.isSpatial())
        self.assertEqual([f.name() for f in layer.fields()],
                         ['origem', 'destino', 'demanda'])
        out = self._layer_matrix(layer)
        self.assertEqual(set(out), set(self.GRAVITY_DEMAND))
        self.assertAlmostEqual(
            sum(out.values()), sum(self.GRAVITY_DEMAND.values()), places=3)
        for zona in (1, 2, 3):
            self.assertAlmostEqual(
                sum(v for (o, _d), v in out.items() if o == zona),
                sum(v for (o, _d), v in self.GRAVITY_DEMAND.items() if o == zona),
                places=2)
        msg = d.last_message[1]
        self.assertIn('Gravity model (exponencial)', msg)
        self.assertIn('beta = ', msg)
        self.assertIn('mean travel time observed', msg)
        self.assertIn('Furness:', msg)
        self.assertIn('matriz_od_gravidade (6 pairs)', msg)
        self.assertNotIn('feedback', msg)

        # Relível como matriz OD pelo próprio painel.
        zone_node = {1: 1, 2: 2, 3: 3}
        pares, unmatched = d.read_od_pairs(
            list(layer.getFeatures()), zone_node,
            origin_field='origem', dest_field='destino', value_field='demanda')
        self.assertEqual(unmatched, 0)
        self.assertEqual(len(pares), 6)

    def test_gravity_with_production_attraction_fields_scales_attractions(self):
        """Campos de produção/atração: margens de saída = produções; atrações escaladas são avisadas."""
        d = self.dialog
        published = self._gravity_setup(
            with_fields=True,
            prod_attr={1: (500.0, 300.0), 2: (700.0, 800.0), 3: (800.0, 1100.0)})
        d.taGravityProdField.setField('prod')
        d.taGravityAttrField.setField('attr')
        d.taGravityFunction.setCurrentIndex(d.taGravityFunction.findData('potencia'))
        self._run_gravity()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertIn('Gravity model (potencia)', d.last_message[1])
        self.assertIn('attractions scaled', d.last_message[1])
        out = self._layer_matrix(published[0][1])
        for zona, prod in {1: 500.0, 2: 700.0, 3: 800.0}.items():
            self.assertAlmostEqual(
                sum(v for (o, _d), v in out.items() if o == zona), prod, places=1)
        self.assertAlmostEqual(sum(out.values()), 2000.0, places=1)

    def test_gravity_invalid_production_value_is_critical(self):
        """Campo com valor vazio é erro explícito, não zero em silêncio."""
        d = self.dialog
        published = self._gravity_setup(
            with_fields=True, prod_attr={1: (500.0, 300.0), 2: (None, 800.0)})
        d.taGravityProdField.setField('prod')
        self._run_gravity()
        self.assertEqual(d.last_message[0], 'critical')
        self.assertIn('Gravity model failed', d.last_message[1])
        self.assertIn("'prod'", d.last_message[1])
        self.assertEqual(published, [])

    def test_gravity_feedback_converges_under_aon(self):
        """Realimentação sob AoN (custo fixo) converge em 2 iterações e vira success."""
        d = self.dialog
        published = self._gravity_setup()
        d.taGravityFeedback.setChecked(True)
        self._run_gravity()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertIn('feedback: converged in 2 iteration(s)', d.last_message[1])
        self.assertEqual(len(published), 1)

    def test_gravity_feedback_not_converged_is_warning(self):
        """Realimentação com 1 iteração máxima não converge: warning e matriz ainda gravada."""
        d = self.dialog
        published = self._gravity_setup()
        d.taGravityFeedback.setChecked(True)
        d.taGravityMaxIter.setValue(1)
        self._run_gravity()
        self.assertEqual(d.last_message[0], 'warning', d.last_message)
        self.assertIn('feedback did not converge', d.last_message[1])
        self.assertEqual(len(published), 1)

    def test_gravity_output_comes_back_in_input_unit_with_factor(self):
        """veh/dia com K=0.1: aloca demanda × K, mas grava na unidade da entrada."""
        real_assign = assignment.assign

        d = self.dialog
        published = self._gravity_setup()
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taPeakFactorK.setValue(0.1)
        d.taGravityFeedback.setChecked(True)
        total_in = sum(self.GRAVITY_DEMAND.values())

        totais = []

        def _spy(graph, arcs, od_pairs, **kwargs):
            od_pairs = list(od_pairs)
            totais.append(sum(t for _o, _d, t in od_pairs))
            return real_assign(graph, arcs, od_pairs, **kwargs)

        with patch('desire_lines.traffic_panel.assignment.assign', side_effect=_spy):
            self._run_gravity()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        # Toda alocação (observada e do laço) recebe demanda × K.
        self.assertGreaterEqual(len(totais), 2)
        for total in totais:
            self.assertAlmostEqual(total, 0.1 * total_in, places=3)
        out = self._layer_matrix(published[0][1])
        self.assertAlmostEqual(sum(out.values()), total_in, places=2)
        self.assertIn('veh/day', d.last_message[1])
        self.assertIn('same unit', d.last_message[1])

    def test_gravity_calibration_error_is_critical(self):
        """ValueError da calibração (tempo médio fora de alcance) cai como critical."""
        d = self.dialog
        published = self._gravity_setup()
        with patch('desire_lines.traffic_panel.demand.calibrar',
                   side_effect=ValueError('fora do alcance')):
            self._run_gravity()
        self.assertEqual(d.last_message[0], 'critical')
        self.assertIn('fora do alcance', d.last_message[1])
        self.assertEqual(published, [])

    # --- SUE (logit, Dial) (issue #9, passo 5) ------------------------------

    def test_sue_method_and_theta_field_enabling(self):
        """SUE (logit, Dial) entra no combo com θ (1/min) habilitado só nele e sem colisão no grid."""
        d = self.dialog
        self.assertEqual(d.TRAFFIC_METHODS[5], 'sue')
        self.assertEqual(d.taMethod.itemText(5), 'SUE (logit, Dial)')
        self.assertEqual(d.taLabelTheta.text(), 'θ (1/min)')
        self.assertAlmostEqual(d.taTheta.value(), 1.0)
        self.assertGreater(d.taTheta.minimum(), 0.0)

        # Sem colisão de linha no taAssignGrid entre θ, cenário, unidade e skim
        grid = d.taAssignGrid
        rows = [
            grid.getItemPosition(grid.indexOf(w))[0]
            for w in (
                d.taMaxIter, d.taTheta, d.taScenarioName,
                d.taMatrixUnit, d.taPeriodHours, d.taTwoWayCheck, d.taSkimCheck,
            )
        ]
        self.assertEqual(len(rows), len(set(rows)))

        # θ habilitado somente quando SUE está selecionado
        for idx, mid in enumerate(d.TRAFFIC_METHODS):
            d.taMethod.setCurrentIndex(idx)
            self.assertEqual(d._traffic_method(), mid)
            expected = (mid == 'sue')
            self.assertEqual(d.taTheta.isEnabled(), expected, mid)
            self.assertEqual(d.taLabelTheta.isEnabled(), expected, mid)
            if mid == 'sue':
                self.assertTrue(d.taMaxIter.isEnabled())
                self.assertTrue(d.taGapTol.isEnabled())

    def test_sue_assignment_passes_theta_and_writes_resumo(self):
        """Rodada SUE passa taTheta ao assign e grava theta em <tabela>_resumo (e BFW não grava)."""
        from desire_lines.traffic import outputs

        d = self.dialog
        published = self._gravity_setup()
        d.taMethod.setCurrentIndex(5)  # SUE (logit, Dial)
        d.taTheta.setValue(0.75)
        d.taMaxIter.setValue(10)
        d.taGapTol.setValue(0.01)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file') as mock_write:
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertIn('SUE done:', d.last_message[1])
        self.assertIn('θ = 0.75 1/min', d.last_message[1])
        self.assertEqual([t for t, _l in published], ['alocacao_sue'])
        mock_write.assert_called_once()
        summary_layer = mock_write.call_args[0][0]
        self.assertEqual(mock_write.call_args[0][2], 'alocacao_sue_resumo')
        meta = outputs.ler_resumo(summary_layer)
        self.assertEqual(meta['metodo'], 'sue')
        self.assertAlmostEqual(meta['theta'], 0.75)

        # Contraste: método determinístico não grava theta no resumo
        d.taMethod.setCurrentIndex(0)  # AoN
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file') as mock_write_aon:
            d.run_assignment()
        meta_aon = outputs.ler_resumo(mock_write_aon.call_args[0][0])
        self.assertNotIn('theta', meta_aon)

    def test_sue_blocked_with_demand_classes(self):
        """SUE com classes de demanda é bloqueado com aviso claro e sem executar alocação."""
        d = self.dialog
        self._multiclass_setup()
        d.taClassPnt.click()
        d.taMethod.setCurrentIndex(5)  # SUE
        d._write_layer_to_gpkg = MagicMock()
        with patch('desire_lines.traffic_panel.multiclass.assign_multiclasse') as mock_mc, \
             patch('desire_lines.traffic_panel.assignment.assign') as mock_asg:
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('SUE', d.last_message[1])
        self.assertIn('single demand class', d.last_message[1])
        mock_mc.assert_not_called()
        mock_asg.assert_not_called()
        d._write_layer_to_gpkg.assert_not_called()

    def test_sue_blocked_in_odme(self):
        """ODME com SUE é bloqueado (classe única e multiclasse) com aviso claro."""
        d = self.dialog
        d.taMethod.setCurrentIndex(5)  # SUE
        with patch('desire_lines.traffic_panel.odme.estimar_matriz') as mock_odme, \
             patch('desire_lines.traffic_panel.odme.estimar_matriz_multiclasse') as mock_odme_mc:
            d.run_odme()
            self.assertEqual(d.last_message[0], 'warning')
            self.assertIn('ODME', d.last_message[1])
            self.assertIn('SUE', d.last_message[1])

            d.taClassAdd.click()
            d.run_odme()
            self.assertEqual(d.last_message[0], 'warning')
            self.assertIn('ODME', d.last_message[1])
            self.assertIn('SUE', d.last_message[1])

        mock_odme.assert_not_called()
        mock_odme_mc.assert_not_called()

    def test_sue_blocked_in_select_link(self):
        """Select link com SUE é bloqueado com aviso claro e sem executar alocação."""
        d = self.dialog
        d.taMethod.setCurrentIndex(5)  # SUE
        with patch('desire_lines.traffic_panel.selectlink.analisar') as mock_sl, \
             patch('desire_lines.traffic_panel.assignment.assign') as mock_asg:
            d.run_select_link()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('Select-link', d.last_message[1])
        self.assertIn('SUE', d.last_message[1])
        mock_sl.assert_not_called()
        mock_asg.assert_not_called()

    def test_intersection_control_reprojects_geographic_layer_to_metric_work_crs(self):
        """Camada de controle em CRS geográfico é reprojetada ao CRS métrico de trabalho antes de expandir."""
        from qgis.core import (
            QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer,
        )
        from desire_lines.traffic import network

        road = QgsVectorLayer(
            'LineString?crs=EPSG:4326&field=link_id:string', 'malha_geo', 'memory')
        r1 = QgsFeature(road.fields())
        r1.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(-46.650, -23.550), QgsPointXY(-46.640, -23.550),
        ]))
        r1.setAttribute('link_id', 'A')
        r2 = QgsFeature(road.fields())
        r2.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(-46.640, -23.550), QgsPointXY(-46.630, -23.550),
        ]))
        r2.setAttribute('link_id', 'B')
        road.dataProvider().addFeatures([r1, r2])
        road.updateExtents()

        ctrl = QgsVectorLayer(
            'Point?crs=EPSG:4326&field=controle:string', 'ctrl_geo', 'memory')
        cf = QgsFeature(ctrl.fields())
        cf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(-46.640, -23.550)))
        cf.setAttribute('controle', 'pare')
        ctrl.dataProvider().addFeatures([cf])
        ctrl.updateExtents()

        d = self.dialog
        g, arcs, zone_node, _unc = d.build_traffic_network(
            road_layer=road,
            centroids=[(-46.650, -23.550), (-46.630, -23.550)],
            zone_keys=[1, 2],
            id_field='link_id',
            centroids_crs=road.crs(),
            controles_layer=ctrl,
        )
        self.assertIsNotNone(g)
        self.assertEqual(d.traffic_movimentos_avisos, [])
        self.assertTrue(d._has_expanded_intersections)
        movs = [a for a in arcs if a.scope == network.MOVIMENTO_SCOPE]
        self.assertGreater(len(movs), 0)
        self.assertEqual(len(zone_node), 2)

    # --- Aviso no log ao cair no motor AoN em Python puro (heapq) -----------

    def test_avisa_motor_aon_loga_warning_no_fallback(self):
        """Com AON_MOTOR='scipy' e SciPy indisponível, _avisa_motor_aon loga Warning com dica Flatpak."""
        from qgis.core import Qgis
        from desire_lines.traffic import aon_csgraph

        with patch.object(assignment, 'AON_MOTOR', 'scipy'), \
             patch.object(aon_csgraph, 'DISPONIVEL', False), \
             patch('desire_lines.traffic_panel.QgsMessageLog.logMessage') as mock_log:
            self.dialog._avisa_motor_aon()

        mock_log.assert_called_once()
        msg, tag, level = mock_log.call_args.args
        self.assertEqual(tag, 'Desire Lines')
        self.assertEqual(level, Qgis.MessageLevel.Warning)
        self.assertIn('flatpak run --command=python3 org.qgis.qgis -m pip install', msg)
        self.assertIn('--user scipy', msg)
        self.assertIn('OSGeo4W', msg)
        self.assertIn('python3-scipy', msg)

    def test_avisa_motor_aon_silencioso_com_scipy_ou_motor_python(self):
        """Com SciPy disponível ou com AON_MOTOR='python', _avisa_motor_aon não loga."""
        from desire_lines.traffic import aon_csgraph

        for motor, disponivel in (('scipy', True), ('python', False), ('python', True)):
            with self.subTest(motor=motor, disponivel=disponivel):
                with patch.object(assignment, 'AON_MOTOR', motor), \
                     patch.object(aon_csgraph, 'DISPONIVEL', disponivel), \
                     patch('desire_lines.traffic_panel.QgsMessageLog.logMessage') as mock_log:
                    self.dialog._avisa_motor_aon()
                mock_log.assert_not_called()

    def test_avisa_motor_aon_chamado_nos_quatro_runners(self):
        """run_assignment, run_select_link, run_gravity_model e run_odme chamam _avisa_motor_aon."""
        d = self.dialog
        mock_iface = MagicMock()
        for runner_name in (
            'run_assignment',
            'run_select_link',
            'run_gravity_model',
            'run_odme',
        ):
            with self.subTest(runner=runner_name):
                with patch('desire_lines.traffic_panel.iface', mock_iface), \
                     patch('desire_lines.ui_common.iface', mock_iface), \
                     patch.object(d, '_input_conversion', return_value=(False, None)), \
                     patch.object(d, '_avisa_motor_aon') as mock_avisa:
                    getattr(d, runner_name)()
                mock_avisa.assert_called_once_with()

    def test_avisa_motor_aon_traducao_pt_br(self):
        """Mensagem de fallback de _avisa_motor_aon sai traduzida em PT-BR com DesireLines_pt.qm."""
        from qgis.PyQt.QtCore import QCoreApplication, QTranslator
        from desire_lines.traffic import aon_csgraph

        qm_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm',
        )
        translator = QTranslator()
        self.assertTrue(translator.load(qm_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        with patch.object(assignment, 'AON_MOTOR', 'scipy'), \
             patch.object(aon_csgraph, 'DISPONIVEL', False), \
             patch('desire_lines.traffic_panel.QgsMessageLog.logMessage') as mock_log:
            self.dialog._avisa_motor_aon()

        mock_log.assert_called_once()
        msg = mock_log.call_args.args[0]
        self.assertIn('não está disponível', msg)
        self.assertIn('flatpak run --command=python3 org.qgis.qgis -m pip install', msg)

    # --- Progresso e cancelamento nas ações iterativas (D2, D5) --------------

    def test_progresso_cancelado_run_assignment_emite_info_sem_publicar(self):
        """Cancelado durante run_assignment emite info, remove o widget e não cria camada nova."""
        from qgis.core import QgsProject
        from desire_lines.traffic import progresso

        d = self.dialog
        published = self._gravity_setup()
        d.taMethod.setCurrentIndex(1)  # MSA
        project = QgsProject.instance()
        layers_before = set(project.mapLayers().keys())

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch.object(
                 progresso.Progresso,
                 '__call__',
                 side_effect=progresso.Cancelado('cancel'),
             ):
            d.run_assignment()

        self.assertEqual(d.last_message, ('info', 'Cancelled by the user.'))
        self.assertEqual(published, [])
        self.assertEqual(set(project.mapLayers().keys()), layers_before)
        mock_iface.messageBar().popWidget.assert_called_once()

    def test_progresso_cancelado_run_odme_emite_info_sem_publicar(self):
        """Cancelado durante run_odme (alocação inicial ou laço ODME) emite info e não cria camada nova."""
        from qgis.core import QgsProject
        from desire_lines.traffic import progresso

        d = self.dialog
        published = self._gravity_setup()
        posts = self._create_posts_layer(
            [('P1', (700050.0, 4830000.0), 200.0)],
            crs_auth='EPSG:32614',
        )
        project = QgsProject.instance()
        project.addMapLayer(posts)
        self.addCleanup(lambda: project.removeMapLayers([posts.id()]))

        d.taMethod.setCurrentIndex(1)  # MSA
        d.taCountsCombo.setLayer(posts)
        d.taCountField.setField('contagem')
        d.taPostIdField.setField('posto_id')
        d.taCalibFactor.setValue(1.0)
        d.taOdmeOuterIter.setValue(3)
        d.taOdmeInnerIter.setValue(5)
        layers_before = set(project.mapLayers().keys())

        # Caso 1: cancela na alocação inicial (Progresso.__call__)
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch.object(
                 progresso.Progresso,
                 '__call__',
                 side_effect=progresso.Cancelado('cancel'),
             ):
            d.run_odme()

        self.assertEqual(d.last_message, ('info', 'Cancelled by the user.'))
        self.assertEqual(published, [])
        self.assertEqual(set(project.mapLayers().keys()), layers_before)
        mock_iface.messageBar().popWidget.assert_called_once()

        # Caso 2: passa pela alocação inicial e cancela no laço ODME
        etapas_vistas = []
        orig_iniciar = d._iniciar_progresso

        def _iniciar_espia(etapa):
            prog = orig_iniciar(etapa)
            orig_etapa = prog.etapa

            def _etapa_espia(nome, pct=None):
                etapas_vistas.append(nome)
                return orig_etapa(nome, pct=pct)

            prog.etapa = _etapa_espia
            return prog

        orig_emitir = progresso.Progresso._emitir

        def _cancelar_no_odme(self_prog, pct, texto, dt):
            if len(etapas_vistas) >= 2 and self_prog._etapa == 'ODME':
                raise progresso.Cancelado('cancel odme')
            return orig_emitir(self_prog, pct, texto, dt)

        mock_iface_2 = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface_2), \
             patch('desire_lines.ui_common.iface', mock_iface_2), \
             patch.object(d, '_iniciar_progresso', side_effect=_iniciar_espia), \
             patch.object(progresso.Progresso, '_emitir', _cancelar_no_odme):
            d.run_odme()

        self.assertEqual(d.last_message, ('info', 'Cancelled by the user.'))
        self.assertEqual(published, [])
        self.assertEqual(set(project.mapLayers().keys()), layers_before)
        self.assertEqual(etapas_vistas, ['ODME · initial assignment', 'ODME'])
        mock_iface_2.messageBar().popWidget.assert_called_once()

    def test_progresso_cancelado_select_link_e_gravity_sem_publicar(self):
        """Cancelado em run_select_link e run_gravity_model emite info e não publica camadas."""
        from qgis.core import QgsProject
        from desire_lines.traffic import progresso

        # Select link
        _tbl, assign_layer, _zn = self._setup_select_link(method_index=1)
        fids = [f.id() for f in assign_layer.getFeatures()]
        assign_layer.selectByIds([fids[0]])
        project = QgsProject.instance()
        layers_before = set(project.mapLayers().keys())
        published_sl = []
        self.dialog._write_layer_to_gpkg = MagicMock(
            side_effect=lambda lyr, tbl: published_sl.append((tbl, lyr)) or lyr
        )

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch.object(
                 progresso.Progresso,
                 '__call__',
                 side_effect=progresso.Cancelado('cancel sl'),
             ):
            self.dialog.run_select_link()

        self.assertEqual(self.dialog.last_message, ('info', 'Cancelled by the user.'))
        self.assertEqual(published_sl, [])
        self.assertEqual(set(project.mapLayers().keys()), layers_before)
        mock_iface.messageBar().popWidget.assert_called_once()

        # Gravity model
        published_grav = self._gravity_setup()
        self.dialog.taMethod.setCurrentIndex(1)  # MSA
        layers_before_g = set(project.mapLayers().keys())
        mock_iface_g = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface_g), \
             patch('desire_lines.ui_common.iface', mock_iface_g), \
             patch.object(
                 progresso.Progresso,
                 '__call__',
                 side_effect=progresso.Cancelado('cancel grav'),
             ):
            self.dialog.run_gravity_model()

        self.assertEqual(self.dialog.last_message, ('info', 'Cancelled by the user.'))
        self.assertEqual(published_grav, [])
        self.assertEqual(set(project.mapLayers().keys()), layers_before_g)
        mock_iface_g.messageBar().popWidget.assert_called_once()


class UrbanPanelTest(_PanelTestBase):
    """Urban panel (UrbanPanel): the urban-only controls and their behaviour (#31)."""

    PANEL_CLS = UrbanPanel
    PREF = 'urb_'

    def test_params_rows_cover_the_catalogue(self):
        """Every D7 parameter gets a global editor, a fix checkbox and a field-override combo (D5)."""
        widgets = self.dialog._traffic_param_widgets
        self.assertEqual(set(widgets), set(traffic_params.PARAMS))
        for key, triple in widgets.items():
            self.assertEqual(len(triple), 3)

    def test_params_split_between_capacity_and_assignment_tabs(self):
        """Parameters split cleanly between taParamsGroup and taAssignParamsGroup with FFS mirrored (D1–D3)."""
        assign_keys = set(self.dialog.ASSIGNMENT_PARAM_KEYS)
        shared_keys = set(self.dialog.SHARED_PARAM_KEYS)
        self.assertIn('vel_livre', shared_keys)
        self.assertIn('mao_unica', assign_keys)

        for key in traffic_params.PARAMS:
            editor, _fix, _fld = self.dialog._traffic_param_widgets[key]
            if key not in assign_keys or key in shared_keys:
                self.assertTrue(self.dialog.taParamsGroup.isAncestorOf(editor), key)
                self.assertFalse(self.dialog.taAssignParamsGroup.isAncestorOf(editor), key)
            else:
                self.assertTrue(self.dialog.taAssignParamsGroup.isAncestorOf(editor), key)
                self.assertFalse(self.dialog.taParamsGroup.isAncestorOf(editor), key)

        self.assertIn('vel_livre', self.dialog._traffic_param_mirrors)
        mirror_ed, mirror_fix, mirror_fld = self.dialog._traffic_param_mirrors['vel_livre']
        for widget in (mirror_ed, mirror_fix, mirror_fld):
            self.assertTrue(self.dialog.taAssignParamsGroup.isAncestorOf(widget))
            self.assertFalse(self.dialog.taParamsGroup.isAncestorOf(widget))

        mao_ed, mao_fix, mao_fld = self.dialog._traffic_param_widgets['mao_unica']
        cap_page = self.dialog.taTabs.widget(1)
        for widget in (mao_ed, mao_fix, mao_fld):
            self.assertFalse(cap_page.isAncestorOf(widget))

        # Check row counts (1 header + parameter rows) in catalogue order
        cap_keys = [
            k for k in traffic_params.PARAMS
            if k not in assign_keys or k in shared_keys
        ]
        assign_ordered = [k for k in traffic_params.PARAMS if k in assign_keys]
        self.assertEqual(self.dialog.taParamsGrid.rowCount(), len(cap_keys) + 1)
        self.assertEqual(self.dialog.taAssignParamsGrid.rowCount(), len(assign_ordered) + 1)

        # Shared FFS tooltip present on both tabs
        expected_tip = self.dialog.tr(
            'Shared with the Capacity/Assignment tab: it feeds both the HCM '
            'base capacity and the free-flow time.'
        )
        ffs_cap_row = cap_keys.index('vel_livre') + 1
        ffs_asg_row = assign_ordered.index('vel_livre') + 1
        self.assertEqual(
            self.dialog.taParamsGrid.itemAtPosition(ffs_cap_row, 0).widget().toolTip(),
            expected_tip,
        )
        self.assertEqual(
            self.dialog.taAssignParamsGrid.itemAtPosition(ffs_asg_row, 0).widget().toolTip(),
            expected_tip,
        )

    @patch('desire_lines.traffic_panel.gisbr_bridge.fontes_rodoviarias')
    def test_osm_mode_disables_sources_and_gates_download_on_osm_disponivel(
            self, mock_fontes):
        """With 'osm', taSources is disabled and download requires gisbr_bridge.osm_disponivel()."""
        from qgis.core import QgsProject
        mock_fontes.return_value = [{'id': 'dnit_snv', 'nome': 'Malha DNIT'}]
        with patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic.gisbr_bridge.osm_disponivel',
                   return_value=False):
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taUf.setText('MG')
            # The urban panel is fixed on the OSM network (no 'oficial' switch):
            # sources are off and the download depends on osm_disponivel() == False.
            self.assertEqual(self.dialog._malha_tipo(), 'osm')
            self.dialog._update_traffic_tab_state()
            self.assertFalse(self.dialog.taSources.isEnabled())
            self.assertFalse(self.dialog.taLabelSources.isEnabled())
            self.assertFalse(self.dialog.taDownloadNetwork.isEnabled())
            self.assertIn('OSM', self.dialog.taGisbrWarning.text())

        # With osm_disponivel() == True, download works even with no checked sources
        with patch('desire_lines.traffic.gisbr_bridge.is_available',
                   return_value=True), \
             patch('desire_lines.traffic.gisbr_bridge.osm_disponivel',
                   return_value=True):
            self.dialog.taSources.clear()
            self.dialog._update_traffic_tab_state()
            self.assertFalse(self.dialog.taSources.isEnabled())
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())

            # Regional recorte without selection disables download
            self.dialog.taRecorte.clear()
            self.dialog.taRecorteTipo.setCurrentIndex(
                self.dialog.taRecorteTipo.findData('rm'))
            self.dialog._update_traffic_tab_state()
            self.assertFalse(self.dialog.taDownloadNetwork.isEnabled())
            self.dialog.taRecorte.addItem('Grande BH', '04501')
            self.dialog.taRecorte.setCurrentIndex(0)
            self.dialog._update_traffic_tab_state()
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())

            # Centroid mode without UF: disabled until a centroids layer is chosen
            self.dialog.taRecorteTipo.setCurrentIndex(
                self.dialog.taRecorteTipo.findData('centroides'))
            self.dialog.taUf.setText('')
            self.dialog.taCentroidsCombo.setLayer(None)
            self.dialog._update_traffic_tab_state()
            self.assertFalse(self.dialog.taDownloadNetwork.isEnabled())

            cent = self._point_layer('EPSG:31983', [(1, 0.0, 0.0), (2, 100.0, 100.0)])
            QgsProject.instance().addMapLayers([cent])
            self.addCleanup(lambda: QgsProject.instance().removeMapLayers([cent.id()]))
            self.dialog.taCentroidsCombo.setLayer(cent)
            self.dialog._update_traffic_tab_state()
            self.assertTrue(self.dialog.taDownloadNetwork.isEnabled())

    @patch('desire_lines.traffic_panel.gisbr_bridge.limite_recorte')
    @patch('desire_lines.traffic_panel.gisbr_bridge.limite_uf')
    def test_run_download_osm_mode_table_names_for_uf_recorte_and_centroids(
            self, mock_limite_uf, mock_limite_recorte):
        """OSM run_download sets tipo_malha='osm' and table malha_osm_<uf ou recorte>."""
        from qgis.core import QgsGeometry, QgsProject
        pol_uf = QgsGeometry.fromWkt('POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))')
        pol_rm = QgsGeometry.fromWkt('POLYGON((0 0, 0.5 0, 0.5 0.5, 0 0.5, 0 0))')
        mock_limite_uf.return_value = pol_uf
        mock_limite_recorte.return_value = pol_rm

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic.gisbr_bridge.is_available', return_value=True), \
             patch('desire_lines.traffic.gisbr_bridge.osm_disponivel', return_value=True), \
             patch('desire_lines.traffic_panel.QgsApplication') as mock_app:
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taMalhaTipo.setCurrentIndex(
                self.dialog.taMalhaTipo.findData('osm'))
            self.dialog.taUf.setText('MG')

            # 1) Whole state (uf) -> malha_osm_mg
            self.dialog.taRecorteTipo.setCurrentIndex(
                self.dialog.taRecorteTipo.findData('uf'))
            self.dialog.run_download()
            task_uf = mock_app.taskManager.return_value.addTask.call_args[0][0]
            self.assertEqual(task_uf.tipo_malha, 'osm')
            self.assertEqual(task_uf.tabela, 'urb_malha_osm_mg')
            self.assertIs(task_uf.limite, pol_uf)
            self.assertEqual(task_uf.ids_fontes, [])

            # 2) Regional recorte (rm) -> malha_osm_rm_04501
            self.dialog._download_task = None
            self.dialog.taRecorteTipo.setCurrentIndex(
                self.dialog.taRecorteTipo.findData('rm'))
            self.dialog.taRecorte.clear()
            self.dialog.taRecorte.addItem('Grande BH', '04501')
            self.dialog.taRecorte.setCurrentIndex(0)
            self.dialog.run_download()
            task_rm = mock_app.taskManager.return_value.addTask.call_args[0][0]
            self.assertEqual(task_rm.tipo_malha, 'osm')
            self.assertEqual(task_rm.tabela, 'urb_malha_osm_rm_04501')
            self.assertIs(task_rm.limite, pol_rm)

            # 3) Centroids without UF -> malha_osm_centroides
            self.dialog._download_task = None
            cent = self._point_layer('EPSG:31983', [(1, 0.0, 0.0), (2, 100.0, 100.0)])
            QgsProject.instance().addMapLayers([cent])
            self.addCleanup(lambda: QgsProject.instance().removeMapLayers([cent.id()]))
            self.dialog.taCentroidsCombo.setLayer(cent)
            self.dialog.taZoneIdField.setField('id')
            self.dialog.taRecorteTipo.setCurrentIndex(
                self.dialog.taRecorteTipo.findData('centroides'))
            self.dialog.taUf.setText('')
            self.dialog.run_download()
            task_cent = mock_app.taskManager.return_value.addTask.call_args[0][0]
            self.assertEqual(task_cent.tipo_malha, 'osm')
            self.assertEqual(task_cent.tabela, 'urb_malha_osm_centroides')
            self.assertIsNone(task_cent.limite)
            self.assertIsNotNone(task_cent.bbox)

    @patch('desire_lines.traffic_panel.gisbr_bridge.limite_uf')
    def test_run_download_osm_end_to_end_and_error(self, mock_limite_uf):
        """OSM run_download -> task.run -> concluida loads malha_osm_mg and reports consolidation/attrs."""
        import os
        import tempfile
        from qgis.core import QgsGeometry, QgsProject, QgsVectorLayer
        from desire_lines.traffic import malha_osm
        from desire_lines.traffic.outputs import _create_field

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        out_path = os.path.join(tmp.name, 'out.gpkg')
        self.dialog.taOutputFile.setFilePath(out_path)
        mock_limite_uf.return_value = QgsGeometry.fromWkt(
            'POLYGON((-44 -20, -43.9 -20, -43.9 -19.9, -44 -19.9, -44 -20))')

        layer = self._line_layer('EPSG:31983', self.GEO_LINES)
        _tipo_qgis = {'Integer': 'int', 'Integer64': 'int64', 'Real': 'double'}
        layer.dataProvider().addAttributes([
            _create_field(n, _tipo_qgis.get(t, 'string'))
            for n, t in malha_osm.ESQUEMA_OSM.items()
        ])
        layer.updateFields()

        loaded = []

        def _add_vector_layer(uri, name, provider):
            lyr = QgsVectorLayer(uri, name, provider)
            QgsProject.instance().addMapLayers([lyr])
            self.addCleanup(
                lambda: QgsProject.instance().removeMapLayers([lyr.id()]))
            loaded.append(lyr)
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add_vector_layer
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic.gisbr_bridge.is_available', return_value=True), \
             patch('desire_lines.traffic.gisbr_bridge.osm_disponivel', return_value=True), \
             patch('desire_lines.traffic_panel.QgsApplication') as mock_app:
            self.dialog.taNetFromGisbr.setChecked(True)
            self.dialog.taMalhaTipo.setCurrentIndex(
                self.dialog.taMalhaTipo.findData('osm'))
            self.dialog.taUf.setText('MG')
            self.dialog.taRecorteTipo.setCurrentIndex(
                self.dialog.taRecorteTipo.findData('uf'))
            self.dialog.run_download()
            task = mock_app.taskManager.return_value.addTask.call_args[0][0]

            with patch('desire_lines.traffic.malha_osm.baixar_malha_osm',
                       return_value=(layer, dict(self.RELATORIO_OSM))) as mock_osm:
                ok = task.run()
                task.finished(ok)

        self.assertTrue(ok)
        mock_osm.assert_called_once()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(task.uri, out_path + '|layername=urb_malha_osm_mg')
        self.assertIs(self.dialog.taNetworkCombo.currentLayer(), loaded[0])
        self.assertTrue(self.dialog.taNetFromLayer.isChecked())
        self.assertIsNone(self.dialog._download_task)
        level, msg = self.dialog.last_message
        self.assertEqual(level, 'warning')
        self.assertIn('urb_malha_osm_mg', msg)
        self.assertIn('120 → 95', msg)
        self.assertIn('180 → 160', msg)
        self.assertIn('14 without lanes', msg)
        self.assertIn('22 without maxspeed', msg)

        # Failure in OSM task becomes a critical message with error text
        self.dialog._download_task = object()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            self.dialog._on_download_concluido(self._done_task(
                erro='OSM/Overpass: 429',
                tabela='urb_malha_osm_mg',
                tipo_malha='osm',
            ))
        self.assertEqual(self.dialog.last_message[0], 'critical')
        self.assertIn('OSM/Overpass: 429', self.dialog.last_message[1])

    # --- D6 (decisão 6): connectors per zone and forbidden classes ----------

    def test_d6_conector_widgets_in_assignment_tab_with_defaults(self):
        """taConectoresPorZona (padrão 1) e taClassesProibidasConector (vazio) na aba Alocação."""
        tabs = self.dialog.taTabs
        assignment_page = tabs.widget(2)
        for widget in (self.dialog.taConectoresPorZona,
                       self.dialog.taClassesProibidasConector):
            self.assertTrue(assignment_page.isAncestorOf(widget))
            self.assertTrue(self.dialog.taAssignGroup.isAncestorOf(widget))
            for idx in (0, 1, 3):
                self.assertFalse(tabs.widget(idx).isAncestorOf(widget))
        self.assertEqual(self.dialog.taConectoresPorZona.value(), 1)
        self.assertEqual(self.dialog.taConectoresPorZona.minimum(), 1)
        self.assertEqual(self.dialog.taClassesProibidasConector.text(), '')

    def test_d6_classes_proibidas_parsing_do_campo(self):
        """_conector_classes_proibidas separa por vírgula, ponto e vírgula ou espaço."""
        d = self.dialog
        self.assertEqual(d._conector_classes_proibidas(), ())
        d.taClassesProibidasConector.setText('motorway, motorway_link')
        self.assertEqual(
            d._conector_classes_proibidas(), ('motorway', 'motorway_link'))
        d.taClassesProibidasConector.setText(' motorway;trunk\tprimary ')
        self.assertEqual(
            d._conector_classes_proibidas(), ('motorway', 'trunk', 'primary'))

    def test_d6_run_odme_bloqueada_com_k_maior_que_um(self):
        """run_odme com Conectores por zona > 1 só avisa e não prepara a rede."""
        d = self.dialog
        d.taConectoresPorZona.setValue(2)
        d._prepare_assignment = MagicMock()
        d.run_odme()
        d._prepare_assignment.assert_not_called()
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('multiple connectors per zone', d.last_message[1])

    def test_contracao_default_ligada_e_na_aba_alocacao(self):
        self.assertTrue(self.dialog.taAssignGroup.isAncestorOf(self.dialog.taContractCheck))
        self.assertTrue(self.dialog.taContractCheck.isChecked())
        self.assertIn('SUE', self.dialog.taContractCheck.toolTip())

    def test_contracao_saida_identica_aon_e_bfw_e_resumo_antes_depois(self):
        for idx, metodo in ((0, 'aon'), (4, 'bfw')):
            with self.subTest(metodo=metodo):
                self.dialog.last_message = None
                lay_off, res_off, msg_off = self._run_assignment_contracao(False, idx)
                lay_on, res_on, msg_on = self._run_assignment_contracao(True, idx)
                self._assert_saidas_iguais(
                    self._saida_por_arco(lay_off), self._saida_por_arco(lay_on))
                self.assertEqual(res_off['arcos_antes'], res_off['arcos_depois'])
                self.assertEqual(res_on['arcos_antes'], res_off['arcos_antes'])
                self.assertLess(res_on['arcos_depois'], res_on['arcos_antes'])
                self.assertNotIn('contraction:', msg_off)
                self.assertIn('contraction: {:d} → {:d} arcs'.format(
                    int(res_on['arcos_antes']), int(res_on['arcos_depois'])), msg_on)

    def test_contracao_multiclasse_saida_identica(self):
        lay_off, res_off, _m = self._run_assignment_contracao(False, 4, multiclass=True)
        lay_on, res_on, _m = self._run_assignment_contracao(True, 4, multiclass=True)
        self._assert_saidas_iguais(
            self._saida_por_arco(lay_off), self._saida_por_arco(lay_on))
        self.assertLess(res_on['arcos_depois'], res_on['arcos_antes'])
        self.assertEqual(res_off['arcos_antes'], res_off['arcos_depois'])

    def test_contracao_sue_nao_contrai(self):
        lay_off, _r, _m = self._run_assignment_contracao(False, 5)
        lay_on, res_on, _m = self._run_assignment_contracao(True, 5)
        self.assertEqual(res_on['arcos_antes'], res_on['arcos_depois'])
        self._assert_saidas_iguais(
            self._saida_por_arco(lay_off), self._saida_por_arco(lay_on))

    def test_gmns_botoes_nos_grupos_certos(self):
        d = self.dialog
        self.assertTrue(d.taNetworkGroup.isAncestorOf(d.taImportGmns))
        self.assertTrue(d.taAssignGroup.isAncestorOf(d.taExportGmnsCheck))
        self.assertFalse(d.taExportGmnsCheck.isChecked())

    def test_importar_gmns_fixture_osm2gmns_cria_e_seleciona_a_rede(self):
        from desire_lines.traffic import gmns
        d = self.dialog
        published = self._mock_write_publicando()
        d.taNetFromGisbr.setChecked(True)
        d.import_gmns(self.GMNS_FIXTURE)
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(list(published), ['urb_malha_gmns_gmns_osm2gmns'])
        layer = published['urb_malha_gmns_gmns_osm2gmns']
        _f, _r, rel = gmns.ler_gmns(self.GMNS_FIXTURE)
        self.assertEqual(layer.featureCount(), rel['links_importados'])
        self.assertGreater(layer.featureCount(), 100)
        self.assertFalse(layer.crs().isGeographic())          # métrico (UTM 23S)
        self.assertEqual(layer.crs().authid(), 'EPSG:32723')
        self.assertEqual(layer.customProperty('desire_lines/origem'), 'gmns')
        self.assertIs(d.taNetworkCombo.currentLayer(), layer)
        self.assertTrue(d.taNetFromLayer.isChecked())
        self.assertEqual(d.taIdField.currentField(), 'link_id')
        self.assertIsNone(d.taTurnsCombo.currentLayer())      # sem movement.csv
        ext = layer.extent()                                   # metros, não graus
        self.assertGreater(ext.xMinimum(), 1000.0)
        msg = d.last_message[1]
        self.assertIn('{} node(s)'.format(rel['nos_lidos']), msg)
        self.assertIn('{} link(s)'.format(rel['links_importados']), msg)
        self.assertIn('0 by allowed_uses', msg)
        self.assertIn('EPSG:4326 to EPSG:32723', msg)

    def test_importar_gmns_grava_no_gpkg_de_verdade(self):
        """Sem mock da escrita: a tabela vai ao GPKG de saída e é recarregada pelo iface."""
        from qgis.core import QgsProject, QgsVectorLayer
        d = self.dialog
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        d.taOutputFile.setFilePath(os.path.join(tmpdir, 'saida.gpkg'))
        carregadas = []

        def _add(uri, nome, provedor):
            lyr = QgsVectorLayer(uri, nome, provedor)
            QgsProject.instance().addMapLayer(lyr)
            carregadas.append(lyr)
            return lyr

        mock_iface = MagicMock()
        mock_iface.addVectorLayer.side_effect = _add
        self.addCleanup(lambda: QgsProject.instance().removeMapLayers(
            [lyr.id() for lyr in carregadas]))
        pasta = os.path.join(tmpdir, 'Rede T')
        os.makedirs(pasta)
        self._escreve_gmns_sintetico(pasta)
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface):
            d.import_gmns(pasta)
        self.assertIn(d.last_message[0], ('success', 'warning'), d.last_message)
        self.assertTrue(os.path.isfile(os.path.join(tmpdir, 'saida.gpkg')))
        self.assertEqual(sorted(lyr.name() for lyr in carregadas),
                         ['urb_malha_gmns_rede_t', 'urb_regras_gmns_rede_t'])
        self.assertEqual(d.taNetworkCombo.currentLayer().name(), 'urb_malha_gmns_rede_t')
        self.assertEqual(d.taTurnsCombo.currentLayer().name(), 'urb_regras_gmns_rede_t')
        self.assertEqual(d.taNetworkCombo.currentLayer().featureCount(), 4)

    def test_importar_gmns_sintetico_cria_e_seleciona_a_camada_de_regras(self):
        d = self.dialog
        published = self._mock_write_publicando()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        self._escreve_gmns_sintetico(tmpdir)
        d.import_gmns(tmpdir)
        self.assertEqual(d.last_message[0], 'warning', d.last_message)  # há descartes
        nome_rede = [t for t in published if t.startswith('urb_malha_gmns')][0]
        nome_regras = [t for t in published if t.startswith('urb_regras_gmns')][0]
        rede, regras = published[nome_rede], published[nome_regras]
        self.assertEqual(rede.featureCount(), 4)               # link 5 (bike) fora
        self.assertIs(d.taNetworkCombo.currentLayer(), rede)
        self.assertIs(d.taTurnsCombo.currentLayer(), regras)
        self.assertFalse(regras.isSpatial())
        self.assertEqual([f.name() for f in regras.fields()],
                         ['de_link', 'para_link', 'proibido', 'penalidade_s'])
        # o leitor do próprio painel aceita a tabela
        lidas, avisos = d._read_turn_rules(regras)
        self.assertEqual(avisos, [])
        por_par = {(r['de_link'], r['para_link']): r for r in lidas}
        self.assertEqual(set(por_par), {(1, 2), (1, 3)})
        self.assertEqual(por_par[(1, 2)]['proibido'], 1)
        self.assertNotIn('penalidade_s', por_par[(1, 2)])
        self.assertEqual(por_par[(1, 3)]['proibido'], 0)
        self.assertAlmostEqual(por_par[(1, 3)]['penalidade_s'], 15.0)
        msg = d.last_message[1]
        self.assertIn('1 by allowed_uses', msg)
        self.assertIn('turn rules: 3 read, 1 discarded', msg)
        self.assertIn(nome_regras, msg)

    def test_importar_gmns_proveniencia_usuario_e_regras_valem_na_rede(self):
        """A rede importada sai com proveniência `usuario` e as regras viram movimentos."""
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform
        from qgis.core import QgsPointXY, QgsProject
        d = self.dialog
        published = self._mock_write_publicando()
        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, True)
        self._escreve_gmns_sintetico(tmpdir)
        d.import_gmns(tmpdir)
        rede = d.taNetworkCombo.currentLayer()
        xf = QgsCoordinateTransform(
            QgsCoordinateReferenceSystem('EPSG:4326'), rede.crs(), QgsProject.instance())
        cents = [(p.x(), p.y()) for p in (
            xf.transform(QgsPointXY(-43.949, -19.920)),
            xf.transform(QgsPointXY(-43.931, -19.920)))]
        g, arcs, zone_node, _unc = d.build_traffic_network(
            road_layer=rede, centroids=cents, zone_keys=[1, 2],
            id_field=d.taIdField.currentField(), max_dist_m=500.0,
            centroids_crs=rede.crs())
        self.assertIsNotNone(g)
        reais = [a for a in arcs if a.scope not in network.VIRTUAL_SCOPES]
        self.assertTrue(reais)
        for a in reais:
            self.assertEqual(a.sources['mao_unica'], 'usuario')
            self.assertEqual(a.sources['vel_livre'], 'usuario')
            self.assertEqual(a.sources['lanes'], 'usuario')
            self.assertEqual(a.sources['capacidade'], 'usuario')
        # a mesma camada fora do GMNS (sem a propriedade) não ganha `usuario` à força
        rede.setCustomProperty('desire_lines/origem', None)
        _g, arcs2, _z, _u = d.build_traffic_network(
            road_layer=rede, centroids=cents, zone_keys=[1, 2],
            id_field=d.taIdField.currentField(), max_dist_m=500.0,
            centroids_crs=rede.crs())
        self.assertTrue(any(
            a.sources.get('vel_livre') == 'oficial'
            for a in arcs2 if a.scope not in network.VIRTUAL_SCOPES))

    def test_importar_gmns_erros_sao_criticos_e_nao_publicam(self):
        d = self.dialog
        published = self._mock_write_publicando()
        vazio = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, vazio, True)
        d.import_gmns(vazio)
        self.assertEqual(d.last_message[0], 'critical')
        # coordenadas já métricas: não são graus
        metrico = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, metrico, True)
        with open(os.path.join(metrico, 'node.csv'), 'w') as fh:
            fh.write('node_id,x_coord,y_coord\n1,700000,4830000\n2,700100,4830000\n')
        with open(os.path.join(metrico, 'link.csv'), 'w') as fh:
            fh.write('link_id,from_node_id,to_node_id\n1,1,2\n')
        d.import_gmns(metrico)
        self.assertEqual(d.last_message[0], 'critical')
        self.assertIn('WGS84', d.last_message[1])
        self.assertEqual(published, {})

    def test_exportar_gmns_depois_da_alocacao_confere_com_a_camada_de_saida(self):
        import csv as _csv
        for idx, metodo in ((0, 'aon'), (4, 'bfw')):
            volumes = {}
            for contrair in (False, True):
                with self.subTest(metodo=metodo, contrair=contrair):
                    layer, res, msg = self._run_assignment_contracao(
                        contrair, idx, exportar_gmns=True)
                    pasta = os.path.join(
                        self._ultimo_tmpdir, 'out_gmns_urb_alocacao_{}'.format(metodo))
                    self.assertTrue(os.path.isfile(os.path.join(pasta, 'node.csv')))
                    self.assertIn(pasta, msg)
                    if contrair:
                        self.assertLess(res['arcos_depois'], res['arcos_antes'])
                    with open(os.path.join(pasta, 'link.csv'), newline='') as fh:
                        linhas = list(_csv.DictReader(fh))
                    feicoes = list(layer.getFeatures())
                    self.assertEqual(len(linhas), len(feicoes))
                    self.assertGreater(len(linhas), 0)
                    for lin, feat in zip(linhas, feicoes):
                        self.assertAlmostEqual(
                            float(lin['volume']), feat['volume'], delta=1e-9)
                        self.assertAlmostEqual(
                            float(lin['vc']), feat['vc'], delta=1e-9)
                        self.assertEqual(lin['escopo'], feat['escopo'])
                    self.assertGreater(sum(float(lin['volume']) for lin in linhas), 0.0)
                    # coordenadas de volta em graus
                    primeiro = lin['geometry'].split('(')[1].split(',')[0].split()
                    self.assertTrue(-180.0 <= float(primeiro[0]) <= 180.0)
                    self.assertTrue(-90.0 <= float(primeiro[1]) <= 90.0)
                    volumes[contrair] = [float(lin['volume']) for lin in linhas]
            for a, b in zip(volumes[False], volumes[True]):
                self.assertAlmostEqual(a, b, delta=1e-6 * max(1.0, abs(a)))

    def test_exportar_gmns_desligado_nao_grava_pasta(self):
        self._run_assignment_contracao(True, 0, exportar_gmns=False)
        self.assertFalse(any(
            n.startswith('out_gmns_') for n in os.listdir(self._ultimo_tmpdir)))

    def test_gravity_contracao_ligada_e_desligada_da_mesma_matriz(self):
        """Passo 12: a contração não muda ``matriz_od_gravidade`` (com e sem realimentação, AoN e BFW)."""
        for method_index in (0, 4):
            for feedback in (False, True):
                with self.subTest(metodo=method_index, feedback=feedback):
                    off = self._gravity_com_cadeias(False, feedback, method_index)
                    self.dialog.taContractCheck.setChecked(True)
                    on = self._gravity_com_cadeias(True, feedback, method_index)
                    self.assertEqual(set(on), set(off))
                    self.assertEqual(len(on), 6)
                    for par, valor in off.items():
                        self.assertAlmostEqual(on[par], valor, delta=1e-6)

    def test_intersections_and_turns_combos_setup_and_grid_layout(self):
        """Combos opcionais de interseções, conversões, OSM e atraso por fluxo na aba Alocação, sem colisão no grid."""
        from qgis.core import QgsMapLayerProxyModel, QgsProject, QgsVectorLayer
        from qgis.gui import QgsFileWidget

        d = self.dialog
        for widget in (
            d.taLabelIntersections, d.taIntersectionsCombo,
            d.taLabelTurns, d.taTurnsCombo,
            d.taLabelOsmRestrictions, d.taOsmRestrictionsFile,
            d.taIntersectionFlowDelayCheck,
        ):
            self.assertTrue(d.taAssignGroup.isAncestorOf(widget))

        self.assertIn('controle', d.taLabelIntersections.text())
        self.assertIn('de_link', d.taLabelTurns.text())
        self.assertIn('para_link', d.taLabelTurns.text())
        self.assertIn('penalidade_s', d.taLabelTurns.text())
        self.assertEqual(
            d.taLabelOsmRestrictions.text(),
            'OSM turn restrictions (.osm / Overpass .json)',
        )
        self.assertEqual(d.taOsmRestrictionsFile.filePath(), '')
        get_file_mode = (
            QgsFileWidget.StorageMode.GetFile
            if hasattr(QgsFileWidget, 'StorageMode')
            else QgsFileWidget.GetFile
        )
        self.assertEqual(d.taOsmRestrictionsFile.storageMode(), get_file_mode)
        self.assertIn('*.osm', d.taOsmRestrictionsFile.filter())
        self.assertIn('*.json', d.taOsmRestrictionsFile.filter())
        self.assertIn('type=restriction', d.taOsmRestrictionsFile.toolTip())
        self.assertIn('via', d.taOsmRestrictionsFile.toolTip())

        self.assertFalse(d.taIntersectionFlowDelayCheck.isChecked())
        flow_tip = d.taIntersectionFlowDelayCheck.toolTip()
        for token in ('900', '450', '700', '1200', 'cap_aprox', 'j_aprox'):
            self.assertIn(token, flow_tip)

        self.assertTrue(d.taIntersectionsCombo.allowEmptyLayer())
        self.assertIsNone(d.taIntersectionsCombo.currentLayer())
        self.assertTrue(d.taTurnsCombo.allowEmptyLayer())
        self.assertIsNone(d.taTurnsCombo.currentLayer())

        # Sem colisão de linha no taAssignGrid
        grid = d.taAssignGrid
        rows = [
            grid.getItemPosition(grid.indexOf(w))[0]
            for w in (
                d.taTheta, d.taScenarioName,
                d.taIntersectionsCombo, d.taTurnsCombo,
                d.taOsmRestrictionsFile, d.taIntersectionFlowDelayCheck,
                d.taMatrixUnit, d.taPeriodHours, d.taTwoWayCheck, d.taSkimCheck,
            )
        ]
        self.assertEqual(len(rows), len(set(rows)))
        # Conectores por zona / classes proibidas (decisão 6) logo abaixo dos
        # parâmetros do conector, antes do método (linha 6).
        self.assertEqual(
            grid.getItemPosition(grid.indexOf(d.taConectoresPorZona))[0], 6
        )
        self.assertEqual(
            grid.getItemPosition(grid.indexOf(d.taOsmRestrictionsFile))[0], 13
        )
        self.assertEqual(
            grid.getItemPosition(grid.indexOf(d.taIntersectionFlowDelayCheck))[0],
            14,
        )

        # Filtros: pontos para interseções; vetorial (inclui NoGeometry) para conversões
        point_flag = (
            QgsMapLayerProxyModel.Filter.PointLayer
            if hasattr(QgsMapLayerProxyModel, 'Filter')
            else QgsMapLayerProxyModel.PointLayer
        )
        nogeom_flag = (
            QgsMapLayerProxyModel.Filter.NoGeometry
            if hasattr(QgsMapLayerProxyModel, 'Filter')
            else QgsMapLayerProxyModel.NoGeometry
        )
        self.assertEqual(d.taIntersectionsCombo.filters(), point_flag)
        self.assertTrue(bool(d.taTurnsCombo.filters() & nogeom_flag))

        # Adicionar camadas ao projeto mantém ambos vazios (opcionais)
        pt = QgsVectorLayer('Point?crs=EPSG:32614&field=controle:string', 'pts', 'memory')
        tbl = QgsVectorLayer('None?field=de_link:string&field=para_link:string', 'tbl', 'memory')
        project = QgsProject.instance()
        project.addMapLayers([pt, tbl])
        self.addCleanup(project.removeAllMapLayers)
        self.assertIsNone(d.taIntersectionsCombo.currentLayer())
        self.assertIsNone(d.taTurnsCombo.currentLayer())

    def test_assignment_without_intersection_layers_unchanged(self):
        """Sem camadas de interseção/conversão, movimentos.expandir não roda e nada muda."""
        from desire_lines.traffic import outputs

        d = self.dialog
        published, _c = self._intersection_setup(demand=100.0)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic_panel.movimentos.expandir') as mock_exp, \
             patch('desire_lines.traffic_panel.restricoes_osm.ler_arquivo') as mock_osm, \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file') as mock_write:
            d.run_assignment()

        mock_exp.assert_not_called()
        mock_osm.assert_not_called()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual([t for t, _l in published], ['urb_alocacao_aon'])
        self.assertNotIn('_movimentos', d.last_message[1])
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertNotIn('atraso_intersecoes_veic_h', meta)

    def test_assignment_with_intersection_control_expands_and_writes_movimentos(self):
        """Com camada de controle (campo controle), expande nó e grava <tabela>_movimentos e atraso no resumo."""
        from qgis.core import (
            QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
        )
        from desire_lines.traffic import network, outputs

        d = self.dialog
        published, (cx, cy) = self._intersection_setup(demand=120.0)
        d.taScenarioName.setText('semaforo')

        # Ponto com leve deslocamento (2 m) para exercitar o snap ao nó C
        ctrl = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=controle:string', 'controles', 'memory')
        feat = QgsFeature(ctrl.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(cx + 2.0, cy)))
        feat.setAttribute('controle', 'semaforo')
        ctrl.dataProvider().addFeatures([feat])
        ctrl.updateExtents()
        QgsProject.instance().addMapLayer(ctrl)
        d.taIntersectionsCombo.setLayer(ctrl)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file') as mock_write:
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(d.traffic_movimentos_avisos, [])
        self.assertEqual(
            [t for t, _l in published],
            ['urb_alocacao_aon_semaforo', 'urb_alocacao_aon_semaforo_movimentos'],
        )
        links_layer = published[0][1]
        mov_layer = published[1][1]

        # Camada de links não publica arcos virtuais de movimento (4 links bidirecionais = 8 arcos)
        self.assertEqual(links_layer.featureCount(), 8)
        for f in links_layer.getFeatures():
            self.assertNotEqual(f['escopo'], network.MOVIMENTO_SCOPE)
        self.assertIn('over 8 arcs', d.last_message[1])
        self.assertIn('urb_alocacao_aon_semaforo_movimentos', d.last_message[1])

        # Movimento L_in -> L_fast recebeu os 120 veíc com penalidade padrão de semáforo frente (20 s, tabela A3)
        movs = list(mov_layer.getFeatures())
        self.assertGreater(len(movs), 0)
        frente = [
            f for f in movs
            if f['de_link_id'] == 'L_in' and f['para_link_id'] == 'L_fast'
        ]
        self.assertEqual(len(frente), 1)
        self.assertEqual(frente[0]['controle'], 'semaforo')
        self.assertEqual(frente[0]['movimento'], 'frente')
        self.assertAlmostEqual(frente[0]['penalidade_s'], 20.0, places=6)
        self.assertAlmostEqual(frente[0]['volume'], 120.0, places=6)
        esperado_atraso = 120.0 * (20.0 / 3600.0)
        self.assertAlmostEqual(frente[0]['atraso_veic_h'], esperado_atraso, places=6)

        # <tabela>_resumo registra atraso_intersecoes_veic_h
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertIn('atraso_intersecoes_veic_h', meta)
        self.assertAlmostEqual(
            meta['atraso_intersecoes_veic_h'], esperado_atraso, places=6)

    def test_assignment_with_turn_rules_prohibition_and_penalty(self):
        """Tabela de conversões proíbe movimento (desvia fluxo) ou penaliza (grava atraso e _movimentos)."""
        from qgis.core import QgsFeature, QgsProject, QgsVectorLayer
        from desire_lines.traffic import outputs

        d = self.dialog
        published, _c = self._intersection_setup(demand=100.0)

        # 1) Proibição L_in -> L_fast desvia todo o fluxo para L_alt1 + L_alt2
        regras_proib = QgsVectorLayer(
            'None?field=de_link:string&field=para_link:string&field=proibido:int&field=penalidade_s:double',
            'conversoes_proib', 'memory')
        rf = QgsFeature(regras_proib.fields())
        rf.setAttribute('de_link', 'L_in')
        rf.setAttribute('para_link', 'L_fast')
        rf.setAttribute('proibido', 1)
        regras_proib.dataProvider().addFeatures([rf])
        QgsProject.instance().addMapLayer(regras_proib)
        d.taTurnsCombo.setLayer(regras_proib)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(
            [t for t, _l in published],
            ['urb_alocacao_aon', 'urb_alocacao_aon_movimentos'],
        )
        vol_by_link = {}
        for f in published[0][1].getFeatures():
            vol_by_link[f['link_id']] = vol_by_link.get(f['link_id'], 0.0) + f['volume']
        self.assertAlmostEqual(vol_by_link['L_fast'], 0.0, places=6)
        self.assertAlmostEqual(vol_by_link['L_alt1'], 100.0, places=6)
        self.assertAlmostEqual(vol_by_link['L_alt2'], 100.0, places=6)

        mov_pares = {
            (f['de_link_id'], f['para_link_id']): f['volume']
            for f in published[1][1].getFeatures()
        }
        self.assertNotIn(('L_in', 'L_fast'), mov_pares)
        self.assertAlmostEqual(mov_pares[('L_in', 'L_alt1')], 100.0, places=6)

        # 2) Tabela apenas com (de_link, para_link, penalidade_s) aplica penalidade de usuário
        published.clear()
        regras_pen = QgsVectorLayer(
            'None?field=de_link:string&field=para_link:string&field=penalidade_s:double',
            'conversoes_pen', 'memory')
        pf = QgsFeature(regras_pen.fields())
        pf.setAttribute('de_link', 'L_in')
        pf.setAttribute('para_link', 'L_fast')
        pf.setAttribute('penalidade_s', 6.0)
        regras_pen.dataProvider().addFeatures([pf])
        QgsProject.instance().addMapLayer(regras_pen)
        d.taTurnsCombo.setLayer(regras_pen)

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file') as mock_write:
            d.run_assignment()

        self.assertEqual(
            [t for t, _l in published],
            ['urb_alocacao_aon', 'urb_alocacao_aon_movimentos'],
        )
        frente = [
            f for f in published[1][1].getFeatures()
            if f['de_link_id'] == 'L_in' and f['para_link_id'] == 'L_fast'
        ]
        self.assertEqual(len(frente), 1)
        self.assertAlmostEqual(frente[0]['penalidade_s'], 6.0, places=6)
        self.assertAlmostEqual(frente[0]['volume'], 100.0, places=6)
        self.assertEqual(frente[0]['src_penalidade_s'], 'usuario')
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertAlmostEqual(
            meta['atraso_intersecoes_veic_h'], 100.0 * (6.0 / 3600.0), places=6)

    def test_intersection_warnings_logged_and_no_movimentos_without_expanded_node(self):
        """Avisos de movimentos.expandir vão ao QgsMessageLog e não grava _movimentos sem nó expandido."""
        from qgis.core import (
            Qgis, QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer,
        )
        from desire_lines.traffic import outputs

        d = self.dialog
        published, _c = self._intersection_setup(demand=50.0)

        # Ponto longe da malha + regra com links inexistentes -> avisos, 0 nós expandidos
        ctrl = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=controle:string', 'ctrl_longe', 'memory')
        cf = QgsFeature(ctrl.fields())
        cf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(705000.0, 4835000.0)))
        cf.setAttribute('controle', 'semaforo')
        ctrl.dataProvider().addFeatures([cf])
        ctrl.updateExtents()

        regras = QgsVectorLayer(
            'None?field=de_link:string&field=para_link:string&field=penalidade_s:double',
            'regras_ruins', 'memory')
        rf = QgsFeature(regras.fields())
        rf.setAttribute('de_link', 'INEXISTENTE_1')
        rf.setAttribute('para_link', 'INEXISTENTE_2')
        rf.setAttribute('penalidade_s', 20.0)
        regras.dataProvider().addFeatures([rf])

        QgsProject.instance().addMapLayers([ctrl, regras])
        d.taIntersectionsCombo.setLayer(ctrl)
        d.taTurnsCombo.setLayer(regras)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic_panel.QgsMessageLog.logMessage') as mock_log, \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file') as mock_write:
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual([t for t, _l in published], ['urb_alocacao_aon'])
        self.assertEqual(len(d.traffic_movimentos_avisos), 2)
        logged_warnings = [
            call.args[0]
            for call in mock_log.call_args_list
            if len(call.args) >= 3 and call.args[2] == Qgis.MessageLevel.Warning
        ]
        self.assertTrue(
            any('nó não encontrado' in msg for msg in logged_warnings),
            logged_warnings,
        )
        self.assertTrue(
            any('INEXISTENTE_1' in msg for msg in logged_warnings),
            logged_warnings,
        )
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertNotIn('atraso_intersecoes_veic_h', meta)

    def test_assignment_with_osm_no_left_turn_omits_prohibited_movement_and_respects_user_override(self):
        """Arquivo OSM com no_left_turn gera <tabela>_movimentos sem o movimento proibido; regra do usuário prevalece."""
        from qgis.core import (
            Qgis,
            QgsCoordinateReferenceSystem,
            QgsCoordinateTransform,
            QgsFeature,
            QgsPointXY,
            QgsProject,
            QgsVectorLayer,
        )

        d = self.dialog
        published, (cx, cy) = self._intersection_setup(demand=100.0)

        # Converte os nós da malha UTM (EPSG:32614) para WGS84 (EPSG:4326) no XML OSM
        xform_to_4326 = QgsCoordinateTransform(
            QgsCoordinateReferenceSystem('EPSG:32614'),
            QgsCoordinateReferenceSystem('EPSG:4326'),
            QgsProject.instance(),
        )
        p_in = xform_to_4326.transform(QgsPointXY(700000.0, 4830000.0))
        p_via = xform_to_4326.transform(QgsPointXY(cx, cy))
        p_left = xform_to_4326.transform(QgsPointXY(700100.0, 4830150.0))

        osm_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6">
  <node id="1" lat="{p_in.y():.8f}" lon="{p_in.x():.8f}"/>
  <node id="2" lat="{p_via.y():.8f}" lon="{p_via.x():.8f}"/>
  <node id="3" lat="{p_left.y():.8f}" lon="{p_left.x():.8f}"/>
  <way id="10"><nd ref="1"/><nd ref="2"/></way>
  <way id="20"><nd ref="2"/><nd ref="3"/></way>
  <relation id="99">
    <member type="way" ref="10" role="from"/>
    <member type="node" ref="2" role="via"/>
    <member type="way" ref="20" role="to"/>
    <tag k="type" v="restriction"/>
    <tag k="restriction" v="no_left_turn"/>
  </relation>
</osm>
"""
        tmpdir = tempfile.mkdtemp(prefix='desire_osm_')
        self.addCleanup(shutil.rmtree, tmpdir, True)
        osm_path = os.path.join(tmpdir, 'restrictions.osm')
        with open(osm_path, 'w', encoding='utf-8') as fh:
            fh.write(osm_xml)

        d.taOsmRestrictionsFile.setFilePath(osm_path)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(d.traffic_movimentos_avisos, [])
        self.assertEqual(
            [t for t, _l in published],
            ['urb_alocacao_aon', 'urb_alocacao_aon_movimentos'],
        )
        mov_pares = {
            (f['de_link_id'], f['para_link_id']): f
            for f in published[1][1].getFeatures()
        }
        self.assertNotIn(('L_in', 'L_alt1'), mov_pares)
        self.assertIn(('L_in', 'L_fast'), mov_pares)
        self.assertAlmostEqual(mov_pares[('L_in', 'L_fast')]['volume'], 100.0, places=6)

        # Regra do usuário para o mesmo par prevalece sobre a restrição OSM (OSM antes do usuário)
        published.clear()
        regras_user = QgsVectorLayer(
            'None?field=de_link:string&field=para_link:string&field=proibido:int&field=penalidade_s:double',
            'user_override', 'memory',
        )
        uf = QgsFeature(regras_user.fields())
        uf.setAttribute('de_link', 'L_in')
        uf.setAttribute('para_link', 'L_alt1')
        uf.setAttribute('proibido', 0)
        uf.setAttribute('penalidade_s', 8.0)
        regras_user.dataProvider().addFeatures([uf])
        QgsProject.instance().addMapLayer(regras_user)
        d.taTurnsCombo.setLayer(regras_user)

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic_panel.QgsMessageLog.logMessage') as mock_log, \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        mov_pares_ov = {
            (f['de_link_id'], f['para_link_id']): f
            for f in published[1][1].getFeatures()
        }
        self.assertIn(('L_in', 'L_alt1'), mov_pares_ov)
        self.assertAlmostEqual(mov_pares_ov[('L_in', 'L_alt1')]['penalidade_s'], 8.0, places=6)
        self.assertEqual(mov_pares_ov[('L_in', 'L_alt1')]['src_penalidade_s'], 'usuario')
        logged_warnings = [
            call.args[0]
            for call in mock_log.call_args_list
            if len(call.args) >= 3 and call.args[2] == Qgis.MessageLevel.Warning
        ]
        self.assertTrue(
            any('duplicada' in msg for msg in logged_warnings),
            logged_warnings,
        )

    def test_assignment_with_flow_delay_checkbox_creates_approach_arcs_and_atraso_aprox_s(self):
        """Checkbox marcado com controle semaforo cria arcos de aproximação e grava atraso_aprox_s (e lê cap_aprox/j_aprox)."""
        from qgis.core import (
            NULL,
            QgsFeature,
            QgsGeometry,
            QgsPointXY,
            QgsProject,
            QgsVectorLayer,
        )
        from desire_lines.traffic import network, outputs

        d = self.dialog
        published, (cx, cy) = self._intersection_setup(demand=450.0)

        ctrl = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=controle:string', 'ctrl_sem', 'memory',
        )
        feat = QgsFeature(ctrl.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(cx, cy)))
        feat.setAttribute('controle', 'semaforo')
        ctrl.dataProvider().addFeatures([feat])
        ctrl.updateExtents()
        QgsProject.instance().addMapLayer(ctrl)
        d.taIntersectionsCombo.setLayer(ctrl)

        # Verifica build_traffic_network sem e com centróides criando arcos de aproximação
        road = d.taNetworkCombo.currentLayer()
        _g0, arcs_no_cent, _zn0, _u0 = d.build_traffic_network(
            road_layer=road, id_field='link_id',
            controles_layer=ctrl, atraso_fluxo=True,
        )
        aprox_no_cent = [
            a for a in arcs_no_cent
            if a.scope == network.MOVIMENTO_SCOPE
            and (a.params or {}).get('movimento') == 'aproximacao'
        ]
        self.assertGreater(len(aprox_no_cent), 0)

        # 1) Checkbox marcado + controle semaforo (padrão 900 veíc/h, J=0.8)
        d.taIntersectionFlowDelayCheck.setChecked(True)
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file') as mock_write:
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual(d.traffic_movimentos_avisos, [])
        self.assertEqual(
            [t for t, _l in published],
            ['urb_alocacao_aon', 'urb_alocacao_aon_movimentos'],
        )
        frente = [
            f for f in published[1][1].getFeatures()
            if f['de_link_id'] == 'L_in' and f['para_link_id'] == 'L_fast'
        ]
        self.assertEqual(len(frente), 1)
        self.assertAlmostEqual(frente[0]['cap_aprox'], 900.0, places=6)
        self.assertEqual(frente[0]['src_cap_aprox'], 'padrao')
        atraso_padrao = frente[0]['atraso_aprox_s']
        self.assertIsNotNone(atraso_padrao)
        self.assertNotEqual(atraso_padrao, NULL)
        self.assertGreater(atraso_padrao, 0.0)
        esperado_vh = 450.0 * ((20.0 + atraso_padrao) / 3600.0)
        self.assertAlmostEqual(frente[0]['atraso_veic_h'], esperado_vh, places=6)
        meta = outputs.ler_resumo(mock_write.call_args[0][0])
        self.assertAlmostEqual(
            meta['atraso_intersecoes_veic_h'], esperado_vh, places=6,
        )

        # 2) Sobrescrita via colunas cap_aprox e j_aprox na camada de controle
        published.clear()
        ctrl_custom = QgsVectorLayer(
            'Point?crs=EPSG:32614&field=controle:string&field=cap_aprox:double&field=j_aprox:double',
            'ctrl_sem_custom', 'memory',
        )
        fc = QgsFeature(ctrl_custom.fields())
        fc.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(cx, cy)))
        fc.setAttribute('controle', 'semaforo')
        fc.setAttribute('cap_aprox', 600.0)
        fc.setAttribute('j_aprox', 1.2)
        ctrl_custom.dataProvider().addFeatures([fc])
        ctrl_custom.updateExtents()
        QgsProject.instance().addMapLayer(ctrl_custom)
        d.taIntersectionsCombo.setLayer(ctrl_custom)

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        frente_c = [
            f for f in published[1][1].getFeatures()
            if f['de_link_id'] == 'L_in' and f['para_link_id'] == 'L_fast'
        ]
        self.assertEqual(len(frente_c), 1)
        self.assertAlmostEqual(frente_c[0]['cap_aprox'], 600.0, places=6)
        self.assertEqual(frente_c[0]['src_cap_aprox'], 'usuario')
        self.assertGreater(frente_c[0]['atraso_aprox_s'], atraso_padrao)

        # 3) Checkbox desmarcado -> sem arcos de aproximação e atraso_aprox_s nulo
        published.clear()
        d.taIntersectionFlowDelayCheck.setChecked(False)
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
            d.run_assignment()

        frente_off = [
            f for f in published[1][1].getFeatures()
            if f['de_link_id'] == 'L_in' and f['para_link_id'] == 'L_fast'
        ]
        self.assertEqual(len(frente_off), 1)
        self.assertIn(frente_off[0]['atraso_aprox_s'], (None, NULL))
        self.assertAlmostEqual(
            frente_off[0]['atraso_veic_h'], 450.0 * (20.0 / 3600.0), places=6,
        )

    def test_osm_restrictions_warnings_logged_to_qgs_message_log(self):
        """Avisos de leitura/casamento OSM vão a traffic_movimentos_avisos e ao QgsMessageLog."""
        from qgis.core import Qgis

        d = self.dialog
        published, _c = self._intersection_setup(demand=50.0)

        tmpdir = tempfile.mkdtemp(prefix='desire_osm_warn_')
        self.addCleanup(shutil.rmtree, tmpdir, True)
        osm_path = os.path.join(tmpdir, 'via_way.osm')
        with open(osm_path, 'w', encoding='utf-8') as fh:
            fh.write(
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<osm version="0.6">'
                '<relation id="77">'
                '<member type="way" ref="1" role="from"/>'
                '<member type="way" ref="2" role="via"/>'
                '<member type="way" ref="3" role="to"/>'
                '<tag k="type" v="restriction"/>'
                '<tag k="restriction" v="no_left_turn"/>'
                '</relation></osm>'
            )
        d.taOsmRestrictionsFile.setFilePath(osm_path)

        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.traffic_panel.QgsMessageLog.logMessage') as mock_log, \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
            d.run_assignment()

        self.assertEqual(d.last_message[0], 'success', d.last_message)
        self.assertEqual([t for t, _l in published], ['urb_alocacao_aon'])
        self.assertEqual(len(d.traffic_movimentos_avisos), 1)
        logged_warnings = [
            call.args[0]
            for call in mock_log.call_args_list
            if len(call.args) >= 3 and call.args[2] == Qgis.MessageLevel.Warning
        ]
        self.assertTrue(
            any('77' in msg and 'via' in msg for msg in logged_warnings),
            logged_warnings,
        )

    # --- Tabela de classes (CSV) no grupo de parâmetros (issue #12) ---

    def test_class_table_widget_in_params_group_and_pt_translations(self):
        """Campo Tabela de classes (CSV) fica em taParamsGroup com filtro CSV e tradução PT-BR."""
        from qgis.PyQt.QtCore import QCoreApplication, QTranslator
        from qgis.gui import QgsFileWidget

        d = self.dialog
        self.assertIsInstance(d.taClassTableFile, QgsFileWidget)
        self.assertTrue(d.taParamsGroup.isAncestorOf(d.taClassTableFile))
        self.assertTrue(d.taParamsGroup.isAncestorOf(d.taLabelClassTable))
        self.assertEqual(d.taLabelClassTable.text(), 'Class table (CSV)')
        self.assertEqual(d.taClassTableFile.filePath(), '')
        expected_mode = (
            QgsFileWidget.StorageMode.GetFile
            if hasattr(QgsFileWidget, 'StorageMode')
            else QgsFileWidget.GetFile
        )
        self.assertEqual(d.taClassTableFile.storageMode(), expected_mode)
        self.assertIn('*.csv', d.taClassTableFile.filter())
        for idx in range(d.taTabs.count()):
            page = d.taTabs.widget(idx)
            if idx == 1:
                self.assertTrue(page.isAncestorOf(d.taClassTableFile))
            else:
                self.assertFalse(page.isAncestorOf(d.taClassTableFile))

        qm_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm',
        )
        translator = QTranslator()
        self.assertTrue(translator.load(qm_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        self.assertEqual(
            QCoreApplication.translate('DesireLinesTrafficPanel', 'Class table (CSV)'),
            'Tabela de classes (CSV)',
        )
        self.assertEqual(
            QCoreApplication.translate(
                'TrafficAssignmentPanel', "Could not read class table '{}': {}"
            ).format('/tmp/classes.csv', 'Linha 2: erro'),
            "Não foi possível ler a tabela de classes '/tmp/classes.csv': Linha 2: erro",
        )

    def test_class_table_csv_passed_to_capacity_assignment_skims_odme_and_select_link(self):
        """Tabela de classes CSV é lida e repassada a build_network em capacidade, alocação+skims, ODME e select-link."""
        d = self.dialog
        published = self._class_table_urban_setup()

        tmpdir = tempfile.mkdtemp(prefix='desire_cls_csv_')
        self.addCleanup(shutil.rmtree, tmpdir, True)
        csv_path = os.path.join(tmpdir, 'classes.csv')
        with open(csv_path, 'w', encoding='utf-8') as fh:
            fh.write('classe,lanes,vel_livre,cap_faixa\n')
            fh.write('secondary,3,50,1000\n')
        d.taClassTableFile.setFilePath(csv_path)

        esperado = {'secondary': {'lanes': 3, 'vel_livre': 50.0, 'cap_faixa': 1000.0}}
        mock_iface = MagicMock()

        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'), \
             patch(
                 'desire_lines.traffic_panel.network.build_network',
                 wraps=network.build_network,
             ) as mock_build:
            # 1) Capacidade
            d.run_capacity()
            self.assertEqual(d.last_message[0], 'success', d.last_message)
            self.assertEqual(mock_build.call_count, 1)
            self.assertEqual(mock_build.call_args.kwargs.get('tabela_classes'), esperado)
            cap_layer = published[-1][1]
            cap_feats = list(cap_layer.getFeatures())
            self.assertEqual(len(cap_feats), 2)
            self.assertEqual(cap_feats[0]['faixas'], 3)
            self.assertAlmostEqual(cap_feats[0]['vel_livre'], 50.0, places=6)
            self.assertAlmostEqual(cap_feats[0]['capacidade'], 3000.0, places=6)

            # 2) Alocação + Skims
            published.clear()
            mock_build.reset_mock()
            d.taSkimCheck.setChecked(True)
            d.run_assignment()
            self.assertEqual(d.last_message[0], 'success', d.last_message)
            self.assertEqual(mock_build.call_count, 1)
            self.assertEqual(mock_build.call_args.kwargs.get('tabela_classes'), esperado)
            skim_entries = [mem for tbl, mem in published if tbl.endswith('_skim')]
            self.assertEqual(len(skim_entries), 1)
            skim_12 = [
                f for f in skim_entries[0].getFeatures()
                if f['origem'] == 1 and f['destino'] == 2
            ]
            self.assertEqual(len(skim_12), 1)
            # 1 km a 50 km/h (tabela CSV, vs 60 km/h padrão) = 0.02 h
            self.assertAlmostEqual(skim_12[0]['tempo_livre_h'], 1.0 / 50.0, places=5)

            # 3) Select-link
            assign_layer = published[0][1]
            self.assertEqual(d.taCalibAssignCombo.currentLayer(), assign_layer)
            first_fid = next(assign_layer.getFeatures()).id()
            assign_layer.selectByIds([first_fid])
            published.clear()
            mock_build.reset_mock()
            d.run_select_link()
            self.assertEqual(d.last_message[0], 'success', d.last_message)
            self.assertEqual(mock_build.call_count, 1)
            self.assertEqual(mock_build.call_args.kwargs.get('tabela_classes'), esperado)

            # 4) ODME
            published.clear()
            mock_build.reset_mock()
            d.run_odme()
            self.assertIn(d.last_message[0], ('success', 'warning'), d.last_message)
            self.assertEqual(mock_build.call_count, 1)
            self.assertEqual(mock_build.call_args.kwargs.get('tabela_classes'), esperado)

    def test_class_table_csv_error_shows_critical_and_blocks_all_runs(self):
        """Erro de leitura/validação na tabela de classes gera mensagem crítica e impede a execução."""
        d = self.dialog
        published = self._class_table_urban_setup()

        # Primeiro gera uma camada de alocação válida (sem CSV) para habilitar select-link
        mock_iface = MagicMock()
        with patch('desire_lines.traffic_panel.iface', mock_iface), \
             patch('desire_lines.ui_common.iface', mock_iface), \
             patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
            d.run_assignment()
        self.assertEqual(d.last_message[0], 'success', d.last_message)
        assign_layer = published[0][1]
        assign_layer.selectByIds([next(assign_layer.getFeatures()).id()])

        tmpdir = tempfile.mkdtemp(prefix='desire_cls_bad_')
        self.addCleanup(shutil.rmtree, tmpdir, True)
        bad_csv = os.path.join(tmpdir, 'invalida.csv')
        with open(bad_csv, 'w', encoding='utf-8') as fh:
            fh.write('classe,lanes,vel_livre,cap_faixa\n')
            fh.write('autovia,2,80,1500\n')
        missing_csv = os.path.join(tmpdir, 'nao_existe.csv')

        d.taSkimCheck.setChecked(True)
        for path, expected_snippet in ((bad_csv, 'Linha 2'), (missing_csv, 'nao_existe.csv')):
            d.taClassTableFile.setFilePath(path)
            for runner in (d.run_capacity, d.run_assignment, d.run_select_link, d.run_odme):
                published.clear()
                d.last_message = None
                with patch('desire_lines.traffic_panel.iface', mock_iface), \
                     patch('desire_lines.ui_common.iface', mock_iface), \
                     patch('desire_lines.ui_common.write_layer_to_gpkg_file'), \
                     patch('desire_lines.traffic_panel.network.build_network') as mock_build:
                    runner()
                self.assertIsNotNone(d.last_message, f'{runner.__name__} ({path})')
                self.assertEqual(
                    d.last_message[0], 'critical',
                    f'{runner.__name__} ({path}): {d.last_message}',
                )
                self.assertIn(expected_snippet, d.last_message[1])
                mock_build.assert_not_called()
                self.assertEqual(published, [], f'{runner.__name__} publicou camada mesmo com erro')

    def test_capacity_daily_blocks_intersection_flow_delay(self):
        """No painel urbano, capacidade 'dia' + atraso por fluxo (Akçelik) → bloqueado."""
        d = self.dialog
        d.taCapacityUnit.setCurrentIndex(d.taCapacityUnit.findData('dia'))
        d.taMatrixUnit.setCurrentIndex(d.taMatrixUnit.findData('dia'))
        d.taTwoWayCheck.setChecked(False)
        d.taIntersectionFlowDelayCheck.setChecked(True)
        self.assertTrue(d._atraso_fluxo())

        d.last_message = None
        self.assertEqual(d._input_conversion(), (False, None))
        self.assertIsNotNone(d.last_message)
        self.assertEqual(d.last_message[0], 'warning')
        self.assertIn('veh/day', d.last_message[1])
        self.assertIn('Akçelik', d.last_message[1])

        # Desligando o atraso por fluxo, a conversão passa como (True, None)
        d.taIntersectionFlowDelayCheck.setChecked(False)
        self.assertEqual(d._input_conversion(), (True, None))


if __name__ == "__main__":
    suite = unittest.makeSuite(TrafficAssignmentPanelTest)
    runner = unittest.TextTestRunner(verbosity=2)
    runner.run(suite)
