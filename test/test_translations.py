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


if __name__ == "__main__":
    suite = unittest.makeSuite(PtBrTranslationsTest)
    runner = unittest.TextTestRunner(verbosity=2)
    runner.run(suite)
