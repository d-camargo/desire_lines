# -*- coding: utf-8 -*-
"""
Common UI mixin for Desire Lines QGIS plugin.
"""
import os

from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QApplication,
    QProgressBar,
    QPushButton,
)
from qgis.core import (
    Qgis,
    QgsClassificationJenks,
    QgsCoordinateTransformContext,
    QgsGradientColorRamp,
    QgsGraduatedSymbolRenderer,
    QgsLineSymbol,
    QgsMessageLog,
    QgsProject,
    QgsVectorFileWriter,
)
from qgis.utils import iface

from .traffic.progresso import Progresso


def apply_desire_lines_style(layer, value_field):
    """Style lines with a graduated renderer (classes) on value_field.

    Class-based graduated symbology varying the stroke width (thicker =
    higher flow). Unlike a data-defined width override, this is fully
    editable from the Symbology panel: the user can add/remove classes
    and change ranges, widths and colours directly.
    """
    if not layer or not layer.isValid():
        return
    base = QgsLineSymbol.createSimple({
        'color': '0,90,180,160',
        'width': '0.5',
    })
    # Kept light->dark blue in case the user later switches the renderer back
    # to colour-graduated.
    ramp = QgsGradientColorRamp(QColor(198, 219, 239), QColor(8, 48, 107))
    # Natural Breaks (Jenks): groups similar values and splits at natural
    # gaps — a good default for flow maps.
    renderer = QgsGraduatedSymbolRenderer(value_field)
    renderer.setSourceSymbol(base)
    renderer.setSourceColorRamp(ramp)
    renderer.setClassificationMethod(QgsClassificationJenks())
    renderer.setGraduatedMethod(
        QgsGraduatedSymbolRenderer.GraduatedMethod.GraduatedSize)
    renderer.updateClasses(layer, 5)
    # Encode flow as stroke width so it reads like a flow map while staying
    # editable class-by-class in the panel.
    renderer.setSymbolSizes(0.2, 3.0)
    layer.setRenderer(renderer)
    layer.triggerRepaint()


def write_layer_to_gpkg_file(layer, path, table, transform_context=None):
    """Write a vector layer into a GeoPackage file as a table.

    Uses CreateOrOverwriteLayer so the new table is added alongside the
    existing ones (matrix, centroids, Desire_Lines) instead of replacing
    the whole file.

    Does not touch project or GUI objects (thread-safe for worker tasks).

    :param layer: QgsVectorLayer to write.
    :param path: Destination GeoPackage file path.
    :param table: Table name in the GeoPackage.
    :param transform_context: QgsCoordinateTransformContext (optional).
    :return: Layer URI formatted as ``"<path>|layername=<table_name>"``.
    :raises ValueError: If ``table`` is empty.
    :raises RuntimeError: If the writer fails.
    """
    if not table:
        raise ValueError('table name is required')
    if transform_context is None:
        transform_context = QgsCoordinateTransformContext()

    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = 'GPKG'
    options.layerName = table
    if os.path.exists(path):
        options.actionOnExistingFile = (
            QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteLayer
        )

    res = QgsVectorFileWriter.writeAsVectorFormatV3(
        layer, path, transform_context, options
    )
    if isinstance(res, tuple) and len(res) >= 2:
        err_code, err_msg = res[0], res[1]
    else:
        err_code, err_msg = res, ''

    if err_code != QgsVectorFileWriter.WriterError.NoError:
        raise RuntimeError(
            f"Failed to write layer to GPKG '{path}' (table '{table}'): {err_msg}"
        )

    return f"{path}|layername={table}"


class PluginUiMixin:
    """Mixin for common UI operations in Desire Lines dialogs.

    Subclasses must provide ``_output_path()``.
    """

    def _push_progress(self, text):
        """Show an indeterminate (pulsing) progress bar in the QGIS message bar."""
        mb = iface.messageBar()
        widget = mb.createMessage('Desire Lines', text)
        pbar = QProgressBar()
        pbar.setMinimum(0)
        pbar.setMaximum(0)
        pbar.setTextVisible(False)
        widget.layout().addWidget(pbar)
        mb.pushWidget(widget, Qgis.MessageLevel.Info)
        QApplication.processEvents()
        return widget

    def _iniciar_progresso(self, etapa):
        """Cria um ``Progresso`` ligado a barra de progresso e botao Cancel.

        Sem ``iface`` devolve um ``Progresso`` sem widget (``p.widget is None``).
        """
        estado = {'cancelado': False}

        def cancelado():
            return estado['cancelado']

        def log(linha):
            QgsMessageLog.logMessage(
                linha, 'Desire Lines', Qgis.MessageLevel.Info)

        if iface is None:
            p = Progresso(etapa, cancelado=cancelado, log=log)
            p.widget = None
            return p

        mb = iface.messageBar()
        widget = mb.createMessage('Desire Lines', etapa)
        barra = QProgressBar()
        barra.setMinimum(0)
        barra.setMaximum(100)
        barra.setValue(0)
        barra.setTextVisible(True)
        barra.setFormat(etapa)
        botao = QPushButton(
            QCoreApplication.translate('TrafficAssignmentPanel', 'Cancel')
        )

        def on_cancel(*args):
            estado['cancelado'] = True

        botao.clicked.connect(on_cancel)
        widget.layout().addWidget(barra)
        widget.layout().addWidget(botao)
        mb.pushWidget(widget, Qgis.MessageLevel.Info)

        def sink(pct, texto):
            barra.setValue(int(round(pct)))
            barra.setFormat(texto)
            QApplication.processEvents()

        p = Progresso(etapa, atualizar=sink, cancelado=cancelado, log=log)
        p.widget = widget
        p.barra = barra
        p.botao = botao
        QApplication.processEvents()
        return p

    @staticmethod
    def _zone_key(value):
        """Normalise a zone id so matrix and centroid ids compare equal.

        Ids are usually integers but may arrive as floats ("12.0") or strings
        depending on the provider; coerce to int when possible, else fall back
        to the stripped string.
        """
        if value is None:
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            try:
                return int(float(value))
            except (TypeError, ValueError):
                return str(value).strip()

    def _write_layer_to_gpkg(self, layer, table):
        """Write a memory layer as a table into the output GeoPackage.

        Uses CreateOrOverwriteLayer so the new table is added alongside the
        existing ones (matrix, centroids, Desire_Lines) instead of replacing
        the whole file.
        """
        out_path = self._output_path()
        uri = write_layer_to_gpkg_file(
            layer, out_path, table, QgsProject.instance().transformContext()
        )
        if iface is not None:
            return iface.addVectorLayer(uri, table, 'ogr')
        return None

    def _push_message(self, text, level='warning'):
        """Push a translated message to the QGIS message bar.

        Also records it in ``self.last_message`` so the edge-case tests can
        assert *which* message the user would have seen without needing a live
        message bar. Levels: 'critical', 'warning', 'success', 'info'.
        """
        self.last_message = (level, text)
        mb = iface.messageBar() if iface is not None else None
        if mb is None:
            return
        if level == 'critical':
            mb.pushCritical('Desire Lines', text)
        elif level == 'success':
            mb.pushSuccess('Desire Lines', text)
        elif level == 'info':
            mb.pushInfo('Desire Lines', text)
        else:
            mb.pushWarning('Desire Lines', text)
