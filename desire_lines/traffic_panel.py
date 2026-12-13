import csv
import math
import os
import re
from qgis.PyQt import uic, QtWidgets
from qgis.PyQt.QtCore import Qt, QLocale, QCoreApplication
from qgis.PyQt.QtGui import QDoubleValidator
from qgis.PyQt.QtWidgets import QApplication, QFileDialog
from qgis.core import (
    NULL,
    Qgis,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsField,
    QgsFieldProxyModel,
    QgsGeometry,
    QgsMapLayerProxyModel,
    QgsMessageLog,
    QgsPointXY,
    QgsProject,
    QgsRectangle,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.gui import (
    QgsCheckableComboBox,
    QgsFieldComboBox,
    QgsFileWidget,
    QgsDockWidget,
)
from qgis.utils import iface

try:
    from . import aon, scenario_layout, ui_common, od_matrix
    from .traffic import (
        scenarios,
        params,
        network,
        graph,
        outputs,
        assignment,
        aon_csgraph,
        gisbr_bridge,
        download_task,
        counts,
        calibration,
        complemento,
        odme,
        multiclass,
        contracao,
        gmns,
        skims,
        selectlink,
        demand,
        movimentos,
        restricoes_osm,
        progresso,
    )
except ImportError:
    import aon, scenario_layout, ui_common, od_matrix
    from traffic import (
        scenarios,
        params,
        network,
        graph,
        outputs,
        assignment,
        aon_csgraph,
        gisbr_bridge,
        download_task,
        counts,
        calibration,
        complemento,
        odme,
        multiclass,
        contracao,
        gmns,
        skims,
        selectlink,
        demand,
        movimentos,
        restricoes_osm,
        progresso,
    )

FORM_CLASS, _ = uic.loadUiType(os.path.join(
    os.path.dirname(__file__), 'traffic_panel_base.ui'))

class TrafficAssignmentPanel(ui_common.PluginUiMixin, QgsDockWidget, FORM_CLASS):
    """Common base of the macro-simulation docks (#31); never instantiated by the plugin.

    ``HighwayPanel`` and ``UrbanPanel`` share this code and the same .ui. The
    class attribute ``ESCOPO`` ('rodoviario' | 'urbano') decides which controls
    exist, which inputs are read and how output tables are named: urban-only
    controls are hidden in the highway panel and ignored by the readers, so a
    value left in a hidden widget never reaches the network (see ``_urbano``).
    """

    ESCOPO = 'rodoviario'

    # Prefix of the GeoPackage tables written by the urban panel.
    PREFIXO_TABELA_URBANO = 'urb_'

    # objectNames of the controls that only exist in the urban panel (hidden
    # in the highway one; each label goes together with its field).
    URBAN_ONLY_WIDGETS = (
        'taMalhaTipo', 'taLabelMalhaTipo',
        'taClassTableFile', 'taLabelClassTable',
        'taConectoresPorZona', 'taLabelConectoresPorZona',
        'taClassesProibidasConector', 'taLabelClassesProibidasConector',
        'taIntersectionsCombo', 'taLabelIntersections',
        'taTurnsCombo', 'taLabelTurns',
        'taOsmRestrictionsFile', 'taLabelOsmRestrictions',
        'taIntersectionFlowDelayCheck',
        'taContractCheck',
        'taImportGmns',
        'taExportGmnsCheck',
    )
    # Catalogue parameters that only exist in the urban panel (no row is built
    # in the highway one, so they never enter overrides/defaults/field_map).
    URBAN_PARAM_KEYS = (
        'classe_funcional', 'funcao_atraso', 'conica_alpha', 'akcelik_j',
        'akcelik_t',
    )
    # Widgets of the official SNV/DER sources; the urban panel uses OSM only.
    HIGHWAY_ONLY_WIDGETS = ('taSources', 'taLabelSources')

    def tr(self, text, disambiguation=None, n=-1):
        """Translate in the context named after this base class.

        ``QObject.tr`` uses the runtime class name as context, so in
        ``HighwayPanel``/``UrbanPanel`` it would look up 'HighwayPanel'/
        'UrbanPanel', which the .ts does not have. pylupdate, in turn, extracts
        every ``self.tr(...)`` written in this class body under the class name
        where the call is written, i.e. 'TrafficAssignmentPanel'. Pinning the
        context to that name keeps extraction and lookup in agreement (and the
        historical translations working) for every subclass.
        """
        return QCoreApplication.translate(
            'TrafficAssignmentPanel', text, disambiguation, n)

    def _urbano(self):
        """True in the urban panel; gates every urban-only read (not widget visibility)."""
        return self.ESCOPO == 'urbano'

    def _nome_tabela(self, base):
        """GeoPackage table name: ``base`` (highway) or ``urb_<base>`` (urban).

        Idempotent, so names derived from an already-prefixed table (skim,
        movimentos, select link…) never get the prefix twice.
        """
        if not self._urbano() or base.startswith(self.PREFIXO_TABELA_URBANO):
            return base
        return self.PREFIXO_TABELA_URBANO + base

    def _apply_escopo(self):
        """Hide what does not belong to the panel scope and fix the network type."""
        ocultos = (
            self.HIGHWAY_ONLY_WIDGETS if self._urbano() else self.URBAN_ONLY_WIDGETS)
        if self._urbano():
            # The urban network is always the OSM one: the type combo stays
            # fixed (and hidden) and the official sources are not offered.
            ocultos = ocultos + ('taMalhaTipo', 'taLabelMalhaTipo')
            self.taMalhaTipo.setCurrentIndex(
                self.taMalhaTipo.findData('osm'))
        for nome in ocultos:
            widget = getattr(self, nome, None)
            if widget is not None:
                widget.setVisible(False)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi(self)
        # D1: running download task; kept so Python does not collect it, and
        # the download button stays disabled while it exists.
        self._download_task = None
        # D5: factor of the last successful calibration; gates calibrated OD export.
        self._last_calib_factor = None
        # Memory layer of the last published assignment (source of the
        # scenario records) and the last layout built by the Scenarios tab.
        self._last_assignment_mem = None
        self.last_scenario_layout = None
        self._has_expanded_intersections = False
        self.traffic_movimentos_avisos = []
        # Decision 6: {zone key: [sub-zones]} when the zones have more than
        # one connector; None with a single connector per zone.
        self.traffic_conectores_zona = None

        self._build_traffic_params_ui()
        self._build_class_ui()
        self._build_gravity_ui()
        self._build_skim_ui()
        self._build_contraction_ui()
        self._build_gmns_ui()
        self._build_select_link_ui()
        self._build_odme_counts_ui()
        # QGIS 4/Qt6 can emit layerChanged before currentLayer() reflects the
        # new layer (or not at all when the model auto-selects it): the same
        # handlers are also bound to currentIndexChanged, which always fires
        # with the combo already settled. Handlers are idempotent setLayer
        # calls, so the double firing on Qt5 is harmless.
        self.taNetworkCombo.layerChanged.connect(self._traffic_network_changed)
        self.taNetworkCombo.currentIndexChanged.connect(self._traffic_network_changed)
        self.taMatrixCombo.layerChanged.connect(self._traffic_matrix_changed)
        self.taMatrixCombo.currentIndexChanged.connect(self._traffic_matrix_changed)
        self.taCentroidsCombo.layerChanged.connect(self._traffic_centroids_changed)
        self.taCentroidsCombo.currentIndexChanged.connect(self._traffic_centroids_changed)
        self.taCountsCombo.layerChanged.connect(self._traffic_counts_changed)
        self.taCountsCombo.currentIndexChanged.connect(self._traffic_counts_changed)
        self.taRunCapacity.clicked.connect(self.run_capacity)
        self.taRunAssign.clicked.connect(self.run_assignment)
        self.taSelectLinkButton.clicked.connect(self.run_select_link)
        self.taGravityRun.clicked.connect(self.run_gravity_model)
        self.taRunCalibration.clicked.connect(self.run_calibration)
        self.taExportCalibratedOd.clicked.connect(self.export_calibrated_od)
        self.taRunOdme.clicked.connect(self.run_odme)
        self.taScenRunButton.clicked.connect(self.run_scenario_comparison)
        self.taDownloadNetwork.clicked.connect(self.run_download)
        self.taImportGmns.clicked.connect(lambda _checked=False: self.import_gmns())
        for radio in (self.taNetFromLayer, self.taNetFromGisbr):
            radio.toggled.connect(self._update_traffic_tab_state)
        self.taMalhaTipo.currentIndexChanged.connect(self._update_traffic_tab_state)
        self.taUf.textChanged.connect(self._reload_sources)
        self.taUf.textChanged.connect(self._reload_recortes)
        self.taUf.textChanged.connect(self._update_traffic_tab_state)
        self.taSources.itemChanged.connect(self._update_traffic_tab_state)
        self.taRecorteTipo.currentIndexChanged.connect(self._reload_recortes)
        self.taRecorteTipo.currentIndexChanged.connect(self._update_traffic_tab_state)
        self.taRecorte.currentIndexChanged.connect(self._update_traffic_tab_state)
        self.taMethod.currentIndexChanged.connect(self._update_traffic_tab_state)
        for combo in (self.taNetworkCombo, self.taMatrixCombo,
                      self.taCentroidsCombo, self.taCountsCombo,
                      self.taCalibAssignCombo):
            combo.layerChanged.connect(self._update_traffic_tab_state)
            combo.currentIndexChanged.connect(self._update_traffic_tab_state)
        for combo in (self.taOriginField, self.taDestField, self.taValueField,
                      self.taZoneIdField, self.taCountField):
            combo.fieldChanged.connect(self._update_traffic_tab_state)
        
        for text, data in (
            (self.tr('Official highway (SNV/DER)'), 'oficial'),
            (self.tr('Urban OSM (Overpass)'), 'osm'),
        ):
            self.taMalhaTipo.addItem(text, data)

        for text, data in (
            (self.tr('Centroid extent (+ radius)'), 'centroides'),
            (self.tr('Whole state'), 'uf'),
            (self.tr('Metropolitan area'), 'rm'),
            (self.tr('Micro-region'), 'micro'),
            (self.tr('Meso-region'), 'meso'),
            (self.tr('Health macro-region'), 'macsaud'),
        ):
            self.taRecorteTipo.addItem(text, data)

        self.taMatrixCombo.setFilters(QgsMapLayerProxyModel.NoGeometry)
        self.taCentroidsCombo.setFilters(QgsMapLayerProxyModel.PointLayer)
        self.taCentroidsCombo.setShowCrs(True)
        self.taNetworkCombo.setFilters(QgsMapLayerProxyModel.LineLayer)
        self.taCountsCombo.setFilters(
            QgsMapLayerProxyModel.Filter.PointLayer
            if hasattr(QgsMapLayerProxyModel, 'Filter')
            else QgsMapLayerProxyModel.PointLayer
        )
        self.taCalibAssignCombo.setFilters(
            QgsMapLayerProxyModel.Filter.LineLayer
            if hasattr(QgsMapLayerProxyModel, 'Filter')
            else QgsMapLayerProxyModel.LineLayer
        )
        self.taComplCombo.setFilters(
            QgsMapLayerProxyModel.Filter.VectorLayer
            if hasattr(QgsMapLayerProxyModel, 'Filter')
            else QgsMapLayerProxyModel.VectorLayer
        )
        for combo in (self.taScenBaseCombo, self.taScenPropCombo):
            combo.setFilters(
                QgsMapLayerProxyModel.Filter.LineLayer
                if hasattr(QgsMapLayerProxyModel, 'Filter')
                else QgsMapLayerProxyModel.LineLayer
            )
        self.taComplCombo.setAllowEmptyLayer(True)
        self.taComplCombo.setLayer(None)
        self.taComplCombo.layerChanged.connect(self._update_traffic_tab_state)
        self.taComplCombo.currentIndexChanged.connect(self._update_traffic_tab_state)
        self.taIntersectionsCombo.setFilters(
            QgsMapLayerProxyModel.Filter.PointLayer
            if hasattr(QgsMapLayerProxyModel, 'Filter')
            else QgsMapLayerProxyModel.PointLayer
        )
        self.taIntersectionsCombo.setAllowEmptyLayer(True)
        self.taIntersectionsCombo.setLayer(None)
        self.taTurnsCombo.setFilters(
            QgsMapLayerProxyModel.Filter.VectorLayer
            if hasattr(QgsMapLayerProxyModel, 'Filter')
            else QgsMapLayerProxyModel.VectorLayer
        )
        self.taTurnsCombo.setAllowEmptyLayer(True)
        self.taTurnsCombo.setLayer(None)
        
        self.taOriginField.setFilters(QgsFieldProxyModel.Int)
        self.taDestField.setFilters(QgsFieldProxyModel.Int)
        self.taZoneIdField.setFilters(QgsFieldProxyModel.Int)
        self.taValueField.setFilters(QgsFieldProxyModel.Double)
        self.taCountField.setFilters(
            QgsFieldProxyModel.Filter.Numeric
            if hasattr(QgsFieldProxyModel, 'Filter')
            else QgsFieldProxyModel.Numeric
        )
        self.taPostIdField.setAllowEmptyFieldName(True)

        self.taOutputFile.setStorageMode(QgsFileWidget.SaveFile)
        self.taOutputFile.setFilter('GeoPackage (*.gpkg)')
        self.taOsmRestrictionsFile.setStorageMode(
            QgsFileWidget.StorageMode.GetFile
            if hasattr(QgsFileWidget, 'StorageMode')
            else QgsFileWidget.GetFile
        )
        self.taOsmRestrictionsFile.setFilter(
            'OSM / Overpass (*.osm *.xml *.json);;All files (*)'
        )
        self.taClassTableFile.setStorageMode(
            QgsFileWidget.StorageMode.GetFile
            if hasattr(QgsFileWidget, 'StorageMode')
            else QgsFileWidget.GetFile
        )
        self.taClassTableFile.setFilter('CSV (*.csv);;All files (*)')

        self._apply_escopo()
        self._traffic_network_changed()
        self._traffic_matrix_changed()
        self._traffic_centroids_changed()
        self._traffic_counts_changed()
        self._update_traffic_tab_state()

    def _output_path(self):
        """Return the user-chosen output GPKG path, or a sensible fallback."""
        path = (self.taOutputFile.filePath() or '').strip()
        path = path.split('|', 1)[0].strip()
        if path:
            if not path.lower().endswith('.gpkg'):
                path = path + '.gpkg'
            return os.path.abspath(path)
        return os.path.join(os.path.expanduser('~'), 'output.gpkg')

    # taMethod combo order must match: index 0 = AoN, 1 = MSA, 2 = FW, 3 = CFW, 4 = BFW, 5 = SUE (D5, D10).
    TRAFFIC_METHODS = ('aon', 'msa', 'fw', 'cfw', 'bfw', 'sue')

    # Linhas do catálogo que moram na aba Alocação (custo e topologia do arco, D1).
    ASSIGNMENT_PARAM_KEYS = (
        'vel_livre', 'funcao_atraso', 'bpr_alpha', 'bpr_beta',
        'conica_alpha', 'akcelik_j', 'akcelik_t',
        'capacidade', 'tempo_livre', 'mao_unica',
    )
    # Linhas que aparecem nas DUAS abas (espelhadas, D2).
    SHARED_PARAM_KEYS = ('vel_livre',)

    def _init_param_grid(self, grid):
        """Populate row 0 with the four column headers and configure stretches (D3)."""
        headers = [
            self.tr('Parameter'),
            self.tr('Value where there is no data'),
            self.tr('Fix'),
            self.tr('Layer field'),
        ]
        for col, title in enumerate(headers):
            hdr = QtWidgets.QLabel(title)
            font = hdr.font()
            font.setBold(True)
            hdr.setFont(font)
            hdr.setWordWrap(True)
            grid.addWidget(hdr, 0, col)

        grid.setColumnStretch(0, 2)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 0)
        grid.setColumnStretch(3, 2)

    def _add_param_row(self, grid, row, spec, tooltip=None):
        """Create and insert one parameter row (label, editor, fix, field combo) (D3)."""
        label_text = (
            '{} ({})'.format(spec['rotulo'], spec['unidade'])
            if spec['unidade'] else spec['rotulo']
        )
        label = QtWidgets.QLabel(label_text)
        label.setWordWrap(True)
        label.setToolTip(tooltip if tooltip is not None else label_text)
        label.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )

        if spec['tipo'] is bool:
            editor = QtWidgets.QComboBox()
            editor.addItems([self.tr('no'), self.tr('yes')])
            editor.setCurrentIndex(1 if spec['default'] else 0)
        elif spec['tipo'] is int:
            editor = QtWidgets.QSpinBox()
            editor.setRange(0, 99)
            editor.setValue(int(spec['default']))
        elif spec['tipo'] is float:
            editor = QtWidgets.QDoubleSpinBox()
            editor.setDecimals(2)
            editor.setRange(0.0, 100000.0)
            editor.setValue(float(spec['default']))
        else:
            editor = QtWidgets.QLineEdit(str(spec['default']))

        editor.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            editor.sizePolicy().verticalPolicy(),
        )

        fix_check = QtWidgets.QCheckBox()
        fix_check.setChecked(False)
        fix_check.setToolTip(self.tr('Fix'))
        fix_check.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Fixed,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )

        field_combo = QgsFieldComboBox()
        field_combo.setAllowEmptyFieldName(True)
        field_combo.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            field_combo.sizePolicy().verticalPolicy(),
        )
        field_combo.setMinimumContentsLength(10)
        field_combo.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )

        grid.addWidget(label, row, 0)
        grid.addWidget(editor, row, 1)
        grid.addWidget(fix_check, row, 2)
        grid.addWidget(field_combo, row, 3)
        return editor, fix_check, field_combo

    @staticmethod
    def _connect_mirror(src_signal, dst_widget, setter):
        """Forward ``src_signal`` to ``setter`` while blocking ``dst_widget`` signals."""
        def _sync(value):
            prev = dst_widget.blockSignals(True)
            try:
                setter(value)
            finally:
                dst_widget.blockSignals(prev)
        src_signal.connect(_sync)

    def _sync_param_pair(self, primary, mirror):
        """Keep two parameter widget triples synchronized in both directions (D2)."""
        for (src_ed, src_fix, src_fld), (dst_ed, dst_fix, dst_fld) in (
            (primary, mirror),
            (mirror, primary),
        ):
            if isinstance(src_ed, QtWidgets.QComboBox):
                self._connect_mirror(src_ed.currentIndexChanged, dst_ed, dst_ed.setCurrentIndex)
            elif isinstance(src_ed, QtWidgets.QLineEdit):
                self._connect_mirror(src_ed.textChanged, dst_ed, dst_ed.setText)
            else:
                self._connect_mirror(src_ed.valueChanged, dst_ed, dst_ed.setValue)
            self._connect_mirror(src_fix.toggled, dst_fix, dst_fix.setChecked)
            self._connect_mirror(src_fld.fieldChanged, dst_fld, dst_fld.setField)

    def _build_traffic_params_ui(self):
        """Fill taParamsGroup and taAssignParamsGroup from the D7 catalogue (D1–D3).

        Built from ``params.PARAMS`` instead of hand-written in the .ui: the
        catalogue is the single source of truth, so a parameter added there
        cannot silently miss its override widgets. Keys outside
        ``ASSIGNMENT_PARAM_KEYS`` plus ``SHARED_PARAM_KEYS`` populate
        ``taParamsGroup`` (Capacity tab); ``ASSIGNMENT_PARAM_KEYS`` populate
        ``taAssignParamsGroup`` (Assignment tab), both in catalogue order.
        Shared parameters (FFS) are mirrored across both tabs in
        ``self._traffic_param_mirrors`` and kept synchronized in both
        directions, while ``self._traffic_param_widgets`` keeps one canonical
        entry per catalogue key. Each row gives the user both ways out of
        D7(c): a global value and an optional field of the highway layer that
        wins over it.
        """
        self._traffic_param_widgets = {}
        self._traffic_param_mirrors = {}

        cap_grid = self.taParamsGrid
        assign_grid = self.taAssignParamsGrid
        self._init_param_grid(cap_grid)
        self._init_param_grid(assign_grid)

        shared_tooltip = self.tr(
            'Shared with the Capacity/Assignment tab: it feeds both the HCM '
            'base capacity and the free-flow time.'
        )

        cap_row = 1
        assign_row = 1
        for key, spec in params.PARAMS.items():
            if not self._urbano() and key in self.URBAN_PARAM_KEYS:
                continue
            in_assign = key in self.ASSIGNMENT_PARAM_KEYS
            in_shared = key in self.SHARED_PARAM_KEYS
            in_cap = (not in_assign) or in_shared
            tooltip = shared_tooltip if in_shared else None

            cap_triple = None
            if in_cap:
                cap_triple = self._add_param_row(
                    cap_grid, cap_row, spec, tooltip=tooltip)
                self._traffic_param_widgets[key] = cap_triple
                cap_row += 1

            if in_assign:
                assign_triple = self._add_param_row(
                    assign_grid, assign_row, spec, tooltip=tooltip)
                assign_row += 1
                if in_shared:
                    self._traffic_param_mirrors[key] = assign_triple
                    self._sync_param_pair(cap_triple, assign_triple)
                else:
                    self._traffic_param_widgets[key] = assign_triple

    def _traffic_overrides(self):
        """Read the parameter rows into the ``overrides`` dict of ``params.resolve``.

        Only rows with ``Fix`` checked and no layer field mapped are returned,
        tagged 'usuario' by ``params.resolve`` (D5).
        """
        overrides = {}
        for key, (editor, fix_check, field_combo) in getattr(
                self, '_traffic_param_widgets', {}).items():
            if not fix_check.isChecked():
                continue
            if field_combo.currentField():
                continue
            spec = params.PARAMS[key]
            if spec['tipo'] is bool:
                overrides[key] = bool(editor.currentIndex())
            elif isinstance(editor, QtWidgets.QLineEdit):
                overrides[key] = editor.text().strip()
            else:
                overrides[key] = editor.value()
        return overrides

    def _traffic_defaults(self):
        """Read non-fixed parameter rows whose editor differs from the catalogue default (D5).

        Returned as ``{param_id: value}`` and passed to ``params.resolve`` as
        ``defaults``, used only when the highway layer and the complementary
        layer have no data for that parameter.
        """
        defaults = {}
        for key, (editor, fix_check, field_combo) in getattr(
                self, '_traffic_param_widgets', {}).items():
            if fix_check.isChecked():
                continue
            spec = params.PARAMS[key]
            if spec['tipo'] is bool:
                val = bool(editor.currentIndex())
                if val != bool(spec['default']):
                    defaults[key] = val
            elif isinstance(editor, QtWidgets.QLineEdit):
                val = editor.text().strip()
                if val != str(spec['default']).strip():
                    defaults[key] = val
            else:
                val = editor.value()
                if abs(val - spec['tipo'](spec['default'])) > 1e-6:
                    defaults[key] = val
        return defaults

    def _traffic_field_map(self):
        """Read the mapped field combos into the ``field_map`` of ``params.resolve`` (D2).

        Only parameters with a field picked are returned, as
        ``{param_id: field_name}``.
        """
        return {
            key: field_combo.currentField()
            for key, (_editor, _fix, field_combo) in getattr(
                self, '_traffic_param_widgets', {}).items()
            if field_combo.currentField()
        }

    def _class_table_path(self):
        """Return the user-chosen class-table CSV path, or None when empty."""
        if not self._urbano() or not hasattr(self, 'taClassTableFile'):
            return None
        path = (self.taClassTableFile.filePath() or '').strip()
        return path or None

    def _read_class_table(self):
        """Read the optional CSV class table via ``params.ler_tabela_classes``.

        Returns:
            tuple: ``(ok, tabela_classes)`` where ``tabela_classes`` is a dict
                when a valid CSV is selected, ``None`` when the field is empty,
                or ``(False, None)`` after pushing a critical message on read
                or validation failure.
        """
        path = self._class_table_path()
        if path is None:
            return True, None
        try:
            return True, params.ler_tabela_classes(path)
        except (OSError, ValueError, csv.Error) as err:
            self._push_message(
                self.tr("Could not read class table '{}': {}").format(path, err),
                level='critical',
            )
            return False, None

    def _traffic_method(self):
        """Return the selected assignment method id ('aon', 'msa', 'fw', 'cfw', 'bfw' or 'sue')."""
        return self.TRAFFIC_METHODS[self.taMethod.currentIndex()]

    # --- Demand classes, matrix unit and conversion factors (issues #4, #7) --

    UNIT_HOUR = 'hora'
    UNIT_DAY = 'dia'
    UNIT_PERIOD = 'periodo'
    # Canonical (untranslated) unit labels stored in the summary table.
    UNIT_LABELS = {
        'hora': 'veh/h (peak hour)',
        'dia': 'veh/day (AADT)',
        'periodo': 'veh/period (N hours)',
    }

    def _build_class_ui(self):
        """Create the "Demand classes" group, the matrix unit combo and the K field.

        The group goes right under the Assignment group. An empty class table
        keeps the single-class behaviour (``taValueField``); with one or more
        rows the run is multiclass in PCE.
        """
        group = QtWidgets.QGroupBox(self.tr('Demand classes'))
        group.setObjectName('taClassGroup')
        grid = QtWidgets.QGridLayout(group)
        self.taClassGroup = group

        hint = QtWidgets.QLabel(self.tr(
            'Empty table: single class (the demand field above). One row per '
            'class: multiclass equilibrium in PCE (passenger-car equivalents).'))
        hint.setWordWrap(True)
        grid.addWidget(hint, 0, 0, 1, 3)

        table = QtWidgets.QTableWidget(0, 3)
        table.setObjectName('taClassTable')
        table.setHorizontalHeaderLabels(
            [self.tr('Field'), self.tr('PCE'), self.tr('Heavy')])
        table.horizontalHeader().setStretchLastSection(False)
        table.horizontalHeader().setSectionResizeMode(
            0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        table.setMinimumHeight(110)
        table.setToolTip(self.tr(
            'PCE (UCP) is the passenger-car equivalent of one vehicle of the '
            'class. All classes share one cost: BPR on the total flow in PCE.'))
        self.taClassTable = table
        grid.addWidget(table, 1, 0, 1, 3)

        self.taClassAdd = QtWidgets.QPushButton(self.tr('Add class'))
        self.taClassRemove = QtWidgets.QPushButton(self.tr('Remove class'))
        self.taClassPnt = QtWidgets.QPushButton(self.tr('PNT preset'))
        self.taClassPnt.setToolTip(self.tr(
            'PNT = Pesquisa Nacional de Tráfego. Fills the three PNT classes '
            '(L, P_I, P_II) with the DNIT PCE values, matrix unit veh/day (AADT), '
            'capacity unit veh/h and K = 0.10 (cap/h ÷ cap/day ratio inferred '
            'from DNIT Table 3.1; not a DNIT model parameter). With daily '
            'capacities on the layer, switch Capacity unit to veh/day instead. '
            'Editable.'))
        grid.addWidget(self.taClassAdd, 2, 0)
        grid.addWidget(self.taClassRemove, 2, 1)
        grid.addWidget(self.taClassPnt, 2, 2)
        self.taImportClassMatrices = QtWidgets.QPushButton(
            self.tr('Import class matrices (XLSX/CSV)…'))
        self.taImportClassMatrices.setToolTip(self.tr(
            'Reads wide zone × zone matrices, one per class: an XLSX (each sheet '
            'with O/D in A1 is a class) or several CSV files (the file name is '
            'the class). Writes the long table matriz_od_classes to the output '
            'GeoPackage and fills the class table.'))
        grid.addWidget(self.taImportClassMatrices, 3, 0, 1, 3)
        self.tabAllocationLayout.insertWidget(1, group)

        # Matrix unit, K, period N, capacity unit and two-way directional
        # factor D live in the Assignment grid (they also apply to a single class).
        self.taLabelMatrixUnit = QtWidgets.QLabel(self.tr('Matrix unit'))
        self.taMatrixUnit = QtWidgets.QComboBox()
        self.taMatrixUnit.addItem(self.tr('veh/h (peak hour)'), self.UNIT_HOUR)
        self.taMatrixUnit.addItem(self.tr('veh/day (AADT)'), self.UNIT_DAY)
        self.taMatrixUnit.addItem(self.tr('veh/period (N hours)'), self.UNIT_PERIOD)
        self.taLabelPeakFactorK = QtWidgets.QLabel(self.tr('Peak-hour factor K'))
        self.taPeakFactorK = QtWidgets.QDoubleSpinBox()
        self.taPeakFactorK.setDecimals(4)
        self.taPeakFactorK.setRange(0.0, 1.0)
        self.taPeakFactorK.setSingleStep(0.01)
        self.taPeakFactorK.setValue(0.0)
        self.taPeakFactorK.setToolTip(self.tr(
            'Peak-hour demand = K × daily/period demand (0 < K ≤ 1). Required '
            'with veh/day or veh/period; 0 means "not informed" and blocks the run.'))
        self.taLabelPeriodHours = QtWidgets.QLabel(self.tr('Period (N hours)'))
        self.taLabelPeriodHours.setObjectName('taLabelPeriodHours')
        self.taPeriodHours = QtWidgets.QDoubleSpinBox()
        self.taPeriodHours.setObjectName('taPeriodHours')
        self.taPeriodHours.setDecimals(0)
        self.taPeriodHours.setRange(0.0, 24.0)
        self.taPeriodHours.setSingleStep(1.0)
        self.taPeriodHours.setValue(0.0)
        self.taPeriodHours.setToolTip(self.tr(
            'Duration N of the matrix period, in hours (N > 0). Required with '
            'veh/period; 0 means "not informed" and blocks the run.'))
        self.taLabelCapacityUnit = QtWidgets.QLabel(self.tr('Capacity unit'))
        self.taLabelCapacityUnit.setObjectName('taLabelCapacityUnit')
        self.taCapacityUnit = QtWidgets.QComboBox()
        self.taCapacityUnit.setObjectName('taCapacityUnit')
        self.taCapacityUnit.addItem(self.tr('veh/h'), self.UNIT_HOUR)
        self.taCapacityUnit.addItem(self.tr('veh/day (AADT)'), self.UNIT_DAY)
        self.taCapacityUnit.setToolTip(self.tr(
            'Unit of the link capacity column. With veh/day, the OD matrix '
            'must also be veh/day, peak-hour factor K is ignored, and every '
            'link must have an informed capacity (no HCM fallback).'))
        self.taTwoWayCheck = QtWidgets.QCheckBox(
            self.tr('Two-way matrix (apply directional split D)'))
        self.taTwoWayCheck.setObjectName('taTwoWayCheck')
        self.taTwoWayCheck.setChecked(False)
        self.taTwoWayCheck.setToolTip(self.tr(
            'Tick when the OD matrix holds two-way demand and must be '
            'multiplied by the directional factor D (0.5 ≤ D ≤ 1).'))
        self.taLabelDirSplit = QtWidgets.QLabel(self.tr('Directional factor D'))
        self.taLabelDirSplit.setObjectName('taLabelDirSplit')
        self.taDirSplit = QtWidgets.QDoubleSpinBox()
        self.taDirSplit.setObjectName('taDirSplit')
        self.taDirSplit.setDecimals(4)
        self.taDirSplit.setRange(0.0, 1.0)
        self.taDirSplit.setSingleStep(0.05)
        self.taDirSplit.setValue(0.0)
        self.taDirSplit.setToolTip(self.tr(
            'Directional factor D (0.5 ≤ D ≤ 1). Required when the matrix is '
            'two-way; 0 means "not informed" and blocks the run.'))

        self.taAssignGrid.addWidget(self.taLabelMatrixUnit, 15, 0)
        self.taAssignGrid.addWidget(self.taMatrixUnit, 15, 1)
        self.taAssignGrid.addWidget(self.taLabelPeakFactorK, 15, 2)
        self.taAssignGrid.addWidget(self.taPeakFactorK, 15, 3)
        self.taAssignGrid.addWidget(self.taLabelPeriodHours, 16, 0)
        self.taAssignGrid.addWidget(self.taPeriodHours, 16, 1)
        self.taAssignGrid.addWidget(self.taLabelCapacityUnit, 16, 2)
        self.taAssignGrid.addWidget(self.taCapacityUnit, 16, 3)
        self.taAssignGrid.addWidget(self.taTwoWayCheck, 17, 0, 1, 2)
        self.taAssignGrid.addWidget(self.taLabelDirSplit, 17, 2)
        self.taAssignGrid.addWidget(self.taDirSplit, 17, 3)

        # Explicit helper button in the Calibration group to fill 1/f (D5).
        self.taApplyCalibFactor = QtWidgets.QPushButton(
            self.tr('Use 1/f from matrix unit'))
        self.taApplyCalibFactor.setObjectName('taApplyCalibFactor')
        self.taApplyCalibFactor.setToolTip(self.tr(
            'Sets the Model → count factor to 1/f (f = K × D from the matrix '
            'unit and two-way settings) so peak-hour modelled flows compare '
            'against counts in the matrix unit.'))
        self.taCalibGrid.addWidget(self.taApplyCalibFactor, 4, 2, 1, 2)

        self._preset_pnt = False
        self.taClassAdd.clicked.connect(self._on_class_add)
        self.taClassRemove.clicked.connect(self._on_class_remove)
        self.taClassPnt.clicked.connect(self._apply_pnt_preset)
        self.taImportClassMatrices.clicked.connect(self.import_class_matrices)
        self.taMatrixUnit.currentIndexChanged.connect(self._update_traffic_tab_state)
        self.taCapacityUnit.currentIndexChanged.connect(self._update_traffic_tab_state)
        self.taTwoWayCheck.toggled.connect(self._update_traffic_tab_state)
        self.taApplyCalibFactor.clicked.connect(self._apply_calib_factor)

    def _build_gravity_ui(self):
        """Create the "Demand model (gravity)" group in the Assignment tab (D7).

        The group goes right under the "Demand classes" group.
        """
        group = QtWidgets.QGroupBox(self.tr('Demand model (gravity)'))
        group.setObjectName('taGravityGroup')
        grid = QtWidgets.QGridLayout(group)
        self.taGravityGroup = group

        hint = QtWidgets.QLabel(self.tr(
            'Single class only. Calibrates the impedance parameter on the '
            'observed OD matrix (mean travel time) and redistributes the '
            'demand with double-constrained balancing (Furness).'))
        hint.setWordWrap(True)
        grid.addWidget(hint, 0, 0, 1, 4)

        self.taGravityLabelFunction = QtWidgets.QLabel(self.tr('Impedance function'))
        self.taGravityFunction = QtWidgets.QComboBox()
        self.taGravityFunction.setObjectName('taGravityFunction')
        self.taGravityFunction.addItem(self.tr('Exponential'), 'exponencial')
        self.taGravityFunction.addItem(self.tr('Power'), 'potencia')
        self.taGravityFunction.addItem(self.tr('Gamma'), 'gama')
        self.taGravityLabelShape = QtWidgets.QLabel(self.tr('Shape exponent a'))
        self.taGravityShape = QtWidgets.QDoubleSpinBox()
        self.taGravityShape.setObjectName('taGravityShape')
        self.taGravityShape.setDecimals(3)
        self.taGravityShape.setRange(0.0, 10.0)
        self.taGravityShape.setSingleStep(0.1)
        self.taGravityShape.setValue(1.0)
        self.taGravityShape.setToolTip(self.tr(
            'Shape exponent a of the gamma function c^-a · exp(-β·c). Only '
            'beta is calibrated.'))
        grid.addWidget(self.taGravityLabelFunction, 1, 0)
        grid.addWidget(self.taGravityFunction, 1, 1)
        grid.addWidget(self.taGravityLabelShape, 1, 2)
        grid.addWidget(self.taGravityShape, 1, 3)

        self.taGravityLabelProd = QtWidgets.QLabel(self.tr('Production field'))
        self.taGravityProdField = QgsFieldComboBox()
        self.taGravityProdField.setObjectName('taGravityProdField')
        self.taGravityLabelAttr = QtWidgets.QLabel(self.tr('Attraction field'))
        self.taGravityAttrField = QgsFieldComboBox()
        self.taGravityAttrField.setObjectName('taGravityAttrField')
        numeric = (QgsFieldProxyModel.Filter.Numeric
                   if hasattr(QgsFieldProxyModel, 'Filter')
                   else QgsFieldProxyModel.Numeric)
        for combo in (self.taGravityProdField, self.taGravityAttrField):
            combo.setFilters(numeric)
            combo.setAllowEmptyFieldName(True)
            combo.setToolTip(self.tr(
                'Numeric field of the centroids layer, in the unit of the OD '
                'matrix. Empty: uses the margins of the observed matrix.'))
        grid.addWidget(self.taGravityLabelProd, 2, 0)
        grid.addWidget(self.taGravityProdField, 2, 1)
        grid.addWidget(self.taGravityLabelAttr, 2, 2)
        grid.addWidget(self.taGravityAttrField, 2, 3)

        self.taGravityFeedback = QtWidgets.QCheckBox(
            self.tr('Feedback with assignment'))
        self.taGravityFeedback.setObjectName('taGravityFeedback')
        self.taGravityFeedback.setChecked(False)
        self.taGravityFeedback.setToolTip(self.tr(
            'Repeats distribution and assignment (MSA on the matrices) until '
            'the matrix stops changing. Beta stays fixed.'))
        grid.addWidget(self.taGravityFeedback, 3, 0, 1, 4)

        self.taGravityLabelMaxIter = QtWidgets.QLabel(self.tr('Max iterations'))
        self.taGravityMaxIter = QtWidgets.QSpinBox()
        self.taGravityMaxIter.setObjectName('taGravityMaxIter')
        self.taGravityMaxIter.setRange(1, 100)
        self.taGravityMaxIter.setValue(10)
        self.taGravityLabelTol = QtWidgets.QLabel(self.tr('Tolerance'))
        self.taGravityTol = QtWidgets.QDoubleSpinBox()
        self.taGravityTol.setObjectName('taGravityTol')
        self.taGravityTol.setDecimals(4)
        self.taGravityTol.setRange(0.0001, 1.0)
        self.taGravityTol.setSingleStep(0.005)
        self.taGravityTol.setValue(0.01)
        self.taGravityTol.setToolTip(self.tr(
            'Relative difference between successive matrices.'))
        grid.addWidget(self.taGravityLabelMaxIter, 4, 0)
        grid.addWidget(self.taGravityMaxIter, 4, 1)
        grid.addWidget(self.taGravityLabelTol, 4, 2)
        grid.addWidget(self.taGravityTol, 4, 3)

        self.taGravityRun = QtWidgets.QPushButton(self.tr('Run gravity model'))
        self.taGravityRun.setObjectName('taGravityRun')
        self.taGravityRun.setToolTip(self.tr(
            'Assigns the observed matrix, calibrates beta, redistributes the '
            'demand and writes the table matriz_od_gravidade (same unit as '
            'the input matrix) to the output GeoPackage.'))
        grid.addWidget(self.taGravityRun, 5, 0, 1, 4)

        self.tabAllocationLayout.insertWidget(
            self.tabAllocationLayout.indexOf(self.taClassGroup) + 1, group)
        self.taGravityFunction.currentIndexChanged.connect(
            self._update_traffic_tab_state)
        self.taGravityFeedback.toggled.connect(self._update_traffic_tab_state)

    def _build_skim_ui(self):
        """Create the skim-matrix option in the Assignment grid (D3)."""
        self.taSkimCheck = QtWidgets.QCheckBox(
            self.tr('Save skim matrix (time and distance)'))
        self.taSkimCheck.setObjectName('taSkimCheck')
        self.taSkimCheck.setChecked(False)
        self.taSkimCheck.setToolTip(self.tr(
            'Writes the zone × zone skim table (<table>_skim) with congested '
            'time, free-flow time and distance to the output GeoPackage.'))
        self.taAssignGrid.addWidget(self.taSkimCheck, 18, 0, 1, 4)

    def _build_contraction_ui(self):
        """Create the degree-2 node contraction option in the Assignment grid (D8)."""
        self.taContractCheck = QtWidgets.QCheckBox(
            self.tr('Contract degree-2 nodes'))
        self.taContractCheck.setObjectName('taContractCheck')
        self.taContractCheck.setChecked(True)
        self.taContractCheck.setToolTip(self.tr(
            'Merges chains of degree-2 nodes before allocating, with the same '
            'flows per original arc. Only AoN/MSA/FW/CFW/BFW in Assignment and '
            'in the gravity model; SUE, ODME, calibration, select link and '
            'skims use the original network.'))
        self.taAssignGrid.addWidget(self.taContractCheck, 19, 0, 1, 4)

    def _build_gmns_ui(self):
        """Create the GMNS import button (Network) and export option (Assignment), decision 9."""
        self.taImportGmns = QtWidgets.QPushButton(self.tr('Import GMNS…'))
        self.taImportGmns.setObjectName('taImportGmns')
        self.taImportGmns.setToolTip(self.tr(
            'Reads node.csv and link.csv (and movement.csv, if any) of a GMNS '
            'folder, writes the network to the output GeoPackage and selects it '
            'as the highway layer. Coordinates must be WGS84 degrees; they are '
            'reprojected to the metric CRS of the study area.'))
        self.taNetworkGrid.addWidget(self.taImportGmns, 10, 0, 1, 2)

        self.taExportGmnsCheck = QtWidgets.QCheckBox(self.tr('Export GMNS'))
        self.taExportGmnsCheck.setObjectName('taExportGmnsCheck')
        self.taExportGmnsCheck.setChecked(False)
        self.taExportGmnsCheck.setToolTip(self.tr(
            'After the assignment, writes the network and the result as GMNS '
            '(node.csv, link.csv with volume and vc) in the folder '
            '<GeoPackage name>_gmns_<table>, next to the output GeoPackage.'))
        self.taAssignGrid.addWidget(self.taExportGmnsCheck, 20, 0, 1, 4)

    def _build_select_link_ui(self):
        """Create the Select link analysis button in the Assignment tab (D4)."""
        self.taSelectLinkButton = QtWidgets.QPushButton(
            self.tr('Select link analysis'))
        self.taSelectLinkButton.setObjectName('taSelectLinkButton')
        self.taSelectLinkButton.setToolTip(self.tr(
            'Select one or more arcs on the assignment layer (or posts on the '
            'count-posts layer) to decompose the traffic crossing them into '
            'arc flows, OD submatrix and desire lines.'))
        self.taAssignButtonsLayout.addWidget(self.taSelectLinkButton)

    def _class_field_combo(self, field=''):
        """New numeric field combo of a class row, pointed at the matrix layer."""
        combo = QgsFieldComboBox()
        combo.setAllowEmptyFieldName(True)
        combo.setFilters(
            QgsFieldProxyModel.Filter.Numeric
            if hasattr(QgsFieldProxyModel, 'Filter')
            else QgsFieldProxyModel.Numeric)
        combo.setLayer(self.taMatrixCombo.currentLayer())
        if field:
            combo.setField(field)
        combo.fieldChanged.connect(self._on_class_field_changed)
        return combo

    def _add_class_row(self, field='', ucp='', heavy=False):
        """Append a row (Field, PCE, Heavy) to the class table."""
        table = self.taClassTable
        row = table.rowCount()
        table.insertRow(row)
        table.setCellWidget(row, 0, self._class_field_combo(field))
        edit = QtWidgets.QLineEdit(str(ucp))
        edit.setValidator(QDoubleValidator(0.0, 1.0e6, 4, edit))
        edit.setPlaceholderText(self.tr('required'))
        table.setCellWidget(row, 1, edit)
        check = QtWidgets.QCheckBox()
        check.setChecked(bool(heavy))
        table.setCellWidget(row, 2, check)

    def _on_class_field_changed(self):
        """Sync ODME class combos and tab state when a demand class field changes."""
        self._refresh_odme_count_classes()
        self._update_traffic_tab_state()

    def _on_class_add(self):
        """"Add class": a blank row; the preset no longer applies unchanged."""
        self._preset_pnt = False
        self._add_class_row()
        self._refresh_odme_count_classes()
        self._update_traffic_tab_state()

    def _on_class_remove(self):
        """"Remove class": drop the selected row (or the last one)."""
        table = self.taClassTable
        row = table.currentRow()
        if row < 0:
            row = table.rowCount() - 1
        if row >= 0:
            table.removeRow(row)
        self._preset_pnt = False
        self._refresh_odme_count_classes()
        self._update_traffic_tab_state()

    def _apply_pnt_preset(self):
        """"PNT preset": the 3 PNT classes, matrix veh/day (AADT), capacity veh/h and K = 0.10.

        Each Field is matched by name to a column of the matrix layer (blank
        when there is none, which blocks the run until the user picks one).
        Forces ``taCapacityUnit`` to ``veh/h`` so K = ``PRESET_PNT_K`` (the
        cap/h ÷ cap/day ratio inferred from DNIT Table 3.1, not a DNIT model
        parameter) stays active; with daily capacities on the layer, the user
        can switch Capacity unit to ``veh/day`` instead. Values come from
        ``multiclass.PRESET_PNT`` / ``PRESET_PNT_K`` and stay editable.
        """
        layer = self.taMatrixCombo.currentLayer()
        nomes = [f.name() for f in layer.fields()] if layer is not None else []
        self.taClassTable.setRowCount(0)
        for nome, ucp, pesado in multiclass.PRESET_PNT:
            self._add_class_row(nome if nome in nomes else '', '{:g}'.format(ucp), pesado)
        self.taMatrixUnit.setCurrentIndex(self.taMatrixUnit.findData(self.UNIT_DAY))
        self.taCapacityUnit.setCurrentIndex(self.taCapacityUnit.findData(self.UNIT_HOUR))
        self.taPeakFactorK.setValue(multiclass.PRESET_PNT_K)
        self._preset_pnt = True
        self._refresh_odme_count_classes()
        self._update_traffic_tab_state()

    def _build_class_matrix_layer(self, linhas, classes, layer_name='matriz_od_classes'):
        """Memory table (Origem, Destino, one double column per class), loaded in batches."""
        ids = [v for o, d, _c in linhas for v in (o, d)]
        texto = any(isinstance(v, str) for v in ids)
        grande = (not texto) and any(abs(v) > 2147483647 for v in ids)
        tipo_id = 'string' if texto else ('int64' if grande else 'int')
        layer = QgsVectorLayer('None', layer_name, 'memory')
        provider = layer.dataProvider()
        provider.addAttributes(
            [outputs._create_field('Origem', tipo_id), outputs._create_field('Destino', tipo_id)]
            + [outputs._create_field(c, 'double') for c in classes])
        layer.updateFields()
        lote = []
        for o, d, valores in linhas:
            feat = QgsFeature(layer.fields())
            feat.setAttributes([o, d] + [float(valores.get(c, 0.0)) for c in classes])
            lote.append(feat)
            if len(lote) >= 20000:
                provider.addFeatures(lote)
                lote = []
        if lote:
            provider.addFeatures(lote)
        layer.updateExtents()
        return layer

    def _fill_classes_from_import(self, classes):
        """Fill the class table from imported class names, matching ``PRESET_PNT``.

        Names that match a preset class get its PCE and Heavy flag. When all
        three PNT classes are present the rows follow the preset order, the
        matrix unit becomes veh/day, the capacity unit becomes veh/h with
        K = ``PRESET_PNT_K`` and the preset counts as in use (provenance
        ``padrao``). Otherwise PCE of the unmatched classes stays empty and
        the run is blocked until the user fills it.

        Returns:
            bool: True when the PNT preset was applied.
        """
        preset = {nome: (ucp, pesado) for nome, ucp, pesado in multiclass.PRESET_PNT}
        todos = set(classes) == set(preset) and len(classes) == len(preset)
        ordem = [n for n, _u, _p in multiclass.PRESET_PNT] if todos else list(classes)
        self.taClassTable.setRowCount(0)
        for nome in ordem:
            ucp, pesado = preset.get(nome, (None, False))
            self._add_class_row(nome, '' if ucp is None else '{:g}'.format(ucp), pesado)
        self._preset_pnt = todos
        if todos:
            self.taMatrixUnit.setCurrentIndex(self.taMatrixUnit.findData(self.UNIT_DAY))
            self.taCapacityUnit.setCurrentIndex(self.taCapacityUnit.findData(self.UNIT_HOUR))
            self.taPeakFactorK.setValue(multiclass.PRESET_PNT_K)
        self._refresh_odme_count_classes()
        return todos

    def import_class_matrices(self):
        """"Import class matrices": wide XLSX/CSV matrices -> long table + class table.

        One XLSX gives one class per sheet; several CSV files give one class per
        file (name without extension). The long table ``matriz_od_classes`` is
        written to the output GeoPackage, selected as the OD matrix, and the
        class table is filled. The message reports classes, pairs, totals per
        class and the intrazonal total (which the assignment ignores); zones
        missing in a class or non-numeric cells turn it into a warning.
        """
        paths, _flt = QFileDialog.getOpenFileNames(
            self, self.tr('Import class matrices'), '',
            self.tr('Matrices (*.xlsx *.csv)'))
        if not paths:
            return
        xlsx = [p for p in paths if p.lower().endswith('.xlsx')]
        csvs = [p for p in paths if p.lower().endswith('.csv')]
        if len(xlsx) + len(csvs) != len(paths) or (xlsx and csvs) or len(xlsx) > 1:
            self._push_message(self.tr(
                'Choose either a single XLSX (one class per sheet) or one or '
                'more CSV files (one class per file).'), level='critical')
            return
        progress = (self._push_progress(self.tr('Reading class matrices…'))
                    if iface is not None and iface.messageBar() is not None else None)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            try:
                if xlsx:
                    linhas, classes, rel = od_matrix.ler_matrizes_xlsx(xlsx[0])
                else:
                    nomes = [os.path.splitext(os.path.basename(p))[0] for p in csvs]
                    if len(set(nomes)) != len(nomes):
                        self._push_message(self.tr(
                            'Two CSV files have the same name: the file name is the class.'),
                            level='critical')
                        return
                    linhas, classes, rel = od_matrix.ler_matrizes_csv(dict(zip(nomes, csvs)))
            except (od_matrix.MatrixFormatError, OSError) as err:
                self._push_message(
                    self.tr('Could not read the matrices: {}').format(err), level='critical')
                return
            if not linhas:
                self._push_message(self.tr('The matrices have no OD pair with demand.'),
                                   level='critical')
                return
            tabela_cls = self._nome_tabela('matriz_od_classes')
            mem = self._build_class_matrix_layer(
                linhas, classes, layer_name=tabela_cls)
            try:
                out_layer = self._write_layer_to_gpkg(mem, tabela_cls)
            except RuntimeError as err:
                self._push_message(
                    self.tr('Could not write the table: {}').format(err), level='critical')
                return
            if out_layer is None:
                out_layer = mem
                QgsProject.instance().addMapLayer(mem)
        finally:
            QApplication.restoreOverrideCursor()
            if iface is not None and progress is not None:
                iface.messageBar().popWidget(progress)

        self.taMatrixCombo.setLayer(out_layer)
        self._traffic_matrix_changed()
        self.taOriginField.setField('Origem')
        self.taDestField.setField('Destino')
        preset = self._fill_classes_from_import(classes)
        self._update_traffic_tab_state()

        totais = '; '.join('{}: {:.0f}'.format(c, rel['total_por_classe'][c]) for c in classes)
        diag = '; '.join('{}: {:.0f}'.format(c, rel['diagonal_por_classe'][c]) for c in classes)
        notes = [
            self.tr('{} class(es), {} OD pairs, table matriz_od_classes').format(
                len(classes), len(linhas)),
            self.tr('totals: {}').format(totais),
            self.tr('intrazonal totals (ignored by the assignment): {}').format(diag),
        ]
        if preset:
            notes.append(self.tr('PNT preset applied (PCE, unit veh/day, K)'))
        else:
            notes.append(self.tr(
                'fill the PCE of each class before assigning (no PNT preset match)'))
        aviso = False
        faltam = {c: z for c, z in rel['zonas_faltantes'].items() if z}
        if faltam:
            aviso = True
            notes.append(self.tr('zones missing in some classes (treated as 0): {}').format(
                '; '.join('{}: {}'.format(c, self._format_zone_ids(z))
                          for c, z in faltam.items())))
        ignoradas = {c: n for c, n in rel['nao_numericas'].items() if n}
        if ignoradas:
            aviso = True
            notes.append(self.tr('non-numeric cells ignored: {}').format(
                '; '.join('{}: {}'.format(c, n) for c, n in ignoradas.items())))
        self._push_message(self.tr('Imported — {}').format(' — '.join(notes)),
                           level='warning' if aviso else 'success')

    def _is_multiclass(self):
        """True when the class table has at least one row."""
        return self.taClassTable.rowCount() >= 1

    @staticmethod
    def _parse_number(text):
        """Parse a number typed in the locale or with a dot; None when invalid."""
        text = (text or '').strip()
        if not text:
            return None
        value, ok = QLocale().toDouble(text)
        if ok:
            return value
        try:
            return float(text.replace(',', '.'))
        except ValueError:
            return None

    def _class_specs(self):
        """Rows of the class table as dicts (row, field, ucp, heavy)."""
        specs = []
        for row in range(self.taClassTable.rowCount()):
            combo = self.taClassTable.cellWidget(row, 0)
            edit = self.taClassTable.cellWidget(row, 1)
            check = self.taClassTable.cellWidget(row, 2)
            specs.append({
                'row': row + 1,
                'field': combo.currentField() if combo is not None else '',
                'ucp': self._parse_number(edit.text()) if edit is not None else None,
                'heavy': bool(check.isChecked()) if check is not None else False,
            })
        return specs

    def _validate_class_inputs(self):
        """Check the class table; push a warning naming the row and return None on error.

        Returns:
            list | None: the specs from ``_class_specs`` when valid.
        """
        import math
        specs = self._class_specs()
        seen = set()
        for spec in specs:
            row, field, ucp = spec['row'], spec['field'], spec['ucp']
            if not field:
                self._push_message(self.tr(
                    'Demand classes: row {0} has no field selected.').format(row))
                return None
            if field in seen:
                self._push_message(self.tr(
                    "Demand classes: field '{1}' is used more than once "
                    "(row {0}).").format(row, field))
                return None
            seen.add(field)
            if ucp is None or not math.isfinite(ucp) or ucp <= 0.0:
                self._push_message(self.tr(
                    "Demand classes: row {0} ('{1}') needs a PCE greater "
                    "than zero.").format(row, field))
                return None
        return specs

    def _unit_is_daily(self):
        return self.taMatrixUnit.currentData() == self.UNIT_DAY

    def _capacity_daily(self):
        """True when the capacity unit selector is set to veh/day."""
        return self.taCapacityUnit.currentData() == self.UNIT_DAY

    def _input_conversion(self):
        """Validate capacity unit, matrix unit, period N, K and directional factor D (D3).

        With capacity unit ``veh/day``, the OD matrix must also be ``veh/day``
        and flow-dependent intersection delay (hourly Akçelik) must be off; K
        is ignored (``k=None``) and the conversion factor comes solely from D.

        Returns:
            tuple[bool, dict | None]: ``(False, None)`` when a required field
            is missing, incompatible or out of range (after pushing a warning);
            ``(True, None)`` when no multiplicative conversion is needed
            (``veh/h`` without two-way, or ``veh/day`` capacity + ``veh/day``
            matrix without two-way); otherwise ``(True, conv)`` with keys
            ``unidade``, ``unidade_capacidade``, ``periodo_h``, ``fator_k``,
            ``fator_d`` and ``fator_conversao``.
        """
        unit = self.taMatrixUnit.currentData()
        cap_unit = self.taCapacityUnit.currentData()
        cap_daily = self._capacity_daily()
        two_way = self.taTwoWayCheck.isChecked()

        if cap_daily:
            if unit != self.UNIT_DAY:
                self._push_message(self.tr(
                    'The capacity unit is veh/day: set the matrix unit to '
                    'veh/day (AADT) before running.'))
                return False, None
            if self._atraso_fluxo():
                self._push_message(self.tr(
                    'The capacity unit is veh/day: disable "Flow-dependent '
                    'intersection delay (Akçelik approach)" before running '
                    '(approach capacities are hourly).'))
                return False, None

        periodo_h = None
        if not cap_daily and unit == self.UNIT_PERIOD:
            n = self.taPeriodHours.value()
            if not (n > 0.0):
                self._push_message(self.tr(
                    'The matrix unit is veh/period: set the period duration N '
                    '(N > 0 hours) before running.'))
                return False, None
            periodo_h = n

        k = None
        if not cap_daily and unit in (self.UNIT_DAY, self.UNIT_PERIOD):
            k_val = self.taPeakFactorK.value()
            if not (0.0 < k_val <= 1.0):
                if unit == self.UNIT_DAY:
                    self._push_message(self.tr(
                        'The matrix unit is veh/day: set the peak-hour factor K '
                        '(0 < K ≤ 1) before running.'))
                else:
                    self._push_message(self.tr(
                        'The matrix unit is veh/period: set the peak-hour factor K '
                        '(0 < K ≤ 1) before running.'))
                return False, None
            k = k_val

        d = None
        if two_way:
            d_val = self.taDirSplit.value()
            if not (0.5 <= d_val <= 1.0):
                self._push_message(self.tr(
                    'The matrix is marked as two-way: set the directional factor D '
                    '(0.5 ≤ D ≤ 1) before running.'))
                return False, None
            d = d_val

        fator = multiclass.fator_conversao(k=k, d=d)
        if fator is None:
            return True, None
        return True, {
            'unidade': unit,
            'unidade_capacidade': cap_unit,
            'periodo_h': periodo_h,
            'fator_k': k,
            'fator_d': d,
            'fator_conversao': fator,
        }

    def _apply_calib_factor(self):
        """Set Model → count factor to 1/f from the current conversion (D5)."""
        ok, conv = self._input_conversion()
        if not ok or conv is None:
            return
        inv_f = 1.0 / conv['fator_conversao']
        self.taCalibFactor.setValue(inv_f)
        self._push_message(
            self.tr('Model → count factor set to 1/f = {:g} ({}).').format(
                inv_f, self._conv_unit_note(conv)
            ),
            level='info',
        )

    def _ucp_is_preset(self):
        """True when the PNT preset was applied and PCE/heavy values are unchanged."""
        if not self._preset_pnt:
            return False
        specs = self._class_specs()
        if len(specs) != len(multiclass.PRESET_PNT):
            return False
        for spec, (_n, ucp, pesado) in zip(specs, multiclass.PRESET_PNT):
            if spec['ucp'] is None or abs(spec['ucp'] - ucp) > 1e-9:
                return False
            if spec['heavy'] != pesado:
                return False
        return True

    def _k_is_preset(self):
        """True when the preset was applied and unit, capacity unit and K are unchanged."""
        return (self._preset_pnt and not self._capacity_daily()
                and self._unit_is_daily()
                and abs(self.taPeakFactorK.value() - multiclass.PRESET_PNT_K) < 1e-9)

    def _annotate_stats(self, stats, specs, conv):
        """Add unit, conversion factors, PCE and their provenance to the stats (D4).

        ``conv`` is the dict from ``_input_conversion``; it is None for
        ``veh/h`` without the two-way flag and for ``veh/day`` capacity with
        ``veh/day`` matrix without two-way. ``unidade_capacidade`` is recorded
        in both modes ('hora' or 'dia'); ``fator_k`` is never written when
        the capacity unit is ``veh/day``.
        """
        stats = dict(stats)
        cap_unit = (
            conv['unidade_capacidade']
            if conv is not None and conv.get('unidade_capacidade') is not None
            else self.taCapacityUnit.currentData()
        )
        cap_daily = cap_unit == self.UNIT_DAY
        stats['unidade_capacidade'] = cap_unit
        if specs or conv is not None or cap_daily:
            if conv is not None and conv.get('periodo_h') is not None:
                stats['unidade_matriz'] = 'veh/period ({:g} h)'.format(
                    conv['periodo_h'])
            else:
                stats['unidade_matriz'] = self.UNIT_LABELS[
                    self.taMatrixUnit.currentData()]
        if conv is not None:
            if conv.get('periodo_h') is not None:
                stats['periodo_h'] = conv['periodo_h']
            if not cap_daily and conv.get('fator_k') is not None:
                stats['fator_k'] = conv['fator_k']
                stats['fator_k_origem'] = 'padrao' if self._k_is_preset() else 'usuario'
            if conv.get('fator_d') is not None:
                stats['fator_d'] = conv['fator_d']
            stats['fator_conversao'] = conv['fator_conversao']
        if specs:
            stats['ucp_origem'] = 'padrao' if self._ucp_is_preset() else 'usuario'
        return stats

    def _conv_unit_note(self, conv):
        """'matrix unit: …' note with unit, N, K and D from the conversion dict (D4)."""
        cap_daily = (
            conv.get('unidade_capacidade') == self.UNIT_DAY
            if conv is not None and conv.get('unidade_capacidade') is not None
            else self._capacity_daily()
        )
        if cap_daily:
            text = self.tr(
                'matrix unit: veh/day (AADT), capacity unit: veh/day (no K)')
            if conv is not None and conv.get('fator_d') is not None:
                text += ', ' + self.tr('D = {:g}').format(conv['fator_d'])
            return text
        unit = conv.get('unidade')
        if unit == self.UNIT_DAY:
            text = self.tr('matrix unit: veh/day (AADT), K = {:g}').format(
                conv.get('fator_k'))
        elif unit == self.UNIT_PERIOD:
            text = self.tr(
                'matrix unit: veh/period (N hours), N = {:g} h, K = {:g}'
            ).format(conv.get('periodo_h'), conv.get('fator_k'))
        else:
            text = self.tr('matrix unit: veh/h (peak hour)')
        if conv.get('fator_d') is not None:
            text += ', ' + self.tr('D = {:g}').format(conv['fator_d'])
        return text

    def _class_notes(self, stats, specs, conv):
        """Translated notes about classes, unit, factors and the 1/f hint (D4)."""
        cap_daily = (
            conv.get('unidade_capacidade') == self.UNIT_DAY
            if conv is not None and conv.get('unidade_capacidade') is not None
            else self._capacity_daily()
        )
        notes = []
        if specs:
            notes.append(self.tr('classes (PCE): {}').format('; '.join(
                '{}: {:g}'.format(n, u) for n, u, _p in stats.get('classes', []))))
            if cap_daily:
                notes.append(self.tr(
                    'capacity in PCE/day (heavy vehicles enter through the PCE, '
                    'without the HCM f_HV)'))
            else:
                notes.append(self.tr(
                    'capacity in PCE/h (heavy vehicles enter through the PCE, '
                    'without the HCM f_HV)'))
        if conv is not None:
            f = conv['fator_conversao']
            notes.append(self._conv_unit_note(conv))
            if (not cap_daily and conv.get('fator_d') is None
                    and conv.get('unidade') == self.UNIT_DAY):
                # Sem two-way o fator total é o próprio K: nota de sempre.
                notes.append(self.tr(
                    'for daily counts use calibration factor 1/K = {:g}'
                ).format(1.0 / f))
            else:
                notes.append(self.tr(
                    'for counts in the matrix unit use calibration factor '
                    '1/f = {:g}').format(1.0 / f))
        elif cap_daily:
            notes.append(self._conv_unit_note(None))
        if specs and self._ucp_is_preset() and self._k_is_preset():
            notes.append(self.tr('PNT preset (DNIT)'))
        return notes

    # --- Counts by class for multiclass ODME (issue #19, D3) -----------------

    def _build_odme_counts_ui(self):
        """Create the "Counts by class (multiclass ODME)" group below taOdmeGroup (D3)."""
        group = QtWidgets.QGroupBox(self.tr('Counts by class (multiclass ODME)'))
        group.setObjectName('taOdmeClassGroup')
        grid = QtWidgets.QGridLayout(group)
        self.taOdmeClassGroup = group

        hint = QtWidgets.QLabel(self.tr(
            'One row per count field. Tick the classes the count covers '
            '(e.g. heavy counts = P_I + P_II; total = all classes). '
            'The aggregation is never inferred.'))
        hint.setObjectName('taOdmeClassHint')
        hint.setWordWrap(True)
        self.taOdmeClassHint = hint
        grid.addWidget(hint, 0, 0, 1, 2)

        table = QtWidgets.QTableWidget(0, 2)
        table.setObjectName('taOdmeCountTable')
        table.setHorizontalHeaderLabels(
            [self.tr('Count field'), self.tr('Classes')])
        table.horizontalHeader().setStretchLastSection(False)
        table.horizontalHeader().setSectionResizeMode(
            0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        table.horizontalHeader().setSectionResizeMode(
            1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        table.setMinimumHeight(110)
        table.setToolTip(self.tr(
            'Maps each numeric field of the count-posts layer to the demand '
            'classes it covers. A total count is a row with all classes ticked.'))
        self.taOdmeCountTable = table
        grid.addWidget(table, 1, 0, 1, 2)

        self.taOdmeCountAdd = QtWidgets.QPushButton(self.tr('Add count field'))
        self.taOdmeCountAdd.setObjectName('taOdmeCountAdd')
        self.taOdmeCountAdd.setToolTip(self.tr(
            'Add a count field row and tick the demand classes it covers.'))
        self.taOdmeCountRemove = QtWidgets.QPushButton(self.tr('Remove'))
        self.taOdmeCountRemove.setObjectName('taOdmeCountRemove')
        self.taOdmeCountRemove.setToolTip(self.tr(
            'Remove the selected count field row (or the last one).'))
        grid.addWidget(self.taOdmeCountAdd, 2, 0)
        grid.addWidget(self.taOdmeCountRemove, 2, 1)

        insert_at = self.tabCalibrationLayout.indexOf(self.taOdmeGroup) + 1
        self.tabCalibrationLayout.insertWidget(insert_at, group)

        self.taOdmeCountAdd.clicked.connect(self._on_odme_count_add)
        self.taOdmeCountRemove.clicked.connect(self._on_odme_count_remove)

    def _demand_class_names(self):
        """Distinct non-empty class field names from the Demand classes table, in order."""
        names = []
        seen = set()
        for spec in self._class_specs():
            field = spec['field']
            if field and field not in seen:
                seen.add(field)
                names.append(field)
        return names

    def _vol_fields_by_class(self, class_names=None):
        """Map each demand class name to its ``vol_<slug>`` column on the assignment layer (D2)."""
        names = (
            list(class_names)
            if class_names is not None
            else self._demand_class_names()
        )
        return dict(zip(names, outputs._campos_classes(names)))

    def _odme_count_field_combo(self, field=''):
        """New numeric field combo of an ODME count row, pointed at the counts layer."""
        combo = QgsFieldComboBox()
        combo.setAllowEmptyFieldName(True)
        combo.setFilters(
            QgsFieldProxyModel.Filter.Numeric
            if hasattr(QgsFieldProxyModel, 'Filter')
            else QgsFieldProxyModel.Numeric)
        combo.setLayer(self.taCountsCombo.currentLayer())
        if field:
            combo.setField(field)
        combo.fieldChanged.connect(self._update_traffic_tab_state)
        return combo

    def _odme_classes_combo(self, checked=None):
        """New checkable combo populated with the current demand class names."""
        combo = QgsCheckableComboBox()
        combo.setDefaultText(self.tr('Select classes…'))
        keep = set(checked or ())
        for name in self._demand_class_names():
            state = (Qt.CheckState.Checked if name in keep
                     else Qt.CheckState.Unchecked)
            combo.addItemWithCheckState(name, state)
        combo.checkedItemsChanged.connect(self._update_traffic_tab_state)
        return combo

    def _add_odme_count_row(self, field='', classes=None):
        """Append a row (Count field, Classes) to taOdmeCountTable."""
        table = self.taOdmeCountTable
        row = table.rowCount()
        table.insertRow(row)
        table.setCellWidget(row, 0, self._odme_count_field_combo(field))
        table.setCellWidget(row, 1, self._odme_classes_combo(classes))

    def _on_odme_count_add(self):
        """"Add count field": append a blank row to the counts-by-class table."""
        self._add_odme_count_row()
        self._update_traffic_tab_state()

    def _on_odme_count_remove(self):
        """"Remove": drop the selected row (or the last one) from taOdmeCountTable."""
        table = self.taOdmeCountTable
        row = table.currentRow()
        if row < 0:
            row = table.rowCount() - 1
        if row >= 0:
            table.removeRow(row)
        self._update_traffic_tab_state()

    def _refresh_odme_count_classes(self):
        """Sync every checkable combo in taOdmeCountTable with demand classes, preserving checks."""
        if not hasattr(self, 'taOdmeCountTable'):
            return
        names = self._demand_class_names()
        table = self.taOdmeCountTable
        for row in range(table.rowCount()):
            combo = table.cellWidget(row, 1)
            if combo is None:
                continue
            keep = set(combo.checkedItems())
            prev = combo.blockSignals(True)
            try:
                combo.clear()
                for name in names:
                    state = (Qt.CheckState.Checked if name in keep
                             else Qt.CheckState.Unchecked)
                    combo.addItemWithCheckState(name, state)
            finally:
                combo.blockSignals(prev)

    def _validate_odme_count_rows(self):
        """Check the counts-by-class table; warn naming the row and return None on error.

        Returns:
            list[tuple[str, list[str]]] | None: ``[(count_field, [class_names])]`` when valid.
        """
        table = self.taOdmeCountTable
        if table.rowCount() == 0:
            self._push_message(self.tr(
                'Counts by class: add at least one count field row for '
                'multiclass ODME.'))
            return None
        rows = []
        seen = set()
        for idx in range(table.rowCount()):
            row = idx + 1
            field_combo = table.cellWidget(idx, 0)
            classes_combo = table.cellWidget(idx, 1)
            field = field_combo.currentField() if field_combo is not None else ''
            classes = (
                list(classes_combo.checkedItems())
                if classes_combo is not None else []
            )
            if not field:
                self._push_message(self.tr(
                    'Counts by class: row {0} has no count field selected.'
                ).format(row))
                return None
            if field in seen:
                self._push_message(self.tr(
                    "Counts by class: field '{1}' is used more than once "
                    "(row {0})."
                ).format(row, field))
                return None
            seen.add(field)
            if not classes:
                self._push_message(self.tr(
                    "Counts by class: row {0} ('{1}') has no class ticked."
                ).format(row, field))
                return None
            rows.append((field, classes))
        return rows

    def _traffic_network_changed(self):
        """Point the highway-layer field combos at the selected network layer."""
        layer = self.taNetworkCombo.currentLayer()
        self.taIdField.setLayer(layer)
        for _editor, _fix, field_combo in getattr(
                self, '_traffic_param_widgets', {}).values():
            field_combo.setLayer(layer)
        for _editor, _fix, field_combo in getattr(
                self, '_traffic_param_mirrors', {}).values():
            field_combo.setLayer(layer)

    def _traffic_matrix_changed(self):
        """Point the OD field combos at the selected matrix layer."""
        layer = self.taMatrixCombo.currentLayer()
        for combo in (self.taOriginField, self.taDestField, self.taValueField):
            combo.setLayer(layer)
        for row in range(self.taClassTable.rowCount()):
            combo = self.taClassTable.cellWidget(row, 0)
            if combo is not None:
                keep = combo.currentField()
                prev = combo.blockSignals(True)
                try:
                    combo.setLayer(layer)
                    if keep:
                        combo.setField(keep)
                finally:
                    combo.blockSignals(prev)
        self._refresh_odme_count_classes()

    def _traffic_centroids_changed(self):
        """Point the traffic-id field combo at the selected centroids layer."""
        layer = self.taCentroidsCombo.currentLayer()
        self.taZoneIdField.setLayer(layer)
        for combo in (self.taGravityProdField, self.taGravityAttrField):
            keep = combo.currentField()
            combo.setLayer(layer)
            if keep:
                combo.setField(keep)

    def _traffic_counts_changed(self):
        """Point the count-post field combos at the selected counts layer."""
        layer = self.taCountsCombo.currentLayer()
        self.taCountField.setLayer(layer)
        self.taPostIdField.setLayer(layer)
        if hasattr(self, 'taOdmeCountTable'):
            for row in range(self.taOdmeCountTable.rowCount()):
                combo = self.taOdmeCountTable.cellWidget(row, 0)
                if combo is not None:
                    keep = combo.currentField()
                    prev = combo.blockSignals(True)
                    try:
                        combo.setLayer(layer)
                        if keep:
                            combo.setField(keep)
                    finally:
                        combo.blockSignals(prev)

    def _reload_recortes(self):
        """Populate the region combo from GisBR when a regional type is chosen (D5)."""
        self.taRecorte.clear()
        tipo = self.taRecorteTipo.currentData()
        uf = self.taUf.text().strip()
        if tipo in gisbr_bridge.TIPOS_RECORTE and len(uf) == 2:
            for item_id, nome in gisbr_bridge.listar_recortes(tipo, uf):
                self.taRecorte.addItem(nome, item_id)

    def _reload_sources(self):
        """Populate the source list for the current UF, all checked (D2).

        The source id goes in ``Qt.ItemDataRole.UserRole`` so the checked
        ids can be passed to ``malha_gisbr.baixar_malha`` as ``ids_fontes``.
        """
        uf = self.taUf.text().strip().upper()
        self.taSources.blockSignals(True)
        self.taSources.clear()
        if len(uf) == 2:
            for fonte in gisbr_bridge.fontes_rodoviarias(uf):
                item = QtWidgets.QListWidgetItem(
                    fonte.get('nome') or fonte.get('id'))
                item.setData(Qt.ItemDataRole.UserRole, fonte.get('id'))
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)
                self.taSources.addItem(item)
        self.taSources.blockSignals(False)

    def _malha_tipo(self):
        """Return the download network type: fixed per scope ('oficial' highway, 'osm' urban)."""
        if not self._urbano():
            return 'oficial'
        return 'osm'

    def _download_table_name(self, tipo_malha, uf, tipo_recorte):
        """Return the GPKG table name (`malha_gisbr_<uf>` or `malha_osm_<uf ou recorte>`)."""
        return self._nome_tabela(
            self._download_table_base(tipo_malha, uf, tipo_recorte))

    def _download_table_base(self, tipo_malha, uf, tipo_recorte):
        """Unprefixed download table name (see ``_download_table_name``)."""
        if tipo_malha != 'osm':
            return 'malha_gisbr_{}'.format(uf.lower())
        if tipo_recorte in gisbr_bridge.TIPOS_RECORTE:
            rec_slug = (
                scenarios.slug(self.taRecorte.currentData())
                or scenarios.slug(self.taRecorte.currentText())
                or uf.lower()
                or 'recorte'
            )
            return 'malha_osm_{}_{}'.format(tipo_recorte, rec_slug)
        sufixo = uf.lower() if uf else 'centroides'
        return 'malha_osm_{}'.format(sufixo)

    def _checked_source_ids(self):
        """Ids of the sources checked in taSources, in list order (D2)."""
        ids = []
        for row in range(self.taSources.count()):
            item = self.taSources.item(row)
            if item.checkState() == Qt.CheckState.Checked:
                ids.append(item.data(Qt.ItemDataRole.UserRole))
        return ids

    def _update_traffic_tab_state(self):
        """Enable/disable the highway tab and its buttons (steps 17, D1, D6).

        GisBR is needed only to download the network: capacity and
        assignment always run on the selected layer (D1). The warning label
        stays visible while GisBR is missing so the reason is never hidden
        in a tooltip. Iterations and gap tolerance only apply to
        equilibrium methods (MSA and FW), so AoN greys them out (D5, D10).
        In official mode, the source list follows the UF widgets and the
        download button needs a resolved UF, recorte and at least one checked
        source (D2). In OSM mode, ``taSources`` is disabled and the download
        button additionally requires ``gisbr_bridge.osm_disponivel()``.
        """
        available = gisbr_bridge.is_available()
        self.taNetFromGisbr.setEnabled(available)
        if not available and self.taNetFromGisbr.isChecked():
            self.taNetFromLayer.setChecked(True)

        from_gisbr = self.taNetFromGisbr.isChecked()
        is_osm = self._malha_tipo() == 'osm'
        osm_available = gisbr_bridge.osm_disponivel() if is_osm else False

        if not available:
            self.taGisbrWarning.setVisible(True)
            self.taGisbrWarning.setText(gisbr_bridge.missing_message())
        elif from_gisbr and is_osm and not osm_available:
            self.taGisbrWarning.setVisible(True)
            self.taGisbrWarning.setText(self.tr(
                'The installed GisBR version does not support urban OSM '
                'download. Update the GisBR plugin.'
            ))
        else:
            self.taGisbrWarning.setVisible(False)
            self.taGisbrWarning.setText(gisbr_bridge.missing_message())

        for widget in (self.taNetworkCombo, self.taIdField, self.taLabelNetwork,
                       self.taLabelIdField):
            widget.setEnabled(not from_gisbr)
        for widget in (self.taMalhaTipo, self.taLabelMalhaTipo,
                       self.taUf, self.taLabelUf, self.taRecorteTipo,
                       self.taLabelRecorteTipo):
            widget.setEnabled(from_gisbr)
        for widget in (self.taLabelSources, self.taSources):
            widget.setEnabled(from_gisbr and not is_osm)

        tipo_recorte = self.taRecorteTipo.currentData()
        is_regional = tipo_recorte in gisbr_bridge.TIPOS_RECORTE
        for widget in (self.taRecorte, self.taLabelRecorte):
            widget.setEnabled(from_gisbr and is_regional)

        method = self._traffic_method()
        is_equilibrium = method != 'aon'
        for widget in (self.taMaxIter, self.taGapTol,
                       self.taLabelMaxIter, self.taLabelGapTol):
            widget.setEnabled(is_equilibrium)
        is_sue = method == 'sue'
        for widget in (self.taTheta, self.taLabelTheta):
            widget.setEnabled(is_sue)

        uf_ok = len(self.taUf.text().strip()) == 2
        area_ok = uf_ok or (
            is_osm and tipo_recorte == 'centroides'
            and bool(self.taCentroidsCombo.currentLayer())
        )
        regional_ok = (not is_regional) or bool(self.taRecorte.currentData())
        source_ok = osm_available if is_osm else bool(self._checked_source_ids())
        self.taDownloadNetwork.setEnabled(
            from_gisbr and available and area_ok and regional_ok
            and source_ok
            and self._download_task is None)

        # D1: the runs work on the selected layer only — no layer, no run.
        network_ready = bool(self.taNetworkCombo.currentLayer())
        self.taRunCapacity.setEnabled(network_ready)
        multiclass_mode = self._is_multiclass()
        for widget in (self.taValueField, self.taLabelValue):
            widget.setEnabled(not multiclass_mode)
        unit = self.taMatrixUnit.currentData()
        cap_daily = self._capacity_daily()
        needs_k = (not cap_daily) and unit in (self.UNIT_DAY, self.UNIT_PERIOD)
        is_period = unit == self.UNIT_PERIOD
        is_two_way = self.taTwoWayCheck.isChecked()
        for widget in (self.taPeakFactorK, self.taLabelPeakFactorK):
            widget.setEnabled(needs_k)
        for widget in (self.taPeriodHours, self.taLabelPeriodHours):
            widget.setEnabled(is_period)
        for widget in (self.taDirSplit, self.taLabelDirSplit):
            widget.setEnabled(is_two_way)
        self.taApplyCalibFactor.setEnabled(needs_k or is_two_way)
        self.taApplyCalibFactor.setToolTip(
            self.tr(
                'Sets the Model → count factor to 1/f (f = D from the '
                'two-way setting) so daily modelled flows compare against '
                'counts in the matrix unit.'
            )
            if cap_daily
            else self.tr(
                'Sets the Model → count factor to 1/f (f = K × D from the matrix '
                'unit and two-way settings) so peak-hour modelled flows compare '
                'against counts in the matrix unit.'
            )
        )
        value_ready = multiclass_mode or bool(self.taValueField.currentField())
        assign_ready = network_ready and bool(
            self.taMatrixCombo.currentLayer()
            and self.taCentroidsCombo.currentLayer()
            and self.taOriginField.currentField()
            and self.taDestField.currentField()
            and value_ready
            and self.taZoneIdField.currentField()
        )
        self.taRunAssign.setEnabled(assign_ready)
        self.taSelectLinkButton.setEnabled(bool(
            assign_ready and self.taCalibAssignCombo.currentLayer()
        ))
        # Gravity model (issue #8): single class only; the exponent ``a``
        # applies to the gamma function and the feedback knobs to the loop.
        self.taGravityRun.setEnabled(bool(
            assign_ready and not multiclass_mode))
        is_gamma = self.taGravityFunction.currentData() == 'gama'
        for widget in (self.taGravityShape, self.taGravityLabelShape):
            widget.setEnabled(is_gamma)
        feedback_on = self.taGravityFeedback.isChecked()
        for widget in (self.taGravityMaxIter, self.taGravityLabelMaxIter,
                       self.taGravityTol, self.taGravityLabelTol):
            widget.setEnabled(feedback_on)
        counts_ready = bool(
            self.taCountsCombo.currentLayer()
            and self.taCountField.currentField()
        )
        multiclass_counts_ready = (
            multiclass_mode
            and bool(self.taCountsCombo.currentLayer())
            and self.taOdmeCountTable.rowCount() >= 1
        )
        self.taRunCalibration.setEnabled(bool(
            self.taCalibAssignCombo.currentLayer()
            and (counts_ready or multiclass_counts_ready)
        ))
        self.taOdmeClassGroup.setEnabled(multiclass_mode)
        if multiclass_mode:
            odme_ready = assign_ready and multiclass_counts_ready
        else:
            odme_ready = assign_ready and counts_ready
        self.taRunOdme.setEnabled(odme_ready)
        self.taExportCalibratedOd.setEnabled(bool(
            self._last_calib_factor is not None
            and self.taMatrixCombo.currentLayer()
            and self.taOriginField.currentField()
            and self.taDestField.currentField()
            and self.taValueField.currentField()
        ))

    def _traffic_centroid_points(self, layer, zone_id_field):
        """Read centroids as (zone key, (x, y)) pairs in the layer's own CRS."""
        points, zone_keys = [], []
        for feat in layer.getFeatures():
            geom = feat.geometry()
            if geom is None or geom.isEmpty():
                continue
            key = self._zone_key(feat[zone_id_field]) if zone_id_field else len(points)
            if key is None or key in zone_keys:
                continue
            pt = geom.centroid().asPoint()
            zone_keys.append(key)
            points.append((pt.x(), pt.y()))
        return points, zone_keys

    @staticmethod
    def _format_zone_ids(zone_ids, max_items=10):
        """Format a list of zone identifiers, truncating with '…' after max_items."""
        items = [str(z) for z in zone_ids]
        if len(items) > max_items:
            return ', '.join(items[:max_items]) + ', …'
        return ', '.join(items)

    INTERSECTION_SNAP_TOL_M = 15.0

    @staticmethod
    def _clean_feature_attr(val):
        """Convert QGIS NULL / blank strings to None; keep 0 and False intact."""
        if val is None or val == NULL:
            return None
        if isinstance(val, str):
            stripped = val.strip()
            return stripped if stripped else None
        return val

    def _read_intersection_controls(
        self,
        layer,
        arcs,
        work_crs=None,
        precision=3,
        snap_tol_m=INTERSECTION_SNAP_TOL_M,
    ):
        """Read the optional intersection-control point layer for ``movimentos.expandir``.

        Returns ``(controles, avisos)``. Points are transformed into ``work_crs``
        when needed and matched to the nearest network node within ``snap_tol_m``
        metres (exact coordinate match first); points farther away are passed
        through as coordinates so ``movimentos.expandir`` reports them.
        """
        if layer is None:
            return None, []
        if not hasattr(layer, 'getFeatures'):
            return layer, []

        avisos = []
        fields_by_lower = {f.name().lower(): f.name() for f in layer.fields()}
        has_ctrl_field = any(
            k in fields_by_lower for k in ('controle', 'tipo', 'control')
        )
        has_pen_field = any(
            col in fields_by_lower
            for mov in movimentos.MOVIMENTOS
            for col in (f'pen_{mov}_s', f'pen_{mov}', f'{mov}_s')
        )
        if not has_ctrl_field and not has_pen_field:
            avisos.append(
                self.tr(
                    "Intersection control layer '{}' has no 'controle' field; ignored."
                ).format(layer.name())
            )
            return [], avisos

        nos_malha = set()
        for arc in arcs or []:
            if getattr(arc, 'scope', None) in network.VIRTUAL_SCOPES:
                continue
            nos_malha.add(arc.from_node)
            nos_malha.add(arc.to_node)
        nos_xy = [
            no for no in nos_malha
            if isinstance(no, tuple) and len(no) == 2
        ]

        xform = None
        layer_crs = layer.crs() if hasattr(layer, 'crs') else None
        if (work_crs is not None and layer_crs is not None
                and work_crs.isValid() and layer_crs.isValid()
                and layer_crs != work_crs):
            xform = QgsCoordinateTransform(
                layer_crs, work_crs, QgsProject.instance())

        controles = []
        for feat in layer.getFeatures():
            geom = feat.geometry()
            if geom is None or geom.isEmpty():
                avisos.append(
                    self.tr(
                        "Intersection control feature #{} has empty geometry; ignored."
                    ).format(feat.id())
                )
                continue
            pt = geom.centroid().asPoint()
            if xform is not None:
                pt = xform.transform(QgsPointXY(pt.x(), pt.y()))
            raw_xy = (float(pt.x()), float(pt.y()))

            snapped = network.node_key(raw_xy, precision=precision)
            if raw_xy in nos_malha:
                resolved_no = raw_xy
            elif snapped in nos_malha:
                resolved_no = snapped
            elif snap_tol_m and snap_tol_m > 0.0 and nos_xy:
                best_no = None
                best_d = float(snap_tol_m)
                for cand in nos_xy:
                    d = math.hypot(cand[0] - raw_xy[0], cand[1] - raw_xy[1])
                    if d <= best_d:
                        best_d = d
                        best_no = cand
                resolved_no = best_no if best_no is not None else raw_xy
            else:
                resolved_no = raw_xy

            entry = {'no': resolved_no}
            for key in (
                'controle', 'tipo', 'control',
                'origem', 'proveniencia', 'fonte',
                'cap_aprox', 'capacidade_aprox', 'j_aprox', 'akcelik_j',
            ):
                if key in fields_by_lower:
                    val = self._clean_feature_attr(feat[fields_by_lower[key]])
                    if val is not None:
                        entry[key] = val

            custom_pen = {}
            for mov in movimentos.MOVIMENTOS:
                for col in (f'pen_{mov}_s', f'pen_{mov}', f'{mov}_s'):
                    if col in fields_by_lower:
                        val = self._clean_feature_attr(feat[fields_by_lower[col]])
                        if val is not None:
                            custom_pen[mov] = val
                            break
            if custom_pen:
                entry['penalidades'] = custom_pen

            controles.append(entry)

        return controles, avisos

    def _read_turn_rules(self, layer):
        """Read the optional prohibited/penalized turns layer for ``movimentos.expandir``.

        Returns ``(regras, avisos)``.
        """
        if layer is None:
            return None, []
        if not hasattr(layer, 'getFeatures'):
            return layer, []

        avisos = []
        fields_by_lower = {f.name().lower(): f.name() for f in layer.fields()}
        has_de = any(
            k in fields_by_lower
            for k in ('de', 'de_link', 'from_link', 'link_de', 'from_arc')
        )
        has_para = any(
            k in fields_by_lower
            for k in ('para', 'para_link', 'to_link', 'link_para', 'to_arc')
        )
        if not has_de or not has_para:
            avisos.append(
                self.tr(
                    "Turns layer '{}' is missing required 'de_link'/'para_link' fields; ignored."
                ).format(layer.name())
            )
            return [], avisos

        regras = []
        for feat in layer.getFeatures():
            row = {}
            for low, orig in fields_by_lower.items():
                val = self._clean_feature_attr(feat[orig])
                if val is not None:
                    row[low] = val
            regras.append(row)
        return regras, avisos

    def _osm_restrictions_path(self):
        """Return the user-chosen OSM/Overpass file path, or None when empty."""
        if not self._urbano() or not hasattr(self, 'taOsmRestrictionsFile'):
            return None
        path = (self.taOsmRestrictionsFile.filePath() or '').strip()
        return path or None

    def _reproject_osm_restrictions(self, restricoes, work_crs, avisos):
        """Reproject OSM restriction coordinates from EPSG:4326 to ``work_crs``."""
        if not restricoes or work_crs is None or not work_crs.isValid():
            return restricoes
        crs_4326 = QgsCoordinateReferenceSystem('EPSG:4326')
        if not crs_4326.isValid() or crs_4326 == work_crs:
            return restricoes

        xform = QgsCoordinateTransform(
            crs_4326, work_crs, QgsProject.instance())

        def _tx_pt(pt):
            if pt is None:
                return None
            qpt = xform.transform(QgsPointXY(float(pt[0]), float(pt[1])))
            return (float(qpt.x()), float(qpt.y()))

        reprojected = []
        for idx, restr in enumerate(restricoes):
            try:
                item = dict(restr)
                item['via_coord'] = _tx_pt(restr.get('via_coord'))
                if restr.get('de_coords') is not None:
                    item['de_coords'] = [_tx_pt(p) for p in restr['de_coords']]
                if restr.get('para_coords') is not None:
                    item['para_coords'] = [
                        _tx_pt(p) for p in restr['para_coords']
                    ]
                reprojected.append(item)
            except Exception as exc:
                rel_id = restr.get('relation_id')
                rotulo = (
                    f"OSM relation {rel_id}"
                    if rel_id is not None else f"OSM restriction #{idx + 1}"
                )
                avisos.append(
                    self.tr(
                        "{}: could not reproject coordinates from EPSG:4326 to {}: {}"
                    ).format(
                        rotulo,
                        work_crs.authid() or work_crs.description(),
                        exc,
                    )
                )
        return reprojected

    def _expand_intersections(
        self,
        arcs,
        controles_layer,
        regras_layer,
        work_crs=None,
        precision=3,
        osm_path=None,
        atraso_fluxo=False,
    ):
        """Expand intersections via ``movimentos.expandir`` and log any warnings.

        When no control layer, turn-rule layer nor OSM file is provided, returns
        ``(arcs, False)`` unchanged. OSM restrictions (reprojected from
        EPSG:4326 to ``work_crs``) are placed before user turn rules so user
        rules take precedence.
        """
        osm_path_clean = (
            os.fspath(osm_path).strip() if osm_path is not None else ''
        ) or None
        if (controles_layer is None and regras_layer is None
                and osm_path_clean is None):
            return arcs, False

        avisos = []
        controles, avisos_ctrl = self._read_intersection_controls(
            controles_layer, arcs, work_crs=work_crs, precision=precision)
        avisos.extend(avisos_ctrl)

        regras_osm = []
        if osm_path_clean is not None:
            try:
                restricoes, avisos_osm_ler = restricoes_osm.ler_arquivo(
                    osm_path_clean)
            except (OSError, ValueError) as exc:
                avisos.append(
                    self.tr(
                        "Could not read OSM turn restrictions file '{}': {}"
                    ).format(osm_path_clean, exc)
                )
            else:
                avisos.extend(avisos_osm_ler)
                if restricoes:
                    restricoes_proj = self._reproject_osm_restrictions(
                        restricoes, work_crs, avisos)
                    regras_osm, avisos_osm_reg = (
                        restricoes_osm.regras_de_restricoes(
                            restricoes_proj, arcs)
                    )
                    avisos.extend(avisos_osm_reg)

        regras_user, avisos_reg = self._read_turn_rules(regras_layer)
        avisos.extend(avisos_reg)

        if regras_osm:
            if regras_user is None:
                regras = list(regras_osm)
            elif isinstance(regras_user, dict):
                regras_user_list = [
                    {'de': chave[0], 'para': chave[1], 'penalidade_s': pen}
                    for chave, pen in regras_user.items()
                    if isinstance(chave, (tuple, list)) and len(chave) == 2
                ]
                regras = list(regras_osm) + regras_user_list
            else:
                regras = list(regras_osm) + list(regras_user)
        else:
            regras = regras_user

        expanded_arcs, avisos_exp = movimentos.expandir(
            arcs,
            controles=controles,
            regras=regras,
            atraso_fluxo=bool(atraso_fluxo),
        )
        avisos.extend(avisos_exp)

        self.traffic_movimentos_avisos = list(avisos)
        for aviso in avisos:
            QgsMessageLog.logMessage(
                str(aviso), 'Desire Lines', Qgis.MessageLevel.Warning)

        has_expanded = (
            any(getattr(a, 'scope', None) == network.MOVIMENTO_SCOPE
                for a in expanded_arcs)
            or len(expanded_arcs) != len(arcs)
            or any(
                a.from_node != b.from_node or a.to_node != b.to_node
                for a, b in zip(arcs, expanded_arcs)
            )
        )
        return expanded_arcs, has_expanded

    def build_traffic_network(
        self,
        road_layer=None,
        centroids=None,
        zone_keys=None,
        overrides=None,
        max_dist_m=5000.0,
        id_field=None,
        precision=3,
        fetch_gisbr=False,
        bbox=None,
        crs=None,
        uf=None,
        centroids_crs=None,
        clip_buffer_m=None,
        field_map=None,
        defaults=None,
        compl_layer=None,
        compl_max_dist_m=None,
        connector_ffs_kmh=None,
        connector_capacity_vph=None,
        n_conectores=1,
        classes_proibidas=None,
        capacidade_em_ucp=False,
        controles_layer=None,
        regras_layer=None,
        osm_path=None,
        atraso_fluxo=False,
        tabela_classes=None,
        exigir_capacidade=False,
    ):
        """Turn a highway layer into directed arcs plus a routable graph (steps 18-19).

        Reports every edge case as a translated message instead of raising:
        GisBR download failure, empty network after clipping, non-positive
        capacity and centroids that reach no highway link or node within ``max_dist_m``.

        Centroids within reach are anchored by orthogonal projection onto the
        nearest highway link (or at a link end / nearest node when ambiguous or
        near ends). Links with interior anchors are split so trips enter and
        leave the mesh at the projection point.

        Connector arcs link each centroid from its virtual zone node
        ``(CONNECTOR_LINK_ID, zone_id)`` to its anchor on the highway network.
        The coordinate of each anchor is stored in ``self.traffic_anchors``
        (mapping zone id -> ``(x, y)``). With ``n_conectores > 1`` (decision 6)
        each zone anchors at up to that many distinct points, the sub-zones
        ``(CONNECTOR_LINK_ID, zone_id, i)`` land in
        ``self.traffic_conectores_zona`` (mapping zone key -> list of
        sub-zones) and the demand is split evenly across them.

        A layer with a ``crs()`` is first moved to a metric working CRS (D1):
        ``aon.pick_metric_crs`` keeps a projected CRS as is, and turns a
        geographic one into its UTM zone (or SIRGAS 2000 / Brazil Albers). All
        snap, length, connector and clipping tolerances are in metres, so in
        degrees they would glue links to the wrong nodes. Centroids and the
        clipping box are brought to that same CRS (D4), and
        ``self.traffic_crs`` is set to it so the output is labelled right.
        Inputs without ``crs()`` (lists of dicts in the tests) are used as is.

        Args:
            road_layer: QgsVectorLayer, iterable of QgsFeature, or list of
                dicts with a 'geometry' key (used by the tests). None with
                ``fetch_gisbr`` asks GisBR for the official network.
            centroids (list | None): Zone centroids as (x, y) tuples, in
                ``centroids_crs``.
            zone_keys (list | None): Zone ids parallel to ``centroids``. When
                None, the list index is the zone id.
            overrides (dict | None): Global parameter overrides (D7).
            max_dist_m (float): Longest accepted centroid connector, in metres.
            id_field (str | None): Link id field of the highway layer.
            precision (int): Decimal places of the node snap.
            fetch_gisbr (bool): Download the network via GisBR instead.
            bbox, crs, uf: Passed through to ``gisbr_bridge.fetch_road_network``.
                Without ``clip_buffer_m``, ``bbox`` (in the CRS the network
                came in) is also the clipping box, transformed to the working
                CRS.
            centroids_crs: CRS of ``centroids``. None means the CRS the network
                came in.
            clip_buffer_m (float | None): When given with centroids, clip the
                network to the centroids' bounding box (in the working CRS)
                expanded by this many metres, instead of ``bbox``.
            field_map (dict | None): Parameter -> highway-layer field mapped in
                the panel (D2), read by ``params.resolve`` before the candidates.
            defaults (dict | None): Values where there is no data, per
                parameter (D5).
            connector_ffs_kmh (float | None): Free-flow speed of centroid
                connectors, in km/h (D4). When None, defaults to
                ``network.CONNECTOR_FFS_KMH``.
            connector_capacity_vph (float | None): Directional capacity of
                centroid connectors, in veh/h (D4). When None, defaults to
                ``network.CONNECTOR_CAPACITY_VPH``.
            n_conectores (int): Connectors per zone (decision 6, default 1).
                With more than one, each zone anchors at up to that many
                distinct points and its demand splits evenly across the
                sub-zones.
            classes_proibidas (iterable | None): Functional classes that
                cannot receive a centroid connector (decision 6). None/empty
                keeps every link eligible.
            capacidade_em_ucp (bool): Multiclass mode (issue #4): HCM capacity
                without f_HV, in PCE/h (see ``network.build_directed_arcs``).
            tabela_classes (dict | None): Optional urban functional class table
                (see ``params.ler_tabela_classes``). When None, reads the
                panel's ``taClassTableFile`` if set.
            exigir_capacidade (bool): When True (daily capacity mode), require
                every link to have an informed capacity > 0 instead of falling
                back to HCM; reports ``network.CapacidadeAusenteError`` as a
                critical message and aborts.

        Returns:
            tuple: ``(graph, arcs, zone_node, unconnected)``. ``graph`` is None
                and ``arcs`` empty when the network could not be built at all;
                ``zone_node`` maps zone id -> virtual graph node and
                ``unconnected`` lists the zone ids left out.
        """
        self.traffic_anchors = {}
        self.traffic_complementos = {}
        self.traffic_movimentos_avisos = []
        self._has_expanded_intersections = False
        if tabela_classes is None:
            ok_cls, tabela_classes = self._read_class_table()
            if not ok_cls:
                return None, [], {}, []
        if compl_layer is None and hasattr(self, 'taComplCombo'):
            compl_layer = self.taComplCombo.currentLayer()
        if compl_max_dist_m is None and hasattr(self, 'taComplMaxDist'):
            compl_max_dist_m = self.taComplMaxDist.value()
        if fetch_gisbr or (road_layer is None and (bbox or uf)):
            try:
                road_layer = gisbr_bridge.fetch_road_network(
                    bbox=bbox, crs=crs, uf=uf)
            except Exception as err:
                self._push_message(
                    self.tr('Could not fetch the highway network from GisBR: {}')
                    .format(err), level='critical')
                return None, [], {}, []

        # D1: CRS of the mesh the arcs actually came from — with the GisBR path
        # the caller cannot know it in advance — and the metric CRS everything
        # is computed (and the output labelled) in.
        # Decision 9: a layer made by "Import GMNS…" carries the custom property
        # `desire_lines/origem = gmns`; its parameters are the user's (D7). Read
        # it here, before any reprojection/clip replaces the layer.
        origem_gmns = (
            callable(getattr(road_layer, 'customProperty', None))
            and road_layer.customProperty(self.GMNS_ORIGEM_PROP) == 'gmns')
        crs_getter = getattr(road_layer, 'crs', None)
        src_crs = crs_getter() if callable(crs_getter) else None
        work_crs = src_crs

        def _check_crs_mismatch(layer_name, crs_obj, extent_box):
            mismatch = network.coords_crs_mismatch(extent_box, crs_obj.isGeographic())
            if mismatch == 'degrees_in_projected':
                self._push_message(
                    self.tr('The {} layer is labelled {} (projected, metres) but its '
                            'coordinates look like degrees. Set the layer CRS to the '
                            'geographic one (e.g. EPSG:4326 or EPSG:4674) and run again.')
                    .format(layer_name, crs_obj.authid() or crs_obj.description()),
                    level='critical')
                return True
            if mismatch == 'out_of_geographic_range':
                self._push_message(
                    self.tr('The {} layer is labelled {} (geographic, degrees) but its '
                            'coordinates are out of the longitude/latitude range. Set the '
                            'layer CRS to the projected one the coordinates are in and run again.')
                    .format(layer_name, crs_obj.authid() or crs_obj.description()),
                    level='critical')
                return True
            return False

        # D8: Guarda de rótulo de CRS × coordenadas (antes do pick_metric_crs)
        if (src_crs is not None and src_crs.isValid()
                and hasattr(road_layer, 'extent')):
            ext = road_layer.extent()
            if not (hasattr(ext, 'isNull') and ext.isNull()):
                ext_box = (ext.xMinimum(), ext.yMinimum(), ext.xMaximum(), ext.yMaximum())
                if _check_crs_mismatch(self.tr('highway network'), src_crs, ext_box):
                    return None, [], {}, []

        cent_crs = centroids_crs if centroids_crs is not None else src_crs
        centroids = list(centroids or [])
        if centroids and cent_crs is not None and cent_crs.isValid():
            c_pts = [
                (p.x(), p.y()) if hasattr(p, 'x') and callable(p.x) else (p[0], p[1])
                for p in centroids
            ]
            if c_pts:
                xs = [pt[0] for pt in c_pts]
                ys = [pt[1] for pt in c_pts]
                c_ext = (min(xs), min(ys), max(xs), max(ys))
                if _check_crs_mismatch(self.tr('centroids'), cent_crs, c_ext):
                    return None, [], {}, []

        if (src_crs is not None and src_crs.isValid()
                and hasattr(road_layer, 'extent')):
            ext = road_layer.extent()
            picked, _reason = aon.pick_metric_crs(src_crs, (
                ext.xMinimum(), ext.yMinimum(), ext.xMaximum(), ext.yMaximum()))
            if picked is not None and picked != src_crs:
                try:
                    road_layer = network.reproject_layer(road_layer, picked)
                except Exception as err:
                    self._push_message(
                        self.tr('Could not reproject the highway network to a '
                                'metric CRS: {}').format(err), level='critical')
                    return None, [], {}, []
                work_crs = picked
                self._push_message(
                    self.tr('Highway network reprojected from {} to {} for '
                            'metric computations.').format(
                                src_crs.authid(), work_crs.authid()),
                    level='info')
        self.traffic_crs = work_crs if src_crs is not None else crs

        # D4: centroids in the working CRS, so connectors are measured in metres.
        centroids = list(centroids or [])
        cent_crs = centroids_crs if centroids_crs is not None else src_crs
        if (centroids and work_crs is not None and cent_crs is not None
                and cent_crs != work_crs):
            xform = QgsCoordinateTransform(cent_crs, work_crs, QgsProject.instance())
            centroids = [(p.x(), p.y()) for p in (
                xform.transform(QgsPointXY(x, y)) for x, y in centroids)]

        # D4: clip to the study area before building the graph. A failure here
        # is not fatal — it only means the graph is bigger (and slower) than it
        # had to be, so warn and carry on with the full mesh.
        if hasattr(road_layer, 'getFeatures') and (
                bbox is not None or (clip_buffer_m is not None and centroids)):
            try:
                if clip_buffer_m is not None and centroids:
                    clip_bbox = self._traffic_bbox(centroids, clip_buffer_m)
                elif work_crs is not None and work_crs != src_crs:
                    rect = QgsCoordinateTransform(
                        src_crs, work_crs, QgsProject.instance()
                    ).transformBoundingBox(QgsRectangle(*bbox))
                    clip_bbox = (rect.xMinimum(), rect.yMinimum(),
                                 rect.xMaximum(), rect.yMaximum())
                else:
                    clip_bbox = bbox
                road_layer = network.clip_and_clean(road_layer, clip_bbox)
            except Exception as err:
                self._push_message(
                    self.tr('Could not clip the network to the study area ({}); '
                            'using the full mesh.').format(err))

        if road_layer is None:
            features = []
        elif hasattr(road_layer, 'getFeatures'):
            features = list(road_layer.getFeatures())
        else:
            features = list(road_layer)

        complementos = None
        if compl_layer is not None:
            max_dist = compl_max_dist_m if compl_max_dist_m is not None else 30.0
            try:
                complementos = complemento.atributos_por_proximidade(
                    road_layer,
                    compl_layer,
                    max_dist_m=max_dist,
                    transform_context=QgsProject.instance().transformContext(),
                )
                self.traffic_complementos = complementos or {}
            except RuntimeError as err:
                self._push_message(str(err), level='critical')
                return None, [], {}, []

        try:
            arcs = network.build_network(
                features, overrides=overrides, precision=precision,
                id_field=id_field, field_map=field_map,
                complementos=complementos, defaults=defaults,
                capacidade_em_ucp=capacidade_em_ucp,
                tabela_classes=tabela_classes,
                exigir_capacidade=exigir_capacidade) if features else []
        except network.CapacidadeAusenteError as err:
            amostra = ', '.join(str(i) for i in err.ids[:10])
            if len(err.ids) > 10:
                amostra += ', ...'
            self._push_message(self.tr(
                '{0} link(s) without informed capacity (capacity unit veh/day, '
                'no HCM fallback): {1}').format(len(err.ids), amostra),
                level='critical')
            return None, [], {}, []
        if origem_gmns and arcs:
            gmns.marcar_proveniencia_usuario(
                arcs, {'campos_usuario': self._gmns_campos_usuario(features, id_field)})

        if not arcs:
            self._push_message(
                self.tr('The highway network is empty after clipping.'),
                level='critical')
            return None, [], {}, []

        # Capacity comes from the HCM procedure, so a non-positive value means
        # the inputs of that arc are unusable. Drop those arcs and say how
        # many: keeping them would divide by zero in v/c and report LOS F on
        # what is really missing data.
        usable = [a for a in arcs if a.capacity > 0.0]
        if len(usable) != len(arcs):
            self._push_message(
                self.tr('{} of {} arcs dropped for null or invalid capacity.')
                .format(len(arcs) - len(usable), len(arcs)))
            arcs = usable
        if not arcs:
            self._push_message(
                self.tr('No arc has a valid capacity; check the HCM parameters.'),
                level='critical')
            return None, [], {}, []

        if not centroids:
            if (controles_layer is not None or regras_layer is not None
                    or (osm_path is not None and os.fspath(osm_path).strip())):
                arcs, self._has_expanded_intersections = self._expand_intersections(
                    arcs, controles_layer, regras_layer,
                    work_crs=work_crs, precision=precision,
                    osm_path=osm_path, atraso_fluxo=atraso_fluxo)
            return graph.build_graph(arcs), arcs, {}, []

        if connector_ffs_kmh is None:
            connector_ffs_kmh = network.CONNECTOR_FFS_KMH
        if connector_capacity_vph is None:
            connector_capacity_vph = network.CONNECTOR_CAPACITY_VPH

        keys = list(zone_keys) if zone_keys else list(range(len(centroids)))
        net_arcs, connectors, node_by_index, anchor_report = (
            network.anchor_centroids(
                arcs,
                centroids,
                max_dist_m=max_dist_m,
                connector_ffs_kmh=connector_ffs_kmh,
                connector_capacity_vph=connector_capacity_vph,
                n_conectores=n_conectores,
                classes_proibidas=classes_proibidas or (),
            ))
        all_arcs = net_arcs + connectors
        zone_node = {keys[i]: node for i, node in node_by_index.items()}
        unconnected = [keys[i] for i, _dist in anchor_report['unconnected']]
        self.traffic_anchors = {
            keys[i]: anchor_xy for i, anchor_xy in anchor_report['anchors'].items()}
        # Decision 6: sub-zones per zone key, kept only with more than one
        # connector per zone (a single connector keeps the current contract).
        conectores_por_zona = anchor_report.get('conectores_por_zona') or {}
        self.traffic_conectores_zona = (
            {keys[i]: subs for i, subs in conectores_por_zona.items()}
            if int(n_conectores) > 1 else None
        )

        if unconnected and not zone_node:
            self._push_message(
                self.tr('No centroid could be connected to the highway network '
                        '(nearest node farther than {:.0f} m).').format(max_dist_m),
                level='critical')
        elif unconnected:
            self._push_message(
                self.tr('{} centroid(s) not connected to the highway network '
                        '(nothing within {:.0f} m): zones {}.').format(
                            len(unconnected), max_dist_m,
                            self._format_zone_ids(unconnected)))

        if anchor_report['far']:
            far_keys = [keys[i] for i, _d in anchor_report['far']]
            self._push_message(
                self.tr('{} connector(s) longer than {:.0f} m: zones {}. '
                        'Check the centroids or the network clip.').format(
                            len(anchor_report['far']), network.CONNECTOR_WARN_M,
                            self._format_zone_ids(far_keys)))

        for group in anchor_report['shared_node'][:5]:
            group_keys = [keys[i] for i in group]
            self._push_message(
                self.tr('Zones {} are anchored to the same network node; '
                        'trips between them use only the connectors.').format(
                            self._format_zone_ids(group_keys)))

        for link_id in sorted(anchor_report['shared_link'], key=str):
            link_keys = [keys[i] for i in anchor_report['shared_link'][link_id]]
            self._push_message(
                self.tr('Zones {} are anchored to the same highway link ({}).').format(
                    self._format_zone_ids(link_keys), link_id),
                level='info')

        if anchor_report['fallback']:
            fallback_keys = [keys[i] for i in anchor_report['fallback']]
            self._push_message(
                self.tr('{} centroid(s) anchored to the nearest node because '
                        'the nearest link was ambiguous: zones {}.').format(
                            len(anchor_report['fallback']),
                            self._format_zone_ids(fallback_keys)))

        all_arcs, self._has_expanded_intersections = self._expand_intersections(
            all_arcs, controles_layer, regras_layer,
            work_crs=work_crs, precision=precision,
            osm_path=osm_path, atraso_fluxo=atraso_fluxo)

        return graph.build_graph(all_arcs), all_arcs, zone_node, unconnected

    def _contrair_para_alocacao(self, all_arcs, zone_node, method):
        """Contract degree-2 chains for the allocation only (decision 8).

        Args:
            all_arcs (list): Arcs of the allocation network (original order).
            zone_node (dict): Zone key -> anchor node.
            method (str): Allocation method; SUE is never contracted.

        Returns:
            tuple: ``(graph, arcs, mapa)`` — the contracted graph and arcs and
            the map for ``contracao.expandir_fluxos``; ``mapa`` is None (and
            graph/arcs are None too) when nothing is contracted.
        """
        if not self._contracao_ligada():
            return None, None, None
        if method == 'sue':
            self._push_message(self.tr(
                'Degree-2 node contraction skipped: SUE runs on the original '
                'network.'), level='info')
            return None, None, None
        protegidos = set(zone_node.values())
        for arc in all_arcs:
            if getattr(arc, 'scope', None) in network.VIRTUAL_SCOPES:
                protegidos.add(arc.from_node)
                protegidos.add(arc.to_node)
        arcs_c, mapa = contracao.contrair(all_arcs, nos_protegidos=protegidos)
        self._push_message(self.tr(
            'Degree-2 node contraction applies to the allocation only; ODME, '
            'calibration, select link and skims use the original network.'),
            level='info')
        return graph.build_graph(arcs_c), arcs_c, mapa

    @staticmethod
    def _expandir_fluxos(flows, mapa):
        """Flows per original arc: unchanged when ``mapa`` is None."""
        if mapa is None:
            return flows
        return contracao.expandir_fluxos(flows, mapa)

    def _expandir_stats_classes(self, stats, mapa):
        """Expand the per-class flow vectors of a multiclass ``stats``."""
        if mapa is None or not stats.get('fluxos_classe'):
            return stats
        stats = dict(stats)
        stats['fluxos_classe'] = {
            nome: self._expandir_fluxos(vetor, mapa)
            for nome, vetor in stats['fluxos_classe'].items()
        }
        return stats

    def read_od_pairs(self, od_matrix, zone_node,
                      origin_field=None, dest_field=None, value_field=None,
                      with_ids=False, value_fields=None):
        """Read the OD matrix into ``(origin node, dest node, demand)`` triples.

        Rows whose zone ids have no connected centroid, or whose demand is not
        a number, are counted as unmatched instead of aborting the run.

        Args:
            with_ids (bool): When True, also return a parallel list of
                ``(orig_id, dest_id)`` tuples with the original zone ids read
                from the matrix rows (or ``{field: [(orig_id, dest_id)]}``
                parallel to each field when ``value_fields`` is given).
            value_fields (list | None): Multiclass (issue #4): one demand field
                per class, read in a single pass. A row with unknown zone ids
                counts once as unmatched; a row whose demand in some field is
                not a number counts once and skips only that field.

        Returns:
            tuple: ``(od_pairs, unmatched)`` when ``with_ids`` is False, or
            ``(od_pairs, unmatched, od_ids)`` when ``with_ids`` is True. With
            ``value_fields``, ``od_pairs`` is ``{field: [triples]}`` and
            ``od_ids`` is ``{field: [(orig_id, dest_id)]}``.
        """
        if value_fields is not None:
            if od_matrix is None:
                empty = {f: [] for f in value_fields}
                if with_ids:
                    return empty, 0, {f: [] for f in value_fields}
                return empty, 0
            rows = (od_matrix.getFeatures() if hasattr(od_matrix, 'getFeatures')
                    else od_matrix)
            by_field = {f: [] for f in value_fields}
            ids_by_field = {f: [] for f in value_fields} if with_ids else None
            unmatched = 0
            for row in rows:
                o_raw = row[origin_field]
                d_raw = row[dest_field]
                o_node = zone_node.get(self._zone_key(o_raw))
                d_node = zone_node.get(self._zone_key(d_raw))
                if o_node is None or d_node is None:
                    unmatched += 1
                    continue
                bad = False
                for field in value_fields:
                    try:
                        demand = float(row[field])
                    except (TypeError, ValueError):
                        bad = True
                        continue
                    by_field[field].append((o_node, d_node, demand))
                    if with_ids:
                        ids_by_field[field].append((o_raw, d_raw))
                if bad:
                    unmatched += 1
            if with_ids:
                return by_field, unmatched, ids_by_field
            return by_field, unmatched
        if od_matrix is None:
            return ([], 0, []) if with_ids else ([], 0)
        rows = (od_matrix.getFeatures() if hasattr(od_matrix, 'getFeatures')
                else od_matrix)

        od_pairs, od_ids, unmatched = [], [], 0
        for row in rows:
            o_raw = row[origin_field]
            d_raw = row[dest_field]
            o_node = zone_node.get(self._zone_key(o_raw))
            d_node = zone_node.get(self._zone_key(d_raw))
            if o_node is None or d_node is None:
                unmatched += 1
                continue
            try:
                demand = float(row[value_field])
            except (TypeError, ValueError):
                unmatched += 1
                continue
            od_pairs.append((o_node, d_node, demand))
            if with_ids:
                od_ids.append((o_raw, d_raw))
        if with_ids:
            return od_pairs, unmatched, od_ids
        return od_pairs, unmatched

    def _traffic_bbox(self, centroids, buffer_m):
        """Bounding box of the centroids expanded by ``buffer_m`` (D4 clipping)."""
        if not centroids:
            return None
        xs = [p[0] for p in centroids]
        ys = [p[1] for p in centroids]
        return (min(xs) - buffer_m, min(ys) - buffer_m,
                max(xs) + buffer_m, max(ys) + buffer_m)

    def _gisbr_bbox(self, centroids, max_dist_m, centroids_crs=None):
        """Decide the download bounding box and its CRS per taRecorteTipo (D5, D7).

        Returns:
            tuple: ``(bbox, crs)`` — ``(None, None)`` for 'uf' (state
            extent); the centroids' box in ``centroids_crs`` for
            'centroides'; the region extent in EPSG:4674 for regional
            recortes.
        """
        tipo = self.taRecorteTipo.currentData()
        if tipo == 'uf':
            return None, None
        if tipo == 'centroides':
            return self._traffic_bbox(centroids, max_dist_m), centroids_crs
        return gisbr_bridge.extensao_recorte(
            tipo, self.taRecorte.currentData()), 'EPSG:4674'

    def _publish_traffic_layer(self, arcs, flows, stats, crs, table=None,
                               layer_name=None):
        """Write the arcs+flows layer to the output GeoPackage and style it by v/c."""
        target = layer_name if layer_name is not None else table
        mem = outputs.flows_to_layer(
            arcs, flows, stats=stats, crs=crs, layer_name=target)
        if target is None:
            # Default name chosen by outputs: prefix it in the urban panel
            # (explicit names arrive already prefixed from the callers).
            mem.setName(self._nome_tabela(mem.name()))
        self._last_assignment_mem = mem
        out_layer = self._write_layer_to_gpkg(mem, target or mem.name())
        if out_layer:
            outputs.apply_vc_style(out_layer)
        return out_layer

    def _provenance_note(self, arcs):
        """Translated 'official/complementary/default/user' summary plus the urban-arc warning."""
        summary = outputs.provenance_summary(arcs)
        note = self.tr(
            'parameters: {} official, {} complementary, {} default, {} set by the user').format(
                summary['oficial'], summary.get('complementar', 0),
                summary['padrao'], summary['usuario'])
        compl_links = len({
            getattr(a, 'link_id', None)
            for a in (arcs or [])
            if getattr(a, 'scope', None) not in network.VIRTUAL_SCOPES
            and any(v == 'complementar' for v in (getattr(a, 'sources', None) or {}).values())
            and getattr(a, 'link_id', None) is not None
        })
        if compl_links:
            note += '; ' + self.tr('{} links with complementary data').format(compl_links)
        urban = outputs.urban_arc_count(arcs)
        if urban:
            note += '; ' + self.tr(
                '{} urban arc(s): HCM highway capacity does not apply to urban '
                'crossings — read those with care').format(urban)
        return note

    # --- GMNS (decision 9, #18) -------------------------------------------

    # Custom property that marks a layer made by "Import GMNS…": its
    # parameters come from the user's file, so provenance is 'usuario' (D7).
    GMNS_ORIGEM_PROP = 'desire_lines/origem'
    _GMNS_CAMPOS_PARAM = (
        'mao_unica', 'classe_funcional', 'vel_livre', 'lanes', 'capacidade',
        'tempo_livre')

    def _gmns_campos_usuario(self, features, id_field):
        """``{link_id: [parameters present in the feature]}`` for ``marcar_proveniencia_usuario``.

        The key is the same ``link_id`` ``network.build_network`` uses: the
        ``id_field`` value, or the feature id when there is none.
        """
        mapa = {}
        for feat in features:
            if not (hasattr(feat, 'attribute') and hasattr(feat, 'fields')):
                continue
            names = {f.name() for f in feat.fields()}
            if id_field:
                if id_field not in names:
                    continue
                link_id = self._clean_feature_attr(feat[id_field])
            else:
                link_id = feat.id()
            if link_id is None:
                continue
            campos = []
            for nome in self._GMNS_CAMPOS_PARAM:
                if nome in names and self._clean_feature_attr(feat[nome]) is not None:
                    campos.append(nome)
            mapa[link_id] = campos
        return mapa

    def import_gmns(self, pasta=None):
        """"Import GMNS…": folder → network layer (and turn-rule table) in the output GPKG.

        ``node.csv``/``link.csv`` are read by ``gmns.ler_gmns`` with a
        WGS84 → metric CRS transform at the panel's edge (the UTM zone of the
        nodes, or SIRGAS 2000 / Brazil Albers, as ``aon.pick_metric_crs`` does
        for the OSM mesh). The links become the layer ``malha_gmns_<folder>``,
        marked ``desire_lines/origem = gmns`` so ``build_traffic_network`` sets
        the provenance to ``usuario``, and are selected as the highway layer
        (link id field ``link_id``). ``movement.csv`` rules become the table
        ``regras_gmns_<folder>`` (``de_link``, ``para_link``, ``proibido``,
        ``penalidade_s`` — what ``_read_turn_rules`` reads) and are selected in
        the turns field.

        Args:
            pasta (str | None): GMNS folder; None asks for it.
        """
        if pasta is None:
            pasta = QFileDialog.getExistingDirectory(
                self, self.tr('GMNS folder (node.csv, link.csv)'))
            if not pasta:
                return
        try:
            ext = gmns.extensao_nos(pasta)
        except (FileNotFoundError, OSError) as err:
            self._push_message(
                self.tr('Could not read the GMNS folder: {}').format(err),
                level='critical')
            return
        if ext is None:
            self._push_message(
                self.tr('The GMNS folder has no node with coordinates.'),
                level='critical')
            return
        if not (-180.0 <= ext[0] and ext[2] <= 180.0
                and -90.0 <= ext[1] and ext[3] <= 90.0):
            self._push_message(
                self.tr('The GMNS node coordinates are not WGS84 degrees '
                        '(longitude/latitude); reproject node.csv and link.csv '
                        'to EPSG:4326 and import again.'),
                level='critical')
            return
        crs_geo = QgsCoordinateReferenceSystem('EPSG:4326')
        crs_m, _motivo = aon.pick_metric_crs(crs_geo, ext)
        if crs_m is None or not crs_m.isValid():
            self._push_message(
                self.tr('Could not determine a metric CRS for the GMNS network.'),
                level='critical')
            return
        xform = QgsCoordinateTransform(
            crs_geo, crs_m, QgsProject.instance().transformContext())

        def transformar(x, y):
            pt = xform.transform(QgsPointXY(x, y))
            return pt.x(), pt.y()

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            try:
                features, regras, rel = gmns.ler_gmns(pasta, transformar=transformar)
            except (FileNotFoundError, ValueError, OSError) as err:
                self._push_message(
                    self.tr('Could not read the GMNS network: {}').format(err),
                    level='critical')
                return
            if not features:
                self._push_message(
                    self.tr('No GMNS link was imported ({} read, {} discarded '
                            'by allowed_uses, {} without nodes/geometry).').format(
                                rel['links_lidos'], rel['descartados_allowed_uses'],
                                rel['descartados_sem_geometria']),
                    level='critical')
                return

            ids = [f['id'] for f in features]
            int_ids = all(isinstance(i, int) and not isinstance(i, bool) for i in ids)
            tipo_id = 'long' if int_ids else 'string'
            sufixo = scenarios.slug(os.path.basename(os.path.normpath(pasta)))
            tabela = self._nome_tabela(
                'malha_gmns_' + sufixo if sufixo else 'malha_gmns')
            mem = QgsVectorLayer(
                'LineString?crs={}&field=link_id:{}&field=name:string'
                '&field=classe_funcional:string&field=lanes:integer'
                '&field=vel_livre:double&field=capacidade:double'
                '&field=tempo_livre:double&field=mao_unica:integer'
                '&field=fonte:string'.format(crs_m.authid(), tipo_id),
                tabela, 'memory')
            feats = []
            for item in features:
                at = item['attributes']
                feat = QgsFeature(mem.fields())
                feat.setGeometry(QgsGeometry.fromPolylineXY(
                    [QgsPointXY(x, y) for x, y in item['geometry']]))
                feat.setAttributes([
                    item['id'] if int_ids else str(item['id']),
                    at.get('nome'), at.get('classe_funcional'), at.get('lanes'),
                    at.get('vel_livre'), at.get('capacidade'),
                    at.get('tempo_livre'), 1 if at.get('mao_unica') else 0,
                    'gmns'])
                feats.append(feat)
            mem.dataProvider().addFeatures(feats)
            mem.updateExtents()
            out_layer = self._write_layer_to_gpkg(mem, tabela)
            if out_layer is None:
                self._push_message(
                    self.tr('Could not load the imported network from {}')
                    .format(self._output_path()), level='critical')
                return
            out_layer.setCustomProperty(self.GMNS_ORIGEM_PROP, 'gmns')
            self.taNetFromLayer.setChecked(True)
            self.taNetworkCombo.setLayer(out_layer)
            self.taIdField.setField('link_id')

            tabela_regras = None
            if regras:
                tabela_regras = self._nome_tabela(
                    'regras_gmns_' + sufixo if sufixo else 'regras_gmns')
                reg_mem = QgsVectorLayer(
                    'None?field=de_link:{0}&field=para_link:{0}'
                    '&field=proibido:integer&field=penalidade_s:double'
                    .format(tipo_id), tabela_regras, 'memory')
                reg_feats = []
                for r in regras:
                    feat = QgsFeature(reg_mem.fields())
                    feat.setAttributes([
                        r['de'] if int_ids else str(r['de']),
                        r['para'] if int_ids else str(r['para']),
                        1 if r.get('proibido') else 0,
                        None if r.get('proibido') else r.get('penalidade_s')])
                    reg_feats.append(feat)
                reg_mem.dataProvider().addFeatures(reg_feats)
                reg_layer = self._write_layer_to_gpkg(reg_mem, tabela_regras)
                if reg_layer is not None:
                    self.taTurnsCombo.setLayer(reg_layer)
                else:
                    tabela_regras = None
        except Exception as err:
            self._push_message(
                self.tr('GMNS import failed: {}').format(err), level='critical')
            return
        finally:
            QApplication.restoreOverrideCursor()

        for aviso in rel.get('avisos', []):
            QgsMessageLog.logMessage(
                str(aviso), 'Desire Lines', Qgis.MessageLevel.Warning)
        descartes = (rel['descartados_allowed_uses'] + rel['descartados_sem_geometria']
                     + rel['descartados_id_duplicado'] + rel['regras_descartadas'])
        note = self.tr(
            'GMNS imported: {nos} node(s), {links} link(s) into {table}; '
            'discarded: {permit} by allowed_uses, {geom} without nodes/geometry, '
            '{dup} with duplicate id; turn rules: {lidas} read, {desc} discarded'
        ).format(
            nos=rel['nos_lidos'], links=rel['links_importados'], table=tabela,
            permit=rel['descartados_allowed_uses'],
            geom=rel['descartados_sem_geometria'],
            dup=rel['descartados_id_duplicado'],
            lidas=rel['movimentos_lidos'], desc=rel['regras_descartadas'])
        if tabela_regras:
            note += self.tr(' ({} rule(s) into {})').format(
                len(regras), tabela_regras)
        note += '; ' + self.tr(
            'CRS: coordinates reprojected from EPSG:4326 to {}').format(
                crs_m.authid())
        self._push_message(note, level='warning' if descartes else 'success')

    def _export_gmns(self, arcs, base_table):
        """Write the allocation network and result as GMNS next to the output GPKG.

        Folder: ``<GeoPackage without extension>_gmns_<base_table>``. ``arcs``
        are the original arcs of the allocation (flows already expanded when
        the contraction was on); ``volume`` and ``vc`` are the ones of the
        published layer, arc by arc. Coordinates go back to WGS84.

        Returns:
            tuple: ``(folder, counts)`` — counts as in ``gmns.escrever_gmns``.
        """
        pasta = '{}_gmns_{}'.format(
            os.path.splitext(self._output_path())[0], base_table)
        publicados = [
            a for a in arcs
            if getattr(a, 'scope', None) not in network.VIRTUAL_SCOPES]
        fluxos, razoes = {}, {}
        for arc, feat in zip(publicados, self._last_assignment_mem.getFeatures()):
            if feat['arc_id'] != str(arc.arc_id):
                raise RuntimeError(
                    'GMNS export: the output layer is out of step with the arcs')
            fluxos[arc.arc_id] = feat['volume']
            razoes[arc.arc_id] = feat['vc']
        inversa = None
        crs = getattr(self, 'traffic_crs', None)
        if (crs is not None and hasattr(crs, 'isValid') and crs.isValid()
                and crs.authid() != 'EPSG:4326'):
            xf = QgsCoordinateTransform(
                crs, QgsCoordinateReferenceSystem('EPSG:4326'),
                QgsProject.instance().transformContext())

            def inversa(x, y):
                pt = xf.transform(QgsPointXY(x, y))
                return pt.x(), pt.y()

        contagens = gmns.escrever_gmns(
            pasta, arcs, fluxos=fluxos, vc=razoes, inversa=inversa)
        return pasta, contagens

    def run_download(self):
        """Download the official or OSM network via GisBR in a QgsTask (D1, D2).

        Everything that touches the project or the UI is resolved here, on
        the main thread: boundary polygon (D2) — or the bbox/CRS when there
        is none (centroid mode) —, transform context, output path, network
        type and source ids. The download and the GPKG write run in
        ``download_task.MalhaDownloadTask``; progress and cancel are the QGIS
        task manager's. ``_on_download_concluido`` publishes the result.
        """
        tipo_malha = self._malha_tipo()
        uf = self.taUf.text().strip().upper()
        tipo = self.taRecorteTipo.currentData()
        centroids, centroids_crs = None, None
        cent_layer = self.taCentroidsCombo.currentLayer()
        if tipo == 'centroides' and cent_layer is not None:
            centroids, _keys = self._traffic_centroid_points(
                cent_layer, self.taZoneIdField.currentField())
            centroids_crs = cent_layer.crs()

        # D2: com limite (UF ou recorte regional) o bbox do pedido sai do
        # próprio limite em `baixar_malha` / `baixar_malha_osm`; a extensão
        # regional não é resolvida (nem baixada) uma segunda vez só para ser
        # ignorada.
        try:
            if tipo == 'uf':
                limite = gisbr_bridge.limite_uf(uf)
            elif tipo in gisbr_bridge.TIPOS_RECORTE:
                limite = gisbr_bridge.limite_recorte(
                    tipo, self.taRecorte.currentData())
            else:
                limite = None
        except Exception as err:
            self._push_message(
                self.tr('Could not obtain the boundary of the area: {}')
                .format(err), level='critical')
            return

        if limite is not None:
            bbox, bbox_crs = None, None
        else:
            try:
                bbox, bbox_crs = self._gisbr_bbox(
                    centroids, self.taMaxDist.value(), centroids_crs)
            except RuntimeError as err:
                self._push_message(
                    self.tr('Could not obtain region extent: {}').format(err),
                    level='critical')
                return

        tabela = self._download_table_name(tipo_malha, uf, tipo)
        if tipo_malha == 'osm':
            rotulo = (
                self.taRecorte.currentText()
                if tipo in gisbr_bridge.TIPOS_RECORTE and self.taRecorte.currentText()
                else (uf or self.tr('centroids'))
            )
            descricao = self.tr(
                'Desire Lines — downloading the OSM urban network ({})'
            ).format(rotulo)
            ids_fontes = []
            start_msg = self.tr(
                'Downloading the OSM urban network in the background…'
            )
        else:
            descricao = self.tr(
                'Desire Lines — downloading the highway network ({})'
            ).format(uf)
            ids_fontes = self._checked_source_ids()
            start_msg = self.tr(
                'Downloading the highway network in the background…'
            )

        task = download_task.MalhaDownloadTask(
            descricao,
            uf, bbox, bbox_crs, ids_fontes, limite,
            QgsProject.instance().transformContext(), self._output_path(),
            tabela, tipo_malha=tipo_malha)
        task.concluida.connect(self._on_download_concluido)
        self._download_task = task
        self._update_traffic_tab_state()
        QgsApplication.taskManager().addTask(task)
        self._push_message(start_msg, level='info')

    def _on_download_concluido(self, task):
        """Publish the finished download task on the main thread (D1).

        Success: load ``task.tabela`` from the GPKG, select it in
        ``taNetworkCombo``, mark ``taNetFromLayer`` and report. Error is a
        critical message with its text; cancel is an info, nothing published.
        """
        self._download_task = None
        self._update_traffic_tab_state()
        if task.cancelado:
            self._push_message(self.tr('Download cancelled'), level='info')
            return
        if task.erro is not None or not task.uri:
            if getattr(task, 'tipo_malha', 'oficial') == 'osm':
                err_tpl = self.tr('Could not download the OSM urban network: {}')
            else:
                err_tpl = self.tr('Could not download the highway network: {}')
            self._push_message(err_tpl.format(task.erro), level='critical')
            return

        out_layer = (iface.addVectorLayer(task.uri, task.tabela, 'ogr')
                     if iface is not None else None)
        if out_layer is None:
            self._push_message(
                self.tr('Could not load the downloaded network from {}')
                .format(task.uri), level='critical')
            return
        self.taNetworkCombo.setLayer(out_layer)
        self.taNetFromLayer.setChecked(True)
        self._report_download(task.relatorio, task.tabela)

    def _report_download_osm(self, relatorio, table):
        """Push the OSM download report: message bar + consolidation, attribute and timing logs."""
        cons = relatorio.get('consolidacao') or {}
        atrib = relatorio.get('atributos') or {}
        nos_antes = cons.get('nos_antes', 0)
        nos_depois = cons.get('nos_depois', 0)
        arcos_antes = cons.get('arcos_antes', 0)
        arcos_depois = cons.get('arcos_depois', 0)
        sem_lanes = atrib.get('sem_lanes', 0)
        sem_maxspeed = atrib.get('sem_maxspeed', 0)
        feicoes = relatorio.get('feicoes', 0)

        note = self.tr(
            'OSM urban network downloaded: {feicoes} segment(s) into {table} — '
            'consolidation: nodes {nos_antes} → {nos_depois}, arcs {arcos_antes} → {arcos_depois}; '
            'missing attributes: {sem_lanes} without lanes, {sem_maxspeed} without maxspeed'
        ).format(
            feicoes=feicoes,
            table=table,
            nos_antes=nos_antes,
            nos_depois=nos_depois,
            arcos_antes=arcos_antes,
            arcos_depois=arcos_depois,
            sem_lanes=sem_lanes,
            sem_maxspeed=sem_maxspeed,
        )
        self._push_message(
            note, level='warning' if (sem_lanes or sem_maxspeed) else 'success')

        QgsMessageLog.logMessage(
            self.tr(
                'OSM consolidation (radius {:.0f} m): nodes {} → {}, arcs {} → {} ({} cluster(s))'
            ).format(
                cons.get('raio_m', 0.0),
                nos_antes, nos_depois,
                arcos_antes, arcos_depois,
                cons.get('grupos', 0),
            ),
            'Desire Lines', Qgis.MessageLevel.Info)

        QgsMessageLog.logMessage(
            self.tr(
                'OSM attributes: {} segment(s), {} without lanes, {} without maxspeed'
            ).format(atrib.get('total', feicoes), sem_lanes, sem_maxspeed),
            'Desire Lines', Qgis.MessageLevel.Info)

        if relatorio.get('tempos_s'):
            tempos = relatorio['tempos_s']
            QgsMessageLog.logMessage(
                self.tr(
                    'OSM phase times: download {:.1f}s, topology {:.1f}s, '
                    'filter {:.1f}s, consolidation {:.1f}s, layer {:.1f}s '
                    '(total {:.1f}s)'
                ).format(
                    tempos.get('download', 0.0),
                    tempos.get('topologia', 0.0),
                    tempos.get('filtro', 0.0),
                    tempos.get('consolidacao', 0.0),
                    tempos.get('camada', 0.0),
                    tempos.get('total', 0.0),
                ),
                'Desire Lines', Qgis.MessageLevel.Info)

    def _report_download(self, relatorio, table):
        """Push the D5 download report: message bar + per-source, stitching and timing log lines."""
        if (relatorio or {}).get('fonte') == 'osm':
            self._report_download_osm(relatorio, table)
            return

        fontes = relatorio.get('fontes') or []
        removidas = sum(f.get('removidas_inteiras', 0) for f in fontes)
        aparadas = sum(f.get('aparadas', 0) for f in fontes)
        costuradas = (relatorio.get('costura') or {}).get('costuradas', 0)
        note = self.tr(
            'Highway network downloaded: {} segment(s) from {} source(s) '
            'into {}').format(relatorio.get('feicoes', 0), len(fontes), table)
        if removidas or aparadas or costuradas:
            note += self.tr(
                ' — {} removed as duplicates, {} trimmed, {} stitched').format(
                    removidas, aparadas, costuradas)
        note += self.tr(' — per-source report in the Message Log')
        self._push_message(
            note, level='warning' if (removidas or aparadas or costuradas) else 'success')

        for fonte in fontes:
            QgsMessageLog.logMessage(
                self.tr('{}: {} segment(s) kept ({} downloaded, {} outside '
                        'the area, {} removed whole, {} trimmed, {:.0f} m '
                        'removed)').format(
                            fonte.get('nome') or fonte.get('id'),
                            fonte.get('linhas', 0), fonte.get('baixadas', 0),
                            fonte.get('fora_do_recorte', 0),
                            fonte.get('removidas_inteiras', 0),
                            fonte.get('aparadas', 0),
                            fonte.get('metros_removidos', 0.0)),
                'Desire Lines', Qgis.MessageLevel.Info)

        if relatorio.get('costura') is not None:
            c = relatorio.get('costura') or {}
            no_no = c.get('no_no', 0)
            t = c.get('t', 0)
            QgsMessageLog.logMessage(
                self.tr('Stitching: {} node-to-node, {} T').format(no_no, t),
                'Desire Lines', Qgis.MessageLevel.Info)

        if relatorio.get('preenchidos'):
            preenchidos = relatorio['preenchidos']
            detalhes = ', '.join(f'{param} {n}' for param, n in preenchidos.items())
            QgsMessageLog.logMessage(
                self.tr('HCM fields filled from the official data: {}').format(detalhes),
                'Desire Lines', Qgis.MessageLevel.Info)

        if relatorio.get('padrao'):
            padrao = relatorio['padrao']
            detalhes = ', '.join(f'{param} {n}' for param, n in padrao.items())
            QgsMessageLog.logMessage(
                self.tr('HCM fields filled with default values (no data in the source): {}').format(detalhes),
                'Desire Lines', Qgis.MessageLevel.Info)

        if relatorio.get('tempos_s'):
            tempos = relatorio['tempos_s']
            dl = tempos.get('download')
            if isinstance(dl, dict):
                dl_parts = ['{}: {:.1f}s'.format(k, v) for k, v in dl.items()]
                dl_str = '{:.1f}s ({})'.format(sum(dl.values()), ', '.join(dl_parts)) if dl_parts else '{:.1f}s'.format(sum(dl.values()))
            elif isinstance(dl, (int, float)):
                dl_str = '{:.1f}s'.format(dl)
            else:
                dl_str = '0.0s'
            juncao = tempos.get('juncao', 0.0)
            costura = tempos.get('costura', 0.0)
            camada = tempos.get('camada', 0.0)
            total = tempos.get('total', 0.0)
            QgsMessageLog.logMessage(
                self.tr('Phase times: download {}, merge {:.1f}s, stitch {:.1f}s, layer {:.1f}s (total {:.1f}s)').format(
                    dl_str, juncao, costura, camada, total),
                'Desire Lines', Qgis.MessageLevel.Info)

    def run_capacity(self):
        """"Compute capacity": HCM capacity per arc, without assigning (D9).

        Works only on the layer selected in ``taNetworkCombo`` (D1): the
        download is a separate, explicit action.
        """
        road_layer = self.taNetworkCombo.currentLayer()
        ok_cls, tabela_classes = self._read_class_table()
        if not ok_cls:
            return

        progress = self._push_progress(self.tr('Computing HCM capacity…'))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            _g, arcs, _zn, _unc = self.build_traffic_network(
                road_layer=road_layer,
                overrides=self._traffic_overrides(),
                field_map=self._traffic_field_map(),
                defaults=self._traffic_defaults(),
                id_field=self.taIdField.currentField() or None,
                crs=road_layer.crs() if road_layer is not None else None,
                compl_layer=self.taComplCombo.currentLayer(),
                compl_max_dist_m=self.taComplMaxDist.value(),
                tabela_classes=tabela_classes,
            )
            if not arcs:
                return
            self._publish_traffic_layer(
                arcs, [0.0] * len(arcs), {'metodo': 'capacidade'},
                self.traffic_crs, self._nome_tabela('capacidade_hcm'))
        finally:
            QApplication.restoreOverrideCursor()
            if iface is not None and iface.messageBar() is not None:
                iface.messageBar().popWidget(progress)

        self._push_message(
            self.tr('Capacity computed for {} directed arcs — {}').format(
                len(arcs), self._provenance_note(arcs)),
            level='success')

    def _n_conectores(self):
        """Connectors per zone: the widget value in the urban panel, always 1 otherwise."""
        return self.taConectoresPorZona.value() if self._urbano() else 1

    def _controles_layer(self):
        """Intersection-control layer (urban only; None in the highway panel)."""
        return self.taIntersectionsCombo.currentLayer() if self._urbano() else None

    def _regras_layer(self):
        """Turn-rules table (urban only; None in the highway panel)."""
        return self.taTurnsCombo.currentLayer() if self._urbano() else None

    def _atraso_fluxo(self):
        """Approach-flow (Akçelik) intersection delay switch (urban only)."""
        return self._urbano() and self.taIntersectionFlowDelayCheck.isChecked()

    def _contracao_ligada(self):
        """Degree-2 contraction switch (urban only; never contracts in the highway panel)."""
        return self._urbano() and self.taContractCheck.isChecked()

    def _exportar_gmns(self):
        """GMNS export switch (urban only)."""
        return self._urbano() and self.taExportGmnsCheck.isChecked()

    def _conector_classes_proibidas(self):
        """Read 'Classes forbidden for connector' into a tuple of class names.

        Comma, semicolon or whitespace separated (decision 6); empty field
        keeps every link eligible.
        """
        if not self._urbano():
            return ()
        texto = (self.taClassesProibidasConector.text() or '').strip()
        if not texto:
            return ()
        return tuple(
            parte for parte in re.split(r'[\s,;]+', texto) if parte)

    def _conectores_expansao(self):
        """Return {primary zone node: [sub-zones]} for demand expansion.

        Empty when no zone has more than one connector (decision 6): the
        pairs pass through unchanged.
        """
        conectores = getattr(self, 'traffic_conectores_zona', None) or {}
        return {subs[0]: subs for subs in conectores.values() if len(subs) > 1}

    def _expandir_od_conectores(self, od_pairs):
        """Split node-keyed OD pairs across the zone sub-zones (decision 6)."""
        mapa = self._conectores_expansao()
        if not mapa or not od_pairs:
            return od_pairs
        return network.expandir_od_conectores(od_pairs, mapa)

    def _expandir_classes_conectores(self, classes):
        """Split each class's OD pairs across the zone sub-zones (decision 6)."""
        mapa = self._conectores_expansao()
        if not mapa or not classes:
            return classes
        return [
            multiclass.Classe(
                classe.nome,
                network.expandir_od_conectores(classe.od_pairs, mapa),
                classe.ucp, classe.pesado)
            for classe in classes
        ]

    def _prepare_assignment(self, with_ids=False, class_specs=None):
        """Build the traffic network and read OD pairs from the Assignment tab (D5).

        Pushes the same critical messages and returns ``None`` on any missing
        or incompatible input (empty centroids, invalid/unconnected network,
        or no matching OD pairs).

        Args:
            with_ids (bool): When True, also return the parallel list of
                original ``(orig_id, dest_id)`` tuples from ``read_od_pairs``
                (or ``{field: [(orig_id, dest_id)]}`` when ``class_specs`` is
                given).
            class_specs (list | None): Validated rows of the class table
                (multiclass mode, issue #4). The network is then built with
                capacity in PCE/h and ``od_pairs`` is a list of
                ``multiclass.Classe`` (demand as read, before the K factor).

        Returns:
            tuple | None: ``(graph, arcs, zone_node, od_pairs, unmatched)``
            when ``with_ids`` is False, or
            ``(graph, arcs, zone_node, od_pairs, unmatched, od_ids)`` when
            ``with_ids`` is True; ``None`` if preparation aborted early.
        """
        ok_cls, tabela_classes = self._read_class_table()
        if not ok_cls:
            return None

        road_layer = self.taNetworkCombo.currentLayer()
        cent_layer = self.taCentroidsCombo.currentLayer()
        max_dist_m = self.taMaxDist.value()

        centroids, zone_keys = (
            self._traffic_centroid_points(
                cent_layer, self.taZoneIdField.currentField())
            if cent_layer is not None else ([], [])
        )
        if not centroids:
            self._push_message(
                self.tr('The centroids layer has no usable geometry.'),
                level='critical')
            return None

        # D4: the clipping box is built from the centroids only after they
        # are in the metric working CRS (buffer in real metres).
        clip_buffer_m = max_dist_m

        g, arcs, zone_node, _unconnected = self.build_traffic_network(
            road_layer=road_layer,
            centroids=centroids,
            zone_keys=zone_keys,
            overrides=self._traffic_overrides(),
            field_map=self._traffic_field_map(),
            defaults=self._traffic_defaults(),
            max_dist_m=max_dist_m,
            id_field=self.taIdField.currentField() or None,
            crs=(road_layer.crs() if road_layer is not None
                 else cent_layer.crs()),
            centroids_crs=cent_layer.crs(),
            clip_buffer_m=clip_buffer_m,
            compl_layer=self.taComplCombo.currentLayer(),
            compl_max_dist_m=self.taComplMaxDist.value(),
            connector_ffs_kmh=self.taConnSpeed.value(),
            connector_capacity_vph=self.taConnCapacity.value(),
            n_conectores=self._n_conectores(),
            classes_proibidas=self._conector_classes_proibidas(),
            capacidade_em_ucp=bool(class_specs),
            controles_layer=self._controles_layer(),
            regras_layer=self._regras_layer(),
            osm_path=self._osm_restrictions_path(),
            atraso_fluxo=self._atraso_fluxo(),
            tabela_classes=tabela_classes,
            exigir_capacidade=self._capacity_daily(),
        )
        if g is None or not zone_node:
            return None

        if class_specs:
            fields = [spec['field'] for spec in class_specs]
            if with_ids:
                by_field, unmatched, ids_by_field = self.read_od_pairs(
                    self.taMatrixCombo.currentLayer(), zone_node,
                    origin_field=self.taOriginField.currentField(),
                    dest_field=self.taDestField.currentField(),
                    value_fields=fields, with_ids=True)
            else:
                by_field, unmatched = self.read_od_pairs(
                    self.taMatrixCombo.currentLayer(), zone_node,
                    origin_field=self.taOriginField.currentField(),
                    dest_field=self.taDestField.currentField(),
                    value_fields=fields)
            classes = [
                multiclass.Classe(spec['field'], by_field[spec['field']],
                                  spec['ucp'], spec['heavy'])
                for spec in class_specs
            ]
            if not any(c.od_pairs for c in classes):
                self._push_message(
                    self.tr('No OD pair matches the connected centroids. Check '
                            'that Origin, Destination and Traffic id use the '
                            'same id scheme.'), level='critical')
                return None
            if with_ids:
                return g, arcs, zone_node, classes, unmatched, ids_by_field
            return g, arcs, zone_node, classes, unmatched

        if with_ids:
            od_pairs, unmatched, od_ids = self.read_od_pairs(
                self.taMatrixCombo.currentLayer(), zone_node,
                origin_field=self.taOriginField.currentField(),
                dest_field=self.taDestField.currentField(),
                value_field=self.taValueField.currentField(),
                with_ids=True)
        else:
            od_pairs, unmatched = self.read_od_pairs(
                self.taMatrixCombo.currentLayer(), zone_node,
                origin_field=self.taOriginField.currentField(),
                dest_field=self.taDestField.currentField(),
                value_field=self.taValueField.currentField())
        if not od_pairs:
            self._push_message(
                self.tr('No OD pair matches the connected centroids. Check '
                        'that Origin, Destination and Traffic id use the '
                        'same id scheme.'), level='critical')
            return None

        if with_ids:
            return g, arcs, zone_node, od_pairs, unmatched, od_ids
        return g, arcs, zone_node, od_pairs, unmatched

    def _avisa_motor_aon(self):
        """Log a warning when AoN falls back from SciPy to pure-Python heapq."""
        if assignment.AON_MOTOR != 'scipy' or assignment.motor_aon_efetivo() == 'scipy':
            return
        try:
            import numpy
            pin = ' "numpy=={}"'.format(numpy.__version__)
        except ImportError:
            pin = ''
        QgsMessageLog.logMessage(
            self.tr(
                'SciPy is not available in the QGIS Python environment; the '
                'assignment uses the pure-Python shortest path (heapq), which is '
                'slow and runs on a single core. To enable the compiled engine, '
                'install SciPy and restart QGIS. Windows (OSGeo4W Shell): '
                'python -m pip install scipy. QGIS Flatpak: flatpak run '
                '--command=python3 org.qgis.qgis -m pip install --user scipy{} '
                '(the Flatpak has no pip3, only python3 -m pip). Other Linux/macOS: '
                'python3 -m pip install --user scipy (or the python3-scipy package '
                'of your distribution).'
            ).format(pin),
            'Desire Lines',
            Qgis.MessageLevel.Warning,
        )

    def run_assignment(self):
        """"Assign": build the network, run AoN or MSA/BPR and publish the flows.

        Works only on the layer selected in ``taNetworkCombo`` (D1): the
        download is a separate, explicit action. Logs the method used, the
        D7 provenance summary, the urban-arc count (D11) and the final gap
        — 'n/a' under AoN, where capacity never fed back into cost, so v/c
        above 1 means overload rather than equilibrium.
        """
        self._avisa_motor_aon()
        method = self._traffic_method()
        scenario_name = self.taScenarioName.text().strip()
        ind = None
        mov_table = None
        atraso_inter = None
        skim_table = None
        skim_summary = None
        gmns_pasta = None
        gmns_cont = None

        # Multiclass (issue #4) and the input conversion — unit, N, K and D
        # (issue #7) — are validated before anything runs: nothing is
        # assumed in silence (D7).
        specs = None
        if self._is_multiclass():
            if method == 'sue':
                self._push_message(self.tr(
                    'SUE (logit, Dial) supports a single demand class only: '
                    'remove the rows of the "Demand classes" table or choose '
                    'another method.'),
                    level='warning')
                return
            specs = self._validate_class_inputs()
            if specs is None:
                return
        ok, conv = self._input_conversion()
        if not ok:
            return
        f = (conv or {}).get('fator_conversao')

        prog = self._iniciar_progresso(
            self.tr('Assignment ({})').format(method.upper())
        )
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            prepared = self._prepare_assignment(class_specs=specs)
            if prepared is None:
                return
            g, arcs, zone_node, od_pairs, unmatched = prepared

            gap_tol = self.taGapTol.value()
            if specs:
                classes = od_pairs
                if f is not None:
                    classes = multiclass.aplicar_fator_k(classes, f)
                classes = self._expandir_classes_conectores(classes)
                g_c, arcs_c, mapa = self._contrair_para_alocacao(
                    arcs, zone_node, method)
                flows, _history, stats = multiclass.assign_multiclasse(
                    g if mapa is None else g_c,
                    arcs=arcs if mapa is None else arcs_c, classes=classes,
                    method=method,
                    max_iter=self.taMaxIter.value(),
                    gap_tol=gap_tol,
                    progress=prog)
                flows = self._expandir_fluxos(flows, mapa)
                stats = self._expandir_stats_classes(stats, mapa)
            else:
                if f is not None:
                    od_pairs = multiclass.aplicar_fator_k(
                        [multiclass.Classe('demanda', od_pairs, 1.0, False)], f
                    )[0].od_pairs
                od_pairs = self._expandir_od_conectores(od_pairs)
                assign_kwargs = {
                    'max_iter': self.taMaxIter.value(),
                    'gap_tol': gap_tol,
                }
                if method == 'sue':
                    assign_kwargs['theta'] = self.taTheta.value()
                g_c, arcs_c, mapa = self._contrair_para_alocacao(
                    arcs, zone_node, method)
                flows, _history, stats = assignment.assign(
                    g if mapa is None else g_c, arcs if mapa is None else arcs_c,
                    od_pairs, method=method, progress=prog, **assign_kwargs)
                flows = self._expandir_fluxos(flows, mapa)
            stats = self._annotate_stats(stats, specs, conv)
            stats['arcos_antes'] = len(arcs)
            stats['arcos_depois'] = (
                len(arcs) if mapa is None else mapa['n_contraidos'])
            suffix = scenarios.slug(scenario_name)
            table = (self._nome_tabela(
                f"alocacao_{stats.get('metodo', method)}_{suffix}")
                     if suffix else None)
            assigned_layer = self._publish_traffic_layer(
                arcs, flows, stats, self.traffic_crs, table)
            if assigned_layer is not None:
                self.taCalibAssignCombo.setLayer(assigned_layer)
            # Scenario summary (<table>_resumo): indicators of the published
            # arcs, taken from the memory layer, never recomputed by hand.
            mem = self._last_assignment_mem
            base_table = table or mem.name()
            records, _geoms = outputs.registros_da_camada(mem)
            ind = scenarios.indicadores(records)
            has_movimentos = (
                self._has_expanded_intersections
                or any(
                    getattr(a, 'scope', None) == network.MOVIMENTO_SCOPE
                    for a in arcs
                )
            )
            atraso_inter = (
                outputs.atraso_intersecoes_veic_h(arcs, flows, stats=stats)
                if has_movimentos else None
            )
            summary = outputs.resumo_to_layer(
                ind, stats, scenario_name or None, base_table,
                atraso_intersecoes_veic_h=atraso_inter)
            ui_common.write_layer_to_gpkg_file(
                summary, self._output_path(), f'{base_table}_resumo',
                QgsProject.instance().transformContext())
            # Expanded intersection movements (<table>_movimentos), only when
            # at least one intersection node was expanded (A3).
            if has_movimentos:
                mov_table = f'{base_table}_movimentos'
                mov_mem = outputs.movimentos_to_layer(
                    arcs, flows, stats=stats, crs=self.traffic_crs,
                    layer_name=mov_table)
                self._write_layer_to_gpkg(mov_mem, mov_table)
            # GMNS export: network + result (volume, vc) of the published layer.
            if self._exportar_gmns():
                gmns_pasta, gmns_cont = self._export_gmns(arcs, base_table)
            # Skim matrix (<table>_skim): zone × zone times and distances
            # computed on the final equilibrium (or AoN free-flow) costs (D4).
            if self.taSkimCheck.isChecked():
                skim_table = f'{base_table}_skim'
                custos = skims.custos_equilibrio(
                    arcs, flows, method=stats.get('metodo', method))
                skim_rows, skim_summary = skims.calcular_skims(
                    g, custos, zone_node,
                    conectores_por_zona=getattr(
                        self, 'traffic_conectores_zona', None))
                skim_mem = outputs.skims_to_layer(
                    skim_rows, layer_name=skim_table)
                self._write_layer_to_gpkg(skim_mem, skim_table)
        except progresso.Cancelado:
            self._push_message(
                self.tr('Cancelled by the user.'), level='info')
            return
        except Exception as err:
            self._push_message(
                self.tr('Traffic assignment failed: {}').format(err),
                level='critical')
            return
        finally:
            aon_csgraph.encerrar_trabalhadores()
            QApplication.restoreOverrideCursor()
            if (iface is not None and prog.widget is not None
                    and iface.messageBar() is not None):
                iface.messageBar().popWidget(prog.widget)

        notes = [self._provenance_note(arcs)]
        if mapa is not None:
            notes.append(self.tr('contraction: {} → {} arcs').format(
                stats['arcos_antes'], stats['arcos_depois']))
        notes.extend(self._class_notes(stats, specs, conv))
        if stats.get('theta') is not None:
            notes.append(self.tr('θ = {:g} 1/min').format(stats['theta']))
        gap_not_reached = False
        if stats['gap'] is None:
            notes.append(self.tr(
                'gap: n/a — AoN does not feed capacity back into cost, so v/c '
                'above 1 diagnoses overload, not equilibrium'))
        elif stats['gap'] > gap_tol:
            gap_not_reached = True
            notes.append(self.tr(
                'gap target not reached: final gap {} > {} after {} '
                'iteration(s) — increase the iterations').format(
                    scenario_layout._num(stats['gap'], 6),
                    scenario_layout._num(gap_tol, 6),
                    stats['iteracoes']))
        else:
            notes.append(self.tr('final gap: {:.4f} in {} iteration(s)').format(
                stats['gap'], stats['iteracoes']))
        if unmatched:
            notes.append(self.tr('{} matrix rows had unknown ids').format(unmatched))
        if stats['unreachable']:
            notes.append(self.tr('{} pairs unreachable (disconnected network)')
                         .format(stats['unreachable']))
        if ind is not None:
            notes.append(self.tr('veh·h: {}; veh·km: {}').format(
                scenario_layout._num(ind['veic_h']),
                scenario_layout._num(ind['veic_km'])))
        if mov_table is not None:
            notes.append(self.tr('movements: {} (intersection delay: {} veh·h)').format(
                mov_table, scenario_layout._num(atraso_inter)))
        if gmns_pasta is not None:
            notes.append(self.tr('GMNS: {} ({} links)').format(
                gmns_pasta, gmns_cont['links']))
        if skim_summary is not None:
            if skim_summary['inalcancaveis']:
                notes.append(self.tr('skim: {} ({} pairs, {} unreachable)').format(
                    skim_table, skim_summary['pares'],
                    skim_summary['inalcancaveis']))
            else:
                notes.append(self.tr('skim: {} ({} pairs)').format(
                    skim_table, skim_summary['pares']))
        road_arcs = sum(
            1 for a in arcs
            if getattr(a, 'scope', None) not in network.VIRTUAL_SCOPES
        )
        self._push_message(
            self.tr('{} done: {} pairs allocated over {} arcs — {}').format(
                method.upper(), stats['allocated'], road_arcs, '; '.join(notes)),
            level='warning' if gap_not_reached else 'success')

    @staticmethod
    def _selected_posts_layer(posts_layer, selected_feats):
        """Build a temporary Point memory layer holding only the selected posts."""
        crs_auth = outputs._crs_authid(posts_layer.crs())
        wkb_str = QgsWkbTypes.displayString(posts_layer.wkbType()) or 'Point'
        if wkb_str == 'NoGeometry':
            wkb_str = 'Point'
        mem = QgsVectorLayer(f'{wkb_str}?crs={crs_auth}', 'selected_posts', 'memory')
        provider = mem.dataProvider()
        provider.addAttributes([outputs._create_field('_sl_cnt', 'double')])
        mem.updateFields()
        feats = []
        mem_fields = mem.fields()
        for src in selected_feats:
            geom = src.geometry()
            if geom is None or geom.isNull() or geom.isEmpty():
                continue
            feat = QgsFeature(mem_fields)
            feat.setGeometry(geom)
            feat.setAttributes([1.0])
            feats.append(feat)
        if feats:
            provider.addFeatures(feats)
            mem.updateExtents()
        return mem

    def run_select_link(self):
        """"Select link analysis": decompose traffic crossing selected arcs or posts (D4/D5)."""
        self._avisa_motor_aon()
        if self._traffic_method() == 'sue':
            self._push_message(
                self.tr(
                    'Select-link analysis does not support SUE (logit, Dial): '
                    'choose AoN, MSA, FW, CFW or BFW.'
                ),
                level='warning',
            )
            return
        assign_layer = self.taCalibAssignCombo.currentLayer()
        posts_layer = self.taCountsCombo.currentLayer()

        selected_arcs_feats = (
            list(assign_layer.selectedFeatures())
            if assign_layer is not None else []
        )
        selected_posts_feats = (
            list(posts_layer.selectedFeatures())
            if posts_layer is not None else []
        )
        if not selected_arcs_feats and not selected_posts_feats:
            self._push_message(
                self.tr(
                    'Select at least one arc on the assignment layer or one post '
                    'on the count-posts layer before running select-link analysis.'
                ),
                level='warning',
            )
            return

        specs = None
        if self._is_multiclass():
            specs = self._validate_class_inputs()
            if specs is None:
                return
        ok, conv = self._input_conversion()
        if not ok:
            return
        f = (conv or {}).get('fator_conversao')

        method = self._traffic_method()
        scenario_name = self.taScenarioName.text().strip()
        prog = self._iniciar_progresso(
            self.tr('Select link ({})').format(method.upper())
        )
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            prepared = self._prepare_assignment(class_specs=specs)
            if prepared is None:
                return
            g, arcs, zone_node, od_pairs, _unmatched = prepared

            gap_tol = self.taGapTol.value()
            registro = {}
            if specs:
                classes_work = (
                    multiclass.aplicar_fator_k(od_pairs, f)
                    if f is not None else od_pairs
                )
                classes_work = self._expandir_classes_conectores(classes_work)
                flows, _history, stats = multiclass.assign_multiclasse(
                    g,
                    arcs=arcs,
                    classes=classes_work,
                    method=method,
                    max_iter=self.taMaxIter.value(),
                    gap_tol=gap_tol,
                    progress=prog,
                    registro=registro,
                )
            else:
                od_pairs_work = (
                    multiclass.aplicar_fator_k(
                        [multiclass.Classe('demanda', od_pairs, 1.0, False)], f
                    )[0].od_pairs
                    if f is not None else od_pairs
                )
                od_pairs_work = self._expandir_od_conectores(od_pairs_work)
                flows, _history, stats = assignment.assign(
                    g,
                    arcs,
                    od_pairs_work,
                    method=method,
                    max_iter=self.taMaxIter.value(),
                    gap_tol=gap_tol,
                    progress=prog,
                    registro=registro,
                )

            arc_idx_by_id = {str(arc.arc_id): i for i, arc in enumerate(arcs)}
            prefer_posts = (
                posts_layer is not None
                and bool(selected_posts_feats)
                and iface is not None
                and getattr(iface, 'activeLayer', None) is not None
                and iface.activeLayer() is posts_layer
            )
            use_posts = prefer_posts or (
                not selected_arcs_feats and bool(selected_posts_feats)
            )

            arcos_sel = []
            if not use_posts:
                assign_fields = [f.name() for f in assign_layer.fields()]
                if 'arc_id' not in assign_fields:
                    self._push_message(
                        self.tr(
                            'Layer "{}" has no arc_id field and cannot be used for '
                            'select-link analysis.'
                        ).format(assign_layer.name()),
                        level='critical',
                    )
                    return
                seen = set()
                for feat in selected_arcs_feats:
                    raw_aid = feat['arc_id']
                    if raw_aid is None or raw_aid == NULL:
                        continue
                    idx = arc_idx_by_id.get(str(raw_aid))
                    if idx is not None and idx not in seen:
                        seen.add(idx)
                        arcos_sel.append(idx)
                if not arcos_sel:
                    self._push_message(
                        self.tr(
                            'None of the selected arcs match the current highway network.'
                        ),
                        level='warning',
                    )
                    return
            else:
                mem_assign_layer = outputs.flows_to_layer(
                    arcs, flows, stats=stats, crs=self.traffic_crs
                )
                sel_posts_layer = self._selected_posts_layer(
                    posts_layer, selected_posts_feats
                )
                if sel_posts_layer.featureCount() == 0:
                    self._push_message(
                        self.tr('The selected count posts have no usable geometry.'),
                        level='warning',
                    )
                    return
                max_dist_m = self.taCalibMaxDist.value()
                try:
                    resultados, _n_inv = counts.casar_postos(
                        assign_layer=mem_assign_layer,
                        posts_layer=sel_posts_layer,
                        count_field='_sl_cnt',
                        id_field=None,
                        max_dist_m=max_dist_m,
                        fator=1.0,
                        transform_context=QgsProject.instance().transformContext(),
                    )
                except (ValueError, RuntimeError) as err:
                    self._push_message(str(err), level='critical')
                    return
                seen = set()
                for r in resultados:
                    if r.get('faixa') == 'sem_link':
                        continue
                    for aid in (r.get('arc_ids') or []):
                        idx = arc_idx_by_id.get(str(aid))
                        if idx is not None and idx not in seen:
                            seen.add(idx)
                            arcos_sel.append(idx)
                if not arcos_sel:
                    self._push_message(
                        self.tr(
                            'No selected count post matched the highway network '
                            'within {:.0f} m.'
                        ).format(max_dist_m),
                        level='warning',
                    )
                    return

            prog.etapa(self.tr('select link'))
            if specs:
                fluxos_sl, submatriz_nodes, sl_stats = selectlink.analisar(
                    g, registro, arcos_sel, classes=classes_work,
                    conectores_por_zona=getattr(
                        self, 'traffic_conectores_zona', None),
                    progress=prog,
                )
            else:
                fluxos_sl, submatriz_nodes, sl_stats = selectlink.analisar(
                    g, registro, arcos_sel, od_pairs=od_pairs_work,
                    conectores_por_zona=getattr(
                        self, 'traffic_conectores_zona', None),
                    progress=prog,
                )

            node_to_zone = {node: z for z, node in zone_node.items()}
            submatriz = [
                (node_to_zone.get(o, o), node_to_zone.get(d, d), dem)
                for o, d, dem in submatriz_nodes
            ]

            cent_layer = self.taCentroidsCombo.currentLayer()
            pontos_zona = {}
            if cent_layer is not None:
                cent_pts, cent_keys = self._traffic_centroid_points(
                    cent_layer, self.taZoneIdField.currentField()
                )
                cent_crs = cent_layer.crs()
                work_crs = getattr(self, 'traffic_crs', None)
                if (cent_pts and work_crs is not None and cent_crs is not None
                        and cent_crs.isValid() and work_crs.isValid()
                        and cent_crs != work_crs):
                    xform = QgsCoordinateTransform(
                        cent_crs, work_crs, QgsProject.instance()
                    )
                    cent_pts = [
                        (p.x(), p.y())
                        for p in (
                            xform.transform(QgsPointXY(x, y)) for x, y in cent_pts
                        )
                    ]
                pontos_zona = dict(zip(cent_keys, cent_pts))
            if not pontos_zona:
                pontos_zona = dict(getattr(self, 'traffic_anchors', None) or {})

            suffix = scenarios.slug(scenario_name)
            default_base = (
                f"alocacao_{stats.get('metodo', method)}_{suffix}"
                if suffix else f"alocacao_{stats.get('metodo', method)}"
            )
            base = self._nome_tabela((
                scenarios.slug(assign_layer.name(), max_len=50)
                if assign_layer is not None else ''
            ) or default_base)
            sl_arcs_table = f'{base}_sl'
            sl_matrix_table = f'{base}_sl_matriz'
            sl_desire_table = f'{base}_sl_desejo'

            sl_arcs_mem = outputs.select_link_to_layer(
                arcs,
                fluxos_sl,
                flows,
                arcos_sel,
                crs=self.traffic_crs,
                layer_name=sl_arcs_table,
                fluxos_sl_classe=sl_stats.get('fluxos_classe'),
                classes=sl_stats.get('classes'),
            )
            sl_matrix_mem = outputs.select_link_matrix_to_layer(
                submatriz,
                layer_name=sl_matrix_table,
            )
            sl_desire_mem = outputs.desire_lines_to_layer(
                submatriz,
                pontos_zona,
                crs=self.traffic_crs,
                layer_name=sl_desire_table,
            )

            sl_arcs_out = self._write_layer_to_gpkg(sl_arcs_mem, sl_arcs_table)
            self._write_layer_to_gpkg(sl_matrix_mem, sl_matrix_table)
            sl_desire_out = self._write_layer_to_gpkg(sl_desire_mem, sl_desire_table)
            if sl_arcs_out is not None and sl_arcs_out.featureCount() > 0:
                ui_common.apply_desire_lines_style(sl_arcs_out, 'volume_sl')
            if sl_desire_out is not None and sl_desire_out.featureCount() > 0:
                ui_common.apply_desire_lines_style(sl_desire_out, 'demanda')
        except progresso.Cancelado:
            self._push_message(
                self.tr('Cancelled by the user.'), level='info'
            )
            return
        except Exception as err:
            self._push_message(
                self.tr('Select-link analysis failed: {}').format(err),
                level='critical',
            )
            return
        finally:
            aon_csgraph.encerrar_trabalhadores()
            QApplication.restoreOverrideCursor()
            if (iface is not None and prog.widget is not None
                    and iface.messageBar() is not None):
                iface.messageBar().popWidget(prog.widget)

        unit_label = self.tr('PCE') if specs else self.tr('veh')
        dem_total = sl_stats.get('demanda_total_sel', 0.0)
        n_pairs = sl_stats.get('pares', len(submatriz))
        msg = self.tr(
            'Select link ({method}): {n_arcs} arc(s), {n_pairs} OD pair(s), '
            'selected demand {dem:.1f} {unit} — layers: {arcs_tbl}, '
            '{matrix_tbl}, {desire_tbl}'
        ).format(
            method=method.upper(),
            n_arcs=len(arcos_sel),
            n_pairs=n_pairs,
            dem=dem_total,
            unit=unit_label,
            arcs_tbl=sl_arcs_table,
            matrix_tbl=sl_matrix_table,
            desire_tbl=sl_desire_table,
        )
        self._push_message(msg, level='success' if n_pairs > 0 else 'warning')

    def _read_zone_field(self, layer, zone_field, value_field):
        """Sum a numeric centroid-layer field per zone (production or attraction).

        Raises:
            ValueError: When a feature has an empty, non-numeric or negative
                value in ``value_field`` (nothing is assumed in silence).
        """
        values = {}
        for feat in layer.getFeatures():
            zone = self._zone_key(feat[zone_field])
            raw = feat[value_field]
            try:
                val = float(raw)
            except (TypeError, ValueError):
                val = None
            if val is None or val != val or val < 0.0:
                raise ValueError(self.tr(
                    "field '{}' has an empty, non-numeric or negative value "
                    "for zone {}").format(value_field, zone))
            values[zone] = values.get(zone, 0.0) + val
        return values

    def run_gravity_model(self):
        """"Run gravity model": calibrate, distribute and (optionally) feed back (D7).

        Allocates the observed matrix (× K·D factor) and takes the congested
        skim; calibrates beta on the observed mean travel time; distributes
        productions and attractions (centroid fields, or the observed
        margins) with Furness; with feedback, loops distribution and
        assignment by MSA on the matrices. Calibration and distribution work
        in the unit of the input matrix; only the assignment callback applies
        the factor, so ``matriz_od_gravidade`` comes back in that same unit.
        """
        self._avisa_motor_aon()
        if self._is_multiclass():
            self._push_message(self.tr(
                'The gravity model supports a single demand class only: '
                'remove the rows of the "Demand classes" table.'),
                level='warning')
            return
        ok, conv = self._input_conversion()
        if not ok:
            return
        f = (conv or {}).get('fator_conversao')

        funcao = self.taGravityFunction.currentData()
        shape_a = self.taGravityShape.value() if funcao == 'gama' else 1.0
        prod_field = self.taGravityProdField.currentField()
        attr_field = self.taGravityAttrField.currentField()
        feedback = self.taGravityFeedback.isChecked()
        fb_max_iter = self.taGravityMaxIter.value()
        fb_tol = self.taGravityTol.value()
        method = self._traffic_method()
        gap_tol = self.taGapTol.value()
        max_iter = self.taMaxIter.value()
        theta = self.taTheta.value() if method == 'sue' else None
        table = self._nome_tabela('matriz_od_gravidade')

        prog = self._iniciar_progresso(self.tr('Gravity model'))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            prepared = self._prepare_assignment(with_ids=True)
            if prepared is None:
                return
            g, arcs, zone_node, od_pairs, unmatched, od_ids = prepared

            # Observed matrix in the input unit, keyed by zone id.
            matriz_obs = {}
            for (_o, _d, dem), (o_raw, d_raw) in zip(od_pairs, od_ids):
                par = (self._zone_key(o_raw), self._zone_key(d_raw))
                if par[0] == par[1] or not dem > 0.0:
                    continue
                matriz_obs[par] = matriz_obs.get(par, 0.0) + float(dem)
            if not matriz_obs:
                self._push_message(self.tr(
                    'The observed matrix has no positive inter-zone demand.'),
                    level='critical')
                return

            # Allocation (and the feedback callback) on the contracted network;
            # the skim below reads the expanded flows on the original one.
            g_c, arcs_c, mapa = self._contrair_para_alocacao(
                arcs, zone_node, method)

            def alocar_e_skim(matriz):
                """Assign ``matriz`` (input unit × factor) and return skim times (h)."""
                pares = [
                    (zone_node[o], zone_node[d], t)
                    for (o, d), t in matriz.items()
                    if o in zone_node and d in zone_node
                ]
                if f is not None:
                    pares = multiclass.aplicar_fator_k(
                        [multiclass.Classe('demanda', pares, 1.0, False)], f
                    )[0].od_pairs
                pares = self._expandir_od_conectores(pares)
                assign_kwargs = {'max_iter': max_iter, 'gap_tol': gap_tol}
                if method == 'sue':
                    assign_kwargs['theta'] = theta
                flows, _hist, stats = assignment.assign(
                    g if mapa is None else g_c, arcs if mapa is None else arcs_c,
                    pares, method=method, progress=prog, **assign_kwargs)
                flows = self._expandir_fluxos(flows, mapa)
                custos = skims.custos_equilibrio(
                    arcs, flows, method=stats.get('metodo', method))
                linhas, _resumo = skims.calcular_skims(
                    g, custos, zone_node,
                    conectores_por_zona=getattr(
                        self, 'traffic_conectores_zona', None))
                return {
                    (o, d): t_h for o, d, t_h, _tl, _km, alc in linhas
                    if alc and t_h is not None
                }

            custos0 = alocar_e_skim(matriz_obs)
            calib = demand.calibrar(matriz_obs, custos0, funcao, a=shape_a)
            beta = calib['beta']

            # Margins: centroid fields, or the observed ones when empty.
            cent_layer = self.taCentroidsCombo.currentLayer()
            zone_field = self.taZoneIdField.currentField()
            margem_prod, margem_atr = {}, {}
            for (o, d), t in matriz_obs.items():
                margem_prod[o] = margem_prod.get(o, 0.0) + t
                margem_atr[d] = margem_atr.get(d, 0.0) + t
            producoes = (self._read_zone_field(cent_layer, zone_field, prod_field)
                         if prod_field else margem_prod)
            atracoes = (self._read_zone_field(cent_layer, zone_field, attr_field)
                        if attr_field else margem_atr)

            if feedback:
                prog.etapa(self.tr('Gravity model · feedback'))
                matriz, _hist, fb_info = demand.realimentar(
                    producoes, atracoes, funcao, beta, alocar_e_skim, custos0,
                    a=shape_a, max_iter=fb_max_iter, tol=fb_tol)
                info_furness = fb_info['furness']
            else:
                matriz, info_furness = demand.distribuir(
                    producoes, atracoes, custos0, funcao, beta, shape_a)
                fb_info = None

            ordem = sorted(
                matriz, key=lambda p: tuple((isinstance(z, str), z) for z in p))
            linhas_out = [(o, d, matriz[(o, d)]) for o, d in ordem]
            mem = outputs.gravity_matrix_to_layer(linhas_out, layer_name=table)
            self._write_layer_to_gpkg(mem, table)
        except progresso.Cancelado:
            self._push_message(
                self.tr('Cancelled by the user.'), level='info')
            return
        except Exception as err:
            self._push_message(
                self.tr('Gravity model failed: {}').format(err),
                level='critical')
            return
        finally:
            aon_csgraph.encerrar_trabalhadores()
            QApplication.restoreOverrideCursor()
            if (iface is not None and prog.widget is not None
                    and iface.messageBar() is not None):
                iface.messageBar().popWidget(prog.widget)

        not_converged = False
        notes = []
        if not calib['convergiu']:
            not_converged = True
            notes.append(self.tr(
                'calibration did not converge after {} iteration(s)').format(
                    calib['iteracoes']))
        if not info_furness['convergiu']:
            not_converged = True
            notes.append(self.tr(
                'Furness did not converge: margin error {} after {} '
                'iteration(s)').format(
                    scenario_layout._num(info_furness['erro_margem'], 6),
                    info_furness['iteracoes']))
        if fb_info is not None:
            if fb_info['convergiu']:
                notes.append(self.tr(
                    'feedback: converged in {} iteration(s) (difference {})'
                ).format(fb_info['iteracoes'],
                         scenario_layout._num(fb_info['diferenca_final'], 6)))
            else:
                not_converged = True
                notes.append(self.tr(
                    'feedback did not converge: difference {} >= {} after {} '
                    'iteration(s) — increase the iterations').format(
                        scenario_layout._num(fb_info['diferenca_final'], 6),
                        scenario_layout._num(fb_tol, 6),
                        fb_info['iteracoes']))
        if info_furness['atracoes_escaladas']:
            notes.append(self.tr(
                'attractions scaled to the total of the productions'))
        if info_furness['zonas_sem_par']:
            shown = info_furness['zonas_sem_par'][:10]
            names = [
                '{} {}'.format(
                    self.tr('origin') if papel == 'origem'
                    else self.tr('destination'), zona)
                for papel, zona in shown
            ]
            if len(info_furness['zonas_sem_par']) > len(shown):
                names.append('…')
            notes.append(self.tr(
                'zones without any reachable pair (left out): {}').format(
                    ', '.join(names)))
        if unmatched:
            notes.append(self.tr('{} matrix rows had unknown ids').format(unmatched))
        if conv is not None:
            notes.append(self.tr('{}; output matrix in the same unit').format(
                self._conv_unit_note(conv)))
        elif self._capacity_daily():
            notes.append(self.tr('{}; output matrix in the same unit').format(
                self._conv_unit_note(None)))
        notes.append(self.tr('table: {} ({} pairs)').format(table, len(linhas_out)))

        self._push_message(
            self.tr(
                'Gravity model ({func}): beta = {beta}; mean travel time '
                'observed {obs} min, modelled {mod} min; Furness: {it} '
                'iteration(s) — {notes}'
            ).format(
                func=funcao,
                beta=scenario_layout._num(beta, 6),
                obs=scenario_layout._num(calib['tempo_medio_obs'] * 60.0, 2),
                mod=scenario_layout._num(calib['tempo_medio_mod'] * 60.0, 2),
                it=info_furness['iteracoes'],
                notes='; '.join(notes)),
            level='warning' if not_converged else 'success')

    @staticmethod
    def _scenario_meta(layer):
        """Read the ``<table>_resumo`` summary stored next to a GPKG layer.

        Returns:
            dict | None: ``outputs.ler_resumo`` of the summary table, or None
            when the layer is not a GeoPackage layer or has no valid summary.
        """
        if layer.providerType() != 'ogr':
            return None
        source = layer.source()
        path = source.split('|', 1)[0]
        if not path.lower().endswith('.gpkg'):
            return None
        table = None
        for part in source.split('|')[1:]:
            if part.startswith('layername='):
                table = part[len('layername='):]
        if not table:
            return None
        summary = QgsVectorLayer(
            f'{path}|layername={table}_resumo', f'{table}_resumo', 'ogr')
        if not summary.isValid():
            return None
        return outputs.ler_resumo(summary)

    def run_scenario_comparison(self):
        """"Compare and build layout": base x proposed, arc by arc, plus a 5-sheet layout.

        Matches arcs by ``arc_id``, writes the comparison table to the output
        GeoPackage, loads the delta and LOS-change layers styled, and builds
        the print layout. The comparison layer is kept even when the layout
        cannot be built (QGIS older than 3.12).
        """
        base_layer = self.taScenBaseCombo.currentLayer()
        prop_layer = self.taScenPropCombo.currentLayer()
        if base_layer is None or prop_layer is None:
            self._push_message(
                self.tr('Choose the base and the proposed assignment layers.'),
                level='warning')
            return
        if base_layer.id() == prop_layer.id():
            self._push_message(
                self.tr('The base and the proposed layers must be different.'),
                level='warning')
            return

        try:
            records = {}
            geoms = {}
            for side, layer in (('base', base_layer), ('proposto', prop_layer)):
                try:
                    records[side], geoms[side] = outputs.registros_da_camada(layer)
                except ValueError as err:
                    self._push_message(
                        self.tr('Layer "{}" is not an assignment layer: {}')
                        .format(layer.name(), err), level='critical')
                    return
            try:
                lines = scenarios.comparar(records['base'], records['proposto'])
            except ValueError as err:
                self._push_message(
                    self.tr('Could not match the arcs: {}').format(err),
                    level='critical')
                return

            name_base = self.taScenBaseName.text().strip() or base_layer.name()
            name_prop = self.taScenPropName.text().strip() or prop_layer.name()
            slug_base = scenarios.slug(name_base) or 'base'
            slug_prop = scenarios.slug(name_prop) or 'proposto'
            table = self._nome_tabela(f'comparacao_{slug_base}_x_{slug_prop}')[:60]
            pair = f'{name_base} × {name_prop}'
            delta_name = self.tr('Δ volume — {}').format(pair)
            los_name = self.tr('LOS change — {}').format(pair)
            labels = scenario_layout.rotulos_traduzidos()

            crs = base_layer.crs()
            mem = outputs.comparacao_to_layer(
                lines, geoms['base'], geoms['proposto'], crs=crs,
                layer_name=table)
            written = self._write_layer_to_gpkg(mem, table)
            project = QgsProject.instance()
            if (iface is not None and isinstance(written, QgsVectorLayer)
                    and written.isValid()):
                delta_layer = written
                delta_layer.setName(delta_name)
                los_layer = QgsVectorLayer(
                    written.source(), los_name, written.providerType())
                project.addMapLayer(los_layer)
            else:
                delta_layer = outputs.comparacao_to_layer(
                    lines, geoms['base'], geoms['proposto'], crs=crs,
                    layer_name=delta_name)
                los_layer = outputs.comparacao_to_layer(
                    lines, geoms['base'], geoms['proposto'], crs=crs,
                    layer_name=los_name)
                project.addMapLayer(delta_layer)
                project.addMapLayer(los_layer)
            outputs.apply_delta_style(delta_layer, rotulos=labels)
            outputs.apply_los_change_style(los_layer, rotulos=labels)

            ind_base = scenarios.indicadores(records['base'])
            ind_prop = scenarios.indicadores(records['proposto'])
            diffs = {d['chave']: d for d in
                     scenarios.diferenca_indicadores(ind_base, ind_prop)}
            n_new = sum(1 for l in lines if l['status'] == 'so_proposto')
            n_removed = sum(1 for l in lines if l['status'] == 'so_base')

            layout_name = self.tr('Scenarios — {}').format(pair)
            scenario_info = {
                'base': {'nome': name_base, 'camada': base_layer,
                         'meta': self._scenario_meta(base_layer)},
                'proposto': {'nome': name_prop, 'camada': prop_layer,
                             'meta': self._scenario_meta(prop_layer)},
            }
            layout = None
            try:
                layout = scenario_layout.criar_layout_cenarios(
                    project, layout_name,
                    {'base': base_layer, 'proposto': prop_layer,
                     'delta': delta_layer, 'los': los_layer},
                    scenario_info, ind_base, ind_prop, lines,
                    self.taScenTopN.value())
            except RuntimeError as err:
                self._push_message(
                    self.tr('Comparison saved, but the layout was not built: {}')
                    .format(err), level='warning')
                return
            self.last_scenario_layout = layout
            if iface is not None:
                iface.openLayoutDesigner(layout)
        except Exception as err:
            self._push_message(
                self.tr('Scenario comparison failed: {}').format(err),
                level='critical')
            return

        def _fmt(chave):
            d = diffs[chave]
            return '{} ({})'.format(scenario_layout._delta(d['delta']),
                                    scenario_layout._pct(d['delta_pct']))

        self._push_message(
            self.tr('Comparison done: Δveh·h {}; Δveh·km {}; {} new and {} '
                    'removed link(s); layout "{}"').format(
                        _fmt('veic_h'), _fmt('veic_km'), n_new, n_removed,
                        layout_name),
            level='success')

    def run_calibration(self):
        """Calibrate highway assignment against traffic counts (D3, D5)."""
        if self._is_multiclass() and (
            self.taOdmeCountTable.rowCount() >= 1
            or not self.taCountField.currentField()
        ):
            return self._run_calibration_multiclass()
        assign_layer = self.taCalibAssignCombo.currentLayer()
        posts_layer = self.taCountsCombo.currentLayer()
        count_field = self.taCountField.currentField()
        id_field = self.taPostIdField.currentField() or None
        max_dist_m = self.taCalibMaxDist.value()
        fator = self.taCalibFactor.value()

        progress = self._push_progress(self.tr('Calibrating assignment…')) if iface is not None else None
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            try:
                resultados, n_invalidos = counts.casar_postos(
                    assign_layer=assign_layer,
                    posts_layer=posts_layer,
                    count_field=count_field,
                    id_field=id_field,
                    max_dist_m=max_dist_m,
                    fator=fator,
                    transform_context=QgsProject.instance().transformContext(),
                )
                if not resultados:
                    self._push_message(
                        self.tr('No valid count posts found.'), level='critical')
                    return
            except (ValueError, RuntimeError) as err:
                self._push_message(str(err), level='critical')
                return

            try:
                resumo = calibration.resumo(resultados)

                crs = assign_layer.crs() if assign_layer is not None else None
                mem_layer = outputs.calibration_to_layer(
                    resultados, crs=crs,
                    layer_name=self._nome_tabela('calibracao_geh'))
                out_layer = self._write_layer_to_gpkg(
                    mem_layer, self._nome_tabela('calibracao_geh'))
                if out_layer is not None:
                    outputs.apply_geh_style(out_layer)
            except Exception as err:
                self._push_message(
                    self.tr('Calibration failed: {}').format(err), level='critical')
                return
        finally:
            QApplication.restoreOverrideCursor()
            if iface is not None and progress is not None:
                iface.messageBar().popWidget(progress)

        self._last_calib_factor = fator
        self._update_traffic_tab_state()

        # Mensagem final e Message Log conforme D5
        k = resumo['n_sem_link']
        n_total = len(resultados)
        sem_link_str = (
            f" ({k} " + self.tr('without a link within {} m').format(f'{max_dist_m:.0f}') + ')'
            if k else ''
        )
        pct_a = resumo['pct_a'] * 100.0
        pct_ab = resumo['pct_ab'] * 100.0
        rmse_str = f"{resumo['rmse_pct']:.1f}%" if resumo['rmse_pct'] is not None else 'n/a'
        dnit_status = self.tr('met') if resumo['atende_dnit'] else self.tr('not met')
        level = 'success' if resumo['atende_dnit'] else 'warning'

        msg = self.tr(
            'Calibration: {n} posts{sem_link} — A {pct_a:.1f}% · '
            'A+B {pct_ab:.1f}% · %RMSE {rmse} — '
            'DNIT criterion (≥60% A, ≥95% A+B): {status} (factor {factor})'
        ).format(
            n=n_total,
            sem_link=sem_link_str,
            pct_a=pct_a,
            pct_ab=pct_ab,
            rmse=rmse_str,
            status=dnit_status,
            factor=f'{fator:g}',
        )
        self._push_message(msg, level=level)

        if n_invalidos:
            QgsMessageLog.logMessage(
                self.tr('{} count posts ignored (null, non-numeric or negative count)').format(n_invalidos),
                'Desire Lines', Qgis.MessageLevel.Warning)

        postos_geh = [r for r in resultados if r.get('geh') is not None]
        postos_geh.sort(key=lambda r: r['geh'], reverse=True)
        for r in postos_geh[:10]:
            QgsMessageLog.logMessage(
                self.tr('Post {}: count {}, modeled {}, GEH {:.2f}').format(
                    r['posto'], f"{r['contagem']:g}", f"{r['modelado']:g}", r['geh']),
                'Desire Lines', Qgis.MessageLevel.Info)

    def _run_calibration_multiclass(self):
        """Calibrate a multiclass assignment per row of taOdmeCountTable (D3, D4, D5, D7)."""
        count_rows = self._validate_odme_count_rows()
        if count_rows is None:
            return

        vol_by_class = self._vol_fields_by_class()
        for _field, row_classes in count_rows:
            unknown = [c for c in row_classes if c not in vol_by_class]
            if unknown:
                self._push_message(
                    self.tr('Unknown demand class(es): {}').format(', '.join(unknown)),
                    level='critical',
                )
                return

        assign_layer = self.taCalibAssignCombo.currentLayer()
        posts_layer = self.taCountsCombo.currentLayer()
        id_field = self.taPostIdField.currentField() or None
        max_dist_m = self.taCalibMaxDist.value()
        fator = self.taCalibFactor.value()
        transform_ctx = QgsProject.instance().transformContext()

        progress = (
            self._push_progress(self.tr('Calibrating assignment…'))
            if iface is not None and iface.messageBar() is not None else None
        )
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            row_data = []
            total_valid_posts = 0
            try:
                for count_field, row_classes in count_rows:
                    volume_fields = [vol_by_class[c] for c in row_classes]
                    resultados_row, n_invalidos_row = counts.casar_postos(
                        assign_layer=assign_layer,
                        posts_layer=posts_layer,
                        count_field=count_field,
                        id_field=id_field,
                        max_dist_m=max_dist_m,
                        fator=fator,
                        transform_context=transform_ctx,
                        volume_fields=volume_fields,
                    )
                    total_valid_posts += len(resultados_row)
                    row_data.append({
                        'field': count_field,
                        'classes': list(row_classes),
                        'resultados': resultados_row,
                        'n_invalidos': n_invalidos_row,
                    })
                if total_valid_posts == 0:
                    self._push_message(
                        self.tr('No valid count posts found.'), level='critical')
                    return
            except (ValueError, RuntimeError) as err:
                self._push_message(str(err), level='critical')
                return

            try:
                cobertas = odme.observacoes_cobertas([
                    (
                        row['classes'],
                        [
                            r['posto']
                            for r in row['resultados']
                            if r.get('faixa') != 'sem_link'
                        ],
                    )
                    for row in row_data
                ])
                resultados_totais = []
                for row, cobertos in zip(row_data, cobertas):
                    row['resumo'] = calibration.resumo(row['resultados'])
                    row['n_cobertas'] = sum(
                        1 for r in row['resultados']
                        if r.get('faixa') != 'sem_link' and r['posto'] in cobertos
                    )
                    for r in row['resultados']:
                        if r.get('faixa') != 'sem_link' and r['posto'] in cobertos:
                            continue
                        resultados_totais.append(r)
                resumo_total = calibration.resumo(resultados_totais)

                crs = assign_layer.crs() if assign_layer is not None else None
                used_geh_tables = set()
                for row in row_data:
                    slug_base = scenarios.slug(row['field']) or 'contagem'
                    base_table = self._nome_tabela(f'calibracao_geh_{slug_base}')
                    table_name = base_table
                    suffix_n = 2
                    while table_name in used_geh_tables:
                        table_name = f'{base_table}_{suffix_n}'
                        suffix_n += 1
                    used_geh_tables.add(table_name)
                    mem_layer = outputs.calibration_to_layer(
                        row['resultados'], crs=crs, layer_name=table_name)
                    out_layer = self._write_layer_to_gpkg(mem_layer, table_name)
                    if out_layer is not None:
                        outputs.apply_geh_style(out_layer)
            except Exception as err:
                self._push_message(
                    self.tr('Calibration failed: {}').format(err), level='critical')
                return
        finally:
            QApplication.restoreOverrideCursor()
            if (iface is not None and progress is not None
                    and iface.messageBar() is not None):
                iface.messageBar().popWidget(progress)

        self._last_calib_factor = fator
        self._update_traffic_tab_state()

        def _fmt_rmse(res):
            return f"{res['rmse_pct']:.1f}%" if res['rmse_pct'] is not None else 'n/a'

        row_summaries = []
        for row in row_data:
            res = row['resumo']
            cls_label = '+'.join(row['classes'])
            row_summaries.append(
                self.tr(
                    '{field} ({classes}): {n} post(s) · A {pct_a:.1f}% · '
                    'A+B {pct_ab:.1f}% · %RMSE {rmse}'
                ).format(
                    field=row['field'],
                    classes=cls_label,
                    n=res['n'],
                    pct_a=res['pct_a'] * 100.0,
                    pct_ab=res['pct_ab'] * 100.0,
                    rmse=_fmt_rmse(res),
                )
            )

        extra_notes = []
        n_sem_link_total = sum(row['resumo']['n_sem_link'] for row in row_data)
        if n_sem_link_total:
            extra_notes.append(
                self.tr('{} post(s) without a link within {:.0f} m').format(
                    n_sem_link_total, max_dist_m
                )
            )
        extra_str = ('; ' + '; '.join(extra_notes)) if extra_notes else ''

        dnit_status = (
            self.tr('met') if resumo_total['atende_dnit'] else self.tr('not met')
        )
        level = 'success' if resumo_total['atende_dnit'] else 'warning'

        msg = self.tr(
            'Calibration (multiclass): {n} observation(s) — {per_row} — '
            'total: A {pct_a:.1f}% · A+B {pct_ab:.1f}% · %RMSE {rmse} — '
            'DNIT criterion (≥60% A, ≥95% A+B): {status} (factor {factor}){extra}'
        ).format(
            n=resumo_total['n'],
            per_row='; '.join(row_summaries),
            pct_a=resumo_total['pct_a'] * 100.0,
            pct_ab=resumo_total['pct_ab'] * 100.0,
            rmse=_fmt_rmse(resumo_total),
            status=dnit_status,
            factor=f'{fator:g}',
            extra=extra_str,
        )
        self._push_message(msg, level=level)
        for row in row_data:
            if row['n_cobertas']:
                QgsMessageLog.logMessage(
                    self.tr(
                        '{field}: {n} post(s) excluded from total summary '
                        '(covered by finer counts)'
                    ).format(field=row['field'], n=row['n_cobertas']),
                    'Desire Lines',
                    Qgis.MessageLevel.Info,
                )

        for row in row_data:
            if row['n_invalidos']:
                QgsMessageLog.logMessage(
                    self.tr(
                        "Count field '{}': {} post(s) without a valid value (skipped)"
                    ).format(row['field'], row['n_invalidos']),
                    'Desire Lines',
                    Qgis.MessageLevel.Info,
                )

        postos_geh = [
            (row['field'], r)
            for row in row_data
            for r in row['resultados']
            if r.get('geh') is not None
        ]
        postos_geh.sort(key=lambda item: item[1]['geh'], reverse=True)
        for field_name, r in postos_geh[:10]:
            QgsMessageLog.logMessage(
                self.tr('Post {} ({}): count {}, modeled {}, GEH {:.2f}').format(
                    r['posto'],
                    field_name,
                    f"{r['contagem']:g}",
                    f"{r['modelado']:g}",
                    r['geh'],
                ),
                'Desire Lines',
                Qgis.MessageLevel.Info,
            )

    def export_calibrated_od(self):
        """Export the Assignment-tab OD matrix scaled by the last calibration factor (D5)."""
        fator = self._last_calib_factor
        matrix_layer = self.taMatrixCombo.currentLayer()
        origin_field = self.taOriginField.currentField()
        dest_field = self.taDestField.currentField()
        value_field = self.taValueField.currentField()
        if (fator is None or matrix_layer is None
                or not origin_field or not dest_field or not value_field):
            return

        path, _selected_filter = QFileDialog.getSaveFileName(
            self,
            self.tr('Export calibrated OD matrix'),
            '',
            self.tr('CSV files (*.csv)'),
        )
        if not path:
            return

        raw_rows = [
            (
                None if (feat[origin_field] is None or feat[origin_field] == NULL) else feat[origin_field],
                None if (feat[dest_field] is None or feat[dest_field] == NULL) else feat[dest_field],
                None if (feat[value_field] is None or feat[value_field] == NULL) else feat[value_field],
            )
            for feat in matrix_layer.getFeatures()
        ]
        try:
            calibrated, ignored = calibration.matriz_od_calibrada(raw_rows, fator)
            n_written = calibration.escrever_matriz_od_csv(
                path, calibrated, cabecalho=(origin_field, dest_field, value_field)
            )
        except (OSError, ValueError) as err:
            self._push_message(
                self.tr('Could not export calibrated OD matrix: {}').format(err),
                level='critical',
            )
            return

        msg = self.tr(
            'Calibrated OD matrix exported to {}: {} pair(s) (factor {})'
        ).format(path, n_written, f'{fator:g}')
        if ignored:
            msg += ' — ' + self.tr(
                '{} row(s) ignored (null or non-numeric demand)'
            ).format(ignored)
        self._push_message(msg, level='success')

    @staticmethod
    def _clone_od_field(src_layer, field_name):
        """Clone a QgsField (name and type) from ``src_layer`` (Qt5/Qt6 safe)."""
        if src_layer is not None:
            idx = src_layer.fields().indexFromName(field_name)
            if idx >= 0:
                return QgsField(src_layer.fields().at(idx))
        return outputs._create_field(field_name, 'string')

    @classmethod
    def _build_odme_matrix_layer(
        cls,
        matrix_layer,
        origin_field,
        dest_field,
        value_field,
        od_ids,
        demands,
        layer_name='matriz_od_odme',
    ):
        """Build a no-geometry memory table for the ODME-estimated OD matrix (D5).

        Origin and destination field names and types are copied from
        ``matrix_layer``; the demand field keeps ``value_field`` as ``double``.
        Only matched rows (parallel ``od_ids`` and ``demands``) are populated.
        """
        layer = QgsVectorLayer('None', layer_name, 'memory')
        provider = layer.dataProvider()
        fields = [
            cls._clone_od_field(matrix_layer, origin_field),
            cls._clone_od_field(matrix_layer, dest_field),
            outputs._create_field(value_field, 'double'),
        ]
        provider.addAttributes(fields)
        layer.updateFields()

        layer_fields = layer.fields()
        features = []
        for (orig_id, dest_id), demand in zip(od_ids, demands):
            feat = QgsFeature(layer_fields)
            feat.setAttributes([orig_id, dest_id, float(demand)])
            features.append(feat)
        if features:
            provider.addFeatures(features)
        return layer

    @staticmethod
    def _odme_post_summary(flows, postos_arcos, contagens, fator):
        """Compute GEH/%RMSE/DNIT summary on the matched ODME posts (D3, D5)."""
        rows = []
        for arcos_posto, contagem in zip(postos_arcos, contagens):
            modelado = max(0.0, sum(flows[i] for i in arcos_posto) * fator)
            g_val = calibration.geh(modelado, contagem)
            rows.append({
                'contagem': contagem,
                'modelado': modelado,
                'geh': g_val,
                'faixa': calibration.faixa_geh(g_val),
            })
        return calibration.resumo(rows)

    @staticmethod
    def _odme_obs_rows(obs_entries, volumes, fator):
        """Build ``calibration.resumo`` rows from matched multiclass observations (D6)."""
        rows = []
        for r_init, obs_idx in obs_entries:
            contagem = float(r_init['contagem'])
            modelado = max(0.0, float(volumes[obs_idx]) * float(fator))
            g_val = calibration.geh(modelado, contagem)
            rows.append({
                'contagem': contagem,
                'modelado': modelado,
                'geh': g_val,
                'faixa': calibration.faixa_geh(g_val),
            })
        return rows

    def _odme_unit_notes(self, conv, fator, include_hour=False):
        """Return D5 matrix-unit/factor notes and the unit-matrix factor=1 warning."""
        cap_daily = (
            conv.get('unidade_capacidade') == self.UNIT_DAY
            if conv is not None and conv.get('unidade_capacidade') is not None
            else self._capacity_daily()
        )
        notes = []
        if conv is not None:
            f = conv['fator_conversao']
            notes.append(
                self._conv_unit_note(conv) + ', '
                + self.tr('factor = {:g}').format(fator))
            if abs(fator - 1.0) <= 1e-9:
                if (not cap_daily and conv.get('fator_d') is None
                        and conv.get('unidade') == self.UNIT_DAY):
                    notes.append(self.tr(
                        'counts compared as peak-hour volumes (factor 1); '
                        'for daily counts use 1/K = {:g}'
                    ).format(1.0 / f))
                elif cap_daily:
                    notes.append(self.tr(
                        'counts compared as daily volumes (factor 1); '
                        'for counts in the matrix unit use 1/f = {:g}'
                    ).format(1.0 / f))
                else:
                    notes.append(self.tr(
                        'counts compared as peak-hour volumes (factor 1); '
                        'for counts in the matrix unit use 1/f = {:g}'
                    ).format(1.0 / f))
        elif cap_daily:
            notes.append(
                self._conv_unit_note(None) + ', '
                + self.tr('factor = {:g}').format(fator))
        elif include_hour:
            notes.append(self.tr(
                'matrix unit: veh/h (peak hour), factor = {:g}'
            ).format(fator))
        return notes

    def _run_odme_multiclass(self):
        """Estimate per-class OD matrices via multiclass bi-level Spiess ODME (D4, D5, D6)."""
        specs = self._validate_class_inputs()
        if specs is None:
            return
        count_rows = self._validate_odme_count_rows()
        if count_rows is None:
            return
        ok, conv = self._input_conversion()
        if not ok:
            return
        f = (conv or {}).get('fator_conversao')

        fator = self.taCalibFactor.value()
        if fator <= 0.0:
            self._push_message(
                self.tr('Model → count factor must be positive.'),
                level='critical',
            )
            return

        method = self._traffic_method()
        max_iter = self.taMaxIter.value()
        gap_tol = self.taGapTol.value()
        posts_layer = self.taCountsCombo.currentLayer()
        post_id_field = self.taPostIdField.currentField() or None
        max_dist_m = self.taCalibMaxDist.value()
        max_outer = self.taOdmeOuterIter.value()
        max_inner = self.taOdmeInnerIter.value()

        prog = self._iniciar_progresso(self.tr('ODME'))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            # 1. Build network (capacity in PCE/h) and read per-class OD pairs + ids
            prepared = self._prepare_assignment(with_ids=True, class_specs=specs)
            if prepared is None:
                return
            g, arcs, _zone_node, classes_input, unmatched, ids_by_field = prepared

            # 2. Convert the input demand to peak-hour directional with the
            # total factor f = K·D (D4, D5)
            classes_work = (
                multiclass.aplicar_fator_k(classes_input, f)
                if f is not None else classes_input
            )

            # 3. Initial multiclass assignment + in-memory layer (not written to GPKG)
            assign_kwargs = {'max_iter': max_iter, 'gap_tol': gap_tol}
            prog.etapa(self.tr('ODME · initial assignment'))
            flows_ucp_before, _history_init, stats_init = multiclass.assign_multiclasse(
                g,
                arcs=arcs,
                classes=classes_work,
                method=method,
                progress=prog,
                **assign_kwargs,
            )
            fluxos_classe_before = stats_init['fluxos_classe']
            mem_init_layer = outputs.flows_to_layer(
                arcs, flows_ucp_before, stats=stats_init, crs=self.traffic_crs
            )

            # 4. Match count posts per row in taOdmeCountTable (D4)
            arc_idx_by_id = {str(arc.arc_id): i for i, arc in enumerate(arcs)}
            observacoes = []
            observacoes_diag = []
            row_data = []
            total_valid_posts = 0
            transform_ctx = QgsProject.instance().transformContext()

            # Pass 1: match posts of every row, keeping the candidates
            for count_field, row_classes in count_rows:
                try:
                    resultados_row, n_invalidos_row = counts.casar_postos(
                        assign_layer=mem_init_layer,
                        posts_layer=posts_layer,
                        count_field=count_field,
                        id_field=post_id_field,
                        max_dist_m=max_dist_m,
                        fator=1.0,
                        transform_context=transform_ctx,
                    )
                except (ValueError, RuntimeError) as err:
                    self._push_message(str(err), level='critical')
                    return

                total_valid_posts += len(resultados_row)
                candidatos = []
                n_sem_link = 0
                for r in resultados_row:
                    if r.get('faixa') == 'sem_link':
                        n_sem_link += 1
                        candidatos.append((r, None))
                        continue
                    indices = {
                        arc_idx_by_id[aid]
                        for aid in (r.get('arc_ids') or [])
                        if aid in arc_idx_by_id
                    }
                    if not indices:
                        n_sem_link += 1
                        candidatos.append((r, None))
                        continue
                    candidatos.append((r, indices))

                row_data.append({
                    'field': count_field,
                    'classes': list(row_classes),
                    'candidatos': candidatos,
                    'n_invalidos': n_invalidos_row,
                    'n_sem_link': n_sem_link,
                })

            # Pass 2: a row's observation at a post is left out of the fit when
            # finer rows cover all of its classes at that same post
            cobertas = odme.observacoes_cobertas([
                (
                    row['classes'],
                    [r['posto'] for r, idx in row['candidatos'] if idx is not None],
                )
                for row in row_data
            ])

            # Pass 3: fit observations first, then diagnostic-only ones, so the
            # indices into observacoes stay valid in the combined list
            pendentes_diag = []
            for row, cobertos in zip(row_data, cobertas):
                obs_entries = []
                post_obs_map = []
                n_cobertas = 0
                for r, indices in row['candidatos']:
                    if indices is None:
                        post_obs_map.append((r, None))
                        continue
                    contagem = float(r['contagem'])
                    alvo = (indices, list(row['classes']), contagem / fator)
                    if r['posto'] in cobertos:
                        n_cobertas += 1
                        pendentes_diag.append((row, len(post_obs_map), alvo))
                        post_obs_map.append((r, None))
                        continue
                    obs_idx = len(observacoes)
                    observacoes.append(alvo)
                    obs_entries.append((r, obs_idx))
                    post_obs_map.append((r, obs_idx))
                row['obs_entries'] = obs_entries
                row['post_obs_map'] = post_obs_map
                row['n_cobertas'] = n_cobertas
                row['diag_entries'] = []
            for row, pos, alvo in pendentes_diag:
                observacoes_diag.append(alvo)
                diag_idx = len(observacoes) + len(observacoes_diag) - 1
                r = row['post_obs_map'][pos][0]
                row['post_obs_map'][pos] = (r, diag_idx)
                row['diag_entries'].append((r, diag_idx))
            observacoes_all = observacoes + observacoes_diag

            if total_valid_posts == 0:
                self._push_message(
                    self.tr('No valid count posts found.'), level='critical'
                )
                return
            if not observacoes:
                self._push_message(
                    self.tr(
                        'No count post matched the highway network within {:.0f} m.'
                    ).format(max_dist_m),
                    level='critical',
                )
                return

            # 5. Run multiclass bi-level Spiess ODME
            prog.etapa(self.tr('ODME'))
            classes_est, flows_ucp_after, hist_odme, stats_final = (
                odme.estimar_matriz_multiclasse(
                    g,
                    arcs,
                    classes_work,
                    observacoes,
                    method=method,
                    max_outer=max_outer,
                    max_inner=max_inner,
                    assign_kwargs=assign_kwargs,
                    progress=prog,
                )
            )
            fluxos_classe_after = stats_final['fluxos_classe']
            stats_final = self._annotate_stats(stats_final, specs, conv)

            # 6. Publish final multiclass assigned layer as alocacao_odme
            assigned_layer = self._publish_traffic_layer(
                arcs,
                flows_ucp_after,
                stats_final,
                self.traffic_crs,
                layer_name=self._nome_tabela('alocacao_odme'),
            )
            if assigned_layer is not None:
                self.taCalibAssignCombo.setLayer(assigned_layer)

            # 7. Write estimated per-class OD matrix matriz_od_odme_classes
            #    back in the input unit: estimated / f (D4, D5, D6)
            class_names = [c.nome for c in classes_est]
            por_par = {}
            for classe in classes_est:
                nome = classe.nome
                pares_ids = ids_by_field.get(nome, [])
                for (o_id, d_id), (_o_node, _d_node, dem) in zip(
                    pares_ids, classe.od_pairs
                ):
                    val = (float(dem) / f) if f is not None else float(dem)
                    chave = (o_id, d_id)
                    if chave not in por_par:
                        por_par[chave] = {}
                    por_par[chave][nome] = por_par[chave].get(nome, 0.0) + val
            linhas = [(o_id, d_id, vals) for (o_id, d_id), vals in por_par.items()]
            od_mem_layer = self._build_class_matrix_layer(
                linhas, class_names,
                layer_name=self._nome_tabela('matriz_od_odme_classes')
            )
            self._write_layer_to_gpkg(
                od_mem_layer, self._nome_tabela('matriz_od_odme_classes'))

            # 8. Publish one post-ODME GEH layer per count row (D6)
            vols_before = odme.volumes_observacoes(
                fluxos_classe_before, observacoes_all
            )
            vols_after = odme.volumes_observacoes(
                fluxos_classe_after, observacoes_all
            )
            used_geh_tables = set()
            for row in row_data:
                resultados_after = []
                for r_init, obs_idx in row['post_obs_map']:
                    contagem = float(r_init['contagem'])
                    if obs_idx is None:
                        modelado = 0.0
                        dif = float(modelado - contagem)
                        dif_pct = (
                            None if contagem == 0.0
                            else float(100.0 * (modelado - contagem) / contagem)
                        )
                        resultados_after.append({
                            'posto': r_init['posto'],
                            'contagem': contagem,
                            'modelado': modelado,
                            'fator': float(fator),
                            'dif': dif,
                            'dif_pct': dif_pct,
                            'geh': None,
                            'faixa': 'sem_link',
                            'link_id': None,
                            'dist_m': None,
                            'geometry': r_init.get('geometry'),
                        })
                    else:
                        modelado = max(0.0, float(vols_after[obs_idx]) * float(fator))
                        dif = float(modelado - contagem)
                        dif_pct = (
                            None if contagem == 0.0
                            else float(100.0 * (modelado - contagem) / contagem)
                        )
                        geh_val = float(calibration.geh(modelado, contagem))
                        faixa = calibration.faixa_geh(geh_val)
                        resultados_after.append({
                            'posto': r_init['posto'],
                            'contagem': contagem,
                            'modelado': modelado,
                            'fator': float(fator),
                            'dif': dif,
                            'dif_pct': dif_pct,
                            'geh': geh_val,
                            'faixa': faixa,
                            'link_id': r_init.get('link_id'),
                            'dist_m': r_init.get('dist_m'),
                            'geometry': r_init.get('geometry'),
                        })
                slug_base = scenarios.slug(row['field']) or 'contagem'
                base_table = self._nome_tabela(f'calibracao_geh_odme_{slug_base}')
                table_name = base_table
                suffix_n = 2
                while table_name in used_geh_tables:
                    table_name = f'{base_table}_{suffix_n}'
                    suffix_n += 1
                used_geh_tables.add(table_name)
                geh_mem = outputs.calibration_to_layer(
                    resultados_after, crs=self.traffic_crs, layer_name=table_name
                )
                geh_out = self._write_layer_to_gpkg(geh_mem, table_name)
                if geh_out is not None:
                    outputs.apply_geh_style(geh_out)
        except progresso.Cancelado:
            self._push_message(
                self.tr('Cancelled by the user.'), level='info'
            )
            return
        except Exception as err:
            self._push_message(
                self.tr('ODME failed: {}').format(err), level='critical'
            )
            return
        finally:
            aon_csgraph.encerrar_trabalhadores()
            QApplication.restoreOverrideCursor()
            if (iface is not None and prog.widget is not None
                    and iface.messageBar() is not None):
                iface.messageBar().popWidget(prog.widget)

        # 9. Final report: per count row + total before -> after, trips, D5 notes (D6)
        def _fmt_rmse(res):
            return f"{res['rmse_pct']:.1f}%" if res['rmse_pct'] is not None else 'n/a'

        all_obs_entries = []
        row_summaries = []
        for row in row_data:
            entries = row['obs_entries'] + row['diag_entries']
            all_obs_entries.extend(row['obs_entries'])
            res_b = calibration.resumo(self._odme_obs_rows(entries, vols_before, fator))
            res_a = calibration.resumo(self._odme_obs_rows(entries, vols_after, fator))
            cls_label = '+'.join(row['classes'])
            row_summaries.append(
                self.tr(
                    '{field} ({classes}): %RMSE {rmse_b} → {rmse_a} · '
                    'A {a_b:.1f}% → {a_a:.1f}%'
                ).format(
                    field=row['field'],
                    classes=cls_label,
                    rmse_b=_fmt_rmse(res_b),
                    rmse_a=_fmt_rmse(res_a),
                    a_b=res_b['pct_a'] * 100.0,
                    a_a=res_a['pct_a'] * 100.0,
                )
            )

        resumo_total_b = calibration.resumo(
            self._odme_obs_rows(all_obs_entries, vols_before, fator)
        )
        resumo_total_a = calibration.resumo(
            self._odme_obs_rows(all_obs_entries, vols_after, fator)
        )
        dnit_status = (
            self.tr('met') if resumo_total_a['atende_dnit'] else self.tr('not met')
        )
        level = 'success' if resumo_total_a['atende_dnit'] else 'warning'

        trips_parts = []
        for cls_in, cls_est in zip(classes_input, classes_est):
            t_b = sum(dem for _o, _d, dem in cls_in.od_pairs)
            t_a_raw = sum(dem for _o, _d, dem in cls_est.od_pairs)
            t_a = (t_a_raw / f) if f is not None else t_a_raw
            delta = (
                f" ({(t_a - t_b) / t_b * 100.0:+.1f}%)"
                if t_b > 0.0 else ''
            )
            trips_parts.append(f'{cls_in.nome}: {t_b:.1f} → {t_a:.1f}{delta}')

        extra_notes = self._odme_unit_notes(conv, fator, include_hour=True)
        n_sem_link_total = sum(row['n_sem_link'] for row in row_data)
        if n_sem_link_total:
            extra_notes.append(
                self.tr('{} post(s) without a link within {:.0f} m').format(
                    n_sem_link_total, max_dist_m
                )
            )
        for row in row_data:
            if row['n_cobertas']:
                extra_notes.append(
                    self.tr(
                        '{field}: {n} post(s) left out of the fit '
                        '(covered by finer counts)'
                    ).format(field=row['field'], n=row['n_cobertas'])
                )
        if unmatched:
            extra_notes.append(
                self.tr(
                    '{} matrix rows ignored (unknown ids or invalid demand)'
                ).format(unmatched)
            )
        extra_str = ('; ' + '; '.join(extra_notes)) if extra_notes else ''

        msg = self.tr(
            'ODME ({method}, multiclass): {n_obs} observation(s) in {n_outer} '
            'outer iteration(s) — {per_row} — '
            'total: %RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · '
            'A+B {ab_b:.1f}% → {ab_a:.1f}% — '
            'trips: {trips} — DNIT criterion: {status}{extra}'
        ).format(
            method=method.upper(),
            n_obs=len(observacoes),
            n_outer=len(hist_odme),
            per_row='; '.join(row_summaries),
            rmse_b=_fmt_rmse(resumo_total_b),
            rmse_a=_fmt_rmse(resumo_total_a),
            a_b=resumo_total_b['pct_a'] * 100.0,
            a_a=resumo_total_a['pct_a'] * 100.0,
            ab_b=resumo_total_b['pct_ab'] * 100.0,
            ab_a=resumo_total_a['pct_ab'] * 100.0,
            trips=', '.join(trips_parts),
            status=dnit_status,
            extra=extra_str,
        )
        self._push_message(msg, level=level)

        for row in row_data:
            if row['n_invalidos']:
                QgsMessageLog.logMessage(
                    self.tr(
                        "Count field '{}': {} post(s) without a valid value (skipped)"
                    ).format(row['field'], row['n_invalidos']),
                    'Desire Lines',
                    Qgis.MessageLevel.Info,
                )

    def run_odme(self):
        """Estimate the OD matrix from traffic counts via bi-level Spiess ODME (D3, D4, D5, D6)."""
        self._avisa_motor_aon()
        if self._traffic_method() == 'sue':
            self._push_message(
                self.tr(
                    'ODME does not support SUE (logit, Dial): choose AoN, '
                    'MSA, FW, CFW or BFW on the Assignment tab.'
                ),
                level='warning',
            )
            return
        if self._n_conectores() > 1:
            self._push_message(
                self.tr(
                    'ODME does not support multiple connectors per zone: set '
                    '"Connectors per zone" back to 1 on the Assignment tab.'
                ),
                level='warning',
            )
            return
        if self._is_multiclass():
            return self._run_odme_multiclass()
        ok, conv = self._input_conversion()
        if not ok:
            return
        f = (conv or {}).get('fator_conversao')
        method = self._traffic_method()
        max_iter = self.taMaxIter.value()
        gap_tol = self.taGapTol.value()
        matrix_layer = self.taMatrixCombo.currentLayer()
        origin_field = self.taOriginField.currentField()
        dest_field = self.taDestField.currentField()
        value_field = self.taValueField.currentField()

        posts_layer = self.taCountsCombo.currentLayer()
        count_field = self.taCountField.currentField()
        post_id_field = self.taPostIdField.currentField() or None
        max_dist_m = self.taCalibMaxDist.value()
        fator = self.taCalibFactor.value()
        max_outer = self.taOdmeOuterIter.value()
        max_inner = self.taOdmeInnerIter.value()

        if fator <= 0.0:
            self._push_message(
                self.tr('Model → count factor must be positive.'),
                level='critical',
            )
            return

        prog = self._iniciar_progresso(self.tr('ODME'))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            # 1. Build network and read OD pairs + original zone ids
            prepared = self._prepare_assignment(with_ids=True)
            if prepared is None:
                return
            g, arcs, _zone_node, od_pairs, unmatched, od_ids = prepared
            # Convert the input demand to peak-hour directional with the
            # total factor f = K·D (D4, D5)
            od_pairs_work = (
                multiclass.aplicar_fator_k(
                    [multiclass.Classe('demanda', od_pairs, 1.0, False)], f
                )[0].od_pairs
                if f is not None else od_pairs
            )

            # 2. Initial assignment + in-memory layer (not written to GPKG)
            assign_kwargs = {'max_iter': max_iter, 'gap_tol': gap_tol}
            prog.etapa(self.tr('ODME · initial assignment'))
            flows_before, _history_init, stats_init = assignment.assign(
                g, arcs, od_pairs_work, method=method, progress=prog, **assign_kwargs
            )
            mem_init_layer = outputs.flows_to_layer(
                arcs, flows_before, stats=stats_init, crs=self.traffic_crs
            )

            # 3. Match count posts on the initial layer with fator=1 to get arc_ids
            try:
                resultados_init, n_invalidos = counts.casar_postos(
                    assign_layer=mem_init_layer,
                    posts_layer=posts_layer,
                    count_field=count_field,
                    id_field=post_id_field,
                    max_dist_m=max_dist_m,
                    fator=1.0,
                    transform_context=QgsProject.instance().transformContext(),
                )
            except (ValueError, RuntimeError) as err:
                self._push_message(str(err), level='critical')
                return

            if not resultados_init:
                self._push_message(
                    self.tr('No valid count posts found.'), level='critical'
                )
                return

            # 4. Build postos_arcos and targets in model units (D3, D4)
            arc_idx_by_id = {str(arc.arc_id): i for i, arc in enumerate(arcs)}
            postos_arcos = []
            alvos = []
            contagens_usadas = []
            for r in resultados_init:
                if r.get('faixa') == 'sem_link':
                    continue
                indices = {
                    arc_idx_by_id[aid]
                    for aid in (r.get('arc_ids') or [])
                    if aid in arc_idx_by_id
                }
                if not indices:
                    continue
                contagem = float(r['contagem'])
                postos_arcos.append(indices)
                alvos.append(contagem / fator)
                contagens_usadas.append(contagem)

            if not postos_arcos:
                self._push_message(
                    self.tr(
                        'No count post matched the highway network within {:.0f} m.'
                    ).format(max_dist_m),
                    level='critical',
                )
                return

            # 5. Run bi-level Spiess ODME
            prog.etapa(self.tr('ODME'))
            od_est, flows_after, hist_odme, stats_final = odme.estimar_matriz(
                g,
                arcs,
                od_pairs_work,
                postos_arcos,
                alvos,
                method=method,
                max_outer=max_outer,
                max_inner=max_inner,
                assign_kwargs=assign_kwargs,
                progress=prog,
            )

            # 6. Publish final assigned layer as alocacao_odme and point combo to it
            assigned_layer = self._publish_traffic_layer(
                arcs,
                flows_after,
                stats_final,
                self.traffic_crs,
                layer_name=self._nome_tabela('alocacao_odme'),
            )
            if assigned_layer is not None:
                self.taCalibAssignCombo.setLayer(assigned_layer)

            # 7. Write estimated OD matrix table matriz_od_odme to GPKG,
            #    back in the input unit: estimated / f (D4, D5)
            od_demands = (
                [dem / f for _o, _d, dem in od_est]
                if f is not None
                else [dem for _o, _d, dem in od_est]
            )
            od_mem_layer = self._build_odme_matrix_layer(
                matrix_layer,
                origin_field,
                dest_field,
                value_field,
                od_ids,
                od_demands,
                layer_name=self._nome_tabela('matriz_od_odme'),
            )
            self._write_layer_to_gpkg(
                od_mem_layer, self._nome_tabela('matriz_od_odme'))
        except progresso.Cancelado:
            self._push_message(
                self.tr('Cancelled by the user.'), level='info'
            )
            return
        except Exception as err:
            self._push_message(
                self.tr('ODME failed: {}').format(err), level='critical'
            )
            return
        finally:
            aon_csgraph.encerrar_trabalhadores()
            QApplication.restoreOverrideCursor()
            if (iface is not None and prog.widget is not None
                    and iface.messageBar() is not None):
                iface.messageBar().popWidget(prog.widget)

        # 8. Final report: before -> after GEH/%RMSE/DNIT and trip totals
        resumo_before = self._odme_post_summary(
            flows_before, postos_arcos, contagens_usadas, fator
        )
        resumo_after = self._odme_post_summary(
            flows_after, postos_arcos, contagens_usadas, fator
        )
        n_used = len(postos_arcos)
        n_excluded = (len(resultados_init) - n_used) + n_invalidos
        n_outer = len(hist_odme)

        rmse_before_str = (
            f"{resumo_before['rmse_pct']:.1f}%"
            if resumo_before['rmse_pct'] is not None else 'n/a'
        )
        rmse_after_str = (
            f"{resumo_after['rmse_pct']:.1f}%"
            if resumo_after['rmse_pct'] is not None else 'n/a'
        )
        a_before = resumo_before['pct_a'] * 100.0
        a_after = resumo_after['pct_a'] * 100.0
        ab_before = resumo_before['pct_ab'] * 100.0
        ab_after = resumo_after['pct_ab'] * 100.0
        trips_before = sum(dem for _o, _d, dem in od_pairs)
        trips_after = sum(od_demands)
        trips_delta_str = (
            f" ({(trips_after - trips_before) / trips_before * 100.0:+.1f}%)"
            if trips_before > 0.0 else ''
        )
        excluded_str = (
            self.tr(' ({} excluded)').format(n_excluded)
            if n_excluded else ''
        )
        unmatched_str = (
            '; ' + self.tr(
                '{} matrix rows ignored (unknown ids or invalid demand)'
            ).format(unmatched)
            if unmatched else ''
        )
        unit_notes = self._odme_unit_notes(conv, fator, include_hour=False)
        unit_str = ('; ' + '; '.join(unit_notes)) if unit_notes else ''
        dnit_status = (
            self.tr('met') if resumo_after['atende_dnit'] else self.tr('not met')
        )
        level = 'success' if resumo_after['atende_dnit'] else 'warning'

        msg = self.tr(
            'ODME ({method}): {n_used} post(s){excluded} in {n_outer} outer iteration(s) — '
            '%RMSE {rmse_b} → {rmse_a} · A {a_b:.1f}% → {a_a:.1f}% · '
            'A+B {ab_b:.1f}% → {ab_a:.1f}% · '
            'trips {t_b:.1f} → {t_a:.1f}{t_delta} — '
            'DNIT criterion: {status}{unmatched}{unit}'
        ).format(
            method=method.upper(),
            n_used=n_used,
            excluded=excluded_str,
            n_outer=n_outer,
            rmse_b=rmse_before_str,
            rmse_a=rmse_after_str,
            a_b=a_before,
            a_a=a_after,
            ab_b=ab_before,
            ab_a=ab_after,
            t_b=trips_before,
            t_a=trips_after,
            t_delta=trips_delta_str,
            status=dnit_status,
            unmatched=unmatched_str,
            unit=unit_str,
        )
        self._push_message(msg, level=level)

        if n_invalidos:
            QgsMessageLog.logMessage(
                self.tr(
                    '{} count posts ignored (null, non-numeric or negative count)'
                ).format(n_invalidos),
                'Desire Lines',
                Qgis.MessageLevel.Warning,
            )


class HighwayPanel(TrafficAssignmentPanel):
    """Macro-simulation (Highway): official SNV/DER network, no urban-only inputs."""

    ESCOPO = 'rodoviario'

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(QCoreApplication.translate(
            'DesireLinesTrafficPanel', 'Desire Lines — Macro-simulation (Highway)'))


class UrbanPanel(TrafficAssignmentPanel):
    """Macro-simulation (Urban): OSM network, intersections, turns, class table, GMNS."""

    ESCOPO = 'urbano'

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(QCoreApplication.translate(
            'TrafficAssignmentPanel', 'Desire Lines — Macro-simulation (Urban)'))
