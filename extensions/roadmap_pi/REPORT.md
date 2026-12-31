# Patoshi / early Bitcoin miner ecosystem discovery report

Scope: empirical scans over all 70,001 blocks in `data/blocks_0_70000.csv` (heights 0..70,000), including the previously unexplored 55,001..70,000 range, joined with read-only Patoshi/late-candidate/ledger data. All scripts and outputs are confined to `extensions/roadmap_pi/`. No existing `src/`, `results/`, `review/`, `notes/`, `data/` or `extensions/satoshi-bitcoin-ledger/` file was modified.

Reproduce with:

```sh
../harvey-labs/.venv/bin/python extensions/roadmap_pi/roadmap_scan.py
```

Outputs:
- `extensions/roadmap_pi/summary.json` — full machine-readable results, including exact counts, null draws, per-cohort byte/diurnal statistics and top runs.
- `extensions/roadmap_pi/roadmap_scan.py` — the complete single-threaded scan.

Definitions used:
- **Patoshi core (taxonomy):** `(Lopp ∪ late blind 371 ∪ late timed 368 ∪ Grogan HIGH+MED) − RUN_0704` = **22,544** blocks. `RUN_0704` is the four-block Dec 2009 external collision `{30150, 30169, 30178, 30250}` from `spent_rewards_audit.csv`.
- **Non-Patoshi universe:** all other **47,457** blocks. It still contains the four known RUN_0704 blocks; RUN_0704 is reported separately.
- **Patoshi restart primary set:** `Lopp ∪ late blind 371 ∪ late timed 368` = **22,325** blocks in heights 1..54,316.
- **Implied hash rate:** `((ΔExtraNonce − 1) · 2^32 + nonce_later) / Δt / 1e6`, matching `src/pizza.py`. This is a conditional scan-rate proxy, not a hardware or owner identification.

---

## 1. Early Bitcoin miner ecosystem taxonomy (0..70,000)

### 1.1 Known species and byte signatures

| cohort | n | heights | b79 median | b79=0 | b79≤3 | b79≥128 | b76 in Patoshi band | lane top share | median ExtraNonce | median interblock |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Patoshi core | 22,544 | 1..54,316 | 126 | 0.50% | 1.80% | 49.55% | 100.0% | 28.83% | 1,113 | 1,210 s |
| RUN_0704 | 4 | 30,150..30,250 | 16 | 0% | 25.0% | 0% | 100.0% | 25.0% | 118 | 9,156 s |
| Non-Patoshi all | 47,457 | 0..70,000 | 6 | 13.21% | 38.46% | 1.69% | 19.58% | 3.94% | 268 | 445.5 s |
| Non-Patoshi 0..54,316 | 31,773 | 0..54,315 | 6 | 10.35% | 34.69% | 0.23% | 19.52% | 4.02% | 216 | 562 s |
| Non-Patoshi 54,317..70,000 | 15,684 | 54,317..70,000 | 4 | 18.99% | 46.11% | 4.65% | 19.71% | 4.04% | 453 | 279 s |
| Non-Patoshi 0..19,999 | 5,157 | 0..19,998 | 5 | 10.34% | 36.88% | 0.25% | 19.51% | 4.15% | 252 | 2,039 s |
| Non-Patoshi 20,000..54,316 | 26,616 | 20,001..54,315 | 6 | 10.36% | 34.26% | 0.23% | 19.52% | 4.03% | 208.5 | 468 s |
| Non-Patoshi 54,317..65,499 | 11,183 | 54,317..65,499 | 7 | 11.23% | 34.22% | 6.01% | 19.74% | 4.08% | 351 | 370 s |
| Low-b79 burst 65,500..68,499 | 3,000 | 65,500..68,499 | 1 | 48.83% | 88.33% | 0.50% | 19.70% | 4.50% | 736.5 | 99 s |
| Non-Patoshi 68,500..70,000 | 1,501 | 68,500..70,000 | 3 | 17.12% | 50.30% | 2.80% | 19.52% | 4.73% | 835 | 323 s |
| High-b79 54,317..64,999 (b79≥128) | 645 | 54,355..64,998 | 192 | 0% | 0% | 100% | 18.29% | 4.96% | 120 | 5,436.5 s |

Key empirical separations:
- **Patoshi** is uniquely distinguished by a restricted low-order byte **b76** (100% inside the five Patoshi lane bands; lane top share 28.8%) with a nearly uniform high-order byte **b79** (median 126; 49.55% ≥128; 0.50% zero).
- **RUN_0704** is a lane-lookalike: its four blocks fall in Patoshi lane bands (b76 in the bands) but have low outer bytes (b79 1..23, median 16), low ExtraNonce 93→113→123→195 and no b79≥128 blocks. It is not Patoshi and is not a strict consecutive non-Patoshi streak because many other miners' blocks are interleaved.
- **Non-Patoshi stock/background** has uniform b76 and lane occupancy (b76 in Patoshi band 19.58%, essentially the expected 19.53%; lane top share 3.94% ≈ 1/27 = 3.70%) but strongly low-skewed b79 (median 6; 13.21% exactly zero; 38.46% ≤3). This is the opposite byte signature from Patoshi: stock/early miners scan low nonce values, while Patoshi restricts b76 and searches b79 broadly.
- **High-outer-nonce tail in 54,317..64,999:** 645 blocks (6.01% of non-Patoshi there) have b79≥128, versus 0.23% in 0..54,316. This is a distinct post-Patoshi byte regime, not a lane-restricted Patoshi continuation.

### 1.2 Coherent non-Patoshi ExtraNonce ramps/streaks

Method: maximal runs in the height-ordered non-Patoshi subsequence with `0 < ΔExtraNonce ≤ step_max`, `0 ≤ Δt ≤ time_max`, `Δheight ≤ height_max`, minimum run length 3. Primary strict parameters: `step_max=10`, `time_max=6h`, `height_max=20`. Null calibration permutes ExtraNonce within 2016-height bins (200 draws), preserving nonce lanes, times and local ExtraNonce marginals.

| range | observed runs | blocks in runs | max length | length histogram | local-null mean runs | local-null mean blocks | p |
|---|---:|---:|---:|---|---:|---:|---:|
| 0..70,000 | **456** | **1,486** | 8 | 3:366, 4:72, 5:12, 6:3, 7:2, 8:1 | 18.735 | 56.995 | <0.005 (0/200) |
| 0..54,316 | **417** | **1,362** | 8 | 3:333, 4:67, 5:11, 6:3, 7:2, 8:1 | 16.245 | 49.36 | <0.005 (0/200) |
| 54,317..70,000 | **39** | **124** | 5 | 3:33, 4:5, 5:1 | 2.530 | 7.675 | <0.005 (0/200) |
| 0..4,999 | 16 | 50 | 4 | 3:14, 4:2 | 0.985 | — | <0.005 (0/200) |
| 5,000..19,999 | 113 | 368 | 6 | 3:89, 4:20, 5:3, 6:1 | 1.105 | — | <0.005 (0/200) |
| 20,000..54,316 | 288 | 944 | 8 | 3:230, 4:45, 5:8, 6:2, 7:2, 8:1 | 14.770 | — | <0.005 (0/200) |

Sensitivity (0..70,000):
- medium (`step=50, 6h, dh=20`): 879 runs / 2,884 blocks / max 8.
- loose (`step=100, 24h, dh=100`): 1,321 runs / 4,397 blocks / max 10.
- very loose (`step=1000, 24h, dh=100`): 4,475 runs / 15,307 blocks / max 10.

The excess over local permutation null is very large: primary strict detects **437 excess runs and 1,429 excess blocks** over null expectation. These are genuine coherent non-Patoshi ExtraNonce ramps/streaks, not an artifact of the global ExtraNonce marginal distribution.

Longest primary runs are illustrative of at least two different non-Patoshi rate regimes:
- **Slow ~0.32–0.36 MH/s runs:** 8-block run 27,799..27,807 (e=165→173; median rate 0.361 MH/s); 7-block runs 21,439..21,445 and 21,459..21,465 (median 0.325–0.326 MH/s); 6-block run 21,381..21,386 (0.324 MH/s).
- **Fast post-54,317 runs:** 5-block run 57,545..57,549 (median 17.314 MH/s); 4-block runs 56,167..56,170 (15.379 MH/s), 56,920..56,923 (17.517), 58,371..58,374 (18.115), 60,922..60,925 (19.531); 4-block run 65,157..65,160 (10.531).

How many distinct early mining runs/species existed? The data support a conservative **five-class taxonomy**:
1. **Patoshi** — 22,544 blocks; restricted b76 lanes, uniform b79, 11.1 s timing law; dominant through May 2010.
2. **RUN_0704 / lane-lookalike external collision** — 4 known blocks; lane-band b76 but low b79 and rising ExtraNonce; Dec 2009.
3. **Stock / early non-Patoshi low-b79 population** — 47,457 non-Patoshi blocks overall (uniform lanes, low-skew b79); cannot be uniquely split into operators without extra wallet/software metadata.
4. **High-outer-nonce fast-run species (post-54,317)** — 29 coherent primary runs, **94 blocks** (heights 55,724..65,160, 2010-05-14..2010-07-09), median run rate **17.514 MH/s**, b79≥128 in **44.68%** vs 4.65% background, b79=0 in **4.26%** vs 18.99% background. This is a distinct byte/rate species; it is compatible with parallel/GPU-like full-range nonce searching but is not proven to be any particular hardware or software.
5. **Low-b79 burst regime 65,500..68,499** — 3,000 blocks in ~5 days (2010-07-11 18:02 to 2010-07-16 14:58 UTC); b79=0 in **48.83%**, b79≤3 in **88.33%**, median b79=1, median interblock **99 s** vs 348 s just before and 323 s after, median ExtraNonce 736.5, median difficulty 45.39. This is a sharp operational/software regime change near height 65,500, not Patoshi (lane distribution uniform, b76 band 19.70%).

The **456 primary coherent non-Patoshi streaks** are the detected run/streak episodes; they likely represent multiple operators/runs, and strict detection is conservative (it requires consecutive non-Patoshi blocks in the filtered subsequence and therefore misses interleaved species such as RUN_0704). Treat 456 as a lower-bound episode count, not a unique miner count.

### 1.3 Inner-nonce byte distributions and SSE2/4-way/GPU checks

- Non-Patoshi b77 and b78 max-bin shares are uniform-like (≈0.008–0.010); b76 is uniform; b79 is strongly non-uniform (table above).
- Low-bit alignment tests for non-Patoshi:
  - all non-Patoshi: mod2 p=0.488, mod4 p=0.421, mod8 p=0.426, mod16 p=0.039;
  - post-54,317: mod2 p=0.962, mod4 p=0.965, mod8 p=0.958, mod16 p=0.719;
  - low-b79 burst 65,500..68,499: mod2 p=0.034, mod4 p=0.201, mod8 p=0.097, mod16 p=0.039.
- There is **no clear nonce mod-4/8/16 alignment signature** in 50,000..70,000. Bitcoin v0.3.10, which added `-4way` SSE2 SHA-256 on Linux, was tagged 2010-08-15 — after block 70,000 (~2010-07-24) — so a 4-way SSE2 signature would not yet be expected in this window. The empirical post-54,317 species signal is in **b79 distribution + ExtraNonce ramp rate**, not nonce mod alignment.

### 1.4 Implied hash rates (MH/s)

Using the existing conditional formula:
- Patoshi core consecutive Patoshi pairs: n=22,203; median **18.417 MH/s**; quantiles [0.001, 2.632, 7.272, 18.417, 40.031, 75.522, 232.736, 26,291.559].
- Non-Patoshi primary streak pairs 0..54,316: n=945; median **0.819 MH/s**; quantiles [0.067, 0.295, 0.330, 0.819, 4.327, 10.821, 127.187, 557.081]. Slow mode ~0.33 MH/s; faster early modes ~2–5 MH/s.
- Non-Patoshi primary streak pairs 54,317..70,000: n=85; median **17.528 MH/s**; quantiles [0.173, 12.235, 16.596, 17.528, 18.746, 49.154, 885.282, 4,297.479]. The tight core 16.6–18.7 MH/s corresponds to the fast species above.

### 1.5 Diurnal UTC patterns

Raw UTC-hour uniformity tests:
- Patoshi core: hour χ²=10.65, p=0.987, peak 18 UTC, trough 13 UTC; day-of-week χ²=11.83, p=0.066. No diurnal cycle.
- Non-Patoshi all: hour χ²=27.46, p=0.237, peak 19 UTC.
- Non-Patoshi 0..54,316: hour p=0.154, peak 21 UTC; 20,000..54,316: p=0.069, peak 21 UTC.
- Non-Patoshi 54,317..70,000: hour χ²=35.91, p=0.042, peak 15 UTC; mild deviation only.
- High-b79 54,317..64,999: hour p=0.895, peak 12 UTC.
- Low-b79 burst 65,500..68,499: hour χ²=47.62, p=0.00187, peak 11 UTC, trough 15 UTC; caution: this is a short ~5-day window and hour is confounded with rapid hash-rate/date changes.
- Day-of-week tests are strongly confounded by the non-stationary block rate and short calendar spans (e.g., post-54,317 dow p<0.001); do not interpret them as weekly mining schedules without date/hash-rate detrending.

---

## 2. Out-of-sample false-positive calibration: 54,317..70,000

Filter tested: lanes {0,2}, ExtraNonce ≤ 6553, height span 60, rising ExtraNonce step 1..1500, outer-fraction anchor threshold 0.20, timing residual `Δt − 11.1·ΔExtraNonce ∈ [300, 5100]` seconds, path minimum 6 anchors (the `src/extension.py` path algorithm).

### 2.1 Validation in the Patoshi era (50,000..54,316)

- With the stated `[300, 5100]` window: **11 paths / 363 blocks**.
- With the project's existing `[295, 5105]` window: **11 paths / 368 blocks** (reproduces `late_368`).
- Pairwise background: lane-0/2 e≤6553 pool = 653; potential rising pairs (span 60, step≤1500) = 3,010; qualifying timing pairs = **681**; fraction of rising pairs = **22.625%**; per pool block = **1.0429**; per total block = **0.15775**; longest edge chain = 72 blocks.

### 2.2 Out-of-sample result (54,317..70,000)

- Total blocks: **15,684**.
- Lane 0/2 blocks: **1,196**; lane-0/2 with e≤6553: **1,179** (7.517% of all blocks; expected random 2-lane share ≈7.63%).
- Paths at minimum 6 anchors: **0 timed, 0 blocks** for `[300,5100]`, **0** for `[295,5105]`, and **0** for timestamp-blind paths.
- Path sensitivity: timed minimum 2 → 1 path / 2 blocks; timed minimum 3/4/6 → 0. Timestamp-blind minimum 2 → 17 paths / 50 blocks; minimum 3 → 5 / 18; minimum 4 → 1 / 6; minimum 6 → 0.
- Pairwise background: potential rising pairs = **1,851**; qualifying timing pairs = **348**; fraction of rising pairs = **18.801%**; per pool block = **0.29517**; per total block = **0.02219**; **491 blocks** involved. Compared with 50,000..54,316, qualifying edges per total block are **7.11× rarer** (0.15775 vs 0.02219).
- Null permutation (shuffle ExtraNonce among the 1,179-block pool, 200 draws): observed **348** edges; null mean **345.99**, sd **19.487**, max **411**, **p = 0.465**. The observed background is indistinguishable from random ExtraNonce permutation with the same marginals.
- Longest edge chain: **7 blocks / 6 edges** at heights **65,819, 65,829, 65,856, 65,907, 65,959, 65,975, 66,033** (2010-07-12 12:38–18:44 UTC). All seven are lane 2, b79=0/1, ExtraNonce 32→566, and outer fraction u<0.005 (no anchor; all fail the anchor threshold 0.20). This chain sits inside the post-65,500 low-b79 burst regime and is not Patoshi-like.
- Direct extension from the last Patoshi block 54,316 into 54,317..54,399: **0** qualifying extensions.
- Lane 0/2 blocks with ExtraNonce ≤25 after 54,316: **107**; none form a qualifying minimum-6 path.

**Conclusion:** There is **no genuine Patoshi-like continuation or brief reawakening** in 54,317..70,000. The exact false-positive background is **348 qualifying pairwise edges** (18.80% of 1,851 rising lane-0/2 pairs; 2.22% of all 15,684 blocks; 29.52% per eligible pool block), fully consistent with shuffled-ExtraNonce null (p=0.465); the path finder returns **0** paths at the standard minimum of 6 anchors.

---

## 3. Restart & gap forensics across Patoshi's 16 months

Primary Patoshi set: Lopp ∪ late blind 371 ∪ late timed 368, heights 1..54,316, n=**22,325**. Definitions:
- **low event:** Patoshi block with ExtraNonce ≤25.
- **reset transition:** Patoshi block with ExtraNonce ≤25 whose previous Patoshi block had ExtraNonce >25 (independent event; avoids repeated counting of consecutive low blocks within the same run).

### 3.1 Counts and sensitivity

| Patoshi definition | n (h1..54,316) | low e≤25 blocks | reset transitions |
|---|---:|---:|---:|
| Lopp ∪ late blind/timed (primary) | 22,325 | **333** | **99** |
| Grogan HIGH+MED | 22,368 | 362 | 102 |
| Lopp ∪ late ∪ Grogan main ∪ Grogan ledger (minus RUN_0704) | 22,554 | 400 | 115 |

Primary monthly reset counts: 2009-01: 17, 2009-02: 6, 2009-03: 6, 2009-04: 6, 2009-05: 6, 2009-06: 10, 2009-07: 5, 2009-08: 5, 2009-09: 7, 2009-10: 6, 2009-11: 6, 2009-12: 5, 2010-01: 4, 2010-02: 1, 2010-03: 3, 2010-04: 6.

### 3.2 UTC hour and day-of-week

For **reset transitions** (n=99, independent events):
- UTC hour χ²=21.00, **p=0.581** vs uniform; peak hour 15 UTC (9 events), trough hours 5,6,9,10,11,17,23 (2 each).
- Day-of-week χ²=6.99, **p=0.322** vs uniform; counts Mon..Sun = [10, 9, 19, 16, 16, 18, 11].
- Sensitivity: Grogan main hour p=0.347, dow p=0.286; union hour p=0.665, dow p=0.246.

For **all low-e≤25 blocks** (n=333):
- UTC hour χ²=68.80, p=1.86e-6; day-of-week χ²=19.96, p=0.0028.
- This apparent hour/day concentration is **not independent evidence of a human schedule**: low blocks cluster in time within the same early-run ramp, so treating all 333 blocks as independent overstates evidence. The 99 reset transitions (one per reset) show no such schedule.

### 3.3 Interval since prior block (downtime/gap signal)

For primary reset transitions:
- Gap since prior Patoshi block: median **4,995 s** (~83 min); quantiles [0%,10%,25%,50%,75%,90%,99%,100%] = [270, 1,766, 3,494, 4,995, 8,967, 47,596, 473,966, 862,029] s; mean 29,985 s.
- Fractions: >1 h **73.74%** (73/99), >6 h **16.16%** (16/99), >24 h **9.09%** (9/99). Categories: ≤1 h 26; 1–6 h 57; 6–24 h 7; >24 h 9.
- Non-low Patoshi blocks (n≈22k): gap median **1,204 s**; >1 h **9.89%**; >6 h **0.13%**. Mann-Whitney one-sided (reset > non-low) **p = 5.06e-41**.
- Gap since previous overall block for reset transitions: median **1,490 s**; quantiles [25, 236, 632, 1,490, 3,049, 3,839, 87,221, 90,390] s.

Sensitivity:
- Grogan main: reset gap median 5,070.5 s vs non-low 1,209 s; p=1.83e-41; >1 h 73.5%, >6 h 16.7%, >24 h 8.8%.
- Union: reset gap median 4,746 s vs 1,208 s; p=6.54e-43; >1 h 71.3%, >6 h 13.9%, >24 h 7.8%.

### 3.4 Bitcoin client release dates

Release dates used (v0.1 is the known initial release; others are local `../btc/bitcoin` git tag commit dates; v0.2.0 tag shares commit with v0.2rc2):
v0.1 2009-01-09; v0.1.5 2009-09-16 13:26:04; v0.1.6test1 2009-11-08 04:24:52; v0.2.0 2009-12-14 02:12:01; v0.2.2 2010-02-17 17:22:01; v0.2.4 2010-02-20 21:59:59; v0.2.5 2010-02-21 21:42:01; v0.2.6 2010-02-23 22:01:39; v0.2.7 2010-02-25 21:55:27.

Reset transitions after each release within 1/3/7/14 days:
- v0.1 (initial start): 0/6/8/11 (expected under uniform rate ~0.21/0.62/1.45/2.89 — high because this is the start of Patoshi's operation, not an upgrade).
- v0.1.5: 0/1/1/4; v0.1.6test1: 0/1/1/3; v0.2.0: 1/1/2/2; v0.2.2: 0/0/0/1; v0.2.4: 0/0/1/1; v0.2.5: 0/0/1/1; v0.2.6: 0/1/1/1; v0.2.7: 0/0/0/1.
- Aggregate excluding v0.1 (expected from uniform reset rate): 1 day observed 1 vs 1.652 (Poisson p≥obs 0.808); 3 days 4 vs 4.956 (p=0.729); 7 days 7 vs 11.564 (p=0.942); 14 days 14 vs 23.128 (p=0.984).
- Sensitivity confirms no spike: Grogan main 7-day 7 vs 11.91 (p=0.952); union 7-day 9 vs 13.43 (p=0.918).

**Interpretation:** Patoshi resets are **not** locked to UTC hour/day-of-week and **not** triggered by Bitcoin client release dates. They occur after substantially longer gaps than ordinary blocks (median 4,995 s vs 1,204 s; >6 h in 16.2% vs 0.13%), which is most consistent with restarts after operational downtime (human intervention or crash recovery) rather than a fixed scheduled watchdog. However, 26/99 resets occurred within ≤1 h and 57/99 within 1–6 h, so a mix of automated/watchdog/counter-wrap restarts cannot be excluded; the data alone cannot separate a human restart from an automated crash recovery.

---

## 4. Proposed rigorous follow-up experiments

### A. Timer robustness

1. **Full pre-registered specification curve:** enumerate all 36+ path settings × timing windows `[300,5100]` / `[295,5105]` × four Patoshi label sets (Lopp, Grogan main, GPoet high+medium, union) and report every result. Use run-level block bootstrap (resample runs, not blocks) and permutation p-values; report effect sizes with confidence intervals, not a selected setting.
2. **Matched-null calibration in every era:** for 2009, 50,000..54,316 and 54,317..70,000, permute ExtraNonce within 2016-height bins while preserving nonce lanes, timestamps and local ExtraNonce marginals. Compare observed vs null path counts, edge counts, longest-chain lengths and block participation. Pre-register the null test and the primary statistic.
3. **Slope stability and clock models:** estimate the 11.1 s/ExtraNonce slope separately per retarget epoch and difficulty regime; test for slope drift, negative inter-block timestamp jumps, header-time vs mediantime residuals and timestamp-withholding. Repeat using alternate timestamp estimators (e.g., trimmed/median times) to test whether the slope is a timestamp artifact.
4. **Endpoint and label sensitivity:** replace fixed endpoints/anchors with all candidate start/end anchors; swap Lopp for GPoet high/medium, Grogan main and BenSig-reconstructed lists; check whether the December 2009 path and 54,316 endpoint remain the only long solution. Require any claimed continuation to survive this multiverse.
5. **Raw-header replay:** verify every candidate link against `data/headers.bin`/`long.bin`, reconstructed coinbases and Merkle roots; use raw headers rather than CSV-derived fields; recompute the filter from raw bytes and hash-verify all witnesses.
6. **Power analysis for reawakening:** simulate Patoshi-like 2-lane ramps with realistic nonce/ExtraNonce distributions and 11.1 s timing at 54,317..70,000; compute the minimum chain length/edge rate detectable at 80% power and publish the exact false-positive background table (we measured 348 edges; null 345.99 ± 19.49).
7. **Competing physical models:** fit/compare independent geometric discovery, multi-lane parallel scanning, timestamp jitter and withholding models via likelihood or approximate Bayesian computation using residual distributions, outside-lane peer blocks and inter-block gaps as controls. Report model-conditional predictions for 54,317..70,000.

### B. Broader blockchain patterns

1. **Mixture/changepoint modeling of nonce bytes:** fit finite-mixture and Bayesian changepoint models to b79, b76, lane occupancy, ExtraNonce and implied rate across 0..70,000. Test whether the ~65,500 low-b79 burst and the ~15–18 MH/s high-b79 run species correspond to discrete software/miner regimes; validate change dates against block timestamps and difficulty retargets.
2. **Multi-feature non-Patoshi streak search:** extend streak detection to 55,001..70,000 with ExtraNonce step, b79 regime, nonce mod 4/8/16, coinbase scriptSig/address and ntx/size/fee features; use strict matched-null calibration and report all candidate chains. Test whether any candidate links to 54,316 or to known May 2010 spend-linked rewards.
3. **Wallet/software clustering without spend data:** use coinbase address/key reuse, scriptSig encoding, fee-paying blocks and coinbase output values to cluster non-Patoshi blocks into wallet/software families; compare with Grogan external clusters and public miner lists, keeping spend status out of the classifier to avoid circularity.
4. **SSE2/4-way/GPU positive controls:** test nonce mod-4/8/16 and nonce-range truncation in 50,000..70,000 against post-2010-08-15 v0.3.10 `-4way` blocks as a positive control if headers beyond 70,000 are available; distinguish true alignment signatures from b79 truncation/scan-range effects.
5. **Formal restart survival model:** model reset transitions as competing risks (human restart, crash/watchdog, counter wrap) using gap duration, UTC hour, day-of-week, client release windows, lane activity and block rate; include random effects for runs. Pre-register the covariates and report out-of-sample predictive performance.
6. **Unexplored-range behavioral scan 55,001..70,000:** scan for additional fingerprints — block size/ntx/fee regimes, header-time vs mediantime residuals, difficulty-retarget boundary effects, address reuse, and diurnal patterns after detrending date/hash-rate growth. Use 0..55,000 as training and 55,001..70,000 as a held-out test where possible.
7. **Cross-source replication:** join these findings to independent public early-block datasets and the Grogan ledger at the transaction/address level; require any new species or continuation claim to replicate across at least two independent nonce/ExtraNonce feature families and a held-out height range.

---

## 5. Caveats

- Block header timestamps are miner-controlled and not always monotonic (negative inter-block deltas exist); all timing tests inherit this limitation.
- Implied MH/s is a conditional scan-rate proxy under explicit assumptions (nonce restarts at zero on each new parent; one scan per wrap); it is not a hardware or identity claim.
- Release dates for v0.1.5..v0.2.7 are local git tag commit dates, not independently verified publication announcements; v0.2.0 shares a commit with v0.2rc2.
- Day-of-week tests over post-54,317 are confounded by rapid calendar/hash-rate changes; hour-of-day tests over the short 65,500..68,499 burst are similarly confounded.
- `RUN_0704` is a four-block known external collision; strict consecutive non-Patoshi streak detection does not recover it because other miners' blocks are interleaved. It is reported separately, and gap-tolerant detectors require stronger assumptions to avoid merging unrelated miners.
- Species labels describe statistical signatures only; they do not identify owners, hardware, or legal entities.
