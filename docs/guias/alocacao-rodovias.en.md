# Macro-simulation (Highway)

The **Macro-simulation (Highway)** panel loads the OD matrix onto the **actual road
network** (SNV/DER), computes the **capacity of each segment using the HCM 6th
edition procedure** and returns volume, volume/capacity ratio (`vc`) and level
of service per arc. It is the result that the synthetic network of the
[AoN (Delaunay)](aon-delaunay.md) tab cannot give — there is no capacity
there.

To open the panel, use the **single toolbar button with a menu arrow** (a click
opens the main dialog; the arrow opens the menu with *Desire Lines* and
*Macro-simulation (Highway)*) or go to the menu **Vector ▸ Desire Lines ▸ Macro-simulation (Highway)**.
The panel docks on the right side of the QGIS window and can stay open while
you navigate the map or edit layers.

Just above the tabs, the **Output GeoPackage** field defines the shared `.gpkg`
file where all generated layers are stored (by default `~/output.gpkg`).
Below it, the panel is divided into four operational tabs:
**Network**, **Capacity**, **Assignment**, and **Calibration**.

!!! warning "Scope: highways (HCM) and urban networks (macroscopic)"
    On rural and interurban highways (arcs without an urban `classe_funcional`),
    capacity comes from **HCM 6th edition** (**ch. 15** two-lane highways and
    **ch. 12** multilane highways / freeways). For **urban networks** (such as
    OSM or municipal layers) at a strategic-planning macroscopic level, the panel
    provides default capacity and FFS by **urban functional class**, **per-arc
    delay functions** (BPR, Spiess conical, and Akçelik), **Dial logit SUE**, and
    **selective intersection expansion** with turn prohibitions (including OSM
    `type=restriction` import), fixed penalties, and optional macroscopic
    flow-dependent Akçelik approach delay — see
    [Operational Scope](../referencia/metodos.en.md#4-operational-scope-highway-and-urban).
    Explicitly **out of scope**: operational/analytical urban HCM (chs. 16–22:
    signal timing, effective green $g/C$, analytical per-movement capacity and
    opposing-flow conflict, roundabouts, and weaving), queue spillback and
    dynamic traffic assignment
    (DTA), public transit / mode split, and microsimulation. The urban network
    can come from OSM (download via GisBR) or from a GMNS folder — see
    [Urban OSM network](#urban-osm-network-via-gisbr) and
    [Import a GMNS network](#import-a-gmns-network). Urban crossings
    within highway networks without `classe_funcional` or explicit `capacidade`
    remain **flagged** with `escopo='urbano'` and counted in the final message.

## Network tab

The **Network** tab defines the working road network used for both capacity
computation and traffic assignment.

The *Network* group has two mutually exclusive options:

| Option | What to fill in | When to use |
|---|---|---|
| *Use an existing layer* | *Highway layer* and, optionally, *Link id field (optional)* | You already have the network loaded in the project (local file, your own clip) |
| *Download via GisBR (official SNV/DER network)* | *State (UF)* (**2-letter** code), *Download area*, if regional, *Region*, and the *Download network* button | You want the official network downloaded on the spot; the runs use the downloaded layer |

The *Link id field (optional)* is optional: it makes the `link_id` field of the
output point back to the identifier of your own dataset. Without it, the
plugin generates its own id.

!!! warning "The download depends on the GisBR plugin"
    The download option is only enabled if the
    [GisBR](https://github.com/d-camargo/gisbr) plugin is installed — without
    it, the warning at the top of the panel is visible and the plugin switches
    back to *Use an existing layer* on its own. The rest of the panel **works
    normally** with your own layer; only the download is blocked.

The *Download area* combo defines the territorial coverage of the network to
be downloaded and clipped, with six options available:

1. **Centroid extent (+ radius)**: the study area is the rectangular envelope
   of the loaded centroids plus the radius configured in *Max connector (m)*.
   This is the default and recommended option, to focus the graph only on the
   surroundings of the demand.
2. **Whole state**: downloads the complete network of the state given in
   *State (UF)*.
3. **Metropolitan area**: clips the network to the extent of the selected
   Metropolitan Region.
4. **Micro-region**: clips the network to the extent of the selected
   geographic micro-region (IBGE).
5. **Meso-region**: clips the network to the extent of the selected geographic
   meso-region (IBGE).
6. **Health macro-region**: clips the network to the extent of the selected
   health macro-region.

The four regional options (*Metropolitan area*, *Micro-region*, *Meso-region*
and *Health macro-region*) require the *UF* (2 letters), which makes the
plugin dynamically load the regions available for that state, and the mandatory
choice of an item in the *Region* combo. Until a valid region is selected, the
download button remains disabled.

Downloading is triggered by the **Download network** button. When you enter the
*State (UF)*, the plugin populates the **Sources** list with all official road
databases available for that state in the GisBR catalogue — the DNIT federal
network (SNV) and registered state databases (DERs) —, all checked by default.
You can uncheck any source before starting the download. If downloading any
checked source fails (for instance, due to server unavailability), the process
**aborts immediately** with an error message naming the failed source, avoiding
incomplete network layers.

The download runs in the **background**: progress and cancellation are handled
by the **QGIS task manager** (bottom corner), and QGIS remains usable
throughout the process.

Regarding network clipping:

- In **Whole state** mode and regional extents (*Metropolitan area*,
  *Micro-region*, *Meso-region*, and *Health macro-region*), the network is
  clipped by the **official boundary** (IBGE, via GisBR), with a 500 m buffer
  at the border.
- In **Centroid extent (+ radius)** mode, clipping follows the bounding box of
  the centroids plus the maximum distance (*Max connector (m)*).

When more than one source is checked, the plugin performs a **geometric merge
with precedence**:

- **Precedence DNIT → state DERs**: the federal DNIT network is the primary
  reference and is included in full; subsequent state networks only contribute
  segments that do not duplicate roads already present.
- **Overlap handling**: state segments overlapping the reference network for
  **≥ 100 m within a 20 m tolerance buffer** are trimmed (subtracted). Short
  touches at junctions (< 100 m) are preserved to keep junction connectivity,
  and residual slivers shorter than 50 m are discarded. Planned segments from
  any source are filtered out beforehand.
- **Topological stitching (30 m)**: dangling ends within **30 m** of another
  road are snapped to the closest node (node-to-node) or orthogonally projected,
  splitting the intersected link at a T-junction. Grade-separated crossings
  (such as overpasses and underpasses) without nearby dangling ends are **not**
  connected, preserving the absence of real turning movements.

Each feature in the resulting network receives the traceability attributes
**`fonte`** (source identifier, e.g. `dnit_snv` or `der_mg_rodovias`) and
**`ajuste`** (empty for untouched segments, `'aparada'` for trimmed overlaps,
`'costurada'` for stitched ends, or `'aparada+costurada'`). The remaining source
fields are unified. The final network is saved in the output GeoPackage as the
**`malha_gisbr_<uf>`** layer (for example, `malha_gisbr_mg`), loaded directly into
the QGIS project and automatically selected in *Use an existing layer*, ready
for capacity calculation and assignment. The final message in the message bar
separates segments **removed as duplicates**, **trimmed**, and **stitched**
(with a per-source report in the Message Log).

When the *Use an existing layer* option is used, the study area is also
clipped to the extent of the centroids (with a connector buffer), limiting the
size of the network and speeding up graph construction. If the clip fails, the
plugin shows a warning and proceeds with the full network.

!!! note "Automatic reprojection to a metric CRS"
    Layers in a geographic CRS (degrees) — whether from the GisBR download or
    an existing layer — are reprojected automatically to a metric CRS (the
    region's UTM, or SIRGAS 2000 / Brazil Albers if the area covers more than
    one zone). The output layer comes out in that CRS, and the warning
    *Highway network reprojected…* appears in the message bar.

### Urban OSM network (via GisBR)

For an **urban** network (a whole metropolitan area, for example), the download group has the ***Network type*** selector, with two options: *Official highway (SNV/DER)*, the behaviour described above, and *Urban OSM (Overpass)*. Step by step:

1. Under *Download via GisBR*, choose ***Urban OSM (Overpass)*** in *Network type*. The **Sources** list is disabled: the OSM network is **not added** to SNV/DER (OSM already carries the highways, and adding both would duplicate roads).
2. Set the *Download area* exactly as for the official case (centroid extent, whole state or a regional clip; regional clips need the UF and the choice of *Region*). The Overpass query is **one per boundary**.
3. Click **Download network**. The button is only enabled if the installed GisBR has the OSM modules; with an old GisBR the message asks you to update the plugin. The download runs in the background, and the Overpass payload is cached locally (`~/.cache/desire-lines/osm`, valid for 30 days): repeating the same area does not query Overpass again.
4. The plugin consolidates **complex intersections** (junction nodes within 20 m, such as the four junctions of a crossing between two dual carriageways, become one node) and writes the **`malha_osm_<area>`** layer to the output GeoPackage, in a metric CRS, selected under *Use an existing layer*. The final message reports the segments written, **nodes and arcs before and after consolidation** and how many roads come **without `lanes`** and **without `maxspeed`**.
5. Go on to the Capacity and Assignment tabs as with any network.

Attributes come from the OSM tags: `highway` becomes `classe_funcional`; `lanes`, per direction; `maxspeed`, in km/h (`mph` is converted; values such as `BR:urban` stay empty); `oneway`, into `mao_unica`. An attribute present in OSM enters with `oficial` provenance; a missing one falls back to the **class default** (`padrao` provenance, table in [Methods §13](../referencia/metodos.md#13-capacity-by-urban-functional-class)). Layer fields: [Output fields](../referencia/campos-de-saida.md#12-urban-osm-network-and-gmns-network-tab-4).

### Import a GMNS network

The ***Import GMNS…*** button, on the Network tab, reads a folder in the [GMNS](https://github.com/zephyr-data-specs/GMNS) format (`node.csv` and `link.csv`, plus an optional `movement.csv`, like osm2gmns output), writes the network to the output GeoPackage as **`malha_gmns_<folder>`** and selects it as the highway layer (id field `link_id`).

* Coordinates must be in **WGS84 degrees** (EPSG:4326); the plugin **reprojects** them to a metric CRS (UTM of the zone or SIRGAS 2000 / Brazil Albers, the same rule as the OSM network). Coordinates outside the degree range refuse the import.
* **GMNS capacity is in veh/h per lane** (GMNS convention); the plugin multiplies it by the lanes. `free_speed` becomes `vel_livre` (km/h) and `lanes` becomes `lanes`.
* The functional class comes from `facility_type` or `link_type_name` **as text** (for example `primary`). A **numeric `link_type` is not interpreted**: with no class text the link uses the general defaults.
* Links whose `allowed_uses` **does not include `auto`** are discarded and counted in the final message, as are links with no geometry/nodes and with a duplicate id.
* `movement.csv` becomes the **`regras_gmns_<folder>`** table (turn prohibitions and penalties, [Methods §12](../referencia/metodos.md#12-turns-and-intersections)), already selected in the turns field of the Assignment tab.
* Parameters read from the file have **`usuario`** provenance. That mark depends on the layer property `desire_lines/origem=gmns`, which lives **in the QGIS project and not in the GeoPackage**: if you open only the `.gpkg` in a new project, the provenance goes back to `oficial`. Save the project along with it.

## Capacity tab

The **Capacity** tab gathers the operational and geometric settings for the
HCM capacity computation and network parameters.

The *HCM parameters (default, or override globally / by field)* group presents the parameter table for 14 operational parameters (segment type, urban functional class OSM, lanes, paved, urban segment, terrain, % heavy vehicles, FFS, PHF, lane and shoulder width, no-passing zones, access density, and directional split). When `classe_funcional` (e.g. `primary`, `secondary`, `residential`) is recognised and `capacidade` is not supplied (`0`), default capacity is computed as $C_{\text{lane}} \times \text{lanes}$ with `escopo='urbano'` (see [Capacity by urban functional class](../referencia/metodos.en.md#13-capacity-by-urban-functional-class)). The delay function (`funcao_atraso` and BPR, conical, and Akçelik parameters), given capacity, free-flow time, and one-way are in the **Assignment** tab, in the [Assignment parameters](#assignment-parameters-bpr-free-flow-and-topology-group) group. FFS appears in both tabs: it is the **same value** as in the Assignment tab (editing one updates the other), because it feeds both the HCM capacity and the free-flow time.

Each row in the table provides four columns:

| Column | Description |
|---|---|
| **Parameter** | Name of the operational or geometric HCM parameter. |
| **Value where there is no data** | Value used when neither the road feature nor the complementary layer provide data (step 6 of the cascade). If modified by the user from catalogue defaults, it is recorded with **`usuario`** provenance. |
| **Fix** | Checkbox (`QCheckBox`) that, when ticked (with no layer field mapped), forces the entered value across the entire road network (step 1 of the cascade). This value takes precedence over layer attributes and complementary layers, recorded with **`usuario`** provenance. |
| **Layer field** | Combobox allowing you to map any column from the road layer directly to the parameter (step 2 of the cascade). Values successfully read receive **`oficial`** provenance. |

When you use the *Download via GisBR (official SNV/DER network)* option on the Network tab, the downloaded network (`malha_gisbr_<uf>`) already arrives standardized with the 35-column schema in technical HCM vocabulary: the 21 data columns plus the 14 provenance columns `src_<p>`, which tell whether each HCM field came from the source (`oficial`) or from a default value (`padrao`) — no HCM field comes as `NULL`. As a result, the plugin automatically recognizes and reads official attributes directly from the layer without requiring any manual field mapping.

### Complementary data (optional) group

Located directly below the parameter table, the **Complementary data (optional)** group allows enriching the road network with data from secondary sources (Decisions D4 and D6):

* **Complementary layer**: Combobox accepting any additional vector layer loaded in the QGIS project (lines such as OSM centerlines or `osm_links_rm<id>`, points such as count stations with heavy vehicle %, or polygons such as IBGE urbanized areas). Leave empty if you only want to work with data from the road network.
* **Max. distance**: Search radius in metres (default **30 m**). The plugin evaluates the geometric midpoint of each road link and finds the nearest complementary feature within the configured distance (measured in the metric CRS of the network).

Attributes from the matched feature undergo automatic translation (`oficiais.traduz`) and candidate lookup, and the inherited parameters receive **`complementar`** provenance (step 5 of the resolution cascade).

### Precedence and Resolution Cascade (Decisions D4 and D7)

Parameter resolution occurs in two passes through a strict 8-step cascade implemented in `params.resolve()`. The first step that supplies a valid value wins:

| Precedence | Source | Recorded as |
|---|---|---|
| 1st | Parameter fixed in the UI by ticking **Fix** (without a layer field mapped) | `usuario` |
| 2nd | Column of the road layer selected in the **Layer field** column | `oficial` |
| 3rd | Automatic translation of attributes from recognized official sources (`oficiais.traduz`) | `oficial` |
| 4th | Standard candidate column names present on the feature (including the standardized network schema) | `oficial` |
| 5th | Nearest feature from the **Complementary layer** within the configured maximum distance | `complementar` |
| 6th | Value entered in the **Value where there is no data** column | `usuario` |
| 7th | Default by road class (`PADRAO_POR_CLASSE`: multilane, two-lane paved, or unpaved) | `padrao` |
| 8th | Residual factory default from the plugin's catalogue (`PARAMS`) | `padrao` |

!!! note "Provenance goes to the output layer"
    Each arc carries a `src_<parameter>` field with `oficial`, `complementar`, `usuario` or
    `padrao`, and the final message summarises how many (arc, parameter) pairs
    came from each source. It is what separates "capacity computed with the
    dataset's data" from "capacity computed with the factory default" — see
    [HCM parameters](../referencia/parametros-hcm.md).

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
* A value from the table enters with **`usuario`** provenance. The full precedence is the [cascade](#precedence-and-resolution-cascade-decisions-d4-and-d7): a value **fixed** in the panel and an attribute **present on the feature** (for example OSM's `maxspeed`) come before the table, and the table before the default. The table applies to capacity, assignment, ODME, select link and skims.

The current defaults, with the source of each number (speed follows **CTB art. 61, §1, I**; capacity per lane is the plugin's default, with no published national source), are in [Methods §13](../referencia/metodos.md#13-capacity-by-urban-functional-class).

### Compute capacity button

The **Compute capacity** button, located at the bottom of the tab, runs **only**
the HCM procedure: it builds the arcs from the highway network, resolves the operational
parameters, and writes the **`capacidade_hcm`** layer (with `volume = 0`) to the shared
output GeoPackage. It serves to check capacity and provenance **before** spending time
on the assignment — needing neither an OD matrix nor centroids, only the network.
Arcs whose resulting capacity comes out **zero or invalid** are dropped. The button also reads the given capacity and the one-way setting from the *Assignment parameters* group of the **Assignment** tab.

## Assignment tab

The **Assignment** tab configures the demand and runs the traffic assignment onto the highway network.

The *Assignment* group asks for the matrix and the centroids:

| Field | What to choose |
|---|---|
| *OD matrix* | Matrix layer — the combo lists layers **without geometry** |
| *Origin* / *Destination* | Zone id columns in the matrix |
| *Demand (veh/h)* | Numeric demand column — the unit matters here: HCM capacity is in **vehicles per hour per direction** |
| *Centroids* | Centroids layer |
| *Traffic id* | Field of the centroids with the same id used in Origin/Destination |
| *Max connector (m)* | Maximum accepted distance between a centroid and the road network (`max_dist_m`, default 5000 m) |
| *Connector speed (km/h)* | Connector speed (default **999 km/h**) |
| *Connector capacity (veh/h)* | Connector capacity (default **999999 veh/h**) |
| *Intersection control (points, field controle)* | Optional point layer with a `controle` field (`sem_controle`, `pare`, `rotatoria`, `semaforo`, `preferencial`) for selective node expansion; accepts optional `cap_aprox` and `j_aprox` columns ([Methods §12](../referencia/metodos.en.md#12-turns-and-intersections)) |
| *Prohibited/penalized turns (de_link, para_link, penalidade_s)* | Optional table or layer of `de_link` → `para_link` rules with `penalidade_s` in seconds (empty ⇒ prohibited) or the `proibido` boolean ([Methods §12](../referencia/metodos.en.md#12-turns-and-intersections)) |
| *OSM turn restrictions (.osm / Overpass .json)* | Optional OSM XML (`.osm`/`.xml`) or Overpass JSON (`.json`) file with single-node `type=restriction` relations (`from`/`via`/`to`), geometrically matched to the network; user turn rules take precedence ([Methods §12.6](../referencia/metodos.en.md#126-importing-osm-typerestriction-relations)) |
| *Flow-dependent intersection delay (Akçelik approach)* | Optional checkbox (unchecked by default) that adds a flow-dependent Akçelik approach arc per arriving link at controlled intersections (`semaforo`, `pare`, `preferencial`, `rotatoria`), in addition to fixed turn penalties; overridable via `cap_aprox` and `j_aprox` ([Methods §12.4](../referencia/metodos.en.md#124-flow-dependent-approach-delay-akcelik)) |
| *Save skim matrix (time and distance)* | Optional checkbox (unchecked by default) to write the `<table>_skim` table with zone × zone travel times and distance |
| *Connectors per zone* | Number *k* of anchor points of each centroid (default **1**, which reproduces the previous behaviour). With *k* > 1 the zone anchors on the *k* nearest eligible links and **demand splits equally** among the connectors; the assigned total is conserved. **ODME requires 1 connector per zone**: with *k* > 1 the panel warns and does not run |
| *Classes forbidden for connector* | List of functional classes (comma, semicolon or space separated; empty by default) where a centroid may **not** anchor. For urban networks, `motorway,trunk,motorway_link,trunk_link` is recommended. A zone with no eligible link within *Max connector* is left out of the assignment, and the plugin says how many |
| *Contract degree-2 nodes* | Checkbox, **on by default**. Merges chains of intermediate nodes before assigning and returns the flows to the original arcs without changing the result (exact by construction: it only merges arcs with the same capacity using BPR or conical with the same parameters; Akçelik is never contracted). **Applies to the Assignment only** (AoN, MSA, FW, CFW and BFW, single-class and multiclass) and to the gravity model; **SUE, ODME, calibration, select link and skims run on the original network** |
| *Export GMNS* | Optional checkbox (unchecked by default). After the assignment, writes the network and the result as GMNS in the folder `<GeoPackage name>_gmns_<table>`, next to the output GeoPackage |

Each centroid is linked to the network by a two-way **connector** (connectors
tie the centroid to the network for the computation but **do not appear** in
the output layer), with high capacity and negligible cost — it exists only to
inject demand into the network and does not represent any road. The connector speed and capacity are configurable (defaults 999 km/h and 999999 veh/h; previously fixed constants of 200 km/h and 99999 veh/h), so the connector neither weighs in the route cost nor congests. The anchor is
the nearest point **on the link** (the link is split there). A centroid whose
distance to the network exceeds *Max connector (m)* is left **out** of the
assignment, and the plugin tells you how many.

### Assignment parameters (BPR, free flow and topology) group

Below the *Assignment* group, the *Assignment parameters (BPR, free flow and topology)* group has 10 rows, in this order: FFS (`vel_livre`), delay function (`funcao_atraso`: `bpr`, `conica`, or `akcelik`), BPR alpha, BPR beta, conical alpha (`conica_alpha`), Akçelik $J$ (`akcelik_j`), Akçelik period $T$ (`akcelik_t`), given capacity (`capacidade`), free-flow time (`tempo_livre`), and one-way (`mao_unica`). Formulas and usage guidance for each delay function are in [Delay functions (VDF)](../referencia/metodos.en.md#11-delay-functions-vdf).

The table has the same four columns (*Parameter*, *Value where there is no data*, *Fix*, *Layer field*) and the same resolution cascade as the Capacity tab — see the [four-column table](#capacity-tab) and the [cascade](#precedence-and-resolution-cascade-decisions-d4-and-d7) above. FFS is mirrored with the Capacity tab: it is the same value, and changing the value, *Fix*, or layer field in one tab changes it in the other.

!!! note "Compute capacity also reads this group"
    The **Compute capacity** button (Capacity tab) reads the given capacity and the one-way setting from the rows of this group.

### Special network parameters and the `0` sentinel

Three parameters in this group (`capacidade`, `tempo_livre`, and `mao_unica`) make it possible to directly incorporate known attributes of
already calibrated networks (such as municipal networks or benchmarks like
Sioux Falls):

* **Capacity per direction (0 = HCM)** (`capacidade`): Capacity per direction in veh/h. The **`0`** sentinel means automatic computation by the HCM 6th edition procedure (Ch. 15 two-lane highway or Ch. 12 multilane/freeway). Any value **`> 0`** overrides the HCM capacity.
* **Free-flow time (0 = length ÷ FFS)** (`tempo_livre`): Free-flow time in minutes. The **`0`** sentinel computes the time from the geometric length and the free-flow speed (`comprimento ÷ vel_livre`). Any value **`> 0`** overrides the computed time.
* **One-way (direction of the geometry)** (`mao_unica`): Boolean. If true (`True`, `1`, `'sim'`, `'yes'`), generates only the arc in the direction of the geometry (`fw`), omitting the reverse (`bw`). If false (`False`), generates both directed arcs (`fw` and `bw`).

### Method: AoN, MSA Equilibrium, Frank-Wolfe Equilibrium (FW, CFW, BFW), or SUE (Dial)

The *Method* field defines the loading algorithm (all iterative methods evaluate travel time using the per-arc delay function — BPR by default, plus conical and Akçelik):

| Method | How it loads | When to use |
|---|---|---|
| *All-or-Nothing (no capacity restraint)* | A single pass along the shortest path at **free-flow** time; all the flow of the pair takes that path | Overload diagnosis: where demand exceeds capacity if nobody diverts |
| *Equilibrium MSA + BPR* | Iterative: the time of each arc grows with its loading (arc VDF; **BPR** default) and demand is redistributed by the **method of successive averages** (fixed step $1/k$) | Equilibrium estimate for teaching purposes or comparison with classical methods |
| *Equilibrium Frank-Wolfe + BPR* | Iterative with optimal step: at each iteration it evaluates the Beckmann function and computes the optimal step size $\lambda$ by **bisection line search** | Wardrop user equilibrium with fast convergence; it was the default until BFW was introduced |
| *Equilibrium conjugate Frank-Wolfe (CFW) + BPR* | Like Frank-Wolfe, but the descent direction combines the current direction with the previous one (conjugate direction), keeping the bisection line search | Tight gaps in fewer iterations than Frank-Wolfe (see [Convergence of FW, CFW and BFW](../referencia/metodos.en.md#convergence-of-fw-cfw-and-bfw-benchmark)) |
| *Equilibrium biconjugate Frank-Wolfe (BFW) + BPR* | Combines the current direction with the **two** previous ones (biconjugate), with the same line search | Tight gaps in the fewest iterations measured on Sioux Falls (99 at gap 1e-4, against 1093 for Frank-Wolfe) |
| *SUE (logit, Dial)* | Probabilistic Dial logit loading closed by MSA ($1/k$), governed by dispersion parameter **$\theta$ (`1/min`)** (default `1.0`) and stopped by relative flow gap ([Methods §1.5](../referencia/metodos.en.md#15-stochastic-user-equilibrium-sue-dial-logit)) | Dense networks (e.g. urban) where flow should spread across close-cost efficient routes; single-class only (no multiclass, ODME, or select-link) |

*Iterations* (default **500**, configurable up to 5000) and *Gap tolerance*
(default **0.0001**, minimum 0.000001) apply to the iterative methods (**Frank-Wolfe**, **CFW**, **BFW**,
**MSA**, and **SUE**) — with All-or-Nothing selected, both fields are disabled; **$\theta$ (1/min)** is enabled only when *SUE (logit, Dial)* is selected. The
algorithm stops when the gap reaches the configured tolerance or when the
number of iterations is exhausted; the final message in the message bar
reports the gap reached and the number of iterations run.

!!! warning "Gap target not reached"
    If the algorithm ends because the iterations ran out with the final gap above the tolerance, the final message is shown as a **warning** (not as success) reading *"gap target not reached: final gap … > … after … iteration(s) — increase the iterations"*. The result was published, but it did not converge to the requested tolerance: raise *Iterations* or relax the *Gap tolerance*.

The method selected by default is **Equilibrium biconjugate Frank-Wolfe (BFW) + BPR**,
with **500 iterations** and a target gap of **0.0001**: on Sioux Falls it reaches gap 1e-4
in 99 iterations, against 1093 for Frank-Wolfe and more than 5000 for MSA.

!!! note "Default change"
    The panel default changed from Frank-Wolfe / 100 iterations / gap 0.001 to **BFW / 500 iterations / gap 1e-4**. The reason: differences between scenarios smaller than the convergence error are not conclusive, and a gap of 0.001 leaves that error too large to compare scenarios.

!!! warning "Under AoN, vc > 1 is not equilibrium — it is overload"
    In AoN capacity **never** feeds back into the cost, so nothing prevents an
    arc from receiving more trips than it can handle. The gap comes out as
    "n/a" on purpose. A `vc` above 1 there says *"demand exceeds capacity on
    this segment"*, not *"this is the equilibrium loading"*.

### Urban scale: connectors, contraction and GMNS export

On urban networks, three controls of the Assignment tab matter more than on highways:

* **Connectors.** On an OSM network a centroid may fall next to an expressway that offers no access at that point. Fill *Classes forbidden for connector* with `motorway,trunk,motorway_link,trunk_link` and, if a large zone is poorly represented by a single point, raise *Connectors per zone*. The split among connectors is equal (no weights), and ODME requires going back to 1.
* **Contraction.** On by default, it is what makes assignment feasible on networks with hundreds of thousands of arcs, because most OSM nodes have degree 2. It does not change the flow per arc. The `<table>_resumo` summary records `arcos_antes` and `arcos_depois`. With **SUE** the contraction is skipped (log warning).
* **Export GMNS.** Writes `node.csv` and `link.csv` (with the extra columns `volume`, `vc`, `escopo` and `t0`) to `<GeoPackage name>_gmns_<table>`, in WGS84 degrees. The export **includes the link pieces created by the centroid anchors** (ids with a `_p<k>` suffix) and **does not export turn rules**. Capacity is written **per lane**, as GMNS expects. The columns are in [Output fields](../referencia/campos-de-saida.md#12-urban-osm-network-and-gmns-network-tab-4).

Run times on a metropolitan network: see [Methods §5](../referencia/metodos.md#5-performance-envelope-decision-d4); urban GEH calibration: see [Methods §7](../referencia/metodos.md#7-geh-macro-simulation-calibration).

### Assign button

The **Assign** button, located at the bottom of the tab, runs the full process of
graph construction, centroid connection, OD matrix reading, and traffic assignment.
The result is written to the shared output GeoPackage as **`alocacao_bfw`**,
**`alocacao_cfw`**, **`alocacao_fw`**, **`alocacao_msa`**, **`alocacao_sue`**,
or **`alocacao_aon`** (depending on the chosen method) — plus the point layer
**`<table>_movimentos`** when intersections are expanded.

Upon successful completion, the plugin automatically populates and selects the
newly published layer in the *Assignment layer* field of the **Calibration tab**.

### Skim matrix (time and distance between zones)

The **Save skim matrix (time and distance)** option on the **Assignment** tab (unchecked by default) computes the zone × zone impedance matrix at the end of assignment (in both single-class and multiclass modes), writes the non-spatial table **`<table>_skim`** to the output GeoPackage (for example, `alocacao_bfw_skim`, or `alocacao_bfw_base_skim` when a scenario name is set), and loads it into the QGIS project.

Each row corresponds to an ordered pair (`origem`, `destino`), without the diagonal (`origem == destino`), carrying congested time (`tempo_h`), free-flow time (`tempo_livre_h`), distance (`dist_km`, including centroid connectors), and the `alcancavel` reachability flag (`1` or `0`, with `NULL` in the three metrics for unreachable pairs). Under equilibrium methods the costs use the BPR function on the final flows (design hour when the matrix is `veh/day` with factor $K$); under AoN they use free-flow time ($t_0$). The final message reports the table name, total pairs, and how many were unreachable. See the full field specification in [Skim table](../referencia/campos-de-saida.en.md#9-skim-table-tab-4).

!!! warning "Table size: $n \cdot (n - 1)$ rows"
    For $n$ connected zones, the skim table generates exactly **$n \cdot (n - 1)$ rows** (quadratic growth): 100 zones produce 9,900 rows; 500 zones, 249,500 rows; a nationwide zoning such as PNT (~5,576 zones) exceeds **31 million rows**, with substantial impact on runtime, memory, and GeoPackage size. The option is unchecked by default for this reason — enable it only when you need zone-to-zone time and distance matrices.

**How to reread the table as an OD Matrix.** Because `<table>_skim` is a non-spatial long-format table with `origem`, `destino`, and numeric columns (`tempo_h`, `tempo_livre_h`, `dist_km`), it shows up directly in the **Matrix** / **OD matrix** combos of the plugin's other tabs — for example, to inspect times or distances in [Desire lines](linhas-de-desejo.en.md), run a quick check in [AoN (Delaunay)](aon-delaunay.en.md), or reuse it in the **Assignment** tab:

1. Select **`<table>_skim`** in the *Matrix* / *OD matrix* combo.
2. Choose **`origem`** for *Origin* and **`destino`** for *Destination* — zone ids are written as integers whenever numeric, matching tabs that require integer fields.
3. Choose the desired metric (**`tempo_h`**, **`tempo_livre_h`**, or **`dist_km`**) as the value/demand field.

Unreachable pairs carry `NULL` in all three metrics (`alcancavel = 0`): when reread in the **Assignment** tab, those rows are automatically skipped and counted as ignored rows in the final message; for plotting in *Desire Lines* or querying in QGIS, filter by `alcancavel = 1` (and, with many zones, by a single origin zone).

### Select link analysis

The **Select link analysis** button, next to **Assign** on the **Assignment** tab, decomposes the traffic crossing one or more selected arcs (or count posts): it shows which origin–destination pairs those trips come from and which other links in the network they use. The button is enabled when the Assignment-tab inputs are ready **and** a layer is chosen in *Assignment layer* (Calibration tab, auto-populated after clicking *Assign*).

**How to select arcs or posts**

Before clicking **Select link analysis**, select at least one feature using the QGIS selection tool on either layer:

1. **Arcs on the assignment layer** (*Assignment layer*, e.g. `alocacao_bfw`): select one or more directed arcs. Because each travel direction (`fw` and `bw`) is a separate feature, selecting only `fw` isolates one direction; selecting both includes both directions.
2. **Count posts** (*Count posts*, Calibration tab): select one or more points. The plugin snaps each selected post to the network using the same rule as calibration (with the Calibration tab's *Max. snapping distance*), picking all arcs of the nearest link (both directions on two-way links, or the single direction on one-way links).

If features are selected on both layers at the same time, the plugin uses the **posts** when the count-posts layer is the **active layer** in QGIS; otherwise it uses the selected **arcs** on the assignment layer (and falls back to selected posts if no arcs are selected). When multiple arcs or posts are selected — even in series along the same route — the analysis takes the **union** of trips whose path crosses **at least one** selected arc, counting each trip at most once per iteration (**no double counting**).

**Outputs**

The analysis runs with the current Assignment-tab settings (method, iterations, gap tolerance, single-class or multiclass, unit, and factor $K$) and writes three layers to the shared output GeoPackage, loading them into the QGIS project — where `<base>` is the slugified *Assignment layer* name (e.g. `alocacao_bfw` or `alocacao_bfw_base`):

* **`<base>_sl`** (line layer, without centroid connectors): all network arcs with the select-link volume (`volume_sl`), total assigned volume (`volume_total`), percentage share (`pct_sl`), and `selecionado` flag (`1`/`0`). In multiclass mode, it also includes per-class vehicle volumes `vol_sl_<class>` (while `volume_sl` and `volume_total` are in PCE/h).
* **`<base>_sl_matriz`** (non-spatial table, long format): OD submatrix (`origem`, `destino`, `demanda`) containing only pairs with `demanda > 0` that cross at least one selected arc. Because it uses long format, it can be selected directly in the OD matrix combos of the plugin's other tabs.
* **`<base>_sl_desejo`** (straight lines between centroids): desire lines for the pairs in `<base>_sl_matriz`, automatically styled with a 5-class Natural Breaks (Jenks) graduated stroke-width renderer on `demanda`.

The final message reports the method, number of selected arcs, number of OD pairs, total selected demand (`veh` in single-class; `PCE` in multiclass; design hour when the matrix is `veh/day` with factor $K$), and the names of the three written layers. See the full field specification in [Select link analysis](../referencia/campos-de-saida.en.md#10-select-link-analysis-tab-4).

!!! warning "Approximation under equilibrium methods (iteration proportions, not a unique route)"
    In Wardrop user equilibrium (**MSA**, **FW**, **CFW**, and **BFW**), **total arc volumes** are unique, whereas the split across **individual routes** is generally **not unique** when parallel paths share the same equilibrium cost. Select-link analysis replays the exact All-or-Nothing loads recorded across iterations with the algorithm's weights (for a single isolated arc, the submatrix sum matches the arc's total volume and `pct_sl = 100%`), reflecting the **proportions produced by the weighted combination of iterations** — not a unique equilibrium route solution. Furthermore, **with a high gap**, the result reflects that **unconverged state**: ensure tight convergence (such as the default BFW / 500 iterations / gap `0.0001`) before interpreting select-link shares. Under **AoN** (*All-or-Nothing*), there is a single free-flow shortest path per OD pair, so each pair is either completely included or excluded.

### Gravity demand model

The **Demand model (gravity)** group, on the **Assignment** tab right below the *Demand classes* group, projects a new OD matrix for future scenarios: it calibrates an impedance function on the observed matrix, redistributes the demand with a double-constrained balancing and, if requested, feeds back to the assignment. It works on a **single class** only — with rows in the class table the button is disabled and the run refuses with a warning. The theory is in [Gravity demand model](../referencia/metodos.en.md#10-gravity-demand-model).

| Field | What to choose |
|---|---|
| *Impedance function* | Exponential, Power or Gamma |
| *Shape exponent a* | Enabled only for Gamma (default 1.0); only $\beta$ is calibrated |
| *Production field* / *Attraction field* | Numeric fields of the **centroids** layer, in the unit of the OD matrix. Optional: when empty, the margins of the observed matrix are used (base-year reproduction) |
| *Feedback with assignment* | Repeats distribution and assignment (MSA on the matrices) until convergence |
| *Max iterations* / *Tolerance* | Feedback loop parameters (default 10 and 0.01); enabled only with feedback ticked |

The **Run gravity model** button is enabled when the Assignment tab inputs are ready and there are no classes. When clicked, the plugin:

1. assigns the observed matrix (with the $K \cdot D$ factor of the chosen unit, if any) and computes the congested-time skim, with the tab's method;
2. calibrates $\beta$ on the mean travel time of the observed matrix;
3. reads productions and attractions from the fields (or uses the observed margins) and distributes with Furness;
4. if feedback is ticked, repeats distribution and assignment until convergence (the assignment of each iteration uses the same method and factor);
5. writes the non-spatial table **`matriz_od_gravidade`** (`origem`, `destino`, `demanda`) to the output GeoPackage and loads it into the project.

The table comes back **in the same unit as the input matrix** (for example, `veh/day`), even when the assignment uses the peak hour; being a long table, it shows up in the *OD matrix* combos and can be reread and assigned on the same tab. Specification in [Gravity model OD matrix](../referencia/campos-de-saida.en.md#11-gravity-model-od-matrix-tab-4).

The final message reports the function, $\beta$, the observed and modelled mean travel times (in minutes), the Furness iterations, the feedback iterations and convergence (if ticked), the warning that **attractions were scaled** to the total of the productions and the **zones without a reachable pair**. It is a **warning** when calibration, Furness or feedback do not converge; otherwise it is a success message. A production/attraction field with an empty, non-numeric or negative value is an explicit error, not a silent zero.

## Matrices by class (e.g. PNT)

The assignment can handle **several vehicle classes** at once (light and heavy, for example), each with its own demand and its **PCE** (passenger-car equivalent, UCP in Portuguese). The use case is the **PNT** — *Pesquisa Nacional de Tráfego*, the Brazilian National Traffic Survey —, whose matrices come in three classes: `Matriz_L` (light), `Matriz_P_I` and `Matriz_P_II` (heavy), in **vehicles per day (AADT, VMDa)**.

Workflow:

1. **Demand table.** The *OD matrix* layer/table must be in **long format**: one row per origin-destination pair, with the *Origin*, *Destination* columns and **one numeric column per class**. If you have the **wide** matrices (zone × zone, one per class), use the **Import class matrices (XLSX/CSV)…** button ([see below](#importing-class-matrices-pnt-file-format)).
2. **Demand classes group.** An empty table means **single class** (the *Demand* field of the *Assignment* group still applies). With **one or more rows** the assignment is multiclass and the *Demand* field is disabled. Each row has *Field* (the class column), *PCE* (required, greater than zero) and *Heavy* (drives `pct_pesados_mod`). Use **Add class** and **Remove class** to edit the table.
3. **PNT preset button.** Creates the three rows (`Matriz_L`, `Matriz_P_I`, `Matriz_P_II`), matches each *Field* by column name (left empty if the column does not exist), fills the PCE **1, 2 and 2**, ticks *Heavy* on P_I and P_II, sets the unit to *veh/day (AADT)* and the factor **K = 0.10**. All of it can be edited afterwards.
4. **Unit and factor K.** *Matrix unit* has three options: *veh/h (peak hour)* (default, no temporal conversion), *veh/day (AADT)*, and *veh/period (N hours)*. With *veh/day* the **Peak-hour factor K** (`0 < K ≤ 1`) is required; with *veh/period (N hours)* both **Period (N hours)** (`N > 0`) and factor **K** are required. In addition, the optional **Two-way matrix (apply directional split D)** checkbox requires the **Directional factor D** (`0.5 ≤ D ≤ 1`) when ticked. In any of these fields, `0` means "not informed" and blocks the run with a warning. The combined conversion factor is $f = K \cdot D$ (with $K = 1$ for *veh/h* and $D = 1$ when two-way is unchecked), and **all demand (single class or all classes) is multiplied by $f$** before assigning. To compare modelled flows against counts in the matrix unit, the Calibration tab provides the **Use 1/f from matrix unit** button, which fills *Model → count factor* with $1/f$ only on explicit user click.
5. **Assign.** Before running, the plugin warns (and does not run) if a PCE is empty or ≤ 0, if a *Field* is empty or repeated, or if `K`, `N`, or `D` is missing; the warning names the field or row. The final message lists the classes and PCE, the unit and factors ($N$, $K$, $D$), and carries the hint *"for daily counts use calibration factor 1/K = …"* (or *"for counts in the matrix unit use calibration factor 1/f = …"* when $D$ is applied) — the calibration field is **not** changed on its own. With the preset untouched the message cites *"PNT preset (DNIT)"*.

!!! warning "Capacity in PCE/h in multiclass mode"
    Heavy vehicles already enter through the PCE, so the HCM capacity is computed **without the f_HV factor** (heavy-vehicle percentage = 0 in the calculation) and is expressed in **PCE/h**; the heavy-vehicle parameter of these arcs gets `src_pct_veic_pesados = 'multiclasse'`. A capacity **you enter** (capacity field > 0) is also read as **PCE/h** in this mode. Nothing changes in single-class mode.

**Source of the preset values.** The classes follow DNIT (2018), *Síntese do desenvolvimento técnico-científico da metodologia do VMDa*: matrices of the 2016-2017 Pesquisa Nacional de Tráfego (PNT) in Light Vehicles (L), Heavy_I (P_I; trucks and buses with up to 4 axles) and Heavy_II (P_II; trucks with 5 or more axles). The PCE follow DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, item iii: **PCE 1 for light and 2 for heavy vehicles**; since DNIT aggregates P_I and P_II as Heavy, both get 2. **K = 0.10** is the hourly-capacity ÷ daily-capacity ratio of the DNIT (2026) capacity-by-road-type table, where daily capacity = 10 × hourly capacity: it is an **inference from the table, not a declared K**. In the `_resumo` table the provenance of these values is `padrao` (preset) or `usuario` (edited). In the same note DNIT uses **500 iterations** and a **relative gap of 0.0001** for the VMDa assignment, which matches the plugin default of BFW / 500 / 1e-4.

### Importing class matrices (PNT file format)

The **Import class matrices (XLSX/CSV)…** button, in the *Demand classes* group, opens a file chooser and accepts **a single XLSX** or **one or more CSV** files:

* **XLSX**: each **sheet** whose cell A1 is `O/D` is a class (the sheet name is the class name); sheets without `O/D` in A1, such as the centroid register, are ignored. In each sheet **row 1 and column A** carry the zone ids, in the same order; **an empty cell is 0**; values are integers ≥ 0 and the **diagonal** (intrazonal trips) may be non-zero. The 2016-2017 PNT file has the sheets `Centroides` (Node_ID, Centroide, UF), `Matriz_L`, `Matriz_P_I` and `Matriz_P_II`, sparse 5576 × 5576 zone matrices.
* **CSV**: one wide file per class, same layout (`O/D` in the first column); the **file name** (without extension) is the class name; the separator (`;`, tab or `,`) is detected.

What the button does: reads the file (without pandas, streaming), writes the long table **`matriz_od_classes`** (*Origem*, *Destino* and one `Double` column per class, only pairs with demand > 0) to the output GeoPackage, selects it as the *OD matrix* with *Origin*/*Destination* set, and **fills the class table**. If the class names match the PNT preset (`Matriz_L`, `Matriz_P_I`, `Matriz_P_II`), the PCE (1, 2, 2), *Heavy*, the *veh/day (AADT)* unit and K = 0.10 of the preset are applied, with provenance `padrao`; otherwise the PCE is left empty and must be filled in.

The final message reports the classes, the number of pairs, the **total per class** and the **intrazonal total** (the diagonal, which the assignment ignores). Zones missing in some class (treated as 0) and ignored non-numeric cells become a **warning** (yellow), never silent. A negative value or an unreadable file stops the import with an error.

!!! warning "Zone ids must be the centroid ids"
    The PNT zones are the **Node_ID of the DNIT vectorised road network**. The *Centroids* layer must carry that id in the *Traffic id* field, otherwise the pairs do not match and the assignment warns.

**Result.** The assignment layer gains `vol_<class>` (vehicles, one column per class), `volume_ucp` and `pct_pesados_mod`; `volume` becomes the total in **vehicles** and `vc` uses `volume_ucp` ÷ capacity (see [output fields](../referencia/campos-de-saida.md)). GEH calibration keeps working, because it uses the `volume` field (vehicles).

!!! note "ODME with the class table"
    The **Estimate OD matrix (ODME)** button works with the class table filled in: in that case use the *Counts by class (multiclass ODME)* group in the Calibration tab (see [Counts by class](#counts-by-class-multiclass-odme)). ODME also accepts the veh/day unit, with factor K (the estimated matrix comes back in the input unit).

Model details: [Multiclass assignment and factor K](../referencia/metodos.md#9-multiclass-assignment-and-factor-k).

## Calibration tab

The **Calibration** tab compares model assignment flows against observed field
traffic counts (such as PNCT/DNIT monitoring stations), computing the **GEH** statistic
and evaluating macro-simulation fit against normative criteria.

### Calibration inputs

The *Calibration with traffic counts (GEH)* group provides the following settings:

| Field | What to fill in | Description |
|---|---|---|
| *Assignment layer* | Assignment line layer | Layer containing `link_id` and `volume` attributes. Automatically set to the layer generated upon clicking *Assign*. |
| *Count posts* | Point layer | Layer containing the spatial locations of traffic count posts. |
| *Count field* | Numeric field | Attribute column with observed traffic volume (e.g. AADT). |
| *Post id field (optional)* | Identifier field (optional) | Human-readable post identifier. If left empty, the feature `FID` is used. |
| *Max. snapping distance* | Distance in metres (default **200 m**) | Search radius for matching each post to the nearest assigned highway link. |
| *Model → count factor* | Numeric factor (default **1.0000**) | Scaling multiplier applied to assigned volume to match temporal and conceptual units. |

### Spatial post-to-link snapping

To evaluate post counts against assigned flows, the algorithm performs spatial snapping:

1. **Nearest link and both-direction sum**: The assignment layer contains one feature per directed arc (`fw` and `bw`), and segments divided to anchor centroids share the same `link_id`. Since highway traffic counts (such as PNCT AADT) are bidirectional, the plugin finds the nearest link to the post and **sums the volume of all features with the same `link_id` whose distance to the post is within 1 metre of the minimum distance**. This captures both travel directions (`fw` + `bw`) of the same physical segment (and naturally handles one-way roads as a single arc).
2. **Posts without a matching link (`sem_link`)**: If the distance to the nearest highway link exceeds the configured *Max. snapping distance* (default 200 m), the post is considered isolated. It is written to the output layer with `faixa = 'sem_link'` and null (`NULL`) GEH, and is **excluded** from the total count ($n$) evaluated in the DNIT criterion and %RMSE.
3. **Invalid count records**: Records with null, non-numeric, negative, or empty geometry values are excluded from the calculation and reported in the log.

### Model → count factor (Units)

Following the plugin rule that **nothing is assumed silently**, the user must explicitly provide the scaling factor between the matrix unit and the count unit:

* HCM capacity and the assignment matrix are typically expressed in **peak-hour vehicles** (veh/h).
* Highway counts (such as PNCT data series) are commonly published as **Annual Average Daily Traffic (AADT)**.
* If the peak hour represents a fraction $K = 0.10$ of daily traffic ($AADT \approx \text{Peak} / K$), the **Model → count factor** should be set to **$10.0$** ($1 / K$). More generally, when the input uses a conversion factor $f = K \cdot D$ (*veh/day*, *veh/period (N hours)*, and/or *Two-way matrix*), the corresponding factor for counts in the matrix unit is $1 / f$.
* For convenience, the **Use 1/f from matrix unit** button next to the field on the Calibration tab (enabled whenever a unit conversion or two-way split is active) sets **Model → count factor** to $1 / f$ when clicked. **The field only changes on user action** — the plugin never modifies this value automatically when you change the matrix unit or run an assignment.
* The evaluated modeled volume is computed as $M = \text{assigned volume} \times \text{factor}$. The applied factor is recorded in the `fator` attribute of every output feature.

### Calibrate button and interpreting results

The **Calibrate** button at the bottom of the tab executes spatial snapping and GEH calculation, writing the **`calibracao_geh`** point layer to the shared output GeoPackage. The layer is loaded into QGIS and automatically styled with categorized symbols by GEH band:

* **Band A** ($GEH < 5$): green (`#2ca02c`) — excellent calibration;
* **Band B** ($5 \le GEH < 10$): yellow (`#ffff33`) — acceptable fit;
* **Band C** ($10 \le GEH < 12$): orange (`#ff7f00`) — moderate divergence;
* **Band D** ($GEH \ge 12$): red (`#d7191c`) — substantial divergence;
* **Without link** (`sem_link`): grey (`#808080`) — posts located beyond the maximum snapping distance.

Upon completion, the QGIS message bar displays the executive summary:
> `Calibration: N posts (k without a link within X m) — A p% · A+B q% · %RMSE r — DNIT criterion (≥60% A, ≥95% A+B): met (or not met) (factor f)`

The notification is shown in green (*success*) when the official DNIT criterion is met, and in yellow (*warning*) otherwise. In addition, the QGIS **Message Log** (*Desire Lines* tab) lists the 10 posts with the highest GEH values (post, count, modeled, GEH), highlighting priority locations for matrix or network refinements.

### Export calibrated OD matrix button

The **Export calibrated OD matrix** button, next to **Calibrate**, writes the OD matrix already multiplied by the calibration factor.

* **What the calibrated matrix is**: each row of the OD matrix selected in the Assignment tab, with the demand multiplied by the *Model → count factor* from the last successful calibration of the session. The export does **not** estimate a matrix: the result is the matrix × factor (a single global factor). To adjust each cell individually, use the [Estimate OD matrix (ODME)](#od-matrix-estimation-odme) button.
* **Format**: CSV, UTF-8, `,` separator, decimal point, and demand with 4 decimals, in the same long format as the input. The three columns are named exactly as the fields chosen in *Origin*, *Destination*, and *Demand* of the Assignment tab, so the file can be loaded back as the Assignment-tab OD matrix without remapping fields.
* **When it is enabled**: only after a calibration finishes successfully **and** the Assignment tab has an OD matrix with Origin, Destination, and Demand fields chosen.
* **Ignored rows**: rows with null or non-numeric demand are skipped and counted in the success message, which reports the file path, the number of pairs, the factor, and the ignored rows.

!!! warning "With MSA or Frank-Wolfe the volumes are not proportional to demand"
    With the equilibrium methods the assigned volumes are not exactly proportional to demand. Re-run the assignment with the exported matrix to check.

### OD matrix estimation (ODME)

The *OD matrix estimation (ODME)* group and the **Estimate OD matrix (ODME)** button, next to **Calibrate** and **Export calibrated OD matrix**, adjust the OD matrix **cell by cell** so the assigned volumes approach the counts. The method is Spiess's (1990) multiplicative gradient, described in [OD matrix estimation from counts](../referencia/metodos.en.md#75-od-matrix-estimation-from-counts-odme).

* **When it is enabled**: when the Assignment-tab inputs are set (the same conditions as the *Assign* button: network, centroids, OD matrix, Origin/Destination/Demand fields, method, etc.) **and** the count posts layer and count field are set. It does **not** need the *Assignment layer*: ODME rebuilds the network and assigns on its own, using all Assignment-tab settings (AoN/MSA/FW method, iterations, connectors, parameters). To match posts it uses the Calibration tab's *Max. snapping distance* and *Post id field*.
* **Parameters**:

| Field | Range | Default | Description |
|---|---|---|---|
| *Outer iterations (re-assignment)* | 1–50 | 5 | How many times the matrix is re-assigned on the network. |
| *Gradient iterations per assignment* | 1–100 | 10 | Gradient steps with fixed paths, between two assignments. |

* **Model → count factor (D3)**: ODME works in model units. The target of each post is `count / factor`, so the estimated matrix **stays in the same unit as the input matrix**. The GEH in the report still compares modeled × factor against the count. With factor = 1 the factor is transparent; it must be > 0. With the matrix in **veh/day**, factor K is applied on input (the assignment runs in peak hour), the estimated matrix is written back divided by K, and the final message states unit, K and factor (`matrix unit: veh/day (AADT), K = …, factor = …`). For daily counts (AADT) use factor = 1/K (K = 0.10 → factor 10); with veh/day and factor = 1 the message adds the (non-blocking) warning `counts compared as peak-hour volumes (factor 1); for daily counts use 1/K = …`.
* **Excluded posts**: `sem_link` posts, or posts whose arcs are not in the current graph, are left out and counted in the message.
* **Outputs**, in the output GeoPackage:
    * layer **`alocacao_odme`**: assignment with the estimated matrix, with the same fields and style as `alocacao_aon`/`msa`/`fw`; it is auto-selected in the Calibration tab's *Assignment layer* combo;
    * table **`matriz_od_odme`** (no geometry), in long format, with columns named exactly as the Origin/Destination/Demand fields chosen in the Assignment tab. Only matched rows are written: rows with unknown ids or invalid demand are left out and counted in the message.
* **Final message**: `ODME (METHOD): n post(s) (k excluded) in N outer iteration(s) — %RMSE before → after · A x% → y% · A+B ... · trips T0 → T1 (+d%) — DNIT criterion: met/not met`. Green (*success*) if the DNIT criterion is met, yellow (*warning*) otherwise.
* **How to use the result**: select `matriz_od_odme` in the Assignment tab's OD matrix combo (the fields keep the same names), click **Assign**, then **Calibrate** to check the GEH. Also check the total trips variation and the largest cell changes against the original matrix.
* **Difference from the export**: *Export calibrated OD matrix* multiplies the matrix by a single global factor (CSV); ODME adjusts each cell separately.

!!! warning "ODME fits the matrix to the counts"
    Bad or inconsistent counts can distort the structure of the original matrix. Always check total trips and the largest variations before adopting the estimated matrix.

### Counts by class (multiclass ODME)

The *Counts by class (multiclass ODME)* group sits below the ODME group and fits **one matrix per class** to counts by class. Method: [multiclass ODME](../referencia/metodos.en.md#multiclass).

* **When it is enabled**: only in multiclass mode (Assignment-tab class table filled in). In single-class mode ODME keeps using the *Count field*. The **Estimate OD matrix (ODME)** button is enabled when the Assignment-tab inputs are ready, there is a count posts layer and **at least one row** in the table.
* **How to fill it in**: the table has the columns *Count field* (numeric field of the count posts layer) and *Classes* (checkable combo listing the class names from the Assignment tab's class table, i.e. the matrix field names). Use **Add count field** and **Remove**. One row per count field; tick the classes the count covers. **The aggregation is never deduced.**

PNT example (classes `Matriz_L`, `Matriz_P_I`, `Matriz_P_II`):

| Count field | Ticked classes |
|---|---|
| `cont_leves` | `Matriz_L` |
| `cont_pesados` | `Matriz_P_I` + `Matriz_P_II` |
| `cont_total` (optional) | all three |

* **Total row**: it is just a row with all classes ticked. You can tick the total row everywhere: at a post whose finer rows (strict subsets of its classes) together cover all of its classes (e.g. total = light + heavy, or heavy = P_I + P_II), the coarser observation is left out of the fit, so nothing is counted twice; it only appears in the diagnostics (per-row GEH layer) and the final message reports how many posts were left out per row. Where the cover is incomplete, the observation enters the fit normally.
* **Null values**: a post with a null value in a row's field simply produces no observation for that row (logged in the Message Log as `post(s) without a valid value`; not an error).
* **Validation**: the button refuses an empty table, a row without a field, a repeated field, and a row with no class ticked (the message names the row).
* **Unit veh/day**: with the matrix in veh/day, K is applied on input and the estimated matrix comes back divided by K. For daily counts (AADT) use factor = 1/K (K = 0.10 → factor 10). In the PNT case, with AADT: unit veh/day, K = 0.10, factor 10.
* **Outputs**, in the output GeoPackage (fields in [Output fields, section 8](../referencia/campos-de-saida.en.md#8-od-matrix-estimation-odme-tab-4-matriz_od_odme-and-alocacao_odme)):
    * table **`matriz_od_odme_classes`**: `Origem`, `Destino` and one column per class, in the input matrix unit;
    * multiclass layer **`alocacao_odme`** (`vol_<class>`, `volume_ucp`, `pct_pesados_mod`, `volume`; see [Multiclass assignment fields](../referencia/campos-de-saida.en.md#multiclass-assignment-fields)), in peak hour (veh/h) even with a veh/day matrix; it is auto-selected in the *Assignment layer* combo;
    * one point layer **`calibracao_geh_odme_<field>`** per table row (for example `calibracao_geh_odme_cont_pesados`).
* **Final message**: `ODME (METHOD, multiclass): n observation(s) in N outer iteration(s) — <field> (<classes joined by +>): %RMSE before → after · A x% → y%; … — total: %RMSE … · A … · A+B … — trips: <class>: T0 → T1 (+d%), … — DNIT criterion: met/not met; <unit/K/factor notes>; posts without link; ignored matrix rows`. Green if the DNIT criterion **on the total** is met, yellow otherwise. The **Calibrate** button still compares only the total `volume`.
* **How to reuse the matrix**: select `matriz_od_odme_classes` in the Assignment tab's OD matrix combo, with Origin = `Origem` and Destination = `Destino`, keep the class-table rows (the field names are the same) and click **Assign**.

## Scenario comparison

The **Scenarios** tab compares two assignments of the same network — for instance, the current situation and an intervention proposal — and builds a **5-sheet print layout** (A4 landscape). The layout needs QGIS 3.12 or newer; on older versions the comparison layer is still written, but the layout is not built.

**Workflow**

1. In the **Assignment** tab, fill in **Scenario name (optional)**, for example `base`. The output table is then named `alocacao_<method>_<name>` (e.g. `alocacao_fw_base`); without a name it stays `alocacao_<method>`. The name is lower-cased, stripped of accents, and any other character becomes `_`.
2. Click **Assign**. Besides the layer, the plugin writes the `<table>_resumo` table (no geometry) with the scenario's indicators, method, iterations, gap, name and date. The success message now also shows `veh·h` and `veh·km`.
3. Make a **copy of the network** and edit the copy (new link, widening, removal). **Do not change the `link_id`** of links that remain: scenarios are matched by `arc_id` (see [Scenario comparison](../referencia/metodos.en.md#8-scenario-comparison)).
4. Run the assignment again on the copy, with **another scenario name** (e.g. `proposed`) and the same method parameters.
5. Open the **Scenarios** tab. Pick the **Base layer** and the **Proposed layer** (line layers produced by the assignment), optionally the display names (empty = layer name) and the number of rows of sheet 5 (5–40, default 20).
6. Click **Compare and build layout**.

The two layers must be different and carry the assignment-layer fields; otherwise the plugin warns and does nothing. The button writes the `comparacao_<base>_x_<proposed>` table (cut to 60 characters) to the output GeoPackage, loads two layers from it (**Δ volume — …**, styled by volume change, and **LOS change — …**, styled by level-of-service change), creates the **Scenarios — <base> × <proposed>** layout (a layout with the same name is replaced) and opens it in the designer. The final message gives Δveh·h and Δveh·km (with the percentage change), the new and removed links and the layout name.

**The 5 layout sheets** (each with a title, a "Base: … × Proposed: …" subtitle and a footer with the plugin version, the date and "Sheet i/5")

| Sheet | Contents |
|---|---|
| 1. Summary | Indicator table (length, veh·km, veh·h, total delay, average speed, length with v/c > 1, maximum v/c) with base, proposed, Δ and Δ%; length-by-LOS table (A–F); one box per scenario (layer, method, iterations, final gap, arcs) with the count of new and removed links; and notes: volumes are in the OD-matrix unit, differences smaller than the gap are not conclusive, and warnings if the methods differ or one of them is AoN |
| 2. Base × Proposed: v/c | Two side-by-side maps with the **same extent**, showing the v/c (LOS) of each scenario; a single legend, scale bar and north arrow |
| 3. Volume change | Large map of the volume change (proposed − base) in 5 classes, with new links (dashed green) and removed links (dashed grey); legend, scale and north |
| 4. Level-of-service change | Map of the links whose LOS got worse, better or stayed the same, plus a table with the number of arcs and km of each change |
| 5. Largest changes | Table with the links of largest \|Δ volume\|: link, direction, base and proposed volume, Δ, Δ%, base and proposed v/c, LOS base→proposed |

!!! warning "Compare only what is comparable"
    Use the same parameters, the same method and the same OD matrix in both scenarios, and check the final gap on sheet 1: changes smaller than the convergence error are not conclusive. See the limitations in [Scenario comparison](../referencia/metodos.en.md#8-scenario-comparison).

## The result

All layers are saved in the file configured in **Output GeoPackage**:
the assignment layers **`alocacao_bfw`**, **`alocacao_cfw`**, **`alocacao_fw`**, **`alocacao_msa`**, **`alocacao_sue`**, or **`alocacao_aon`** (plus **`<table>_movimentos`** when intersections are expanded and, when the skim option is checked, the non-spatial **`<table>_skim`** table), the select-link outputs (**`<base>_sl`**, **`<base>_sl_matriz`**, and **`<base>_sl_desejo`**), the gravity model table **`matriz_od_gravidade`**, the **`alocacao_odme`** layer, the **`matriz_od_odme`** table (or, in multiclass, the **`matriz_od_odme_classes`** table and the **`calibracao_geh_odme_<field>`** layers, one per count), generated via the *Estimate OD matrix (ODME)* button, the preliminary **`capacidade_hcm`** layer (generated via the *Compute capacity* button), and the **`calibracao_geh`** point layer (generated via the *Calibrate* button).

The arc layers are styled by **`vc`** in fixed classes from A to F (green up to
0.35; thick purple above 1.00). Main assignment fields:

| Field | Meaning |
|---|---|
| `arc_id` / `link_id` / `sentido` | Identification of the directed arc and of the source link (`fw`/`bw`) |
| `tipo` | Arc classification: `link` (original, intact) or `link_dividido` (split to anchor a centroid) |
| `faixas`, `comp_m`, `vel_livre` | Lanes per direction, length in metres, free-flow speed |
| `capacidade` | Capacity per direction in veh/h (HCM or given) |
| `volume` | Volume assigned to the arc |
| `vc` | `volume / capacidade` |
| `los` | **Approximate** level of service, derived from `vc` (the official HCM LOS uses density/average travel speed) |
| `tempo_h`, `atraso_h` | Travel time on the arc and delay over free flow |
| `metodo`, `escopo` | Method used (`bfw`/`cfw`/`fw`/`msa`/`sue`/`aon`/`capacidade`) and `rodoviario` or `urbano` |
| `src_*` | Provenance of each parameter (including `src_capacidade`, `src_tempo_livre`, `src_mao_unica`): `oficial`, `complementar`, `usuario` or `padrao` |

The success message at the end of assignment summarizes pairs assigned,
number of arcs, provenance, count of urban arcs, gap, matrix rows with
unknown ids, and **unreachable** pairs (disconnected network) — see
[Output fields](../referencia/campos-de-saida.md) and
[Troubleshooting](../solucao-de-problemas.md).

!!! warning "The ids must use the same scheme"
    If *Origin*, *Destination* and *Traffic id* do not use the same coding, no
    pair matches and the assignment aborts with a warning. Same trap as in the
    [OD Matrix](matriz-od.md).

**Next step:** [Examples](exemplos.md).
