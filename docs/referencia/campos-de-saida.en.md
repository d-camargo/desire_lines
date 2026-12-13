# Output fields

This page presents the complete technical specification of the attribute fields generated in each of the **Desire Lines** plugin's output vector layers.

---

## 1. Desire Lines Layer (Tab 2)

The **Desire Lines** layer is generated from a join (*JOIN*) between the OD matrix and the traffic zone centroids. Each feature represents a straight vector (line) connecting the origin zone centroid to the destination zone centroid for every OD pair with a flow greater than zero (self-pairs, where origin equals destination, are discarded).

* **Default layer / table name:** `Desire_Lines` (saved in the output GeoPackage or as an in-memory vector layer).
* **Geometry type:** Line (`LineString`).

| Field | Type | Unit | Description |
|---|---|---|---|
| `<campo_origem>` | Text or Integer | - | Identifier of the origin zone of the OD pair (inherited from the field selected in the matrix CSV). |
| `<campo_destino>` | Text or Integer | - | Identifier of the destination zone of the OD pair (inherited from the field selected in the matrix CSV). |
| `<campo_fluxo>` | Decimal (`Double`) | Demand (passengers, veh, etc.) | Demand/trip volume associated with the OD pair. |
| `geometry` | Line (`LineString`) | - | Geometry of the straight line connecting origin to destination. |

!!! note "Layer column names"
    The actual names of the `<campo_origem>`, `<campo_destino>` and `<campo_fluxo>` columns correspond to the names of the fields selected in the *comboboxes* of Tab 2 (e.g. `Origem`, `Destino`, `Passageiros`).

---

## 2. Synthetic AoN Delaunay Assignment Layer (Tab 3)

The **Synthetic AoN Assignment on a Delaunay network** layer contains the line segments resulting from the Delaunay triangulation between the centroids, accumulating the trip flow assigned along the shortest paths (Dijkstra) between all OD pairs.

* **Default layer name:** `aon_flows`
* **Geometry type:** Line (`LineString`)
* **Responsible module:** `aon.py` (`edge_flows_to_layer`)

| Field | Type | Unit | Description |
|---|---|---|---|
| `flow` | Decimal (`Double`) | Demand (veh/h or flow units) | Total traffic volume assigned to the Delaunay network segment. Equals the sum of the flows in both directions of the segment (`flow = flow_ab + flow_ba`). |
| `flow_ab` | Decimal (`Double`) | Demand | Volume assigned in the A -> B direction (from the first to the second vertex of the feature). Generated when the **Split by direction** option is enabled. |
| `flow_ba` | Decimal (`Double`) | Demand | Volume assigned in the B -> A direction (from the second to the first vertex of the feature). Generated when the **Split by direction** option is enabled. |

---

## 3. Network Downloaded from GisBR (Tab 4 — malha_gisbr_<uf>)

Generated upon running the **Download network** command on the Network tab of the highway panel. The network merges the selected official sources (such as DNIT and state DERs), handling duplicate removal, overlap trimming, and topological stitching.

The layer is saved with a **standardized 35-column schema** in technical HCM vocabulary, identical across all Brazilian states (UFs): the 21 original identification and HCM parameter columns plus the 14 corresponding provenance columns (`src_*`).

* **Default layer / table name:** `malha_gisbr_<uf>` (e.g. `malha_gisbr_sp`, `malha_gisbr_mg`), saved in the shared output GeoPackage.
* **Geometry Type:** Line (`LineString`).
* **Responsible Modules:** `traffic/malha_gisbr.py` and `traffic/oficiais.py`.

The 14 operational HCM fields **never come as `NULL`**: where the official source actually provides the data, the value is recorded and the source column receives `src_<p> = 'oficial'`. Where the source lacks the data, the field is populated with the corresponding default value (road-class default or residual catalogue fallback) and recorded with `src_<p> = 'padrao'`.

### Specification of the 35 Standard Columns

| Field | Type | Unit | Description |
|---|---|---|---|
| `fonte` | Text (`String`) | - | Source database identifier in GisBR (e.g. `dnit_snv`, `der_sp_rodovias`). |
| `ajuste` | Text (`String`) | - | Geometric merge processing status: empty (intact original), `aparada` (overlap trimmed), `costurada` (snapped end), or `aparada+costurada`. |
| `rodovia` | Text (`String`) | - | Highway code or designation (e.g. `BR-116`, `SP 095`). |
| `codigo_trecho` | Text (`String`) | - | Unique segment/sub-segment identifier in the official inventory. |
| `km_ini` | Decimal (`Real`) | km | Start kilometre of the highway segment in official chainage. |
| `km_fim` | Decimal (`Real`) | km | End kilometre of the highway segment in official chainage. |
| `administracao` | Text (`String`) | - | Administrative authority / concession status (e.g. state, federal, concessionaire). |
| `tipo_segmento` | Text (`String`) | - | HCM segment typology: `pista_dupla`, `2_faixas`, etc. |
| `lanes` | Integer (`Integer`) | lanes | Number of travel lanes per direction. |
| `pavimentado` | Integer (`Integer`) | 0/1 | Pavement flag: `1` for paved, `0` for unpaved. |
| `urbano` | Integer (`Integer`) | 0/1 | Urban crossing flag: `1` for urban crossing, `0` for rural/intercity. |
| `largura_faixa` | Decimal (`Real`) | m | Average travel lane width in metres. |
| `largura_acostamento` | Decimal (`Real`) | m | Average shoulder width in metres. |
| `terreno` | Text (`String`) | - | Terrain classification (`plano`, `ondulado`, `montanhoso`). |
| `pct_veic_pesados` | Decimal (`Real`) | % | Percentage of heavy vehicles (trucks and buses). |
| `vel_livre` | Decimal (`Real`) | km/h | Free-flow speed (*Free-Flow Speed* - FFS). |
| `phf` | Decimal (`Real`) | - | Peak Hour Factor (*Peak Hour Factor*). |
| `pct_no_passing` | Decimal (`Real`) | % | Percentage of length with no-passing markings. |
| `access_density` | Decimal (`Real`) | accesses/km | Access density per kilometre. |
| `directional_split` | Decimal (`Real`) | % | Directional split of traffic. |
| `mao_unica` | Integer (`Integer`) | 0/1 | Traffic directionality: `1` for one-way in geometry direction, `0` for two-way. |
| `src_tipo_segmento` | Text (`String`) | - | Origin of `tipo_segmento`: `oficial` (from source) or `padrao` (default value). |
| `src_lanes` | Text (`String`) | - | Origin of `lanes`: `oficial` or `padrao`. |
| `src_pavimentado` | Text (`String`) | - | Origin of `pavimentado`: `oficial` or `padrao`. |
| `src_urbano` | Text (`String`) | - | Origin of `urbano`: `oficial` or `padrao`. |
| `src_largura_faixa` | Text (`String`) | - | Origin of `largura_faixa`: `oficial` or `padrao`. |
| `src_largura_acostamento` | Text (`String`) | - | Origin of `largura_acostamento`: `oficial` or `padrao`. |
| `src_terreno` | Text (`String`) | - | Origin of `terreno`: `oficial` or `padrao`. |
| `src_pct_veic_pesados` | Text (`String`) | - | Origin of `pct_veic_pesados`: `oficial` or `padrao`. |
| `src_vel_livre` | Text (`String`) | - | Origin of `vel_livre`: `oficial` or `padrao`. |
| `src_phf` | Text (`String`) | - | Origin of `phf`: `oficial` or `padrao`. |
| `src_pct_no_passing` | Text (`String`) | - | Origin of `pct_no_passing`: `oficial` or `padrao`. |
| `src_access_density` | Text (`String`) | - | Origin of `access_density`: `oficial` or `padrao`. |
| `src_directional_split` | Text (`String`) | - | Origin of `directional_split`: `oficial` or `padrao`. |
| `src_mao_unica` | Text (`String`) | - | Origin of `mao_unica`: `oficial` or `padrao`. |

### Official Attributes vs. Default Values (DNIT and DER-SP)

When merging official databases, only attributes actually present in the source dataset receive `oficial` provenance. The remaining HCM parameters are filled with standard default values and marked as `padrao`, ensuring that **no HCM field comes as `NULL`**:

| HCM Parameter | DNIT SNV (`dnit_snv`) | DER-SP (`der_sp_rodovias`) | Provenance in downloaded layer |
|---|:---:|:---:|---|
| `tipo_segmento` | Official (`Superficie_Federal`) | Official (`TipoPista`) | `src_tipo_segmento = 'oficial'` |
| `pavimentado` | Official (`Superficie_Federal`) | Official (`TipoPista`) | `src_pavimentado = 'oficial'` |
| `urbano` | Absent (default `0` / rural) | Official (`PerimetroU`) | `src_urbano = 'oficial'` in DER-SP; `'padrao'` in DNIT |
| Other 11 parameters* | Absent (default value) | Absent (default value) | `src_<p> = 'padrao'` |

*\* The other 11 parameters are: `lanes`, `largura_faixa`, `largura_acostamento`, `terreno`, `pct_veic_pesados`, `vel_livre`, `phf`, `pct_no_passing`, `access_density`, `directional_split`, and `mao_unica`.*

### Official Identification Mapping Table (D2c)

For each supported official source, `traffic/oficiais.py` translates agency-specific fields into the standardized identification columns:

| Standard field | Type | DNIT (`dnit_snv`) | DER-SP (`der_sp_rodovias`) |
|---|---|---|---|
| `rodovia` | String | `Codigo_BR` | `Rodovia` |
| `codigo_trecho` | String | `Codigo_SNV` | `Subtrecho` |
| `km_ini` | Real | `Quilometragem_Inicio` | `KmInicial` |
| `km_fim` | Real | `Quilometragem_Fim` | `KmFinal` |
| `administracao` | String | `Administracao` | `Administra` |

State sources without pre-configured cadastral mapping leave identification columns as null (`NULL`), while operational capacity translation rules remain fully active.

!!! warning "Raw agency attributes are not included in the standardized layer"
    Raw attributes specific to individual sources (which previously generated dozens of sparse, unaligned columns) **are no longer present** in the downloaded layer. Full traceability and linkage back to the agency's official dataset are guaranteed through the composite key: **`fonte` + `codigo_trecho` + `km_ini` / `km_fim`**.

---

## 4. HCM Capacity Layer (Tab 4 — Pre-assignment)

Generated when you run the **Compute capacity** command on the Capacity tab of the highway panel. It contains the processed and simplified road network with capacities computed according to the HCM 6th Edition procedures (Chapters 12 and 15), before any demand is assigned to it.

* **Default layer name:** `capacidade_hcm`
* **Geometry type:** Line (`LineString`)
* **Responsible module:** `traffic/outputs.py` (`flows_to_layer`)

It has exactly the same fields as described in the section below (Assignment on Real Highways), but with the following pre-assignment default values:

* `volume = 0.0`
* `vc = 0.0`
* `los = 'A'`
* `tempo_h = t0 / 60` (free-flow time; `t0` is in minutes, `tempo_h` in hours)
* `atraso_h = 0.0`
* `metodo = 'capacidade'`

---

## 5. Assignment on Real Highways Layer (Tab 4 — AoN / MSA / FW)

Generated after running the assignment of the OD matrix demand onto the real highway network (SNV/DER) with the **Assign** command.

* **Default layer name:** `alocacao_aon` (for All-or-Nothing), `alocacao_msa` (for MSA equilibrium) or `alocacao_fw` (for Frank-Wolfe equilibrium).
* **Geometry type:** Line (`LineString`)
* **Responsible module:** `traffic/outputs.py` (`flows_to_layer`)

### Main Traffic and Performance Attributes

| Field | Type | Unit | Description |
|---|---|---|---|
| `arc_id` | Text (`String`) | - | Unique identifier of the directed arc in the graph (e.g. `('link101', 'fw')` or `('link101', 'bw')`). |
| `link_id` | Integer (`Integer64`) or Text (`String`) | - | Identifier of the original segment/link of the input road network (e.g. SNV/DER segment code). It is **Integer (`Integer64`)** when the source id is numeric (the default, the feature FID) and Text (`String`) when the *Link id field* has non-numeric values. |
| `sentido` | Text (`String`) | - | Travel direction of the arc: `fw` (*forward* — same as the geometry orientation) or `bw` (*backward* — opposite to the geometry). |
| `faixas` | Integer (`Int`) | lanes | Number of travel lanes available per direction on the segment. |
| `comp_m` | Decimal (`Double`) | m | Actual length of the road segment in metres. |
| `vel_livre` | Decimal (`Double`) | km/h | Free-flow speed (FFS) used in the calculation. |
| `capacidade` | Decimal (`Double`) | veh/h | Maximum theoretical per-direction capacity computed according to the HCM 6th Edition. |
| `volume` | Decimal (`Double`) | veh/h | Total traffic volume assigned to the arc after the assignment model is solved. |
| `vc` | Decimal (`Double`) | dimensionless | Volume/capacity ratio of the arc (`v/c = volume / capacidade`). |
| `los` | Text (`String`) | - | Operational Level of Service of the segment, from `A` to `F`, derived from the `v/c` indicator. |
| `tempo_h` | Decimal (`Double`) | h | Total travel time on the segment under the assigned flow, determined by the BPR performance function (`t = t0 * [1 + alfa * (v/c) ^ beta]`), computed in minutes and written in hours (`tempo_h = t / 60`). |
| `atraso_h` | Decimal (`Double`) | h | Per-segment delay caused by congestion relative to free-flow time (`tempo_h - t0 / 60`), never negative (`max(0, …)`). |
| `metodo` | Text (`String`) | - | Assignment algorithm used: `aon` (*All-or-Nothing*), `msa` (*Method of Successive Averages equilibrium*) or `fw` (*Frank-Wolfe equilibrium*). |
| `escopo` | Text (`String`) | - | Territorial scope classification: `rodoviario` (rural/intercity highway with HCM capacity) or `urbano` (urban crossing kept in the network without capacity recalculation). |

---

### HCM Parameter Provenance Fields (`src_*`)

To meet the principle of full data transparency (**Rule D7 — "Nothing is assumed silently"**), the output layer includes 18 additional fields indicating the exact provenance of each operational and capacity parameter used in the calculation.

The `src_*` fields can take one of four possible values:

* **`oficial`**: The parameter was read directly from an attribute that exists in the input highway layer (through field mapping in the UI, a candidate-name lookup, or official translated attributes).
* **`complementar`**: The parameter was obtained from a matching feature in a **complementary layer** spatially snapped by proximity (Decisions D4 and D6).
* **`usuario`**: The parameter was entered or overridden manually by the user in the plugin interface (parameter fixed via *Fix* or entered in *Value where there is no data*).
* **`padrao`**: The parameter was not in the input layer nor in the complementary layer and the plugin applied the road-class default or residual DNIT/HCM catalogue default.

| Provenance field | Associated parameter | Description |
|---|---|---|
| `src_tipo_segmento` | `tipo_segmento` | Provenance of the segment type (`2_faixas`, `multipista`, `freeway`). |
| `src_lanes` | `lanes` | Provenance of the number of lanes per direction. |
| `src_pavimentado` | `pavimentado` | Provenance of the paved-surface indicator. |
| `src_urbano` | `urbano` | Provenance of the urban-crossing flag. |
| `src_largura_faixa` | `largura_faixa` | Provenance of the lane width (m). |
| `src_largura_acostamento` | `largura_acostamento` | Provenance of the shoulder width (m). |
| `src_terreno` | `terreno` | Provenance of the terrain type (flat, rolling, mountainous). |
| `src_pct_veic_pesados` | `pct_veic_pesados` | Provenance of the percentage of heavy vehicles (trucks and buses). |
| `src_vel_livre` | `vel_livre` | Provenance of the free-flow speed (km/h). |
| `src_phf` | `phf` | Provenance of the Peak Hour Factor. |
| `src_pct_no_passing` | `pct_no_passing` | Provenance of the percentage of the segment with a passing prohibition. |
| `src_access_density` | `access_density` | Provenance of the access density per kilometre (accesses/km). |
| `src_directional_split` | `directional_split` | Provenance of the directional distribution of traffic (e.g. 50/50, 60/40). |
| `src_bpr_alpha` | `bpr_alpha` | Provenance of the `alfa` parameter of the BPR impedance equation. |
| `src_bpr_beta` | `bpr_beta` | Provenance of the `beta` parameter of the BPR impedance equation. |
| `src_capacidade` | `capacidade` | Provenance of the per-direction capacity supplied (`oficial`, `complementar`, `usuario` or `padrao`). |
| `src_tempo_livre` | `tempo_livre` | Provenance of the free-flow time supplied (`oficial`, `complementar`, `usuario` or `padrao`). |
| `src_mao_unica` | `mao_unica` | Provenance of the one-way flag (`oficial`, `complementar`, `usuario` or `padrao`). |

---

### Multiclass assignment fields

When the assignment uses the *Demand classes* table, the layer gains, after `escopo`:

| Field | Type | Unit | Description |
|---|---|---|---|
| `vol_<class>` | Decimal (`Double`) | veh/h | Class volume on the arc, in vehicles (one column per class; the name is the class field name lowercased, without accents and with `_`, e.g. `vol_matriz_p_i`). |
| `volume_ucp` | Decimal (`Double`) | PCE/h | Total flow in PCE, $\sum_c PCE_c \cdot vol_c$. |
| `pct_pesados_mod` | Decimal (`Double`) | % | $100 \cdot \sum vol_{heavy} / \sum vol$; empty (`NULL`) if the total volume is 0. |

In this mode `volume` is the total in **vehicles**, `vc = volume_ucp / capacity` (capacity in PCE/h in hourly mode or PCE/day in daily mode) and `tempo_h`/`atraso_h` use the BPR with `volume_ucp`. The `<layer>_resumo` table always records `unidade_capacidade` (in the `texto` column: `'hora'` in hourly mode or `'dia'` in daily mode) and carries the extra unit and conversion rows — also written in single-class mode whenever an input conversion or daily capacity is active — `unidade_matriz`, `periodo_h` (duration $N$ in hours, when `veh/period`), `fator_k` (when the matrix is `veh/day` or `veh/period` **with capacity in `veh/h`**; **absent**, along with `fator_k_origem`, in daily mode `unidade_capacidade = 'dia'`), `fator_d` (directional factor $D$, when two-way matrix is ticked), and `fator_conversao` (combined factor $f = K \cdot D$, or $D$ alone in daily mode), in addition to `classes` (`name:pce;…`) and the provenance `ucp_origem`/`fator_k_origem` (`padrao` from the preset or `usuario`).

## 6. v/c Graduated Symbology and Style

The highway assignment output layers (`alocacao_aon`, `alocacao_msa` and `alocacao_fw`) are automatically configured with a native QGIS graduated symbology renderer (`QgsGraduatedSymbolRenderer`) applied to the **`vc`** field.

The style uses an intuitive 6-class colour scale (from dark green to purple) accompanied by increasing line width:

| Level of Service | `v/c` range | Hex colour | Width (mm) | Operating condition |
|:---:|:---:|:---:|:---:|---|
| **LOS A** | `v/c <= 0.35` | `#1a9641` | 0.6 mm | **Free flow:** Excellent condition, no restriction on manoeuvring. |
| **LOS B** | `0.35 < v/c <= 0.55` | `#a6d96a` | 0.8 mm | **Stable flow:** Slight increase in density, speeds maintained. |
| **LOS C** | `0.55 < v/c <= 0.75` | `#ffffbf` | 1.0 mm | **Restricted flow:** Reduced freedom to manoeuvre, speed influenced by traffic. |
| **LOS D** | `0.75 < v/c <= 0.90` | `#fdae61` | 1.2 mm | **Approaching unstable flow:** High density, small disturbances cause delays. |
| **LOS E** | `0.90 < v/c <= 1.00` | `#d7191c` | 1.5 mm | **Capacity:** Operation at the operational limit, highly unstable flow. |
| **LOS F** | `v/c > 1.00` | `#7b3294` | 2.0 mm | **Oversaturation:** Demand exceeds theoretical capacity; queues and congestion form. |

!!! warning "LOS as an operational approximation"
    The Level of Service assigned in the `los` field and in the automatic symbology is an **approximation derived from the `v/c` indicator**. The official HCM 6th Edition procedure defines LOS through specific performance measures: *Percent Time-Spent-Following (PTSF)* and *Average Travel Speed (ATS)* for two-lane highways (Chapter 15), or vehicle density per kilometre per lane for multilane highways and freeways (Chapter 12).

---

## 7. GEH Calibration with Counts Layer (Tab 4 — calibracao_geh)

Generated upon running the **Calibrate** command on the Calibration tab of the highway panel, comparing assigned flows on the road network against observed data from a traffic count layer (e.g. PNCT/DNIT monitoring stations).

* **Default layer / table name:** `calibracao_geh` (saved in the shared output GeoPackage).
* **Geometry Type:** Point (`Point`).
* **Responsible Modules:** `traffic/outputs.py` (`calibration_to_layer`), `traffic/counts.py` (`casar_postos`), `traffic/calibration.py` (`geh`, `faixa_geh`, `resumo`).

### Layer Attribute Specification

| Field | Type | Unit | Description |
|---|---|---|---|
| `posto` | Text (`String`) | - | Identifier of the count post (inherited from the field mapped in the UI or feature FID). |
| `contagem` | Decimal (`Double`) | veh | Field-observed traffic volume (e.g. AADT). |
| `modelado` | Decimal (`Double`) | veh | Consolidated modeled volume on the nearest link (both directions summed, if applicable) multiplied by the scale factor (`volume × factor`). |
| `fator` | Decimal (`Double`) | dimensionless | Scaling multiplier applied to equalize model and count units (e.g. 10.0 to convert peak hour to AADT with $K = 0.10$). |
| `dif` | Decimal (`Double`) | veh | Signed absolute difference between modeled and counted volume ($M - C$). |
| `dif_pct` | Decimal (`Double`) | % | Percentage difference relative to count ($100 \times (M - C) / C$). Null when count is zero. |
| `geh` | Decimal (`Double`) | dimensionless | Computed GEH statistic for the post ($GEH = \sqrt{2(M - C)^2 / (M + C)}$). Null if post has no matching road link. |
| `faixa` | Text (`String`) | - | Normative calibration band: `A` ($GEH < 5$), `B` ($5 \le GEH < 10$), `C` ($10 \le GEH < 12$), `D` ($GEH \ge 12$), or `sem_link` (post located beyond maximum snapping distance). |
| `link_id` | Text (`String`) | - | Identifier of the nearest road link to which the post was matched. Null when `faixa = 'sem_link'`. |
| `dist_m` | Decimal (`Double`) | m | Euclidean distance in metres between count post and matched road link. Null when `faixa = 'sem_link'`. |

---

### Symbology and Categorized Style by GEH Band

The `calibracao_geh` point layer is automatically styled with a native QGIS categorized symbol renderer (`QgsCategorizedSymbolRenderer`) applied to the **`faixa`** field, enabling immediate visual distinction between well-fitted locations and severe divergences:

| Category | GEH Band | Hex Colour | Symbol | Meaning |
|:---:|:---:|:---:|:---:|---|
| **A** | `GEH < 5` | `#2ca02c` | Green circle (3.0 mm) | **Excellent calibration**: close match between model and count. |
| **B** | `5 <= GEH < 10` | `#ffff33` | Yellow circle (3.0 mm) | **Acceptable fit**: within macro-simulation tolerance. |
| **C** | `10 <= GEH < 12` | `#ff7f00` | Orange circle (3.0 mm) | **Moderate divergence**: warning for checking local parameters. |
| **D** | `GEH >= 12` | `#d7191c` | Red circle (3.0 mm) | **Severe divergence**: priority location for calibration review. |
| **sem_link** | No link | `#808080` | Grey circle (3.0 mm) | **Unmatched**: post beyond the configured maximum snapping distance. |

---

## 8. OD Matrix Estimation — ODME (Tab 4 — matriz_od_odme and alocacao_odme)

Generated by the **Estimate OD matrix (ODME)** button in the Calibration tab. See the [guide](../guias/alocacao-rodovias.en.md#od-matrix-estimation-odme) and the [method](metodos.en.md#75-od-matrix-estimation-from-counts-odme). In multiclass mode (counts by class) the button also writes the `matriz_od_odme_classes` table and the `calibracao_geh_odme_<field>` layers; see the [guide](../guias/alocacao-rodovias.en.md#counts-by-class-multiclass-odme) and the [method](metodos.en.md#multiclass).

### Table `matriz_od_odme`

* **Geometry type:** none (table, long format), saved in the output GeoPackage.
* **Rows:** matched pairs only; rows with unknown ids or invalid demand are left out and counted in the message.

| Field | Type | Description |
|---|---|---|
| *Origin* | Copied from the input layer | Column with the **same name** as the Origin field chosen in the Assignment tab. |
| *Destination* | Copied from the input layer | Column with the **same name** as the Destination field chosen in the Assignment tab. |
| *Demand* | Decimal (`Double`) | Column with the **same name** as the Demand field chosen in the Assignment tab; estimated demand, in the same unit as the input matrix. |

Since it keeps the field names, the table can be selected directly as the OD matrix in the Assignment tab.

### Layer `alocacao_odme`

Assignment with the estimated matrix: same geometry (`LineString`), same fields and same `vc`-graduated style as [section 5](#5-assignment-on-real-highways-layer-tab-4-aon-msa-fw). The `metodo` field records the assignment method used.

In multiclass mode, `alocacao_odme` has the fields of the [multiclass assignment](#multiclass-assignment-fields): `vol_<class>` (one column per class), `volume_ucp`, `pct_pesados_mod` and `volume` (total in vehicles). Volumes are **peak hour** (veh/h), even when the matrix is veh/day. It is auto-selected in the Calibration tab's *Assignment layer* combo.

### Table `matriz_od_odme_classes`

* **Geometry type:** none (table), saved in the output GeoPackage. Same format as `matriz_od_classes`.
* **Rows:** matched pairs only; ignored rows are counted in the message.

| Field | Type | Description |
|---|---|---|
| `Origem` | Copied from the input layer | Origin zone id. |
| `Destino` | Copied from the input layer | Destination zone id. |
| `<class>` (one column per class) | Decimal (`Double`) | Estimated demand of the class, with the **same name** as the class field (for example `Matriz_L`), in the input matrix unit (divided by K if veh/day). |

To reuse it: in the Assignment tab, select the table in the OD matrix combo, with Origin = `Origem` and Destination = `Destino`, keep the class-table rows (same field names) and click **Assign**.

### Layers `calibracao_geh_odme_<field>`

One point layer per row of the *Counts by class* table, with the **same fields and the same GEH style** as [section 7](#7-geh-calibration-with-counts-layer-tab-4-calibracao_geh). `<field>` is the *slug* of the count field name: lowercase, no accents, every character outside `[a-z0-9]` becomes `_`, no repeated or edge `_`, at most 30 characters; if empty, `contagem` is used; collisions get `_2`, `_3`. Example: `calibracao_geh_odme_cont_pesados`.

* `contagem`: that field's count.
* `modelado`: observation volume after ODME (sum of the row's classes on the post arcs, both directions) × factor.
* Posts without a link appear with `faixa = 'sem_link'`, null `geh` and `modelado` 0.

---

## 9. Skim table (Tab 4)

Generated alongside the assignment when **Save skim matrix (time and distance)** is checked in the **Assignment** tab (works in both single-class and multiclass modes). See the [guide](../guias/alocacao-rodovias.en.md#skim-matrix-time-and-distance-between-zones).

* **Default table name:** `<table>_skim`, where `<table>` is the generated assignment layer name (e.g. `alocacao_bfw_skim`, `alocacao_aon_skim`, or `alocacao_bfw_<scenario>_skim` when a scenario name is set), written to the shared output GeoPackage and loaded into the QGIS project.
* **Geometry type:** none (table, long format).
* **Responsible modules:** `traffic/skims.py` (`custos_equilibrio`, `calcular_skims`) and `traffic/outputs.py` (`skims_to_layer`).
* **Rows:** all ordered origin–destination pairs among the $n$ zones, **without the diagonal** (`origem == destino` is omitted), totalling $n \cdot (n - 1)$ rows.

| Field | Type | Unit | Description |
|---|---|---|---|
| `origem` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Origin zone identifier. `Int` when all ids fit in 32-bit integers, `Integer64` when any integer exceeds 32 bits, and `String` for text or mixed ids. |
| `destino` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Destination zone identifier (same type as `origem`). |
| `tempo_h` | Decimal (`Double`) | h | Total travel time along the shortest path between `origem` and `destino`, evaluated on the final arc costs. `NULL` when the pair is unreachable. |
| `tempo_livre_h` | Decimal (`Double`) | h | Free-flow travel time accumulated along the same shortest path ($\sum t_0 / 60$). `NULL` when the pair is unreachable. |
| `dist_km` | Decimal (`Double`) | km | Distance travelled along the same shortest path ($\sum \text{length} / 1000$), **including the origin and destination centroid connectors**. `NULL` when the pair is unreachable. |
| `alcancavel` | Integer (`Int`) | 0/1 | Reachability flag: `1` if a path exists in the graph between `origem` and `destino`; `0` if the pair is unreachable (disconnected network or zone without a connector). |

### Calculation rules

* **Unreachable pairs:** written with `NULL` in `tempo_h`, `tempo_livre_h`, and `dist_km`, and `alcancavel = 0`.
* **Diagonal omitted:** self-pairs (`origem == destino`) are not written to the table.
* **Connectors included in distance and times:** the shortest path is computed between the virtual centroid nodes, so `dist_km` (as well as `tempo_h` and `tempo_livre_h`) includes the length of the origin and destination connectors.
* **Arc costs:** for equilibrium methods (**MSA**, **FW**, **CFW**, and **BFW**), `tempo_h` uses the **BPR function evaluated on the final assigned flows** (total PCE flows in multiclass mode) with the per-arc resolved $\alpha$ and $\beta$ parameters; for **AoN** (*All-or-Nothing*), capacity does not feed back into cost and the arc cost is **free-flow time ($t_0$)**, so `tempo_h = tempo_livre_h`.
* **Design hour with a `veh/day` matrix (factor $K$):** when the OD matrix is given in `veh/day (AADT)`, demand is multiplied by factor $K$ before assignment; the final flows and congested skim times (`tempo_h`) therefore represent the **design hour (peak hour)**.

---

## 10. Select link analysis (Tab 4)

Generated by the **Select link analysis** button on the **Assignment** tab (works in both single-class and multiclass modes). See the [guide](../guias/alocacao-rodovias.en.md#select-link-analysis).

Running the analysis writes three layers to the shared output GeoPackage and loads them into the QGIS project, using the `<base>` prefix derived from the *Assignment layer* name (lowercased, stripped of accents, with `_`, up to 50 characters; fallback `alocacao_<method>` or `alocacao_<method>_<scenario>`), for example `alocacao_bfw_sl`, `alocacao_bfw_sl_matriz`, and `alocacao_bfw_sl_desejo`.

* **Responsible modules:** `traffic/selectlink.py` (`analisar`), `traffic/outputs.py` (`select_link_to_layer`, `select_link_matrix_to_layer`, `desire_lines_to_layer`), and `ui_common.py` (`apply_desire_lines_style`).

### Layer `<base>_sl`

* **Geometry type:** Line (`LineString`), in the assignment's metric CRS. Centroid connectors are omitted.
* **Features:** all directed road arcs of the assigned network.

| Field | Type | Unit | Description |
|---|---|---|---|
| `arc_id` | Text (`String`) | - | Unique identifier of the directed arc in the graph (e.g. `('link101', 'fw')`). |
| `link_id` | Integer (`Integer64`) or Text (`String`) | - | Original road-network link identifier (`Integer64` when all published ids are numeric; `String` otherwise). |
| `sentido` | Text (`String`) | - | Arc direction: `fw` (same orientation as geometry) or `bw` (reverse). |
| `comp_m` | Decimal (`Double`) | m | Actual road segment length in metres. |
| `escopo` | Text (`String`) | - | Territorial scope classification: `rodoviario` or `urbano`. |
| `volume_sl` | Decimal (`Double`) | veh/h or PCE/h | Arc volume belonging to trips that cross at least one selected arc (`veh/h` in single-class; total `PCE/h` in multiclass; design hour when the matrix is `veh/day` with factor $K$). |
| `volume_total` | Decimal (`Double`) | veh/h or PCE/h | Total assigned volume on the arc (`veh/h` in single-class; total `PCE/h` in multiclass). |
| `pct_sl` | Decimal (`Double`) | % | Percentage share of select-link flow out of total arc volume (`100 × volume_sl / volume_total`). `NULL` when `volume_total <= 0`. |
| `selecionado` | Integer (`Int`) | 0/1 | Selection flag: `1` if the arc belongs to the selected set; `0` otherwise. |
| `vol_sl_<class>` *(multiclass)* | Decimal (`Double`) | veh/h | Present in multiclass assignment only: one column per class (in the order of the *Demand classes* table, using the same *slug* rule as `vol_<class>`, e.g. `vol_sl_matriz_l`, `vol_sl_matriz_p_i`) carrying the class's select-link volume in vehicles. |

### Table `<base>_sl_matriz`

* **Geometry type:** none (table, long format).
* **Rows:** only ordered `(origem, destino)` pairs with `demanda > 0` whose trips cross at least one selected arc, sorted by `(origem, destino)`. With multiple selected arcs (including arcs in series along the same route), each trip is counted at most once per iteration (no double counting).

| Field | Type | Unit | Description |
|---|---|---|---|
| `origem` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Origin zone identifier (`Int` when all ids fit in 32-bit integers, `Integer64` when any integer exceeds 32 bits, and `String` for text or mixed ids). |
| `destino` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Destination zone identifier (same type as `origem`). |
| `demanda` | Decimal (`Double`) | veh/h or PCE/h | Share of the OD pair's demand that crosses at least one selected arc (`veh/h` in single-class; total `PCE/h` in multiclass; design hour when the matrix is `veh/day` with factor $K$). |

### Layer `<base>_sl_desejo`

* **Geometry type:** Line (`LineString`), in the assignment's metric CRS — straight line connecting the origin zone centroid to the destination zone centroid for each pair in `<base>_sl_matriz` (pairs missing a valid origin or destination centroid point are skipped).
* **Symbology:** automatically styled with a stroke-width graduated renderer (`QgsGraduatedSymbolRenderer`, `GraduatedSize`, `0.2` to `3.0 mm`) in **5 classes** using Natural Breaks (*Jenks*) on the `demanda` field (when the layer has features).

| Field | Type | Unit | Description |
|---|---|---|---|
| `origem` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Origin zone identifier (same type as `<base>_sl_matriz`). |
| `destino` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Destination zone identifier (same type as `origem`). |
| `demanda` | Decimal (`Double`) | veh/h or PCE/h | Select-link demand of the OD pair (same value and unit as `<base>_sl_matriz`). |

---

## 11. Gravity model OD matrix (Tab 4)

Generated by the **Run gravity model** button on the **Assignment** tab (single class only). See the [guide](../guias/alocacao-rodovias.en.md#gravity-demand-model).

* **Table name:** `matriz_od_gravidade`, written to the shared output GeoPackage and loaded into the QGIS project (a new run overwrites the table).
* **Geometry type:** none (table, long format).
* **Responsible modules:** `traffic/demand.py` (`calibrar`, `distribuir`, `realimentar`) and `traffic/outputs.py` (`gravity_matrix_to_layer`).
* **Rows:** the ordered origin–destination pairs with positive demand (no diagonal).

| Field | Type | Unit | Description |
|---|---|---|---|
| `origem` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Origin zone identifier (same typing as the other OD tables). |
| `destino` | Integer (`Int` / `Integer64`) or Text (`String`) | - | Destination zone identifier. |
| `demanda` | Decimal (`Double`) | **same as the input matrix** | Distributed demand of the pair. It is not converted to the peak hour: if the input is `veh/day`, the output is `veh/day`. |

Being in long format, the table can be selected directly in the *OD matrix* combos of the plugin's other tabs.

---

## 12. Urban OSM network and GMNS network (Tab 4)

Layers and files of the urban scope: the network downloaded from OSM (`malha_osm_*`), the network and rules imported from a GMNS folder (`malha_gmns_*`, `regras_gmns_*`), the new assignment summary rows and the GMNS export folder. In the *Macro-simulation (Urban)* panel they all carry the `urb_` prefix (for example `urb_malha_osm_*`; see [Output tables](../guias/alocacao-urbana.en.md#output-tables-urb_-prefix)). Step by step in the [guide](../guias/alocacao-urbana.en.md#urban-osm-network-via-gisbr).

### Layer `malha_osm_<area>`

Produced by the **Download network** button with *Network type* = *Urban OSM (Overpass)*. The suffix is the UF (or `centroides`) or, for regional clips, the type and name of the clip (e.g. `malha_osm_mg` or `malha_osm_rm_<clip-name>`).

* **Geometry type:** Line (`LineString`), in a metric CRS (regional UTM or SIRGAS 2000 / Brazil Albers), in the shared output GeoPackage.
* **Responsible modules:** `traffic/malha_osm.py` and `traffic/osm_urbano.py`.
* **Missing values:** `lanes`, `vel_livre` and `mao_unica` are `NULL` when OSM has no data; the parameter cascade then uses the class default (`src_* = 'padrao'`). A present value enters as `oficial`.

| Field | Type | Unit | Description |
|---|---|---|---|
| `link_id` | 64-bit integer (`Integer64`) | - | Segment identifier in the network. |
| `osm_way_id` | 64-bit integer (`Integer64`) | - | Identifier of the source OSM way. |
| `fonte` | Text (`String`) | - | Always `osm`. |
| `name` | Text (`String`) | - | Road name (`name` tag). |
| `classe_funcional` | Text (`String`) | - | `highway` tag (`motorway` … `service`, with `*_link`). |
| `lanes` | Integer (`Integer`) | lanes | Lanes **per direction** (from `lanes:forward`/`lanes:backward`, or `lanes` split on two-way roads). |
| `vel_livre` | Decimal (`Real`) | km/h | From `maxspeed` (`mph` converted); a non-numeric value is `NULL`. |
| `mao_unica` | Integer (`Integer`) | 0/1 | 1 if the segment is one-way along the geometry (geometry reversed when OSM says `oneway=-1`). |

The final download message and the log report the area and the intersection consolidation: nodes and arcs **before and after**, the segments **without `lanes`** and **without `maxspeed`**, and per-phase times.

### Layer `malha_gmns_<folder>` and table `regras_gmns_<folder>`

Produced by **Import GMNS…**; `<folder>` is the GMNS folder name (without accents or spaces).

* **`malha_gmns_<folder>`**: Line (`LineString`), in a metric CRS (reprojected from EPSG:4326, the same rule as the OSM network). Fields: `link_id` (64-bit integer or text, per the file), `name`, `classe_funcional` (only if `facility_type`/`link_type_name` holds an OSM class as text), `lanes` (per direction), `vel_livre` (km/h, from `free_speed`), `capacidade` (veh/h **per direction**, from `capacity × lanes`), `tempo_livre`, `mao_unica` (0/1) and `fonte` (always `gmns`). The `usuario` provenance depends on the layer property `desire_lines/origem=gmns`, which lives in the QGIS project and **not** in the GeoPackage.
* **`regras_gmns_<folder>`** (only when there is a `movement.csv`): a table without geometry with `de_link`, `para_link`, `proibido` (0/1) and `penalidade_s` (seconds; `NULL` when prohibited), in the format read by the turns field of the Assignment tab ([Methods §12](metodos.md#12-turns-and-intersections)).

### New rows in the `<table>_resumo` table

The assignment summary table (fields `chave`, `valor`, `texto`) gained two rows, written when the assignment is run from the panel:

| `chave` | `valor` | Description |
|---|---|---|
| `arcos_antes` | Decimal | Arcs of the assignment network before degree-2 node contraction. |
| `arcos_depois` | Decimal | Arcs after contraction. Equal to `arcos_antes` when contraction is off or does not apply (for example, SUE). |

### GMNS export folder

Produced by the **Export GMNS** option after the assignment: folder `<GeoPackage name without extension>_gmns_<table>`, next to the output GeoPackage, with coordinates in WGS84 degrees.

| File | Content |
|---|---|
| `node.csv` | `node_id`, `x_coord`, `y_coord`, `ctrl_type`. |
| `link.csv` | `link_id`, `name`, `from_node_id`, `to_node_id`, `directed`, `geometry` (WKT), `dir_flag`, `length`, `facility_type`, `link_type_name`, `free_speed`, `lanes`, `capacity` (veh/h **per lane**, GMNS convention), `allowed_uses` and the extra columns `escopo`, `t0` (min), `volume` and `vc`. |

Each real arc becomes a directed link. The export **includes the link pieces created by the centroid anchors** (ids with a `_p<k>` suffix; the reverse direction carries `_bw` at the end), omits connectors and movement arcs and **does not export turn rules** (the panel export writes no `movement.csv`).
