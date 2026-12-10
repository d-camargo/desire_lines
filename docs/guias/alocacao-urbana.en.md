# Macro-simulation (Urban)

The **Macro-simulation (Urban)** panel loads the OD matrix onto an **urban network** — the OpenStreetMap one downloaded via GisBR, or a [GMNS](https://github.com/zephyr-data-specs/GMNS) folder — and assigns traffic at a strategic-planning macroscopic level: default capacity and free-flow speed by **urban functional class**, per-arc delay functions, Dial logit SUE and selective intersection expansion with turns. It returns volume, volume/capacity ratio (`vc`) and approximate level of service per arc.

It is the sibling of [Macro-simulation (Highway)](alocacao-rodovias.en.md): both use the same code, the same layout (the *Output GeoPackage* field and the Network, Capacity, Assignment, Calibration and Scenarios tabs) and the **same calculation engine**. This guide describes only what belongs to the urban panel. The rest — parameter cascade, assignment methods, skims, select link, gravity model, matrices by class, GEH calibration, ODME and scenario comparison — works as described in the [highway guide](alocacao-rodovias.en.md), and the sections below point to it.

To open the panel, use the **single toolbar button with a menu arrow** (the arrow opens the menu with *Macro-simulation (Urban)*) or go to the menu **Vector ▸ Desire Lines ▸ Macro-simulation (Urban)**. The two macro-simulation panels open and close independently.

!!! warning "Scope: macroscopic, at strategic-planning level"
    For **urban networks** (OSM or municipal layers) at a strategic-planning macroscopic level, the panel provides default capacity and FFS by **urban functional class**, **per-arc delay functions** (BPR, Spiess conical, and Akçelik), **Dial logit SUE**, and **selective intersection expansion** with turn prohibitions (including OSM `type=restriction` import), fixed penalties, and optional macroscopic flow-dependent Akçelik approach delay — see [Operational Scope](../referencia/metodos.en.md#4-operational-scope-highway-and-urban). Explicitly **out of scope**: operational/analytical urban HCM (chs. 16–22: signal timing, effective green $g/C$, analytical per-movement capacity and opposing-flow conflict, roundabouts, and weaving), queue spillback and dynamic traffic assignment (DTA), public transit / mode split, and microsimulation.

## What changes compared with the highway panel

| Item | Urban panel | Highway panel |
|---|---|---|
| Network | Always **OSM**: the *Network type* field is hidden and fixed to *Urban OSM (Overpass)*, and the SNV/DER sources list does not appear. An existing layer (or one imported from GMNS) can also be used | Official SNV/DER; the network type is fixed to *official* |
| Network- and Assignment-tab controls | All of them, including the exclusive ones listed below | The urban-exclusive ones are **hidden** |
| Parameter catalogue rows | Includes `classe_funcional`, `funcao_atraso`, `conica_alpha`, `akcelik_j` and `akcelik_t` | Those five rows do not exist |
| Output tables | **`urb_`** prefix (see [Output tables](#output-tables-urb_-prefix)) | Names without prefix |

The urban-exclusive controls are: *Network type*, *Class table (CSV)*, *Connectors per zone*, *Classes forbidden for connector*, *Intersection control*, *Prohibited/penalized turns*, *OSM turn restrictions*, *Flow-dependent intersection delay (Akçelik approach)*, *Contract degree-2 nodes*, *Import GMNS…* and *Export GMNS*. In the highway panel they are hidden and **never read**: even if a hidden field holds a value, the network that is built does not change.

## Network tab

The download group has only the urban OSM network; the panel also accepts *Use an existing layer* (for example an OSM network already downloaded or the layer imported from GMNS), with the same clipping to the centroid extent and the same automatic reprojection to a metric CRS described in the [highway guide](alocacao-rodovias.en.md#network-tab).

### Urban OSM network (via GisBR)

For an **urban** network (a whole metropolitan area, for example), step by step:

1. In the download group, the network type is already *Urban OSM (Overpass)* (the *Network type* field is hidden and fixed). The OSM network is **not added** to SNV/DER: OSM already carries the highways, and adding both would duplicate roads.
2. Set the *Download area* as in the [highway guide](alocacao-rodovias.en.md#network-tab) (centroid extent, whole state or a regional clip; regional clips need the UF and the choice of *Region*). The Overpass query is **one per boundary**.
3. Click **Download network**. The button is only enabled if the installed GisBR has the OSM modules; with an old GisBR the message asks you to update the plugin. The download runs in the background, and the Overpass payload is cached locally (`~/.cache/desire-lines/osm`, valid for 30 days): repeating the same area does not query Overpass again.
4. The plugin consolidates **complex intersections** (junction nodes within 20 m, such as the four junctions of a crossing between two dual carriageways, become one node) and writes the **`urb_malha_osm_<area>`** layer to the output GeoPackage, in a metric CRS, selected under *Use an existing layer*. The final message reports the segments written, **nodes and arcs before and after consolidation** and how many roads come **without `lanes`** and **without `maxspeed`**.
5. Go on to the Capacity and Assignment tabs as with any network.

Attributes come from the OSM tags: `highway` becomes `classe_funcional`; `lanes`, per direction; `maxspeed`, in km/h (`mph` is converted; values such as `BR:urban` stay empty); `oneway`, into `mao_unica`. An attribute present in OSM enters with `oficial` provenance; a missing one falls back to the **class default** (`padrao` provenance, table in [Methods §13](../referencia/metodos.md#13-capacity-by-urban-functional-class)). Layer fields: [Output fields](../referencia/campos-de-saida.md#12-urban-osm-network-and-gmns-network-tab-4).

### Import a GMNS network

The ***Import GMNS…*** button, on the Network tab, reads a folder in the [GMNS](https://github.com/zephyr-data-specs/GMNS) format (`node.csv` and `link.csv`, plus an optional `movement.csv`, like osm2gmns output), writes the network to the output GeoPackage as **`urb_malha_gmns_<folder>`** and selects it as the highway layer (id field `link_id`).

* Coordinates must be in **WGS84 degrees** (EPSG:4326); the plugin **reprojects** them to a metric CRS (UTM of the zone or SIRGAS 2000 / Brazil Albers, the same rule as the OSM network). Coordinates outside the degree range refuse the import.
* **GMNS capacity is in veh/h per lane** (GMNS convention); the plugin multiplies it by the lanes. `free_speed` becomes `vel_livre` (km/h) and `lanes` becomes `lanes`.
* The functional class comes from `facility_type` or `link_type_name` **as text** (for example `primary`). A **numeric `link_type` is not interpreted**: with no class text the link uses the general defaults.
* Links whose `allowed_uses` **does not include `auto`** are discarded and counted in the final message, as are links with no geometry/nodes and with a duplicate id.
* `movement.csv` becomes the **`urb_regras_gmns_<folder>`** table (turn prohibitions and penalties, [Methods §12](../referencia/metodos.md#12-turns-and-intersections)), already selected in the turns field of the Assignment tab.
* Parameters read from the file have **`usuario`** provenance. That mark depends on the layer property `desire_lines/origem=gmns`, which lives **in the QGIS project and not in the GeoPackage**: if you open only the `.gpkg` in a new project, the provenance goes back to `oficial`. Save the project along with it.

## Capacity tab

The urban panel's parameter table has **14 parameters**: the 13 of the highway panel plus the **functional class** (`classe_funcional`, for example `primary`, `secondary`, `residential`). When `classe_funcional` is recognised and `capacidade` is not supplied (`0`), default capacity is computed as $C_{\text{lane}} \times \text{lanes}$ with `escopo='urbano'` (see [Capacity by urban functional class](../referencia/metodos.en.md#13-capacity-by-urban-functional-class)). The four table columns, the complementary-data group and the resolution cascade are those of the [highway guide](alocacao-rodovias.en.md#capacity-tab).

### Class table (CSV)

The ***Class table (CSV)*** field accepts an optional file that **replaces the defaults per urban functional class**. Columns, as the header: `classe,lanes,vel_livre,cap_faixa` (comma or semicolon separator; with semicolons, a decimal comma is accepted):

```csv
classe,lanes,vel_livre,cap_faixa
primary,3,50,1000
residential,,20,
```

* `classe` is one of the nine OSM classes (`motorway`, `trunk`, `primary`, `secondary`, `tertiary`, `unclassified`, `residential`, `living_street`, `service`); `*_link` uses the base class row.
* **An empty cell keeps the default** of that parameter (above, `residential` only changes the speed to 20 km/h). A row with no value is an error.
* An unknown class or invalid value stops the read with a critical message citing the file **line**, and the run does not start.
* A value from the table enters with **`usuario`** provenance. The full precedence is the [cascade](alocacao-rodovias.en.md#precedence-and-resolution-cascade-decisions-d4-and-d7): a value **fixed** in the panel and an attribute **present on the feature** (for example OSM's `maxspeed`) come before the table, and the table before the default. The table applies to capacity, assignment, ODME, select link and skims.

The current defaults, with the source of each number (speed follows **CTB art. 61, §1, I**; capacity per lane is the plugin's default, with no published national source), are in [Methods §13](../referencia/metodos.md#13-capacity-by-urban-functional-class).

## Assignment tab

The groups and buttons of the Assignment tab (matrix, centroids, method, skims, select link, gravity model, demand classes) are those of the [highway guide](alocacao-rodovias.en.md#assignment-tab). The urban panel adds the fields below to the *Assignment* group:

| Field | What to choose |
|---|---|
| *Intersection control (points, field controle)* | Optional point layer with a `controle` field (`sem_controle`, `pare`, `rotatoria`, `semaforo`, `preferencial`) for selective node expansion; accepts optional `cap_aprox` and `j_aprox` columns ([Methods §12](../referencia/metodos.en.md#12-turns-and-intersections)) |
| *Prohibited/penalized turns (de_link, para_link, penalidade_s)* | Optional table or layer of `de_link` → `para_link` rules with `penalidade_s` in seconds (empty ⇒ prohibited) or the `proibido` boolean ([Methods §12](../referencia/metodos.en.md#12-turns-and-intersections)) |
| *OSM turn restrictions (.osm / Overpass .json)* | Optional OSM XML (`.osm`/`.xml`) or Overpass JSON (`.json`) file with single-node `type=restriction` relations (`from`/`via`/`to`), geometrically matched to the network; user turn rules take precedence ([Methods §12.6](../referencia/metodos.en.md#126-importing-osm-typerestriction-relations)) |
| *Flow-dependent intersection delay (Akçelik approach)* | Optional checkbox (unchecked by default) that adds a flow-dependent Akçelik approach arc per arriving link at controlled intersections (`semaforo`, `pare`, `preferencial`, `rotatoria`), in addition to fixed turn penalties; overridable via `cap_aprox` and `j_aprox` ([Methods §12.4](../referencia/metodos.en.md#124-flow-dependent-approach-delay-akcelik)) |
| *Connectors per zone* | Number *k* of anchor points of each centroid (default **1**, which reproduces the previous behaviour). With *k* > 1 the zone anchors on the *k* nearest eligible links and **demand splits equally** among the connectors; the assigned total is conserved. **ODME requires 1 connector per zone**: with *k* > 1 the panel warns and does not run |
| *Classes forbidden for connector* | List of functional classes (comma, semicolon or space separated; empty by default) where a centroid may **not** anchor. For urban networks, `motorway,trunk,motorway_link,trunk_link` is recommended. A zone with no eligible link within *Max connector* is left out of the assignment, and the plugin says how many |
| *Contract degree-2 nodes* | Checkbox, **on by default**. Merges chains of intermediate nodes before assigning and returns the flows to the original arcs without changing the result (exact by construction: it only merges arcs with the same capacity using BPR or conical with the same parameters; Akçelik is never contracted). **Applies to the Assignment only** (AoN, MSA, FW, CFW and BFW, single-class and multiclass) and to the gravity model; **SUE, ODME, calibration, select link and skims run on the original network** |
| *Export GMNS* | Optional checkbox (unchecked by default). After the assignment, writes the network and the result as GMNS in the folder `<GeoPackage name>_gmns_<table>`, next to the output GeoPackage |

### Assignment parameters (BPR, conical, Akçelik, free flow and topology) group

Below the *Assignment* group, the *Assignment parameters (BPR, free flow and topology)* group has 10 rows, in this order: FFS (`vel_livre`), delay function (`funcao_atraso`: `bpr`, `conica`, or `akcelik`), BPR alpha, BPR beta, conical alpha (`conica_alpha`), Akçelik $J$ (`akcelik_j`), Akçelik period $T$ (`akcelik_t`), given capacity (`capacidade`), free-flow time (`tempo_livre`), and one-way (`mao_unica`). Formulas and usage guidance for each delay function are in [Delay functions (VDF)](../referencia/metodos.en.md#11-delay-functions-vdf).

The table has the same four columns (*Parameter*, *Value where there is no data*, *Fix*, *Layer field*) and the same resolution cascade as the Capacity tab — see the [four-column table](alocacao-rodovias.en.md#capacity-tab) and the [cascade](alocacao-rodovias.en.md#precedence-and-resolution-cascade-decisions-d4-and-d7) of the highway guide. FFS is mirrored with the Capacity tab: it is the same value, and changing the value, *Fix*, or layer field in one tab changes it in the other.

### Urban scale: connectors, contraction and GMNS export

On urban networks, three controls of the Assignment tab deserve attention:

* **Connectors.** On an OSM network a centroid may fall next to an expressway that offers no access at that point. Fill *Classes forbidden for connector* with `motorway,trunk,motorway_link,trunk_link` and, if a large zone is poorly represented by a single point, raise *Connectors per zone*. The split among connectors is equal (no weights), and ODME requires going back to 1.
* **Contraction.** On by default, it is what makes assignment feasible on networks with hundreds of thousands of arcs, because most OSM nodes have degree 2. It does not change the flow per arc. The `<table>_resumo` summary records `arcos_antes` and `arcos_depois`. With **SUE** the contraction is skipped (log warning).
* **Export GMNS.** Writes `node.csv` and `link.csv` (with the extra columns `volume`, `vc`, `escopo` and `t0`) to `<GeoPackage name>_gmns_<table>`, in WGS84 degrees. The export **includes the link pieces created by the centroid anchors** (ids with a `_p<k>` suffix) and **does not export turn rules**. Capacity is written **per lane**, as GMNS expects. The columns are in [Output fields](../referencia/campos-de-saida.md#12-urban-osm-network-and-gmns-network-tab-4).

Run times on a metropolitan network: see [Methods §5](../referencia/metodos.md#5-performance-envelope-decision-d4); urban GEH calibration: see [Methods §7](../referencia/metodos.md#7-geh-macro-simulation-calibration).

## Output tables (`urb_` prefix)

All tables and layers that the urban panel saves to the *Output GeoPackage* carry the **`urb_`** prefix; the highway panel keeps the names without prefix. Urban and highway results can therefore live in the same `.gpkg` without overwriting each other. Names derived from an already-prefixed table inherit the prefix, and it is never applied twice.

| Table in the urban panel | Generated by |
|---|---|
| `urb_malha_osm_<area>` | **Download network** button (fields in [Output fields](../referencia/campos-de-saida.md#12-urban-osm-network-and-gmns-network-tab-4)) |
| `urb_malha_gmns_<folder>` and `urb_regras_gmns_<folder>` | **Import GMNS…** button |
| `urb_capacidade_hcm` | **Compute capacity** button |
| `urb_alocacao_<method>` or `urb_alocacao_<method>_<scenario>` | **Assign** button; with derived `_resumo`, `_movimentos` and `_skim` (for example `urb_alocacao_bfw_resumo`) |
| `urb_alocacao_<...>_sl`, `_sl_matriz` and `_sl_desejo` | **Select link analysis** button (the base is the name of the assignment layer, already prefixed) |
| `urb_matriz_od_gravidade` | **Run gravity model** button |
| `urb_matriz_od_classes` | **Import class matrices (XLSX/CSV)…** button |
| `urb_calibracao_geh` (single-class) or `urb_calibracao_geh_<field>` (multiclass, one per row) | **Calibrate** button |
| `urb_alocacao_odme`, `urb_matriz_od_odme`, `urb_matriz_od_odme_classes` and `urb_calibracao_geh_odme_<field>` | **Estimate OD matrix (ODME)** button |
| `urb_comparacao_<base>_x_<proposed>` (cut to 60 characters) | **Scenarios** tab |

The GMNS export folder follows the assignment table: `<GeoPackage name>_gmns_<table>`, with the table already prefixed.

## Application: Belo Horizonte Metropolitan Region

The GEH calibration of the RMBH car assignment on the OSM network, with the counts, post-to-arc matching and demand, is in [Methods §7.7](../referencia/metodos.en.md#77-urban-application-rmbh). It is an application exercise, **not** a successful calibration: the DNIT criteria are not met. Run times on a metropolitan network are in [Methods §5](../referencia/metodos.en.md#5-performance-envelope-decision-d4).

**Next step:** [Macro-simulation (Highway)](alocacao-rodovias.en.md) for calibration, ODME and scenario comparison, which apply to both panels.
