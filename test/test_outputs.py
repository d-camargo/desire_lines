# coding=utf-8
"""Testes unitários para o módulo de saídas (outputs.py)."""

import unittest
from test.utilities import get_qgis_app

# Inicializa ambiente QGIS
QGIS_APP = get_qgis_app()

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsRuleBasedRenderer,
    QgsCategorizedSymbolRenderer,
    QgsGraduatedSymbolRenderer,
    QgsGeometry,
    QgsPointXY,
    QgsWkbTypes,
    NULL,
)
from qgis.PyQt.QtCore import QVariant
try:
    from qgis.PyQt.QtCore import QMetaType
except ImportError:
    QMetaType = None

from desire_lines import ui_common
from desire_lines.traffic.network import Arc, CONNECTOR_LINK_ID, MOVIMENTO_SCOPE
from desire_lines.traffic import outputs as outputs_mod
from desire_lines.traffic.outputs import (
    flows_to_layer,
    apply_vc_style,
    calibration_to_layer,
    apply_geh_style,
    provenance_summary,
    registros_da_camada,
    resumo_to_layer,
    ler_resumo,
    skims_to_layer,
    select_link_to_layer,
    select_link_matrix_to_layer,
    gravity_matrix_to_layer,
    desire_lines_to_layer,
    atraso_intersecoes_veic_h,
    movimentos_to_layer,
)
from desire_lines.traffic.scenarios import indicadores


class TestOutputsModule(unittest.TestCase):
    """Testes unitários do módulo outputs.py."""

    def setUp(self):
        """Prepara arcos fictícios para os testes."""
        self.arc1 = Arc(
            arc_id=(10, 'fw'),
            link_id=10,
            from_node=(0.0, 0.0),
            to_node=(1000.0, 0.0),
            length=1000.0,
            t0=0.6,  # 0.6 minutos = 0.01h (1 km a 100 km/h)
            capacity=1000.0,
            scope='rodoviario',
            params={'lanes': 1, 'vel_livre': 100.0},
            sources={'terreno': 'oficial', 'vel_livre': 'usuario'},
            geometry=[(0.0, 0.0), (1000.0, 0.0)],
            forward=True,
        )
        self.arc2 = Arc(
            arc_id=(10, 'bw'),
            link_id=10,
            from_node=(1000.0, 0.0),
            to_node=(0.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='urbano',
            params={'lanes': 1, 'vel_livre': 100.0},
            sources={'terreno': 'padrao'},
            geometry=[(1000.0, 0.0), (0.0, 0.0)],
            forward=False,
        )
        self.arcs = [self.arc1, self.arc2]
        self.crs = QgsCoordinateReferenceSystem.fromEpsgId(31983)

    def test_flows_to_layer_aon(self):
        """Testa criação de camada para alocação AoN."""
        fluxos = [500.0, 0.0]
        stats = {'metodo': 'aon'}
        layer = flows_to_layer(self.arcs, fluxos, stats=stats, crs=self.crs)

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'alocacao_aon')
        self.assertEqual(layer.featureCount(), 2)

        # Campos esperados
        field_names = [f.name() for f in layer.fields()]
        expected_fields = [
            'arc_id', 'link_id', 'tipo', 'sentido', 'faixas', 'comp_m', 'vel_livre',
            'capacidade', 'volume', 'vc', 'los', 'tempo_h', 'atraso_h',
            'metodo', 'escopo', 'src_terreno', 'src_vel_livre'
        ]
        for ef in expected_fields:
            self.assertIn(ef, field_names)

        # Validação das feições
        feats = list(layer.getFeatures())
        f1 = feats[0]
        self.assertEqual(f1['arc_id'], "(10, 'fw')")
        self.assertEqual(f1['tipo'], 'link')
        self.assertEqual(f1['volume'], 500.0)
        self.assertEqual(f1['capacidade'], 1000.0)
        self.assertAlmostEqual(f1['vc'], 0.5)
        self.assertEqual(f1['los'], 'B')
        self.assertEqual(f1['metodo'], 'aon')
        self.assertEqual(f1['escopo'], 'rodoviario')

        f2 = feats[1]
        self.assertEqual(f2['tipo'], 'link')
        self.assertEqual(f2['volume'], 0.0)
        self.assertAlmostEqual(f2['vc'], 0.0)
        self.assertEqual(f2['los'], 'A')

    def test_complementar_contado_e_gravado_em_src(self):
        """Origem 'complementar' entra no resumo e nos campos src_* (D4)."""
        self.arc1.sources = {'lanes': 'complementar', 'vel_livre': 'complementar',
                             'terreno': 'oficial'}
        self.arc2.sources = {'lanes': 'usuario', 'terreno': 'padrao'}
        resumo = provenance_summary(self.arcs)
        self.assertEqual(resumo, {'oficial': 1, 'complementar': 2, 'padrao': 1, 'usuario': 1})
        layer = flows_to_layer(self.arcs, [0.0, 0.0], stats={'metodo': 'aon'}, crs=self.crs)
        f1, f2 = list(layer.getFeatures())
        self.assertEqual(f1['src_lanes'], 'complementar')
        self.assertEqual(f1['src_vel_livre'], 'complementar')
        self.assertEqual(f2['src_lanes'], 'usuario')

    def test_flows_to_layer_msa(self):
        """Testa criação de camada para alocação MSA."""
        fluxos = [1200.0, 800.0]
        stats = {'metodo': 'msa'}
        layer = flows_to_layer(self.arcs, fluxos, stats=stats, crs=self.crs)

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'alocacao_msa')

        feats = list(layer.getFeatures())
        f1 = feats[0]
        self.assertEqual(f1['tipo'], 'link')
        self.assertEqual(f1['volume'], 1200.0)
        self.assertAlmostEqual(f1['vc'], 1.2)
        self.assertEqual(f1['los'], 'F')
        self.assertEqual(f1['metodo'], 'msa')

    def test_tipo_values(self):
        """Testa que conectores não são publicados e que a ordem de fluxos é preservada."""
        arc_normal = Arc(
            arc_id=(10, 'fw'),
            link_id=10,
            from_node=(0.0, 0.0),
            to_node=(1000.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='rodoviario',
            params={},
            sources={},
            geometry=[(0.0, 0.0), (1000.0, 0.0)],
        )
        arc_conn = Arc(
            arc_id=('conector-Z1', 'fw'),
            link_id=CONNECTOR_LINK_ID,
            from_node=(0.0, 0.0),
            to_node=(100.0, 0.0),
            length=100.0,
            t0=0.03,
            capacity=99999.0,
            scope=CONNECTOR_LINK_ID,
            params={},
            sources={},
            geometry=[(0.0, 0.0), (100.0, 0.0)],
        )
        arc_split = Arc(
            arc_id=(10, 'fw', 0),
            link_id=10,
            from_node=(0.0, 0.0),
            to_node=(500.0, 0.0),
            length=500.0,
            t0=0.3,
            capacity=1000.0,
            scope='rodoviario',
            params={},
            sources={},
            geometry=[(0.0, 0.0), (500.0, 0.0)],
        )
        layer = flows_to_layer([arc_normal, arc_conn, arc_split], [100.0, 0.0, 50.0], crs=self.crs)
        feats = list(layer.getFeatures())
        self.assertEqual(len(feats), 2)
        for f in feats:
            self.assertNotEqual(f['tipo'], 'conector')
            self.assertNotEqual(f['escopo'], 'conector')
            self.assertNotEqual(f['link_id'], 'conector')
        self.assertEqual(feats[0]['tipo'], 'link')
        self.assertEqual(feats[0]['volume'], 100.0)
        self.assertEqual(feats[1]['tipo'], 'link_dividido')
        self.assertEqual(feats[1]['volume'], 50.0)

    def test_link_id_integer(self):
        """Testa que link_id numérico gera campo de inteiro 64 bits e valor int."""
        arc = Arc(
            arc_id=(10, 'fw'),
            link_id=10,
            from_node=(0.0, 0.0),
            to_node=(1000.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='rodoviario',
            params={},
            sources={},
            geometry=[(0.0, 0.0), (1000.0, 0.0)],
        )
        layer = flows_to_layer([arc], [100.0], crs=self.crs)
        field = layer.fields().field('link_id')

        expected_types = [QVariant.LongLong]
        if hasattr(QMetaType, 'Type') and hasattr(QMetaType.Type, 'LongLong'):
            expected_types.append(QMetaType.Type.LongLong)
        self.assertIn(field.type(), expected_types)

        feat = next(layer.getFeatures())
        self.assertEqual(feat['link_id'], 10)
        self.assertIsInstance(feat['link_id'], int)
        self.assertNotIsInstance(feat['link_id'], bool)

    def test_link_id_string_fallback(self):
        """Testa que link_id não-numérico mantém campo String e valor original."""
        arc = Arc(
            arc_id=('L1', 'fw'),
            link_id='L1',
            from_node=(0.0, 0.0),
            to_node=(1000.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='rodoviario',
            params={},
            sources={},
            geometry=[(0.0, 0.0), (1000.0, 0.0)],
        )
        layer = flows_to_layer([arc], [100.0], crs=self.crs)
        field = layer.fields().field('link_id')

        expected_types = [QVariant.String]
        if hasattr(QMetaType, 'Type') and hasattr(QMetaType.Type, 'QString'):
            expected_types.append(QMetaType.Type.QString)
        self.assertIn(field.type(), expected_types)

        feat = next(layer.getFeatures())
        self.assertEqual(feat['link_id'], 'L1')
        self.assertIsInstance(feat['link_id'], str)

    def test_apply_vc_style(self):
        """Testa aplicação da simbologia baseada em regras por classes de v/c (D2)."""
        fluxos = [500.0, 1200.0]
        stats = {'metodo': 'msa'}
        layer = flows_to_layer(self.arcs, fluxos, stats=stats, crs=self.crs)

        apply_vc_style(layer)
        renderer = layer.renderer()

        self.assertIsInstance(renderer, QgsRuleBasedRenderer)
        root_rule = renderer.rootRule()
        children = root_rule.children()
        # 6 faixas v/c (sem regra de conector, D2)
        self.assertEqual(len(children), 6)

        for r in children:
            self.assertNotIn('conector', r.filterExpression())

        labels = [r.label() for r in children]
        expected_prefixes = ['A', 'B', 'C', 'D', 'E', 'F']
        for prefix, label in zip(expected_prefixes, labels):
            self.assertTrue(label.startswith(prefix))
        self.assertIn('A (<= 0.35)', labels[0])
        self.assertIn('F (> 1.00)', labels[-1])

    def test_calibration_to_layer_three_results(self):
        """(a) 3 resultados viram 3 feições com os campos e valores certos, e geh nulo no sem_link."""
        resultados = [
            {
                'posto': 'P01',
                'contagem': 500.0,
                'modelado': 520.0,
                'fator': 1.0,
                'dif': 20.0,
                'dif_pct': 4.0,
                'geh': 0.88,
                'faixa': 'A',
                'link_id': '101',
                'dist_m': 15.0,
                'geometry': QgsGeometry.fromPointXY(QgsPointXY(100.0, 200.0)),
            },
            {
                'posto': 'P02',
                'contagem': 1000.0,
                'modelado': 700.0,
                'fator': 1.0,
                'dif': -300.0,
                'dif_pct': -30.0,
                'geh': 10.29,
                'faixa': 'C',
                'link_id': '102',
                'dist_m': 25.0,
                'geometry': QgsGeometry.fromPointXY(QgsPointXY(300.0, 400.0)),
            },
            {
                'posto': 'P03',
                'contagem': 800.0,
                'modelado': 0.0,
                'fator': 1.0,
                'dif': -800.0,
                'dif_pct': -100.0,
                'geh': None,
                'faixa': 'sem_link',
                'link_id': None,
                'dist_m': None,
                'geometry': QgsGeometry.fromPointXY(QgsPointXY(500.0, 600.0)),
            },
        ]
        layer = calibration_to_layer(resultados, crs=self.crs)

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'calibracao_geh')
        self.assertEqual(layer.featureCount(), 3)

        field_names = [f.name() for f in layer.fields()]
        expected_fields = [
            'posto', 'contagem', 'modelado', 'fator', 'dif', 'dif_pct',
            'geh', 'faixa', 'link_id', 'dist_m'
        ]
        for ef in expected_fields:
            self.assertIn(ef, field_names)

        feats = list(layer.getFeatures())
        self.assertEqual(len(feats), 3)

        f1, f2, f3 = feats[0], feats[1], feats[2]

        self.assertEqual(f1['posto'], 'P01')
        self.assertAlmostEqual(f1['contagem'], 500.0)
        self.assertAlmostEqual(f1['modelado'], 520.0)
        self.assertAlmostEqual(f1['fator'], 1.0)
        self.assertAlmostEqual(f1['dif'], 20.0)
        self.assertAlmostEqual(f1['dif_pct'], 4.0)
        self.assertAlmostEqual(f1['geh'], 0.88, places=2)
        self.assertEqual(f1['faixa'], 'A')
        self.assertEqual(f1['link_id'], '101')
        self.assertAlmostEqual(f1['dist_m'], 15.0)

        self.assertEqual(f2['posto'], 'P02')
        self.assertEqual(f2['faixa'], 'C')
        self.assertAlmostEqual(f2['geh'], 10.29, places=2)

        self.assertEqual(f3['posto'], 'P03')
        self.assertEqual(f3['faixa'], 'sem_link')
        self.assertEqual(f3['geh'], NULL)
        self.assertEqual(f3['link_id'], NULL)
        self.assertEqual(f3['dist_m'], NULL)

    def test_apply_geh_style_five_categories(self):
        """(b) o renderer tem 5 categorias com os valores A, B, C, D e sem_link."""
        layer = calibration_to_layer([], crs=self.crs)
        apply_geh_style(layer)

        renderer = layer.renderer()
        self.assertIsInstance(renderer, QgsCategorizedSymbolRenderer)
        self.assertEqual(renderer.classAttribute(), 'faixa')

        categories = renderer.categories()
        self.assertEqual(len(categories), 5)
        cat_values = [c.value() for c in categories]
        self.assertEqual(cat_values, ['A', 'B', 'C', 'D', 'sem_link'])

    def test_calibration_to_layer_empty_is_valid(self):
        """(c) a camada vazia é válida."""
        layer = calibration_to_layer([], crs=self.crs)
        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), 0)

        field_names = [f.name() for f in layer.fields()]
        expected_fields = [
            'posto', 'contagem', 'modelado', 'fator', 'dif', 'dif_pct',
            'geh', 'faixa', 'link_id', 'dist_m'
        ]
        for ef in expected_fields:
            self.assertIn(ef, field_names)

    def test_resumo_theta_e_theta_origem(self):
        """theta (numérico) e theta_origem (texto) gravados no resumo SUE quando presentes."""
        for theta, origem in ((0.5, 'padrao'), (0.25, 'usuario')):
            stats = {
                'metodo': 'sue',
                'iteracoes': 10,
                'gap': 0.001,
                'theta': theta,
                'theta_origem': origem,
            }
            layer = resumo_to_layer({}, stats, 'base', 'alocacao_sue')
            feats = list(layer.getFeatures())
            chaves = [f['chave'] for f in feats]
            linhas = {f['chave']: (f['valor'], f['texto']) for f in feats}

            self.assertIn('theta', linhas)
            self.assertIn('theta_origem', linhas)
            self.assertEqual(chaves.index('theta_origem'), chaves.index('theta') + 1)
            self.assertAlmostEqual(linhas['theta'][0], theta)
            self.assertEqual(linhas['theta'][1], NULL)
            self.assertEqual(linhas['theta_origem'][0], NULL)
            self.assertEqual(linhas['theta_origem'][1], origem)

            meta = ler_resumo(layer)
            self.assertAlmostEqual(meta['theta'], theta)
            self.assertEqual(meta['theta_origem'], origem)

        sem = ler_resumo(resumo_to_layer({}, {'metodo': 'msa'}, 'base', 'x'))
        self.assertNotIn('theta', sem)
        self.assertNotIn('theta_origem', sem)

        com_none = ler_resumo(resumo_to_layer(
            {},
            {'metodo': 'sue', 'theta': None, 'theta_origem': None},
            'base', 'x',
        ))
        self.assertNotIn('theta', com_none)
        self.assertNotIn('theta_origem', com_none)


class TestCamadaMulticlasse(unittest.TestCase):
    """Campos por classe na camada de saída (issue #4)."""

    def setUp(self):
        self.arcs = [Arc((1, 'fw'), 1, (0.0, 0.0), (1000.0, 0.0), 1000.0, 0.6, 1000.0,
                         'rodoviario', {'lanes': 1}, {}, [(0.0, 0.0), (1000.0, 0.0)], True),
                     Arc((1, 'bw'), 1, (1000.0, 0.0), (0.0, 0.0), 1000.0, 0.6, 1000.0,
                         'rodoviario', {'lanes': 1}, {}, [(1000.0, 0.0), (0.0, 0.0)], False)]
        self.stats = {
            'metodo': 'bfw',
            'classes': [('Matriz_L', 1.0, False), ('Matriz P I', 2.0, True)],
            'fluxos_classe': {'Matriz_L': [300.0, 0.0], 'Matriz P I': [100.0, 0.0]},
        }

    def test_campos_e_valores(self):
        from desire_lines.traffic.assignment import bpr_time
        layer = flows_to_layer(self.arcs, [500.0, 0.0], stats=self.stats)
        nomes = [f.name() for f in layer.fields()]
        for campo in ('vol_matriz_l', 'vol_matriz_p_i', 'volume_ucp', 'pct_pesados_mod'):
            self.assertIn(campo, nomes)
        f1, f2 = list(layer.getFeatures())
        self.assertAlmostEqual(f1['volume'], 400.0)
        self.assertAlmostEqual(f1['volume_ucp'], 500.0)
        self.assertAlmostEqual(f1['vol_matriz_l'], 300.0)
        self.assertAlmostEqual(f1['vol_matriz_p_i'], 100.0)
        self.assertAlmostEqual(f1['pct_pesados_mod'], 25.0)
        self.assertAlmostEqual(f1['vc'], 0.5)
        esperado = bpr_time(0.6, 500.0, 1000.0) / 60.0
        self.assertAlmostEqual(f1['tempo_h'], esperado)
        self.assertAlmostEqual(f1['atraso_h'], esperado - 0.01)
        self.assertEqual(f2['pct_pesados_mod'], NULL)
        self.assertAlmostEqual(f2['volume'], 0.0)

    def test_sem_classes_camada_identica(self):
        base = flows_to_layer(self.arcs, [500.0, 0.0], stats={'metodo': 'bfw'})
        nomes = [f.name() for f in base.fields()]
        self.assertNotIn('volume_ucp', nomes)
        self.assertFalse([n for n in nomes if n.startswith('vol_')])

    def test_resumo_e_registros(self):
        from desire_lines.traffic.outputs import resumo_to_layer, ler_resumo, registros_da_camada
        stats = dict(self.stats, unidade_matriz='veh/day (AADT)', fator_k=0.1, gap=0.0, iteracoes=3)
        meta = ler_resumo(resumo_to_layer({}, stats, 'base', 'alocacao_bfw'))
        self.assertEqual(meta['unidade_matriz'], 'veh/day (AADT)')
        self.assertAlmostEqual(meta['fator_k'], 0.1)
        self.assertEqual(meta['classes'], 'Matriz_L:1;Matriz P I:2')
        sem = ler_resumo(resumo_to_layer({}, {'metodo': 'msa'}, 'base', 'x'))
        self.assertNotIn('fator_k', sem)
        regs, _g = registros_da_camada(flows_to_layer(self.arcs, [500.0, 0.0], stats=self.stats))
        self.assertAlmostEqual(regs[0]['volume'], 400.0)

    def test_resumo_periodo_fator_d_e_fator_conversao(self):
        """periodo_h, fator_d e fator_conversao gravados como numéricos quando presentes (issue #7)."""
        from desire_lines.traffic.outputs import resumo_to_layer, ler_resumo
        stats = {
            'metodo': 'bfw',
            'unidade_matriz': 'veh/day (AADT)',
            'periodo_h': 24.0,
            'fator_k': 0.1,
            'fator_d': 0.6,
            'fator_conversao': 0.06,
        }
        layer = resumo_to_layer({}, stats, 'base', 'alocacao_bfw')
        linhas = {f['chave']: (f['valor'], f['texto']) for f in layer.getFeatures()}
        for chave, esperado in (
            ('periodo_h', 24.0),
            ('fator_k', 0.1),
            ('fator_d', 0.6),
            ('fator_conversao', 0.06),
        ):
            self.assertIn(chave, linhas)
            self.assertAlmostEqual(linhas[chave][0], esperado)
            self.assertEqual(linhas[chave][1], NULL)

        meta = ler_resumo(layer)
        self.assertAlmostEqual(meta['periodo_h'], 24.0)
        self.assertAlmostEqual(meta['fator_k'], 0.1)
        self.assertAlmostEqual(meta['fator_d'], 0.6)
        self.assertAlmostEqual(meta['fator_conversao'], 0.06)

        sem = ler_resumo(resumo_to_layer({}, {'metodo': 'msa'}, 'base', 'x'))
        for chave in ('periodo_h', 'fator_d', 'fator_conversao'):
            self.assertNotIn(chave, sem)

        com_none = ler_resumo(resumo_to_layer(
            {},
            {'metodo': 'msa', 'periodo_h': None, 'fator_d': None, 'fator_conversao': None},
            'base', 'x',
        ))
        for chave in ('periodo_h', 'fator_d', 'fator_conversao'):
            self.assertNotIn(chave, com_none)

    def test_resumo_unidade_capacidade_dois_modos(self):
        """unidade_capacidade gravada como texto nos modos horário e diário; omitida se None/ausente."""
        from desire_lines.traffic.outputs import resumo_to_layer, ler_resumo
        for valor in ('hora', 'dia', 'veh/h', 'veh/day'):
            layer = resumo_to_layer(
                {}, {'metodo': 'bfw', 'unidade_capacidade': valor}, 'base', 'alocacao_bfw'
            )
            linhas = {f['chave']: (f['valor'], f['texto']) for f in layer.getFeatures()}
            self.assertIn('unidade_capacidade', linhas)
            self.assertEqual(linhas['unidade_capacidade'][0], NULL)
            self.assertEqual(linhas['unidade_capacidade'][1], valor)
            self.assertEqual(ler_resumo(layer)['unidade_capacidade'], valor)

        sem = ler_resumo(resumo_to_layer({}, {'metodo': 'msa'}, 'base', 'x'))
        self.assertNotIn('unidade_capacidade', sem)

        com_none = ler_resumo(resumo_to_layer(
            {}, {'metodo': 'msa', 'unidade_capacidade': None}, 'base', 'x'
        ))
        self.assertNotIn('unidade_capacidade', com_none)


def _expected_field_types(variant_name, meta_name):
    """Tipos esperados de QgsField compatíveis com Qt5 (QVariant) e Qt6 (QMetaType)."""
    tipos = []
    if hasattr(QVariant, variant_name):
        tipos.append(getattr(QVariant, variant_name))
    if (
        QMetaType is not None
        and hasattr(QMetaType, 'Type')
        and hasattr(QMetaType.Type, meta_name)
    ):
        tipos.append(getattr(QMetaType.Type, meta_name))
    return tipos


class TestSkimsToLayer(unittest.TestCase):
    """Testes unitários para outputs.skims_to_layer (D2)."""

    def test_exportado_em_all(self):
        self.assertIn('skims_to_layer', outputs_mod.__all__)

    def test_ids_int_geram_campos_int_e_contagem_confere(self):
        """Ids int em 32 bits -> origem/destino int, métricas double, alcancavel int."""
        linhas = [
            (1, 2, 0.25, 0.20, 18.5, 1),
            (2, 1, 0.30, 0.20, 18.5, 1),
            (1, 3, 0.50, 0.45, 42.0, 1),
        ]
        layer = skims_to_layer(linhas, layer_name='skims_teste')

        self.assertTrue(layer.isValid())
        self.assertFalse(layer.isSpatial())
        self.assertEqual(layer.name(), 'skims_teste')
        self.assertEqual(layer.featureCount(), len(linhas))

        nomes = [f.name() for f in layer.fields()]
        self.assertEqual(
            nomes,
            ['origem', 'destino', 'tempo_h', 'tempo_livre_h', 'dist_km', 'alcancavel'],
        )

        int_types = _expected_field_types('Int', 'Int')
        double_types = _expected_field_types('Double', 'Double')
        self.assertIn(layer.fields().field('origem').type(), int_types)
        self.assertIn(layer.fields().field('destino').type(), int_types)
        self.assertIn(layer.fields().field('tempo_h').type(), double_types)
        self.assertIn(layer.fields().field('tempo_livre_h').type(), double_types)
        self.assertIn(layer.fields().field('dist_km').type(), double_types)
        self.assertIn(layer.fields().field('alcancavel').type(), int_types)

        feats = list(layer.getFeatures())
        self.assertEqual(len(feats), len(linhas))
        self.assertEqual(feats[0]['origem'], 1)
        self.assertEqual(feats[0]['destino'], 2)
        self.assertAlmostEqual(feats[0]['tempo_h'], 0.25)
        self.assertAlmostEqual(feats[0]['tempo_livre_h'], 0.20)
        self.assertAlmostEqual(feats[0]['dist_km'], 18.5)
        self.assertEqual(feats[0]['alcancavel'], 1)

    def test_ids_str_e_mistos_geram_campos_string(self):
        """Ids str (ou mistos int/str) -> origem e destino string."""
        linhas = [
            ('Z1', 'Z2', 0.4, 0.35, 30.0, 1),
            ('Z2', 'Z1', 0.45, 0.35, 30.0, 1),
        ]
        layer = skims_to_layer(linhas)

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'skims')
        self.assertEqual(layer.featureCount(), len(linhas))

        str_types = _expected_field_types('String', 'QString')
        self.assertIn(layer.fields().field('origem').type(), str_types)
        self.assertIn(layer.fields().field('destino').type(), str_types)

        feats = list(layer.getFeatures())
        self.assertEqual(feats[0]['origem'], 'Z1')
        self.assertEqual(feats[0]['destino'], 'Z2')

        # Mistura int + str também cai para string
        layer_misto = skims_to_layer([(1, 'Z2', 0.4, 0.35, 30.0, 1)])
        self.assertIn(layer_misto.fields().field('origem').type(), str_types)
        self.assertIn(layer_misto.fields().field('destino').type(), str_types)
        feat_misto = next(layer_misto.getFeatures())
        self.assertEqual(feat_misto['origem'], '1')
        self.assertEqual(feat_misto['destino'], 'Z2')

    def test_id_maior_que_2_elevado_31_gera_int64(self):
        """Id inteiro > 2**31 -> origem e destino int64 sem truncamento."""
        id_grande = 2 ** 31 + 12345
        linhas = [
            (1, id_grande, 0.75, 0.60, 55.0, 1),
            (id_grande, 1, 0.80, 0.60, 55.0, 1),
        ]
        layer = skims_to_layer(linhas)

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), len(linhas))

        int64_types = _expected_field_types('LongLong', 'LongLong')
        self.assertIn(layer.fields().field('origem').type(), int64_types)
        self.assertIn(layer.fields().field('destino').type(), int64_types)

        feats = list(layer.getFeatures())
        self.assertEqual(feats[0]['origem'], 1)
        self.assertEqual(feats[0]['destino'], id_grande)
        self.assertEqual(feats[1]['origem'], id_grande)
        self.assertEqual(feats[1]['destino'], 1)

    def test_linha_inalcancavel_grava_null_e_alcancavel_zero(self):
        """Linha inalcançável grava NULL nos três double e alcancavel = 0."""
        linhas = [
            (1, 2, 0.25, 0.20, 15.0, 1),
            (1, 3, None, None, None, 0),
            (3, 1, None, None, None, 0),
        ]
        layer = skims_to_layer(linhas)

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), len(linhas))

        feats = list(layer.getFeatures())
        self.assertEqual(feats[0]['alcancavel'], 1)
        self.assertAlmostEqual(feats[0]['tempo_h'], 0.25)

        for feat in feats[1:]:
            self.assertEqual(feat['tempo_h'], NULL)
            self.assertEqual(feat['tempo_livre_h'], NULL)
            self.assertEqual(feat['dist_km'], NULL)
            self.assertEqual(feat['alcancavel'], 0)

    def test_lista_vazia_gera_camada_valida_com_zero_feicoes(self):
        """Lista vazia cria tabela válida com 0 feições e os 6 campos."""
        layer = skims_to_layer([])
        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), 0)
        self.assertEqual(
            [f.name() for f in layer.fields()],
            ['origem', 'destino', 'tempo_h', 'tempo_livre_h', 'dist_km', 'alcancavel'],
        )


class TestSelectLinkOutputs(unittest.TestCase):
    """Testes unitários para saídas de select-link e linhas de desejo (D5)."""

    def setUp(self):
        self.crs = QgsCoordinateReferenceSystem.fromEpsgId(31983)
        self.arc0 = Arc(
            arc_id=(10, 'fw'),
            link_id=10,
            from_node=(0.0, 0.0),
            to_node=(1000.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='rodoviario',
            params={'lanes': 1},
            sources={},
            geometry=[(0.0, 0.0), (1000.0, 0.0)],
            forward=True,
        )
        self.arc1 = Arc(
            arc_id=(20, 'bw'),
            link_id=20,
            from_node=(1000.0, 0.0),
            to_node=(2000.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='urbano',
            params={'lanes': 1},
            sources={},
            geometry=[(1000.0, 0.0), (2000.0, 0.0)],
            forward=False,
        )
        self.arc2 = Arc(
            arc_id=(30, 'fw'),
            link_id=30,
            from_node=(2000.0, 0.0),
            to_node=(3000.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='rodoviario',
            params={'lanes': 1},
            sources={},
            geometry=[(2000.0, 0.0), (3000.0, 0.0)],
            forward=True,
        )
        self.arc_conn = Arc(
            arc_id=('conector-Z1', 'fw'),
            link_id=CONNECTOR_LINK_ID,
            from_node=(0.0, 0.0),
            to_node=(50.0, 0.0),
            length=50.0,
            t0=0.05,
            capacity=99999.0,
            scope=CONNECTOR_LINK_ID,
            params={},
            sources={},
            geometry=[(0.0, 0.0), (50.0, 0.0)],
            forward=True,
        )

    def test_funcoes_exportadas_em_all(self):
        for nome in (
            'select_link_to_layer',
            'select_link_matrix_to_layer',
            'gravity_matrix_to_layer',
            'desire_lines_to_layer',
        ):
            self.assertIn(nome, outputs_mod.__all__)

    def test_select_link_to_layer_campos_pct_sl_e_selecionado(self):
        """Verifica campos, link_id int64, pct_sl (incl. NULL para total 0) e selecionado."""
        arcs = [self.arc0, self.arc1, self.arc2]
        fluxos_sl = [200.0, 500.0, 0.0]
        fluxos_total = [500.0, 500.0, 0.0]

        layer = select_link_to_layer(
            arcs, fluxos_sl, fluxos_total, arcos_sel=[1], crs=self.crs,
        )

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'select_link')
        self.assertEqual(layer.crs().authid(), 'EPSG:31983')
        self.assertEqual(layer.featureCount(), 3)

        nomes = [f.name() for f in layer.fields()]
        self.assertEqual(
            nomes,
            [
                'arc_id', 'link_id', 'sentido', 'comp_m', 'escopo',
                'volume_sl', 'volume_total', 'pct_sl', 'selecionado',
            ],
        )
        self.assertIn(
            layer.fields().field('link_id').type(),
            _expected_field_types('LongLong', 'LongLong'),
        )
        self.assertIn(
            layer.fields().field('selecionado').type(),
            _expected_field_types('Int', 'Int'),
        )

        f0, f1, f2 = list(layer.getFeatures())
        self.assertEqual(f0['link_id'], 10)
        self.assertEqual(f0['sentido'], 'fw')
        self.assertAlmostEqual(f0['volume_sl'], 200.0)
        self.assertAlmostEqual(f0['volume_total'], 500.0)
        self.assertAlmostEqual(f0['pct_sl'], 40.0)
        self.assertEqual(f0['selecionado'], 0)

        self.assertEqual(f1['link_id'], 20)
        self.assertEqual(f1['sentido'], 'bw')
        self.assertEqual(f1['escopo'], 'urbano')
        self.assertAlmostEqual(f1['volume_sl'], 500.0)
        self.assertAlmostEqual(f1['volume_total'], 500.0)
        self.assertAlmostEqual(f1['pct_sl'], 100.0)
        self.assertEqual(f1['selecionado'], 1)

        self.assertAlmostEqual(f2['volume_sl'], 0.0)
        self.assertAlmostEqual(f2['volume_total'], 0.0)
        self.assertEqual(f2['pct_sl'], NULL)
        self.assertEqual(f2['selecionado'], 0)

    def test_select_link_to_layer_conectores_fora_e_indices_preservados(self):
        """Conectores não são publicados, mantendo índices alinhados em fluxos e arcos_sel."""
        arcs = [self.arc0, self.arc_conn, self.arc2]
        fluxos_sl = [100.0, 999.0, 300.0]
        fluxos_total = [400.0, 999.0, 300.0]

        layer = select_link_to_layer(
            arcs, fluxos_sl, fluxos_total, arcos_sel=[2],
            crs=self.crs, layer_name='sl_teste',
        )

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'sl_teste')
        self.assertEqual(layer.featureCount(), 2)

        feats = list(layer.getFeatures())
        for feat in feats:
            self.assertNotEqual(feat['escopo'], CONNECTOR_LINK_ID)
            self.assertNotEqual(feat['link_id'], CONNECTOR_LINK_ID)

        self.assertEqual(feats[0]['link_id'], 10)
        self.assertAlmostEqual(feats[0]['volume_sl'], 100.0)
        self.assertAlmostEqual(feats[0]['pct_sl'], 25.0)
        self.assertEqual(feats[0]['selecionado'], 0)

        self.assertEqual(feats[1]['link_id'], 30)
        self.assertAlmostEqual(feats[1]['volume_sl'], 300.0)
        self.assertAlmostEqual(feats[1]['pct_sl'], 100.0)
        self.assertEqual(feats[1]['selecionado'], 1)

    def test_select_link_to_layer_multiclasse_e_link_id_string(self):
        """Com fluxos_sl_classe gera vol_sl_<slug> por classe; link_id texto vira string."""
        arc_str = Arc(
            arc_id=('L1', 'fw'),
            link_id='L1',
            from_node=(0.0, 0.0),
            to_node=(500.0, 0.0),
            length=500.0,
            t0=0.3,
            capacity=1000.0,
            scope='rodoviario',
            params={},
            sources={},
            geometry=[(0.0, 0.0), (500.0, 0.0)],
            forward=True,
        )
        classes = [('Matriz_L', 1.0, False), ('Matriz P I', 2.0, True)]
        fluxos_sl_classe = {
            'Matriz_L': [120.0, 0.0],
            'Matriz P I': [40.0, 0.0],
        }
        layer = select_link_to_layer(
            [arc_str, self.arc1],
            fluxos_sl=[200.0, 0.0],
            fluxos_total=[400.0, 100.0],
            arcos_sel=[0],
            crs=self.crs,
            fluxos_sl_classe=fluxos_sl_classe,
            classes=classes,
        )

        self.assertIn(
            layer.fields().field('link_id').type(),
            _expected_field_types('String', 'QString'),
        )
        nomes = [f.name() for f in layer.fields()]
        self.assertIn('vol_sl_matriz_l', nomes)
        self.assertIn('vol_sl_matriz_p_i', nomes)

        f0, f1 = list(layer.getFeatures())
        self.assertEqual(f0['link_id'], 'L1')
        self.assertAlmostEqual(f0['vol_sl_matriz_l'], 120.0)
        self.assertAlmostEqual(f0['vol_sl_matriz_p_i'], 40.0)
        self.assertAlmostEqual(f0['volume_sl'], 200.0)
        self.assertAlmostEqual(f0['pct_sl'], 50.0)
        self.assertEqual(f0['selecionado'], 1)

        self.assertAlmostEqual(f1['vol_sl_matriz_l'], 0.0)
        self.assertAlmostEqual(f1['vol_sl_matriz_p_i'], 0.0)
        self.assertAlmostEqual(f1['pct_sl'], 0.0)
        self.assertEqual(f1['selecionado'], 0)

    def test_select_link_matrix_to_layer_campos_e_tipos_id(self):
        """Tabela sem geometria com origem, destino e demanda; infere int, int64 e string."""
        linhas_int = [(1, 2, 150.5), (2, 3, 75.0)]
        layer = select_link_matrix_to_layer(linhas_int, 'sl_matriz')

        self.assertTrue(layer.isValid())
        self.assertFalse(layer.isSpatial())
        self.assertEqual(layer.name(), 'sl_matriz')
        self.assertEqual(layer.featureCount(), 2)
        self.assertEqual(
            [f.name() for f in layer.fields()],
            ['origem', 'destino', 'demanda'],
        )
        int_types = _expected_field_types('Int', 'Int')
        self.assertIn(layer.fields().field('origem').type(), int_types)
        self.assertIn(layer.fields().field('destino').type(), int_types)

        feats = list(layer.getFeatures())
        self.assertEqual(feats[0]['origem'], 1)
        self.assertEqual(feats[0]['destino'], 2)
        self.assertAlmostEqual(feats[0]['demanda'], 150.5)

        # ID > 2**31 -> int64
        grande = 2 ** 31 + 99
        layer_big = select_link_matrix_to_layer([(1, grande, 10.0)], 'sl_big')
        int64_types = _expected_field_types('LongLong', 'LongLong')
        self.assertIn(layer_big.fields().field('origem').type(), int64_types)
        self.assertEqual(next(layer_big.getFeatures())['destino'], grande)

        # ID string -> string
        layer_str = select_link_matrix_to_layer([('Z1', 'Z2', 42.0)], 'sl_str')
        str_types = _expected_field_types('String', 'QString')
        self.assertIn(layer_str.fields().field('origem').type(), str_types)
        self.assertEqual(next(layer_str.getFeatures())['origem'], 'Z1')

        # Lista vazia válida
        layer_vazia = select_link_matrix_to_layer([], 'sl_vazia')
        self.assertTrue(layer_vazia.isValid())
        self.assertEqual(layer_vazia.featureCount(), 0)

    def test_gravity_matrix_to_layer_campos_tipos_e_nome_padrao(self):
        """Tabela sem geometria origem/destino/demanda, nome padrão e tipos de id."""
        layer = gravity_matrix_to_layer([(1, 2, 150.5), (2, 1, 75.0)])
        self.assertTrue(layer.isValid())
        self.assertFalse(layer.isSpatial())
        self.assertEqual(layer.name(), 'matriz_od_gravidade')
        self.assertEqual(layer.featureCount(), 2)
        self.assertEqual(
            [f.name() for f in layer.fields()], ['origem', 'destino', 'demanda']
        )
        self.assertIn(
            layer.fields().field('origem').type(), _expected_field_types('Int', 'Int')
        )
        feats = list(layer.getFeatures())
        self.assertEqual((feats[0]['origem'], feats[0]['destino']), (1, 2))
        self.assertAlmostEqual(feats[0]['demanda'], 150.5)

        layer_nome = gravity_matrix_to_layer([(1, 2, 1.0)], 'outra')
        self.assertEqual(layer_nome.name(), 'outra')
        self.assertEqual(gravity_matrix_to_layer([], '').name(), 'matriz_od_gravidade')

        grande = 2 ** 31 + 5
        layer_big = gravity_matrix_to_layer([(1, grande, 10.0)])
        self.assertIn(
            layer_big.fields().field('destino').type(),
            _expected_field_types('LongLong', 'LongLong'),
        )
        layer_str = gravity_matrix_to_layer([('Z1', 'Z2', 42.0)])
        self.assertIn(
            layer_str.fields().field('origem').type(),
            _expected_field_types('String', 'QString'),
        )
        self.assertEqual(next(layer_str.getFeatures())['destino'], 'Z2')

        vazia = gravity_matrix_to_layer([])
        self.assertTrue(vazia.isValid())
        self.assertEqual(vazia.featureCount(), 0)

    def test_desire_lines_to_layer_geometria_entre_dois_pontos(self):
        """Cada feição liga exatamente o centróide de origem ao centróide de destino."""
        pontos_zona = {
            1: (100.0, 200.0),
            2: QgsPointXY(400.0, 600.0),
            3: QgsGeometry.fromPointXY(QgsPointXY(700.0, 800.0)),
        }
        linhas = [
            (1, 2, 320.0),
            (2, 3, 180.5),
        ]
        layer = desire_lines_to_layer(linhas, pontos_zona, self.crs, 'sl_desejo')

        self.assertTrue(layer.isValid())
        self.assertTrue(layer.isSpatial())
        self.assertEqual(layer.name(), 'sl_desejo')
        self.assertEqual(layer.crs().authid(), 'EPSG:31983')
        self.assertEqual(layer.featureCount(), 2)
        self.assertEqual(
            [f.name() for f in layer.fields()],
            ['origem', 'destino', 'demanda'],
        )

        f1, f2 = list(layer.getFeatures())
        self.assertEqual(f1['origem'], 1)
        self.assertEqual(f1['destino'], 2)
        self.assertAlmostEqual(f1['demanda'], 320.0)
        poly1 = f1.geometry().asPolyline()
        self.assertEqual(len(poly1), 2)
        self.assertAlmostEqual(poly1[0].x(), 100.0)
        self.assertAlmostEqual(poly1[0].y(), 200.0)
        self.assertAlmostEqual(poly1[1].x(), 400.0)
        self.assertAlmostEqual(poly1[1].y(), 600.0)

        poly2 = f2.geometry().asPolyline()
        self.assertEqual(len(poly2), 2)
        self.assertAlmostEqual(poly2[0].x(), 400.0)
        self.assertAlmostEqual(poly2[0].y(), 600.0)
        self.assertAlmostEqual(poly2[1].x(), 700.0)
        self.assertAlmostEqual(poly2[1].y(), 800.0)

    def test_desire_lines_to_layer_pula_par_sem_centroide(self):
        """Pares cuja origem ou destino não estão em pontos_zona são pulados."""
        pontos_zona = {
            1: (0.0, 0.0),
            2: (1000.0, 500.0),
            3: None,
        }
        linhas = [
            (1, 2, 100.0),   # válido
            (1, 99, 50.0),   # destino sem centróide -> pulado
            (88, 2, 75.0),   # origem sem centróide -> pulado
            (1, 3, 25.0),    # centróide None -> pulado
        ]
        layer = desire_lines_to_layer(linhas, pontos_zona, self.crs, 'sl_desejo')

        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), 1)
        feat = next(layer.getFeatures())
        self.assertEqual(feat['origem'], 1)
        self.assertEqual(feat['destino'], 2)
        self.assertAlmostEqual(feat['demanda'], 100.0)

    def test_apply_desire_lines_style_em_ui_common_e_delegacao_dialog(self):
        """apply_desire_lines_style aplica renderer graduado e DesireLinesDialog delega para ela."""
        from unittest.mock import patch
        from desire_lines.desirelines_dialog import DesireLinesDialog

        pontos = {1: (0.0, 0.0), 2: (100.0, 0.0), 3: (200.0, 100.0)}
        linhas = [(1, 2, 10.0), (2, 3, 50.0), (1, 3, 200.0)]
        layer = desire_lines_to_layer(linhas, pontos, self.crs, 'dl_estilo')

        ui_common.apply_desire_lines_style(layer, 'demanda')
        renderer = layer.renderer()
        self.assertIsInstance(renderer, QgsGraduatedSymbolRenderer)
        self.assertEqual(renderer.classAttribute(), 'demanda')
        self.assertEqual(
            renderer.graduatedMethod(),
            QgsGraduatedSymbolRenderer.GraduatedMethod.GraduatedSize,
        )

        with patch('desire_lines.ui_common.apply_desire_lines_style') as mock_style:
            DesireLinesDialog._apply_desire_lines_style(None, layer, 'demanda')
            mock_style.assert_called_once_with(layer, 'demanda')


class TestMovimentosOutputs(unittest.TestCase):
    """Testes unitários para saídas dos movimentos em interseções (A3)."""

    def setUp(self):
        self.crs = QgsCoordinateReferenceSystem.fromEpsgId(31983)
        self.arc1 = Arc(
            arc_id=(10, 'fw'),
            link_id=10,
            from_node=(0.0, 0.0),
            to_node=(1000.0, 0.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='rodoviario',
            params={'lanes': 1, 'vel_livre': 100.0},
            sources={},
            geometry=[(0.0, 0.0), (1000.0, 0.0)],
            forward=True,
        )
        self.arc2 = Arc(
            arc_id=(20, 'fw'),
            link_id=20,
            from_node=(1000.0, 0.0),
            to_node=(1000.0, 1000.0),
            length=1000.0,
            t0=0.6,
            capacity=1000.0,
            scope='rodoviario',
            params={'lanes': 1, 'vel_livre': 100.0},
            sources={},
            geometry=[(1000.0, 0.0), (1000.0, 1000.0)],
            forward=True,
        )
        self.arc_conn = Arc(
            arc_id=('conector-Z1', 'fw'),
            link_id=CONNECTOR_LINK_ID,
            from_node=(CONNECTOR_LINK_ID, 'Z1'),
            to_node=(0.0, 0.0),
            length=50.0,
            t0=0.05,
            capacity=999999.0,
            scope=CONNECTOR_LINK_ID,
            params={},
            sources={},
            geometry=[(0.0, -50.0), (0.0, 0.0)],
            forward=True,
        )
        self.arc_mov1 = Arc(
            arc_id=(MOVIMENTO_SCOPE, (1000.0, 0.0), (10, 'fw'), (20, 'fw')),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '2_in', 0),
            to_node=(1000.0, 0.0, '3_out', 1),
            length=0.0,
            t0=0.5,  # 30 s
            capacity=999999.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'funcao_atraso': 'bpr',
                'bpr_alpha': 0.0,
                'bpr_beta': 1.0,
                'no': (1000.0, 0.0),
                'de_link_id': 10,
                'para_link_id': 20,
                'de_arc_id': (10, 'fw'),
                'para_arc_id': (20, 'fw'),
                'movimento': 'esquerda',
                'controle': 'semaforo',
                'penalidade_s': 30.0,
            },
            sources={'penalidade_s': 'padrao'},
            geometry=[(1000.0, 0.0), (1000.0, 0.0)],
            forward=True,
        )
        self.arc_mov2 = Arc(
            arc_id=(MOVIMENTO_SCOPE, (1000.0, 0.0), (20, 'fw'), (10, 'fw')),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '2_in', 1),
            to_node=(1000.0, 0.0, '3_out', 0),
            length=0.0,
            t0=0.25,  # 15 s
            capacity=999999.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'funcao_atraso': 'bpr',
                'bpr_alpha': 0.0,
                'bpr_beta': 1.0,
                'no': (1000.0, 0.0),
                'de_link_id': 20,
                'para_link_id': 10,
                'de_arc_id': (20, 'fw'),
                'para_arc_id': (10, 'fw'),
                'movimento': 'frente',
                'penalidade_s': 15.0,
            },
            sources={'penalidade_s': 'usuario'},
            geometry=[(1000.0, 0.0), (1000.0, 0.0)],
            forward=True,
        )
        self.arc_mov_conn = Arc(
            arc_id=(MOVIMENTO_SCOPE, (1000.0, 0.0), 'conector_in', (20, 'fw')),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '1_conn_in', 0),
            to_node=(1000.0, 0.0, '3_out', 1),
            length=0.0,
            t0=0.0,
            capacity=999999.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'funcao_atraso': 'bpr',
                'bpr_alpha': 0.0,
                'bpr_beta': 1.0,
                'no': (1000.0, 0.0),
                'para_link_id': 20,
                'para_arc_id': (20, 'fw'),
                'movimento': CONNECTOR_LINK_ID,
                'penalidade_s': 0.0,
            },
            sources={},
            geometry=[(1000.0, 0.0), (1000.0, 0.0)],
            forward=True,
        )

    def test_funcoes_exportadas_em_all(self):
        self.assertIn('atraso_intersecoes_veic_h', outputs_mod.__all__)
        self.assertIn('movimentos_to_layer', outputs_mod.__all__)

    def test_flows_to_layer_omite_movimentos_preserva_indices_e_link_id_int64(self):
        """scope='movimento' fica fora da camada de links e dos indicadores por link."""
        arcs = [self.arc1, self.arc_mov1, self.arc_conn, self.arc2, self.arc_mov_conn]
        fluxos = [400.0, 360.0, 400.0, 250.0, 50.0]

        layer = flows_to_layer(arcs, fluxos, stats={'metodo': 'bfw'}, crs=self.crs)
        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), 2)
        self.assertIn(
            layer.fields().field('link_id').type(),
            _expected_field_types('LongLong', 'LongLong'),
        )

        feats = list(layer.getFeatures())
        for feat in feats:
            self.assertNotIn(feat['escopo'], (CONNECTOR_LINK_ID, MOVIMENTO_SCOPE))
            self.assertNotIn(feat['link_id'], (CONNECTOR_LINK_ID, MOVIMENTO_SCOPE))

        self.assertEqual(feats[0]['link_id'], 10)
        self.assertAlmostEqual(feats[0]['volume'], 400.0)
        self.assertEqual(feats[1]['link_id'], 20)
        self.assertAlmostEqual(feats[1]['volume'], 250.0)

        regs, _geoms = registros_da_camada(layer)
        ind = indicadores(regs)
        self.assertEqual(ind['n_arcos'], 2)
        self.assertAlmostEqual(ind['extensao_km'], 2.0)

    def test_select_link_to_layer_omite_movimentos_preserva_indices_e_link_id_int64(self):
        """select_link_to_layer omite movimentos assim como conectores."""
        arcs = [self.arc1, self.arc_mov1, self.arc_conn, self.arc2]
        fluxos_sl = [100.0, 999.0, 999.0, 250.0]
        fluxos_total = [400.0, 999.0, 999.0, 250.0]

        layer = select_link_to_layer(
            arcs, fluxos_sl, fluxos_total, arcos_sel=[3], crs=self.crs,
        )
        self.assertTrue(layer.isValid())
        self.assertEqual(layer.featureCount(), 2)
        self.assertIn(
            layer.fields().field('link_id').type(),
            _expected_field_types('LongLong', 'LongLong'),
        )

        feats = list(layer.getFeatures())
        self.assertEqual(feats[0]['link_id'], 10)
        self.assertAlmostEqual(feats[0]['volume_sl'], 100.0)
        self.assertEqual(feats[0]['selecionado'], 0)
        self.assertEqual(feats[1]['link_id'], 20)
        self.assertAlmostEqual(feats[1]['volume_sl'], 250.0)
        self.assertEqual(feats[1]['selecionado'], 1)

    def test_movimentos_to_layer_pontos_campos_e_atraso(self):
        """Camada Point <tabela>_movimentos com campos A3, sem pontes de conector."""
        arcs = [self.arc1, self.arc_conn, self.arc2, self.arc_mov1, self.arc_mov2, self.arc_mov_conn]
        fluxos = [400.0, 400.0, 250.0, 360.0, 720.0, 100.0]

        layer = movimentos_to_layer(
            arcs, fluxos, crs=self.crs, layer_name='alocacao_bfw_movimentos',
        )
        self.assertTrue(layer.isValid())
        self.assertEqual(layer.name(), 'alocacao_bfw_movimentos')
        self.assertEqual(layer.geometryType(), QgsWkbTypes.PointGeometry)
        self.assertEqual(layer.crs().authid(), 'EPSG:31983')
        self.assertEqual(layer.featureCount(), 2)

        self.assertEqual(
            [f.name() for f in layer.fields()],
            [
                'no', 'de_link_id', 'para_link_id', 'de_arc_id', 'para_arc_id',
                'movimento', 'controle', 'penalidade_s', 'volume',
                'atraso_veic_h', 'src_penalidade_s',
                'cap_aprox', 'atraso_aprox_s', 'src_cap_aprox',
            ],
        )
        int64_types = _expected_field_types('LongLong', 'LongLong')
        double_types = _expected_field_types('Double', 'Double')
        str_types = _expected_field_types('String', 'QString')
        self.assertIn(layer.fields().field('de_link_id').type(), int64_types)
        self.assertIn(layer.fields().field('para_link_id').type(), int64_types)
        self.assertIn(layer.fields().field('cap_aprox').type(), double_types)
        self.assertIn(layer.fields().field('atraso_aprox_s').type(), double_types)
        self.assertIn(layer.fields().field('src_cap_aprox').type(), str_types)

        f1, f2 = list(layer.getFeatures())
        pt1 = f1.geometry().asPoint()
        self.assertAlmostEqual(pt1.x(), 1000.0)
        self.assertAlmostEqual(pt1.y(), 0.0)
        self.assertEqual(f1['no'], '(1000.0, 0.0)')
        self.assertEqual(f1['de_link_id'], 10)
        self.assertEqual(f1['para_link_id'], 20)
        self.assertEqual(f1['de_arc_id'], "(10, 'fw')")
        self.assertEqual(f1['para_arc_id'], "(20, 'fw')")
        self.assertEqual(f1['movimento'], 'esquerda')
        self.assertEqual(f1['controle'], 'semaforo')
        self.assertAlmostEqual(f1['penalidade_s'], 30.0)
        self.assertAlmostEqual(f1['volume'], 360.0)
        self.assertAlmostEqual(f1['atraso_veic_h'], 3.0)
        self.assertEqual(f1['src_penalidade_s'], 'padrao')
        self.assertEqual(f1['cap_aprox'], NULL)
        self.assertEqual(f1['atraso_aprox_s'], NULL)
        self.assertEqual(f1['src_cap_aprox'], NULL)

        self.assertEqual(f2['de_link_id'], 20)
        self.assertEqual(f2['para_link_id'], 10)
        self.assertEqual(f2['movimento'], 'frente')
        self.assertEqual(f2['controle'], NULL)
        self.assertAlmostEqual(f2['penalidade_s'], 15.0)
        self.assertAlmostEqual(f2['volume'], 720.0)
        self.assertAlmostEqual(f2['atraso_veic_h'], 3.0)
        self.assertEqual(f2['src_penalidade_s'], 'usuario')
        self.assertEqual(f2['cap_aprox'], NULL)
        self.assertEqual(f2['atraso_aprox_s'], NULL)
        self.assertEqual(f2['src_cap_aprox'], NULL)

        total_atraso = atraso_intersecoes_veic_h(arcs, fluxos)
        self.assertAlmostEqual(total_atraso, 6.0)
        self.assertAlmostEqual(
            total_atraso,
            sum(f['atraso_veic_h'] for f in (f1, f2)),
        )

    def test_movimentos_com_aproximacao_omite_arco_e_casa_atraso_akcelik(self):
        """A10.5: exclui movimento=='aproximacao', casa (no, de_arc_id) e soma Akçelik."""
        from desire_lines.traffic import vdf

        no = (1000.0, 0.0)
        # Dois movimentos que compartilham a aproximação de (10, 'fw') no mesmo nó:
        # vol = 360 + 240 = 600 veíc/h, cap_aprox = 500, J = 0.8, T = 1.0 (sobresaturado)
        arc_aprox_10 = Arc(
            arc_id=(MOVIMENTO_SCOPE, no, (10, 'fw'), 'aproximacao'),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '0_aprox', 0),
            to_node=(1000.0, 0.0, '2_in', 0),
            length=0.0,
            t0=0.0,
            capacity=500.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'funcao_atraso': 'akcelik',
                'akcelik_j': 0.8,
                'akcelik_t': 1.0,
                'movimento': 'aproximacao',
                'no': no,
                'de_arc_id': (10, 'fw'),
                'de_link_id': 10,
                'controle': 'semaforo',
            },
            sources={'capacidade': 'usuario', 'akcelik_j': 'padrao'},
            geometry=[no, no],
            forward=True,
        )
        arc_mov1_b = Arc(
            arc_id=(MOVIMENTO_SCOPE, no, (10, 'fw'), (30, 'fw')),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '2_in', 0),
            to_node=(1000.0, 0.0, '3_out', 2),
            length=0.0,
            t0=15.0 / 60.0,
            capacity=999999.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'funcao_atraso': 'bpr',
                'bpr_alpha': 0.0,
                'bpr_beta': 1.0,
                'no': no,
                'de_link_id': 10,
                'para_link_id': 30,
                'de_arc_id': (10, 'fw'),
                'para_arc_id': (30, 'fw'),
                'movimento': 'direita',
                'controle': 'semaforo',
                'penalidade_s': 15.0,
            },
            sources={'penalidade_s': 'padrao'},
            geometry=[no, no],
            forward=True,
        )
        # Segunda aproximação no mesmo nó com fluxo zero -> atraso_aprox_s == 0.0 (não NULL)
        arc_aprox_20 = Arc(
            arc_id=(MOVIMENTO_SCOPE, no, (20, 'fw'), 'aproximacao'),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '0_aprox', 1),
            to_node=(1000.0, 0.0, '2_in', 1),
            length=0.0,
            t0=0.0,
            capacity=900.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'funcao_atraso': 'akcelik',
                'akcelik_j': 0.8,
                'akcelik_t': 1.0,
                'movimento': 'aproximacao',
                'no': no,
                'de_arc_id': (20, 'fw'),
                'de_link_id': 20,
                'controle': 'semaforo',
            },
            sources={'capacidade': 'padrao', 'akcelik_j': 'padrao'},
            geometry=[no, no],
            forward=True,
        )
        # Movimento em outro nó sem arco de aproximação (ex.: sem_controle) -> NULL
        outro_no = (2000.0, 0.0)
        arc_mov_sem_aprox = Arc(
            arc_id=(MOVIMENTO_SCOPE, outro_no, (10, 'fw'), (20, 'fw')),
            link_id=MOVIMENTO_SCOPE,
            from_node=(2000.0, 0.0, '2_in', 0),
            to_node=(2000.0, 0.0, '3_out', 1),
            length=0.0,
            t0=5.0 / 60.0,
            capacity=999999.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'no': outro_no,
                'de_link_id': 10,
                'para_link_id': 20,
                'de_arc_id': (10, 'fw'),
                'para_arc_id': (20, 'fw'),
                'movimento': 'esquerda',
                'controle': 'sem_controle',
                'penalidade_s': 5.0,
            },
            sources={'penalidade_s': 'padrao'},
            geometry=[outro_no, outro_no],
            forward=True,
        )

        arcs = [
            self.arc1,
            arc_aprox_10,
            arc_aprox_20,
            self.arc_mov1,       # no, de=(10,'fw') -> (20,'fw'), pen=30 s, vol=360
            arc_mov1_b,          # no, de=(10,'fw') -> (30,'fw'), pen=15 s, vol=240
            self.arc_mov2,       # no, de=(20,'fw') -> (10,'fw'), pen=15 s, vol=0
            arc_mov_sem_aprox,   # outro_no, de=(10,'fw') -> (20,'fw'), pen=5 s, vol=180
            self.arc_mov_conn,
        ]
        fluxos = [600.0, 600.0, 0.0, 360.0, 240.0, 0.0, 180.0, 50.0]

        # _movimentos_publicaveis exclui conectores e aproximações
        pub = outputs_mod._movimentos_publicaveis(arcs)
        self.assertEqual([idx for idx, _a in pub], [3, 4, 5, 6])

        layer = movimentos_to_layer(arcs, fluxos, crs=self.crs)
        self.assertEqual(layer.featureCount(), 4)
        feats = list(layer.getFeatures())
        self.assertTrue(all(f['movimento'] != 'aproximacao' for f in feats))
        self.assertTrue(all(f['movimento'] != CONNECTOR_LINK_ID for f in feats))

        # Valor calculado à mão por vdf.akcelik (minutos -> segundos)
        atraso_10_s = vdf.akcelik(0.0, 600.0, 500.0, j=0.8, t=1.0) * 60.0
        self.assertGreater(atraso_10_s, 0.0)

        f_10_20, f_10_30, f_20_10, f_outro = feats
        self.assertAlmostEqual(f_10_20['cap_aprox'], 500.0)
        self.assertAlmostEqual(f_10_20['atraso_aprox_s'], atraso_10_s, places=9)
        self.assertEqual(f_10_20['src_cap_aprox'], 'usuario')
        self.assertAlmostEqual(
            f_10_20['atraso_veic_h'],
            360.0 * (30.0 + atraso_10_s) / 3600.0,
            places=9,
        )

        # Segundo movimento do mesmo (no, de_arc_id) recebe o mesmo atraso de aproximação
        self.assertAlmostEqual(f_10_30['cap_aprox'], 500.0)
        self.assertAlmostEqual(f_10_30['atraso_aprox_s'], atraso_10_s, places=9)
        self.assertEqual(f_10_30['src_cap_aprox'], 'usuario')
        self.assertAlmostEqual(
            f_10_30['atraso_veic_h'],
            240.0 * (15.0 + atraso_10_s) / 3600.0,
            places=9,
        )

        # Aproximação com fluxo 0 grava cap_aprox e atraso_aprox_s = 0.0 (não NULL)
        self.assertAlmostEqual(f_20_10['cap_aprox'], 900.0)
        self.assertAlmostEqual(f_20_10['atraso_aprox_s'], 0.0)
        self.assertEqual(f_20_10['src_cap_aprox'], 'padrao')
        self.assertAlmostEqual(f_20_10['atraso_veic_h'], 0.0)

        # Mesmo de_arc_id em outro nó sem aproximação não casa e grava NULL
        self.assertEqual(f_outro['cap_aprox'], NULL)
        self.assertEqual(f_outro['atraso_aprox_s'], NULL)
        self.assertEqual(f_outro['src_cap_aprox'], NULL)
        self.assertAlmostEqual(f_outro['atraso_veic_h'], 180.0 * 5.0 / 3600.0, places=9)

        esperado_total = (
            360.0 * (30.0 + atraso_10_s) / 3600.0
            + 240.0 * (15.0 + atraso_10_s) / 3600.0
            + 180.0 * 5.0 / 3600.0
        )
        total = atraso_intersecoes_veic_h(arcs, fluxos)
        self.assertAlmostEqual(total, esperado_total, places=9)
        self.assertAlmostEqual(total, sum(f['atraso_veic_h'] for f in feats), places=9)

        # Integração direta com arcos gerados por movimentos.expandir(..., atraso_fluxo=True)
        from desire_lines.traffic import movimentos as mov_mod

        exp_arcs, avisos = mov_mod.expandir(
            [self.arc1, self.arc2],
            controles={no: {'controle': 'semaforo', 'cap_aprox': 600.0}},
            atraso_fluxo=True,
        )
        self.assertEqual(avisos, [])
        fluxos_exp = [500.0] * len(exp_arcs)
        layer_exp = movimentos_to_layer(exp_arcs, fluxos_exp, crs=self.crs)
        self.assertEqual(layer_exp.featureCount(), 1)
        f_exp = next(layer_exp.getFeatures())
        atraso_exp_s = vdf.akcelik(
            0.0, 500.0, 600.0,
            j=mov_mod.AKCELIK_J_APROX_PADRAO['semaforo'],
            t=vdf.AKCELIK_T_DEFAULT,
        ) * 60.0
        self.assertEqual(f_exp['movimento'], 'esquerda')
        self.assertAlmostEqual(f_exp['cap_aprox'], 600.0)
        self.assertAlmostEqual(f_exp['atraso_aprox_s'], atraso_exp_s, places=9)
        self.assertEqual(f_exp['src_cap_aprox'], 'usuario')
        esp_exp_vh = 500.0 * (30.0 + atraso_exp_s) / 3600.0
        self.assertAlmostEqual(f_exp['atraso_veic_h'], esp_exp_vh, places=9)
        self.assertAlmostEqual(
            atraso_intersecoes_veic_h(exp_arcs, fluxos_exp), esp_exp_vh, places=9
        )

    def test_movimentos_com_aproximacao_multiclasse_convencao_dos_links(self):
        """A10.5 multiclasse (UCP != veículos): Akçelik usa UCP; atraso_veic_h usa veículos."""
        from desire_lines.traffic import vdf

        no = (1000.0, 0.0)
        arc_aprox = Arc(
            arc_id=(MOVIMENTO_SCOPE, no, (10, 'fw'), 'aproximacao'),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '0_aprox', 0),
            to_node=(1000.0, 0.0, '2_in', 0),
            length=0.0,
            t0=0.0,
            capacity=600.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'funcao_atraso': 'akcelik',
                'akcelik_j': 0.8,
                'akcelik_t': 1.0,
                'movimento': 'aproximacao',
                'no': no,
                'de_arc_id': (10, 'fw'),
                'de_link_id': 10,
                'controle': 'semaforo',
            },
            sources={'capacidade': 'padrao', 'akcelik_j': 'padrao'},
            geometry=[no, no],
            forward=True,
        )
        arc_mov_b = Arc(
            arc_id=(MOVIMENTO_SCOPE, no, (10, 'fw'), (30, 'fw')),
            link_id=MOVIMENTO_SCOPE,
            from_node=(1000.0, 0.0, '2_in', 0),
            to_node=(1000.0, 0.0, '3_out', 2),
            length=0.0,
            t0=15.0 / 60.0,
            capacity=999999.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'no': no,
                'de_link_id': 10,
                'para_link_id': 30,
                'de_arc_id': (10, 'fw'),
                'para_arc_id': (30, 'fw'),
                'movimento': 'direita',
                'controle': 'semaforo',
                'penalidade_s': 15.0,
            },
            sources={'penalidade_s': 'padrao'},
            geometry=[no, no],
            forward=True,
        )

        # Classes: Leves (UCP 1.0) e Pesados (UCP 2.5)
        # Mov 1 (pen 30 s): 200 leves + 100 pesados -> 300 veíc, 450 UCP
        # Mov 2 (pen 15 s): 100 leves +  60 pesados -> 160 veíc, 250 UCP
        # Aproximação:      300 leves + 160 pesados -> 460 veíc, 700 UCP (> cap 600!)
        arcs = [arc_aprox, self.arc_mov1, arc_mov_b]
        fluxos_ucp = [700.0, 450.0, 250.0]
        stats = {
            'classes': [('Leves', 1.0, False), ('Pesados', 2.5, True)],
            'fluxos_classe': {
                'Leves': [300.0, 200.0, 100.0],
                'Pesados': [160.0, 100.0, 60.0],
            },
        }

        atraso_ucp_s = vdf.akcelik(0.0, 700.0, 600.0, j=0.8, t=1.0) * 60.0
        atraso_veic_errado_s = vdf.akcelik(0.0, 460.0, 600.0, j=0.8, t=1.0) * 60.0
        self.assertGreater(atraso_ucp_s, atraso_veic_errado_s)

        layer = movimentos_to_layer(arcs, fluxos_ucp, stats=stats, crs=self.crs)
        self.assertEqual(layer.featureCount(), 2)
        f1, f2 = list(layer.getFeatures())

        self.assertAlmostEqual(f1['volume'], 300.0)
        self.assertAlmostEqual(f1['volume_ucp'], 450.0)
        self.assertAlmostEqual(f1['cap_aprox'], 600.0)
        self.assertAlmostEqual(f1['atraso_aprox_s'], atraso_ucp_s, places=9)
        self.assertEqual(f1['src_cap_aprox'], 'padrao')
        esp_f1 = 300.0 * (30.0 + atraso_ucp_s) / 3600.0
        self.assertAlmostEqual(f1['atraso_veic_h'], esp_f1, places=9)

        self.assertAlmostEqual(f2['volume'], 160.0)
        self.assertAlmostEqual(f2['volume_ucp'], 250.0)
        self.assertAlmostEqual(f2['atraso_aprox_s'], atraso_ucp_s, places=9)
        esp_f2 = 160.0 * (15.0 + atraso_ucp_s) / 3600.0
        self.assertAlmostEqual(f2['atraso_veic_h'], esp_f2, places=9)

        total = atraso_intersecoes_veic_h(arcs, fluxos_ucp, stats=stats)
        self.assertAlmostEqual(total, esp_f1 + esp_f2, places=9)
        # Garante que não multiplicou o atraso pelo volume em UCP
        errado_ucp = (
            450.0 * (30.0 + atraso_ucp_s) / 3600.0
            + 250.0 * (15.0 + atraso_ucp_s) / 3600.0
        )
        self.assertNotAlmostEqual(total, errado_ucp, places=3)

    def test_movimentos_to_layer_link_id_string_multiclasse_e_vazia(self):
        """Link id textual vira string; multiclasse usa veículos no volume/atraso; vazia é válida."""
        arc_mov_str = Arc(
            arc_id=(MOVIMENTO_SCOPE, (10.0, 20.0), ('A', 'fw'), ('B', 'fw')),
            link_id=MOVIMENTO_SCOPE,
            from_node=(10.0, 20.0, '2_in', 0),
            to_node=(10.0, 20.0, '3_out', 1),
            length=0.0,
            t0=0.5,
            capacity=999999.0,
            scope=MOVIMENTO_SCOPE,
            params={
                'no': (10.0, 20.0),
                'de_link_id': 'A',
                'para_link_id': 'B',
                'de_arc_id': ('A', 'fw'),
                'para_arc_id': ('B', 'fw'),
                'movimento': 'direita',
                'penalidade_s': 30.0,
            },
            sources={'penalidade_s': 'oficial'},
            geometry=[(10.0, 20.0), (10.0, 20.0)],
            forward=True,
        )
        stats = {
            'classes': [('Leves', 1.0, False), ('Pesados', 2.0, True)],
            'fluxos_classe': {'Leves': [240.0], 'Pesados': [120.0]},
        }
        # 240*1 + 120*2 = 480 UCP; total veículos = 360 -> 360 * 30 / 3600 = 3.0 veíc·h
        layer = movimentos_to_layer([arc_mov_str], [480.0], stats=stats, crs=self.crs)
        self.assertEqual(layer.name(), 'movimentos')
        self.assertIn(
            layer.fields().field('de_link_id').type(),
            _expected_field_types('String', 'QString'),
        )
        self.assertIn('vol_leves', [f.name() for f in layer.fields()])
        self.assertIn('vol_pesados', [f.name() for f in layer.fields()])
        self.assertIn('volume_ucp', [f.name() for f in layer.fields()])

        feat = next(layer.getFeatures())
        self.assertEqual(feat['de_link_id'], 'A')
        self.assertEqual(feat['para_link_id'], 'B')
        self.assertAlmostEqual(feat['volume'], 360.0)
        self.assertAlmostEqual(feat['vol_leves'], 240.0)
        self.assertAlmostEqual(feat['vol_pesados'], 120.0)
        self.assertAlmostEqual(feat['volume_ucp'], 480.0)
        self.assertAlmostEqual(feat['atraso_veic_h'], 3.0)
        self.assertEqual(feat['src_penalidade_s'], 'oficial')
        self.assertAlmostEqual(
            atraso_intersecoes_veic_h([arc_mov_str], [480.0], stats=stats),
            3.0,
        )

        # Sem movimentos -> camada válida com 0 feições e atraso 0.0
        vazia = movimentos_to_layer([self.arc1, self.arc_conn], [100.0, 100.0], crs=self.crs)
        self.assertTrue(vazia.isValid())
        self.assertEqual(vazia.featureCount(), 0)
        self.assertAlmostEqual(atraso_intersecoes_veic_h([self.arc1], [100.0]), 0.0)

    def test_resumo_to_layer_atraso_intersecoes_veic_h(self):
        """atraso_intersecoes_veic_h é gravado no <tabela>_resumo quando informado."""
        ind = indicadores([])
        stats = {'metodo': 'bfw', 'iteracoes': 10, 'gap': 0.001}

        # Por parâmetro explícito
        layer_arg = resumo_to_layer(
            ind, stats, 'base', 'alocacao_bfw', atraso_intersecoes_veic_h=6.25,
        )
        linhas = {f['chave']: (f['valor'], f['texto']) for f in layer_arg.getFeatures()}
        self.assertIn('atraso_intersecoes_veic_h', linhas)
        self.assertAlmostEqual(linhas['atraso_intersecoes_veic_h'][0], 6.25)
        self.assertEqual(linhas['atraso_intersecoes_veic_h'][1], NULL)
        self.assertAlmostEqual(ler_resumo(layer_arg)['atraso_intersecoes_veic_h'], 6.25)

        # Via ind ou stats
        meta_ind = ler_resumo(resumo_to_layer(
            dict(ind, atraso_intersecoes_veic_h=2.5), stats, 'base', 'x',
        ))
        self.assertAlmostEqual(meta_ind['atraso_intersecoes_veic_h'], 2.5)
        meta_stats = ler_resumo(resumo_to_layer(
            ind, dict(stats, atraso_intersecoes_veic_h=1.75), 'base', 'x',
        ))
        self.assertAlmostEqual(meta_stats['atraso_intersecoes_veic_h'], 1.75)

        # Zero explícito também é gravado
        meta_zero = ler_resumo(resumo_to_layer(
            ind, stats, 'base', 'x', atraso_intersecoes_veic_h=0.0,
        ))
        self.assertIn('atraso_intersecoes_veic_h', meta_zero)
        self.assertAlmostEqual(meta_zero['atraso_intersecoes_veic_h'], 0.0)

        # Sem movimentos (None) não grava a linha
        meta_sem = ler_resumo(resumo_to_layer(ind, stats, 'base', 'x'))
        self.assertNotIn('atraso_intersecoes_veic_h', meta_sem)


if __name__ == '__main__':
    unittest.main()
