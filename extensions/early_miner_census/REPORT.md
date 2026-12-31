# Spend-Blind Early Miner State-Machine Census, Co-Spend Validation & Fixed-Reference Clock Drift

**Script:** `extensions/early_miner_census/run_census.py`  
**Outputs:** `census_results.json`, `top_external_sessions.csv`  
**Reproduce:** `../harvey-labs/.venv/bin/python extensions/early_miner_census/run_census.py`

All parent-workspace data and all other extensions were read-only. Every output was written only inside `extensions/early_miner_census/`.

---

## 0. Raw-block parsing and invariant definition

Parsed all **59,572 complete raw blocks** in `data/sample.dat` (heights 0..59,571) and verified against `data/blocks_0_70000.csv` and `data/long.bin`:

- **59,572** blocks, **59,572** coinbase transactions, **6,226** ordinary transactions, **65,798** total transactions.
- Header hashes matched CSV for **59,572/59,572** blocks.
- Merkle roots recomputed and matched **59,572/59,572** blocks.
- Header time, bits, nonce, ntx and parsed coinbase ExtraNonce matched CSV for **59,572/59,572** blocks.
- `sample.dat` is 16 MiB and ends with a **44-byte partial next-block prefix** after block 59,571; all 59,572 complete blocks were parsed and verified.

For every outside-5-lane block (big-endian lane `floor(byteswap32(nonce_le) / 163,840,000) ∉ {0,2,3,4,5}`):

- `C_tx_before(h)` = sum of `ntx` over all heights `< h`, from parsed raw blocks.
- Stock-bitcoind state-machine invariant: **`I(h) = C_tx_before(h) − extranonce(h)`**.
- Hash-rate proxy: **`v(h) = nonce_le / max(1, t[h] − t[h−1])`**.

There are **30,024 outside-5-lane blocks** and **29,548 inside-5-lane blocks** in 0..59,571.

Outside-lane feature distributions:
- `I(h)` quantiles [0,10,25,50,75,90,99,100%] = `[0, 14508, 27817, 38456, 50338, 59881, 64793, 65739]`; **10,125** unique I values.
- `v(h)` quantiles [0,10,25,50,75,90,99,100%] = `[50.6, 152,498, 247,964, 324,020, 394,391, 499,163, 26,815,092, 3,633,539,466]` H/s; median **0.3240 MH/s**.
- Negative inter-block timestamp deltas occur for **661** outside-lane blocks; zero deltas for **17** blocks.

---

## 1. Spend-blind multi-target session tracker

### Method

The tracker uses **only raw block fields** — height, time, nonce, ExtraNonce, ntx-derived `I(h)` and `v(h)` — and never uses spend status, Grogan labels, co-spend graph, or any attribution labels. It processes outside-5-lane blocks in height order and maintains active stock-bitcoind sessions:

- A block may continue a session only if:
  1. `ExtraNonce` strictly increases;
  2. `I(h)` lies within `tol_I = 5` of the session's linear slope prediction from its last `slope_window = 5` points (slope enabled after `min_pts_slope = 3` points);
  3. `log10 v(h)` lies within `v_tol = 0.5` (factor ~3.16) of the session's running median `v`;
  4. the height gap is at most `max_gap_h = 1000`.
- Among compatible sessions, the block is assigned to the lowest normalized score `|ΔI|/tol_I + |Δlog10 v|/v_tol`; otherwise a new session starts.
- Reported sessions require **≥15 blocks**.

### Census result

- **395 sessions with ≥15 blocks**, covering **11,776 outside-lane blocks** (**39.22%** of all outside-lane blocks).
- **47 sessions with ≥50 blocks**.
- **18,248** outside-lane blocks are unassigned or belong to shorter sessions (<15 blocks).
- Longest session: **209 blocks**, heights **38,577..49,089** (height span 10,512; **58.72 days**, 2010-02-06 to 2010-04-05), ExtraNonce `2027→12882` strictly monotonic, `I = 36853..36878` (span 25), median `v = 0.3384 MH/s`, covering 22 lanes.
- Second longest: **163 blocks**, heights 30,116..33,402 (19.82 days), `I = 30321..30332`, ExtraNonce `4→3293`, median `v = 0.3018 MH/s`.
- All **395/395** reported sessions have strictly monotonic ExtraNonce; sessions span a median of 21–22 of the 27 lanes, as expected for unrestricted stock-bitcoind nonce scanning.
- Full session table (all 395, ranked by block count; top 50 flagged as clock-reference sessions): **`top_external_sessions.csv`**.

The top 50 sessions all have ≥48 blocks and span multiple days; the top 20 have ≥68 blocks and span 3–66 days.

---

## 2. Out-of-sample co-spend graph validation

### Ground-truth graph from `sample.dat`

Extracted every ordinary transaction input and mapped coinbase outputs `(txid, vout)` to block heights:

- Ordinary transactions parsed: **6,226**.
- Multi-coinbase-input transactions: **983**.
- Largest single-transaction coinbase input count: **388**.
- Unique unordered coinbase co-spend pairs across all heights: **664,878**.
- Unique co-spend pairs with both endpoints outside the five Patoshi lanes: **436,157**.
- Unique outside-lane heights appearing in outside-outside co-spend edges: **11,256**.

Grogan `satoshi_blocks_master.csv.gz` overlap check:
- Master rows with height < 59,572: **22,430**.
- Master rows outside the five Patoshi lanes: **0**.
- Master rows with `external_cluster_id`: **14**, all inside the five lanes.
- Therefore Grogan `spent_status`/`external_cluster_id` provide **zero outside-lane pair labels**; the raw `sample.dat` multi-input co-spend graph is the only outside-lane ground truth.

### Pairwise validation metrics (sessions ≥15 blocks)

- Tracked outside-lane blocks: **11,776** in **395** sessions.
- Same-track unordered pairs: **269,490**.
- Different-track unordered pairs among tracked blocks: **69,061,710**.
- Co-spend pairs whose endpoints are both tracked: **150,099**:
  - same-track co-spend pairs: **44,290**;
  - different-track co-spend pairs: **105,809**.
- **Pairwise co-spend precision** (`P(co-spent | same track)`): **0.164347 = 16.43%**.
- **Pairwise co-spend recall among tracked blocks** (`P(same track | co-spent, both tracked)`): **0.295072 = 29.51%**.
- **Pairwise co-spend recall globally among all outside-outside edges**: **0.101546 = 10.15%**.
- **Odds ratio (Haldane +0.5)** = **128.1705**; raw odds ratio = **128.1699**.

### Exact ±250-height-stratified permutation test

Null procedure: partition tracked outside-lane blocks into **500-height strata (±250 around each stratum center; 118 strata)**; within each stratum randomly permute the session labels among tracked blocks, preserving per-stratum label counts and global session sizes; recompute same-track co-spend pairs and odds ratio. **1,000 permutations**, seed `20261230`.

- Observed odds ratio: **128.1705**.
- Null odds-ratio mean: **12.2144**, SD **0.2404**, min **11.5022**, max **13.0934**.
- **p(OR ≥ observed) = 0.000999** (= 1/1001; no permutation reached observed).
- Observed same-track co-spend pairs: **44,290**.
- Null same-track co-spend pairs mean: **6,679.52**, SD **122.62**, max **7,126**.
- **p(same-track pairs ≥ observed) = 0.000999**; **z = 306.72**.

Tracker-parameter sensitivity (validation metrics; same graph):

| tracker parameters | sessions ≥15 | tracked blocks | precision | recall (tracked) | recall (global) | OR Haldane |
|---|---:|---:|---:|---:|---:|---:|
| strict `tol_I=3, v_tol=0.4` | 349 | 10,559 | 0.168408 | 0.309539 | 0.093106 | 123.88 |
| primary `tol_I=5, v_tol=0.5` | 395 | 11,776 | 0.164347 | 0.295072 | 0.101546 | 128.17 |
| loose `tol_I=10, v_tol=0.7` | 439 | 13,434 | 0.142395 | 0.283532 | 0.109520 | 123.49 |

**Conclusion:** Spend-blind state-machine tracks strongly recover true wallet/operator co-spend clusters. Same-track pairs are ~128× enriched for true co-spend edges, and the result is far outside the ±250-height-stratified local-label null (`p = 0.000999`, z = 306.72); the enrichment is robust across strict/loose tracker settings.

---

## 3. Exp B3 — Fixed-reference-miner quartz clock drift, reboot jumps, and ntpd vs 7-day w32time

### Reference clocks

Used the **top 50 long-running external sessions** ranked by block count from `top_external_sessions.csv` (≥48 blocks each, all spanning multiple days) as fixed reference clocks. For each Patoshi block, the reference clock was interpolated only between two blocks from the **same** reference session bracketing that Patoshi height within `max_span = 25` heights:

`delta_clock(h) = t_Pat(h) − t_interp_ref(h)`.

Patoshi B3 set: Lopp ∪ late blind/timed, heights 2000..54,316 = **20,663** blocks, split into **150** continuous ExtraNonce runs (using `e_b > e_a` and `dt <= 4h`; same run rule as the prior B3 pilot). Primary reference configuration produced delta-clock values for **5,128** Patoshi blocks.

### 3.1 Within-run motherboard clock drift

For multi-day runs (≥10 bracketed points, span ≥1.5 days), fit within-run WLS linear drift of `delta_clock` vs elapsed days:

- Multi-day runs analyzed: **49**.
- **Pooled within-run drift: −11.190 s/day** (WLS SE **6.578 s/day**; normal 95% CI **[−24.084, +1.703]**).
- Run-level bootstrap 95% CI (2,000 resamples): **[−40.642, +12.439]** s/day.
- Median run drift: **−9.208 s/day**; IQR **[−126.611, +76.237]**; range **[−1695.335, +419.689]**; **22** positive / **27** negative runs.

Reference-configuration sensitivity:

| reference configuration | runs analyzed | pooled drift (s/day) | WLS SE | 95% CI | bootstrap 95% CI | median run drift |
|---|---:|---:|---:|---|---|---:|
| top 10, span 25 | 21 | −9.289 | 8.299 | [−25.554, +6.976] | [−32.762, +11.484] | −9.208 |
| top 20, span 25 | 34 | −13.397 | 7.271 | [−27.648, +0.855] | [−60.152, +10.757] | −10.927 |
| top 50, span 10 | 38 | −1.899 | 8.946 | [−19.434, +15.635] | [−46.001, +26.784] | +19.451 |
| top 50, span 15 | 45 | −14.336 | 7.494 | [−29.025, +0.353] | [−76.854, +2.617] | −3.099 |
| **top 50, span 25 (primary)** | **49** | **−11.190** | **6.578** | **[−24.084, +1.703]** | **[−40.642, +12.439]** | **−9.208** |
| top 50, span 50 | 54 | −61.037 | 7.066 | [−74.886, −47.187] | [−145.891, −16.231] | −35.343 |
| top 100, span 25 | 55 | −6.418 | 6.668 | [−19.487, +6.652] | [−30.663, +21.325] | −3.241 |

**Reading:** With fixed long-running reference sessions, the primary within-run drift point estimate is **−11.19 s/day**, but the 95% CI includes zero and the estimate swings from −61 to −1.9 s/day across reasonable reference choices/bracket widths. The point estimate is larger than typical disciplined ntpd drift (<0.1 s/day) and also larger than typical quartz (~0.5–4 s/day), indicating residual bracket-interpolation/reference-clock noise; this dataset does **not** resolve a clean seconds/day motherboard drift. The earlier mixed-peer B3 pilot gave −9.2 s/day; restricting to fixed long-running sessions does not narrow the uncertainty enough to distinguish ntpd slew from quartz drift.

### 3.2 Reboot step-jump test (`vTimeOffsets == 200` hypothesis)

Source audit: local Bitcoin `v0.1.5`–`v0.3.20` `util.cpp` uses a static `vTimeOffsets` vector and `nTimeOffset` median; there is **no `vTimeOffsets == 200` constant or cap** in the inspected source. We test the empirical hypothesis of a 200-second step-jump at Patoshi ExtraNonce resets.

Primary matched-duration window (`3000 ≤ dt ≤ 14400 s`, same reference session for both endpoints):

- **Reset transitions** (`e_a > 25`, `e_b ≤ 25`): **n = 17**, median Δdelta_clock = **+788.50 s**, mean **+655.38 s**, quantiles [0,25,50,75,100%] = [−4817.17, +505.82, +788.50, +1769.07, +3104.00].
- **Interior gaps** (`e_b > e_a`, same duration window): **n = 797**, median **+317.40 s**, mean **+380.22 s**, quantiles [−3671.88, −380.21, +317.40, +1096.20, +5804.17].
- Matched-duration difference (reset minus nearest-duration interior): median **−220.40 s**, mean **−461.21 s**; Mann-Whitney two-sided **p = 0.0512**.
- Regression controlling elapsed days and bracket spans: reset step estimate **+179.335 s** (SE **304.738 s**), **p vs 0 = 0.556**, **p vs 200 s = 0.946**.
- Reset jumps with absolute magnitude in 190–210 s: **0/17**; reset residuals within 10 s of 200 s: **0/17**.

All-gap sensitivity (resets allowed any gap):
- Reset transitions **n = 25**, median **+732.57 s**, mean **+1368.19 s**; interior **n = 797**, median **+317.40 s**.
- Matched-duration difference median **+560.67 s**, mean **+1363.40 s**.
- Regression reset step estimate **+359.401 s** (SE **265.673 s**), p vs 0 = 0.176, **p vs 200 s = 0.549**; **0/25** reset jumps in 190–210 s; 1/25 residual within 10 s of 200 s.

**Reading:** There is **no evidence for a 200-second reboot step-jump** at Patoshi ExtraNonce resets. The short-gap matched comparison has the opposite sign (median −220 s), the regression reset-step estimate is positive (~179 s) with huge uncertainty and p = 0.946 against 200 s, and zero reset jumps fall in 190–210 s. Reset-associated shifts are dominated by gap/interpolation noise and are not consistent with a fixed 200 s `vTimeOffsets` jump.

### 3.3 Continuous ntpd slew vs 7-day w32time sawtooth

Tested per-reference-session delta-clock series with ≥80 Patoshi points and ≥14 days span (6 sessions), plus a pooled detrended series of **2,288** points across those 6 sessions.

Per-session 7-day harmonic fits:

| ref session | n pts | span (d) | linear drift (s/d) | 7-day harmonic R² | 7-day R² percentile among 2–14 d | best period (d) | best-period R² | 7-day sawtooth best phase (d) | 7-day sawtooth amplitude (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2210 | 153 | 58.46 | +0.203 | 0.00303 | 0.913 | 3.65 | 0.08219 | 1.4 | −215.86 |
| 1455 | 213 | 19.78 | +21.977 | 0.01867 | 0.137 | 7.75 | 0.02468 | 3.5 | +621.50 |
| 134 | 609 | 28.65 | −8.926 | 0.04147 | 0.266 | 2.10 | 0.07018 | 1.0 | +567.33 |
| 61 | 656 | 23.10 | −18.545 | 0.02100 | 0.108 | 4.15 | 0.05263 | 2.4 | +429.66 |
| 199 | 399 | 65.81 | −9.652 | 0.05166 | 0.257 | 5.55 | 0.13102 | 2.9 | +1096.25 |
| 658 | 258 | 14.70 | −24.374 | 0.15658 | 0.054 | 4.10 | 0.20529 | 4.5 | −3549.71 |

- Best periods across the 6 sessions are **2.10, 3.65, 4.10, 4.15, 5.55, 7.75 days**; **none equals 7.0 days**, and in only one session is 7.75 d near 7 d.
- Best 7-day sawtooth phases are spread across **[1.0, 1.4, 2.4, 2.9, 3.5, 4.5] days**; Rayleigh phase coherence **R = 0.5189**, approximate **p = 0.199** — no common weekly phase.
- Pooled detrended 2,288-point series: 7-day harmonic **R² = 0.01446 (1.45%)**, amplitude **175.1 s**; iid F-test p = 5.9e-8, but a block-permutation test preserving short-range autocorrelation gives **p = 0.00999**; the best period is **2.25 days** with **R² = 0.02507 (2.51%)**, and 7-day R² sits at the **8.7th percentile** (i.e., 8.7% of scanned periods 2–14 d fit at least as well). Pooled 7-day sawtooth fit: R² = 0.0146, best phase 4.7 d, amplitude −440.55 s.

**Reading:** There is **no coherent 7-day w32time sawtooth**. A 7-day harmonic explains only ~1.4% of pooled variance, 7 days is not the best period (2.25 days fits better), per-session best periods scatter, and the sawtooth phases are mutually inconsistent (Rayleigh p ≈ 0.20). The low-frequency structure present in these residuals is not uniquely weekly and is dominated by interpolation/reference noise. Combined with the wide within-run drift CI, the clock data do not support a weekly w32time sawtooth and cannot cleanly resolve continuous ntpd slew from quartz drift at this precision.

---

## 4. Summary of key exact numbers

- Raw blocks parsed/verified: **59,572** (0..59,571); ordinary txs **6,226**; total txs **65,798**.
- Outside-5-lane blocks: **30,024**; tracked into **395 sessions ≥15 blocks** covering **11,776 blocks** (39.22%).
- Co-spend graph: **983** multi-coinbase txs; **664,878** unique pairs; **436,157** outside-outside pairs; **11,256** unique outside heights.
- Co-spend validation: precision **16.43%**, recall among tracked **29.51%**, global outside recall **10.15%**, odds ratio **128.17**, ±250-height-stratified permutation **p = 0.000999**, null OR mean **12.214**, z = **306.72**.
- Exp B3 drift (top-50 fixed reference sessions, span 25): pooled **−11.190 ± 6.578 s/day**, 95% CI **[−24.084, +1.703]**, median run drift **−9.208 s/day**; reference sensitivity −61.0 to −1.9 s/day.
- Reboot step test: short-gap reset step estimate **+179.3 ± 304.7 s**, p vs 200 s **0.946**; 0/17 reset jumps in 190–210 s; no evidence for 200-second reboot jump.
- Sawtooth test: pooled 7-day harmonic R² **0.0145**, best period **2.25 d** (R² 0.0251), phase coherence Rayleigh p **0.199**; no coherent 7-day w32time sawtooth.
