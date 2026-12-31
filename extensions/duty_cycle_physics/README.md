# Clock & Duty-Cycle Physics Audit

**Audit date:** December 30, 2026 UTC  
**Script:** [audit_clock_physics.py](audit_clock_physics.py) · **Machine-readable results:** [clock_physics_results.json](clock_physics_results.json)  
**Tables:** [poisson_thinning_era_summary.csv](poisson_thinning_era_summary.csv) · [poisson_thinning_bins.csv](poisson_thinning_bins.csv) · [equivalent_lanes_audit.csv](equivalent_lanes_audit.csv) · [duty_cycle_scaling.csv](duty_cycle_scaling.csv) · [red_team_models.csv](red_team_models.csv)

All upstream data (`data/`, `results/`, `review/`, and `extensions/satoshi-bitcoin-ledger/`) were accessed strictly read-only. Every reproduction check against `review/ledger.json` agrees to `< 10⁻¹²`.

---

## 1. Zero-Free-Shape-Parameter Inhomogeneous Poisson Thinning Test

### Resolving Finding 1's Main Caveat

In the main study (`README.md` Finding 1 and `results/timing.json`), subtracting `11.1 s` per ExtraNonce step yields an aggregate remainder $R = \Delta t - 11.1\,\Delta E$ that is flat on $[300, U]$ (`KS = 0.0075` in Era 1), subject to an explicit caveat:

> *"Caveat: the flat shape is an aggregate. In the first window, gaps with no other miner's block in between (7,942) thin out toward the ceiling, while gaps that contain other blocks (2,898) rise toward it."*

Under the physical elapsed-time model

$$T_i = R_i + 11.1\,\Delta E_i, \qquad R_i \sim \text{Uniform}[300, U] \perp (\Delta E_i, \text{external miners}),$$

external peer blocks arrive during real wall time $T_i$ as a locally inhomogeneous Poisson process with rate $\lambda_{\text{ext}}(h_i)$:

$$N_{\text{peer}, i} \mid (R_i = r, \Delta E_i) \sim \text{Poisson}\!\big(\lambda_{\text{ext}}(h_i)\,(r + 11.1\,\Delta E_i)\big).$$

Because a longer draw $r \in [300, U]$ exposes the interval to external miners for longer real time, conditioning on $N_{\text{peer}} = 0$ (adjacent Patoshi blocks) multiplies the flat density $1/(U - 300)$ by the exponential survival factor $e^{-\lambda_{\text{ext}}(h_i)(r + 11.1\,\Delta E_i)}$, tilting `adjacent` downward and `interleaved` ($N_{\text{peer}} \ge 1$) upward while their sum remains strictly uniform.

### Strict Zero-Parameter Estimation Protocol

To avoid any circularity or shape tuning:
1. Partition the chain into fixed, non-overlapping 500-height windows $[500w, 500(w+1)-1]$.
2. Count **only blocks outside the active Patoshi nonce lanes** in each window, divide by the exact geometric outside-lane fraction $1 - m(h) W / 2^{32}$ (where $W = 163{,}840{,}000$ and $m(h) \in \{5, 4, 3, 2\}$ is the active lane count; using fixed $m = 5$ across all eras yields nearly identical results, $\chi^2 = 155.39$ vs $158.45$), and divide by total header elapsed seconds in that window. Lopp's gap counts and histogram shapes are never touched.
3. Integrate the generative uniform density $\frac{1}{U - 300}$ times the Poisson point probabilities $P(N_{\text{peer}} = k \mid r, \Delta E_i)$ across each of the 12 equal bins of $[300, U]$ via Gauss–Legendre quadrature for $k = 0, 1, 2, \ge 3$ ($12 \times 4 = 48$ cells per era, $\text{df} = 47$ since only total era count $N$ is fixed).

### Results Across All Four Eras (`192` cells, `188` df, `0` fitted shape parameters)

| Era (Heights, Ceiling $U$) | $N$ in Window | Obs vs Pred $k=0$ | Obs vs Pred $k=1$ | Obs vs Pred $k=2$ | Obs vs Pred $k \ge 3$ | $k=0$ $\chi^2_{12}$ ($R^2$) | Joint 48-Cell $\chi^2_{47}$ ($p$) | Joint Deviance $G^2_{47}$ ($R^2$) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Era 1** (`2000–16563`, $1500\text{ s}$) | 10,747 | 7,913 / 7,875.5 | 2,312 / 2,367.8 | 445 / 434.0 | 77 / 69.8 | **5.25** (0.9501) | **23.06** ($p = 0.9987$) | **24.45** (0.9987) |
| **Era 2** (`16564–24230`, $2700\text{ s}$) | 4,822 | 3,135 / 3,167.9 | 1,235 / 1,250.3 | 351 / 322.5 | 101 / 81.3 | **4.86** (0.9580) | **54.16** ($p = 0.2199$) | **49.27** (0.9940) |
| **Era 3** (`24231–26918`, $7200\text{ s}$) | 714 | 163 / 158.4 | 169 / 172.7 | 138 / 141.7 | 244 / 241.2 | **16.56** (0.9304) | **41.20** ($p = 0.7106$) | **39.88** (0.9035) |
| **Era 4** (`26919–49973`, $5100\text{ s}$) | 3,652 | 383 / 337.5 | 470 / 476.1 | 471 / 485.3 | 2,328 / 2,353.1 | **17.94** (0.9599) | **40.03** ($p = 0.7545$) | **38.68** (0.9913) |
| **Combined 4 Eras (192 cells)** | **19,935** | **11,594 / 11,539.3** | **4,186 / 4,266.9** | **1,405 / 1,383.5** | **2,750 / 2,745.4** | — | **158.45** ($\text{df}=188, p = \mathbf{0.9426}$) | **152.28** ($p = \mathbf{0.9735}$) |

*(Using fixed 5-lane outside scaling across all 4 eras gives combined $\chi^2_{188} = 155.39, p = 0.9609$, $G^2_{188} = 150.17, p = 0.9803$.)*

### Exact Conditional Tilt & KS Recovery for $N_{\text{peer}} = 0$

| Era | Overall Mean $R$ (s) | Observed $E[R \mid k=0]$ (s) | Zero-Param Predicted $E[R \mid k=0]$ (s) | KS($k=0$ vs Flat Uniform) Obs / Pred | KS($k=0$ Obs vs Thinned CDF) ($p$-value) |
|---|---:|---:|---:|---:|---:|
| **Era 1** ($U=1500$) | 902.64 | **862.69** | **860.92** | 0.0508 / 0.0489 | **0.0074** ($p = 0.7784$) |
| **Era 2** ($U=2700$) | 1,498.38 | **1,369.38** | **1,371.10** | 0.0870 / 0.0807 | **0.0090** ($p = 0.9591$) |
| **Era 3** ($U=7200$) | 3,871.03 | **2,343.74** | **2,093.49** | 0.3165 / 0.3700 | **0.0858** ($p = 0.1716$) |
| **Era 4** ($U=5100$) | 2,683.91 | **1,388.85** | **1,337.88** | 0.4415 / 0.4429 | **0.0414** ($p = 0.5130$) |

**Conclusion:** In Era 1, inhomogeneous Poisson thinning with zero free parameters predicts the 12-bin adjacent histogram `[780.9, 755.6, 731.1, 707.4, 684.6, 662.6, 641.3, 620.8, 600.9, 581.8, 563.2, 545.4]` against `[766, 770, 742, 700, 705, 658, 641, 609, 584, 605, 597, 536]` ($\chi^2 = 5.25$, $\max |z| = 1.42$), predicts $E[R \mid N_{\text{peer}} = 0] = 860.92\text{ s}$ vs $862.69\text{ s}$ observed (`1.77 s` discrepancy across a `1,200 s` window), and collapses the adjacent KS statistic from `0.0508` ($p = 3.5 \times 10^{-18}$ against flat uniform) down to **`0.0074` ($p = 0.778$ against the thinned CDF)**. Finding 1's caveat is positive physical confirmation that $R \sim \text{Uniform}[300, U]$ represents real elapsed wall-clock time open to external block arrivals.

---

## 2. Explaining the Equivalent-Lanes Deficit (`26,919–49,973`)

In `review/ledger.json`, `equivalent_lanes` is `5.016` (`2000–16563`), `5.059` (`16564–18015`), and `2.051` (`21467–24228 after 255`), but dips below `2.00` across `26919–49973` (pooled multi-retarget geometric MLE on Lopp's list: **`1.8304` lanes**, $117{,}398$ increments across $3{,}741$ links vs $107{,}588.8$ expected at $2.000$ lanes, $\text{LR} = 30.27, p = 3.76 \times 10^{-8}$), before returning to `2.021` and `1.944` on `extension.py`'s timestamp-blind paths in `50000–54316`.

### Pooled Multi-Retarget Geometric MLE Across Label Sets (`26,919–49,973`, 10 Retarget Periods)

| Attribution / Link Set | Positive Links | Total Increments | Expected Increments ($k=2$) | Pooled $k_{\text{eq}}$ MLE | $\text{LR}$ vs $k=2.00$ ($p$-value) |
|---|---:|---:|---:|---:|---:|
| **Grogan `PATOSHI_HIGH` only** | 3,608 | 116,055 | 102,524.9 | **1.7775** | $52.18$ ($5.1 \times 10^{-13}$) |
| **Lopp (`review/ledger.json` baseline)** | 3,741 | 117,398 | 107,588.8 | **1.8304** | $30.27$ ($3.8 \times 10^{-8}$) |
| **Grogan `PATOSHI_HIGH + PATOSHI_MED`** | 3,774 | 116,267 | 109,297.8 | **1.8574** | $21.15$ ($4.3 \times 10^{-6}$) |
| **Grogan `HIGH + MED + BORDERLINE`** | 3,803 | 116,411 | 110,495.8 | **1.8702** | $17.51$ ($2.9 \times 10^{-5}$) |
| **Grogan `HIGH + MED` (single-cycle in-window $299 \le R \le 5101$)** | 3,694 | 109,695 | 106,598.9 | **1.9115** | $7.68$ ($5.6 \times 10^{-3}$) |
| **Grogan `HIGH + MED + BORDERLINE` (in-window)** | 3,730 | 111,002 | 108,221.4 | **1.9172** | $6.76$ ($9.3 \times 10^{-3}$) |

### Quantitative Test of Mechanisms M1, M2, and M3

1. **Mechanism M1 — Bitcoin v0.1 `BitcoinMiner` Peer-Block Parent Interruption (`++bnExtraNonce`):**
   - **M1a (Active-sweep interruption, confirmed minor contributor: `-0.0161` lanes):** In Bitcoin v0.1 `main.cpp`, `txNew.vin[0].scriptSig << nBits << ++bnExtraNonce` executes at template creation and `if (pindexPrev != pindexBest) break;` aborts the inner hashing loop when a peer block arrives during an active `11.1 s` sweep. Across `26919–49973`, $\lambda_{\text{ext}}(h)\cdot 11.1\text{ s} \in [0.0107, 0.0240]$, yielding exact expected sweep efficiency $\eta = \frac{1 - e^{-\lambda_{\text{ext}}\tau}}{\lambda_{\text{ext}}\tau} = 0.9919$ (weighted loss **`0.806%`**, reducing `2.0000` lanes to **`1.9839`**, or **`-0.0161` lanes**).
   - **M1b (Pre-sleep template allocation + wakeup abort, falsified at high difficulty & at $N_{\text{peer}} = 0$):** Allocating `++bnExtraNonce` before the `[300, 5100]` pause and discarding it if a peer block arrived during sleep wastes at most $\le 1$ increment per link. At difficulty `4.53–6.09` (`expected_mean = 59.9–80.3`), $+0.95$ increments lowers `2.000` to only `1.953–1.956` (failing to explain `1.815–1.899`). Moreover, in `26919–32255` (`diff = 1.0`), $\text{corr}(\Delta E, R) = 0.0147$ ($p = 0.589$), and links with **$N_{\text{peer}} = 0$** (zero peer arrivals!) already average `13.181` steps versus the exact Bayes-tilted 2-lane prediction $(1 - (1 - q_2)e^{-11.1\lambda})^{-1} = 12.163$ steps.

2. **Mechanism M2 — Classifier Errors in Lopp's List (`step > 0` Ratchet Bias & Interior Telescoping):**
   - **M2a (`step > 0` False-Positive Ratchet Bias):** Removing Lopp's 68 false positives and adding 94 missed Patoshi blocks via Grogan `HIGH+MED` recovers **`+0.0270` lanes** (`1.8304 -> 1.8574`; `+0.0398` with `BORDERLINE`). Crucially, under `review/ledger.py`'s `step > 0` filter, an external collision block whose `extraNonce` undershoots `e[prev]` or overshoots `e[next]` keeps the fake upward jump and drops the negative jump, injecting phantom counter increments without adding links. Across 67 Lopp false positives in `26919–49973`, this ratchet injects **`+2,637` phantom increments** (e.g., `#46,844` in inactive lane 4: `947 -> 319 -> 1235` injects `+628` increments; `#44,838`: `574 -> 59 -> 714` injects `+515`; `#46,776`: `495 -> 61 -> 575` injects `+434`).
   - **M2b (Missed Low-`byte-79` Interior Blocks Telescoping the Denominator):** Omitting an interior block $h_{\text{mid}}$ inside a rising run preserves the numerator $(e_3 - e_2) + (e_2 - e_1) = e_3 - e_1$ while reducing `links` by 1. Tightening from Grogan `HIGH+MED` to `HIGH`-only drops `equivalent_lanes` to `1.7775`. Comparing Grogan `HIGH+MED` (`3,812` blocks) against the classifier-free gross nonce-excess estimator $\hat{K}_{\text{gross}} = N - O / (1 - 2W/2^{32}) = \mathbf{3{,}889.8}$ blocks shows a residual `2.00%` recall gap (`~78` low-`byte-79` blocks), accounting for **`-0.0400` lanes**. This same telescoping explains why `50000–54316` gives `2.021` / `1.944` on `extension.py`'s `blind` paths (`371` blocks, `362` links) versus `1.898` / `1.831` on Grogan `HIGH+MED` (`350` blocks, `341` links — `21` fewer interior low-`byte-79` blocks across the same counter spans).

3. **Mechanism M3 — Partial-Lane Scan Truncation vs Whole-Cycle Unrecorded/Orphaned Wins:**
   - **Deterministic partial-lane truncation is falsified:** Across `3,812` Grogan `HIGH+MED` blocks in `26919–49973`, Lane 0 and Lane 2 win equally (`1,903` vs `1,909`, binomial $p = 0.935$), and within-lane position $\text{pos} = (\text{inner} \bmod W)/W$ is uniform across all 10 deciles (`mean = 0.5013`, `KS = 0.0125`, $p = 0.583$; on `u >= 0.25` anchors `mean = 0.4988`, $\chi^2_9 = 12.44$, $p = 0.190$, deciles `[281, 269, 287, 309, 293, 255, 306, 293, 299, 253]`). Neither lane has an unsearched tail.
   - **Multi-cycle unrecorded/orphaned wins (`-0.0696` lanes):** Out of `80` positive-step Grogan `HIGH+MED` links exceeding the `5,101 s` timer ceiling in `26919–49973`, **77 (`96.25%`) fall strictly inside `(5,101, 10,200] s = 2 × [300, 5,100] s`** with `~2.4×` mean counter step, and **65 of those 77 have no unlabelled rising lane-0/2 block on the canonical chain**. For two independent draws $R_1, R_2 \sim \text{Uniform}[300, 5100]$, $P(R_1 + R_2 > 5100) = 1 - \frac{1}{2}(4500/4800)^2 = 0.56055$. Thus `77` visible double-window intervals imply $77 / 0.56055 = \mathbf{137.4}$ total double-cycle events (`60.4` hidden inside `[600, 5100] s`), corresponding to a **`3.48%` whole-cycle loss rate** (consistent with orphaned Patoshi blocks when external miners produced 85–90% of network blocks, or aborted/unbroadcast cycles that re-entered the `[300, 5100]` timer without resetting `bnExtraNonce`), accounting for **`-0.0696` lanes**.

### Complete Deficit Budget (`26,919–49,973`)

| Component | Lane Impact | Cumulative $k_{\text{eq}}$ |
|---|---:|---:|
| Physical full-sweep capacity (`S0 + S2`, uniform within-lane coverage) | — | **2.0000** |
| **M1a:** Active-sweep peer parent interruption ($\lambda_{\text{ext}} \cdot 11.1\text{ s}$) | `-0.0161` | 1.9839 |
| **M3 (whole-cycle):** Unrecorded/orphaned double-cycle wins (`77 / 0.56055 = 137.4` cycles) | `-0.0696` | 1.9143 *(cf. `1.9115–1.9172` in-window)* |
| **M2b:** Residual low-`byte-79` recall gap (`Grogan HIGH+MED` `3,812` vs $\hat{K}_{\text{gross}} = 3,889.8$) | `-0.0400` | 1.8743 *(cf. `1.8574–1.8702` Grogan)* |
| **M2a+b:** Lopp `step > 0` FP ratchet spikes (`+2,637` phantom increments) & FN delta vs Grogan | `-0.0271` | **1.8473** *(vs **`1.8304`** observed Lopp MLE)* |

---

## 3. Red-Teaming Non-Timer Explanations & Burst-Rate Physics (`seed=20261230`)

### Simultaneous Test Against All Three Era-1 Observables (`N = 10,840`)

| Model (`seed=20261230`) | `< 299 s` Links | `> 1501 s` Links | KS vs Uniform$[300,1500]$ | Solo-Peer Nonce Tertiles (M) | Peer Nonce $r_{\text{within}}$ / $r_{\Delta E=1}$ | Expected Hits at `(e-1, t-11s)` vs Control | Passes All 3? |
|---|---:|---:|---:|---|---:|---:|:---:|
| **Observed Era 1 (`2000–16563`)** | **0** | 90 | **0.0075** | `68.2 / 114.4 / 168.4` | **0.4239 / 0.4562** | **11.0 vs 46.0** | **YES** |
| **Physical Burst (`73.8 MH/s`) + Uniform`[300, 1500]` Timer** | **0** | 4 | **0.0106** | `77.5 / 129.0 / 180.2` | **0.4314 / 0.4502** | **11.06 vs 48.83** | **YES** |
| **Red-Team (i-A): MTP Floor Clamping (`max(MTP+1, clock)`)** | 2,895 | 2,200 | 0.1631 | `67.8 / 121.4 / 182.6` | 0.0780 / **0.0000** | 48.83 vs 48.83 | **NO** |
| **Red-Team (i-B): Clock `+300 s` Ahead, No Sleep Timer** | 2,897 | 2,201 | 0.1633 | `70.1 / 126.8 / 182.1` | 0.0607 / **0.0000** | 48.83 vs 48.83 | **NO** |
| **Red-Team (ii): Continuous `4.3 MH/s` + Synthetic `+11 s` + Wall Reset** | 2,897 | 2,201 | 0.1633 | `70.2 / 116.3 / 178.4` | 0.0673 / **0.0000** | 0.0 vs 48.83 | **NO** |
| **Red-Team (iii): Post-Hoc Classifier `[300, 1500]` Truncation** | 0 | 0 | 0.1610 | `73.0 / 123.0 / 182.4` | 0.0962 / **0.0000** | 48.83 vs 48.83 | **NO** |

### Why Every Non-Timer Mechanism Fails

1. **Median-Time-Past (`max(GetMedianTimePast() + 1, clock)`) & Clock-Skew Proofs:**
   - Directly on the real Era 1 blockchain (`10,840` rising links), **0 of 10,840** blocks sit at `MTP(b-1) + 1`, **0 of 10,840** sit within `60 s` of `MTP(b-1) + 1`, the minimum slack is `+315 s`, and the median slack is **`+4,484.5 s`**. Because `MTP(b-1)` is the median of `b-11 .. b-1` (5 blocks *behind* the parent), `MTP(b-1) + 1` lies a median of **`3,530 s` earlier** than the previous Patoshi timestamp `t[a]`, and during consecutive Patoshi streaks clamping would produce `0–1 s` steps rather than `[300, 1500] s`. A constant `+300 s` clock offset cancels identically in `t[b] - t[a]`.
2. **Continuous Slow Mining (`~4.3 MH/s`, `~190.5 s` per `5W` step) Fails Within-Stratum Peer Nonces (`r = 0.000` at $\Delta E = 1$):**
   - Even if a continuous `4.3 MH/s` miner incremented `nTime` synthetically by `+11 s` per step during a block search (matching Test 3 by construction) and reset `nTime` to wall clock on each win, `t[b] - t[a]` equals true wall elapsed time $T_{\text{wall}} \approx 190.5\,\Delta E$. That produces `~2,897` links below `299 s` (every $\Delta E = 1$ link has $T_{\text{wall}} \le 190.5\text{ s}$!), `~2,201` overshoots above `1,501 s`, and `KS = 0.163`. Crucially, **holding $\Delta E = 1$ constant** (`1,939` links, `400` solo-peer gaps in `review/time_checks.json`), real peer ordinary nonces still ramp `66.2M -> 111.4M -> 168.9M` ($r = 0.4562$), whereas any continuous-mining model without a `[300, 1500] s` variable pause restricts $\Delta E = 1$ wall durations to `[0, 190.5 s]`, collapsing $r_{\Delta E = 1}$ to **`0.000`** and $r_{\text{within}}$ to **`0.067`**.
3. **Post-Hoc Classifier Window Selection Bias Fails Both Uniformity and the Lane-Occupancy Census:**
   - Truncating an exponential arrival stream to `[300, 1500]` leaves an exponential tilt (`KS = 0.161` vs `0.0075` observed) and discards `47.4%` of true blocks (`~9,800` blocks!), which would have to remain on-chain as unlabelled blocks inside the 5 lanes. In reality, across all `14,564` blocks in `2000–16563`, there are `2,979` outside-5-lane blocks, predicting $2979 \times \frac{5W/2^{32}}{1 - 5W/2^{32}} = \mathbf{702.8}$ uniform external collisions inside the 5 lanes against **`713` observed unlabelled inside-5-lane blocks** (a surplus of just **`+10.2` blocks**, leaving zero room for thousands of discarded blocks). Furthermore, a raw zero-classifier byte filter (`five_lanes & (u >= 0.50)` on adjacent heights, `n = 2,616` pairs, zero Lopp/timing/path logic) yields **`0` links below `299 s`**, **`99.58%` in `[299, 1501] s`**, and **`KS = 0.0149`**.

### Burst-Rate Implication (`14.76 MH/s` per Lane) & Out-of-Sample 12-Retarget Duty-Cycle Test

Sweeping $W = 163{,}840{,}000$ nonces in $11.1\text{ s}$ implies a per-lane burst rate of **`14.7604 MH/s`** (`73.802 MH/s` across 5 lanes at **`6.54%` active duty cycle** in Era 1, or `29.521 MH/s` across 2 lanes at **`5.72%` active duty cycle** in `26919–32255` at difficulty `1.00`).

This model makes a sharp, **zero-free-parameter out-of-sample prediction** across the 12 consecutive difficulty retargets from December 2009 (`26,919`, Diff `1.00`) to May 2010 (`54,316`, Diff `11.46`): if the miner kept its 2-lane burst rate (`29.521 MH/s`) and `[300, 5100] s` idle sleep (`mean 2,700 s`) fixed, rising difficulty $D$ must automatically convert idle sleep share into active hashing duty cycle $\delta(D) = \frac{11.1\,\mathbb{E}[\Delta E(D)]}{2700 + 11.1\,\mathbb{E}[\Delta E(D)]}$, causing effective time-averaged wall-clock hashrate $H_{\text{eff}}(D)$ to rise **7.3-fold without changing any timer or lane setting**:

- **Diff `1.000` (`26919–32255`):** Predicted duty `5.30%`, $H_{\text{eff}}$ **`1.51 MH/s`** vs Observed **`1.53 MH/s`** (`mean R = 2,641 s`)
- **Diff `1.819` (`38304–40319`):** Predicted duty `9.10%`, $H_{\text{eff}}$ **`2.63 MH/s`** vs Observed **`2.64 MH/s`** (`mean R = 2,676 s`)
- **Diff `3.781` (`42336–44351`):** Predicted duty `17.07%`, $H_{\text{eff}}$ **`4.99 MH/s`** vs Observed **`4.90 MH/s`** (`mean R = 2,734 s`)
- **Diff `6.085` (`48384–49973`):** Predicted duty `24.81%`, $H_{\text{eff}}$ **`7.28 MH/s`** vs Observed **`7.42 MH/s`** (`mean R = 2,628 s`)
- **Diff `7.820` (`50000–52415`):** Predicted duty `29.75%`, $H_{\text{eff}}$ **`8.74 MH/s`** vs Observed **`8.56 MH/s`** (`mean R = 2,824 s`)
- **Diff `11.464` (`52416–54316`):** Predicted duty `38.26%`, $H_{\text{eff}}$ **`11.26 MH/s`** vs Observed **`10.97 MH/s`** (`mean R = 2,739 s`)

Across all 12 retarget periods ([duty_cycle_scaling.csv](duty_cycle_scaling.csv)), this zero-parameter passive duty-cycle curve achieves **$R^2 = 0.9978$**.

**Neutral Epistemic Caveats:**
- `14.76 MH/s` per lane (`73.8 MH/s` across 5 lanes) does **not** identify the underlying hardware topology: five coordinated quad-core SIMD/SSE2 workers (`~14.8 MH/s` each), a multi-socket server/cluster sharing a work dispatcher, or custom software that coupled synthetic `+11 s` timestamp steps with ~12–30+ MH/s of physical reserve capacity would produce identical header statistics.
- While peer ordinary header nonces and the 12-retarget passive hashrate scaling ($R^2 = 0.9978$) confirm that real wall-clock time elapsed across both $R$ and $11.1\,\Delta E$, blockchain data alone cannot determine whether the `[300, U]` pause was an explicit `Sleep(RandRange(300, U))` throttle, a batch/job scheduler, or a delayed-mining policy, nor who operated the system.
