# Assignment Methods and Operational Scope

This page details the traffic assignment methods available in **Desire Lines**, the conceptual differences between the synthetic-network and real-network approaches, the approximate Level of Service (LOS) classification, the scope limitations in urban areas, the performance envelope of the assignment engine, and the macro-simulation calibration procedure using GEH against counts.

---

## 1. Traffic Assignment Methods

The plugin provides five main methods for assigning traffic onto road networks (defined in the [`traffic/assignment.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/assignment.py) module): **All-or-Nothing (AoN)**, **Method of Successive Averages equilibrium (MSA + BPR)** and **Frank-Wolfe equilibrium (FW + BPR)** (the recommended default method) and its **conjugate (CFW + BPR)** and **biconjugate (BFW + BPR)** variants.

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

**Notation** (per arc $a$): $x$ is the current flow; $y$ the AoN at times $t(x)$; $s$ the most recent target direction; $s_{prev}$ the one before; $H_a = t'_a(x_a) = t_0\,\alpha\,\beta\,x_a^{\beta-1}/c^{\beta}$ (0 if $x_a \le 0$ or $\beta = 0$); and $\langle u, w\rangle_H = \sum_a H_a u_a w_a$.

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

### 1.5 When to use Frank-Wolfe vs. MSA

| Criterion | Frank-Wolfe + BPR (Recommended) | MSA + BPR |
|---|---|---|
| **Convergence speed** | **Fast**: mean error < 0.5% at 100 iterations; on Sioux Falls, gap < 0.001 from iteration 132 | **Slow**: with the $1/k$ step, on Sioux Falls the gap only drops below 0.001 at iteration 915 |
| **Update step** | Optimal ($\lambda$ via line search on Beckmann's function) | Predetermined ($1/k$) |
| **Usage recommendation** | **First choice** for any planning study, traffic modelling and real projects | Academic/teaching use, historical comparisons, or as a baseline for methods without line search |

---

## 2. Comparison of Methods in Desire Lines

| Feature | Synthetic AoN (Delaunay — Tab 3) | Highway AoN (Highway Panel) | MSA + BPR (Highway Panel) | Frank-Wolfe + BPR (Highway Panel) | CFW + BPR (Highway Panel) | BFW + BPR (Highway Panel) |
|---|---|---|---|---| --- | --- |
| **Network type** | **Synthetic** (Delaunay triangulation between centroids) | **Real** (SNV/DER road network via GISBR) | **Real** (SNV/DER road network via GISBR) | **Real** (SNV/DER road network via GISBR) | **Real** (SNV/DER road network via GISBR) | **Real** (SNV/DER road network via GISBR) |
| **Passes / Iterations** | Single pass (1-shot) | Single pass (1-shot) | Iterative (1/k step) | Iterative (optimal step λ) | Iterative (conjugate direction, optimal step λ) | **Panel default** — iterative (two previous directions, optimal step λ), 500 it, gap 1e-4 |
| **Considers capacity?** | No (abstract network with no physical attributes) | Yes (computes HCM, but does not feed back time) | Yes (computes HCM and feeds back times via BPR) | Yes (computes HCM and feeds back times via BPR) | Yes (computes HCM and feeds back times via BPR) | Yes (computes HCM and feeds back times via BPR) |
| **Route redistribution?** | No | No | Yes (redistributes traffic with a 1/k step) | Yes (redistributes traffic with an optimal step) | Yes (redistributes traffic with a conjugate direction) | Yes (redistributes traffic with two previous directions) |
| **Interpreting `v/c > 1`** | N/A | Diagnosis of local overload | Tendency toward equilibrium | Tendency toward rigorous equilibrium | Tendency toward rigorous equilibrium | Tendency toward rigorous equilibrium |
| **Performance / Convergence** | Instantaneous | One pass (equilibrium: one per iteration) | Moderate (slow asymptotic convergence) | Fast and accurate (accelerated convergence) | Faster than FW in iterations (section 6) | At tight gaps (≤ 1e-4), fewer iterations than CFW (section 6) |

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

## 4. Operational Scope and Urban Flagging

### 4.1 Highway-Only Scope (Decision D2)

The Desire Lines capacity calculation module was developed specifically for **rural and intercity highways**:

* **Two-lane highways**: Full procedure according to **HCM 6th Edition, Chapter 15**.
* **Multilane highways and freeways**: Full procedure according to **HCM 6th Edition, Chapter 12**.

**Out of scope**: Signalized intersections, urban crossings, roundabouts, ramps and weaving sections (HCM Chapters 16 to 19). The official SNV/DNIT dataset does not provide urban operational parameters (such as signal cycle lengths, phasing and distances between intersections), which makes rigorous application of the urban HCM impossible without inventing data.

### 4.2 Warning and Flagging of Urban Crossings (Decision D11)

On urban-crossing segments integrated into the highway network, the actual capacity of the road is governed by signal controls and intersections, not by the geometric characteristics of the segment. Applying the highway formula to these segments **overestimates the actual capacity of the urban road**.

To handle this limitation with full transparency:

1. **Connectivity preserved**: The plugin **does not remove** urban crossings from the graph, preserving the integrity of the shortest transport paths.
2. **Scope flagging**: Each urban arc processed is tagged with the attribute `escopo = 'urbano'` (while the others receive `escopo = 'rodoviario'`).
3. **Log warning**: When the capacity calculation and assignment finish, the plugin log explicitly reports the number of urban segments that were processed with the highway approximation.
4. **Filtering by the analyst**: The analyst can use the `escopo` field to isolate or filter urban segments in reports and cartographic post-processing.

---

## 5. Performance Envelope (Decision D4)

To work around the performance limitations of QGIS's native C++ network engine — which does not allow arc costs to be updated in place without rebuilding the whole graph at every equilibrium iteration — Desire Lines uses its own **pure-Python graph engine** ([`traffic/graph.py`](https://github.com/d-camargo/desire_lines/blob/main/desire_lines/traffic/graph.py)).

### Processing Capabilities and Limits

* **Recommended network size**: Comfortable for networks with up to **~50,000** directed arcs.
* **Equilibrium iterations**: Excellent performance with the default of **500 iterations** of BFW (or with Frank-Wolfe/MSA) on state-level and regional study areas.
* **Dijkstra per origin**: The shortest-path search runs **once per unique origin** (not per individual OD pair), drastically reducing total processing time.
* **AoN speed-up**: Since All-or-Nothing assignment performs only a single Dijkstra pass, it is proportionally faster than the equilibrium methods, which repeat that pass at every iteration (up to **500** by default), making it possible to process larger networks in a few seconds.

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

Assignment and HCM capacity always operate in **peak-hour directional** flows. *Matrix unit* supports three options (in both single-class and multiclass modes):

* **veh/h (peak hour)**: no temporal conversion ($K = 1$).
* **veh/day (AADT)**: requires the peak-hour factor $K$ ($0 < K \le 1$).
* **veh/period (N hours)**: requires the period duration $N > 0$ (in hours) and the peak-hour factor $K$ ($0 < K \le 1$), which converts the demand accumulated over the $N$-hour period to the peak hour.

When the OD matrix holds **two-way** demand (*Two-way matrix*), the **directional factor** $D$ ($0.5 \le D \le 1$, required when checked; $D = 1$ otherwise) is also applied. The combined conversion factor (`fator_conversao`) is:

$$f = K \cdot D, \qquad q_{\text{hour,dir}} = f \cdot q_{\text{input}}$$

applied to **all demand** (every class in multiclass mode). A value of `0` in any required field ($N$, $K$, or $D$) means "not informed" and blocks the run. The unit (`unidade_matriz`), period (`periodo_h`), $K$ (`fator_k`), $D$ (`fator_d`), and combined factor (`fator_conversao`) are written to `stats`, the `_resumo` table, and the final message, along with the $1/K$ or $1/f$ calibration hint (which can also be applied explicitly via the *Use 1/f from matrix unit* button on the Calibration tab).

### 9.4 Sources of the PNT preset

PNT is the **Pesquisa Nacional de Tráfego** (Brazilian National Traffic Survey). The plugin preset uses:

* **Classes**: DNIT (2018), *Síntese do desenvolvimento técnico-científico da metodologia do VMDa* — 2016-2017 PNT matrices in Light Vehicles (L), Heavy_I (P_I; trucks and buses with up to 4 axles) and Heavy_II (P_II; trucks with 5 or more axles).
* **PCE**: DNIT (2026), *Síntese da metodologia para estimativa do VMDa 2025*, item iii — PCE 1 for light and 2 for heavy vehicles. DNIT aggregates P_I and P_II as Heavy; so both get 2.
* **K = 0.10**: hourly-capacity ÷ daily-capacity ratio of the DNIT (2026) capacity-by-road-type table, with daily capacity = 10 × hourly capacity. It is an **inference from the table, not a declared K**.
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
