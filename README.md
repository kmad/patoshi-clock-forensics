# The Eleven-Second Clock in Bitcoin's First Year
### Counterfactual SHA-256d Proofs (`4.79T` Hashes), Hardware & Duty-Cycle Physics, `v0.1 → v0.2` Client Upgrade, May 2010 `0xff` `SelectCoins` Mechanics, and Independent Audit of `satoshi-bitcoin-ledger`

[![Verify Offline (Python 3 Stdlib)](https://img.shields.io/badge/offline_verifier-2%2C169_SHA--256d_witnesses_OK-brightgreen)](#quick-start--3-second-zero-dependency-verification)
[![License: MIT / CC BY 4.0](https://img.shields.io/badge/license-MIT_%2F_CC_BY_4.0-blue.svg)](LICENSE)

> **Epistemic boundary:** Every result in this repository is derived from public historical Bitcoin blockchain bytes (`2009–2017`) and pinned open-source Bitcoin C++ commits (`v0.1.0–v0.3.0`). **"Patoshi"** denotes a reproducible mining software, timing, hardware, and wallet fingerprint — **never** a claim of legal identity, single-person operation, or current private-key possession.

```sh
# Verify all 32 frozen manifests, 2,169 Difficulty-1 SHA-256d witnesses, 5,647 GPU records,
# 16/16 canaries, six-header exact rational proof, and 11 SelectCoins unit tests in ~1 second
# (pure Python 3 standard library — zero downloads or third-party packages required):
python3 scripts/verify_all.py
```

---

## 1. What Is New Here (Summary of Novel Findings)

Recent publications — including **Conor Grogan's** open-source ledger ([`jconorgrogan/satoshi-bitcoin-ledger`](https://github.com/jconorgrogan/satoshi-bitcoin-ledger), Dec 29, 2026), **Alex Thorn & Eli Nagar's** cross-audit ([`intangiblecoins/satoshi-blocks`](https://github.com/intangiblecoins/satoshi-blocks) & [Issue #1](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/issues/1), Dec 30, 2026), and **Sergio Demian Lerner's** `19,515`-block winning-header re-mining study ([*"Satoshi's miner, the PS3, and a 17-year-old memory leak"*](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/), Dec 30, 2026) — have significantly sharpened what is known about Bitcoin's dominant early miner.

This repository contributes **six genuinely new, independently verifiable results** that have not previously appeared in the public literature (see [Section 3](#3-prior-art-citations--honest-priority-matrix) and [`docs/NOVELTY_AND_PRIOR_ART.md`](docs/NOVELTY_AND_PRIOR_ART.md) for a strict claim-by-claim prior-art audit):

### 1.1 The `11.11-Second` ExtraNonce Clock & Four `[300, U]` Post-Win Sleep Windows
Subtracting **`~11.11 seconds` per `extraNonce` step** ($R = \Delta t - 11.11\,\Delta E$) from the timestamp gap between consecutive Patoshi blocks — including gaps with intervening peer blocks — collapses messy rising intervals onto sharp post-win sleep windows starting at **`300 s` (5 minutes)** up to four era-specific ceilings (`U = 1,500 s → 2,700 s → 7,200 s → 5,100 s`, catching `99.2%` of Era-1 links with `0 / 10,840` below `299 s`):
* **Zero-label out-of-sample cross-validation (`10^139.8 : 1` LR, `38.12σ`):** Filtering strictly adjacent blocks using only `lane_be ∈ {0,2,3,4,5} & hdr79 ≥ 64` (zero Patoshi block lists), training on **even** 500-height bins recovers $\hat{\beta} = 11.125\text{ s/step}, \hat{L} = 300\text{ s}$, and achieves $\Delta\text{LL} = +321.94\text{ nats}$ strictly **out-of-sample on odd** 500-height bins (`PIT KS = 0.0213, p = 0.0876`; `0 / 1,000` look-elsewhere permutations, [`extensions/timer_statistical_proofs/`](extensions/timer_statistical_proofs/REPORT.md)).
* **Zero-Patoshi-timestamp external-peer-clock proof:** Using *only* outside-5-lane external miners' UTC timestamps bracketing Patoshi streaks (`3,358` brackets across `459` strata; zero Patoshi `nTime` values in the dependent variable), external clocks stretch by **`10.38 ± 1.75 s/step`** (Huber-IRLS, $z = 5.92, p = 0.0005$) and **`11.59 ± 1.54 s/step`** (5%-trimmed OLS, $t = 7.50$), falsifying synthetic `nTime` stamping.
* **Genesis-week `R = 0` tick calibration ($R^2 = 0.999944$):** Building on a [June 2020 Bitslog comment by `TechMiX` and Lerner](https://bitslog.com/2020/06/22/a-new-mystery-in-patoshi-timestamps/) noting missing 300 s delays in the first ~40 blocks, we show **`5 / 5` (`100%`)** of Patoshi session starts in heights `1..42` (`#1→2, #15→16, #26→27, #28→29, #38→39`) omitted post-win sleep (`0 / 12` in `43..500`, Fisher $p = 1.62 \times 10^{-4}$). Regressing `dt` (`79, 12, 123, 46, 23 s`) on `dExtraNonce` (`7, 1, 11, 4, 2`) at `R = 0` directly measures the raw hardware sweep period at **`11.1061 ± 0.0481 s/step`** (residual SD `0.391 s`, matching 1-second integer quantization `0.408 s`).

<p align="center">
  <img src="assets/figures/timing_era1.svg" width="48%" alt="Era 1 11.1s timing adjustment" />
  <img src="assets/figures/timing_eras.svg" width="48%" alt="Four-era post-win sleep ceilings" />
</p>

### 1.2 `4.79 Trillion` Counterfactual SHA-256d Hashes ("The Missing Winning Tickets" Proof)
Prior re-mining studies ([Lerner 2020](https://bitslog.com/2020/08/22/the-patoshi-mining-machine/), [Lerner Dec 30, 2026](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/)) searched *actual winning* `(0, 0)` block headers for extra sibling nonces. Here we reconstruct **hypothesized earlier, unsuccessful block headers** — decrementing `extraNonce` by `1` and rolling `nTime` back by `11 seconds` `(e - 1, t - 11s)` — and exhaustively enumerate all `819,200,000` Patoshi nonces (`0.88T` baseline CPU hashes + `3.91T` CUDA L4 GPU hashes, [`extensions/colab_sha256d_suite/`](extensions/colab_sha256d_suite/REPORT.md)):
* **Primary & 2-lane survivorship depletion:** If Patoshi really searched `(e - 1, t - 11s)` and only advanced because it failed to find a block, those headers must hold *too few* Difficulty-1 solutions. Across `256` Era-1 blocks, `(e - 1, t - 11s)` holds **`11` solutions vs. `46` at `(e - 1, t + 11s)`** (`48.8` random expectation, $p = 1.4 \times 10^{-5}$); across `384` two-lane Era-4 blocks, active lanes `{0, 2}` hold **`0` solutions vs. `38` in control lanes `{1, 3}`** ($p = 2.9 \times 10^{-11}$); across `256` non-Patoshi stock blocks (`P5_STOCK_DISSOC`), `(e - 1, t - 11s)` holds **`48` vs. `48.83` expected (`ratio = 0.983, p = 1.000`)**.
* **Live mempool template assembly (`P1_MULTITX`, `96` multi-tx blocks):** Rebuilding `(e - 1, t - 11s)` **with** ordinary user transactions `vtx[1..]` is heavily depleted (**`8` hits vs. `18.31` null, $p_{\le} = 0.00587$**), whereas rebuilding **without** `vtx[1..]` (coinbase-only) is completely fresh (**`17` vs. `18.31`, $p = 0.907$**) — proving cryptographically that user transactions were already hashed inside Patoshi's Merkle template `11 seconds` earlier.
* **1st & 2nd Beatty harmonics (`jumps 5..8` and out-of-sample `jumps 9..16`, `P4_BEATTY_2ND`):** Because `163.84M / 14.75 MH/s ≈ 11.11 s` has a fractional ~0.11 s part, whole-second timestamp rounding shifts depletion predictably between **`-11 s` and `-12 s`**. On `288` fresh blocks across jumps `9..16`, `-11 s` hits **`[0, 0, 4, 5, 0, 0, 0, 3]`** (harmonic rebound at `j ∈ {11, 12}` `9/72` surrounded by **`0 / 180` total blackout** at `{9, 10, 13, 14, 15}`, Fisher $p = 8.71 \times 10^{-6}$; `{13, 14, 15}` alone = `0 / 108` vs `20.60`, $p_{\le} = 1.13 \times 10^{-9}$) while `-12 s` flips in antiphase (**`[2, 4, 3, 3, 8, 10, 9, 8]`**, `47 vs 12`, $p = 5.13 \times 10^{-6}$).
* **1-byte `e = 256 → 257` `S0` shutoff gate (`P2_S0_XOVER`, `379` blocks in `21,309..25,023`):** At `e <= 256`, Lane `0` (`S0`) is depleted (`1` vs `6.83`, $p_{\le} = 0.0085$) alongside `{S2, S3}` (`2` vs `13.66`). Immediately above the 1-byte `uint8_t` boundary (`e >= 257`), **Lane `0` snaps back to `100%` fresh null (`7` vs `7.63`, $p_{\le} = 0.506$) while `{S2, S3}` drop to `0 / 15.26` ($p_{\le} = 2.36 \times 10^{-7}$)**.
* **Immediate peer-parent switching (`P6_PARENT_XFER`, `240` blocks) & master lane priority `5 > 4 > 3 > 2 > 0` (`P6_REAL_WINNERS`, `1,024` winners):** Depletion sits strictly on the newly arrived peer parent (`2` vs `24` grandparent early, $p_{\le} = 3.28 \times 10^{-8}$; `9` vs `27` late, $p_{\le} = 8.65 \times 10^{-4}$). On `1,024` real winning headers (`1,024 / 1,024` published nonces recovered, `99` extra sibling hits matching conditional Poisson `100.76`), cross-lane unused winners sit `4.1×` more often in lower-numbered lanes (`lane < win_lane = 65` vs `lane > win_lane = 16`, while other-lane inner position is uniform `38 vs 43`, $p = 0.58$), establishing **master selection priority `5 > 4 > 3 > 2 > 0`** (matching the empirical `2,000..18,004` win taper `S5: 1,804 → S4/S3: 1,727/1,748 → S0/S2: 1,621/1,552`).

<p align="center">
  <img src="assets/figures/replay.svg" width="48%" alt="Counterfactual SHA-256d depletion" />
  <img src="assets/figures/restarts.svg" width="48%" alt="e <= 256 S0 restart boundary" />
</p>

### 1.3 `73.75 MH/s` Active Burst Speed (Refuting a Single PlayStation 3) & 12-Retarget Passive Duty-Cycle Scaling ($R^2 = 0.9978$)
In his Dec 30, 2026 article, [Sergio Demian Lerner](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/) proposed that a single PlayStation 3 (`6` Linux-accessible Cell SPEs, benchmarked at `21.5 MH/s` total = `3.58 MH/s` per SPE in `cellminer`) could have run Patoshi's 5 workers because *"Satoshi's whole miner peaked at about 6–7 Mh/s."*
* **Sleep-diluted output vs. active burst speed:** `4–7 MH/s` is Patoshi's *time-averaged* output while **sleeping `70–94%` of the time** inside `[300, U] s` post-win pauses. During active hashing, each worker swept `163,840,000` nonces in `11.11 s` = **`14.75 MH/s` per worker (`73.75 MH/s` across 5 workers; `29.50 MH/s` across 2 workers)** — **`3.4×` faster than an entire tuned 6-SPE PlayStation 3** (`4.1×` faster per worker than one SPE).
* **Natural experiment across 12 difficulty retargets (`D = 1.00 → 11.46`, [`extensions/duty_cycle_physics/`](extensions/duty_cycle_physics/README.md)):** Holding 2-worker burst speed fixed at `29.52 MH/s` and mean sleep fixed near `2,700 s` (`[300, 5100] s`), rising difficulty automatically lengthened active hashing per block by `11.46×` while sleep stayed constant — passively driving Patoshi's active duty cycle from **`5.7%` (`1.53 MH/s` effective)** at `D = 1.00` to **`39.0%` (`10.97 MH/s` effective with just 2 workers!)** at `D = 11.46` ($R^2 = 0.9978$, zero free parameters). Simultaneously, inhomogeneous Poisson peer arrivals over $T = R + 11.11\,\Delta E$ resolve the declining `0`-peer / rising `≥1`-peer `R` histograms with zero free shape parameters (`Era 1 χ² = 18.6, p = 0.93`).

### 1.4 Direct On-Chain Proof That Patoshi Upgraded from Bitcoin `v0.1.x` to `v0.2.x`
Auditing all 83 Git commits (`v0.1.5..v0.3.0`) in Bitcoin's source history ([`extensions/version_upgrade_and_selectcoins/`](extensions/version_upgrade_and_selectcoins/REPORT.md)) pinpoints the single free-transaction fee-policy switch to **SVN r42** (commit [`107d9e28`](https://github.com/bitcoin/bitcoin/commit/107d9e288df8207e83f4273a8dcd631412f89889), `2009-12-06 00:29:09 UTC`, tagged `v0.2.0` on `2009-12-14 02:12:01 UTC`, 76 minutes before Bitcoin's first post-`v0.1` block `#29,664`):
* `v0.1.0–v0.1.5` enforced `tx.GetMinFee(pblock->vtx.size() < 100)` — rejecting zero-fee transactions `≥ 10,000 B` or once a block reached `100` transactions.
* `v0.2.0+` enforced `tx.GetMinFee(nBlockSize)` — accepting zero-fee transactions `< 60,000 B` while block size `< 80,000 B`, and `< 3,000 B` up to `< 200,000 B`.
* Across all `2,114` non-empty blocks (`6,226` ordinary transactions) in `0..59,571`, **`2,114 / 2,114` (`100%`)** match stock `BitcoinMiner()`'s multi-pass numeric-`uint256` `mapTransactions` ordering. Four timing-verified, 17-year-unspent Patoshi blocks — **`#44,410`** (`2010-03-08`, `18.7 KB` free tx) and **`#51,728, #51,730, #51,737`** (`2010-04-18`, packing `378 / 113 / 201` free txns, with `#51,728` specifically exercising the `80–200 KB` `< 3 KB` second branch up to `97,776 B`) — violate `v0.1.x` while obeying `v0.2.x` with zero violations, proving Patoshi actively upgraded its custom miner onto post-r42 (`v0.2+`) code by March 8, 2010.

### 1.5 Exact C++ `SelectCoins` & Berkeley DB `DB_BTREE` Mechanism for the May 2010 `"0xff"` Spends
[Conor Grogan (Dec 29, 2026)](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/blob/main/docs/SPEND_AUDIT.md) observed that all 12 Patoshi coinbase txids funding the two May 17, 2010 transfers (`500 BTC` and `100 BTC`, first listed by [Gudmundsson 2022](https://skemman.is/bitstream/1946/42021/1/Blockchain%20network%20analysis%20-%20Steindor%20Gudmundsson.pdf)) end in `ff` (top 18 of 22,368 in reversed wire bytes). Auditing pinned `v0.1.5..v0.3.0` C++ wallet code ([`extensions/may2010_coin_selection/`](extensions/may2010_coin_selection/REPORT.md)) reveals the exact mechanical cause:
* **Single-coin (`≤ 50 BTC`) vs. multi-coin (`> 50 BTC`) code paths:** Exact/single-coin spends (`S01, S06, S08, S09, S13`) iterate `mapWallet` sorted by numeric `uint256` (selecting **numeric rank `#1`**). Multi-coin spends (`> 50 BTC`) build `vector<pair<int64, CWalletTx*>> vValue` and call `sort(vValue.rbegin(), vValue.rend())` — tie-breaking equal `50 BTC` coinbases by **descending `CWalletTx*` RAM heap pointer**.
* **Cold Berkeley DB `DB_BTREE` reload + Pass-0 `rand() % 2` + ascending wire-byte `vin`:** `CWalletDB::LoadWallet` iterates `wallet.dat`'s BDB `DB_BTREE` in raw serialized wire-byte order (`00... → ff...`), allocating `ff...` coinbases at the highest heap addresses so reverse-pointer sort places `ff...` first, flips `rand() % 2` on Pass 0 (explaining why `S11` stopped at rank 18 leaving `#877` and `#15,625` for `S12` at $p = 0.25$, with no wallet-rotation cutoff needed at scan-adjusted $p = 0.462$), and serializes `vin` via `set<CWalletTx*>` in **ascending wire-byte order** (`188 / 552 = 34.1%` of all early `≥ 3`-input coinbase spends exhibit this exact cold-reloaded BDB wallet signature).

### 1.6 Spend-Blind `395`-Session Miner Census (`OR = 128.17`) & Reconciled Ledger (`1,119,602 – 1,119,952 BTC` Unspent)
* **Spend-blind early miner census ([`extensions/early_miner_census/`](extensions/early_miner_census/REPORT.md)):** Because stock `BitcoinMiner()` bumped `bnExtraNonce` whenever `nTransactionsUpdated` changed, $I(h) = C_{\text{tx,before}}(h) - \text{extraNonce}(h)$ is piecewise-constant within a single continuous `bitcoind` process. Combining $I(h)$ with $v(h) = \text{nonce}_{\text{le}} / \Delta t$ across `30,024` outside-5-lane blocks in `0..59,571` isolates **`395` discrete non-Patoshi `bitcoind` sessions (`11,776` blocks)**, validated out-of-sample against raw multi-input co-spends at **`OR = 128.17` ($z = 306.72, p = 0.000999$)** — including the 91-block December 2009 stock miner **`RUN_0704`** (`86 / 86 = 100%` spent outside its `30,241..30,259` trajectory crossing with Patoshi, accounting for all four Dec 5–7, 2026 spends `#30,150, #30,169, #30,178, #30,250`).
* **Reconciled ledger audit ([`extensions/grogan_clock_audit/`](extensions/grogan_clock_audit/README.md)):**
  * **Confirmed 2009 Satoshi sends (Grogan Grade A, `6` blocks = `300 BTC`):** `6 / 6` pass the `11.11 s` clock (`0` added, `0` removed). `13 / 14` Grade B 2010 sends pass, and our clock audit strengthens `#18,522` (July 2010) as a required timing bridge inside Run 55 ($R_{\text{bypass}} = 4,723.6\text{ s} > 2,700\text{ s}$).
  * **Blind removal of `10 / 13` spent Grade C collisions:** Caught purely from `11.11 s` clock/monotonicity violations, including catching a `LEAD_EDGE` run-overlap bug in Grogan's `verify.py:714` (`#25,593`, where Run 78 overlaps Run 77) and Spring 2010 `#53,003` (giving **`0 / 368 = 0.00%` 17-year spend rate** on our timed Spring 2010 `Patoshi_368` set vs. `242 / 285 = 84.91%` for same-lane peers).
  * **Cryptographic & timing restoration (`+2,900` to `+3,250 BTC` net unspent):** Restoring the `46` unspent Jan 2009 Double-Helix exclusions (`hdr79` Bayes factor `2.0 × 10^39 : 1`, GPU `m11 = 2` vs `8.77`, $p_{\le} = 0.0075$; rising-counter restoration independently noted by [Alex Thorn's Issue #1](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/issues/1)) plus `+20` timed Spring 2010 blocks moves Grogan's unspent pattern-attributed balance from `1,116,702.49 BTC` (`22,334` blocks) to **`1,119,602.49 – 1,119,952.49 BTC` (`22,392 – 22,399` unspent blocks)**, with an upper envelope near `~1,121,200 BTC` from `~25–35` unspent `BORDERLINE` exclusions in `P3_DISPUTED_ARB` (`m11 = 4` vs `p11 = 13`, McNemar $p = 0.0352$).

---

## 2. Plain-English Walkthrough (For the Bitcoin Community)

### The Two Odometers Inside Every Early Block
When an early Bitcoin node mined, it spun two counters while running SHA-256 hashes over an 80-byte block header:
1. **`nonce` (the fast counter):** A 32-bit integer (`0` to `4.29 billion`) in the block header. Stock Bitcoin `v0.1` counted `0, 1, 2, 3...`.
2. **`extraNonce` (the slow counter):** Whenever the fast counter rolled over (or a second ticked), the miner incremented a counter inside the payout ("coinbase") transaction by `+1`, changing the Merkle root and giving a fresh batch of nonces.

Instead of counting `0, 1, 2...`, Patoshi searched only **five narrow "lanes"** when reading the 4 nonce bytes big-endian (Lanes `0, 2, 3, 4, 5` out of 27, skipping Lane `1`), each exactly `163,840,000` hashes wide.

### How the `11.1-Second` Clock & "Missing Lottery Tickets" Test Work
* **Stripping out the mining time:** Every click of Patoshi's `extraNonce` took **`11.11 seconds`**. Subtract `11.11 s × (extraNonce clicks)` from the gap between two Patoshi blocks and what remains is a sharp, deliberate **post-win pause ("nap")** starting at exactly `5 minutes (300 s)` up to a fixed ceiling (`25`, `45`, `120`, or `85` minutes). Independent outsiders' block timestamps stretch by the same `~11 s` per Patoshi click, and during Bitcoin's first 42 blocks on Jan 9–10, 2009, a boot-up guard bug skipped the 5-minute nap on the first win of all 5 sessions — revealing raw `11.106 s` ticks directly on-chain.
* **Checking the failed attempt `11 seconds` earlier:** Every 5-lane sweep (`819.2M` hashes) has a `~19.1%` chance of holding a valid Difficulty-1 block hash by pure luck. If Patoshi really hashed the *same* block template `11 seconds` earlier at `extraNonce - 1` and only moved on because it **lost**, then rebuilding that earlier `(-1 click, -11 seconds)` header and hashing all `819.2M` nonces on a GPU must turn up **far fewer winning hashes than chance** (if a winning ticket had been sitting there, Patoshi would have published the block 11 seconds earlier!). That exact deficit appears across thousands of Patoshi blocks — and vanishes completely at `+11 seconds`, on `dE = 1` fresh post-sleep blocks, on `256` ordinary miners' blocks, or if you strip out the user transactions that were sitting in Patoshi's mempool `11 seconds` earlier.
* **Why one PlayStation 3 wasn't fast enough — and why 2010 didn't need new hardware:** Because Patoshi slept for `5 to 85 minutes` after every block in 2009, its *average* output looked like a modest `4–7 MH/s` PC or PS3. Under the hood, sweeping `163.84M` hashes per lane in `11.11 s` required **`14.75 MH/s` per worker (`73.75 MH/s` across 5 workers)** — `3.4×` faster than an entire 6-core PS3 (`21.5 MH/s`). When Bitcoin's Difficulty rose `11.5×` in Spring 2010, Patoshi's remaining 2 workers (`29.5 MH/s` burst) simply spent **`39%` of their time awake instead of `6%`**, automatically scaling effective network hashrate from `1.5 MH/s` to `11.0 MH/s` without adding hardware.

---

## 3. Prior Art, Citations & Honest Priority Matrix

Full audit with verbatim quotes and URLs: [`docs/NOVELTY_AND_PRIOR_ART.md`](docs/NOVELTY_AND_PRIOR_ART.md).

| Finding / Component | Prior Public Literature (Cited Credit) | What Is New in This Repository |
| :--- | :--- | :--- |
| **Nonce lanes `{0,2,3,4,5}`, top-down inner scan, `5→4→2` worker table & `13,085` restart budget** | **Sergio Demian Lerner** ([2013](https://bitslog.com/2013/04/17/the-well-deserved-fortune-of-satoshi-nakamoto/), [2019](https://bitslog.com/2019/04/16/the-return-of-the-deniers-and-the-revenge-of-patoshi/), [June 2020](https://bitslog.com/2020/06/22/a-new-mystery-in-patoshi-timestamps/), [Aug 2020](https://bitslog.com/2020/08/22/the-patoshi-mining-machine/), [Dec 30, 2026](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/)) & **Kim Nilsson** (2020) established the `163.84M`-nonce lanes, ~5-min floor / 25-min early cap, Double Helix, top-down inner-lane scanning (`380/399` on winning headers), `5→4→2` worker table, and `~13,085`-work-unit restart rule. | **`11.11 s/step` clock subtraction** ($R = \Delta t - 11.11\,\Delta E$), four `[300, U]` uniform windows, **`14.75 MH/s/worker` (`73.75 MH/s`) active burst speed** refuting the single-PS3 (`21.5 MH/s`) estimate, **master lane priority `5 > 4 > 3 > 2 > 0`**, six-header rational counterexample to fixed-offset 2-lane races, and zero-parameter geometric step scaling. |
| **Counterfactual `(e - 1, t - 11s)` SHA-256d survivorship depletion & Beatty harmonics** | *No prior art.* Prior re-mining only tested *actual winning* `(0, 0)` templates. | **`4.79T`-hash counterfactual replay** across `(-1, -11s)` vs `(+11s)`, 2-lane `{0,2}` vs `{1,3}`, `WITH` vs `WITHOUT` `vtx[1..]` mempool timestamping, `e = 256` `S0` shutoff crossover, 1st & 2nd Beatty `-11s/-12s` harmonics (`jumps 5..16`), immediate peer-parent transfer, `256`-block stock negative control, and `250`-block disputed ledger arbitration. |
| **Genesis `1..42` skipped first-win sleep** | **`TechMiX` & Lerner** ([June 24–25, 2020 comment](https://bitslog.com/2020/06/22/a-new-mystery-in-patoshi-timestamps/)) noted 4 early pairs in `1..40` lacked the `300 s` floor. | Exact `5 / 5` session-start identification in `1..42` ($p = 1.62 \times 10^{-4}$) and **`R = 0` regression `dt / dE = 11.1061 ± 0.0481 s/step` ($R^2 = 0.999944$)**. |
| **Poisson peer thinning & 12-retarget passive duty-cycle scaling** | **OrganOfCorti** ([2014](https://organofcorti.blogspot.com/2014/08/167-satoshis-hashrate.html)), **Jameson Lopp** ([2022](https://blog.lopp.net/was-satoshi-a-greedy-miner/)), and **Szpili** ([`patoshi-forensics`](https://github.com/Szpili/patoshi-forensics)) tracked effective block-share trends. | **Zero-parameter inhomogeneous Poisson peer thinning** ($\chi^2 = 18.6, p = 0.93$) and **fixed `29.52 MH/s` passive duty-cycle scaling (`5.7% → 39.0%`, $R^2 = 0.9978$)** across 12 retargets (`D = 1.00 → 11.46`). |
| **`v0.1.x → v0.2.x` SVN r42 `GetMinFee` upgrade proof** | *No prior art.* ([Gudmundsson 2022](https://skemman.is/bitstream/1946/42021/1/Blockchain%20network%20analysis%20-%20Steindor%20Gudmundsson.pdf) listed `#51,728..51,737` in a block table without inspecting tx sizes or fee rules.) | Pinpointing **SVN r42 (`107d9e28`)**, verifying `2,114 / 2,114` blocks match stock `BitcoinMiner()`, and proving Patoshi blocks `#44,410` & `#51,728, #51,730, #51,737` required `v0.2+` byte-threshold `GetMinFee(nBlockSize)`. |
| **May 2010 `0xff` `SelectCoins` BDB `DB_BTREE` mechanism** | **Gudmundsson (2022)** identified the 12 spent inputs; **Conor Grogan ([Dec 29, 2026](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/blob/main/docs/SPEND_AUDIT.md))** discovered all 12 end in `ff` (top-18 reversed bytes); **`satoshioncha.in`** covered `≤ 50 BTC` exact-match only. | **`SelectCoins` reverse-pointer sort (`(nValue, CWalletTx*)`) after BDB `DB_BTREE` reload**, Pass-0 `rand() % 2` subset skips ($p = 0.25$ / `0.462`), ascending wire-byte `vin` (`set<CWalletTx*>`), and `188 / 552` (`34.1%`) early cold-wallet diagnostic. |
| **Ledger reconciliation (`0..54,316`) & Dec 2009 external crossing** | **Lopp & Ben Sigman** (`21,953` blocks); **Whale Alert ([2020](https://whale-alert.medium.com/the-satoshi-fortune-e49cf73f9a9b))** (`#54,316` endpoint); **Wicked** ([`@w-s-bitcoin`](https://wickedsmartbitcoin.com/patoshi_pattern)); **mononaut** & **Arkham ([Dec 5–6, 2026](https://arkm.com/research/early-patoshi-bitcoin-address-moves-50-btc-likely-not-satoshi-on-chain-data))** (Dec 2026 spends); **Conor Grogan ([Dec 29, 2026](https://github.com/jconorgrogan/satoshi-bitcoin-ledger))** (`22,368` main / `1,116,702.49 BTC` unspent, lane retirement, 58-spend audit); **Alex Thorn & Eli Nagar ([Dec 30, 2026](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/issues/1))** (`44` rising-chain Double-Helix restoration & `nonce/dt` check); **OrganOfCorti (2014)** & **Blackburn et al. ([`arXiv:2206.02871`](https://arxiv.org/abs/2206.02871))** (early miner clustering). | **Spend-blind GPU SHA-256d arbitration (`P3_DISPUTED_ARB`)** of all `250` disputed blocks, **`0 / 368` (`0.00%` spent)** timed Spring 2010 reconciliation (blindly excluding `#53,003`), blind `11.1 s` catch of `10 / 13` Grade C errors + `verify.py:714` `LEAD_EDGE` overlap bug (`#25,593`), **91-block `C_tx - extraNonce` `RUN_0704` reconstruction** (`30,241..30,259` crossing), and **`395`-session outside-lane `bitcoind` census (`OR = 128.17, z = 306.72`)**. |

---

## 4. Quantitative Summary Tables

### 4.1 Reconciled Pattern-Attributed Ledger (`0..55,000`, Dec 19, 2026 Spend Census)

| Ledger / Revision | Mined Blocks | Spent (2026) | Grade (`A / B / C / D`) | Unspent Blocks | Unspent BTC (incl. `2.49` fees) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Lopp / BenSig (`0..49,973`)** | `21,953` | `35` | `6 / 12 / 17 / 0` | `21,918` | `1,095,902.49` |
| **Grogan Main (`HIGH + MED`, `0..54,316`)** | `22,368` | `34` | `6 / 14 / 13 / 1` | `22,334` | `1,116,702.49` |
| **Reconciled (`11.11 s` Clock + 2-Track DP)** | `22,419–22,420` | `27` | `6 / 14 / 6 / 1` | `22,392–22,393` | **`1,119,602.49 – 1,119,652.49`** |
| **Reconciled (+ 5 Anchor Mini-Restarts & Overlap/Edge Fixes)** | `22,421–22,423` | `24` | `6 / 14 / 3 / 1` | `22,397–22,399` | **`1,119,852.49 – 1,119,952.49`** |

### 4.2 CUDA NVIDIA L4 SHA-256d Verification Suite (`5,647` Tasks = `3,908,632,714,834` Hashes)

| Experiment | Hashes | Core Comparison (`Observed` vs. `Null / Control`) | Exact `p`-Value | Physical Conclusion |
| :--- | :---: | :--- | :---: | :--- |
| **`P1_MULTITX`** (`96` blocks) | `393.2B` | `with_tx_m11 = 8` (`E = 18.31`, `p11 = 15`) vs `without_tx_m11 = 17` (`p11 = 17`) | $p_{\le} = 0.00587$ (`without_tx` $p = 0.907$) | Mempool txns `vtx[1..]` were already in Patoshi's Merkle tree at `t - 11 s`. |
| **`P2_S0_XOVER`** (`379` blocks) | `310.5B` | `e <= 256`: `S0 = 1`, `{S2,S3} = 2` (`E = 6.83/lane`); `e >= 257`: **`S0 = 7`**, **`{S2,S3} = 0`** (`E = 7.63/lane`) | `{0,2,3}` $2.11 \times 10^{-6}$ $\to$ `{2,3}` $2.36 \times 10^{-7}$ (`S0` null $p = 0.506$) | `S0` shut off cleanly across the 1-byte `e = 256 → 257` boundary while `{S2, S3}` kept hashing. |
| **`P2_DE1_FLOOR`** (`160` blocks) | `262.1B` | `de1_m11 = 28` vs `de1_p11 = 29` (`E = 30.52`) | $p = 1.000$ | Zero failed sweeps on `dE == 1` blocks immediately after `[300, U]` post-win sleep. |
| **`P3_DISPUTED_ARB`** (`250` blocks) | `409.6B` | `m11 = 19` vs `47.68` (`p11 = 42`): `Gplus` Era1 `0/40`, Era2/3 `{0,2,3}=1/11.9`; `Lhelix` `2/8.77`; `Lcoll` `4/9.73` (`p11=13`) | Combined $p_{\le} = 2.03 \times 10^{-6}$; `Gplus` $8.75 \times 10^{-5}$; `Lhelix` $0.00747$; `Lcoll` $0.0352$ | Both Grogan-only additions (`Gplus`) and Double-Helix / mini-run exclusions are genuine Patoshi cohorts. |
| **`P4_BEATTY_2ND`** (`288` blocks, `j=9..16`) | `471.9B` | `m11 = [0,0,4,5,0,0,0,3]` (`12` vs `54.93`); `m12 = [2,4,3,3,8,10,9,8]` (`47` vs `54.93`) | `{11,12}` vs `{9,10,13..15}` $p = 8.71 \times 10^{-6}$; `{13..15}` $p_{\le} = 1.13 \times 10^{-9}$ | Out-of-sample 2nd Beatty harmonic antiphase reversal confirms `~11.11 s` phase-locked sweep grid. |
| **`P5_STOCK_DISSOC`** (`256` stock + LE) | `422.9B` | Stock Arm P (`BE_5LANES`): `m11 = 48` vs `48.83` (`p11 = 56`) | `ratio = 0.983`, $p = 1.000$ | Clean negative control: non-Patoshi `D = 1` miners show zero `(-1, -11 s)` depletion. |
| **`P6_PARENT_XFER`** (`240` blocks) | `786.4B` | Early `imm_m11 = 2` vs `gp_m11 = 24` (`12.0×`); Late `imm_m11 = 9` vs `gp_m11 = 27` (`3.0×`, `E = 22.89`) | Early $p_{\le} = 3.28 \times 10^{-8}$; Late $p_{\le} = 8.65 \times 10^{-4}$ | Patoshi immediately switched its template onto newly arrived peer blocks. |
| **`P6_REAL_WINNERS`** (`1,024` winners) | `838.9B` | `1,024/1,024` own nonces + `99` extra (`100.76` cond. null); same-lane `rem < win` `17 vs 1`; cross-lane `lane < win` `65 vs 16` (`rem` `38 vs 43`) | `n_be > win` (`17` vs `97.26`) $p_{\le} = 1.22 \times 10^{-23}$; same-lane $p = 1.45 \times 10^{-4}$ | Confirms descending within-lane scan ([Lerner 2020/2026](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/)) + **master priority `5 > 4 > 3 > 2 > 0`**. |

---

## 5. Repository Organization & Quick Start

### Quick Start — 3-Second Zero-Dependency Verification
Requires only **Python 3.9+** (standard library only, offline, zero downloads):
```sh
python3 scripts/verify_all.py
```

### Full Raw-Chain Reproduction (Downloads Pinned Archival Inputs with SHA-256 Verification)
```sh
# 1. Fetch & SHA-256-verify pinned archival headers, blk00000.dat sample, and Grogan ebdaaf8 CSVs:
python3 scripts/acquire_data.py --download

# 2. Run full raw-chain verification across GPU results, May 2010 SelectCoins, and ledger reconciliation:
python3 scripts/verify_all.py --with-data

# 3. Re-run individual standalone pure-stdlib analysis suites:
python3 -B extensions/timer_statistical_proofs/run_timer_proofs.py
python3 -B extensions/grogan_clock_audit/audit_grogan_clock.py
python3 -B extensions/lane_transitions_and_december/audit_lanes_and_december.py
```

### Directory Map

| Path | Contents |
| :--- | :--- |
| [`scripts/verify_all.py`](scripts/verify_all.py) | Instant zero-download SHA-256d witness & manifest verifier (`2,169` 80-byte Difficulty-1 block headers, `5,647` GPU tasks, `16/16` canaries, `six_headers.py`, `11/11` `SelectCoins` unit tests). |
| [`scripts/acquire_data.py`](scripts/acquire_data.py) | Pinned SHA-256 downloader for historical Bitcoin headers/blocks and `jconorgrogan/satoshi-bitcoin-ledger` (`ebdaaf8`). |
| [`docs/NOVELTY_AND_PRIOR_ART.md`](docs/NOVELTY_AND_PRIOR_ART.md) | 5-agent prior-art audit & claim-by-claim citation matrix through December 30, 2026. |
| [`docs/CONSOLIDATED_TECHNICAL_REPORT.md`](docs/CONSOLIDATED_TECHNICAL_REPORT.md) | Detailed technical synthesis of all extensions and statistical proofs. |
| [`docs/BASELINE_STUDY_DEC16.md`](docs/BASELINE_STUDY_DEC16.md) | Original December 15–16, 2026 baseline `11.1 s` clock & `0.88T`-hash CPU replay write-up. |
| [`extensions/colab_sha256d_suite/`](extensions/colab_sha256d_suite/REPORT.md) | Dual C++17/CUDA `sha256d_batch.cu` kernel, frozen `5,647`-task plan, `results.jsonl`, `1,692` verified witnesses (`gpu_witnesses.csv`), `verify_and_analyze.py`, and [`REPORT.md`](extensions/colab_sha256d_suite/REPORT.md). |
| [`extensions/timer_statistical_proofs/`](extensions/timer_statistical_proofs/REPORT.md) | Zero-label split-block PELT (`10^139.8 : 1`), zero-Patoshi-timestamp external-peer-clock regression (`3,358` brackets), and Genesis `1..42` `R = 0` tick calibration (`11.106 s/step`). |
| [`extensions/duty_cycle_physics/`](extensions/duty_cycle_physics/README.md) & [`next_frontier_pilots/`](extensions/next_frontier_pilots/README.md) | 12-retarget passive duty-cycle scaling ($R^2 = 0.9978$), zero-parameter Poisson peer thinning ($p = 0.93$), 17-model non-timer red-team falsification, Beatty wakeup MLE, and `0..478,558` `W[3]` comb recurrence null. |
| [`extensions/version_upgrade_and_selectcoins/`](extensions/version_upgrade_and_selectcoins/REPORT.md) | 83-commit `v0.1.5..v0.3.0` audit pinpointing SVN r42 (`107d9e28`), `2,114 / 2,114` `BitcoinMiner()` tx-order verification, `#44,410` & `#51,728..51,737` `v0.2+` proof, and `22,521` DER signature audit. |
| [`extensions/may2010_coin_selection/`](extensions/may2010_coin_selection/REPORT.md) | Pinned `SelectCoins` BDB `DB_BTREE` reverse-pointer & Pass-0 `rand() % 2` proof (`audit_may2010.py`, `test_audit.py`). |
| [`extensions/grogan_clock_audit/`](extensions/grogan_clock_audit/README.md) & [`lane_transitions_and_december/`](extensions/lane_transitions_and_december/README.md) | Spend-blind `11.1 s` audit of Grogan's 22,368 ledger & 58 spends, `verify.py:714` overlap catch, `0/368` Spring 2010 survival, 46 Double-Helix `hdr79` proof, and 91-block December 2009 `RUN_0704` track. |
| [`extensions/early_miner_census/`](extensions/early_miner_census/REPORT.md) & [`roadmap_pi/`](extensions/roadmap_pi/REPORT.md) | Spend-blind `395`-session `bitcoind` census (`C_tx - extraNonce`, co-spend `OR = 128.17`), reference-clock drift / `w32time` tests, and `0..70,000` 5-species early miner taxonomy. |
| [`src/`](src/), [`results/`](results/), [`review/`](review/) | Baseline `11.1 s` timing engine, `0.88T`-hash ARM C/Python replay enumerator, frozen protocol manifests, `six_headers.py` rational proof, Double-Helix graph-coloring audit, and 10,000 BTC Pizza consolidations trace. |
