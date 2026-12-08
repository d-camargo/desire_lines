# Desire Lines Architecture

This document describes the internal structure of the **Desire Lines** plugin, the QGIS dependency boundary, how to run the test suite, the packaging process and the condensed record of the architecture decisions (**D1–D16**) of the road traffic assignment module.

---

## 1. Module Map

All of the plugin's source code lives inside the `desire_lines/` folder:

```text
desire_lines/
├── __init__.py                # QGIS plugin entry point (classFactory)
├── desirelines.py             # Main class: initGui(), run(), unload()
├── desirelines_dialog.py      # UI logic of the main dialog (tabs 1 to 3)
├── desirelines_dialog_base.ui # Qt Designer interface (layout of the dialog's 3 tabs)
├── traffic_panel.py           # UI logic of the dockable panel (Macro-simulation (Highway))
├── traffic_panel_base.ui      # Qt Designer interface (dockable panel layout)
├── ui_common.py               # Common UI mixin (PluginUiMixin) shared by dialog and panel
├── aon.py                     # AoN core on a synthetic Delaunay network (no GUI)
├── metadata.txt               # Official metadata read by QGIS and plugins.qgis.org
├── icon.png                   # Plugin icon in QGIS
├── i18n/                      # Translations (DesireLines_pt.qm)
└── traffic/                   # Traffic assignment subpackage on the real highway/urban road network
    ├── __init__.py
    ├── hcm.py                 # HCM capacity procedures (ch. 12 and 15)
    ├── graph.py               # Directed graph in pure Python (heapq + Dijkstra)
    ├── network.py             # Road network construction and centroid connectors
    ├── params.py              # HCM/urban parameter handling and provenance (src_*)
    ├── vdf.py                 # Per-arc delay functions (BPR, conical, Akçelik) and derivatives
    ├── assignment.py          # Assignment engines (AoN, MSA, FW, CFW and BFW)
    ├── sue.py                 # Stochastic user equilibrium via Dial logit loading (SUE + MSA)
    ├── movimentos.py          # Selective intersection expansion (turn prohibitions, penalties and Akçelik approaches)
    ├── restricoes_osm.py      # Pure-Python OSM type=restriction parser and geometric matcher
    ├── gisbr_bridge.py        # GISBR plugin integration and runtime check
    ├── malha_gisbr.py         # GISBR network download, clipping and geometric merge
    ├── malha_osm.py           # Urban OSM network download (Overpass via GISBR modules) and layer in a metric CRS
    ├── osm_urbano.py          # OSM tags → attributes and complex-intersection consolidation (pure Python)
    ├── contracao.py           # Exact degree-2 node contraction and flow expansion (pure Python)
    ├── gmns.py                # GMNS import and export (node/link/movement.csv; pure Python)
    ├── merge.py               # Dangling end stitching, cleaning and schema unification (pure Python)
    └── outputs.py             # Output layers (capacidade_hcm/alocacao_*/_movimentos) and v/c styles
```

### Component Details

- **`desirelines.py`**: Manages the plugin lifecycle in the QGIS toolbar and menus. Instantiates the `DesireLinesDialog` dialog and controls the display of the two macro-simulation dockable panels (`HighwayPanel` and `UrbanPanel`, see [The two macro-simulation panels](#the-two-macro-simulation-panels)).
- **`desirelines_dialog.py`**: Orchestrates the graphical interface of the main dialog (OD Matrix, Desire Lines and AoN Delaunay tabs).
- **`traffic_panel.py`**: Orchestrates the interface of the *Macro-simulation (Highway)* and *Macro-simulation (Urban)* dockable panels (common base `TrafficAssignmentPanel` and the `HighwayPanel` and `UrbanPanel` subclasses), connecting the panel controls to the calculation engines in `traffic/`.
- **`traffic_panel_base.ui`**: Qt Designer layout of the dockable panel (dock widget) with its two inner tabs: *Assignment* and *HCM Parameters*.
- **`ui_common.py`**: Provides the `PluginUiMixin` mixin class with shared interface helper methods (messages, progress bar and GeoPackage writing).
- **`aon.py`**: GUI-independent module for Tab 3 (AoN Delaunay).
- **`traffic/`**: Subpackage dedicated to capacity calculation (highway HCM and urban functional class) and real road network assignment (`traffic/` remains widget-free, decoupling the calculation engine from the UI).
- **`traffic/vdf.py`**: Pure-Python per-arc volume-delay functions (BPR, Spiess conical and Akçelik) and their analytical derivatives `dt/dv`, shared uniformly across iterative methods, multiclass, ODME, skims and output layers.
- **`traffic/sue.py`**: Dial's (1971) logit stochastic loading using Dijkstra closing order with log-sum-exp accumulation, and Stochastic User Equilibrium (SUE) closed by MSA.
- **`traffic/movimentos.py`**: Selective node expansion for intersections with explicit controls or turn rules (`de_link` → `para_link`), angular movement classification, fixed turn penalties, and optional flow-dependent Akçelik approach delay on virtual arcs (`scope='movimento'`).
- **`traffic/restricoes_osm.py`**: Pure-Python reader for OSM `type=restriction` relations from OSM XML (`.osm`/`.xml`) or Overpass JSON (`.json`) files and geometric matching (`via` node + `from`/`to` tangents) into prohibition rules compatible with `movimentos.expandir`.
- **`traffic/osm_urbano.py`**: Converts GISBR topological arcs and Overpass payload tags into features accepted by `build_network` (`lanes` per direction, `maxspeed` in km/h, `oneway`/`junction`) and consolidates complex intersections into a single node (`consolidar_intersecoes`).
- **`traffic/contracao.py`**: Merges chains of degree-2 nodes into contracted arcs (`contrair`) and returns the flows per original arc (`expandir_fluxos`).
- **`traffic/gmns.py`**: Reads (`ler_gmns`) and writes (`escrever_gmns`) GMNS networks using the standard-library `csv` module.
- **`traffic/merge.py`**: Pure Python module for line cleaning (discarding planned segments and duplicates), ordered attribute schema unification and topological stitching of dangling ends (`costura_extremidades`).
- **`traffic/malha_gisbr.py`**: Orchestrates downloading via GISBR, metric CRS reprojection, territorial clipping, geometric overlap subtraction (`subtrai_sobreposicao`) and writing the unified network.

---

### The two macro-simulation panels

Macro-simulation has two dockable panels, **without duplicating code** (#31):

- **Common base `TrafficAssignmentPanel`** (`traffic_panel.py`): loads the same `traffic_panel_base.ui` and holds all the interface code. The plugin does not instantiate it. The class attribute `ESCOPO` (`'rodoviario'` or `'urbano'`) decides what exists, what is read and how tables are named.
- **`HighwayPanel`** (`ESCOPO = 'rodoviario'`, *Macro-simulation (Highway)*) and **`UrbanPanel`** (`ESCOPO = 'urbano'`, *Macro-simulation (Urban)*): they only define the scope and the window title.
- **Translation context**: the base `tr()` always uses the context `'TrafficAssignmentPanel'`, the same name as the class where `pylupdate` extracts the `self.tr(...)` calls; without it the subclasses would look up the `'HighwayPanel'`/`'UrbanPanel'` contexts, which the `.ts` does not have.
- **Urban-exclusive controls** (`URBAN_ONLY_WIDGETS`): network type, class table, connectors per zone, classes forbidden for connector, intersection control, turns, OSM restrictions, Akçelik approach delay, contraction, GMNS import and export. In the highway panel they are hidden (`_apply_escopo`); in the urban panel the network type is also hidden and fixed to `osm`, and the official SNV/DER sources (`HIGHWAY_ONLY_WIDGETS`) do not appear.
- **Urban-exclusive parameters** (`URBAN_PARAM_KEYS`: `classe_funcional`, `funcao_atraso`, `conica_alpha`, `akcelik_j`, `akcelik_t`): in the highway panel those rows are not created, so they never enter overrides, defaults or the field map.
- **Read gate by scope, not by visibility**: the helper `_urbano()` gates every urban-exclusive read, which returns a neutral value in the highway panel (network type `oficial`, 1 connector per zone, no forbidden class, no intersection, turn, OSM restriction or Akçelik delay, no contraction and no GMNS export). A value left in a hidden widget never reaches the network.
- **`urb_` prefix**: `_nome_tabela(base)` returns `base` in the highway panel and `urb_` + `base` in the urban one, and is idempotent (derived names such as `_resumo`, `_movimentos`, `_skim` and `_sl` inherit the prefix of the base table).
- **Unchanged engine**: `traffic/` did not change. A test (`test/test_urban_panel.py`) requires `UrbanPanel` to reproduce, within 1e-6, the per-arc flows in `test/data/referencia_painel_urbano.json`, generated by `scripts/gera_referencia_painel_urbano.py` with the pre-split panel.
- **Plugin** (`desirelines.py`): two actions (menu and toolbar button), `traffic_panel` and `urban_panel`, the same `_toggle_panel(attr, cls)` for both, and `unload` removes both panels.

Usage guides: [Highway](guias/alocacao-rodovias.en.md) and [Urban](guias/alocacao-urbana.en.md).

## 2. Boundary Between Pure Logic and PyQGIS

The plugin code is split into two categories according to its dependence on the QGIS API (`qgis.core` and `qgis.PyQt`):

### 2.1 Pure Python Modules (no QGIS dependency)
These modules import no QGIS component and can be run/tested in any Python 3 environment:

- **`traffic/hcm.py`**: Calculations of the HCM capacity equations (two-lane, multilane and freeway capacities).
- **`traffic/graph.py`**: Implementation of the custom directed graph using native Python structures (`heapq`, `dict`).
- **`traffic/network.py`**: Builder of the road graph and calculation of the connectors between centroids and network nodes.
- **`traffic/params.py`**: Parsing rules for HCM/urban parameters (including `classe_funcional` and VDF parameters) and provenance assignment (`src_*`).
- **`traffic/vdf.py`**: Per-arc volume-delay functions (BPR, conical and Akçelik) and their derivatives `dt/dv`.
- **`traffic/assignment.py`**: Deterministic traffic assignment algorithms: AoN, MSA, Frank-Wolfe (FW), CFW and BFW.
- **`traffic/sue.py`**: Dial stochastic logit loading (by Dijkstra closing order) and SUE equilibrium via MSA.
- **`traffic/movimentos.py`**: Selective intersection expansion with turn prohibitions, movement penalties, and optional Akçelik approach delay on virtual arcs (`scope='movimento'`).
- **`traffic/restricoes_osm.py`**: Parsing of OSM `type=restriction` relations (XML and Overpass JSON) and geometric matching to network arcs.
- **`traffic/merge.py`**: Cleaning invalid geometries and planned segments, exact duplicate elimination, schema unification and topological stitching of dangling ends (node-to-node snapping and orthogonal projection T-splits).

### 2.2 Modules with a PyQGIS Dependency
These modules use QGIS classes (`QgsVectorLayer`, `QgsFeature`, `QgsGraphAnalyzer`, etc.) and require an initialised QGIS environment:

- **`aon.py`**: Uses native QGIS processing (`native:delaunaytriangulation`, `native:polygonstolines`, etc.) and `QgsGraphAnalyzer` for the synthetic network.
- **`traffic/outputs.py`**: Builds the output vector layers and applies the `vc`-graduated symbology.
- **`traffic/gisbr_bridge.py`**: Makes calls via `processing.run('gisbr:...')` or imports internal GISBR modules.
- **`traffic/malha_osm.py`**: Orchestrates the Overpass download through the GISBR modules (`gisbr.core.connectors.osm` and `gisbr.core.osm_topologia`), payload caching, metric reprojection and the `malha_osm_*` layer.
- **`traffic/malha_gisbr.py`**: Orchestrates calls to GISBR connectors, spatial indexing (`QgsSpatialIndex`), metric reprojection and overlap trimming with `QgsGeometry`.
- **`desirelines_dialog.py` / `traffic_panel.py` / `ui_common.py` / `desirelines.py`**: Interact directly with the Qt widgets and the user interface.

---

## 3. How to Run the Test Suite

The repository's test suite lives in `test/` and is run via `pytest`.

### Recommended Execution

From the repository root, run:

```bash
QT_QPA_PLATFORM=offscreen python3 -m pytest test -q
```

### Why is the `QT_QPA_PLATFORM=offscreen` variable mandatory?

Tests that import QGIS or PyQt components need to initialise a `QApplication` instance (defined in `test/utilities.py:get_qgis_app()`). In environments without an active X/Wayland server (such as CI environments, VPS servers or SSH terminals):

- Without `QT_QPA_PLATFORM=offscreen`, Qt tries to open a graphical display, fails and immediately terminates the Python process with a **core dump** / **segmentation fault**.
- With `QT_QPA_PLATFORM=offscreen`, Qt's in-memory rendering plugin is enabled, allowing the suite to run completely without a graphical interface.

> **Note**: The `make test` command runs only a quick Python syntax check (`ast.parse`) and does not replace the full `pytest` suite.

---

## 4. Packaging and Deploy

Packaging the plugin for publication is automated by `qgis-plugin-ci`.

### Build Flow

1. **Configuration**: Defined in the `.qgis-plugin-ci` file at the project root:
   ```yaml
   plugin_path: desire_lines
   github_organization_slug: d-camargo
   project_slug: desire_lines
   ```
2. **ZIP generation**:
   ```bash
   make package
   ```
   This command runs `qgis-plugin-ci package $(VERSION) --disable-submodule-update` and saves the resulting artifact in the `dist/desire_lines-<version>.zip` folder.
3. **Export filters**: The `.gitattributes` file uses the `export-ignore` directive to ensure development files (`docs/`, `test/`, `examples/`, `Makefile`, etc.) are left out of the production package.
4. **Package name**: The root directory inside the published ZIP file **must be named `desire_lines`**, exactly matching the id registered on `plugins.qgis.org`.

---

## 5. Condensed Record of Architecture Decisions (D1–D20)

The following architecture decisions guided the development of the road traffic assignment module (`desire_lines/traffic/`):

- **D1 — HCM-CALC is a reference, not a dependency**: HCM-CALC is a Windows application with no declared free licence; the HCM algorithms were reimplemented in pure Python and the HCM-CALC examples are used only as a reference in the unit tests. The `traffic/` subpackage remains widget-free.
- **D2 — Highway HCM scope restricted to SNV/DER**: Covers two-lane segments (HCM ch. 15) and divided/multilane/freeway segments (ch. 12); excludes signalised intersections and urban crossings because that data is absent from the official highway database.
- **D3 — LOS by `v/c` bands (declared approximation)**: The Level of Service (LOS A to F) is determined by bands of the volume/capacity (`v/c`) ratio for quick bottleneck diagnosis, since the national database does not provide the exact HCM density.
- **D4 — Custom Python graph (`heapq`), not `QgsGraph`**: `QgsGraph` creates edges per geometric segment with no link to the feature's links, which would make it impossible to recompute the link cost at every MSA iteration; the custom Python graph solves this and supports networks of up to ~50,000 links.
- **D5 — Directed links (one per direction)**: Each highway segment is represented by two independent directed links (A→B and B→A, with reversed geometries), allowing directional flows, capacities and costs.
- **D6 — GISBR as an optional dependency with runtime check**: The dependency was removed from the metadata because QGIS compares the exact name (`GisBR` in the repository × `GISBR` in the installed metadata) and kept asking for the installation. GISBR is optional: the plugin checks at runtime (`gisbr_bridge.is_available()`) and does not ask to install it when it already exists. Without GISBR, a window appears when the plugin loads suggesting the installation, with a button for the Plugin Manager and a "Don't show again" option (the warning in the assignment tab remains and softly disables the network download if GISBR is not installed).
- **D7 — HCM parameters with provenance and documented defaults**: Applies the hierarchy (official field → documented default → user override) and records the origin of each parameter in the `src_*` fields for full auditability.
- **D8 — Code in an isolated `traffic/` subpackage**: Assignment and capacity calculation logic concentrated in `desire_lines/traffic/` with no dependency on GUI widgets (`traffic/` remains widget-free), easing testing and maintenance.
- **D9 — Separate action buttons (Compute capacity vs. Assign)**: Lets the HCM operational capacity be computed and inspected in the attribute table before running the assignment algorithms.
- **D10 — AoN exposed as a first-class method**: The All-or-Nothing (AoN) method is exposed to the user as a first-class option for preliminary analyses on large networks, besides being the base step of each MSA iteration.
- **D11 — Dual scope (highway HCM + macroscopic urban) and `escopo='urbano'` flagging (A5)**: The engine combines HCM 6th Edition highway capacity (ch. 12 and 15, for arcs without an urban functional class) with **strategic-planning macroscopic urban modelling, supported on the OSM network** assembled via GISBR (D17), for any region the graph can hold (D18). It is built from composable mechanisms: capacity and free-flow speed by urban functional class, with a user-editable table (D16), per-arc VDFs including conical and Akçelik (D13), Dial logit SUE (D14), selective intersection expansion with turn prohibitions (including OSM `type=restriction` import), fixed penalties and optional Akçelik approach intersection delay (D15), urban connectors with several anchor points per zone and forbidden classes (D19), and GMNS import/export (D20). Urban arcs receive `escopo='urbano'`; urban crossings on highway networks (SNV/DER) without `classe_funcional` or explicit `capacidade` stay in the graph with the declared highway approximation and a log warning. Explicitly out of scope: operational/analytical urban HCM (ch. 16–22: signal timing, effective green $g/C$, analytical per-movement capacity and opposing-flow conflict, roundabouts and weaving), queue spillback and DTA, public transit/mode split, and microsimulation.
- **D12 — Geometric merge with precedence and topological stitching (D3/D4)**: Merging the federal network (DNIT/SNV) and state databases (DER) follows federal precedence, trimming overlapping state segments (intersection ≥ 100 m within a 20 m buffer) and stitching dangling ends to existing nodes or splitting links at T-junctions within 30 m, without connecting grade-separated crossings (overpasses). Features receive traceability attributes (`fonte` and `ajuste`).
- **D13 — Per-arc volume-delay functions (`traffic/vdf.py`, A1)**: Each arc selects its delay function via `funcao_atraso` (`bpr` default, Spiess 1990 `conica` with $\alpha > 1$, or Akçelik 1991 `akcelik` with $J \ge 0$ and analysis period $T > 0$ h), with analytical derivatives $dt/dv$ supplying the curvature $H_a$ in CFW and BFW. The pure-Python module is used uniformly across MSA, FW, CFW, BFW, SUE, multiclass, ODME, skims and output layers, keeping BPR (`0.15`, `4.0`) as the default for full backwards compatibility.
- **D14 — Stochastic User Equilibrium (SUE) via Dial logit loading (`traffic/sue.py`, A2)**: Probabilistic multipath loading by Dial (1971, without path enumeration) closed iteratively by MSA (Sheffi & Powell, 1982) with dispersion parameter $\theta > 0$ in $1/\text{min}$ (default `1.0`). Link efficiency is defined by Dijkstra closing order (`rank[i] < rank[j]`), matching $d(i) < d(j)$ under positive costs while guaranteeing a topological DAG even with zero-cost arcs (centroid connectors and zero-penalty movements), using log-sum-exp forward accumulation for numerical stability and relative flow gap ($\sum |y_a - x_a| / \sum x_a$) for stopping. Restricted to single-class assignment; ODME and select-link explicitly refuse SUE because no AoN weight log is generated.
- **D15 — Selective intersection expansion (`traffic/movimentos.py`, A3)**: Turn prohibitions (`de_link` → `para_link`, with an empty `penalidade_s` meaning prohibited) and fixed movement penalties by control type (`sem_controle`, `pare`, `rotatoria`, `semaforo`, `preferencial` — classified by deflection angle into `frente`/`direita`/`esquerda`/`retorno`) or explicit rules split **only nodes** with an active control or valid rule into virtual arrival/departure nodes linked by virtual arcs (`scope='movimento'`, `length=0`, `t0=penalidade_s/60`, `bpr_alpha=0`). Prohibited movements are omitted, real `arc_id`s are preserved and centroid connectors remain unrestricted. Virtual movement arcs are excluded from link layers and published in `<tabela>_movimentos` (with `atraso_intersecoes_veic_h` in `_resumo`). Keeping expansion selective avoids the ~5× arc and ~8× node expansion measured in the 100%-expanded 50,000-arc worst case.
- **D16 — Capacity and defaults by urban functional class (`traffic/params.py` / `traffic/network.py`, A4)**: Recognises the 9 urban OSM `highway` functional classes (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `unclassified`, `residential`, `living_street`, `service`, normalising `*_link` to the base class) via `classe_funcional` (`classe_funcional`, `highway`, `fclass`, `hierarquia`, `classe_via`). When recognised and `capacidade` is not supplied (`0`), computes $C = C_{\text{faixa}}(\text{classe}) \times \text{lanes}$ and sets `escopo='urbano'` instead of running rural HCM; explicit layer, complementary or user values for `lanes`, `vel_livre` or `capacidade > 0` always take precedence. The default free-flow speed of each class follows the CTB limit (Brazilian Traffic Code, Law 9,503/1997, art. 61, §1, I); the capacity per lane is the plugin's macromodel default, **with no published national source** (a declared pending item, see [Methods §13](referencia/metodos.md#13-capacity-by-urban-functional-class)). Table values are recorded with `padrao` provenance (D7); the user may replace them with a CSV (`classe,lanes,vel_livre,cap_faixa`, empty cells keep the default), and a value from the CSV is recorded with `usuario` provenance.
- **D17 — Urban OSM network via GISBR and intersection consolidation (`traffic/malha_osm.py` + `traffic/osm_urbano.py`)**: The OSM network is an **exclusive option** of the panel (*Network type* = `Urban OSM (Overpass)`); it is **not added** to SNV/DER, because OSM already carries the highways and adding both would duplicate roads (with `osm` selected the list of official sources is disabled). The plugin does not use GISBR's per-municipality pipeline or its geometric verification: it calls the pure pieces `gisbr.core.connectors.osm.fetch_overpass_json` (one Overpass query per boundary) and `gisbr.core.osm_topologia.constroi_arcos` directly. The payload is cached locally (`~/.cache/desire-lines/osm`, key = bbox hash, 30-day validity). `lanes`, `maxspeed` and `oneway` come from the **way tags in the payload**, not from the GISBR arc: `highway` → `classe_funcional`; `lanes` per direction (`lanes:forward`/`lanes:backward`, or `ceil(lanes/2)` on two-way roads); `maxspeed` in km/h (`mph` converted; a non-numeric value such as `BR:urban` becomes null). A missing field stays **null**, and the parameter cascade (D7) falls back to the class default with `padrao` provenance; a value from OSM enters as `oficial`. The count of roads without `lanes`/`maxspeed` goes to the final message and the log. After the vehicular arcs are filtered by the boundary polygon, `consolidar_intersecoes` unions (union-find) junction nodes (undirected degree ≥ 3) joined by an arc of up to 20 m (a fixed value in the panel), with a group-diameter guard ≤ 2 × radius so an avenue of short segments is not chained; the group becomes one node at the centroid, internal arcs are dropped and the ends of external ones move to the centroid. The output is the `malha_osm_<area>` table in the output GeoPackage, in a metric CRS (regional UTM or SIRGAS 2000 / Brazil Albers), with `link_id`, `osm_way_id`, `fonte`, `name`, `classe_funcional`, `lanes`, `vel_livre` and `mao_unica`. Without the GISBR modules (old version) the button is disabled and the message says to update GisBR (`gisbr_bridge.osm_disponivel()`).
- **D18 — Lean graph and exact degree-2 node contraction (`traffic/graph.py` + `traffic/contracao.py`)**: D4 still holds (own Python graph, no `QgsGraph`), but `graph.py` now maps nodes to integers, with adjacency and costs in flat lists and reused Dijkstra buffers, without changing the public API; `anchor_centroids` uses a spatial grid index to find the nearest link. On top of that, `contracao.contrair` merges chains `a→n→b` into a single arc with summed `length` and `t0`, concatenated geometry and the list of original `arc_id`s. The contraction is **exact by construction** and happens only when every condition holds: the node is not protected (centroid anchor or end of a virtual arc); it has exactly two neighbours, as a pure one-way or two-way pass-through; every incident arc is real (outside `VIRTUAL_SCOPES`); and the merged arcs have the **same capacity, the same delay function and the same parameters**, with a function proportional to `t0` (BPR or conical). Since $\sum t_i(v) = (\sum t_{0,i})\,\phi(v/c)$ in that case, shortest paths, the Beckmann function, the gap and the line search are identical to the original network's; flows are **expanded back to the original arcs before any output**. **Akçelik is never contracted** (its additive delay term is not proportional to `t0`). The contraction applies **to the assignment only** (AoN, MSA, FW, CFW and BFW, single-class and multiclass) and to the gravity model; **SUE, ODME, calibration, select link and skims run on the original network** (SUE with a log warning). The *Contract degree-2 nodes* checkbox is on by default, and the `<table>_resumo` summary records `arcos_antes` and `arcos_depois`. Measurements in [Methods §5](referencia/metodos.md#5-performance-envelope-decision-d4).
- **D19 — Urban connectors (`traffic/network.py`, `anchor_centroids`)**: `anchor_centroids` gained `n_conectores` and `classes_proibidas`, whose defaults (`1` and empty) reproduce the previous result exactly. With `classes_proibidas`, links whose normalised `classe_funcional` (exact name, with or without `_link`, or the base class) is in the set receive no anchor; a zone with no eligible link goes to the unconnected report, never connecting far away silently. With `n_conectores = k > 1`, the zone anchors on the `k` nearest eligible links (distinct links and anchor nodes), with **equal weight**, and demand is **split across sub-zones**: connector `i` of zone `z` has its own virtual node `(CONNECTOR_LINK_ID, z, i)` and `expandir_od_conectores` expands each OD pair into `demand / (k_o × k_d)` per sub-zone pair, preserving the total. Per-zone outputs are re-aggregated by `agregar_por_zona` (weighted mean for skims, sum for select link). **ODME requires `k = 1`**: the panel warns and blocks. For urban networks, forbidding `motorway,trunk,motorway_link,trunk_link` as connector classes is recommended.
- **D20 — GMNS (`traffic/gmns.py`)**: Imports `node.csv` + `link.csv` (+ optional `movement.csv`) and exports the network and the result, using only the standard library (`csv`) and neither using nor copying osm2gmns code (GPL-3): only the file format is adopted, and a test uses a real osm2gmns fixture in `test/data/gmns_osm2gmns/`. Each GMNS link is directed and becomes a one-way feature; `free_speed` (km/h) → `vel_livre`; `lanes` → `lanes`; `capacity` is **veh/h per lane** (GMNS convention) and becomes `capacidade` = `capacity × lanes` (veh/h per direction). The class comes from the **textual** `facility_type`/`link_type_name` (a recognised OSM class); a numeric `link_type` is not interpreted. Links whose `allowed_uses` excludes `auto` are discarded and counted; without `geometry` (WKT) a straight line between the nodes is used. `movement.csv` becomes D15 prohibition/penalty rules. Parameters from the file have `usuario` provenance, but this depends on the layer property `desire_lines/origem = gmns`, stored **in the QGIS project and not in the GeoPackage**: reopening only the GPKG in a new project goes back to `oficial` (declared limitation). Import (GMNS is WGS84) reprojects from EPSG:4326 to a metric CRS (UTM of the zone or SIRGAS 2000 / Brazil Albers, the same rule as the OSM network) and writes the `malha_gmns_<folder>` layer and, if there is a `movement.csv`, `regras_gmns_<folder>`. Export (the *Export GMNS* option, after the assignment) writes `node.csv` and `link.csv` with `volume`, `vc`, `escopo` and `t0` as extra columns into the folder `<GeoPackage name>_gmns_<table>`; it **includes the link pieces created by the centroid anchors** (`_p<k>` suffix in the id) and **does not export turn rules**.
