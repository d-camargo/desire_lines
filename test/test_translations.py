# coding=utf-8
"""PT-BR Translations Test.

.. note:: This program is free software; you can redistribute it and/or modify
     it under the terms of the GNU General Public License as published by
     the Free Software Foundation; either version 2 of the License, or
     (at your option) any later version.

"""
from .utilities import get_qgis_app

import unittest
import os

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QCoreApplication, QTranslator

QGIS_APP = get_qgis_app()


class PtBrTranslationsTest(unittest.TestCase):
    """Test that the plugin's PT-BR translation loads and applies."""

    def setUp(self):
        """Runs before each test."""
        if 'LANG' in iter(os.environ.keys()):
            os.environ.__delitem__('LANG')

    def tearDown(self):
        """Runs after each test."""
        if 'LANG' in iter(os.environ.keys()):
            os.environ.__delitem__('LANG')

    def test_pt_translations(self):
        """Test that a real plugin string is translated to PT-BR."""
        parent_path = os.path.join(__file__, os.path.pardir, os.path.pardir)
        dir_path = os.path.abspath(parent_path)
        file_path = os.path.join(
            dir_path, 'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        translator.load(file_path)
        QCoreApplication.installTranslator(translator)

        expected_message = 'Ler CSV'
        real_message = QCoreApplication.translate(
            'DesireLinesDialogBase', 'Read CSV')
        self.assertEqual(real_message, expected_message)

    def test_pt_multiclass_strings(self):
        """Strings de classes de demanda, UCP e fator K (issue #4) estão traduzidas."""
        file_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        translator.load(file_path)
        QCoreApplication.installTranslator(translator)
        casos = {
            'Demand classes': 'Classes de demanda',
            'PCE': 'UCP',
            'Heavy': 'Pesado',
            'veh/day (AADT)': 'veíc/dia (VMDa)',
            'Peak-hour factor K: {0}': 'Fator de hora de pico K: {0}',
        }
        for origem, esperado in casos.items():
            self.assertEqual(
                QCoreApplication.translate('TrafficAssignmentPanel', origem), esperado)
        # Nome do painel (issue de renomeação): menu e título do painel
        self.assertEqual(
            QCoreApplication.translate('DesireLines', 'Macro-simulation (Highway)'),
            'Macrossimulação (Rodoviário)')
        self.assertEqual(
            QCoreApplication.translate(
                'DesireLinesTrafficPanel', 'Desire Lines — Macro-simulation (Highway)'),
            'Desire Lines — Macrossimulação (Rodoviário)')

    def test_pt_skim_strings(self):
        """Strings da matriz de skims (issue #5) estão traduzidas e formatam corretamente."""
        file_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        self.assertTrue(translator.load(file_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        casos = {
            'Save skim matrix (time and distance)':
                'Exportar skims (tempo e distância entre zonas)',
            'Writes the zone × zone skim table (<table>_skim) with congested '
            'time, free-flow time and distance to the output GeoPackage.':
                'Grava a tabela de skims zona × zona (<tabela>_skim) com tempo '
                'congestionado, tempo em fluxo livre e distância no GeoPackage de saída.',
            'skim: {} ({} pairs, {} unreachable)':
                'skims: {1} pares ({2} inalcançáveis) → {0}',
            'skim: {} ({} pairs)':
                'skims: {1} pares → {0}',
        }
        for origem, esperado in casos.items():
            self.assertEqual(
                QCoreApplication.translate('TrafficAssignmentPanel', origem), esperado)

        # Confere que os marcadores posicionais reordenados formatam com os
        # argumentos na ordem passada em traffic_panel.run_assignment().
        nota_inalc = QCoreApplication.translate(
            'TrafficAssignmentPanel', 'skim: {} ({} pairs, {} unreachable)'
        ).format('alocacao_bfw_skim', 6, 4)
        self.assertEqual(nota_inalc, 'skims: 6 pares (4 inalcançáveis) → alocacao_bfw_skim')

        nota_ok = QCoreApplication.translate(
            'TrafficAssignmentPanel', 'skim: {} ({} pairs)'
        ).format('alocacao_bfw_skim', 6)
        self.assertEqual(nota_ok, 'skims: 6 pares → alocacao_bfw_skim')

    def test_pt_gravity_strings(self):
        """Strings do modelo gravitacional (issue #8) estão traduzidas e formatam corretamente."""
        file_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        self.assertTrue(translator.load(file_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        casos = {
            'Demand model (gravity)': 'Modelo de demanda (gravitacional)',
            'Run gravity model': 'Rodar modelo gravitacional',
            'Feedback with assignment': 'Realimentação com a alocação',
            'Impedance function': 'Função de impedância',
            'Production field': 'Campo de produção',
            'Attraction field': 'Campo de atração',
            'attractions scaled to the total of the productions':
                'atrações escaladas ao total das produções',
            'table: {} ({} pairs)': 'tabela: {} ({} pares)',
        }
        for origem, esperado in casos.items():
            self.assertEqual(
                QCoreApplication.translate('TrafficAssignmentPanel', origem), esperado)

        msg = QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'Gravity model ({func}): beta = {beta}; mean travel time observed '
            '{obs} min, modelled {mod} min; Furness: {it} iteration(s) — {notes}'
        ).format(func='exponencial', beta='1,5', obs='12,0', mod='12,1',
                 it=7, notes='tabela: matriz_od_gravidade (6 pares)')
        self.assertEqual(
            msg,
            'Modelo gravitacional (exponencial): beta = 1,5; tempo médio de '
            'viagem observado 12,0 min, modelado 12,1 min; Furness: 7 '
            'iteração(ões) — tabela: matriz_od_gravidade (6 pares)')

    def test_pt_select_link_strings(self):
        """Strings da análise select-link (issue #6) estão traduzidas e formatam corretamente."""
        file_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        self.assertTrue(translator.load(file_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        casos = {
            'Select link analysis':
                'Análise select-link',
            'Select one or more arcs on the assignment layer (or posts on the '
            'count-posts layer) to decompose the traffic crossing them into '
            'arc flows, OD submatrix and desire lines.':
                'Selecione um ou mais arcos na camada de alocação (ou postos na '
                'camada de postos de contagem) para decompor o tráfego que passa '
                'por eles em fluxos nos arcos, submatriz OD e linhas de desejo.',
            'Select at least one arc on the assignment layer or one post '
            'on the count-posts layer before running select-link analysis.':
                'Selecione ao menos um arco na camada de alocação ou um posto '
                'na camada de postos de contagem antes de executar a análise select-link.',
            'Running select-link analysis ({})…':
                'Executando análise select-link ({})…',
            'Layer "{}" has no arc_id field and cannot be used for '
            'select-link analysis.':
                'A camada "{}" não tem campo arc_id e não pode ser usada na '
                'análise select-link.',
            'None of the selected arcs match the current highway network.':
                'Nenhum dos arcos selecionados corresponde à malha rodoviária atual.',
            'The selected count posts have no usable geometry.':
                'Os postos de contagem selecionados não têm geometria utilizável.',
            'No selected count post matched the highway network '
            'within {:.0f} m.':
                'Nenhum posto de contagem selecionado casou com a malha rodoviária '
                'a até {:.0f} m.',
            'Select-link analysis failed: {}':
                'Falha na análise select-link: {}',
            'veh':
                'veíc',
            'Select link ({method}): {n_arcs} arc(s), {n_pairs} OD pair(s), '
            'selected demand {dem:.1f} {unit} — layers: {arcs_tbl}, '
            '{matrix_tbl}, {desire_tbl}':
                'Select-link ({method}): {n_arcs} arco(s), {n_pairs} par(es) OD, '
                'demanda selecionada {dem:.1f} {unit} — camadas: {arcs_tbl}, '
                '{matrix_tbl}, {desire_tbl}',
        }
        for origem, esperado in casos.items():
            self.assertEqual(
                QCoreApplication.translate('TrafficAssignmentPanel', origem), esperado)

        # Confere formatação das mensagens parametrizadas de run_select_link().
        self.assertEqual(
            QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Running select-link analysis ({})…'
            ).format('BFW'),
            'Executando análise select-link (BFW)…',
        )
        self.assertEqual(
            QCoreApplication.translate(
                'TrafficAssignmentPanel',
                'Layer "{}" has no arc_id field and cannot be used for '
                'select-link analysis.',
            ).format('malha_base'),
            'A camada "malha_base" não tem campo arc_id e não pode ser usada na '
            'análise select-link.',
        )
        self.assertEqual(
            QCoreApplication.translate(
                'TrafficAssignmentPanel',
                'No selected count post matched the highway network within {:.0f} m.',
            ).format(250.0),
            'Nenhum posto de contagem selecionado casou com a malha rodoviária a até 250 m.',
        )
        self.assertEqual(
            QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Select-link analysis failed: {}'
            ).format('rede vazia'),
            'Falha na análise select-link: rede vazia',
        )
        resumo = QCoreApplication.translate(
            'TrafficAssignmentPanel',
            'Select link ({method}): {n_arcs} arc(s), {n_pairs} OD pair(s), '
            'selected demand {dem:.1f} {unit} — layers: {arcs_tbl}, '
            '{matrix_tbl}, {desire_tbl}',
        ).format(
            method='BFW',
            n_arcs=2,
            n_pairs=5,
            dem=123.45,
            unit=QCoreApplication.translate('TrafficAssignmentPanel', 'veh'),
            arcs_tbl='alocacao_bfw_sl',
            matrix_tbl='alocacao_bfw_sl_matriz',
            desire_tbl='alocacao_bfw_sl_desejo',
        )
        self.assertEqual(
            resumo,
            'Select-link (BFW): 2 arco(s), 5 par(es) OD, demanda selecionada '
            '123.5 veíc — camadas: alocacao_bfw_sl, alocacao_bfw_sl_matriz, '
            'alocacao_bfw_sl_desejo',
        )

    def test_pt_intersection_delay_strings(self):
        """Strings de restrições OSM e atraso dependente do fluxo em interseções (issue #10)."""
        file_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        self.assertTrue(translator.load(file_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        casos_ui = {
            'OSM turn restrictions (.osm / Overpass .json)':
                'Restrições de conversão OSM (.osm / Overpass .json)',
            "Optional OSM XML (.osm/.xml) or Overpass JSON (.json) file. "
            "Only type=restriction relations with a 'via' node are read "
            "(multi-arc 'via' ways are ignored with a warning). User turn "
            "rules take precedence over OSM restrictions.":
                "Arquivo opcional OSM XML (.osm/.xml) ou Overpass JSON (.json). "
                "Apenas relações type=restriction com nó 'via' são lidas "
                "(vias 'via' com múltiplos arcos são ignoradas com aviso). "
                "As regras de conversão do usuário têm precedência sobre as "
                "restrições do OSM.",
            'Flow-dependent intersection delay (Akçelik approach)':
                'Atraso dependente do fluxo em interseções (aproximação Akçelik)',
            "Adds a flow-dependent Akçelik approach delay arc per arriving "
            "link at controlled intersections (in addition to fixed turn "
            "penalties). Default approach capacity / J: semaforo 900 veh/h "
            "(J=0.8), pare 450 veh/h (J=0.8), preferencial 700 veh/h (J=0.4), "
            "rotatoria 1200 veh/h (J=0.4); sem_controle has no approach arc. "
            "Override per intersection with columns 'cap_aprox' (or "
            "'capacidade_aprox') and 'j_aprox' (or 'akcelik_j').":
                "Adiciona um arco de atraso de aproximação Akçelik dependente "
                "do fluxo por link de chegada em interseções controladas "
                "(além das penalidades fixas de conversão). Capacidade padrão "
                "de aproximação / J: semaforo 900 veíc/h (J=0,8), pare 450 "
                "veíc/h (J=0,8), preferencial 700 veíc/h (J=0,4), rotatoria "
                "1200 veíc/h (J=0,4); sem_controle não recebe arco de "
                "aproximação. Sobrescreva por interseção com as colunas "
                "'cap_aprox' (ou 'capacidade_aprox') e 'j_aprox' (ou 'akcelik_j').",
        }
        for origem, esperado in casos_ui.items():
            self.assertEqual(
                QCoreApplication.translate('DesireLinesTrafficPanel', origem),
                esperado,
            )

        msg_reproj = QCoreApplication.translate(
            'TrafficAssignmentPanel',
            '{}: could not reproject coordinates from EPSG:4326 to {}: {}',
        ).format('OSM relation 42', 'EPSG:31983', 'invalid point')
        self.assertEqual(
            msg_reproj,
            'OSM relation 42: não foi possível reprojetar as coordenadas de '
            'EPSG:4326 para EPSG:31983: invalid point',
        )

        msg_leitura = QCoreApplication.translate(
            'TrafficAssignmentPanel',
            "Could not read OSM turn restrictions file '{}': {}",
        ).format('/tmp/rede.osm', 'arquivo não encontrado')
        self.assertEqual(
            msg_leitura,
            "Não foi possível ler o arquivo de restrições de conversão OSM "
            "'/tmp/rede.osm': arquivo não encontrado",
        )


    def test_pt_macro_panels_translated(self):
        """UrbanPanel e HighwayPanel saem em português com o .qm carregado (#31)."""
        from desire_lines.traffic_panel import HighwayPanel, UrbanPanel
        file_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        self.assertTrue(translator.load(file_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        urbano = UrbanPanel(None)
        rodoviario = HighwayPanel(None)
        self.addCleanup(sip.delete, urbano)
        self.addCleanup(sip.delete, rodoviario)
        self.assertEqual(
            urbano.windowTitle(), 'Desire Lines — Macrossimulação (Urbano)')
        self.assertEqual(
            rodoviario.windowTitle(), 'Desire Lines — Macrossimulação (Rodoviário)')
        # rótulo exclusivo do urbano (vem do .ui, contexto DesireLinesTrafficPanel)
        self.assertEqual(
            QCoreApplication.translate(
                'DesireLinesTrafficPanel',
                'Intersection control (points, field controle)'),
            'Controle de interseção (pontos, campo controle)')
        # string do código, via self.tr() das subclasses (contexto da base)
        self.assertEqual(
            urbano.tr('Intersection control feature #{} has empty geometry; ignored.'),
            'A feição #{} do controle de interseção tem geometria vazia; ignorada.')
        self.assertEqual(
            rodoviario.tr('Intersection control feature #{} has empty geometry; ignored.'),
            'A feição #{} do controle de interseção tem geometria vazia; ignorada.')

    def test_pt_capacity_unit_strings(self):
        """Strings de unidade da capacidade (issue #37) estão traduzidas e formatam corretamente."""
        file_path = os.path.join(
            os.path.abspath(os.path.join(os.path.dirname(__file__), os.path.pardir)),
            'desire_lines', 'i18n', 'DesireLines_pt.qm')
        translator = QTranslator()
        self.assertTrue(translator.load(file_path))
        QCoreApplication.installTranslator(translator)
        self.addCleanup(QCoreApplication.removeTranslator, translator)

        casos = {
            'Capacity unit': 'Unidade da capacidade',
            'veh/h': 'veíc/h',
            'veh/day (AADT)': 'veíc/dia (VMDa)',
            '{0} link(s) without informed capacity (capacity unit veh/day, '
            'no HCM fallback): {1}':
                '{0} link(s) sem capacidade informada (unidade da capacidade '
                'veíc/dia, sem fallback HCM): {1}',
            'Unit of the link capacity column. With veh/day, the OD matrix '
            'must also be veh/day, peak-hour factor K is ignored, and every '
            'link must have an informed capacity (no HCM fallback).':
                'Unidade da coluna de capacidade dos links. Com veíc/dia, a '
                'matriz OD também precisa estar em veíc/dia, o fator de hora '
                'de pico K é ignorado e todo link precisa ter capacidade '
                'informada (sem fallback HCM).',
            'PNT = Pesquisa Nacional de Tráfego. Fills the three PNT classes '
            '(L, P_I, P_II) with the DNIT PCE values, matrix unit veh/day (AADT), '
            'capacity unit veh/h and K = 0.10 (cap/h ÷ cap/day ratio inferred '
            'from DNIT Table 3.1; not a DNIT model parameter). With daily '
            'capacities on the layer, switch Capacity unit to veh/day instead. '
            'Editable.':
                'PNT = Pesquisa Nacional de Tráfego. Preenche as três classes '
                'da PNT (L, P_I, P_II) com as UCP do DNIT, unidade da matriz '
                'veíc/dia (VMDa), unidade da capacidade veíc/h e K = 0,10 '
                '(razão cap/h ÷ cap/dia inferida da Tabela 3.1 do DNIT; não é '
                'parâmetro do modelo do DNIT). Com capacidades diárias na '
                'camada, troque Unidade da capacidade para veíc/dia. Editável.',
            'The capacity unit is veh/day: set the matrix unit to '
            'veh/day (AADT) before running.':
                'A unidade da capacidade é veíc/dia: defina a unidade da matriz '
                'como veíc/dia (VMDa) antes de executar.',
            'The capacity unit is veh/day: disable "Flow-dependent '
            'intersection delay (Akçelik approach)" before running '
            '(approach capacities are hourly).':
                'A unidade da capacidade é veíc/dia: desmarque "Atraso '
                'dependente do fluxo em interseções (aproximação Akçelik)" '
                'antes de executar (as capacidades de aproximação são horárias).',
            'matrix unit: veh/day (AADT), capacity unit: veh/day (no K)':
                'unidade da matriz: veíc/dia (VMDa), unidade da capacidade: '
                'veíc/dia (sem K)',
            'capacity in PCE/day (heavy vehicles enter through the PCE, '
            'without the HCM f_HV)':
                'capacidade em UCP/dia (os pesados entram pela UCP, sem o '
                'f_HV do HCM)',
            'Sets the Model → count factor to 1/f (f = D from the '
            'two-way setting) so daily modelled flows compare against '
            'counts in the matrix unit.':
                'Define o fator modelo → contagem como 1/f (f = D da opção de '
                'dois sentidos) para comparar os fluxos modelados diários com '
                'contagens na unidade da matriz.',
            'counts compared as daily volumes (factor 1); '
            'for counts in the matrix unit use 1/f = {:g}':
                'contagens comparadas como volumes diários (fator 1); '
                'para contagens na unidade da matriz use 1/f = {:g}',
            'Capacity unit: {0}': 'Unidade da capacidade: {0}',
            'Volumes are in veh/day (AADT).':
                'Os volumes estão em veíc/dia (VMDa).',
            'Warning: the scenarios have different capacity units '
            '(veh/h vs veh/day); the volumes are not comparable.':
                'Atenção: os cenários têm unidades de capacidade diferentes '
                '(veíc/h vs veíc/dia); os volumes não são comparáveis.',
        }
        for origem, esperado in casos.items():
            self.assertEqual(
                QCoreApplication.translate('TrafficAssignmentPanel', origem),
                esperado,
            )

        self.assertEqual(
            QCoreApplication.translate(
                'TrafficAssignmentPanel', 'Capacity unit: {0}'
            ).format('veh/day (AADT)'),
            'Unidade da capacidade: veh/day (AADT)',
        )
        self.assertEqual(
            QCoreApplication.translate(
                'TrafficAssignmentPanel',
                'counts compared as daily volumes (factor 1); '
                'for counts in the matrix unit use 1/f = {:g}',
            ).format(2.0),
            'contagens comparadas como volumes diários (fator 1); '
            'para contagens na unidade da matriz use 1/f = 2',
        )


if __name__ == "__main__":
    suite = unittest.makeSuite(PtBrTranslationsTest)
    runner = unittest.TextTestRunner(verbosity=2)
    runner.run(suite)
