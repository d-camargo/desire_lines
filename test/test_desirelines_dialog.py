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
import tempfile
import unittest
from unittest.mock import patch

from qgis.PyQt.QtWidgets import QDialogButtonBox, QDialog

from desire_lines import desirelines_dialog
from desire_lines.desirelines_dialog import DesireLinesDialog
from desire_lines.traffic import assignment, network
from desire_lines.traffic import params as traffic_params

from .utilities import get_qgis_app
QGIS_APP = get_qgis_app()

# Two links forming an L, in a metric CRS, with a centroid near each end.


class DesireLinesDialogTest(unittest.TestCase):
    """Test dialog works."""

    def setUp(self):
        """Runs before each test."""
        self.dialog = DesireLinesDialog(None)

    def tearDown(self):
        """Runs after each test."""
        self.dialog = None

    def test_dialog_ok(self):
        """Test we can click OK."""

        button = self.dialog.button_box.button(QDialogButtonBox.StandardButton.Ok)
        button.click()
        result = self.dialog.result()
        self.assertEqual(result, QDialog.DialogCode.Accepted)

    def test_dialog_cancel(self):
        """Test we can click cancel."""
        button = self.dialog.button_box.button(QDialogButtonBox.StandardButton.Cancel)
        button.click()
        result = self.dialog.result()
        self.assertEqual(result, QDialog.DialogCode.Rejected)

    def test_dialog_has_three_tabs(self):
        """The dialog has 3 tabs with correct titles and no ta-prefixed widgets."""
        self.assertEqual(self.dialog.tabWidget.count(), 3)
        self.assertEqual(self.dialog.tabWidget.tabText(0), "Origin/Destination Matrix")
        self.assertEqual(self.dialog.tabWidget.tabText(1), "Desire Lines")
        self.assertEqual(self.dialog.tabWidget.tabText(2), "AoN (Delaunay)")
        ta_widgets = [
            w.objectName() for w in self.dialog.findChildren(object)
            if w.objectName().startswith('ta') and not w.objectName().startswith('tab')
        ]
        self.assertEqual(ta_widgets, [])

    @unittest.skipIf(desirelines_dialog.pd is None, 'pandas not installed')
    def test_matrix_invalid_origin_column_shows_critical(self):
        """Wide CSV with first column 'Zona' pushes critical error and writes nothing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, 'bad_origin.csv')
            with open(csv_path, 'w', encoding='utf-8') as fh:
                fh.write('Zona;A;B\nA;10;20\nB;30;40\n')
            out_gpkg = os.path.join(tmpdir, 'output.gpkg')

            self.dialog.matrixInsert.setFilePath(csv_path)
            self.dialog.checkBox.setChecked(True)

            with patch('desire_lines.desirelines_dialog.iface') as mock_iface, \
                    patch.object(self.dialog, '_output_path', return_value=out_gpkg):
                self.dialog.matrix()

            push_critical = mock_iface.messageBar().pushCritical
            push_critical.assert_called_once()
            title, message = push_critical.call_args[0]
            self.assertEqual(title, 'Desire Lines')
            self.assertIn('Zona', message)
            self.assertFalse(os.path.exists(os.path.join(tmpdir, 'matrix_long.csv')))
            mock_iface.addVectorLayer.assert_not_called()

    @unittest.skipIf(desirelines_dialog.pd is None, 'pandas not installed')
    def test_matrix_valid_wide_comma_writes_utf8_long_csv(self):
        """Valid comma-delimited wide CSV produces UTF-8 matrix_long.csv with expected header."""
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, 'wide_comma.csv')
            with open(csv_path, 'w', encoding='utf-8') as fh:
                fh.write('OD,São Paulo,Campinas\nSão Paulo,10,20\nCampinas,30,40\n')
            out_gpkg = os.path.join(tmpdir, 'output.gpkg')

            self.dialog.matrixInsert.setFilePath(csv_path)
            self.dialog.checkBox.setChecked(True)

            with patch('desire_lines.desirelines_dialog.iface') as mock_iface, \
                    patch.object(self.dialog, '_output_path', return_value=out_gpkg):
                self.dialog.matrix()

            mock_iface.messageBar().pushCritical.assert_not_called()
            long_csv = os.path.join(tmpdir, 'matrix_long.csv')
            self.assertTrue(os.path.exists(long_csv))

            with open(long_csv, 'rb') as fh:
                raw = fh.read()
            text = raw.decode('utf-8')
            lines = text.splitlines()
            self.assertEqual(lines[0], 'Origem;Destino;Passageiros')
            self.assertIn('São Paulo;Campinas;20.0', lines)
            mock_iface.addVectorLayer.assert_called_once()

if __name__ == "__main__":
    suite = unittest.makeSuite(DesireLinesDialogTest)
    runner = unittest.TextTestRunner(verbosity=2)
    runner.run(suite)
