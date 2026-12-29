# Changelog

All notable changes to the Desire Lines QGIS plugin are listed here, newest first.
Versão em português: [site da documentação](https://desirelines.dcamargo.com.br/changelog/).

<!-- WARNING: This file is generated automatically by scripts/build_changelog_page.py from desire_lines/metadata.txt. DO NOT EDIT DIRECTLY. -->

## 0.12.0

- Assignment: every run writes a <table>_resumo summary (veh·km, veh·h, delay, mean speed, km with v/c > 1, relative gap), with the scenario name in the table name. New Scenarios tab: compares base × proposed by arc_id, writes a comparison layer and builds a 5-page A4 layout (summary, v/c side by side, Δ volume, LOS change, links with the largest change).
- Assignment: conjugate (CFW) and biconjugate (BFW) Frank-Wolfe (Mitradjieva & Lindberg, 2013). BFW is the new default (500 iterations, gap 1e-4); gaps down to 1e-6 are accepted and the panel warns when a run stops before reaching the requested gap. On Sioux Falls, BFW reaches gap 1e-4 in 99 iterations (FW: 1093).
- Assignment: multiclass equilibrium in PCE (AoN, MSA, FW, CFW, BFW), with BPR costs on the total PCE flow and capacity in PCE/h. Per-class OD matrices are imported from XLSX (one sheet per class) or wide CSVs. PNT preset: Matriz_L / Matriz_P_I / Matriz_P_II with PCE 1/2/2 and K = 0.10. Output adds vol_<class>, volume (vehicles), volume_ucp and pct_pesados_mod.
- Assignment: the OD matrix can be in veh/h or veh/day; a daily matrix is multiplied by the K factor, with a 1/K hint for calibrating against daily counts.
- The highway panel is renamed "Macrossimulação (Rodoviário)".
- Calibration tab: multiclass ODME — with demand classes, the "Estimate OD matrix (ODME)" button adjusts every class to per-class counts (one row per count field, with the classes it covers, e.g. heavy = P_I + P_II; a total count is a row with all classes), re-assigning in multiclass PCE equilibrium. Writes table matriz_od_odme_classes, layer alocacao_odme and one GEH layer per count field, reporting %RMSE before and after per count field and in total. ODME now also accepts a veh/day matrix: it runs on K × demand and writes the result back in veh/day.

## 0.11.0

- Assignment tab: new "Assignment parameters" group with BPR alpha/beta, informed capacity, free-flow time and one-way (moved from the Capacity tab) and free-flow speed (FFS), which is now shown in both tabs and kept in sync. Values, field mapping and "Fix" behave as before.
- Assignment tab: centroid connector speed and capacity are now user parameters (defaults 999 km/h and 999999 veh/h; previously fixed at 200 km/h and 99999 veh/h).
- Calibration tab: new "Export calibrated OD matrix" button — writes the Assignment-tab OD matrix multiplied by the calibration factor to a CSV in the same long format.
- Calibration tab: new "Estimate OD matrix (ODME)" — adjusts the Assignment-tab OD matrix to the traffic counts (Spiess gradient, re-assigning between rounds) and writes table matriz_od_odme plus layer alocacao_odme, reporting GEH/%RMSE before and after.

## 0.10.2

- Fix: reading a wide (square) OD matrix no longer fails with KeyError 'OD' — the encoding (UTF-8 with or without BOM, or Windows-1252) and the delimiter (; TAB ,) are detected, the origin column is recognised by name regardless of case and spacing, and an unreadable file shows a clear message instead of a traceback.
- Fix: thousands separators in a wide matrix (e.g. 1.016 in the RMSP 2017 example) are no longer read as decimals.

## 0.10.1

- Fix: the highway network downloaded via GisBR no longer comes with empty (NULL) HCM capacity fields — where the official source has no data (lanes, widths, terrain, heavy vehicles, speed, PHF, etc., and the urban flag on DNIT SNV), the default used by the capacity calculation is written, and a src_<field> column tells whether each value is official or a default.
- Fix: default values stored in a downloaded network no longer take precedence over the complementary layer or the value typed in the Capacity tab.

## 0.10.0

- New: the highway network downloaded via GisBR (DNIT SNV + state DER) now comes with a clean, standardized attribute table — source, road code, segment code, km range, administration and the HCM capacity inputs — instead of the raw union of every source field.
- New: capacity is estimated in a cascade — official attributes of the network first, then an optional complementary layer, then defaults — and every parameter records where it came from (official, complementary, default, user).
- New: dual/single carriageway, paved/unpaved and urban perimeter of DNIT SNV and DER-SP feed the HCM capacity without mapping fields by hand.
- New: optional complementary layer in the Capacity tab (e.g. OpenStreetMap lanes and speed limits, count posts with % heavy vehicles, urban areas), matched to the nearest link.
- New: each HCM parameter can be fixed for the whole network; otherwise the typed value is used only where the data has none.
- Fix: the Capacity tab fields now grow with the panel instead of staying squeezed in the corner.
- Fix: the default values typed in the panel no longer override the official attributes of the network.

## 0.9.0

- New: the highway panel is organised in four tabs — Network, Capacity, Assignment and Calibration — each with its own action button; the output GeoPackage sits above the tabs and is shared by all of them.
- New: calibration of the assignment against traffic counts (macro-simulation), in its own Calibration tab — each count post is matched to the nearest assigned link (both directions summed), scored by the GEH statistic and classified into bands A–D.
- New: the calibration reports the DNIT criterion (at least 60% of posts in band A and 95% in A+B) and the %RMSE, and writes the "calibracao_geh" point layer styled by band.
- New: explicit model → count factor to compare peak-hour assignments with daily (AADT) counts.

## 0.8.1

- Fix: the "Download network" button no longer freezes QGIS — the download runs as a background task, with progress and cancel in the QGIS task manager.
- Fix: the downloaded network is clipped to the official boundary of the state (or region), not to its bounding rectangle — federal highways of neighbouring states no longer leak in.
- Fix: the download report tells segments removed as duplicates apart from trimmed ones.

## 0.8.0

- New: "Download network" button in the highway tab downloads the official network via GISBR into the output GeoPackage and selects it.
- New: DNIT (federal) and state DER networks are merged: overlapping state segments are trimmed against the federal network, dangling ends within 30 m are stitched, planned segments are dropped.
- New: GISBR sources served over ArcGIS REST (DER-PR) and remote ZIP (DER-SP) are now supported.
- Fix: the download extent is always sent to GISBR in EPSG:4674.

## 0.7.4

- Fix: plugin dialogs no longer use the blocking exec() call; the GISBR notice now opens window-modal without blocking QGIS.
- Passes the plugins.qgis.org security scan (0.7.2 and 0.7.3 were not published).

## 0.7.3

- Fix: errors are no longer silently swallowed when reading link attributes; a missing link id field now raises a clear error instead of falling back to feature ids.

## 0.7.2

- Fix: QGIS no longer asks to install GISBR when it is already installed (plugin_dependencies removed from metadata).
- When GISBR is missing, a single window suggests installing it, with a shortcut to the Plugin Manager and a "Don't show again" option.

## 0.7.1

- Fix: centroid connectors no longer appear in the assignment output layer (AoN, MSA, FW).
- Fix: link_id is written as an integer field when the source id is numeric (text only for non-numeric id fields).

## 0.7.0

- Frank-Wolfe equilibrium traffic assignment method with exact line search.
- Highway layer parameters: capacity, free-flow time, and one-way direction read directly from layer attributes (overriding HCM calculation).
- Mapped fields in the traffic panel are properly resolved (previously fell back silently to default).
- Link-level BPR alpha and beta parameters applied per arc.
- Updated convergence defaults to 100 iterations and 0.001 relative gap.
- End-to-end benchmark regression validation against Sioux Falls user equilibrium reference dataset.

## 0.6.2

- Fix: highway assignment drew connections that do not exist in the network where network nodes are close together. Each centroid is now anchored to the nearest point of the nearest link (the link is split there) instead of the nearest node, and the connector carries the zone's trips.
- Warnings for long connectors, centroids sharing a node or link, ambiguous anchoring and the zones left unconnected.
- Output layer: new "tipo" field (link, link_dividido, conector); connectors are drawn as grey dashed lines.
- The run stops with a clear message when a layer's coordinates do not match its CRS label.

## 0.6.1

- Fix: highway assignment no longer creates links that do not exist in the network when the layer is in a geographic CRS (e.g. GisBR EPSG:4674, EPSG:4326) — the network is now reprojected to a metric CRS before snapping, lengths and connectors.
- Fix: zone connectors can no longer be chained into a shortcut between two network nodes.
- Regression test on the Sioux Falls benchmark network.

## 0.6.0

- Single toolbar button with drop-down menu.
- GisBR download by metropolitan area, micro-region, meso-region and health macro-region.
- State road network picked from the GisBR catalogue (adds Goiás).
- Fix: assignment output layer now opens (layer name was `None` and a layer source in the output field duplicated the path).

## 0.5.0

- Highway traffic assignment moved to a dockable panel.
- HCM parameters organized into a dedicated tab.
- Scrollable pages added for improved interface flexibility.
- Removed highway traffic assignment tab (Tab 4) from the main dialog.

## 0.4.0

- New "Alocacao em rodovias" tab: traffic assignment over the real highway network (official DNIT/SNV and DER mesh via the GisBR plugin) with per-direction capacity computed by HCM 6th ed. procedures (ch. 15 two-lane, ch. 12 multilane/freeway).
- Two assignment methods, same inputs and same outputs: All-or-Nothing (single pass, no capacity restraint) and Equilibrium MSA + BPR (iterative, with relative gap).
- Separate "Compute capacity" action: returns the mesh with capacidade and the src_* provenance of every parameter, before any assignment.
- Output layer carries volume, capacidade, v/c, approximate LOS (by v/c band), time, delay, method, scope and per-parameter provenance, styled by v/c.
- Missing HCM parameters are never assumed silently: each has a documented default, is overridable globally or by layer field, and its effective source is recorded.
- Urban crossings inside the highway mesh are flagged escopo='urbano' and counted with a warning: urban capacity follows a different procedure and is out of scope.

## 0.3.2

- Fix Qt6 enum-scoping compatibility issues for QGIS Plugin Repository.

## 0.2.0

- New "AoN (Delaunay)" tab: All-or-Nothing allocation over a Delaunay network of zone centroids, following least-cost paths. Optional "Split by direction" output (flow_ab / flow_ba).
- Automatic metric CRS selection for routing (UTM zone, or SIRGAS 2000 / Brazil Albers EPSG:10857 for wide areas).
- Inputs can be assigned from existing project layers; no longer tied to imported-layer names.
- Configurable output GeoPackage with sensible fallback, plus live input validation.
- Desire lines and AoN flows styled with a graduated (Natural Breaks) renderer, fully editable from the Symbology panel.

## 0.1.0

- Initial release: build OD desire lines from a CSV matrix and traffic-zone centroids.
