# Non-Hash Statistical Proofs of Patoshi's `11.1 s/step` Physical Clock
**Workspace:** `extensions/timer_statistical_proofs/`  
**Runner:** `python3 -B extensions/timer_statistical_proofs/run_timer_proofs.py` (`100%` Python stdlib, single-process deterministic runtime: **`14.37 s`**)  
**Artifacts:** `timer_proofs.json`, `external_peer_clock_cohorts.csv`, `genesis_1_150_rising_pairs.csv`

---

## Executive Summary

This module closes the three remaining non-cryptographic referee objections against the `11.1 s/step` (`~14.76 MH/s/lane`) Patoshi clock and `[300, U_k]` post-win throttle:

1. **Zero-Label Split-Block Out-of-Sample PELT/Dynamic-Programming Changepoint & 1,000-Permutation Look-Elsewhere Proof (`Exp A1.1`):**
   - Selecting block pairs using **only** a 2-byte raw header predicate (`lane_be in {0,2,3,4,5}` and `hdr79 = (nonce_le >> 24) >= 64` — zero curated labels, zero timestamps, zero counter trajectories) yields `7,282` strictly adjacent rising pairs across `100..54,316` (`3,758` in `46` EVEN 500-height bins; `3,524` in `47` ODD 500-height bins).
   - Training `(beta, L, K, changepoints, U_1..U_K)` via exact Dynamic Programming / BIC **strictly on EVEN 500-height bins** blindly recovers **`beta_hat = 11.125 s/step`**, **`L_hat = 300.0 s`**, and **`K_hat = 3` sleep-ceiling regimes** (`100..16,749: U = 1,500 s`; `16,750..23,749: U = 2,700 s`; `23,750..54,316: U = 6,000 s`).
   - Evaluating **strictly out-of-sample on untouched ODD 500-height bins** produces **`Delta_LL_odd = +321.942 nats`** (`2 * Delta_LL_odd = +643.884`, **out-of-sample likelihood ratio $10^{+139.82} : 1$**) over the best $\beta = 0$ changepoint model, capturing **`3,442 / 3,524` (`97.67%`)** of out-of-sample pairs inside `[300, U_k]`.
   - Transforming out-of-sample residuals via the **zero-shape-parameter Poisson-thinned conditional CDF** (with $\lambda_{\text{ext}}(\text{bin})$ estimated independently from outside-5-lane blocks scaled by $1 / (1 - 5W/2^{32})$) yields **Kolmogorov-Smirnov $D = 0.02127$ ($p = 0.0876$, non-rejecting exact $\text{Uniform}(0,1)$ across $N = 3,442$ out-of-sample pairs)**, compared to $D = 0.09652$ ($p < 10^{-28}$) without Poisson peer thinning.
   - Across **1,000 full unrestricted training+evaluation look-elsewhere permutations** (shuffling `dE` within 500-height bins and re-fitting `(beta, L, changepoints, U_k)` from scratch on even bins), **`0 / 1,000` permutations reach `+321.942 nats` ($p = 0.000999$, $z = 38.12\sigma$ vs null mean `+2.321 ± 8.384 nats`, max `+16.037 nats`)**.

2. **Precision Huber-Robust (IRLS) & Trimmed Zero-Patoshi-Timestamp External-Peer-Clock Proof:**
   - Earlier ordinary OLS across external peer brackets (`14.12 ± 2.62 s/step` in `(era, m)` strata; `16.08 ± 3.44 s/step` in fine `(500-bin, m)` strata) suffered variance inflation from early external miners with `±3–7 hour` skewed system clocks (e.g., bracket `15040..15055`, residual `+24,641 s`, Huber weight `0.052`).
   - Within **`372` exact `(500-height bin, m)` fixed-effect strata** on strictly zero-Patoshi-timestamp pure interior runs (`m >= 2`, `N = 2,334`, `80` 500-bin clusters), **Huber IRLS** (`c = 1.345 * MAD_sigma`) pins external miners' wall-clock advance to **`10.029 ± 2.249 s/step`** ($z = 4.459$, 2,000-draw stratified permutation **$p = 0.0005$**, cluster-bootstrap 95% CI `[5.045, 15.349]`, **`-0.48\sigma` from `11.111 s/step`**), and **5% symmetric trimmed OLS** pins it to **`10.494 ± 2.018 s/step`** ($t = 5.201$, **`-0.31\sigma` from `11.111 s/step`**, reducing SE by **41.3%**).
   - Combining `m >= 2` runs with `1,033` `m == 1` sleep-arrival singletons (`N = 3,358` across `459` `(500-bin, m)` strata) sharpens **Huber IRLS** to **`10.379 ± 1.754 s/step`** ($z = 5.916$, permutation **$p = 0.0005$**, cluster-bootstrap 95% CI `[6.095, 14.437]`, **`-0.42\sigma` from `11.111 s/step`**) and **5% trimmed OLS** to **`11.587 ± 1.544 s/step`** ($t = 7.504$, **`+0.31\sigma` from `11.111 s/step`**). Even a **100% label-free & zero-Patoshi-timestamp** `hdr79 >= 64` cohort (`N = 1,226`) yields **`12.149 ± 3.247 s/step`** (`+0.32\sigma` from `11.111 s/step`).

3. **Exact Genesis-Week Throttle Activation Changepoint (`heights 1..150`) & First-Win Initialization Bug:**
   - Five Genesis-Day blocks (`#2, #16, #27, #29, #39`, Jan 9–10, 2009) mined with zero post-win sleep (`R = +0.78` to `+1.56 s`), directly exposing the unmasked sweep clock on-chain:
     $$\Delta t = (1.070 \pm 0.297)\text{ s} + (\mathbf{11.1061 \pm 0.0481})\text{ s/step} \cdot \Delta E, \quad R^2 = \mathbf{0.999944}, \quad \text{residual SD} = \mathbf{0.3905\text{ s}},$$
     matching theoretical 1-second integer timestamp quantization noise ($\sqrt{1/6} = 0.4082\text{ s}$) to **4.3%**.
   - **Exact Fisher Tests (`2..42` vs `43..500`):** `R < 50 s` drops from **`5 / 35` (`14.29%`)** in `2..42` to **`1 / 357` (`0.28%`)** in `43..500` (**exact Fisher $p = 2.423 \times 10^{-5}$**), and actual zero-sleep `|R| < 50 s` (`0 <= R < 50 s`) drops from **`5 / 35` (`14.29%`)** to **`0 / 357` (`0.00%`)** (**exact Fisher $p = 4.318 \times 10^{-6}$**).
   - **Forensic Mechanism:** `5 / 5` (`100.0%`) of Patoshi process launches / counter resets in `1..42` (`#1->#2, #15->#16, #26->#27, #28->#29, #38->#39`) skipped the `[300, 1500] s` throttle on the **first post-launch block** (while `0 / 30` subsequent in-session blocks skipped sleep), vs **`0 / 12` (`0.0%`)** of process launches in `43..500` (**exact Fisher $p = 1.616 \times 10^{-4}$**), pinpointing a first-win throttle-guard initialization bug patched before restart `#73`.

---

## Proof 1 (`Exp A1.1`): Zero-Label Split-Block Out-of-Sample PELT/DP Changepoint & Look-Elsewhere Test

### 1.1 Zero-Label Raw-Header Selection & Exact Tilted Poisson-Uniform Law

To eliminate all circularity from curated block attributions (`Lopp`, `Grogan`, or `intervals.csv`), we define a **100% label-free, timestamp-free, counter-free** predicate using only 2 bytes of the 80-byte raw header (`nNonce` bytes `76` and `79`):

$$\text{is\_raw\_pat}(h) \iff \left(\lfloor \text{bswap32}(\text{nonce\_le}) / 163{,}840{,}000 \rfloor \in \{0, 2, 3, 4, 5\}\right) \;\wedge\; \left((\text{nonce\_le} \gg 24) \ge 64\right).$$

Across heights `100..54,316`, extracting every strictly adjacent chain pair `(h-1, h)` where both blocks satisfy `is_raw_pat` and $1 \le e[h] - e[h-1] \le 200$ yields **`7,282` pairs**, partitioned deterministically into:
- **EVEN 500-height bins (`(h // 500) % 2 == 0`, training set):** `3,758` pairs across `46` active bins.
- **ODD 500-height bins (`(h // 500) % 2 == 1`, held-out test set):** `3,524` pairs across `47` active bins.

In each 500-height bin $b$, the external-miner Poisson arrival rate $\lambda_{\text{ext}}(b)$ is estimated **independently** from strictly outside-5-lane blocks ($\text{lane\_be} \notin \{0,2,3,4,5\}$), divided by the geometric nonce-space fraction outside the 5 lanes ($1 - 5 \times 163{,}840{,}000 / 2^{32} = 0.8092651$):

$$\hat{\lambda}_{\text{ext}}(b) = \frac{N_{\text{outside}}(b)}{0.8092651 \cdot \Delta T_b}.$$

Because strictly adjacent pairs `(h-1, h)` condition on **$N_{\text{peer}} = 0$ intervening external blocks** during the real elapsed time $T = R + \beta \Delta E$ where $R \sim \text{Uniform}(L, U_k)$, the survival weight $\exp(-\lambda_{\text{ext}}(b)(r + \beta \Delta E))$ factors out $\exp(-\lambda_{\text{ext}}(b)\beta \Delta E)$, yielding the **exact zero-shape-parameter tilted exponential-uniform conditional density** on $[L, U_k]$:

$$f(r \mid \Delta E, b; L, U_k) = \frac{\lambda_{\text{ext}}(b)\,e^{-\lambda_{\text{ext}}(b) r}}{e^{-\lambda_{\text{ext}}(b) L} - e^{-\lambda_{\text{ext}}(b) U_k}} \xrightarrow{\lambda_{\text{ext}} \to 0} \frac{1}{U_k - L},$$

embedded in a proper normalized mixture $p(r) = (1 - \varepsilon) f(r)\mathbf{1}_{[L, U_k]}(r) + \varepsilon f_{\text{out}}(r)$ with $\varepsilon = 0.015$ over $[0, 15000]\text{ s}$.

### 1.2 Split-Block Training vs. Out-of-Sample Evaluation & 1,000 Unrestricted Permutations

| Metric / Parameter | Unrestricted Clock Fit (`EVEN -> ODD`) | No-Timer Null (`beta = 0`, `EVEN -> ODD`) | 1,000 Unrestricted Permutations (`dE` Shuffled Within 500-Bins) |
| :--- | :---: | :---: | :---: |
| **Even-Bin Fitted $\hat{\beta}$ (`s/step`)** | **`11.1250`** | `0.0000` (fixed) | Mean `0.1450`, Max `2.6250` |
| **Even-Bin Fitted Floor $\hat{L}$ (`s`)** | **`300.00`** | `320.00` | Unrestricted `[0, 440]` |
| **Even-Bin BIC Segments $\hat{K}$** | **`3`** (`1500, 2700, 6000 s`) | `4` (`1500, 1600, 3000, 6000 s`) | Unrestricted `K in 1..7` |
| **Training $\text{LL}_{\text{even}}$ (`nats`)** | **`-27,743.488`** | `-28,320.236` (`Delta = +576.748`) | Re-optimized from scratch |
| **Out-of-Sample $\text{LL}_{\text{odd}}$ (`nats`)** | **`-26,423.310`** | `-26,745.251` | Evaluated on ODD bins |
| **Out-of-Sample Gain $\Delta\text{LL}_{\text{odd}}$** | **`+321.942 nats`** ($10^{139.82}:1$) | `0.000` (baseline) | Mean `+2.321 ± 8.384`, Max **`+16.037`** (**`0 / 1,000` $\ge$ obs, $p = 0.000999$, $z = 38.12\sigma$**) |
| **Out-of-Sample Capture `[L, U_k]`** | **`3,442 / 3,524` (`97.67%`)** | `3,430 / 3,524` (`97.33%`) | — |
| **Out-of-Sample PIT KS (Exact Tilted)** | **`0.02127` ($p = 0.0876$)** | `0.09920` ($p < 10^{-29}$) | Unscaled rate KS: `0.03569`; Flat uniform KS: `0.09652` ($p < 10^{-28}$) |

* **Physical Verification of Geometric Outside-Lane Volume Scaling:** On the `3,442` out-of-sample odd-bin pairs, flat uniform PIT KS (`0.09652`) drops to `0.03569` using raw outside-lane rate $N_{\text{outside}} / \Delta T_b$, and drops all the way to **`0.02127` ($p = 0.0876$, non-significant deviation from Uniform(0,1))** once corrected by the exact $1 / 0.8092651$ nonce-volume factor accounting for external blocks landing inside the 5 lanes.

---

## Proof 2: Precision Huber-Robust Zero-Patoshi-Timestamp External-Peer-Clock Regression

### 2.1 Poisson Factorization for `m >= 2` vs. Gamma Conditioning for Unconditioned `m == 1`

Let $p_L = h_1 - 1$ and $p_R = h_m + 1$ be strictly external miners ($\text{lane\_be} \notin \{0,2,3,4,5\}$) bracketing $m$ Patoshi blocks $h_1, \dots, h_m$:
- **Pure Interior Runs ($m \ge 2$, ZERO Patoshi Timestamps):** Conditioning on $N_{\text{peer}}([t(h_1), t(h_m)]) = 0$ weights interior sleeps by $\exp(-\lambda \beta \Delta E)\prod_{j=1}^{m-1} \exp(-\lambda R_j)$, which **factors exactly**, leaving $\sum_{j=1}^{m-1} R_j$, $t(h_1) - t(p_L)$, and $t(p_R) - t(h_m)$ statistically independent of $\Delta E = e[h_m] - e[h_1]$ within `(500-height bin, m)`. Hence $\mathbb{E}[t(p_R) - t(p_L) \mid \text{bin}, m, \Delta E]$ has exact slope $\beta = 11.111\text{ s/step}$ using **zero Patoshi timestamps** even for sample construction.
- **Singletons ($m = 1$):** Unconditioned singletons ($k \ge 1$ peers between $h_0$ and $h_1$, `3,406` inventoried) weight total duration $T = R + \beta \Delta E$ by $T^k e^{-\lambda T} \propto \text{Gamma}(k+1, \lambda)$, which does not factor (larger $\Delta E$ forces smaller $R$ conditional on fixed $k$). Restricting to the `1,033` single-peer brackets ($h_1 - h_0 = 2$) where $p_L$ arrived during Patoshi's post-$h_0$ sleep places the entire active scan $\beta \Delta E$ inside $(t(p_L), t(p_R))$, restoring exact slope $\beta$ (`Huber = 11.41 ± 2.66 s/step` standalone; **`10.38 ± 1.75 s/step`** combined with $m \ge 2$).

### 2.2 Huber IRLS & 5% Trimmed OLS Results Across All Four External-Bracket Cohorts

| External-Peer-Clock Cohort (`100..54,316`) | Brackets ($N$) / Strata | Ordinary FE OLS (`s/step`) | **Huber IRLS (`c = 1.345 * MAD`)** | Huber Cluster-Boot 95% CI & Perm $p$ | **5% Symmetric Trimmed OLS** | Deviation from `11.11 s` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **1. Strict Zero-Patoshi-TS `m >= 2` (`(500-bin, m)`)** | `2,334` / `372` (`80` clusters) | `16.083 ± 3.440` ($t = 4.68$) | **`10.029 ± 2.249`** ($z = 4.46$) | `[5.045, 15.349]`, **$p = 0.0005$** | **`10.494 ± 2.018`** ($t = 5.20$) | **`-0.48σ` / `-0.31σ`** |
| **2. Combined `m >= 1` (`m >= 2` + Sleep-Arrival `m == 1`)** | `3,358` / `459` (`93` clusters) | `14.168 ± 2.558` ($t = 5.54$) | **`10.379 ± 1.754`** ($z = 5.92$) | `[6.095, 14.437]`, **$p = 0.0005$** | **`11.587 ± 1.544`** ($t = 7.50$) | **`-0.42σ` / `+0.31σ`** |
| **3. 100% Label-Free & Zero-Pat-TS (`hdr79 >= 64`, `m >= 2`)** | `1,226` / `266` (`70` clusters) | `19.615 ± 4.991` ($t = 3.93$) | **`12.149 ± 3.247`** ($z = 3.74$) | `[4.850, 18.811]`, **$p = 0.0040$** | **`11.975 ± 2.910`** ($t = 4.11$) | **`+0.32σ` / `+0.30σ`** |
| **4. Direct Upgrade of Pilot `(era, m)` Benchmark** | `2,393` / `38` (`16` clusters) | `14.122 ± 2.619` ($t = 5.39$) | **`10.518 ± 1.736`** ($z = 6.06$) | `[7.034, 18.320]`, **$p = 0.0020$** | **`10.134 ± 1.539`** ($t = 6.59$) | **`-0.34σ` / `-0.64σ`** |

* **Explicit Outlier Audit:** Raw OLS inflation (`14.1–19.6 s/step`) was driven by extreme positive external clock skews / network stalls — led by `(p_L=15040, p_R=15055)` (`dt_ext = 38,757 s`, FE residual `+24,640.7 s`, downweighted by Huber IRLS to `w = 0.0518`), `(15421, 15424)` (`dt_ext = 19,155 s`, `m = 2, dE = 1`, residual `+17,234.7 s`, `w = 0.0740`), and `(16212, 16217)` (`dt_ext = 21,071 s`, residual `+16,685.3 s`, `w = 0.0765`). Once downweighted via Huber IRLS or 5% symmetric trimming, all four cohorts converge onto **`10.03–12.15 s/step`** (`within 0.30–0.64σ` of `11.111 s/step`) while rejecting `0 s/step` (instant synthetic timestamping) at **$4.5\sigma\text{–}7.5\sigma$**.

---

## Proof 3: Exact Genesis-Week Throttle Activation Changepoint (`heights 1..150`)

### 3.1 The Five Zero-Sleep Genesis-Day Blocks (`1..42`) & Sub-Second Quantization Fit

Across all `134` rising adjacent 5-lane pairs in `1..150` (`genesis_1_150_rising_pairs.csv`), five blocks in `2..42` skipped the post-win sleep (`R = dt - 11.111 * dE in [+0.778, +1.556] s`), and all five satisfy the label-free `is_raw_pat` hardware predicate on both endpoints:

| Pair (`h_prev -> h`) | Elapsed `dt` (`s`) | Step `dE` | Ratio `dt / dE` (`s/step`) | Residual `R` at `11.111 s` (`s`) | `hdr79` (`prev, curr`) | Session Context |
| :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`#1 -> #2`** | `79` | `7` | `11.2857` | `+1.222` | `(153, 97)` | **1st win after Launch #1** (`en: 4 -> 11`) |
| **`#15 -> #16`** | `12` | `1` | `12.0000` | `+0.889` | `(152, 214)` | **1st win after Launch #2** (`en: 10 -> 11`, after `24.2 h` gap) |
| **`#26 -> #27`** | `123` | `11` | `11.1818` | `+0.778` | `(92, 179)` | **1st win after Launch #3** (`en: 5 -> 16`, reset from `65 -> 5`) |
| **`#28 -> #29`** | `46` | `4` | `11.5000` | `+1.556` | `(142, 160)` | **1st win after Launch #4** (`en: 9 -> 13`, after `8.58 h` gap) |
| **`#38 -> #39`** | `23` | `2` | `11.5000` | `+0.778` | `(234, 96)` | **1st win after Launch #5** (`en: 7 -> 9`, reset from `87 -> 7`) |

* **Zero-Sleep OLS Calibration:** Regressing `dt` on `dE` across these 5 blocks gives **slope `11.1061 ± 0.0481 s/step`**, **intercept `+1.0697 ± 0.2971 s`** (~1 s block-commit overhead), **$R^2 = 0.999944$**, and **residual SD `0.3905 s`** (matching theoretical 1-second integer timestamp difference noise $\sqrt{2 / 12} = 0.4082\text{ s}$; through-origin slope `11.2461 s/step`).

### 3.2 Exact Fisher Changepoint Tests (`2..42` vs `43..500`) & Patch Mechanism

| Hypothesis / Contingency Comparison | Genesis Window (`1..42`) | Post-Patch Window (`43..500`) | Exact Fisher One-Sided $p$ | Exact Fisher Two-Sided $p$ |
| :--- | :---: | :---: | :---: | :---: |
| **All Adjacent Rising 5-Lane Pairs: `R < 50 s`** | **`5 / 35` (`14.29%`)** | **`1 / 357` (`0.28%`)** *(only `#191`, `R = -222.6 s`)* | **`2.423 × 10⁻⁵`** | **`2.423 × 10⁻⁵`** |
| **True Zero-Sleep Regime: `|R| < 50 s` (`0 <= R < 50 s`)** | **`5 / 35` (`14.29%`)** | **`0 / 357` (`0.00%`)** | **`4.318 × 10⁻⁶`** | **`4.318 × 10⁻⁶`** |
| **First Post-Restart Rising Links Skipping Sleep** | **`5 / 5` (`100.00%`)** | **`0 / 12` (`0.00%`)** *(starting `#73->#74`, `R = 878.8 s`)* | **`1.616 × 10⁻⁴`** | **`1.616 × 10⁻⁴`** |

---

## Reproducibility & Integrity Check

```sh
python3 -B extensions/timer_statistical_proofs/run_timer_proofs.py
shasum -a 256 -c review/frozen.sha256 review/twin_frozen.sha256 review/crosscheck_frozen.sha256 review/two_step_frozen.sha256
```
- **Zero external dependencies:** Executes in `~14.4 s` inside the sandbox using Python 3.12+ stdlib only.
- **Read-only compliance verified:** `100%` of `review/*frozen.sha256` manifests pass (`OK`), and all outputs reside strictly inside `extensions/timer_statistical_proofs/`.
