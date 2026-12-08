# coding=utf-8
"""Testes das camadas de cenário (outputs.py): registros, resumo, comparação e estilos."""

import unittest
from qgis.PyQt import sip
from test.utilities import get_qgis_app

# Inicializa ambiente QGIS
QGIS_APP = get_qgis_app()

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsRuleBasedRenderer,
    QgsCategorizedSymbolRenderer,
    NULL,
)

from desire_lines.traffic.network import Arc
from desire_lines.traffic.scenarios import comparar, indicadores
from desire_lines.traffic.outputs import (
    flows_to_layer,
    CAMPOS_REGISTRO,
    registros_da_camada,
    resumo_to_layer,
    ler_resumo,
    comparacao_to_layer,
    apply_delta_style,
    apply_vc_style,
    apply_los_change_style,
)


def _arc(link_id, sentido, x0, x1, capacity=1000.0, scope='rodoviario'):
    """Arco sintético horizontal de 1000 m."""
    return Arc(
        arc_id=(link_id, sentido),
        link_id=link_id,
        from_node=(x0, 0.0),
        to_node=(x1, 0.0),
        length=1000.0,
        t0=0.6,
        capacity=capacity,
        scope=scope,
        params={'lanes': 1, 'vel_livre': 100.0},
        sources={},
        geometry=[(x0, 0.0), (x1, 0.0)],
        forward=(sentido == 'fw'),
    )


class TestScenarioOutputs(unittest.TestCase):

    def setUp(self):
        self.crs = QgsCoordinateReferenceSystem.fromEpsgId(31983)
        self.arcs_base = [_arc(1, 'fw', 0.0, 1000.0), _arc(2, 'fw', 1000.0, 2000.0)]
        # proposto: arco 2 removido, arco 3 novo
        self.arcs_prop = [_arc(1, 'fw', 0.0, 1000.0), _arc(3, 'fw', 2000.0, 3000.0)]
        self.layer_base = flows_to_layer(
            self.arcs_base, [500.0, 300.0], stats={'metodo': 'fw'}, crs=self.crs)
        self.layer_prop = flows_to_layer(
            self.arcs_prop, [1200.0, 100.0], stats={'metodo': 'fw'}, crs=self.crs)

    def _comparacao(self):
        rb, gb = registros_da_camada(self.layer_base)
        rp, gp = registros_da_camada(self.layer_prop)
        linhas = comparar(rb, rp)
        return linhas, comparacao_to_layer(linhas, gb, gp, self.crs, 'cmp')

    def test_ida_e_volta_registros(self):
        regs, geoms = registros_da_camada(self.layer_base)
        self.assertEqual(len(regs), 2)
        self.assertEqual(set(regs[0]), set(CAMPOS_REGISTRO))
        self.assertEqual(regs[0]['arc_id'], "(1, 'fw')")
        self.assertAlmostEqual(regs[0]['volume'], 500.0)
        self.assertAlmostEqual(regs[0]['vc'], 0.5)
        self.assertEqual(regs[0]['los'], 'B')
        self.assertAlmostEqual(regs[0]['comp_m'], 1000.0)
        self.assertEqual(regs[0]['escopo'], 'rodoviario')
        self.assertEqual(set(geoms), {"(1, 'fw')", "(2, 'fw')"})
        self.assertAlmostEqual(geoms["(1, 'fw')"].length(), 1000.0)

    def test_campo_faltando_levanta(self):
        self.layer_base.dataProvider().deleteAttributes(
            [self.layer_base.fields().indexOf('vc')])
        self.layer_base.updateFields()
        with self.assertRaises(ValueError) as cm:
            registros_da_camada(self.layer_base)
        self.assertIn('vc', str(cm.exception))

    def test_comparacao_to_layer(self):
        linhas, layer = self._comparacao()
        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), 3)
        feats = {f['arc_id']: f for f in layer.getFeatures()}
        self.assertEqual(feats["(1, 'fw')"]['status'], 'ambos')
        self.assertEqual(feats["(2, 'fw')"]['status'], 'so_base')
        self.assertEqual(feats["(3, 'fw')"]['status'], 'so_proposto')
        removido = feats["(2, 'fw')"]
        # geometria do arco removido vem da base
        self.assertFalse(removido.geometry().isNull())
        self.assertAlmostEqual(removido.geometry().boundingBox().xMinimum(), 1000.0)
        # None vira NULL
        self.assertEqual(removido['vc_prop'], NULL)
        self.assertEqual(removido['dvc'], NULL)
        self.assertEqual(removido['dvol_pct'], NULL)
        self.assertAlmostEqual(feats["(1, 'fw')"]['dvol'], 700.0)
        self.assertEqual(feats["(1, 'fw')"]['mudanca_los'], 'piorou')
        self.assertEqual(feats["(3, 'fw')"]['mudanca_los'], 'novo')

    def _assert_regras_do_cpp(self, layer):
        """Nenhuma Rule pode ser wrapper criado em Python (heap, QGIS 3.34)."""
        raiz = layer.renderer().rootRule()
        self.assertFalse(sip.ispycreated(raiz))
        regras = raiz.children()
        self.assertTrue(regras)
        for r in regras:
            self.assertFalse(sip.ispycreated(r))

    def test_regras_nao_criadas_em_python(self):
        _, layer = self._comparacao()
        apply_delta_style(layer)
        self._assert_regras_do_cpp(layer)
        rb, gb = registros_da_camada(self.layer_base)
        layer0 = comparacao_to_layer(comparar(rb, rb), gb, gb, self.crs, 'cmp0')
        apply_delta_style(layer0)
        self._assert_regras_do_cpp(layer0)
        apply_vc_style(self.layer_base)
        self._assert_regras_do_cpp(self.layer_base)

    def test_apply_delta_style_classes(self):
        _, layer = self._comparacao()
        apply_delta_style(layer)
        renderer = layer.renderer()
        self.assertIsInstance(renderer, QgsRuleBasedRenderer)
        regras = renderer.rootRule().children()
        # novo + removido + 5 classes
        self.assertEqual(len(regras), 7)
        rotulos = [r.label() for r in regras]
        self.assertEqual(rotulos[0], 'New link')
        self.assertEqual(rotulos[1], 'Removed link')
        # M = 700 -> limites -700, -350, -70, 70, 350, 700
        self.assertEqual(rotulos[2], '-700 to -350')
        self.assertEqual(rotulos[3], '-350 to -70')
        self.assertEqual(rotulos[4], '-70 to +70')
        self.assertEqual(rotulos[5], '+70 to +350')
        self.assertEqual(rotulos[6], '+350 to +700')

    def test_apply_delta_style_sem_variacao(self):
        rb, gb = registros_da_camada(self.layer_base)
        linhas = comparar(rb, rb)
        layer = comparacao_to_layer(linhas, gb, gb, self.crs, 'cmp0')
        apply_delta_style(layer)
        regras = layer.renderer().rootRule().children()
        self.assertEqual(len(regras), 3)
        self.assertEqual(regras[2].label(), 'No change')

    def test_apply_los_change_style(self):
        _, layer = self._comparacao()
        apply_los_change_style(layer)
        renderer = layer.renderer()
        self.assertIsInstance(renderer, QgsCategorizedSymbolRenderer)
        self.assertEqual(renderer.classAttribute(), 'mudanca_los')
        valores = [c.value() for c in renderer.categories()]
        self.assertEqual(valores, ['piorou', 'melhorou', 'igual', 'novo', 'removido'])

    def test_estilos_com_rotulos_traduzidos(self):
        rotulos = {
            'New link': 'Trecho novo', 'Removed link': 'Trecho removido',
            'No change': 'Sem mudança', 'Worse LOS': 'NS pior',
            'Better LOS': 'NS melhor', 'Same LOS': 'NS igual',
        }
        _, layer = self._comparacao()
        apply_delta_style(layer, rotulos)
        regras = layer.renderer().rootRule().children()
        self.assertEqual(regras[0].label(), 'Trecho novo')
        self.assertEqual(regras[1].label(), 'Trecho removido')
        # rótulos numéricos não mudam
        self.assertEqual(regras[2].label(), '-700 to -350')
        rb, gb = registros_da_camada(self.layer_base)
        layer0 = comparacao_to_layer(comparar(rb, rb), gb, gb, self.crs, 'cmp0')
        apply_delta_style(layer0, rotulos)
        self.assertEqual(layer0.renderer().rootRule().children()[2].label(),
                         'Sem mudança')
        apply_los_change_style(layer, rotulos)
        rot = [c.label() for c in layer.renderer().categories()]
        self.assertEqual(rot, ['NS pior', 'NS melhor', 'NS igual',
                               'Trecho novo', 'Trecho removido'])
        # dict parcial: o que falta fica em inglês
        apply_los_change_style(layer, {'Worse LOS': 'X'})
        rot = [c.label() for c in layer.renderer().categories()]
        self.assertEqual(rot[0], 'X')
        self.assertEqual(rot[1], 'Better LOS')

    def test_resumo_ida_e_volta(self):
        regs, _ = registros_da_camada(self.layer_base)
        ind = indicadores(regs)
        stats = {'metodo': 'fw', 'iteracoes': 50, 'gap': 0.0123}
        layer = resumo_to_layer(ind, stats, 'base', 'alocacao_fw_base')
        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'alocacao_fw_base_resumo')
        meta = ler_resumo(layer)
        self.assertAlmostEqual(meta['veic_km'], ind['veic_km'])
        self.assertAlmostEqual(meta['veic_h'], ind['veic_h'])
        self.assertAlmostEqual(meta['vel_media_kmh'], ind['vel_media_kmh'])
        self.assertEqual(meta['metodo'], 'fw')
        self.assertEqual(meta['iteracoes'], 50.0)
        self.assertAlmostEqual(meta['gap'], 0.0123)
        self.assertEqual(meta['cenario'], 'base')
        self.assertEqual(meta['camada'], 'alocacao_fw_base')
        self.assertRegex(meta['data'], r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$')

    def test_resumo_gap_e_vel_nulos(self):
        ind = indicadores([])
        layer = resumo_to_layer(ind, {'metodo': 'aon', 'iteracoes': 1, 'gap': None},
                                '', 'alocacao_aon')
        meta = ler_resumo(layer)
        self.assertIsNone(meta['gap'])
        self.assertIsNone(meta['vel_media_kmh'])
        self.assertEqual(meta['metodo'], 'aon')


if __name__ == '__main__':
    unittest.main()
