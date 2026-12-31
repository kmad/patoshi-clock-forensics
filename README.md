# The Eleven-Second Clock in Bitcoin's First Year

Note: this has been 'rushed' out due to the postings yesterday ([Dec 29](https://github.com/jconorgrogan/satoshi-bitcoin-ledger)) and today ([Dec 30](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/)) regarding the same topic; while much of the below has been validated, I haven't had time to 'deslop' the explanations. Please, point your agent to the repo to confirm!

-------

## Plain-English Overview

### The Two Counters Inside Every Early Bitcoin Block
When an early Bitcoin miner searched for a block, it repeatedly ran SHA-256 over an 80-byte block header while turning two counters — like the seconds hand and minutes hand on a watch:

1. **`nonce` (the fast counter):** A 32-bit number (`0` to `4.29 billion`) in the block header. Standard Bitcoin `v0.1` just counted `0, 1, 2, 3...` upward.
2. **`extraNonce` (the slow counter):** Whenever the fast counter ran out (or the clock ticked), the miner added `+1` to a counter inside the block's payout ("coinbase") transaction. That changed the Merkle root and gave the miner a fresh batch of 4.29 billion tries.

Back in 2013–2020, [Sergio Demian Lerner](https://bitslog.com/2020/08/22/the-patoshi-mining-machine/) and Kim Nilsson showed that Bitcoin's dominant early miner ("Patoshi") didn't scan nonces from `0` upward like standard `bitcoind`. When you read the 4 nonce bytes backwards (big-endian), Patoshi only searched **five narrow slices ("lanes")** — Lanes `0, 2, 3, 4, 5` out of 27, skipping Lane `1` — each containing exactly `163,840,000` hashes.

Here is what our experiments add to that picture, and how they compare directly to the brand-new December 29–30, 2026 work from [Sergio Demian Lerner](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/), [Conor Grogan](https://github.com/jconorgrogan/satoshi-bitcoin-ledger), and [Alex Thorn](https://github.com/intangiblecoins/satoshi-blocks).

---

### 1. The Hidden `11.11-Second` Stopwatch — and What It Changes About Lerner's PlayStation 3 Hypothesis

For years, people knew Patoshi paused for roughly 5 minutes after finding a block, yet the raw timestamps between its blocks still looked noisy and stretched out.

**Every click of Patoshi's `extraNonce` took `11.11 seconds`.**  
Once you subtract `11.11 seconds × (number of extraNonce clicks)` from the time gap between two Patoshi blocks, the noise disappears. What is left is a flat, uniform random wait ("post-win sleep") starting sharply at **5 minutes (`300 s`)** and cutting off at a hard ceiling (`25`, `45`, `120`, or `85` minutes depending on the month). Even if you throw away every existing Patoshi block list, fit the model only on even-numbered 500-block chunks, and test it strictly on untouched odd-numbered chunks, the `11.11 s` timer beats "no timer" by **`10^140` to `1`** ([`extensions/timer_statistical_proofs/`](extensions/timer_statistical_proofs/REPORT.md)).

![Time between Patoshi blocks rises 11.1 seconds for every extraNonce tick, with an empty zone below the sloped floor](assets/figures/clock_slope.png)

<p align="center">
  <img src="assets/figures/timing_era1.svg" width="48%" alt="Subtracting 11.1s per extraNonce step in Era 1" />
  <img src="assets/figures/timing_eras.svg" width="48%" alt="Four-era post-win sleep ceilings" />
</p>

**How we know `11.11 seconds` was real wall-clock time (not fake timestamps):**
* **Other miners' watches:** Looking *only* at blocks mined by independent outsiders right before and right after a Patoshi streak (`3,358` brackets, using zero Patoshi timestamps), the outsiders' own clocks stretch by **`10.4 to 11.6 seconds`** for every click of Patoshi's `extraNonce`.
* **A day-one sleep bug on Jan 9–10, 2009:** In 2020, Bitslog commenter `TechMiX` and Lerner noticed that Bitcoin's first ~40 blocks didn't always pause 5 minutes on the first block of a session. Checking heights `1..42`, **`5 out of 5` session starts** skipped the 5-minute nap on their first win (`1, 2, 4, 7, 11` clicks taking `12, 23, 46, 79, 123` seconds). Dividing those raw seconds by the clicks measures the bare hardware sweep directly: **`11.106 ± 0.048 seconds per click`** ($R^2 = 0.99994$).
* **The "missing lottery tickets" GPU test (`4.79 trillion` SHA-256d hashes):** Every 5-lane sweep (`819.2 million` hashes) has about a `19%` chance of holding a valid Difficulty-1 block solution by luck. Where Lerner's [2020](https://bitslog.com/2020/08/22/the-patoshi-mining-machine/) and [Dec 30, 2026](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/) studies re-mined the *winning* headers that Patoshi published, we rolled each block back to its **previous failed attempt** — `extraNonce - 1` and `timestamp - 11 seconds` — and hashed all `819.2 million` nonces ([`extensions/colab_sha256d_suite/`](extensions/colab_sha256d_suite/REPORT.md)).
  * Those reconstructed `(-1 click, -11 seconds)` headers are missing `60% to 100%` of the winning hashes a random header should contain (if a winning hash had been sitting there, Patoshi would have won the block 11 seconds earlier).
  * Rebuilding the same blocks at `+11 seconds`, on `dE = 1` fresh post-sleep blocks (`28 vs. 29`), or on `256` ordinary miners' blocks (`48 vs. 48.8 expected`) shows **zero** missing solutions.
  * Better still, because `11.11 seconds` has a `~0.11 s` fractional tail, whole-second rounding makes the empty spot jump back and forth between **`-11 s` and `-12 s`** on longer runs (`5..16` clicks) in the exact beat pattern ("Beatty harmonic") of an `11.11 s` clock (`p = 5.1 × 10^-6` out-of-sample on jumps `9..16`).

<p align="center">
  <img src="assets/figures/replay.svg" width="48%" alt="Counterfactual earlier-header SHA-256d depletion" />
  <img src="assets/figures/restarts.svg" width="48%" alt="Lane 0 e <= 256 rollover shutoff" />
</p>

**How this compares to Lerner's December 30, 2026 PlayStation 3 post:**  
In [*"Satoshi's miner, the PS3, and a 17-year-old memory leak"*](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/) (published Dec 30, 2026), Lerner confirmed that Patoshi ran `5 → 4 → 2` parallel workers scanning each lane top-down, found a neat new restart rule (`extraNonce × threads ≈ 13,085` work units), and noticed that `5` active slices out of `6` matches the `6` Linux-usable SPE vector cores on a PlayStation 3. Comparing Patoshi's average block output (**`6–7 MH/s`**) to a tuned 2011 PS3 miner (`cellminer`, **`21.5 MH/s`** across all 6 SPEs = **`3.58 MH/s` per SPE**), Lerner concluded *"one PS3 could have done all of his mining using less than a third of its power."*

The `11.11-second` clock breaks that single-PS3 speed comparison:
1. **`6–7 MH/s` was sleep-diluted output, not hardware speed.** Because Patoshi slept for `5 to 85 minutes` after every win, it spent **`70% to 94%` of 2009 asleep**. While awake, sweeping `163,840,000` hashes per lane in `11.11 seconds` required **`14.75 MH/s` per worker** — **`73.75 MH/s` across 5 workers** (`29.50 MH/s` across 2 workers). That is **`4.1×` faster per worker than a PS3 SPE** and **`3.4×` faster than an entire 6-SPE PlayStation 3** running hand-tuned 2011 SIMD code.
2. **2010 Difficulty scaling proves the burst speed was real ([`extensions/duty_cycle_physics/`](extensions/duty_cycle_physics/README.md)).** When Patoshi stepped down from 5 workers to 4 to 2, each `extraNonce` click *still* took `11.11 seconds` (confirming separate `14.75 MH/s` parallel workers, picked by the controller in priority order **Lane `5 > 4 > 3 > 2 > 0`**). In late 2009 (`Difficulty = 1`), 2 workers hashed for ~2.5 minutes to find a block and then slept ~45 minutes — awake only **`5.7%`** of the time (`1.53 MH/s` effective output). As Difficulty climbed `11.5×` across 12 retargets in Spring 2010 (`D = 1.00 → 11.46`), those same 2 workers had to hash `11.5×` longer per block while still sleeping ~45 minutes. Their awake time rose automatically from **`5.7%` to `39.0%`**, pushing effective 2-worker output to **`10.97 MH/s`** ($R^2 = 0.9978$) with zero hardware changes.
3. **A clue to Lerner's `{2, 3}` open question:** Lerner noted one anomaly in his `13,085`-unit rule: when only Lanes `2` and `3` were mining (`blocks 21,812–23,505`), restarts happened after `~6,035` visible work units (`~3,018` rounds × 2). Our GPU scan across that exact window (`P2_S0_XOVER`) shows **Lane `0` was actually still hashing during rounds `1..256`** (`1` hit vs. `6.8` expected) and **abruptly stopped hashing at `extraNonce = 257`** (`7` hits vs. `7.6` expected, while `{2, 3}` dropped to `0 / 15.3`) — a 1-byte (`uint8_t`) counter rollover bug. If 4 workers from the preceding `{0, 2, 3, 4}` setup were still allocated work units in the controller while two failed or were masked above `256`, `3,018 rounds × 4 = 12,072` lands right back near the `~13,000` budget.

---

### 2. The Software Upgrade (`v0.1` → `v0.2`) and Live Mempool — Not a Frozen 2009 Rig

Because Patoshi ran custom mining code (for instance, Lerner notes it didn't bump `extraNonce` every time a rival block arrived, unlike stock `v0.1`, and Sony removed PS3 Linux support in Firmware 3.21 on April 1, 2010), it is tempting to picture Patoshi as a frozen January 2009 binary left running in a closet.

Two tests show Patoshi's miner was tied to a **live, actively maintained Bitcoin node** that merged Satoshi's December 2009 **`v0.2`** release and kept mining into May 2010:

1. **Live mempool transactions `11 seconds` before winning (`P1_MULTITX`):**  
   In 2020, Lerner tentatively assumed Patoshi kept its transaction list fixed until a new block arrived on the network. We tested `96` Patoshi blocks that included ordinary user transactions by running the `(-1 click, -11 seconds)` GPU check two ways: **with** the user transactions in the Merkle tree, and **without** them (coinbase-only).
   * **With user transactions:** `8` hits vs. `18.3` expected ($p = 0.0059$ — heavily depleted).
   * **Without user transactions:** `17` hits vs. `18.3` expected ($p = 0.91$ — completely untouched).  
   And when a rival miner found a block (`P6_PARENT_XFER`, `240` blocks), Patoshi's `(-1, -11s)` depletion sits strictly on the **new peer parent** (`2` vs. `24` on the Patoshi grandparent, $p = 3.3 \times 10^{-8}$). Patoshi was pulling live user transactions and switching parents immediately.

2. **Catching the exact Bitcoin `v0.2` commit on-chain ([`extensions/version_upgrade_and_selectcoins/`](extensions/version_upgrade_and_selectcoins/REPORT.md)):**  
   Checking every non-empty block in `0..59,571` (`2,114` blocks, `6,226` transactions) against all 83 Git commits from `v0.1.5` to `v0.3.0`:
   * **`2,114 / 2,114` blocks (`100%`)** assemble transactions in the exact numeric-`uint256` multi-pass order of stock `BitcoinMiner()`.
   * In **`v0.1.0–v0.1.5`**, `GetMinFee()` refused to include a zero-fee transaction if it was **`≥ 10,000 bytes`** or once a block had **`100` transactions**.
   * On **December 6, 2009** ([SVN r42, commit `107d9e28`](https://github.com/bitcoin/bitcoin/commit/107d9e288df8207e83f4273a8dcd631412f89889), released in `v0.2.0` on Dec 14, 2009 — 76 minutes before `#29,664`, the first block on Bitcoin to use it), Satoshi replaced that check with `tx.GetMinFee(nBlockSize)`: free transactions `< 60 KB` were now allowed up to `80 KB` blocks, and free transactions `< 3 KB` were allowed from `80 KB` up to `200 KB` blocks.
   * Four timing-verified, 17-year-unspent Patoshi blocks in March and April 2010 — **`#44,410`** (March 8, 2010, containing an **`18.7 KB` zero-fee transaction**) and Spring 2010 runmates **`#51,728, #51,730, #51,737`** (April 18, 2010, packing **`378`, `113`, and `201` zero-fee transactions**, with `#51,728` reaching **`97,776 bytes`** via the `< 3 KB` second branch) — **could not have been built by `v0.1`**. Whoever operated Patoshi merged post-r42 (`v0.2+`) transaction-selection rules into their custom miner before March 8, 2010.

---

### 3. Why the May 2010 `"0xff"` Spends All Started With `ff`

In his December 29, 2026 ledger, [Conor Grogan](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/blob/main/docs/SPEND_AUDIT.md) highlighted a striking detail about two May 17, 2010 spends (`500 BTC` and `100 BTC`, whose 12 Patoshi inputs were first listed in [Gudmundsson's 2022 thesis](https://skemman.is/bitstream/1946/42021/1/Blockchain%20network%20analysis%20-%20Steindor%20Gudmundsson.pdf)): all 12 funding transaction IDs end in `ff` (meaning their raw wire bytes *begin* with `0xff`, ranking in the top 18 out of 22,368).

Reading Bitcoin `v0.1.5–v0.3.0`'s C++ wallet code ([`extensions/may2010_coin_selection/`](extensions/may2010_coin_selection/REPORT.md)) explains the whole quirk mechanically — no manual coin-picking and no separate wallet needed:
* **Sending `50 BTC` or less (1 coinbase):** Bitcoin scanned `mapWallet`, which sorts transaction IDs as 256-bit little-endian numbers. That is why early single-block sends (`S01, S06, S08, S09, S13`) consistently grabbed the `#1` numerically smallest txid.
* **Sending more than `50 BTC` (`SelectCoins`):** Bitcoin copied eligible coins into `vector<pair<int64, CWalletTx*>> vValue` and reverse-sorted it (`rbegin → rend`). Because every coinbase was tied at `50 BTC`, C++ broke ties using the **RAM memory pointer `CWalletTx*` in reverse**.
* **What happens right after opening `wallet.dat`:** When Bitcoin booted up, `CWalletDB::LoadWallet` read transactions out of Berkeley DB (`DB_BTREE`), which stores keys in alphabetical raw wire-byte order (`00...` up to `ff...`). The `ff...` transactions were loaded last, received the highest RAM heap pointers, and landed right at the front of `vValue`. Pass 0 of `SelectCoins` then flipped a `50/50` `rand() % 2` coin on each one (explaining why the `500 BTC` send stopped at rank 18 and skipped `#877` and `#15,625`, which the `100 BTC` send swept up an hour later at $p = 0.25$), and wrote the chosen inputs into `vin` via `set<CWalletTx*>` in **ascending wire-byte order**. Across all multi-coinbase spends in early Bitcoin, `34.1%` (`188 / 552`) show this exact "freshly loaded Berkeley DB wallet" signature.

---

### 4. What Changes in the Coin Count (`+2,900` to `+3,250 BTC` Net Unspent vs. Grogan)

Comparing our `11.11 s` clock and GPU SHA-256d tests against Conor Grogan's [`satoshi-bitcoin-ledger`](https://github.com/jconorgrogan/satoshi-bitcoin-ledger) (`22,368` blocks mined / `22,334` unspent = **`1,116,702.49 BTC`**):

* **Documented 2009 Satoshi sends (`6` blocks = `300 BTC`, e.g. Hal Finney):** **No change (`6 / 6` pass the `11.11 s` clock cleanly).** `13 of 14` plausible 2010 sends (`700 BTC`) also pass in-run — and the clock *strengthens* Grogan's lowest-confidence July 2010 send (`#18,522`), which turns out to be a required timing bridge inside Run 55 ($R_{\text{bypass}} = 4,723.6\text{ s} > 2,700\text{ s}$).
* **Blindly catching imposter ("collision") blocks:** Because 5 out of 27 lanes is `18.5%` of the nonce space, ordinary miners landed in Patoshi's lanes by pure chance nearly 1 time in 5. By tracking `C_tx_before(h) - extraNonce(h)` (which stays constant inside a running stock `bitcoind` process), we reconstructed **`395` independent non-Patoshi mining sessions** across `0..59,571` — validated at **`128×` odds ratio ($z = 306.7$)** against coins later spent together ([`extensions/early_miner_census/`](extensions/early_miner_census/REPORT.md)).
  * One of those tracks (`RUN_0704`, 91 blocks, `86 / 86` spent outside `30,241..30,259`) crossed straight through Patoshi's `extraNonce` line on December 17–18, 2009 — explaining all four December 2026 spends (`#30,150, #30,169, #30,178, #30,250`) from 2009 header/tx-count data alone and flagging a `100 BTC` crossing ambiguity at unspent `#30,247, #30,256` (as well as `#30,241, #30,259`).
  * Without using spend status, the reconciliation script **removes `7 of 13` already-spent Grade C blocks** from Grogan's main list, including `#53,003` (the *only* spent block among Grogan's 350 Spring 2010 additions). Three more (`#25,163`, `#25,593`, `#48,438`) look doubtful in follow-up checks, but the script does not remove them.
* **Restoring missed Patoshi blocks (`1,119,602 – 1,119,952 BTC` unspent):**
  1. *January 23–26, 2009 Double Helix (`+45` to `+46` unspent blocks = `+2,250` to `+2,300 BTC`):* Two Patoshi instances ran side-by-side for three days (`1,400..1,916`), causing Grogan's single-track filter to drop `46` unspent blocks. ([Alex Thorn's Issue #1](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/issues/1) independently flagged `44` of these via rising counters on Dec 30, 2026.) Both `hdr79` uniformity (`Bayes factor 2.0 × 10^39 : 1` over stock miners) and our `46`-block GPU `(-1, -11s)` SHA-256d test (`2` hits vs. `8.77` expected, $p = 0.0075$) confirm they are genuine Patoshi blocks.
  2. *Spring 2010 timed runs (`+20` unspent blocks = `+1,000 BTC`, `-1` unspent `#51,323`, `-1` spent `#53,003`):* Our `11.11 s`-timed Spring 2010 set (`Patoshi_368`, `50,878..54,316`) has **`0 / 368` (`0.00%`) coins spent across 17 years**, compared with `242 / 285` (`84.91%`) spent among other blocks in the exact same two lanes `{0, 2}`.
  3. *Net unspent total:* **`1,119,602.49 – 1,119,952.49 BTC` (`22,392 – 22,399` unspent blocks, `+2,900` to `+3,250 BTC` over Grogan)** — with an upper envelope near `~1,121,200 BTC` because ~25–35 low-score interior blocks excluded by Grogan (`Lcoll` in `P3_DISPUTED_ARB`) also show significant GPU survivorship depletion (`m11 = 4` vs. `p11 = 13`, $p = 0.035$).

---

## Prior Art, Citations & Credit

Full 5-agent literature audit with verbatim quotes and timestamps: [`docs/NOVELTY_AND_PRIOR_ART.md`](docs/NOVELTY_AND_PRIOR_ART.md).

| Topic | Prior Public Work (Credited) | What Is New Here |
| :--- | :--- | :--- |
| **Nonce lanes `{0,2,3,4,5}`, top-down inner scan, `5→4→2` workers & `13,085` restart rule** | **Sergio Demian Lerner** ([2013](https://bitslog.com/2013/04/17/the-well-deserved-fortune-of-satoshi-nakamoto/), [2019](https://bitslog.com/2019/04/16/the-return-of-the-deniers-and-the-revenge-of-patoshi/), [June 2020](https://bitslog.com/2020/06/22/a-new-mystery-in-patoshi-timestamps/), [Aug 2020](https://bitslog.com/2020/08/22/the-patoshi-mining-machine/), [Dec 30, 2026](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/)) & **Kim Nilsson** (2020) established the `163.84M`-nonce lanes, ~5-min floor / 25-min early cap, Double Helix, top-down inner-lane scanning (`380/399` on winning headers), `5→4→2` worker table, and `~13,085`-work-unit restart budget. | **`11.11 s/step` clock subtraction** ($R = \Delta t - 11.11\,\Delta E$), four `[300, U]` uniform windows, **`14.75 MH/s/worker` (`73.75 MH/s`) active burst speed** (showing one `21.5 MH/s` PS3 is `3.4×` too slow), **master lane priority `5 > 4 > 3 > 2 > 0`**, six-header rational counterexample to fixed-offset 2-lane races, and zero-parameter geometric step scaling. |
| **Counterfactual `(e - 1, t - 11s)` SHA-256d depletion & Beatty harmonics** | *None.* Earlier re-mining only searched *actual winning* `(0, 0)` headers. | **`4.79T`-hash counterfactual replay** on failed `(-1, -11s)` sweeps vs. `(+11s)`, 2-lane `{0,2}` vs. `{1,3}`, `WITH` vs. `WITHOUT` `vtx[1..]` live mempool test, `e = 256` `S0` shutoff crossover, 1st & 2nd Beatty `-11s/-12s` harmonics (`jumps 5..16`), immediate peer-parent switch, `256`-block stock negative control, and `250`-block disputed arbitration. |
| **Genesis `1..42` skipped first-win sleep** | **`TechMiX` & Lerner** ([June 24–25, 2020 comment](https://bitslog.com/2020/06/22/a-new-mystery-in-patoshi-timestamps/)) noted 4 early pairs in `1..40` lacked the `300 s` floor. | Exact `5 / 5` session-start identification in `1..42` ($p = 1.62 \times 10^{-4}$) and **`R = 0` tick calibration `dt / dE = 11.1061 ± 0.0481 s/step` ($R^2 = 0.999944$)**. |
| **Poisson peer thinning & 12-retarget passive duty-cycle scaling** | **OrganOfCorti** ([2014](https://organofcorti.blogspot.com/2014/08/167-satoshis-hashrate.html)), **Jameson Lopp** ([2022](https://blog.lopp.net/was-satoshi-a-greedy-miner/)), and **Szpili** ([`patoshi-forensics`](https://github.com/Szpili/patoshi-forensics)) measured effective block-share trends. | **Zero-parameter inhomogeneous Poisson peer thinning** ($\chi^2 = 18.6, p = 0.93$) and **fixed `29.52 MH/s` passive duty-cycle scaling (`5.7% → 39.0%`, $R^2 = 0.9978$)** across 12 retargets (`D = 1.00 → 11.46`). |
| **`v0.1.x → v0.2.x` SVN r42 `GetMinFee` upgrade proof** | *None.* ([Gudmundsson 2022](https://skemman.is/bitstream/1946/42021/1/Blockchain%20network%20analysis%20-%20Steindor%20Gudmundsson.pdf) listed `#51,728..51,737` in a block table without inspecting tx sizes or fee rules.) | Pinpointing **SVN r42 (`107d9e28`)**, verifying `2,114 / 2,114` blocks match stock `BitcoinMiner()`, and proving Patoshi blocks `#44,410` & `#51,728, #51,730, #51,737` required `v0.2+` byte-threshold `GetMinFee(nBlockSize)`. |
| **May 2010 `0xff` `SelectCoins` BDB `DB_BTREE` mechanism** | **Gudmundsson (2022)** listed the 12 spent inputs; **Conor Grogan ([Dec 29, 2026](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/blob/main/docs/SPEND_AUDIT.md))** discovered all 12 end in `ff` (top-18 reversed bytes); **`satoshioncha.in`** covered `≤ 50 BTC` exact-match only. | **`SelectCoins` reverse-pointer sort (`(nValue, CWalletTx*)`) after BDB `DB_BTREE` reload**, Pass-0 `rand() % 2` skips ($p = 0.25$ / `0.462`), ascending wire-byte `vin` (`set<CWalletTx*>`), and `188 / 552` (`34.1%`) early cold-wallet diagnostic. |
| **Ledger reconciliation (`0..54,316`) & early miner census** | **Lopp & Ben Sigman** (`21,953` blocks); **Whale Alert ([2020](https://whale-alert.medium.com/the-satoshi-fortune-e49cf73f9a9b))** (`#54,316` endpoint); **Wicked** ([`@w-s-bitcoin`](https://wickedsmartbitcoin.com/patoshi_pattern)); **mononaut** & **Arkham ([Dec 5–6, 2026](https://arkm.com/research/early-patoshi-bitcoin-address-moves-50-btc-likely-not-satoshi-on-chain-data))**; **Conor Grogan ([Dec 29, 2026](https://github.com/jconorgrogan/satoshi-bitcoin-ledger))** (`22,368` main / `1,116,702.49 BTC` unspent); **Alex Thorn & Eli Nagar ([Dec 30, 2026](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/issues/1))** (`44` rising-chain Double-Helix restoration & `nonce/dt` check); **OrganOfCorti (2014)** & **Blackburn et al. ([`arXiv:2206.02871`](https://arxiv.org/abs/2206.02871))**. | **Spend-blind GPU SHA-256d arbitration (`P3_DISPUTED_ARB`)** of all `250` disputed blocks, **`0 / 368` (`0.00%` spent)** timed Spring 2010 set (blindly excluding `#53,003`), spend-blind removal of `7 / 13` spent Grade C blocks (3 more doubtful in follow-up checks), **91-block `C_tx - extraNonce` `RUN_0704` track** (`30,241..30,259` crossing), and **`395`-session outside-lane `bitcoind` census (`OR = 128.17, z = 306.72`)**. |

---

## Reference Tables

### Reconciled Ledger Summary (`0..55,000`, Dec 19, 2026 Spend Census)

| Ledger / Revision | Mined Blocks | Spent (2026) | Grade (`A / B / C / D`) | Unspent Blocks | Unspent BTC (incl. `2.49` fees) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Lopp / BenSig (`0..49,973`)** | `21,953` | `35` | `6 / 12 / 17 / 0` | `21,918` | `1,095,902.49` |
| **Grogan Main (`HIGH + MED`, `0..54,316`)** | `22,368` | `34` | `6 / 14 / 13 / 1` | `22,334` | `1,116,702.49` |
| **Reconciled (`11.11 s` Clock + 2-Track DP)** | `22,419–22,420` | `27` | `6 / 14 / 6 / 1` | `22,392–22,393` | **`1,119,602.49 – 1,119,652.49`** |
| **Reconciled (+ 5 Anchor Mini-Restarts & Hand-Applied Overlap/Edge Fixes)** | `22,421–22,423` | `24` | `6 / 14 / 3 / 1` | `22,397–22,399` | **`1,119,852.49 – 1,119,952.49`** |

### CUDA NVIDIA L4 SHA-256d Suite (`5,647` Tasks = `3,908,632,714,834` Hashes)

*(Combined with `0.88T` baseline CPU replay hashes in `results/` & `review/` = `4.79T` total SHA-256d evaluations.)*

| Experiment | Hashes | Observed vs. Null / Control | Exact `p`-Value | Takeaway |
| :--- | :---: | :--- | :---: | :--- |
| **`P1_MULTITX`** (`96` blocks) | `393.2B` | `with_tx_m11 = 8` (`E = 18.31`, `p11 = 15`) vs. `without_tx_m11 = 17` (`p11 = 17`) | $p_{\le} = 0.00587$ (`without_tx` $p = 0.907$) | Ordinary user txns `vtx[1..]` were already in Patoshi's template `11 s` earlier. |
| **`P2_S0_XOVER`** (`379` blocks) | `310.5B` | `e <= 256`: `S0 = 1`, `{S2,S3} = 2` (`E = 6.83/lane`); `e >= 257`: **`S0 = 7`**, **`{S2,S3} = 0`** (`E = 7.63/lane`) | `{0,2,3}` $2.11 \times 10^{-6}$ $\to$ `{2,3}` $2.36 \times 10^{-7}$ (`S0` null $p = 0.506$) | `S0` shut off across the 1-byte `e = 256 → 257` rollover while `{S2, S3}` kept hashing. |
| **`P2_DE1_FLOOR`** (`160` blocks) | `262.1B` | `de1_m11 = 28` vs. `de1_p11 = 29` (`E = 30.52`) | $p = 1.000$ | Zero failed sweeps on `dE == 1` blocks right after `[300, U]` sleep. |
| **`P3_DISPUTED_ARB`** (`250` blocks) | `409.6B` | `m11 = 19` vs. `47.68` (`p11 = 42`): `Gplus` Era1 `0/40`, Era2/3 `{0,2,3}=1/11.9`; `Lhelix` `2/8.77`; `Lcoll` `4/9.73` (`p11=13`) | Combined $p_{\le} = 2.03 \times 10^{-6}$; `Gplus` $8.75 \times 10^{-5}$; `Lhelix` $0.00747$; `Lcoll` $0.0352$ | Both Grogan additions (`Gplus`) and Double-Helix / mini-run exclusions are genuine Patoshi blocks. |
| **`P4_BEATTY_2ND`** (`288` blocks, `j=9..16`) | `471.9B` | `m11 = [0,0,4,5,0,0,0,3]` (`12` vs. `54.93`); `m12 = [2,4,3,3,8,10,9,8]` (`47` vs. `54.93`) | `{11,12}` vs. `{9,10,13..15}` $p = 8.71 \times 10^{-6}$; `{13..15}` $p_{\le} = 1.13 \times 10^{-9}$ | Out-of-sample 2nd Beatty harmonic antiphase flip confirms `~11.11 s` sweep grid. |
| **`P5_STOCK_DISSOC`** (`256` stock + LE) | `422.9B` | Stock Arm P (`BE_5LANES`): `m11 = 48` vs. `48.83` (`p11 = 56`) | `ratio = 0.983`, $p = 1.000$ | Negative control: non-Patoshi `D = 1` miners show zero `(-1, -11 s)` depletion. |
| **`P6_PARENT_XFER`** (`240` blocks) | `786.4B` | Early `imm_m11 = 2` vs. `gp_m11 = 24` (`12.0×`); Late `imm_m11 = 9` vs. `gp_m11 = 27` (`3.0×`, `E = 22.89`) | Early $p_{\le} = 3.28 \times 10^{-8}$; Late $p_{\le} = 8.65 \times 10^{-4}$ | Patoshi switched immediately onto newly arrived peer blocks. |
| **`P6_REAL_WINNERS`** (`1,024` winners) | `838.9B` | `1,024/1,024` own nonces + `99` extra (`100.76` cond. null); same-lane `rem < win` `17 vs. 1`; cross-lane `lane < win` `65 vs. 16` (`rem` `38 vs. 43`) | `n_be > win` (`17` vs. `97.26`) $p_{\le} = 1.22 \times 10^{-23}$; same-lane $p = 1.45 \times 10^{-4}$ | Reproduces top-down inner scan ([Lerner 2020/2026](https://bitslog.com/2026/12/30/satoshis-miner-the-ps3-and-a-17-year-old-memory-leak/)) and establishes **master priority `5 > 4 > 3 > 2 > 0`**. |

---

## Reproduce & Verify

### 1. Instant Offline Check (No Downloads, Pure Python 3.9+ Stdlib)
```sh
python3 scripts/verify_all.py
```
Verifies all `32` frozen SHA-256 manifest entries, re-hashes all `2,169` Difficulty-1 80-byte block-header witnesses (`1,692` GPU + `477` CPU/clock/twin), checks `5,647 / 5,647` GPU task records and `16 / 16` ground-truth canaries, runs the exact-rational six-header counterexample (`review/six_headers.py`), and runs the `SelectCoins` unit tests.

### 2. Full Raw-Chain Reproduction
```sh
# Download & SHA-256-verify pinned archival headers, blk00000.dat sample, and Grogan ebdaaf8 CSVs:
python3 scripts/acquire_data.py --download

# Re-run end-to-end raw-chain checks:
python3 scripts/verify_all.py --with-data

# Individual pure-stdlib analysis scripts:
python3 -B extensions/timer_statistical_proofs/run_timer_proofs.py
python3 -B extensions/grogan_clock_audit/audit_grogan_clock.py
python3 -B extensions/lane_transitions_and_december/audit_lanes_and_december.py
```



Code, data, and `2,169` Difficulty-1 block-header witnesses covering the `11.11-second` clock inside the Patoshi miner, `4.79 trillion` counterfactual SHA-256d hashes, proof that Patoshi upgraded from Bitcoin `v0.1` to `v0.2`, the C++ wallet mechanics behind the May 2010 `0xff` spends, and a timing audit of Conor Grogan's [`satoshi-bitcoin-ledger`](https://github.com/jconorgrogan/satoshi-bitcoin-ledger).

*Scope note: Everything here comes from public Bitcoin blocks (`2009–2017`) and archived Bitcoin C++ source (`v0.1.0–v0.3.0`). "Patoshi" refers strictly to the software, hardware, timing, and wallet behavior visible on-chain — it does not prove legal identity, how many people ran it, or who holds any private keys today.*

```sh
# Re-hash all 2,169 SHA-256d witnesses and verify all frozen manifests in ~1 second
# (Python 3 standard library only — no downloads or external packages needed):
python3 scripts/verify_all.py
```

---

### Repository Map

| Directory / File | Description |
| :--- | :--- |
| [`scripts/verify_all.py`](scripts/verify_all.py) | Zero-download SHA-256d witness, manifest, canary, and unit-test verifier. |
| [`scripts/acquire_data.py`](scripts/acquire_data.py) | Pinned SHA-256 fetcher for historical Bitcoin headers/blocks and `jconorgrogan/satoshi-bitcoin-ledger` (`ebdaaf8`). |
| [`docs/NOVELTY_AND_PRIOR_ART.md`](docs/NOVELTY_AND_PRIOR_ART.md) | Claim-by-claim prior-art audit and literature citations through December 30, 2026. |
| [`docs/CONSOLIDATED_TECHNICAL_REPORT.md`](docs/CONSOLIDATED_TECHNICAL_REPORT.md) | Full technical summary of all statistical, C++, and GPU experiments. |
| [`docs/BASELINE_STUDY_DEC16.md`](docs/BASELINE_STUDY_DEC16.md) | Original December 15–16, 2026 baseline `11.1 s` clock and `0.88T`-hash CPU replay report. |
| [`extensions/colab_sha256d_suite/`](extensions/colab_sha256d_suite/REPORT.md) | Dual C++17/CUDA `sha256d_batch.cu` kernel, frozen `5,647`-task plan, `results.jsonl`, `1,692` witnesses (`gpu_witnesses.csv`), `verify_and_analyze.py`, and [`REPORT.md`](extensions/colab_sha256d_suite/REPORT.md). |
| [`extensions/timer_statistical_proofs/`](extensions/timer_statistical_proofs/REPORT.md) | Split-block PELT cross-validation (`10^140 : 1`), `3,358`-bracket external-peer-clock regression, and Genesis `1..42` `R = 0` tick calibration (`11.106 s/step`). |
| [`extensions/duty_cycle_physics/`](extensions/duty_cycle_physics/README.md) & [`next_frontier_pilots/`](extensions/next_frontier_pilots/README.md) | 12-retarget passive duty-cycle scaling ($R^2 = 0.9978$), zero-parameter Poisson peer thinning ($p = 0.93$), 17-model non-timer red-team tests, Beatty wakeup MLE, and `0..478,558` `W[3]` recurrence null. |
| [`extensions/version_upgrade_and_selectcoins/`](extensions/version_upgrade_and_selectcoins/REPORT.md) | 83-commit `v0.1.5..v0.3.0` audit pinpointing SVN r42 (`107d9e28`), `2,114 / 2,114` `BitcoinMiner()` ordering check, `#44,410` & `#51,728..51,737` `v0.2+` proof, and `22,521` DER signature audit. |
| [`extensions/may2010_coin_selection/`](extensions/may2010_coin_selection/REPORT.md) | Pinned `SelectCoins` BDB `DB_BTREE` reverse-pointer & Pass-0 `rand() % 2` proof (`audit_may2010.py`, `test_audit.py`). |
| [`extensions/grogan_clock_audit/`](extensions/grogan_clock_audit/README.md) & [`lane_transitions_and_december/`](extensions/lane_transitions_and_december/README.md) | Spend-blind `11.1 s` audit of Grogan's 22,368 ledger & 58 spends, `verify.py:714` overlap fix, `0/368` Spring 2010 survival, 46 Double-Helix `hdr79` proof, and 91-block December 2009 `RUN_0704` track. |
| [`extensions/early_miner_census/`](extensions/early_miner_census/REPORT.md) & [`roadmap_pi/`](extensions/roadmap_pi/REPORT.md) | Spend-blind `395`-session `bitcoind` census (`C_tx - extraNonce`, co-spend `OR = 128.17`), reference-clock drift / `w32time` tests, and `0..70,000` 5-species early miner taxonomy. |
| [`src/`](src/), [`results/`](results/), [`review/`](review/) | Baseline `11.1 s` timing scripts, `0.88T`-hash ARM C/Python replay enumerator, frozen protocol manifests, `six_headers.py`, Double-Helix graph coloring, and 10,000 BTC Pizza consolidations trace. |
