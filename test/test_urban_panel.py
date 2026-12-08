# coding=utf-8
"""Painéis de macrossimulação separados: rodoviário × urbano (#31).

Cobre o recorte de controles/parâmetros por escopo, as leituras neutras do
rodoviário, o prefixo ``urb_`` das tabelas do urbano e a equivalência dos
fluxos do ``UrbanPanel`` com a referência gerada antes da separação
(``scripts/gera_referencia_painel_urbano.py``).
"""

import importlib.util
import json
import os
import unittest
from unittest.mock import MagicMock, patch

from qgis.PyQt import sip

from desire_lines.traffic import params as traffic_params
from desire_lines.traffic_panel import (
    HighwayPanel, MacroPanelBase, TrafficAssignmentPanel, UrbanPanel,
)

from .utilities import get_qgis_app
QGIS_APP = get_qgis_app()

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
REFERENCIA = os.path.join(
    os.path.dirname(__file__), 'data', 'referencia_painel_urbano.json')


def _carrega_script_referencia():
    caminho = os.path.join(RAIZ, 'scripts', 'gera_referencia_painel_urbano.py')
    spec = importlib.util.spec_from_file_location('gera_referencia_painel_urbano', caminho)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class _PainelTest(unittest.TestCase):
    PANEL_CLS = None

    def setUp(self):
        self.dialog = self.PANEL_CLS(None)
        self.addCleanup(sip.delete, self.dialog)


class HighwayPanelScopeTest(_PainelTest):
    """O rodoviário não mostra nem lê nada do urbano."""

    PANEL_CLS = HighwayPanel

    def test_alias_and_title(self):
        self.assertIs(TrafficAssignmentPanel, HighwayPanel)
        self.assertTrue(issubclass(HighwayPanel, MacroPanelBase))
        self.assertEqual(
            self.dialog.windowTitle(), 'Desire Lines — Macro-simulation (Highway)')
        self.assertEqual(self.dialog.ESCOPO, 'rodoviario')

    def test_urban_controls_are_hidden(self):
        for nome in MacroPanelBase.URBAN_ONLY_WIDGETS:
            with self.subTest(widget=nome):
                self.assertTrue(getattr(self.dialog, nome).isHidden(), nome)
        # as fontes oficiais continuam disponíveis
        self.assertFalse(self.dialog.taSources.isHidden())
        self.assertFalse(self.dialog.taLabelSources.isHidden())

    def test_no_urban_parameter_rows(self):
        widgets = self.dialog._traffic_param_widgets
        for chave in MacroPanelBase.URBAN_PARAM_KEYS:
            self.assertNotIn(chave, widgets)
        esperado = set(traffic_params.PARAMS) - set(MacroPanelBase.URBAN_PARAM_KEYS)
        self.assertEqual(set(widgets), esperado)
        # nem em overrides/defaults/field_map, mesmo com tudo marcado
        for editor, fix, _fld in widgets.values():
            fix.setChecked(True)
        for chave in MacroPanelBase.URBAN_PARAM_KEYS:
            self.assertNotIn(chave, self.dialog._traffic_overrides())
            self.assertNotIn(chave, self.dialog._traffic_defaults())
            self.assertNotIn(chave, self.dialog._traffic_field_map())

    def test_malha_tipo_fixed_on_oficial(self):
        self.assertEqual(self.dialog._malha_tipo(), 'oficial')
        self.dialog.taMalhaTipo.setCurrentIndex(self.dialog.taMalhaTipo.findData('osm'))
        self.assertEqual(self.dialog._malha_tipo(), 'oficial')

    def test_urban_reads_are_neutral_even_with_filled_hidden_widgets(self):
        """Valores em widgets escondidos nunca chegam à rede nem ao motor."""
        from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer
        d = self.dialog
        pts = QgsVectorLayer('Point?crs=EPSG:32614&field=controle:string', 'pts', 'memory')
        feat = QgsFeature(pts.fields())
        feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(700100.0, 4830000.0)))
        feat.setAttribute('controle', 'semaforo')
        pts.dataProvider().addFeatures([feat])
        QgsProject.instance().addMapLayer(pts)
        self.addCleanup(QgsProject.instance().removeMapLayers, [pts.id()])

        d.taIntersectionsCombo.setLayer(pts)
        d.taContractCheck.setChecked(True)
        d.taIntersectionFlowDelayCheck.setChecked(True)
        d.taExportGmnsCheck.setChecked(True)
        d.taConectoresPorZona.setValue(3)
        d.taClassesProibidasConector.setText('motorway trunk')
        d.taClassTableFile.setFilePath('/nao/existe.csv')
        d.taOsmRestrictionsFile.setFilePath('/nao/existe.osm')

        self.assertIsNone(d._controles_layer())
        self.assertIsNone(d._regras_layer())
        self.assertFalse(d._atraso_fluxo())
        self.assertFalse(d._contracao_ligada())
        self.assertFalse(d._exportar_gmns())
        self.assertEqual(d._n_conectores(), 1)
        self.assertEqual(d._conector_classes_proibidas(), ())
        self.assertIsNone(d._class_table_path())
        self.assertEqual(d._read_class_table(), (True, None))
        self.assertIsNone(d._osm_restrictions_path())
        self.assertEqual(d._malha_tipo(), 'oficial')
        self.assertEqual(d._nome_tabela('alocacao_aon'), 'alocacao_aon')

    def test_assigned_network_ignores_hidden_widgets(self):
        """A alocação com widgets urbanos preenchidos dá os mesmos fluxos do painel limpo."""
        script = _carrega_script_referencia()
        from qgis.core import QgsProject

        def roda(sujar):
            camadas = script._camadas_losango(100.0)
            QgsProject.instance().addMapLayers(camadas)
            painel = HighwayPanel(None)
            try:
                script._configura(painel, camadas, script.METODO_AON, '/tmp', 'link_id')
                if sujar:
                    painel.taIntersectionsCombo.setLayer(None)
                    painel.taContractCheck.setChecked(True)
                    painel.taConectoresPorZona.setValue(2)
                    painel.taClassesProibidasConector.setText('residential')
                    painel.taIntersectionFlowDelayCheck.setChecked(True)
                    painel.taClassTableFile.setFilePath('/nao/existe.csv')
                return script._aloca(painel)
            finally:
                sip.delete(painel)
                QgsProject.instance().removeAllMapLayers()

        self.assertEqual(roda(True), roda(False))


class UrbanPanelScopeTest(_PainelTest):
    """O urbano tem todos os controles, as linhas de parâmetro e a malha OSM."""

    PANEL_CLS = UrbanPanel

    def test_title_and_scope(self):
        self.assertEqual(
            self.dialog.windowTitle(), 'Desire Lines — Macro-simulation (Urban)')
        self.assertEqual(self.dialog.ESCOPO, 'urbano')
        self.assertTrue(issubclass(UrbanPanel, MacroPanelBase))

    def test_urban_controls_are_in_the_layout(self):
        escondidos_por_desenho = {'taMalhaTipo', 'taLabelMalhaTipo'}
        for nome in MacroPanelBase.URBAN_ONLY_WIDGETS:
            if nome in escondidos_por_desenho:
                continue
            with self.subTest(widget=nome):
                self.assertFalse(getattr(self.dialog, nome).isHidden(), nome)

    def test_network_type_fixed_on_osm_and_official_sources_hidden(self):
        self.assertEqual(self.dialog._malha_tipo(), 'osm')
        self.assertTrue(self.dialog.taMalhaTipo.isHidden())
        self.assertEqual(self.dialog.taMalhaTipo.currentData(), 'osm')
        self.assertTrue(self.dialog.taSources.isHidden())
        self.assertTrue(self.dialog.taLabelSources.isHidden())

    def test_urban_parameter_rows_present(self):
        widgets = self.dialog._traffic_param_widgets
        for chave in MacroPanelBase.URBAN_PARAM_KEYS:
            self.assertIn(chave, widgets)
        self.assertEqual(set(widgets), set(traffic_params.PARAMS))

    def test_table_names_get_urb_prefix_once(self):
        self.assertEqual(self.dialog._nome_tabela('alocacao_aon'), 'urb_alocacao_aon')
        self.assertEqual(self.dialog._nome_tabela('urb_alocacao_aon'), 'urb_alocacao_aon')


class TableNamesTest(unittest.TestCase):
    """_nome_tabela e as tabelas gravadas por uma alocação."""

    def test_nome_tabela_highway_and_urban(self):
        rod, urb = HighwayPanel(None), UrbanPanel(None)
        self.addCleanup(sip.delete, rod)
        self.addCleanup(sip.delete, urb)
        self.assertEqual(rod._nome_tabela('alocacao_bfw'), 'alocacao_bfw')
        self.assertEqual(urb._nome_tabela('alocacao_bfw'), 'urb_alocacao_bfw')

    def _tabelas(self, cls, cenario_nome=''):
        from qgis.core import QgsProject
        script = _carrega_script_referencia()
        camadas = script._camadas_losango(100.0)
        QgsProject.instance().addMapLayers(camadas)
        painel = cls(None)
        publicadas = []
        try:
            script._configura(painel, camadas, script.METODO_AON, '/tmp', 'link_id')
            painel.taScenarioName.setText(cenario_nome)
            painel.taSkimCheck.setChecked(True)
            painel._write_layer_to_gpkg = lambda lyr, tabela: (
                publicadas.append(tabela) or lyr)
            mock_iface = MagicMock()
            with patch('desire_lines.traffic_panel.iface', mock_iface), \
                 patch('desire_lines.ui_common.iface', mock_iface), \
                 patch('desire_lines.ui_common.write_layer_to_gpkg_file'):
                painel.run_assignment()
            self.assertEqual(painel.last_message[0], 'success', painel.last_message)
        finally:
            sip.delete(painel)
            QgsProject.instance().removeAllMapLayers()
        return publicadas

    def test_allocation_tables_urban_prefixed_highway_unchanged(self):
        self.assertEqual(
            self._tabelas(HighwayPanel), ['alocacao_aon', 'alocacao_aon_skim'])
        self.assertEqual(
            self._tabelas(UrbanPanel), ['urb_alocacao_aon', 'urb_alocacao_aon_skim'])
        self.assertEqual(
            self._tabelas(UrbanPanel, 'cenario x'),
            ['urb_alocacao_aon_cenario_x', 'urb_alocacao_aon_cenario_x_skim'])


class UrbanEquivalenceTest(unittest.TestCase):
    """O UrbanPanel reproduz os fluxos da referência gerada antes da separação."""

    @classmethod
    def setUpClass(cls):
        with open(REFERENCIA, encoding='utf-8') as fh:
            cls.referencia = json.load(fh)
        script = _carrega_script_referencia()
        cls.obtido = script.executa_cenarios(lambda: UrbanPanel(None))

    def test_all_scenarios_present(self):
        self.assertEqual(
            set(self.referencia),
            {'controle_e_conversoes', 'restricoes_osm', 'atraso_akcelik_e_vdf',
             'tabela_classes_csv', 'conectores_e_classes_proibidas', 'contracao_bfw'})

    def test_fluxos_iguais_a_referencia(self):
        for cenario, esperado in self.referencia.items():
            with self.subTest(cenario=cenario):
                obtido = self.obtido[cenario]
                self.assertEqual(set(obtido), set(esperado))
                for arco, fluxo in esperado.items():
                    self.assertAlmostEqual(obtido[arco], fluxo, delta=1e-6, msg=arco)


if __name__ == '__main__':
    unittest.main()
