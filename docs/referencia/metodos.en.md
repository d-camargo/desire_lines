# Assignment Methods and Operational Scope

This page details the traffic assignment methods available in **Desire Lines**, the volume-delay functions (VDF), the conceptual differences between the synthetic-network and real-network approaches, the approximate Level of Service (LOS) classification, the highway and macroscopic urban operational scope, turn and intersection modeling, capacity by urban functional class, the performance envelope of the assignment engine, and the macro-simulation calibration procedure using GEH against counts.

---

## 1. Traffic Assignment Methods

The plugin provides six main methods for assigning traffic onto road networks (defined in the [`traffic/assignment.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/assignment.py) and [`traffic/sue.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/sue.py) modules): **All-or-Nothing (AoN)**, **Method of Successive Averages equilibrium (MSA)**, **Frank-Wolfe equilibrium (FW)** and its **conjugate (CFW)** and **biconjugate (BFW)** variants (the panel default), plus **Stochastic User Equilibrium (SUE — Dial logit)**. All iterative methods evaluate travel time using the arc's configured delay function ([section 11](#11-delay-functions-vdf) — BPR by default, with conical and Akçelik also available).

### 1.1 All-or-Nothing (AoN)

The **All-or-Nothing (AoN)** method assigns 100% of the demand of each Origin/Destination (OD) pair to the shortest path in free-flow time (`t0`), computed with Dijkstra's algorithm.

* **Mechanism**: Single pass (1 iteration). It does not account for the speed degradation or the increase in travel time caused by congestion.
* **Computational cost**: **Low** (a single Dijkstra pass per origin; equilibrium methods repeat that pass at every iteration — 500 by default in the panel).
* **Interpreting the `v/c` ratio**: Since travel times are not updated in AoN, the computed capacity serves only for later evaluation. If the volume/capacity ratio is greater than 1.0 (`v/c > 1`), **this is a direct diagnosis of overload/physical capacity deficit** on the road segment, and **not** a system equilibrium state.

#### When to use AoN:
* **Quick diagnosis of potential demand**: To identify the main travel desire corridors before applying capacity constraints.
* **Networks with little route competition**: When the network topology offers few or no relevant alternative routes between origins and destinations.
* **Demand far below capacity**: In low-volume rural networks, where congestion is negligible and `v/c` stays well below 1.
* **Baseline**: As a reference scenario to compare against the saturated FW or MSA equilibrium.

---

### 1.2 MSA + BPR Equilibrium (Method of Successive Averages)

The **MSA equilibrium** method iteratively distributes traffic taking into account the effect of congestion on travel times, using the *Bureau of Public Roads* (BPR) impedance equation.

* **Iterative mechanism**: At each iteration `k` (`k` = 1, 2, ..., N):
    1. The travel times `t_a` of each arc `a` are recomputed with the BPR curve:
       `t_a = t0_a * [1 + alfa * (v_a / C_a) ^ beta]`
       where `t0_a` is the free-flow time, `v_a` is the current volume, `C_a` is the per-direction capacity, and `alfa` and `beta` are the BPR parameters (per link or global, default: `alfa = 0.15`, `beta = 4.0`).
    2. A full AoN loading is performed on the new times `t_a`, producing auxiliary volumes `y_a^(k)`.
    3. The accumulated flow is updated by combining the previous result with the auxiliary one through successive averaging with a fixed step of $1/k$:
       `v_a^(k) = v_a^(k-1) + (1 / k) * (y_a^(k) - v_a^(k-1))`
* **Convergence**: Assignment progress is monitored through the **iteration relative gap**:

    $$\text{gap} = \frac{|\sum_a t_a v_a - \sum_a t_a y_a|}{\sum_a t_a v_a}$$

* **Computational cost**: **Moderate**, but with slow asymptotic convergence due to the fixed $1/k$ step, requiring hundreds to thousands of iterations to reach gaps below 0.001.

---

### 1.3 Frank-Wolfe + BPR Equilibrium

The **Frank-Wolfe (FW)** method is the classic, well-established algorithm for solving Wardrop's User Equilibrium problem under Beckmann's mathematical formulation. It was the panel's default method until BFW (section 1.4) became the default.

* **Iterative mechanism**:
    1. **Initialization**: Runs an initial AoN loading at the free-flow times `t0`, defining the base $v^{(1)}$.
    2. At each iteration `k` (`k` = 2, ..., N):
        - Recomputes the current BPR times $t_a(v_a)$.
        - Runs an auxiliary AoN loading with $t_a$, obtaining the descent direction $y_a$.
        - Evaluates the **relative gap**. If $0 \le \text{gap} \le \text{gap\_tol}$, it stops early due to convergence.
        - **Optimal line search**: Determines the step size $\lambda \in [0, 1]$ that minimizes Beckmann's objective function along the direction $(y - v)$, solving the derivative by **bisection** (30 evaluations):

            $$\frac{d}{d\lambda} \sum_a \int_0^{v_a + \lambda(y_a - v_a)} t_a(w)\,dw = \sum_a t_a(v_a + \lambda(y_a - v_a)) \cdot (y_a - v_a) = 0$$

        - Updates the volumes with the optimal step:

            $$v_a^{(k)} = v_a^{(k-1)} + \lambda \cdot (y_a - v_a^{(k-1)})$$

* **Panel convergence parameters** (apply to FW, CFW and BFW):
    - **Maximum iterations**: **500** by default (configurable up to 5000).
    - **Relative gap tolerance**: **0.0001** (1e-4) by default (minimum 0.000001).
    - **Panel default method**: **BFW** (previously: FW, 100 iterations, gap 0.001).
* **Computational cost**: **Excellent**. Each iteration requires the same Dijkstra pass as MSA, but computing the optimal $\lambda$ speeds up the approach to equilibrium: on Sioux Falls, the same relative gap is reached with about 6 to 7× fewer iterations (FW 50 it: gap 0.0031; MSA only reaches that gap at iteration 297, and the gap of FW 100 it, 0.0014, is not reached by MSA within 300 iterations; and gap < 0.001 at iteration 132 for FW versus 915 for MSA).

---

### 1.4 Conjugate and biconjugate Frank-Wolfe (CFW/BFW)

Plain FW "zigzags" near the equilibrium: the direction $y - v$ almost always points to an extreme vertex and the gap falls slowly. The **conjugate (CFW)** and **biconjugate (BFW)** variants of Mitradjieva and Lindberg (2013) replace the target direction $y$ by a combination of $y$ and the previous target directions, weighted by the curvature (the BPR derivative $H_a$). The step is still the $\lambda$ from the FW bisection line search, now along the direction $(s - x)$, where $s$ is the chosen target direction. The cost per iteration is that of FW (one AoN) plus a few inner products over the arcs.

**Notation** (per arc $a$): $x$ is the current flow; $y$ the AoN at times $t(x)$; $s$ the most recent target direction; $s_{prev}$ the one before; $H_a = t'_a(x_a)$ is the derivative of the arc's delay function ([section 11](#11-delay-functions-vdf) — for BPR, $t_0\,\alpha\,\beta\,x_a^{\beta-1}/c^{\beta}$, or 0 if $x_a \le 0$ or $\beta = 0$); and $\langle u, w\rangle_H = \sum_a H_a u_a w_a$.

* **FW:** $s = y$.
* **CFW:**

    $$\text{num} = \langle s_{prev} - x,\; y - x\rangle_H, \qquad \text{den} = \langle s_{prev} - x,\; y - s_{prev}\rangle_H$$

    $$\alpha = \begin{cases} 0 & \text{if } \text{den} = 0 \\ \min\big(\max(\text{num}/\text{den},\,0),\,0.99999\big) & \text{otherwise} \end{cases} \qquad s = \alpha\, s_{prev} + (1-\alpha)\, y$$

* **BFW**, with $\lambda$ the step of the previous iteration and $s$, $s_{prev}$ the two previous target directions:

    $$d_x = \lambda s + (1-\lambda) s_{prev} - x,\quad d_y = y - x,\quad d_z = s - x,\quad d_w = s_{prev} - s$$

    $$\mu = \max\Big(0,\; -\tfrac{\langle d_x, d_y\rangle_H}{\langle d_x, d_w\rangle_H}\Big), \qquad \nu = \max\Big(0,\; -\tfrac{\langle d_z, d_y\rangle_H}{\langle d_z, d_z\rangle_H} + \mu\,\tfrac{\lambda}{1-\lambda}\Big)$$

    ($\mu$ and $\nu$ are 0 when their denominator is 0.)

    $$\beta_0 = \frac{1}{1+\mu+\nu},\quad \beta_1 = \nu\beta_0,\quad \beta_2 = \mu\beta_0,\qquad s_{new} = \beta_0\, y + \beta_1\, s + \beta_2\, s_{prev}$$

    After the step, $s_{prev} \leftarrow s$ and $s \leftarrow s_{new}$.

**Sequence.** Iteration 2 (the first after the initial AoN) is FW. In CFW and BFW, iteration 3 is CFW; in BFW, from iteration 4 on, the direction is BFW (CFW stays CFW).

**Restart.** (a) If the line search returns $\lambda = 0$ on a conjugate direction, the iteration is redone with the FW direction ($s = y$) and the next one goes back to CFW. (b) In BFW, if the previous $\lambda$ is $\ge 1 - 10^{-6}$ (the term $\lambda/(1-\lambda)$ would blow up), the iteration uses CFW instead of BFW.

The relative gap and the stopping rule are those of FW. Each history entry carries the step (`passo`) and the direction used (`direcao`: `fw`, `cfw` or `bfw`). The convergence numbers on Sioux Falls are in section 6.

**Reference:** Mitradjieva, M.; Lindberg, P. O. (2013). *The Stiff Is Moving — Conjugate Direction Frank-Wolfe Methods with Applications to Traffic Assignment*. Transportation Science 47(2):280-293.

---

### 1.5 Stochastic User Equilibrium (SUE — Dial logit)

The **SUE (*Stochastic User Equilibrium*)** method relaxes Wardrop's deterministic assumption that every driver knows exact travel times and chooses only the single minimum-cost path. Implemented in [`traffic/sue.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/sue.py) (`dial_load` and `assign_sue`), it combines **Dial's (1971) stochastic logit loading** with iterative **MSA** equilibration (**Sheffi and Powell, 1982**) over each arc's delay function ([section 11](#11-delay-functions-vdf)).

* **Dial loading (per origin, without enumerating paths)**:
    1. Runs one Dijkstra search from origin $u$, obtaining shortest-path costs $d(\cdot)$ and the **settlement order** $\text{rank}[\cdot]$.
    2. Defines an arc $a = (i, j)$ as **efficient** iff $\text{rank}[i] < \text{rank}[j]$. Whenever arc costs are strictly positive this coincides with Dial's classic $d(i) < d(j)$ rule, and additionally guarantees a topological DAG even with zero-cost arcs (centroid connectors or zero-penalty turns) without blocking flow.
    3. **Forward pass** (increasing settlement order): for each efficient arc $a = (i, j)$, computes the likelihood $l(a) = \exp\big(-\theta\,(d(i) + c_a - d(j))\big)$ and accumulates node weights $W(j) = \sum_{a=(i,j)\text{ eff.}} W(i)\,l(a)$ in log space (*log-sum-exp*) to avoid overflow/underflow for any $\theta \ge 0$, storing transition probabilities $p_{ij} = W(i)\,l(a) / W(j)$.
    4. **Backward pass** (decreasing settlement order): distributes all reachable destinations of origin $u$ in a single pass, pushing $f_a = y_j\,p_{ij}$ onto each efficient arc and back to node $i$.

* **Dispersion parameter $\theta$ (`theta`)**:
    - Expressed in **$1/\text{min}$** (matching arc times in minutes), strictly positive ($\theta > 0$; panel default: **$\theta = 1.0\text{ min}^{-1}$**).
    - A **larger $\theta$** increases sensitivity to small time differences and concentrates flow on the shortest route (as $\theta \to \infty$, it approaches AoN / deterministic UE). A **smaller $\theta$** spreads demand across efficient alternative routes (as $\theta \to 0^+$, equal split across efficient routes). A time difference $\Delta t$ (in minutes) between two paths produces a probability ratio of $e^{-\theta\,\Delta t}$.
    - The $\theta$ value actually used and its origin are recorded in `<tabela>_resumo` (`theta` and `theta_origem`: `padrao` when using the panel default; `usuario` when explicitly supplied).

* **Equilibrium (Dial + MSA) and relative flow gap**:
    - Iteration 1 is Dial loading on free-flow times $t_0$.
    - At each iteration $k = 2, \dots, N$: arc costs $t_a(x_a^{(k-1)})$ are recomputed via each arc's VDF, the auxiliary stochastic loading $y^{(k)} = \text{dial\_load}(t, \theta)$ is computed, and flows are updated by MSA:

        $$x_a^{(k)} = x_a^{(k-1)} + \frac{1}{k}\big(y_a^{(k)} - x_a^{(k-1)}\big)$$

    - The stopping criterion uses the **relative flow gap**:

        $$\text{gap}_{\text{SUE}} = \frac{\sum_a \big|y_a^{(k)} - x_a^{(k-1)}\big|}{\sum_a x_a^{(k-1)}}$$

        (0 if $\sum_a x_a^{(k-1)} = 0$), stopping early when $0 \le \text{gap}_{\text{SUE}} \le \text{gap\_tol}$.
    - **Note — difference from the Wardrop gap**: deterministic methods (MSA/FW/CFW/BFW) use the relative **travel-time** gap $|\sum t_a x_a - \sum t_a y_a| / \sum t_a x_a$; SUE uses the relative **flow** distance between the current stochastic loading and the accumulated average. The two metrics are not directly comparable: for **large $\theta$**, Dial switches sharply between near-optimal routes across iterations, so the flow gap may remain above zero even near stochastic equilibrium.

* **Limitations**:
    - **Single class only**: multiclass assignment is not supported (`assign_multiclasse` and the panel refuse `sue` when demand classes are configured; aggregate demand to use SUE).
    - **No ODME and no select-link**: `assign_sue` does not build the per-AoN weight `registro`; both ODME and select-link analysis refuse SUE with a warning. (Skims and the gravity demand model work normally with SUE.)
    - **$\theta$ is not calibrated automatically**: the dispersion parameter must be supplied by the analyst (default $1.0\text{ min}^{-1}$).
    - **Overlapping routes (IIA)**: like any multinomial logit model, alternative paths sharing long common segments may receive an inflated share of trips (extensions such as C-Logit, Path-Size Logit or Probit are not implemented).
    - **Restricted to Dial's efficient routes**: even as $\theta \to 0^+$, flow spreads only across Dial's **efficient** routes ($\text{rank}[i] < \text{rank}[j]$), not across all physically reachable paths in the graph.
    - **MSA convergence speed**: the $1/k$ step converges more slowly than FW/CFW/BFW.

**References:** Dial, R. B. (1971). *A probabilistic multipath traffic assignment model which obviates path enumeration*. Transportation Research 5(2):83-111. Sheffi, Y.; Powell, W. B. (1982). *An algorithm for the equilibrium assignment problem with random link times*. Networks 12(2):191-207.

---

### 1.6 When to use Frank-Wolfe vs. MSA vs. SUE

| Criterion | FW / CFW / BFW (Recommended for UE) | MSA | SUE (logit, Dial) |
|---|---|---|---|
| **Route-choice model** | Deterministic Wardrop User Equilibrium (UE) | Deterministic Wardrop User Equilibrium (UE) | Stochastic User Equilibrium (logit SUE, dispersion $\theta$) |
| **Convergence speed** | **Fast**: on Sioux Falls, gap $\le 10^{-4}$ in 99 it (BFW), 193 it (CFW) and 1093 it (FW) | **Slow**: $1/k$ step; on Sioux Falls the gap only drops below $10^{-3}$ at iteration 915 | **Slow**: MSA with $1/k$ step and flow gap (more sensitive at high $\theta$) |
| **Update step** | Optimal ($\lambda$ via line search on Beckmann's function) | Predetermined ($1/k$) | Predetermined ($1/k$) on Dial stochastic loading |
| **Usage recommendation** | **First choice** for highway/urban planning, multiclass, ODME and select-link | Teaching, historical comparisons, or baseline without line search | Dense networks (e.g. urban) where stochastic route split across near-optimal efficient paths is desired (single class, no ODME/select-link) |

---

## 2. Comparison of Methods in Desire Lines

| Feature | Synthetic AoN (Delaunay — Tab 3) | Highway AoN (Highway Panel) | MSA (Highway Panel) | Frank-Wolfe (Highway Panel) | CFW (Highway Panel) | BFW (Highway Panel) | SUE — Dial logit (Highway Panel) |
|---|---|---|---|---|---|---|---|
| **Network type** | **Synthetic** (Delaunay triangulation between centroids) | **Real** (SNV/DER, OSM or custom road network) | **Real** (SNV/DER, OSM or custom road network) | **Real** (SNV/DER, OSM or custom road network) | **Real** (SNV/DER, OSM or custom road network) | **Real** (SNV/DER, OSM or custom road network) | **Real** (SNV/DER, OSM or custom road network) |
| **Passes / Iterations** | Single pass (1-shot) | Single pass (1-shot) | Iterative ($1/k$ step) | Iterative (optimal step $\lambda$) | Iterative (conjugate direction, optimal step $\lambda$) | **Panel default** — iterative (two previous directions, optimal step $\lambda$), 500 it, gap $10^{-4}$ | Iterative (Dial + MSA, $1/k$ step, parameter $\theta$) |
| **Considers capacity?** | No (abstract network with no physical attributes) | Yes (computes capacity, does not feed back time) | Yes (feeds back times via VDF; BPR default) | Yes (feeds back times via VDF; BPR default) | Yes (feeds back times via VDF; BPR default) | Yes (feeds back times via VDF; BPR default) | Yes (feeds back times via VDF; BPR default) |
| **Route redistribution?** | No | No | Yes (deterministic, $1/k$ step) | Yes (deterministic, optimal step) | Yes (deterministic, conjugate direction) | Yes (deterministic, two previous directions) | Yes (stochastic logit across efficient routes, $1/k$ step) |
| **Multiclass / ODME / Select-link?** | No | Yes | Yes | Yes | Yes | Yes | No (single class; no ODME or select-link) |
| **Interpreting `v/c > 1`** | N/A | Diagnosis of local overload | Tendency toward equilibrium | Tendency toward rigorous equilibrium | Tendency toward rigorous equilibrium | Tendency toward rigorous equilibrium | Stochastic equilibrium (flow gap) |
| **Performance / Convergence** | Instantaneous | One pass (equilibrium: one per iteration) | Moderate (slow asymptotic convergence) | Fast and accurate (accelerated convergence) | Faster than FW in iterations (section 6) | At tight gaps ($\le 10^{-4}$), fewer iterations than CFW (section 6) | ~2× the per-iteration time of BFW (Dijkstra + two Dial passes); slow MSA convergence |

---

## 3. Approximate Level of Service (LOS) Classification

The HCM **Level of Service (LOS)** ranges formally from **A** (best operating condition) to **F** (breakdown/severe congestion).

### Approximation by `v/c` Ranges (Decision D3)

In the HCM 6th Edition, rigorous determination of LOS requires traffic density (pc/km/lane) or percent time spent following (*PTSF*), parameters that need continuous counts and field measurements not available in the national SNV registry.

In compliance with **Decision D3**, Desire Lines reports LOS based strictly on **ranges of the Volume/Capacity (`v/c`) ratio**, as shown in the table below:

| Level of Service (LOS) | `v/c` range | Operating condition identified |
|:---:|:---:|---|
| **A** | `v/c <= 0.35` | **Free flow**: Vehicles travel without speed restrictions; manoeuvres are completely free. |
| **B** | `0.35 < v/c <= 0.55` | **Stable flow**: Minor restrictions on speed and manoeuvrability. |
| **C** | `0.55 < v/c <= 0.75` | **Controlled stable flow**: Speed affected by traffic volume; occasional delays. |
| **D** | `0.75 < v/c <= 0.90` | **Approaching saturation**: Severe restrictions on manoeuvring; small fluctuations in demand cause queues. |
| **E** | `0.90 < v/c <= 1.00` | **Capacity**: Operation at the road's capacity limit; unstable flow. |
| **F** | `v/c > 1.00` | **Overload / Breakdown**: Demand exceeds capacity; bottlenecks and long queues form. |

!!! warning "Approximation note"
    LOS computed from `v/c` ranges is a quick visual diagnostic indicator for highlighting bottlenecks in the road network. It does not replace the detailed HCM field procedures when detailed data are available.

---

## 4. Operational Scope (Highway and Urban)

**Desire Lines** supports both **highway macro-simulation** (its original scope, based on the HCM 6th Edition) and **strategic-level urban macro-simulation**, while remaining fully transparent about what is approximated and what remains out of scope (Rule D7).

### 4.1 Highway Scope (HCM 6th Edition)

For rural and intercity highways — arcs without a recognized urban `classe_funcional` — capacity calculation follows the **HCM 6th Edition** in full:

* **Two-lane highways**: Full procedure according to **HCM 6th Edition, Chapter 15**.
* **Multilane highways and freeways**: Full procedure according to **HCM 6th Edition, Chapter 12**.

These arcs receive `escopo = 'rodoviario'` (except when flagged as an urban crossing; see section 4.3).

### 4.2 Macroscopic Urban Scope

For urban networks (such as OpenStreetMap extracts or municipal street layers), the engine combines optional, composable macroscopic mechanisms, on the OSM network downloaded via GISBR or on your own network (an existing layer or GMNS):

1. **Capacity and free-flow speed by urban functional class** ([section 13](#13-capacity-by-urban-functional-class)): when an arc carries a recognized `classe_funcional` from the OSM hierarchy (`motorway` through `service`, including `*_link`), default capacity is computed as $C_{\text{lane}} \times \text{lanes}$ (instead of highway HCM) and the arc receives `escopo = 'urbano'`. Table values are tagged with `padrao` provenance and give way to `capacidade`, `lanes`, or `vel_livre` supplied in the layer, complementary layer, UI, or the **class table CSV** (`usuario` provenance).
2. **Delay functions suited to urban and saturated networks** ([section 11](#11-delay-functions-vdf)): in addition to BPR, each arc can use the **conical** function (Spiess, 1990) or **Akçelik's** function (1991, with additive queuing delay dependent on the analysis period $T$).
3. **Stochastic assignment — Dial logit SUE** ([section 1.5](#15-stochastic-user-equilibrium-sue-dial-logit)): spreads flow across competing efficient paths in dense street grids.
4. **Turns and intersection control** ([section 12](#12-turns-and-intersections)): selective node expansion supporting turn prohibitions (`de_link` → `para_link` or direct import of OSM `type=restriction` files), fixed movement penalties by control type (`semaforo`, `pare`, `rotatoria`, `preferencial`), and optional macroscopic flow-dependent approach delay (Akçelik), writing per-movement volumes and delays to `<tabela>_movimentos`.

Besides these four mechanisms, urban and metropolitan scale rests on four network and graph-assembly features:

* **OSM network via GISBR** (decision D17): the panel downloads the OpenStreetMap (Overpass) street network by boundary — metropolitan area, micro-region, meso-region, state or centroid extent — and writes it to `malha_osm_<area>`. The OSM network is **exclusive**: it is not added to SNV/DER, which OSM already covers. Complex intersections (for example, the two carriageways of an avenue crossing another road) are **consolidated into one node** within 20 m, and the report gives nodes and arcs before and after. `lanes` and `maxspeed` come from the OSM tags (`oficial` provenance); when absent, the class default applies (`padrao`), and the count of roads without those attributes appears in the final message.
* **Urban connectors** (decision D19): the *Connectors per zone* control links each centroid to up to *k* distinct points of the network, with demand **split equally** among them; *Classes forbidden for connector* keeps a centroid from anchoring on, for instance, an expressway (recommended for urban networks: `motorway,trunk,motorway_link,trunk_link`). **ODME requires 1 connector per zone**: with *k* > 1 the panel warns and does not run.
* **Degree-2 node contraction** (decision D18): chains of intermediate nodes are merged into a single arc before assignment and flows are returned to the original arcs. The contraction is **exact by construction**: it only merges arcs with the same capacity, using BPR or conical with the same parameters; the **Akçelik** function is **never contracted**. It applies **to the assignment only** (AoN, MSA, FW, CFW and BFW, single-class and multiclass) and to the gravity model. **SUE, ODME, calibration, select link and skims run on the original network** (SUE with a log warning).
* **GMNS** (decision D20): import and export of the `node.csv`/`link.csv` format (and `movement.csv`). GMNS capacity is in veh/h **per lane**; imported parameters carry `usuario` provenance.

Run times on a metropolitan network are in [section 5](#5-performance-envelope-decision-d4), and the GEH calibration against urban counts is in [section 7](#7-geh-macro-simulation-calibration); see §5 and §7 for the current status of each.

### 4.3 Urban Crossings on Highway Networks (Decision D11)

On urban-crossing segments integrated into a highway network (e.g., SNV/DNIT or DER-SP) that do **not** have an urban `classe_funcional` or supplied `capacidade`, applying the highway HCM formula **overestimates actual urban capacity**, which is governed by signals and intersections. To handle this without silent assumptions:

1. **Connectivity preserved**: the plugin **does not remove** urban crossings from the graph, keeping shortest paths intact.
2. **Scope flagging**: each urban arc is tagged `escopo = 'urbano'` (while the others get `escopo = 'rodoviario'`).
3. **Log warning**: after capacity calculation and assignment, the log explicitly reports the number of urban segments processed.
4. **Analyst action**: the analyst can filter by `escopo` in reports, or enrich those segments with `classe_funcional` (section 13), measured `capacidade`, or an intersection-control layer — with fixed penalties and, optionally, macroscopic flow-dependent Akçelik approach delay ([section 12](#12-turns-and-intersections)).

### 4.4 Out of Scope

Even with the macroscopic urban extension, the following remain **explicitly out of scope**:

* **Operational / analytical urban HCM (Chapters 16 to 22)**: signal timing (cycle lengths, effective green ratio $g/C$, phasing, green-wave progression), analytical per-movement capacity or opposing-flow conflict delay at signalized or unsignalized intersections, analytical roundabout capacity, ramps and weaving segments. The **flow-dependent intersection delay** available in [section 12](#12-turns-and-intersections) is **optional and macroscopic** (one Akçelik arc per approach), not an operational HCM analysis.
* **Queue dynamics and Dynamic Traffic Assignment (DTA)**: time-varying queue buildup, upstream queue spillback across intersections, and sub-hourly demand profiles.
* **Public transit and modal split**: the engine is strictly road-only (no bus/rail lines, headways, transfers, or mode choice).
* **Microscopic traffic simulation**: individual driver behaviour, lane changing, and pedestrian/cyclist conflicts.
* **Microscopic LOS**: Level of Service remains the `v/c`-range approximation of [section 3](#3-approximate-level-of-service-los-classification), not HCM control delay or density.

---

## 5. Performance Envelope (Decision D4)

To work around the performance limitations of QGIS's native C++ network engine — which does not allow arc costs to be updated in place without rebuilding the whole graph at every equilibrium iteration — Desire Lines maintains its own **Python graph engine** ([`traffic/graph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/graph.py)). For the All-or-Nothing (AoN) loading — used directly and at every iteration of the equilibrium methods (MSA, FW, CFW and BFW) — shortest paths use **SciPy's compiled Dijkstra** by default ([`traffic/aon_csgraph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/aon_csgraph.py), `scipy.sparse.csgraph.dijkstra`) whenever `numpy` and `SciPy` are installed in QGIS's Python environment; otherwise, the engine automatically falls back to the pure-Python `heapq` Dijkstra in `traffic/graph.py` and logs a warning in QGIS.

### Processing Capabilities and Limits

* **Recommended network size**: Comfortable for networks with up to **~50,000** directed arcs.
* **Equilibrium iterations**: Excellent performance with the default of **500 iterations** of BFW (or with Frank-Wolfe/MSA) on state-level and regional study areas.
* **Dijkstra per origin**: The shortest-path search runs **once per unique origin** (not per individual OD pair), drastically reducing total processing time.
* **AoN speed-up**: Since All-or-Nothing assignment performs only a single Dijkstra pass, it is proportionally faster than the equilibrium methods, which repeat that pass at every iteration (up to **500** by default), making it possible to process larger networks in a few seconds.

### Intersection expansion performance (benchmark)

Measured by `scripts/bench_movimentos.py` on a synthetic two-way **112×112-node** grid (12,544 intersections, 49,728 directed real arcs — right at the ~50,000-arc envelope), with 16 zones (32 connectors, 240 OD pairs at 200 veh/h each) and `semaforo` control applied to **every node** (worst case for selective expansion), in both modes: fixed penalties only (`atraso_fluxo=False`) and with flow-dependent Akçelik approaches (`atraso_fluxo=True`).

* **Measurement date**: 2026-12-07.
* **Machine**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7.8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3.

| Metric | Without expansion | With expansion (`semaforo` at 100% of nodes) | With expansion + Akçelik approaches | Factor vs. baseline (fixed / Akçelik) |
|---|---|---|---|---|
| Total arcs (real + connectors + movements + approaches) | 49,760 (49,728 + 32 + 0 + 0) | 247,464 (49,728 + 32 + 197,704 + 0) | 297,192 (49,728 + 32 + 197,704 + 49,728) | 4.97× / 5.97× |
| Graph nodes | 12,560 | 99,504 | 149,232 | 7.92× / 11.88× |
| `movimentos.expandir` | — | 1.93 s | 2.29 s | — (1.19× vs. fixed) |
| `build_graph` | 0.04 s | 0.63 s | 0.40 s | 16.61× / 10.59× |
| 1 BFW iteration (it. 4, `bfw` direction) | 1.16 s | 8.57 s | 12.76 s | 7.38× / 10.97× |
| 1 SUE iteration (it. 2, $\theta = 1.0$) | 2.59 s | 18.33 s | 26.47 s | 7.07× / 10.20× |

Expanding 100% of the nodes in a 4-leg grid multiplies arcs by ~5× (~6× with Akçelik approaches) and nodes by ~8× (~12× with Akçelik approaches), raising per-iteration cost by ~7× for BFW and SUE with fixed penalties — and ~10–11× with Akçelik approaches (while `expandir` itself takes ~1.9–2.3 s). In practice, expansion is **selective**: only nodes with an explicit control or rule are split, keeping the cost proportional to the fraction of modelled intersections.

### Large-network performance — OSM profile (benchmark)

Measured by `scripts/bench_rede_grande.py` (offline, no QGIS) on a synthetic two-way grid with degree-2 node chains between intersections (urban OSM profile), comparing the **"before"** baseline against **"after graph"** (`traffic/graph.py` with integer node indices, flat CSR adjacency lists, and reused Dijkstra buffers, plus a spatial grid index in `anchor_centroids`). Wall-clock time is measured without `tracemalloc` (avoiding instrumentation overhead) and peak memory is measured with `tracemalloc` in a dedicated pass per stage (for BFW, with `reset_peak` right before iteration 4).

* **Measurement date**: 2026-12-07.
* **Machine**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7.8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3.
* **Network size**: **123×123-intersection** grid (15,129 intersections), **5 segments per corridor** (4 intermediate degree-2 nodes between adjacent intersections; **120,048 degree-2 nodes**, or 88.8% of the 135,177 grid nodes), **150,060 features** (`secondary` every 4th corridor and `tertiary` elsewhere, two-way) → **300,120 raw directed arcs**; **16 zones** on a 4×4 grid (240 OD pairs at 200 veh/h each), yielding **300,184 arcs** (300,152 real + 32 connectors) and **135,209 nodes** in the graph after `anchor_centroids`.

| Stage | Time — before (s) | Time — after graph (s) | Time — with contraction (s) | Peak memory — before (`tracemalloc`, MiB) | Peak memory — after graph (`tracemalloc`, MiB) | Peak memory — with contraction (`tracemalloc`, MiB) |
|---|---:|---:|---:|---:|---:|---:|
| `build_network` | 15.43 | 15.49 | = | 381.4 | 381.4 | = |
| `anchor_centroids` | 4.72 | 1.48 | = | 107.7 | 38.4 | = |
| `contrair` (degree-2 nodes) | — | — | 4.41 | — | — | 274.6 |
| `build_graph` | 0.46 | 0.41 | 0.55 | 39.1 | 41.5 | 7.8 |
| 1 Dijkstra (`shortest_paths`) | 0.55 | 0.27 | 0.06 | 18.5 | 15.6 | 1.8 |
| 1 BFW iteration (it. 4, `bfw` direction) | 10.65 | 8.06 | 1.29 | 93.7 | 97.0 | 18.9 |

In the **"after graph"** pass, 1 full Dijkstra takes half the time (**0.55 s → 0.27 s**, −16% peak memory), `anchor_centroids` with the spatial grid index runs **3.2× faster** (**4.72 s → 1.48 s**) with **64% less memory** (**107.7 → 38.4 MiB**), and 1 BFW iteration drops from **10.65 s to 8.06 s** (−24%).

**With degree-2 node contraction** (decision 8; `traffic/contracao.py`): on the same network, contraction takes the graph from **300,184 to 60,084 arcs** and from **135,209 to 15,159 nodes** (120,050 nodes removed). The "with contraction" column measures, **in a separate run** (2026-12-08, same machine and Python version; in that run the uncontracted BFW iteration took 6.94 s and the Dijkstra 0.28 s), `contrair` + `build_graph` + 1 Dijkstra + 1 BFW iteration on the contracted network: 1 BFW iteration drops to **1.29 s** (≈ 5.4× less than the 6.94 s of the same run) with a **18.9 MiB** peak, and 1 Dijkstra to **0.06 s**. Contraction runs **once** per allocation (4.41 s and a 274.6 MiB peak on this network) and pays for itself within a few iterations; `=` marks a stage that precedes contraction and is unchanged. The flows expanded back to the original arcs are identical to those of the uncontracted network (tests in `test/test_contracao.py` and `test/test_traffic_panel.py`).

**Scope of contraction.** The panel contracts only where the result goes through `assignment.assign`/`multiclass.assign_multiclasse` and then becomes a per-arc output: **Assignment** (single and multiclass; AoN, MSA, FW, CFW and BFW) and the **gravity model** (the allocation and the feedback loop). **SUE**, **ODME**, **calibration**, **select link** and **skims** use the graph by arc index and run on the original network, without contraction (SUE with a log warning). The *Contract degree-2 nodes* checkbox (on by default) controls it, and the `<table>_resumo` summary records `arcos_antes` and `arcos_depois`.

### Performance on the real OSM network of the Belo Horizonte metropolitan region (benchmark)

Measured by `scripts/bench_rm_osm.py` with headless QGIS and GISBR (real Overpass download, consolidation and layer), followed by `build_network`, `anchor_centroids`, contraction, `build_graph` and BFW with the panel defaults.

* **Measurement date**: 2026-12-08.
* **Machine and versions**: AMD EPYC 9354P 32-Core Processor (VM, 2 CPUs, 7.8 GiB RAM); Python 3.12.3, QGIS 3.34.4-Prizren, GISBR 1.4.1.
* **Clip**: declared RMBH bbox `(-44.50, -20.35, -43.45, -19.20)` in EPSG:4674. The metropolitan-region polygon via GISBR failed in headless mode (`Erro ao obter camada para recorte tipo='rm', id='04501': No module named 'processing'`); there is therefore no polygon filter, and the numbers hold for this rectangle (which includes areas outside the region's municipalities).
* **Overpass**: single query returning **1,237,355 OSM nodes** and **149,555 ways**; consolidation with a 20 m radius.
* **Zones and demand (synthetic, declared)**: **200 zones** on a 13×16 grid (1 without a connector within 5,000 m of an eligible road); gravity demand 1/max(d, 1 km)², equal masses, declared total of **150,000 veh/h** (148,994 allocatable) over **39,402 OD pairs**. Classes forbidden for connectors: `motorway`, `trunk`, `motorway_link`, `trunk_link`.

| Stage | Time (s) | Peak RSS (MiB) | Peak `tracemalloc` (MiB) | Note |
|---|---:|---:|---:|---|
| download without cache | 367.7 | 2,618 | n/m | 3 failed attempts (Overpass server), total wait of 210 s; 157.7 s without the waits |
| download with cache | 40.9 | 2,643 | 1,894 | network not touched (origin `cache`); `tracemalloc` in a separate pass |
| layer read | 0.5 | 3,040 | n/m | 251,258 features |
| `build_network` | 135.1 | 3,356 | 787 | 457,579 directed arcs |
| `anchor_centroids` | 7.6 | 3,570 | 241 | 457,895 real arcs + 398 connectors |
| contraction | 6.7 | 3,545 | 389 | 458,293 → 425,558 arcs (18,230 nodes removed) |
| `build_graph` | 0.8 | 3,545 | 62 | 425,558 arcs, 162,823 nodes |
| BFW (time budget exhausted) | 1,014.8 | 3,545 | 101 | **8 iterations**; ~126.8 s/iter; final gap not recorded |

Stage times are measured without `tracemalloc`; the `tracemalloc` peak comes from a separate pass (for BFW, over 3 iterations). The process peak RSS (VmHWM, **3,545 MiB**) includes the QGIS layer and objects from earlier stages still alive; there was no OOM on the 7 GiB machine.

**Consolidation.** Nodes: **215,988 → 180,697**; arcs: **289,050 → 251,258**. **Contraction**: **458,293 → 425,558 arcs (−7.1%)**.

**BFW with the panel defaults (500 iterations, gap 1e-4) does not fit in 60 min on this machine.** It ran **8 iterations in 1,014.8 s**, or **126.8 s/iter** (steady between 122.3 and 135.1 s). The script stopped at the 900 s budget, checked at the end of each iteration (hence 1,014.8 s), and the gap of the last iteration was not recorded at the interruption. The linear extrapolation of 500 iterations, **~17.6 h**, was **not measured**.

**Overpass.** `overpass-api.de` answered "at capacity"; `overpass.kumi.systems` and `overpass.private.coffee` intermittently answered with a `runtime error` and **HTTP 200**. GISBR 1.4.1 does not switch to the next mirror when the error comes with HTTP 200; the script therefore repeats the call (up to 6 times, wait of 30 s × 2ⁿ, max. 300 s). For the RMBH there were 3 failed attempts and success on the 4th.

**OSM attributes.** Of the 251,258 consolidated arcs, **223,569 (89%)** have no `lanes` and **231,056 (92%)** have no `maxspeed`; almost everything falls back to the per-class table (provenance `padrao`).

**Belo Horizonte clip (partial run).** Measured in an earlier run of the same script (`--recorte bh --zonas 50`), before fixing an `UnboundLocalError` at the end of the interrupted BFW; only the log exists, with no BFW block in the JSON.

| Item | Value |
|---|---|
| bbox | `(-44.06, -20.06, -43.85, -19.77)` |
| download without cache | 819.2 s with 5 failed attempts (total wait of 750 s); successful query: 59.6 s |
| download with cache | 18.0 s (`tracemalloc` 514 MiB) |
| consolidation | nodes 77,313 → 60,977; arcs 106,772 → 89,259 |
| `build_network` | 91.9 s; 155,395 arcs (`tracemalloc` 257 MiB) |
| `anchor_centroids` | 9.5 s; 50 zones, 0 without a connector, 100 connectors (`tracemalloc` 73 MiB) |
| contraction | 2.8 s; 155,562 → 144,995 arcs (6,384 nodes removed; `tracemalloc` 126 MiB) |
| `build_graph` | 0.9 s; 54,677 nodes (`tracemalloc` 20 MiB) |
| BFW (60 s budget) | 4 iterations in 69.9 s (~17.5 s/iter, from the log) |

**Comparison with the synthetic grid.** On the synthetic grid with degree-2 chains, contraction removes ~80% of the arcs; on the real RMBH network it yields little (**−7.1%**), because consolidation already breaks the network at intersections and attributes are heterogeneous across segments. The bottlenecks before equilibrium are `build_network` (**135.1 s**) and, above all, BFW (**~127 s per iteration**), which decides whether the 500-iteration default is viable at this scale.

### SciPy AoN engine (benchmark)

Measured by `scripts/bench_aon.py` (with `assignment.AON_MOTOR = 'python'` set for the AoN baseline, since the default is now `'scipy'`; SciPy AoN times are measured after warming the topology cache; best of 20 runs on Sioux Falls and 1 run on the synthetic grids), comparing the pure-Python Dijkstra (`heapq`) against SciPy's compiled Dijkstra (`scipy.sparse.csgraph.dijkstra` + vectorized `numpy` accumulation, [`traffic/aon_csgraph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/aon_csgraph.py)). The synthetic grids include parallel arcs, zero-cost arcs and an isolated node to exercise the unreachable/ignored OD pair counters.

* **Measurement date**: 2026-12-13.
* **Machine and versions**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7.8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3, numpy 1.26.4, SciPy 1.17.1.

| Scenario | Nodes | Arcs | OD pairs | Python time (`heapq`) | SciPy time | Factor |
|---|---:|---:|---:|---:|---:|---:|
| Sioux Falls (AoN) | 24 | 76 | 528 | 0.001 s | 0.001 s | 1.2× |
| 30×30 grid, 100 zones (AoN) | 901 | 3,518 | 9,903 | 0.189 s | 0.039 s | 4.8× |
| 70×70 grid, 300 zones (AoN) | 4,901 | 19,408 | 89,703 | 4.976 s | 0.768 s | 6.5× |
| 120×120 grid, 600 zones (AoN) | 14,401 | 57,271 | 359,403 | 35.099 s | 5.264 s | 6.7× |
| Sioux Falls (FW×50) | 24 | 76 | 528 | 0.11 s | 0.09 s | 1.2× |
| 70×70 grid, 300 zones (MSA×10) | 4,901 | 19,408 | 89,703 | 61.55 s | 8.11 s | 7.6× |

On larger networks (~50,000-arc envelope), the SciPy engine speeds up AoN loading by **6.5× to 6.7×** (from 35.099 s down to 5.264 s on the 120×120 grid with 600 zones). In iterative methods (MSA, FW, CFW and BFW), OD pair classification (`ODPreparado`) runs once before the loop, increasing the speed-up on the 70×70 grid from **6.5×** (standalone AoN) to **7.6×** for `MSA×10` (from 61.55 s down to 8.11 s).

**Shortest-path ties (Sioux Falls).** On synthetic grids with continuous costs (no ties), per-arc flows from `heapq` and SciPy match up to floating-point noise (max absolute difference `≤ 2.85e-09` in AoN and max relative difference `3.0e-15` in `MSA×10`). On **Sioux Falls**, whose integer free-flow times `t0` produce tied shortest paths, `scipy.sparse.csgraph.dijkstra` and `heapq` break ties differently: in **free-flow AoN**, allocation statistics are identical (528/528 pairs allocated) and total system cost is identical ($\sum f_a\,t_{0,a} = 3{,}176{,}000$), while per-arc flow differs on **27 of the 76 arcs** (max $|\Delta\text{flow}| = 2{,}400$ per arc). Under equilibrium (verified in `test/test_aon_csgraph.py`), both engines converge equivalently: over 25 iterations, `FW×25` reaches a gap of `1.11e-02` (Python) vs. `1.22e-02` (SciPy) with TSTT `7,512,744` vs. `7,515,205` (`< 0.04%` difference), and `BFW×25` reaches `4.81e-03` vs. `5.54e-03` with TSTT `7,417,085` vs. `7,427,339` (`< 0.14%`); in the `FW×50` row above, the gap is `3.08e-03` vs. `4.65e-03` (max relative per-arc flow difference `9.1e-03`).

**How to install SciPy in QGIS's Python environment.** The compiled engine is enabled automatically whenever `numpy` and `SciPy` are available in QGIS's Python environment; otherwise, the plugin falls back to `heapq` and logs a warning (`Desire Lines`) when running assignment, select-link, the gravity model or ODME. If that warning appears, install SciPy for your environment and **restart QGIS**:

* **Windows (OSGeo4W / official QGIS installer)**: open the *OSGeo4W Shell* (from the Start Menu, QGIS folder) and run:

    ```powershell
    python -m pip install scipy
    ```

    (or select the `python3-scipy` package in *OSGeo4W Setup*).

* **Linux (Flatpak)**:

    ```bash
    flatpak run --command=python3 org.qgis.qgis -m pip install --user scipy "numpy==X.Y.Z"
    ```

    Replace `X.Y.Z` with the numpy version already shipped in the Flatpak (`flatpak run --command=python3 org.qgis.qgis -c "import numpy; print(numpy.__version__)"`) so pip does not replace it. The Flatpak has no `pip3`, only `python3 -m pip`.

* **Other Linux and macOS**: on native Linux installations, install your distribution's package (e.g. `sudo apt install python3-scipy` or `sudo dnf install python3-scipy`) or run `python3 -m pip install scipy` with the Python interpreter used by QGIS; on macOS (official QGIS installer), run `/Applications/QGIS.app/Contents/MacOS/bin/python3 -m pip install scipy` (adjusting the app bundle path if needed).

### AoN loading on 2 cores (benchmark)

Measured by `scripts/bench_aon.py` (`--trabalhadores 1` and `--trabalhadores 2`, each mode in a dedicated process; with 2 workers, the executor is pre-warmed before timing; best of 20 runs on Sioux Falls and 1 run on the synthetic grids), evaluating parallel execution of the SciPy engine ([`traffic/aon_csgraph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/aon_csgraph.py)) on the same six scenarios from the previous subsection.

* **Measurement date**: 2026-12-13.
* **Machine and versions**: AMD EPYC 9354P 32-Core Processor (2 vCPU, 7.8 GiB RAM), Linux 6.8.0-147-generic (`x86_64`), Python 3.12.3, numpy 1.26.4, SciPy 1.17.1.
* **GIL measurement (D1)**: measured on 2026-12-13 (SciPy 1.17.1, graph with $n = 5{,}000$ nodes and 400 origins on 2 vCPUs), `scipy.sparse.csgraph.dijkstra` **does not release the GIL** — threaded execution reached only **1.01×** against serial execution. Parallelism therefore uses separate processes (`ProcessPoolExecutor` with the `spawn` context) and an isolated worker module (`traffic/_paralelo/dl_aon_trabalhador.py`, kept outside the `desire_lines` package tree so child processes import only `numpy` and `SciPy`, without triggering `desire_lines/__init__.py` or QGIS).

| Scenario | SciPy time (1 worker) | SciPy time (2 workers) | Factor (2w vs. 1w) | Max flow diff. |
|---|---:|---:|---:|---:|
| Sioux Falls (AoN)¹ | 0.001 s | 0.001 s | 1.00× | `0.00e+00` |
| 30×30 grid, 100 zones (AoN)¹ | 0.038 s | 0.036 s | 1.06× | `5.46e-12` |
| 70×70 grid, 300 zones (AoN) | 0.674 s | 0.409 s | 1.65× | `7.28e-11` |
| 120×120 grid, 600 zones (AoN) | 4.826 s | 2.503 s | 1.93× | `2.33e-10` |
| Sioux Falls (FW×50)¹ | 0.10 s | 0.11 s | 0.91× | `0.00e+00` |
| 70×70 grid, 300 zones (MSA×10) | 7.79 s | 4.34 s | 1.79× | `2.91e-11` |
| **Run peak memory** (`getrusage`, parent / children / total)² | **321.4 / 38.9 / 360.3 MiB** | **323.5 / 134.5 / 458.0 MiB** | **1.27× (+97.7 MiB)** | — |

¹ *Sioux Falls* ($24 \times 24 = 576$ cells) and *30×30 grid, 100 zones* ($100 \times 901 = 90{,}100$ cells) fall below `_MIN_CELULAS_PARALELO` (`1,000,000`) and run serially in both modes. Across all 6 scenarios, `np.allclose` between 1-worker and 2-worker flows is `True`.
² Measured via `resource.getrusage` at the end of each process (`RUSAGE_SELF` for the parent + `RUSAGE_CHILDREN` after `encerrar_trabalhadores()`, in MiB). With `--trabalhadores 1`, the `38.9 MiB` child peak comes from the helper subprocess spawned by `import scipy`; with `--trabalhadores 2`, the `134.5 MiB` reflects the peak RSS of a worker process.

On networks above the parallel threshold, 2-core execution speeds up the SciPy engine by **1.65×** on the 70×70 grid (0.674 s → 0.409 s), **1.79×** on `MSA×10` over the same grid (7.79 s → 4.34 s, reusing the persistent pool across iterations), and **1.93×** on the 120×120 grid with 600 zones (4.826 s → 2.503 s, close to the 2× ceiling on 2 vCPUs).

**Memory limit, lifecycle and fallback.**

* **Configuration and threshold**: `aon_csgraph.AON_TRABALHADORES` defaults to **2** (no UI toggle; setting `1` forces serial execution). The worker pool is only used when `AON_TRABALHADORES > 1`, there are at least 2 origins, and `origins × nodes ≥ _MIN_CELULAS_PARALELO` (`1,000,000`), avoiding IPC overhead on small networks.
* **Memory budget split per worker**: the global cap `_MAX_CELULAS = 20,000,000` `(origins × nodes)` cells for the `dist` (8 B) + `pred` (4 B) matrices (~240 MB peak) is divided by `AON_TRABALHADORES` (`_MAX_CELULAS // trab // n`, also bounded by `ceil(origins / trab)`). Each worker processes smaller sub-batches, keeping the combined `dist`/`pred` peak around ~240 MB instead of multiplying it by the core count.
* **Worker lifecycle**: the `spawn` pool is created on demand (inside QGIS, `_python_executavel()` locates the matching Python interpreter when `sys.executable` points to the QGIS binary), reused across equilibrium iterations, and shut down by `encerrar_trabalhadores()` at the end of each panel run, in `DesireLines.unload()`, and via `atexit`, so idle workers do not retain RAM between runs.
* **Automatic fallback**: if parallel execution fails with any exception (for example, failing to locate the Python executable or a `spawn`/IPC error), the plugin terminates the workers, disables parallelism for the remainder of the QGIS session (`_PARALELO_DESATIVADO = True`), logs a single warning (`Desire Lines`), and immediately reruns the loading on 1 core without aborting the assignment.

---

## 6. Validation on Sioux Falls

The accuracy of the Desire Lines traffic assignment engine was validated using the classic **Sioux Falls** benchmark ([bstabler/TransportationNetworks](https://github.com/bstabler/TransportationNetworks)), made up of 24 zones, 76 directed links, 528 OD pairs with positive demand (360,600 trips in total) and a reference Total System Travel Time (TSTT) of **7,480,225** (under the BPR function with $\alpha = 0.15$ and $\beta = 4.0$).

The error is measured per link against the reference equilibrium flows (`SiouxFalls_flow.tntp`):

$$\text{error} = \frac{|v - v_{\text{ref}}|}{v_{\text{ref}}}$$

| Scenario | max. error | mean error | TSTT |
|---|---|---|---|
| TNTP inputs (cap/fft, one-way), MSA 10 it / gap 0.01 (**previous panel default**) | 69.6 % | 13.7 % | 9,342,350 |
| same, MSA 50 it | 16.9 % | 3.0 % | 7,770,932 |
| same, MSA 500 it (gap 1.8e-3) | 1.7 % | 0.30 % | 7,507,334 |
| same, MSA 2000 it (gap 4.7e-4) | 0.4 % | 0.07 % | 7,487,138 |
| same, **Frank-Wolfe** 50 / 100 / 300 it | 5.3 / 2.3 / 0.7 % | 0.96 / 0.46 / 0.14 % | 7,484,340 / 7,476,227 / 7,478,543 |
| TNTP cap/fft, but **each feature becomes two-way** | 73.6 % | 19.4 % | 3,743,234 |
| **What the plugin did before** (HCM cap, t0 = geometry ÷ 80 km/h, two-way, 10 it) | 177 % | 64.9 % | 714,504,749 |

### Convergence of FW, CFW and BFW (benchmark)

Measured by `scripts/bench_sioux_falls.py` (same network, same matrix, BPR $\alpha = 0.15$, $\beta = 4$, cap of 5000 iterations; the times come from a development machine and are only meant to compare rows). Per-link error against the reference at the gap 1e-4 point; where a method did not reach 1e-4 within 5000 iterations, the row shows the final point (gap > 1e-4).

| Method | Iterations to gap ≤ 1e-3 | ≤ 1e-4 | ≤ 1e-5 | Time to 1e-4 (s) | Mean / max error at the 1e-4 point | TSTT at the 1e-4 point |
|---|---|---|---|---|---|---|
| MSA | 915 | >5000 | >5000 | 6.37 (5000 it) | 0.030% / 0.173% | 7,482,921 |
| FW | 132 | 1093 | >5000 | 2.35 | 0.041% / 0.190% | 7,479,620 |
| CFW | 41 | 193 | 1914 | 0.40 | 0.113% / 0.418% | 7,475,663 |
| BFW | 44 | 99 | 259 | 0.21 | 0.103% / 0.597% | 7,474,908 |

Reference TSTT: 7,480,225.

* In iterations to the same gap, BFW and CFW get there much earlier than FW: at 1e-4, 99 and 193 iterations against 1093 (about 11× and 6× fewer), and only CFW and BFW reach 1e-5 within the cap (1914 and 259 iterations). CFW and BFW were also faster than FW in wall-clock time, so the extra cost per iteration is small next to the AoN.
* The regression tests (`test_sioux_falls_ue.py`) pin only what was measured: BFW with gap ≤ 1e-4 within 130 iterations and CFW within 255.

**Error vs. gap.** The gap is a stopping criterion, and the per-link error against the reference depends on where each method stopped. Same network, same data:

| Method | Iterations | Final gap | Mean / max error vs reference |
|---|---|---|---|
| BFW | 99 | 8.8e-5 | 0.103% / 0.597% |
| BFW | 259 | 8.9e-6 | 0.015% / 0.069% |
| BFW | 915 | 9.1e-7 | 0.002% / 0.007% |
| FW | 1093 | 1.0e-4 | 0.041% / 0.190% |
| FW | 3000 | 4.4e-5 | 0.013% / 0.069% |

As the gap → 0, BFW converges to the reference (0.002% mean error at 9e-7) and to the same solution as FW. The error difference at the 1e-4 point is one of trajectory (where each method stopped), not a bias of the method. To reach a 0.015% mean error BFW needs 259 iterations; FW does not get there even with 3000. The table is reproduced by `scripts/bench_sioux_falls.py` (second table).

### Validation Conclusions

1. **Superior convergence of Frank-Wolfe**: With **Frank-Wolfe at 300 iterations**, the engine reaches a mean error of only **0.14%** (maximum 0.7%) and a TSTT of 7,478,543, practically indistinguishable from the analytical reference (< 0.03% deviation). The previous default of **100 iterations and gap 0.001** (FW) offers an excellent balance between speed and accuracy (mean error 0.46%).
2. **MSA performance**: MSA confirms correct asymptotic convergence (mean error 0.07% at 2000 iterations), but needs about 6 to 7× more iterations than Frank-Wolfe for the same relative gap (measured on Sioux Falls: FW 50 it ≈ MSA 297 it; gap < 0.001 in 132 it for FW and 915 it for MSA).
3. **Importance of supplied parameters and one-way links**: The main causes of divergence in calibrated networks are not the shortest-path algorithms, but imposing two-way operation where the road is one-way (`mao_unica`), or computing capacity/free-flow time with generic formulas when the real values are already known (`capacidade` and `tempo_livre`).

---

## 7. GEH Macro-simulation Calibration

The **macro-simulation calibration** phase compares traffic volumes assigned to the road network against empirical counts observed at field monitoring stations (such as historical count series and continuous counting stations from the DNIT PNCT).

### 7.1 GEH Statistic

The **GEH** statistic (developed by Geoffrey E. Havers in the 1970s) is an empirical goodness-of-fit metric specifically tailored for traffic engineering. Unlike simple percentage errors — which distort evaluation on low-volume links (small absolute differences yield huge percentage errors) and are lenient on heavily loaded links (large absolute discrepancies yield small percentage errors) —, GEH balances relative and absolute magnitudes:

$$GEH_i = \sqrt{ \frac{2 (M_i - C_i)^2}{M_i + C_i} }$$

where:

* $M_i$ is the modeled volume at post $i$ (after applying the *Model → count factor*, $M = \text{assigned volume} \times \text{factor}$);
* $C_i$ is the volume counted/observed in the field at post $i$.

When the sum $M_i + C_i = 0$, the adopted value is formally $GEH = 0.0$.

### 7.2 Normative Classification Bands

The GEH value of each matched post is classified into four operational bands (with limits closed on the left):

| GEH Band | Range | Operational Interpretation |
|:---:|:---:|---|
| **Band A** | $GEH < 5$ | **Excellent fit**: modeled and observed flows are practically coincident. |
| **Band B** | $5 \le GEH < 10$ | **Acceptable fit**: tolerable discrepancy for macro-simulation and regional planning models. |
| **Band C** | $10 \le GEH < 12$ | **Moderate divergence warning**: requires attention; indicates potential zoning or capacity inaccuracies. |
| **Band D** | $GEH \ge 12$ | **Severe divergence**: significant inconsistency; points to major flaws in network, matrix, or counts. |

### 7.3 DNIT Criterion ("Minimum Desired Percentage")

Technical notes from DNIT's National Traffic Counting Program (PNCT 2018, 2021, 2025, and 2026), aligned with well-established international guidelines (such as the UK *Design Manual for Roads and Bridges* — DMRB, Volume 12), establish the **acceptable macro-simulation calibration criterion** based on the minimum desired percentage of valid posts:

* **At least 60%** of count posts in **Band A** ($GEH < 5$);
* **At least 95%** of count posts in cumulative **Bands A + B** ($GEH < 10$).

The plugin automatically evaluates the matched posts and reports in the message bar whether the model **meets** or **does not meet** the official DNIT criterion.

### 7.4 Percent Root Mean Square Error (%RMSE)

In addition to GEH bands, the plugin computes **%RMSE** (*Percent Root Mean Square Error*), measuring the standard deviation of errors relative to the mean of observed counts:

$$\%RMSE = 100 \times \frac{\sqrt{\frac{1}{n} \sum_{i=1}^n (M_i - C_i)^2}}{\frac{1}{n} \sum_{i=1}^n C_i}$$

where $n$ is the total number of posts matched to a road segment within the maximum snapping distance. Isolated posts (`faixa = 'sem_link'`) are excluded from $n$.

### 7.5 OD matrix estimation from counts (ODME)

The **Estimate OD matrix (ODME)** button fits the OD matrix to the counts using the **Spiess (1990) multiplicative gradient**, in two levels (assignment × matrix adjustment).

**Objective function.** Minimize, over the posts $p$ with counts:

$$Z = \tfrac{1}{2} \sum_p (v_p - \hat c_p)^2, \qquad v_p = \sum_{od} P_{od,p}\, t_{od}$$

where $t_{od}$ is the demand of pair $od$, $P_{od,p}$ is the number of arcs of post $p$ used by the path of pair $od$, and $\hat c_p$ = count / factor (the fit is done in model units).

**Gradient and update.**

$$g_{od} = \sum_p P_{od,p}\,(v_p - \hat c_p), \qquad t_{od} \leftarrow t_{od}\,(1 - \lambda\, g_{od})$$

**Optimal step.** With $v'_p = -\sum_{od} P_{od,p}\, t_{od}\, g_{od}$:

$$\lambda^* = \frac{\sum_p v'_p\,(\hat c_p - v_p)}{\sum_p v'^2_p}, \qquad \lambda \le \frac{0.9}{\max(g_{od} > 0)}$$

The cap ensures no cell goes to zero or negative. The inner loop stops if $\sum_p v'^2_p = 0$, if $\lambda^* \le 0$, or when the gradient-iterations count is reached.

**Outer loop (bi-level).**

1. The current matrix is assigned with the Assignment-tab method.
2. With the final costs (free-flow $t_0$ for AoN; BPR at the final flows for MSA/FW), an AoN records each pair's path, giving $P$ (0/1 per path).
3. The inner iterations run with $P$ fixed.
4. The matrix is reassigned and the cycle repeats, up to the maximum outer iterations or until the relative %RMSE improvement falls below 0.1 %.

**Limitations.**

* Zero cells stay zero: the ODME does not create trips for pairs that the seed matrix does not have.
* Pairs whose path crosses no post do not change.
* Route proportions come from an AoN on equilibrium costs, which is an approximation (equilibrium splits a pair over several routes).
* ODME fits the matrix to the counts and can distort the structure of the original matrix if counts are bad or inconsistent; check total trips and the largest variations.

#### Multiclass

With the class table filled in, ODME fits **one matrix per class** to counts by class. It is the extension of the Spiess (1990) gradient to observations that cover sets of classes.

**Observation and modeled volume.** An observation $o$ is the triple (arcs of post $p_o$, set of classes $C_o$ the count covers, target $\hat c_o$ = count / factor). The modeled volume is in **vehicles** (not PCE):

$$v_o = \sum_{c \in C_o} \sum_{od} P_{od,p_o}\, t_{c,od}$$

Each variable is a (class $c$, pair $od$) with demand $t_{c,od}$; the incidence $P_{od,p_o}$ only applies to observations with $c \in C_o$. A post with several counts (for example light, heavy and total) yields one observation per count.

**Gradient and update.** With $Z = \tfrac{1}{2} \sum_o (v_o - \hat c_o)^2$:

$$g_{c,od} = \sum_{o:\, c \in C_o} P_{od,p_o}\,(v_o - \hat c_o), \qquad t_{c,od} \leftarrow t_{c,od}\,(1 - \lambda\, g_{c,od})$$

**Single step.** There is **one $\lambda$ for all classes**: the optimal step $\lambda^*$ has the same formula as in the single-class case, summed over observations, with $v'_o = -\sum_{c \in C_o} \sum_{od} P_{od,p_o}\, t_{c,od}\, g_{c,od}$, and the cap is taken over all classes together:

$$\lambda \le \frac{0.9}{\max(g_{c,od} > 0)}$$

With a single class the method reduces exactly to single-class ODME (regression-tested to $10^{-9}$).

**Outer loop.** It is the same as the single-class one (damping and stop when the relative %RMSE improvement falls below 0.1 %), but the reassignment uses `assign_multiclasse`: multiclass equilibrium in PCE, with a cost shared by all classes (BPR on the total flow in PCE, capacity in PCE/h). Path costs are $t_0$ for AoN and BPR on the final total PCE flow for the equilibrium methods. Since the cost is common, the AoN path of a pair is the same for every class; paths are computed once per outer iteration, over the union of pairs with demand > 0 in some class.

**Factor K and model → count factor (D5).** The assignment always runs in peak hour. With the matrix in veh/day, the class demands are multiplied by K before ODME (as in assignment) and the estimated matrix is divided by K on output ($t_{day} = t_{h} / K$), coming back in the input unit; being multiplicative, it is equivalent to adjusting on the daily scale. The target is count / factor. For daily counts (AADT) with a daily matrix, use factor $= 1/K$ (for example, K = 0.10 → factor 10). The final message always states unit, K and factor; with veh/day and factor = 1 it adds a (non-blocking) warning that counts were compared as peak-hour volumes. **Single-class ODME also accepts veh/day** (K applied on input, ÷K on output, note in the message); with veh/h the behavior is as before.

**Specific limitations.**

* Zero cells stay zero **per class**.
* A class not covered by any observation does not change.
* An aggregated count (for example P_I + P_II) scales both classes by the same multiplicative factor in each pair, preserving the seed's P_I/P_II ratio.
* Route proportions are AoN paths on equilibrium costs (approximation).
* At a post with a total count **and** classified counts that cover all of its classes, the coarser observation is left out of the fit (kept for diagnostics only), so nothing is counted twice; without full coverage it enters the fit normally.

**DNIT (2026) arrangement.** DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, items iii to v, describes: (iii) multiclass equilibrium assignment with PCE 1 for light and 2 for heavy; (iv) 500 assignment iterations and 20 OD-matrix adjustment iterations; (v) relative gap of 0.0001 in both processes. The panel parameters allow this arrangement: BFW method, *Iterations* = 500 and *Gap tolerance* = 0.0001 in the Assignment tab, and *Outer iterations (re-assignment)* = 20 (20 adjustments = Outer 20). **Caveat:** the plugin's ODME outer loop stops early if the relative %RMSE improvement falls below 0.1 %; it does **not** use a gap of 0.0001 as the stopping rule for the matrix adjustment, so it may run fewer than 20 iterations.

**Reference:** Spiess, H. (1990). *A gradient approach for the O-D matrix adjustment problem*. Centre de Recherche sur les Transports, Université de Montréal, publication 693.

### 7.6 What is NOT Done (Scope Limitations)

To prevent methodological ambiguity, one key scope principle is emphasized:

* **GEH measures goodness-of-fit, not a formal statistical test**: GEH is a heuristic and empirical metric standard in traffic engineering. It **does not constitute a formal statistical hypothesis test** (such as Chi-squared, ANOVA, or Student's $t$-test) and does not assume theoretical sampling distributions or probabilistic significance levels ($p$-value).

### 7.7 Urban application: RMBH

GEH calibration of the RMBH auto assignment for the 7 a.m. and 5 p.m. peak hours, measured on 2026-12-08 by `scripts/calibra_rm_geh.py` (2 CPUs, 7.8 GiB RAM; Python 3.12.3, QGIS 3.34.4, GISBR 1.4.1, SciPy 1.17.1). **This is an application exercise, not a successful calibration: the DNIT criteria are not met (table below).**

* **Counts**: BHTrans radars, **April 2023** (PBH open data; 88 stations by address and direction). Volume = median of `volume_auto` in the hour (07:00-07:59 and 17:00-17:59) on Tuesdays, Wednesdays and Thursdays, excluding 2023-04-06 (Holy Thursday) and hours with fewer lanes seen than the station maximum (partial radar: 5 hours dropped at 7 a.m. and 2 at 5 p.m.); at least 4 valid days (no station dropped for that). Addresses with both directions measured have both summed (9); with a single direction, only `Centro/Bairro` (`afasta`, 25) or `Bairro/Centro` (`aproxima`, 29) are kept. **16 single-direction stations between neighborhoods were excluded** (e.g. `Betânia/Barreiro`, `Savassi / Sta. Efigênia`); **63 counts** remain per peak hour.
* **Station-to-arc matching** (rule revised twice after diagnoses of the stations with zero modeled value: the first, distance-only version matched several stations to a service road, side street or ramp next to the avenue): 50 m radius, on the network before contraction. (1) For `afasta`/`aproxima`, the arcs of any link within the radius whose end is farther from / closer to Praça Sete (-43.9386; -19.9191) than its start are kept. **Summed stations (empty direction)** apply the rule once with `afasta` and once with `aproxima` and add the two volumes (covers a two-way single carriageway and a dual carriageway with two links); if either direction finds no arc the station is dropped. (2) Among the arcs, **the arc whose OSM `name`, normalized (no accents, lower case, "Av."→"avenida", "R."→"rua", no number or complement), equals the station's street name is preferred** (column `via`, from the registry `endereco`); an **approximate** name (`difflib.SequenceMatcher`, ratio ≥ 0.85) also counts (`nome_aprox`), exact ones first; **class guard**: a name match on a `residential`, `service`, `living_street`, `unclassified` or `track` arc does not count when there is, within the radius and in the right direction, a `tertiary` or higher arc whose name also matches. With no name matching, the **highest functional class** is used (`motorway` > `trunk` > `primary` > `secondary` > `tertiary` > `unclassified` > `residential` > `living_street` > `service`; `*_link` just below its base). (3) Ties are broken by **distance** (arcs of the same link within 1 m are summed). Result, same at 7 a.m. and 5 p.m.: **63 of 63 stations matched** (0 without an arc in the radius, 0 without an arc in the direction; 16 single-direction stations between neighborhoods had already been excluded from the counts), of which **51 by street name, 5 by approximate name, 5 by functional class and 2 by distance**. The 9 summed stations have 2 or more arcs each. The same arc serves more than one station (62 distinct arcs for 63 stations). **Stations that still have zero or near-zero modeled value** (same at 7 a.m. and 5 p.m.): **326** (0) and **403** (13.0 at 7 a.m.; 11.7 at 5 p.m.): there is no arc of the station's street within 50 m, only residential streets and alleys (Av. Cristiano Machado and Av. Nossa Senhora do Carmo are not in the radius); **386** (0): the match is right (Avenida Eliseu Resende, `secondary`, both directions), the arcs are in the largest strongly connected component of the network (180,889 of 181,429 nodes; 390 of 393 zones in the same component), but no shortest path of the OD uses them; why the alternative route dominates was **not investigated**. Station 321 ("Teresa" in the registry, "Tereza" in OSM) now matches the trunk by approximate name (modeled 2,812.5 veh/h at 7 a.m. and 695.2 at 5 p.m.).
* **Demand**: 2019 mobile-phone OD (ARMBH; all modes, persons, 393 UEs) times the auto share by UE and hour from the 2012 OD. 55,347 pairs and 168,817 veh/h at 7 a.m.; 55,031 pairs and 142,428 veh/h at 5 p.m.; all demand was assignable.
* **Network**: OSM via GISBR, declared RMBH bbox `(-44.50, -20.35, -43.45, -19.20)`, cache downloaded on 2026-12-08 (same as the section 5 benchmark): 149,555 ways, 251,258 arcs after consolidation, 457,579 directed arcs; with connectors for the 393 UEs (786 arcs; no UE without a connector; forbidden classes `motorway`, `trunk` and their `_link`), 458,993 arcs; contraction to 426,283, protecting the 71 stations' arcs. Capacities from the default table by class (89% of arcs without `lanes`).
* **Engine**: BFW with the SciPy AoN (`AON_MOTOR = 'scipy'`); 1st iteration 15.5 s and later iterations ~16.4 s at 7 a.m. (15.2 s and 16.3 s at 5 p.m.). `--max-iter 30`, target gap 1e-3.

| Hour | Situation | Stations | % GEH<5 | % GEH<10 | %RMSE | k | Iterations; final gap |
|---|---|---:|---:|---:|---:|---:|---|
| 7 a.m. | before (factor 1) | 63 | 9.5% | 25.4% | 61.6% | | 30; 2.0e-3 |
| 7 a.m. | after (matrix × k, reassigned) | 63 | 9.5% | 25.4% | 61.7% | 0.9976 | 30; 3.0e-3 |
| 5 p.m. | before (factor 1) | 63 | 15.9% | 25.4% | 64.1% | | 12; 8.1e-4 |
| 5 p.m. | after (matrix × k, reassigned) | 63 | 7.9% | 27.0% | 61.4% | 1.1545 | 24; 9.0e-4 |

The global factor k is the least-squares one, Σ(m·c)/Σ(m²). Scaling the matrix and reassigning does **not improve** the fit (at 5 p.m. %GEH<5 drops from 15.9% to 7.9%): the error is not a global scale but the spatial distribution of flows (%RMSE ~61-64%). With the distance-only rule the results were 6.3% and 11.1% GEH<5 before and %RMSE ~81-83%; the street-based rule lowered them, without meeting the DNIT criteria.

**Limitations**: lag between the OD (2019) and the counts (2023), and the persons-to-vehicles conversion absorbed in k; 2012 auto share applied to 2019; the OD covers only adults and trips over 500 m; through traffic from outside the RMBH and freight (heavy vehicles) are not modeled; carpooling is left out of the numerator; default capacity table; the extent is a rectangle, not the RM polygon; name matching depends on spelling (0.85 threshold chosen, not calibrated) and stations 326, 386 and 403 remain at zero or near-zero modeled value.

---

## 8. Scenario comparison

The **Scenarios** tab compares two assignment layers arc by arc. This section defines the indicators and the limits of the comparison; the usage flow is in [Macro-simulation (Highway)](../guias/alocacao-rodovias.en.md#scenario-comparison).

### 8.1 System indicators

For the published directed arcs $i$ (centroid connectors are left out), with volume $v_i$, length $L_i$ (km), travel time $t_i$ (h), delay $d_i$ (h) and ratio $v/c$:

| Indicator | Definition | Unit |
|---|---|---|
| Network length | $\sum_i L_i$ | km |
| Vehicle-kilometres | $\sum_i v_i L_i$ | veh·km |
| Vehicle-hours | $\sum_i v_i t_i$ | veh·h |
| Total delay | $\sum_i v_i d_i$ | veh·h |
| Average speed | $\sum_i v_i L_i \,/\, \sum_i v_i t_i$ (empty if veh·h = 0) | km/h |
| Length with v/c > 1 | $\sum L_i$ of the arcs with $v/c > 1$ | km |
| Maximum v/c | $\max_i (v/c)_i$ | — |

Plus the length by LOS (A–F). Null values count as 0. **Length is counted per directed arc**: a dual-carriageway link with both directions published adds its length twice, and the layout's "km" tables follow the same convention. Since volumes are in the OD-matrix unit (usually peak-hour veh/h), veh·km and veh·h are **per peak hour**, not daily.

### 8.2 Matching by `arc_id`

Base and proposed are matched by `arc_id`. Each arc gets the status `ambos` (both), `so_base` (removed link) or `so_proposto` (new link). For arcs in both, the plugin computes $\Delta v$, $\Delta v\%$ (empty if the base volume is 0), $\Delta (v/c)$ and the LOS change (worse, better or same, in A–F order). A repeated `arc_id` on either side — from the second occurrence on — aborts the comparison with an error naming the side and the id.

### 8.3 Limitations

* **The `arc_id` changes if the `link_id` changes.** Renumbering links in the network copy makes the same link appear as removed and new. Keep the `link_id` of links that do not change.
* **Arc split by a connector.** When a centroid connector anchors at an interior point of a link, the arc is split; if the connector position changes between scenarios, the original arc shows up in one and the split arcs in the other, and matching fails on that link.
* **Convergence noise.** With MSA/Frank-Wolfe the volumes are only known up to the gap. Differences smaller than the convergence error are not conclusive; compare using the same method, iterations and matrix.
* **AoN ignores congestion.** With AoN the times do not feed back into route choice; the layout warns when one scenario uses AoN or when the methods differ.
* **Approximate LOS.** The LOS change inherits the v/c-range approximation of [section 3](#3-approximate-level-of-service-los-classification).

---

## 9. Multiclass assignment and factor K

This section describes the assignment with several vehicle classes (issue #4), implemented in [`traffic/multiclass.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/multiclass.py). Usage is in [Matrices by class](../guias/alocacao-rodovias.md#matrices-by-class-eg-pnt).

### 9.1 Equilibrium in PCE

Each class $c$ has its own demand, in vehicles, and a fixed PCE $p_c > 0$. All classes see **the same cost**: the BPR on the total flow in PCE,

$$v_a^{PCE} = \sum_c p_c\, x_{c,a}, \qquad t_a = t_{0,a}\left[1 + \alpha \left(\frac{v_a^{PCE}}{C_a}\right)^{\beta}\right]$$

where $x_{c,a}$ is the flow of class $c$ on arc $a$ (vehicles) and $C_a$ is the capacity in PCE/h.

* **Multiclass AoN**: one Dijkstra per origin (over the union of the origins of all classes) serves all classes; each loads its demand on the same shortest paths. Ignored and unreachable pairs are counted per pair and per class.
* **MSA, FW, CFW and BFW**: the step $\lambda$ (Beckmann line search), the CFW coefficient $\alpha$ and the BFW $\beta_i$ are computed on the **total vectors in PCE**, exactly as in the single class, and applied **equally to each class**: $x_c \leftarrow x_c + \lambda\,(s_c - x_c)$, with $s_c$ the combination of the class target directions by the same coefficients. The direction sequence (FW, CFW, BFW) and the restart are those of section 1.4.
* **Relative gap**: computed on the totals in PCE.
* With one class and PCE = 1 the result equals the single-class one.

### 9.2 Capacity without f_HV

In multiclass mode heavy vehicles already enter through the PCE. Discounting them again in the HCM (factor $f_{HV}$) would count them twice; so the capacity is computed with **heavy-vehicle percentage = 0** ($f_{HV} = 1$): $C = c_{base}\cdot PHF$ (two-lane) or the multilane equivalent, in **PCE/h**. The heavy-vehicle parameter of these arcs gets the provenance `'multiclasse'` (`src_pct_veic_pesados`), and the provenance summary does not count it. A **capacity entered** by the user is interpreted as PCE/h.

### 9.3 Factor K, period, directional split D, and matrix unit

By default (*Capacity unit* = `veh/h`), assignment and HCM capacity operate in **peak-hour directional** flows. *Matrix unit* supports three options (in both single-class and multiclass modes):

* **veh/h (peak hour)**: no temporal conversion ($K = 1$).
* **veh/day (AADT)**: requires the peak-hour factor $K$ ($0 < K \le 1$).
* **veh/period (N hours)**: requires the period duration $N > 0$ (in hours) and the peak-hour factor $K$ ($0 < K \le 1$), which converts the demand accumulated over the $N$-hour period to the peak hour.

When the OD matrix holds **two-way** demand (*Two-way matrix*), the **directional factor** $D$ ($0.5 \le D \le 1$, required when checked; $D = 1$ otherwise) is also applied. The combined conversion factor (`fator_conversao`) is:

$$f = K \cdot D, \qquad q_{\text{hour,dir}} = f \cdot q_{\text{input}}$$

applied to **all demand** (every class in multiclass mode). A value of `0` in any required field ($N$, $K$, or $D$) means "not informed" and blocks the run. The matrix unit (`unidade_matriz`), capacity unit (`unidade_capacidade`: `'hora'` or `'dia'`), period (`periodo_h`), $K$ (`fator_k`), $D$ (`fator_d`), and combined factor (`fator_conversao`) are written to `stats`, the `_resumo` table, and the final message, along with the $1/K$ or $1/f$ calibration hint (which can also be applied explicitly via the *Use 1/f from matrix unit* button on the Calibration tab). When *Capacity unit* = **veh/day**, assignment operates directly on the daily scale (requiring a *veh/day* matrix, informed capacity `> 0` on every link, and flow-dependent Akçelik approach delay unchecked): factor $K$ is ignored ($f = D$) and `fator_k` is not written to `_resumo`.

### 9.4 Sources of the PNT preset

PNT is the **Pesquisa Nacional de Tráfego** (Brazilian National Traffic Survey). The plugin preset uses:

* **Classes**: DNIT (2018), *Síntese do desenvolvimento técnico-científico da metodologia do VMDa* — 2016-2017 PNT matrices in Light Vehicles (L), Heavy_I (P_I; trucks and buses with up to 4 axles) and Heavy_II (P_II; trucks with 5 or more axles).
* **PCE**: DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, item iii — PCE 1 for light and 2 for heavy vehicles. DNIT aggregates P_I and P_II as Heavy; so both get 2.
* **K = 0.10**: hourly-capacity ÷ daily-capacity ratio inferred from **Table 3.1** of DNIT (2023–2026), with daily capacity = 10 × hourly capacity. It is an **inference from the table, not a declared parameter of the DNIT model**; with daily capacities on the layer, the equivalent path (same $v/c$, same travel times and routes, without $K$) is to select *Capacity unit* = `veh/day`.
* **Convergence**: DNIT uses **500 iterations** and a **relative gap of 0.0001** for the VMDa assignment (same item of the 2026 note), which matches the plugin default of BFW / 500 / 1e-4.

### 9.5 ODME and limitations

* **ODME also runs in multiclass mode**, with counts by class (see [Multiclass](#multiclass) in 7.5), and accepts input conversions (*veh/day*, *veh/period (N hours)*, and/or *Two-way matrix*) with the combined factor $f = K \cdot D$ ($f$ applied on input, estimated matrix $\div f$ on output).
* **Fixed PCE per class.** The PCE does not vary with the arc, the terrain or the congestion level.
* **Same cost function for all classes.** There is no per-class time, toll or value of time; classes differ only by PCE and demand.
* **The PCE comes from the user or the preset.** The plugin does not infer PCE.
* **GEH calibration** uses the `volume` field (total vehicles), not `volume_ucp`.

---

## 10. Gravity demand model

This section describes the demand distribution model for projecting scenarios (issue #8), implemented in [`traffic/demand.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/demand.py) (pure Python, no QGIS). It distributes trips with an impedance function over the **congested time** of the skim (see [Skim matrix](../guias/alocacao-rodovias.en.md#skim-matrix-time-and-distance-between-zones)), calibrates the parameter against the observed OD matrix, balances productions and attractions and, optionally, feeds back to the assignment. The workflow is in [Gravity demand model](../guias/alocacao-rodovias.en.md#gravity-demand-model).

### 10.1 Impedance functions

Let $c_{od}$ be the congested time (in **hours**, `tempo_h` of the skim) between zones $o$ and $d$. The seed of the pair is $f(c_{od})$:

| Function | $f(c)$ | Note |
|---|---|---|
| `exponencial` (exponential) | $e^{-\beta c}$ | |
| `potencia` (power) | $c^{-\beta}$ | a pair with $c \le 0$ is ignored |
| `gama` (gamma) | $c^{-a}\,e^{-\beta c}$ | the shape exponent $a$ is user-supplied (default 1.0) |

Only $\beta$ is calibrated, in every function. Pairs without a cost (unreachable) and the diagonal ($o = d$) are left out and get demand 0.

### 10.2 Furness balancing (double constraint)

The seed $f(c_{od})$ is balanced by **Furness/IPF**: row factors (productions $P_o$) and column factors (attractions $A_d$) alternate until the maximum relative margin error falls below $10^{-6}$ (at most 100 iterations):

$$T_{od} = a_o\, b_d\, f(c_{od}), \qquad \sum_d T_{od} = P_o, \quad \sum_o T_{od} = A_d$$

* If $\sum A_d \neq \sum P_o$, the attractions are **scaled** to $\sum P_o$ (productions rule) and the final message says so.
* A zone with positive production or attraction but **no reachable pair** is not silenced: it shows in the message as a "zone without a pair" and is left out of the computation.
* Without production/attraction fields, the margins are those of the **observed matrix** (base-year reproduction).

### 10.3 Calibration by mean travel time

Given the observed mean time $\bar{c}_{obs} = \sum T^{obs}_{od}\, c_{od} / \sum T^{obs}_{od}$ (Hyman's method, simplified), the model looks for $\beta > 0$ such that the matrix distributed with the **margins of the observed matrix** has the same mean time. Since the modelled mean time decreases monotonically with $\beta$, **bisection** is used on the initial interval $[10^{-6}, 50]$, expanded while it does not contain the target, with relative tolerance $10^{-4}$ and at most 100 iterations. If the observed mean time is out of the function's reach, the button fails with a clear message. $\beta$ does not depend on the matrix scale, so calibration and distribution work in the **unit of the input matrix**.

### 10.4 Distribution ↔ assignment feedback (MSA on matrices)

With the *Feedback with assignment* option, the loop is, for $n = 1, 2, \dots$:

1. $T^{new} = \text{distribute}(c_n)$, with **fixed** $\beta$ (calibrated once on the base year);
2. $T_n = T_{n-1} + (T^{new} - T_{n-1})/n$ (successive averages, MSA on the matrices);
3. $c_{n+1}$ = skim of the assignment of $T_n$ (same method and $K \cdot D$ factor as the tab).

It stops when $\sum |T_n - T_{n-1}| / \sum T_n$ falls below the tolerance (the 1st iteration compares against the empty matrix and never converges) or when the maximum number of iterations is reached — in that case the message is a warning. Under AoN the costs do not depend on volume and the loop converges in 2 iterations.

### 10.5 Matrix unit

The assignment uses the demand multiplied by the factor $f = K \cdot D$ (section 9.3), but the model works and writes in the **unit of the input matrix**: only the assignment call applies $f$, and the `matriz_od_gravidade` table comes back in the same unit as the input and can be reread as an OD matrix.

### 10.6 Limitations

* **Single class.** The button refuses multiclass mode.
* **No modal split.** The plugin is road-only: all trips go to the road network.
* **Fixed $\beta$ in the loop.** Calibration is done once, on the base year; feedback does not recalibrate.
* **Intrazonal demand** ($o = d$) does not enter the distribution.
* **One calibrated parameter.** In the gamma function the exponent $a$ is given, not estimated.

---

## 11. Delay functions (VDF)

Volume-delay functions (VDFs) relate the assigned volume $v$ to the travel time (impedance) $t(v)$ of each arc. They are implemented in [`traffic/vdf.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/vdf.py) (pure Python) and used uniformly by every iterative assignment method (**MSA**, **FW**, **CFW**, **BFW**, and **SUE**), multiclass assignment, ODME, skims, and output travel-time/delay calculations.

The function and its parameters are resolved **per arc** via `funcao_atraso` (default `'bpr'`; accents are normalized and unknown values fall back to `'bpr'`). In every function, $t_0$ is free-flow time in **minutes**, $v$ is volume in **veh/h** (or **PCE/h** in multiclass mode), $c$ is per-direction capacity in the same unit, and $x = v / c$. When $v \le 0$, $t(v) = t_0$; when $c \le 0$, a numeric floor $c = 10^{-6}$ is applied.

### 11.1 Formulas and derivatives

The derivatives $t'(v) = dt/dv$ (in $\text{min}/(\text{veh/h})$) provide the curvature $H_a = t'_a(x_a)$ used by the conjugate and biconjugate methods (CFW and BFW, [section 1.4](#14-conjugate-and-biconjugate-frank-wolfe-cfwbfw)).

* **BPR (`bpr`, default)** — *Bureau of Public Roads*:

    $$t(v) = t_0 \left[ 1 + \alpha \left(\frac{v}{c}\right)^{\beta} \right], \qquad t'(v) = t_0\,\alpha\,\beta\,\frac{v^{\beta - 1}}{c^{\beta}}$$

    ($t'(v) = 0$ if $v \le 0$ or $\beta = 0$).

* **Conical (`conica`)** — Spiess (1990), with $\alpha > 1$ and $\beta = \dfrac{2\alpha - 1}{2\alpha - 2}$:

    $$t(v) = t_0 \left[ 2 + \sqrt{\alpha^2 (1 - x)^2 + \beta^2} - \alpha (1 - x) - \beta \right]$$

    $$t'(v) = \frac{t_0\,\alpha}{c}\left(1 - \frac{\alpha(1 - x)}{\sqrt{\alpha^2(1 - x)^2 + \beta^2}}\right)$$

    For any $\alpha > 1$, it satisfies $t(0) = t_0$ and $t(c) = 2\,t_0$, is strictly increasing for all $v \ge 0$ (positive derivative even at $v = 0$), and grows asymptotically linearly for $x > 1$ (slope $2\alpha t_0 / c$), avoiding the polynomial blow-up of BPR on oversaturated links.

* **Akçelik (`akcelik`)** — Akçelik (1991), with delay parameter $J \ge 0$ and analysis period $T > 0$ in **hours**:

    $$t(v) = t_0 + 15\,T\left[(x - 1) + \sqrt{(x - 1)^2 + \frac{8 J x}{c\,T}}\right]$$

    $$t'(v) = \frac{15\,T}{c}\left(1 + \frac{(x - 1) + \frac{4J}{cT}}{\sqrt{(x - 1)^2 + \frac{8Jx}{cT}}}\right)$$

    The $15\,T$ factor equals $0.25\,T$ (in hours, when $c$ is in veh/h) multiplied by $60\text{ min/h}$ to add directly to $t_0$ in minutes. In the limiting case $J = 0$, $t(v) = t_0$ for $x \le 1$ and $t(v) = t_0 + 30\,T(x - 1)$ (with $t'(v) = 30\,T/c$) for $x > 1$. Unlike BPR and conical, Akçelik's delay is **additive** (not proportional to $t_0$) and depends directly on the peak-period duration $T$.

### 11.2 Parameters and defaults

| Function (`funcao_atraso`) | Parameters (`params.py`) | Default | Valid domain | Candidate fields |
|---|---|---|---|---|
| `bpr` | `bpr_alpha`, `bpr_beta` | `0.15`, `4.0` | finite | `bpr_alpha`/`alpha_bpr`, `bpr_beta`/`beta_bpr` |
| `conica` | `conica_alpha` | `4.0` | $\alpha > 1$ | `conica_alpha`/`alpha_conica` |
| `akcelik` | `akcelik_j`, `akcelik_t` | `0.2`, `1.0` h | $J \ge 0$, $T > 0$ | `akcelik_j`/`j_akcelik`, `akcelik_t`/`t_akcelik` |

The function name is read from `funcao_atraso`, `vdf`, or `funcao_vdf` (or fixed in the *Assignment* tab parameter table). Missing or out-of-domain feature parameters fall back to that function's default.

### 11.3 When to use each function

* **BPR (`bpr`)**: first choice for **intercity highways**, compatibility with classic benchmarks (Sioux Falls) and existing models (DNIT/PNCT), or whenever calibrated $\alpha$ and $\beta$ are already available. Watch out on heavily oversaturated links ($v/c \gg 1$) with high $\beta$, where times grow steeply and can distort total system delay.
* **Conical (`conica`)**: recommended for **congested networks** or when a **single-parameter** curve ($\alpha > 1$) is preferred, offering strictly positive slope at low flow (better equilibrium conditioning) and controlled linear growth above capacity ($x > 1$).
* **Akçelik (`akcelik`)**: suited for **urban corridors, short arterials, and queuing scenarios** over a known peak period $T$ (in hours), where delay is governed by queue build-up at capacity $c$ rather than link length ($t_0$). Smaller $J$ values (e.g. `0.05`–`0.1`) represent expressways and freer arterials; larger values (e.g. `0.2`–`0.6`) represent more interrupted urban streets.

**References:** Spiess, H. (1990). *Conical volume-delay functions*. Transportation Science 24(2):153-158. Akçelik, R. (1991). *Travel time functions for transport planning purposes: Davidson's function, its time-dependent form and an alternative travel time function*. Australian Road Research 21(3):49-59.

---

## 12. Turns and intersections

Turn prohibitions, fixed movement penalties, and macroscopic flow-dependent intersection approach delay are implemented in [`traffic/movimentos.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/movimentos.py) (`expandir`), complemented by native OSM `type=restriction` import in [`traffic/restricoes_osm.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/restricoes_osm.py) (`ler_arquivo`, `regras_de_restricoes`), both in pure Python. On the panel (*Assignment* tab), the optional controls are: **Intersection control** (points with a `controle` field), **Prohibited/penalized turns** (table or layer with `de_link` and `para_link`), **OSM turn restrictions** (`.osm`/`.xml` or Overpass `.json` file), and the **Flow-dependent intersection delay (Akçelik approach)** checkbox.

### 12.1 Selective node expansion

Rather than expanding the entire network, the engine splits **only nodes** that carry an effective control (with at least one real incoming and one real outgoing arc) or a valid explicit turn rule (from the user table or imported from OSM):

* Each real arc arriving at an expanded node $N$ is copied (original arcs are never mutated and **`arc_id` is preserved**) so it ends at a dedicated virtual arrival node $N_{\text{in}}$ (`'2_in'`); each real arc leaving $N$ is copied to start from a dedicated virtual departure node $N_{\text{out}}$ (`'3_out'`).
* When **`atraso_fluxo = True`** and the node carries a control other than `sem_controle` ([section 12.4](#124-flow-dependent-approach-delay-akcelik)), each incoming real arc ends at a virtual approach node (`'0_aprox'`), linked to its `'2_in'` node by a **virtual approach arc** (`scope = 'movimento'`, `params['movimento'] = 'aproximacao'`, `length = 0`, `t0 = 0`, `funcao_atraso = 'akcelik'`, `akcelik_t = 1.0` h) whose flow is the sum of all movements arriving along that leg.
* Each permitted movement $(\text{incoming arc} \to \text{outgoing arc})$ becomes a **virtual arc** (`'2_in' -> '3_out'`) with `scope = 'movimento'`, `length = 0`, `t0 = penalidade_s / 60` (in minutes), high capacity (`999,999` veh/h), and a fixed delay (`bpr_alpha = 0`), so the fixed penalty does not vary with volume and **adds in series** to the approach delay (when enabled).
* **Prohibited movements** simply receive no virtual arc, making the turn unreachable in routing (Dijkstra and Dial).
* **Centroid connectors** (`scope = 'conector'`) stay **free**: they connect to every real arc incident to the expanded node with zero penalty, bypassing approach arcs and never subject to controls or turn bans.
* **Spatial matching of control points**: in the UI, points from the intersection-control layer are reprojected to the network CRS and matched to the corresponding network node (exact coordinate, rounded key, or nearest node within **15 m**).
* **Precedence per movement**: (1) explicit rule with `proibido = True` → movement omitted; (2) explicit rule with `penalidade_s` → rule penalty (`'usuario'` provenance by default); (3) node control penalty (custom `pen_<mov>_s` column → `'usuario'`; otherwise default table → `'padrao'`); (4) `0.0` s when the node was expanded solely because of a rule on another pair. When both an OSM file and a user table are provided, user rules are applied after OSM rules and take precedence.
* **Outputs and performance**: virtual `scope = 'movimento'` arcs (movements, connector bridges, and approaches) are excluded from the link output layer (`flows_to_layer`). When at least one node is expanded, the plugin writes a Point layer **`<tabela>_movimentos`** — omitting internal arcs (`conector` and `aproximacao`) as standalone rows — with fields `no`, `de_link_id`, `para_link_id`, `de_arc_id`, `para_arc_id`, `movimento`, `controle`, `penalidade_s`, `volume`, `atraso_veic_h`, `src_penalidade_s`, plus the three approach fields (populated when the arriving leg has an approach arc, or `NULL` otherwise):
    - **`cap_aprox`** (`double`): approach arc capacity in veh/h (or PCE/h in multiclass mode);
    - **`atraso_aprox_s`** (`double`): flow-dependent approach delay in seconds, evaluated by the Akçelik VDF on the allocated flow on that leg (in PCE in multiclass mode);
    - **`src_cap_aprox`** (`string`): provenance of `cap_aprox` (`'padrao'` or `'usuario'`);
    - plus `vol_<class>` columns and `volume_ucp` in multiclass mode.

    Per-movement delay (`atraso_veic_h`) and the `_resumo` total (`atraso_intersecoes_veic_h`) sum the fixed penalty and the approach delay: $\sum v \cdot (\text{penalidade\_s} + \text{atraso\_aprox\_s}) / 3600$ (taking `atraso_aprox_s = 0` when absent). Worst-case performance (100% of nodes expanded on ~50,000 arcs, in both fixed and Akçelik modes) is benchmarked in [section 5](#intersection-expansion-performance-benchmark).

### 12.2 Movement classification by angle

At controlled expanded nodes, each pair $(\text{arc\_in} \to \text{arc\_out})$ is classified into one of four categories from the signed deflection angle $\Delta\theta \in (-180^\circ, 180^\circ]$ between the incoming tangent vector $\vec{v}_{\text{in}}$ and the outgoing tangent vector $\vec{v}_{\text{out}}$ in the Cartesian plane ($+x$ East, $+y$ North), computed as $\operatorname{atan2}(\vec{v}_{\text{in}} \times \vec{v}_{\text{out}},\;\vec{v}_{\text{in}} \cdot \vec{v}_{\text{out}})$:

| Movement | Criterion | Description |
|---|---|---|
| `frente` (through) | $|\Delta\theta| \le 30^\circ$ | Straight ahead (also fallback if geometry is degenerate) |
| `esquerda` (left) | $30^\circ < \Delta\theta < 150^\circ$ | Left turn (counter-clockwise) |
| `direita` (right) | $-150^\circ < \Delta\theta < -30^\circ$ | Right turn (clockwise) |
| `retorno` (U-turn) | $|\Delta\theta| \ge 150^\circ$ or reverse direction of the same link | U-turn |

Arcs representing opposite directions of the same `link_id` (`arc_in.link_id == arc_out.link_id` with swapped endpoints) are always classified topologically as `retorno`, regardless of geometry.

### 12.3 Default penalty table

Macroscopic reference delays by control type and movement (`PENALIDADE_PADRAO_S`, in **seconds**; converted to minutes via $\div 60$ for the virtual arc's `t0`):

| Control (`controle`) | `frente` (s) | `direita` (s) | `esquerda` (s) | `retorno` (s) | Recognized aliases |
|---|---:|---:|---:|---:|---|
| `sem_controle` (no control device) | 0 | 2 | 5 | 10 | — |
| `pare` (stop) | 10 | 8 | 15 | 20 | `stop`, `parada` |
| `rotatoria` (roundabout) | 8 | 5 | 12 | 15 | `roundabout` |
| `semaforo` (signal) | 20 | 15 | 30 | 40 | `sinal`, `sinalizado`, `signal`, `traffic_signals` |
| `preferencial` (yield) | 0 | 5 | 12 | 20 | `give_way`, `yield`, `prioridade` |

The first four rows are the table from architecture decision A3; `preferencial` is a plugin extension (synonym of OSM `give_way`). Values `nenhum`, `livre`, `none`, or blank do not expand the node. The point layer accepts `controle` (or `tipo`, `control`) and optional per-movement override columns (`pen_frente_s`, `pen_direita_s`, `pen_esquerda_s`, `pen_retorno_s`, or short forms `pen_<mov>` / `<mov>_s`), which override the default table with `'usuario'` provenance. Default penalties reflect macroscopic reference delays for urban intersections (HCM / Ortúzar & Willumsen) and carry `'padrao'` provenance.

### 12.4 Flow-dependent approach delay (Akçelik)

When **Flow-dependent intersection delay (Akçelik approach)** (`atraso_fluxo = True`, unchecked by default) is enabled, the engine inserts one **virtual approach arc** ahead of the movement fan of each arriving leg at expanded nodes that have a control other than `sem_controle`:

$$\text{incoming real arc} \longrightarrow N_{\text{aprox}} \xrightarrow[\text{Akçelik }(t_0 = 0,\; C_{\text{aprox}},\; J_{\text{aprox}},\; T = 1\text{ h})]{\text{approach arc}} N_{\text{in}} \xrightarrow[\text{fixed }(\text{penalidade\_s}/60)]{\text{movement arc}} N_{\text{out}}$$

* **Sum with fixed penalty**: the flow on the approach arc is the total of all movements arriving on that link (`v_aprox`, in veh/h or PCE/h in multiclass mode). The approach delay $d_{\text{aprox}}(v_{\text{aprox}})$ is evaluated using the Akçelik function from [section 11.1](#111-formulas-and-derivatives) with $t_0 = 0$ and $T = 1.0\text{ h}$, and **adds** to each movement's fixed penalty (`penalidade_s`): the total intersection impedance for a movement is $d_{\text{aprox}}(v_{\text{aprox}}) + \text{penalidade\_s}/60$ (in minutes).
* **Integration across all engines**: as a standard VDF arc (`funcao_atraso = 'akcelik'`), it works seamlessly with deterministic equilibrium (MSA, FW, CFW, and BFW — supplying analytical derivative $t'(v)$ to curvature $H_a$), Dial SUE, multiclass assignment, ODME, and skims. Under AoN ($t_0 = 0$), only fixed penalties affect free-flow routing. When disabled (`atraso_fluxo = False`), no approach arc is created and outputs are identical to fixed-penalty mode.
* **Defaults by control type** (`CAPACIDADE_APROX_PADRAO_VPH` and `AKCELIK_J_APROX_PADRAO`, macroscopic reference values following Akçelik 1991 / HCM):

| Control (`controle`) | Default capacity `cap_aprox` (veh/h) | Default $J$ (`j_aprox`) | Macroscopic reference |
|---|---:|---:|---|
| `semaforo` (signal) | 900 | 0.8 | Saturation flow of 1,800 veh/h with $g/C = 0.5$ |
| `pare` (stop) | 450 | 0.8 | Stop control |
| `preferencial` (yield) | 700 | 0.4 | Give way / yield control |
| `rotatoria` (roundabout) | 1,200 | 0.4 | Roundabout entry |
| `sem_controle` (no device) | — | — | No approach arc (fixed penalties only) |

* **Per-intersection overrides and provenance**: the control point layer accepts optional columns `cap_aprox` (alias `capacidade_aprox`, finite $> 0$, in veh/h or PCE/h in multiclass) and `j_aprox` (alias `akcelik_j`, finite $\ge 0$). Supplied values override the defaults above with `'usuario'` provenance (otherwise `'padrao'`); invalid values emit a log warning and fall back to the control's default.
* **Macroscopic nature**: this is a strategic-planning approximation per arriving leg, **not** an operational HCM analysis (no signal cycle timing, phasing, explicit effective green, or opposing-flow conflict).

### 12.5 From/to rules (user table)

The turn-rules table specifies directed **`de` → `para`** pairs on network identifiers (`link_id` or `arc_id`):

* **Required fields**: `de` (aliases: `de_link`, `from_link`, `link_de`, `from_arc`) and `para` (aliases: `para_link`, `to_link`, `link_para`, `to_arc`).
* **Prohibition or penalty**: an **empty/missing `penalidade_s`** (`penalidade`, `atraso_s` — seconds $\ge 0$) without an explicit `proibido` **prohibits the movement** (same semantics as OSM `type=restriction`); a number applies that penalty. The `proibido` field (`proibida`, `proibir` — boolean) makes the intent explicit: `True` prohibits; `False` without `penalidade_s` is a no-op ignored with a warning.
* **Optional fields**: `no` (`node`) to restrict the rule to a specific intersection node, and `origem` (`proveniencia`, `fonte`, `source`; default `'usuario'`).
* **Network matching**: when referenced by `link_id`, the plugin finds all `(arc_in, arc_out)` pairs sharing a common node (`arc_in.to_node == arc_out.from_node`). For U-turn rules on the same link (`de == para`), only opposite directions of the same link are matched (avoiding blocking straight continuation across a connector-split link). Invalid rules, rules without a common node, or duplicates emit warnings in the log (on duplicates, the last definition wins).

To load OpenStreetMap turn prohibitions directly without manually converting them into this table, see [section 12.6](#126-importing-osm-typerestriction-relations). When both sources are supplied together, rules from this user table take precedence over imported OSM restrictions.

### 12.6 Importing OSM `type=restriction` relations

The [`traffic/restricoes_osm.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/restricoes_osm.py) module (`ler_arquivo` and `regras_de_restricoes`) reads OpenStreetMap **`type=restriction`** relations and converts them into prohibition rules (`proibido = True`, `origem = 'osm'`) for `movimentos.expandir`:

* **Supported formats**: **OSM XML** (`.osm` / `.xml`, root `<osm>`) and **Overpass JSON** (`.json`, object containing `elements`, including `out geom;` exports with inline member coordinates/geometry). The format is auto-detected from file content.
* **Tags and accepted types**: reads relations with `type = restriction` or `type = restriction:motorcar`, using the `restriction` tag first and falling back to `restriction:motorcar` when it is absent. Modal-only relations for other modes (e.g. only `restriction:bicycle`) are silently ignored. All 8 single-node types are supported:
    - **Negative restrictions** (`no_left_turn`, `no_right_turn`, `no_straight_on`, `no_u_turn`): emit **1 prohibition rule** for `arc_in -> arc_out`.
    - **Exclusive restrictions** (`only_left_turn`, `only_right_turn`, `only_straight_on`, `only_u_turn`): automatically expand into rules **prohibiting every other real outgoing arc** at that node from `arc_in` (other than the allowed `arc_out` and `arc_in` itself).
* **`except` tag**: the assignment engine does not model per-class turn bans, so `except` is **ignored** for other modes/classes (e.g. `bicycle`, `psv`, `bus`, or `hgv`, keeping the turn prohibited for road traffic); only when a generic `restriction` explicitly lists `motorcar` or `motor_vehicle` in `except` is the relation skipped as inapplicable to cars.
* **Geometric matching to the network**: in the panel, OSM coordinates (`EPSG:4326`) are reprojected to the network's metric working CRS. `regras_de_restricoes` then (1) snaps `via` to the closest real network node within **`15 m`** (`TOL_VIA_PADRAO_M`), and (2) picks the real arriving and departing arcs at that node whose tangent vectors best match `from` and `to` within **`45°`** (`TOL_ANG_PADRAO_GRAUS`).
* **Log warnings**: relations are skipped with an explicit warning when `via` is a `way` (multi-arc restriction, unsupported), when a required member (`from`/`via`/`to`) is missing from the relation or the file, when multiple `from`/`via`/`to` members exist, when `via` is not an extremity of `from` or `to`, when the restriction type is unknown, when reprojection fails, when `via` lies beyond `15 m` of any network node, or when `from`/`to` have degenerate geometry or no matching arc within `45°`.
* **User-rule precedence**: OSM rules are placed **before** the user's *Prohibited/penalized turns* table, so **user rules always take precedence** on any conflicting `(no, arc_in, arc_out)` pair (allowing, for instance, overriding an OSM ban with a custom penalty or lifting it).
* **GISBR limitation**: the **GISBR plugin does not yet provide OSM `type=restriction` relations** (it supplies only road geometries and attributes). To use OSM turn restrictions, export an `.osm`/`.xml` extract or Overpass `.json` query for the study area and choose that file in the panel.

### 12.7 What was left for later

* **Signal timing and operational HCM (Chapters 19–22)**: approach delay (section 12.4) is optional and macroscopic; cycle lengths, phasing, green-wave progression, explicit effective green ($g/C$), and queue spillback remain out of scope.
* **Per-movement capacity and opposing-flow conflict**: the approach arc aggregates total arriving leg volume, without per-movement VDFs or dynamic left-turn delay from opposing traffic.
* **Multi-arc restrictions (`via` as a way)**: only single-node restrictions (`de_arc -> para_arc`) are modelled; OSM relations with a `via` way are ignored with a warning.
* **Per-class exceptions and time-conditional bans**: OSM restrictions apply uniformly across all vehicle classes (no mode-specific `except` for buses/trucks and no time-of-day restrictions).
* **Automatic extraction via GISBR**: there is no automatic extraction of `highway=traffic_signals`/`stop`/`give_way` and GISBR does not yet supply `type=restriction` relations.
* **Left-hand traffic**: the default penalty table assumes right-hand traffic (left turns penalized more heavily than right turns).

---

## 13. Capacity by urban functional class

For urban networks (such as OpenStreetMap extracts), the plugin recognizes the **`classe_funcional`** parameter (candidate fields: `classe_funcional`, `highway`, `fclass`, `hierarquia`, `classe_via`), resolved in the first pass of [`traffic/params.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/params.py). Ramp/link variants ending in `_link` (e.g. `motorway_link`, `trunk_link`, `primary_link`, `secondary_link`, `tertiary_link`) are normalized automatically to their base class.

When the class is recognized and `capacidade` was not supplied (`capacidade <= 0`, sentinel `0.0`), [`traffic/network.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/network.py) computes per-direction capacity directly as:

$$C = C_{\text{lane}}(\text{class}) \times \text{lanes}$$

(in veh/h per direction, or PCE/h in multiclass mode) and tags the arc **`escopo = 'urbano'`** instead of running the highway HCM procedure. Any `lanes`, `vel_livre`, or `capacidade > 0` present on the feature, in a complementary layer, or entered/fixed by the user **always takes precedence** over the table (preserving `escopo = 'urbano'`). Missing or unrecognized classes (e.g. `track`) fall back to the highway rule (HCM Ch. 12/15).

### Default parameters and capacity by functional class (A4)

| `classe_funcional` (OSM `highway`) | Default lanes / dir (`lanes`) | Default free-flow speed (`vel_livre`, km/h) | Default capacity / lane (veh/h/lane) | Resulting default capacity (veh/h/dir) |
|---|---:|---:|---:|---:|
| `motorway` | 2 | 80 | 2,000 | 4,000 |
| `trunk` | 2 | 80 | 1,800 | 3,600 |
| `primary` | 2 | 60 | 900 | 1,800 |
| `secondary` | 1 | 60 | 800 | 800 |
| `tertiary` | 1 | 40 | 700 | 700 |
| `unclassified` | 1 | 40 | 600 | 600 |
| `residential` | 1 | 30 | 500 | 500 |
| `living_street` | 1 | 30 | 300 | 300 |
| `service` | 1 | 30 | 400 | 400 |

### Source of each number

| Number | Source | Status |
|---|---|---|
| `vel_livre` of the urban classes | **CTB** (Brazilian Traffic Code, Law 9,503/1997), **art. 61, §1, I**: expressway 80 km/h, arterial 60 km/h, collector 40 km/h, local 30 km/h. Mapping OSM classes to those categories is the plugin's: `motorway` and `trunk` → expressway; `primary` and `secondary` → arterial; `tertiary` and `unclassified` → collector; `residential`, `living_street` and `service` → local | National source |
| Lanes per direction (`lanes`) | Plugin default, for when OSM carries no `lanes` | No published source |
| Capacity per lane (`cap_faixa`) | **Macro-model default adopted by the plugin**; order of magnitude checked against osm2gmns's `default_capacity_dict` (of North American origin) and typical planning ranges (HCM 6th Edition; Ortúzar & Willumsen) | **No published national source — explicit pending item** |

### Provenance and user override

* **Approximate nature (Rule D7)**: the capacity-per-lane and lane values are **not** an official Brazilian standard (DNIT/CET); they carry **`padrao`** provenance and should be overridden by local counts, actual lane counts or measured capacities whenever available. See the full resolution cascade in [HCM Parameters and the Provenance Rule](parametros-hcm.en.md).
* **User class table (CSV)**: the panel's *Class table (CSV)* field accepts a file with the columns `classe,lanes,vel_livre,cap_faixa`, comma- or semicolon-separated; empty cells keep the class default, and an unknown class or invalid value stops the read with the line number. A value coming from the CSV has **`usuario`** provenance; a value present on the feature (for example OSM's `maxspeed`) still prevails as `oficial`.
* **`_link` classes**: use the base class row.
