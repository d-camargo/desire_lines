# coding=utf-8
"""Testes do layout de comparação de cenários (scenario_layout.py)."""

import os
import tempfile
import unittest
from test.utilities import get_qgis_app

# Inicializa ambiente QGIS
QGIS_APP = get_qgis_app()

from qgis.PyQt.QtCore import QLocale
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsLayoutExporter,
    QgsLayoutItemManualTable,
    QgsLayoutItemMap,
    QgsProject,
)

from desire_lines import scenario_layout
from desire_lines.scenario_layout import criar_layout_cenarios, rotulos_traduzidos
from desire_lines.traffic.network import Arc
from desire_lines.traffic.outputs import (
    apply_delta_style,
    apply_los_change_style,
    apply_vc_style,
    comparacao_to_layer,
    flows_to_layer,
    registros_da_camada,
    ler_resumo,
    resumo_to_layer,
)
from desire_lines.traffic.scenarios import comparar, indicadores


def _arc(link_id, x0, x1, y=0.0):
    """Arco sintético horizontal de 1000 m."""
    return Arc(
        arc_id=(link_id, 'fw'), link_id=link_id,
        from_node=(x0, y), to_node=(x1, y), length=1000.0, t0=0.6,
        capacity=1000.0, scope='rodoviario',
        params={'lanes': 1, 'vel_livre': 100.0}, sources={},
        geometry=[(x0, y), (x1, y)], forward=True,
    )


def montar_cenarios(arcs_base, fluxos_base, arcs_prop, fluxos_prop,
                    crs, project, nome_base='base', nome_prop='proposto'):
    """Monta camadas, indicadores e linhas para o layout (usado também pelo
    script de exemplo)."""
    stats = {'metodo': 'fw', 'iteracoes': 50, 'gap': 0.0123}
    lb = flows_to_layer(arcs_base, fluxos_base, stats=stats, crs=crs,
                        layer_name=f'alocacao_fw_{nome_base}')
    lp = flows_to_layer(arcs_prop, fluxos_prop, stats=stats, crs=crs,
                        layer_name=f'alocacao_fw_{nome_prop}')
    project.addMapLayer(lb)
    project.addMapLayer(lp)
    apply_vc_style(lb)
    apply_vc_style(lp)
    rb, gb = registros_da_camada(lb)
    rp, gp = registros_da_camada(lp)
    linhas = comparar(rb, rp)
    ind_b, ind_p = indicadores(rb), indicadores(rp)
    rot = rotulos_traduzidos()
    delta = comparacao_to_layer(linhas, gb, gp, crs, 'delta')
    los = comparacao_to_layer(linhas, gb, gp, crs, 'los')
    apply_delta_style(delta, rot)
    apply_los_change_style(los, rot)
    project.addMapLayer(delta)
    project.addMapLayer(los)
    meta_b = ler_resumo(resumo_to_layer(ind_b, stats, nome_base, lb.name()))
    meta_p = ler_resumo(resumo_to_layer(ind_p, stats, nome_prop, lp.name()))
    camadas = {'base': lb, 'proposto': lp, 'delta': delta, 'los': los}
    cenarios = {
        'base': {'nome': nome_base, 'camada': lb, 'meta': meta_b},
        'proposto': {'nome': nome_prop, 'camada': lp, 'meta': meta_p},
    }
    return camadas, cenarios, ind_b, ind_p, linhas


class TestScenarioLayout(unittest.TestCase):

    def setUp(self):
        self.project = QgsProject.instance()
        self.project.clear()
        self.crs = QgsCoordinateReferenceSystem.fromEpsgId(31983)
        arcs_base = [_arc(1, 0.0, 1000.0), _arc(2, 1000.0, 2000.0)]
        arcs_prop = [_arc(1, 0.0, 1000.0), _arc(3, 2000.0, 3000.0)]
        (self.camadas, self.cenarios, self.ind_b, self.ind_p,
         self.linhas) = montar_cenarios(
            arcs_base, [500.0, 300.0], arcs_prop, [1200.0, 100.0],
            self.crs, self.project)

    def tearDown(self):
        self.project.clear()

    def _criar(self, nome='Cenários', top_n=20):
        return criar_layout_cenarios(
            self.project, nome, self.camadas, self.cenarios,
            self.ind_b, self.ind_p, self.linhas, top_n)

    @staticmethod
    def _tabelas(layout):
        return [m for m in layout.multiFrames()
                if isinstance(m, QgsLayoutItemManualTable)]

    def test_cinco_paginas_e_gerenciador(self):
        layout = self._criar()
        self.assertEqual(layout.pageCollection().pageCount(), 5)
        self.assertIs(self.project.layoutManager().layoutByName('Cenários'),
                      layout)
        pag = layout.pageCollection().page(0)
        self.assertAlmostEqual(pag.pageSize().width(), 297.0)
        self.assertAlmostEqual(pag.pageSize().height(), 210.0)

    def test_metadados_de_k_e_classes_na_folha_1(self):
        """Com K e classes no meta, a caixa do cenário os mostra; sem, não (issue #4)."""
        from qgis.core import QgsLayoutItemLabel
        def textos(layout):
            return '\n'.join(i.text() for i in layout.items()
                             if isinstance(i, QgsLayoutItemLabel))
        self.assertNotIn('Peak-hour factor K', textos(self._criar('sem')))
        self.cenarios['base']['meta'].update(
            {'unidade_matriz': 'veh/day (AADT)', 'fator_k': 0.1,
             'classes': 'Matriz_L:1;Matriz_P_I:2'})
        texto = textos(self._criar('com'))
        self.assertIn('Peak-hour factor K: 0.1', texto)
        self.assertIn('Matriz_L:1;Matriz_P_I:2', texto)
        self.assertIn('veh/day (AADT)', texto)
        layout = self.project.layoutManager().layoutByName('com')
        self.assertEqual(layout.pageCollection().pageCount(), 5)

    def test_metadados_de_d_e_fator_conversao_na_folha_1(self):
        """Com fator_d e fator_conversao no meta, a caixa os mostra; sem, não (issue #7)."""
        from qgis.core import QgsLayoutItemLabel

        def textos(layout):
            return '\n'.join(i.text() for i in layout.items()
                             if isinstance(i, QgsLayoutItemLabel))

        sem = textos(self._criar('sem_d'))
        self.assertNotIn('Directional factor D', sem)
        self.assertNotIn('Total conversion factor', sem)

        self.cenarios['base']['meta'].update({
            'unidade_matriz': 'veh/day (AADT)',
            'fator_k': 0.1,
            'fator_d': 0.6,
            'fator_conversao': 0.06,
        })
        texto = textos(self._criar('com_d'))
        self.assertIn(
            'Directional factor D: {}'.format(QLocale().toString(0.6, 'g', 4)),
            texto,
        )
        self.assertIn(
            'Total conversion factor: {}'.format(QLocale().toString(0.06, 'g', 4)),
            texto,
        )
        layout = self.project.layoutManager().layoutByName('com_d')
        self.assertEqual(layout.pageCollection().pageCount(), 5)

    def test_unidade_capacidade_diaria_horaria_e_mista_na_folha_1(self):
        """Capacity unit e notas na folha 1: diário, horário, ausente e unidades diferentes."""
        from qgis.core import QgsLayoutItemLabel

        def textos(layout):
            return '\n'.join(i.text() for i in layout.items()
                             if isinstance(i, QgsLayoutItemLabel))

        nota_hora = 'Volumes are in the unit of the OD matrix (peak-hour veh/h).'
        nota_dia = 'Volumes are in veh/day (AADT).'

        # Sem a chave: texto antigo inalterado, sem extra de unidade e sem aviso
        sem = textos(self._criar('cap_sem'))
        self.assertNotIn('Capacity unit:', sem)
        self.assertIn(nota_hora, sem)
        self.assertNotIn(nota_dia, sem)
        self.assertNotIn('not comparable', sem)

        # Modo horário ('hora' e 'veh/h'): extra veh/h, texto antigo, sem aviso
        for val_h in ('hora', 'veh/h'):
            self.cenarios['base']['meta']['unidade_capacidade'] = val_h
            self.cenarios['proposto']['meta']['unidade_capacidade'] = val_h
            txt_h = textos(self._criar(f'cap_h_{val_h}'))
            self.assertIn('Capacity unit: veh/h', txt_h)
            self.assertIn(nota_hora, txt_h)
            self.assertNotIn(nota_dia, txt_h)
            self.assertNotIn('not comparable', txt_h)

        # Modo diário ('dia' e 'veh/day'): extra veh/day (AADT), nota diária, sem aviso
        for val_d in ('dia', 'veh/day'):
            self.cenarios['base']['meta']['unidade_capacidade'] = val_d
            self.cenarios['proposto']['meta']['unidade_capacidade'] = val_d
            txt_d = textos(self._criar(f'cap_d_{val_d}'))
            self.assertIn('Capacity unit: veh/day (AADT)', txt_d)
            self.assertIn(nota_dia, txt_d)
            self.assertNotIn(nota_hora, txt_d)
            self.assertNotIn('not comparable', txt_d)

        # Unidades diferentes (base diário × proposto horário): nota diária + aviso
        for val_b, val_p in (('dia', 'hora'), ('veh/day', 'veh/h')):
            self.cenarios['base']['meta']['unidade_capacidade'] = val_b
            self.cenarios['proposto']['meta']['unidade_capacidade'] = val_p
            txt_mix = textos(self._criar(f'cap_mix_{val_b}'))
            self.assertIn('Capacity unit: veh/day (AADT)', txt_mix)
            self.assertIn('Capacity unit: veh/h', txt_mix)
            self.assertIn(nota_dia, txt_mix)
            self.assertIn('not comparable', txt_mix)

        # Base diário × proposto legado (sem a chave): também avisa
        self.cenarios['base']['meta']['unidade_capacidade'] = 'dia'
        self.cenarios['proposto']['meta'].pop('unidade_capacidade', None)
        txt_leg = textos(self._criar('cap_leg'))
        self.assertIn(nota_dia, txt_leg)
        self.assertIn('not comparable', txt_leg)

    def test_chamar_de_novo_substitui(self):
        self._criar()
        layout2 = self._criar()
        nomes = [l.name() for l in self.project.layoutManager().layouts()]
        self.assertEqual(nomes.count('Cenários'), 1)
        self.assertIs(self.project.layoutManager().layoutByName('Cenários'),
                      layout2)

    def test_folha_2_dois_mapas_mesma_extensao(self):
        layout = self._criar()
        mapas = [i for i in layout.items() if isinstance(i, QgsLayoutItemMap)]
        # folha 2 tem dois mapas; no total: 2 + 1 (folha 3) + 1 (folha 4)
        self.assertEqual(len(mapas), 4)
        y2 = layout.pageCollection().page(1).pos().y()
        y3 = layout.pageCollection().page(2).pos().y()
        folha2 = [m for m in mapas if y2 <= m.pos().y() < y3]
        self.assertEqual(len(folha2), 2)
        e0, e1 = folha2[0].extent(), folha2[1].extent()
        self.assertAlmostEqual(e0.xMinimum(), e1.xMinimum(), places=6)
        self.assertAlmostEqual(e0.xMaximum(), e1.xMaximum(), places=6)
        self.assertAlmostEqual(e0.yMinimum(), e1.yMinimum(), places=6)
        self.assertAlmostEqual(e0.yMaximum(), e1.yMaximum(), places=6)
        for m in folha2:
            self.assertTrue(m.keepLayerSet())
            self.assertEqual(len(m.layers()), 1)

    def test_tabelas(self):
        layout = self._criar(top_n=2)
        tabelas = self._tabelas(layout)
        # indicadores, LOS, resumo de mudanças, maiores variações
        self.assertEqual(len(tabelas), 4)
        self.assertEqual(len(tabelas[0].tableContents()), 7)
        self.assertEqual(len(tabelas[-1].tableContents()), 2)

    def test_top_n_maior_que_linhas(self):
        layout = self._criar(top_n=40)
        # 3 arcos na comparação
        self.assertEqual(len(self._tabelas(layout)[-1].tableContents()),
                         min(40, len(self.linhas)))

    def test_exporta_pdf(self):
        layout = self._criar()
        with tempfile.TemporaryDirectory() as tmp:
            destino = os.path.join(tmp, 'layout.pdf')
            resultado = QgsLayoutExporter(layout).exportToPdf(
                destino, QgsLayoutExporter.PdfExportSettings())
            self.assertEqual(resultado, QgsLayoutExporter.Success)
            self.assertGreater(os.path.getsize(destino), 0)

    def test_rotulos_traduzidos(self):
        rot = rotulos_traduzidos()
        self.assertEqual(set(rot), {'New link', 'Removed link', 'No change',
                                    'Worse LOS', 'Better LOS', 'Same LOS'})

    def test_numeros_seguem_o_locale(self):
        antigo = QLocale()
        try:
            QLocale.setDefault(QLocale('pt_BR'))
            self.assertEqual(scenario_layout._num(1246.0, 1), '1.246,0')
            self.assertEqual(scenario_layout._delta(-1246.04, 1), '-1.246,0')
            self.assertEqual(scenario_layout._delta(5.0, 1), '+5,0')
            self.assertEqual(scenario_layout._pct(12.34), '+12,3%')
            self.assertEqual(scenario_layout._num(None), '—')
            QLocale.setDefault(QLocale('en_US'))
            self.assertEqual(scenario_layout._num(1246.0, 1), '1,246.0')
        finally:
            QLocale.setDefault(antigo)

    def test_versao_do_metadata(self):
        self.assertRegex(scenario_layout._versao_plugin(), r'^\d+\.\d+\.\d+')


if __name__ == '__main__':
    unittest.main()
