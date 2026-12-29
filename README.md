<p align="center">
  <img src="Desire_Lines.jpeg" alt="Desire Lines" width="100%">
</p>

<p align="center"><b>English</b> · <a href="README.pt-BR.md">Português (Brasil)</a></p>

# Desire Lines

From an origin/destination matrix to desire lines and assigned demand, inside QGIS.

**[Versions and changelog](CHANGELOG.md)** · QGIS 3.0 to 4.x · Qt5 and Qt6 · GPL-2.0-or-later

📖 Documentation: https://desirelines.dcamargo.com.br/en/

## What it does

Desire Lines is a QGIS plugin for transport demand analysis starting from an Origin/Destination (OD) matrix. From the matrix and a traffic-zone layer it produces centroids, desire lines and assigned demand, over a synthetic neighbourhood network, over the real highway network (capacity per the HCM 6th edition) or over the OpenStreetMap urban network. It is made for transport planners, not programmers, and every step writes a table to the same output GeoPackage.

The plugin offers a main dialog with three tabs and two dockable panels:

1. **OD Matrix**: imports the OD matrix (CSV) and the traffic-zone layer, and generates the centroids.
2. **Desire Lines**: draws one straight line per OD pair between centroids, with width proportional to flow and a graduated (Natural Breaks) style you can edit in Symbology.
3. **AoN (Delaunay)**: All-or-Nothing assignment over a synthetic Delaunay network of centroids, with optional split by direction (`flow_ab` / `flow_ba`). The metric CRS is chosen automatically (UTM, or SIRGAS 2000 / Brazil Albers, EPSG:10857, for wide areas).
4. **Macro-simulation (Highway)** (dockable panel): assignment over the real highway network (DNIT/SNV and state DER networks via GISBR, or your own layer), with per-direction capacity by HCM 6th edition (ch. 15 two-lane, ch. 12 multilane and freeway) and BPR travel time.
5. **Macro-simulation (Urban)** (dockable panel): assignment over the OpenStreetMap street network (via GISBR), your own layer or a GMNS folder, with capacity and free-flow speed by functional class (OSM `highway` hierarchy), per-arc delay functions (BPR, Spiess conical or Akçelik), intersection controls, prohibited and penalized turns, OSM turn restrictions and several connectors per zone. Its tables carry the `urb_` prefix.

Both panels share the same engine and tools:

- **Methods**: All-or-Nothing, deterministic equilibrium by MSA, Frank-Wolfe, conjugate (CFW) or biconjugate (BFW, the default) Frank-Wolfe, validated against the Sioux Falls user-equilibrium benchmark, and Stochastic User Equilibrium (SUE, Dial logit). Runs show progress and can be cancelled.
- **Output**: volume, capacity, v/c, approximate LOS by v/c band, time, delay, method, scope, and the provenance of every parameter. No parameter is assumed silently: each has a documented default, overridable globally or by layer field.
- **Demand**: hourly, daily or multi-hour period matrices, multiclass assignment in passenger-car equivalents (PCE) with a preset for the Brazilian PNT matrices (light, heavy I and heavy II), and a gravity demand model with optional feedback from the assignment.
- **Calibration**: comparison with traffic counts (GEH, also per class) and OD matrix estimation (ODME).
- **Analysis**: select link, skims, system indicators, and a multi-sheet print layout comparing a base and a proposed scenario.

## Installation

### From the QGIS plugin repository

In QGIS, go to **Plugins → Manage and Install Plugins**, search for "Desire Lines" and install it. QGIS will notify you when a new version is out.

### Where it appears

The plugin adds a single toolbar button with a drop-down arrow: the icon opens the Desire Lines dialog, and the arrow menu offers Desire Lines, Macro-simulation (Highway) and Macro-simulation (Urban). It is also available under **Vector → Desire Lines**.

![Desire Lines toolbar button and the Vector menu entry](https://github.com/user-attachments/assets/69aaddac-a9c1-4cee-a3cb-c3fb0cbf7148)

### GISBR (optional)

[GISBR](https://github.com/d-camargo/gisbr) is only needed to download the official highway network and the OpenStreetMap street network. Without it, a dialog suggests installing it (with a "Don't show again" option). The three tabs work normally, and both panels still work with a network layer already loaded in the project. Only the download is disabled.

### SciPy (optional)

Assignment uses SciPy's compiled shortest-path engine when it is available in QGIS's Python and falls back to a slower pure-Python engine otherwise, with a warning in the log explaining how to install it.

## Scope

Macro-simulation covers **rural and interurban highways** (capacity by HCM 6th edition, ch. 12 and 15) and **macroscopic urban road networks** (such as OSM or municipal networks) for strategic planning, combining default capacity and free-flow speed by urban functional class (`classe_funcional`), per-arc delay functions (BPR, Spiess conical, and Akçelik), Dial logit stochastic equilibrium (SUE), and selective intersection expansion with turn penalties, prohibitions and optional flow-dependent approach delay (Akçelik) (`<layer>_movimentos`).

For urban and metropolitan networks the urban panel downloads the **OpenStreetMap street network via GISBR** (an alternative to the official SNV/DER network, not added to it), consolidating complex intersections into single nodes. Free-flow speeds by class follow the Brazilian Traffic Code (CTB, art. 61, §1, I); the capacity per lane is the plugin's default, with no published national source, and both can be replaced by a CSV class table (`usuario` provenance). Each zone can have several connectors, with forbidden connector classes, and chains of degree-2 nodes are contracted exactly before the assignment (SUE, ODME, calibration, select link and skims use the original network; ODME requires one connector per zone). Networks in **GMNS** format (`node.csv`/`link.csv`) can be imported, and the network and result exported. See the [documentation](https://desirelines.dcamargo.com.br/en/) for the methods, run times and calibration status.

> [!WARNING]
> Explicitly **out of scope**: operational/analytical urban HCM (ch. 16–22: signal timing, effective green g/C, roundabouts, and weaving), queue spillback and dynamic traffic assignment (DTA), public transit / mode split, and vehicle microsimulation. Urban crossings inside highway networks without `classe_funcional` or explicit capacity remain flagged `escopo = 'urbano'` with a warning in the log.

## Quick start with sample data

The `examples/` folder has two datasets ready to use:

- `examples/RMSP`: São Paulo Metropolitan Region, 2017 OD survey table and zones GeoPackage.
- `examples/Microrregioes_MG`: Minas Gerais micro-regions, OD matrix and GeoPackage.

For an end-to-end walkthrough, see the tutorial: https://desirelines.dcamargo.com.br/en/guias/exemplos/

## Development

```bash
make deploy            # symlinks desire_lines/ into the default QGIS profile
make deploy-flatpak    # same, for Flatpak QGIS
make undeploy          # removes the symlink
make undeploy-flatpak  # removes the symlink (Flatpak)
```

After deploying, reload the plugin with the Plugin Reloader.

## From the blog

Posts about the plugin on dcamargo.com.br, newest first:

- [Sioux Falls and Frank-Wolfe: equilibrium assignment in Desire Lines](https://www.dcamargo.com.br/en/2026/10/30/desire-lines-frank-wolfe-sioux-falls.html) (2026-10-30)
- [Origin-Destination Matrix: how to read the table and when to stack the data](https://www.dcamargo.com.br/en/2026/10/27/origin-destination-matrix-how-to-read-the-table-and-when.html) (2026-10-27)
- [Desire Lines 0.3.2: Portuguese interface and QGIS 4.x (Qt6) compatibility](https://www.dcamargo.com.br/en/2026/07/14/desire-lines-pt-br-qt6-qgis4.html) (2026-07-14)
- [Desire Lines 0.2.0: AoN allocation on Delaunay networks and QGIS usability updates](https://www.dcamargo.com.br/en/2026/06/03/desire-lines-aon-delaunay-qgis.html) (2026-06-03)
- [Desire Lines plugin available in the official QGIS repository](https://www.dcamargo.com.br/en/2026/05/21/plugin-desire-lines-oficial-qgis.html) (2026-05-21)

## Documentation & support

- Documentation: https://desirelines.dcamargo.com.br/en/
- Issues: https://github.com/d-camargo/desire_lines/issues
- Changelog: [CHANGELOG.md](CHANGELOG.md) (generated from `desire_lines/metadata.txt`; also on the [documentation site](https://desirelines.dcamargo.com.br/en/changelog/))

## License

GPL-2.0-or-later, see [LICENSE](LICENSE). Author: Diego Camargo.
