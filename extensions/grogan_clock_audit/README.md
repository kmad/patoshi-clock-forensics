# Spend-Blind 11.1-Second Clock & Two-Track Audit of `satoshi-bitcoin-ledger`

All scripts in this directory use only the Python 3.9+ standard library and treat the parent workspace and `extensions/satoshi-bitcoin-ledger/` as strictly read-only.

## Reproduce

```sh
python3 extensions/grogan_clock_audit/audit_grogan_clock.py
python3 extensions/grogan_clock_audit/reconcile_ledger_with_clock.py
```

## Summary of Findings

1. **Identity of Lopp and BenSig inventories**: `data/lopp.php` (`21,953` blocks) and Conor Grogan's reconstructed Ben Sigman baseline (`21,953` blocks) are **100% identical** height-for-height (`exact_match = true`). By contrast, `data/gpoet.csv` (`20,165` attributed rows, `48` spent by Dec 2026) is an older, distinct dataset differing by `2,435` blocks from Grogan's `22,368`-block main set.
2. **17-Year (December 2026) Spend Survival of Spring 2010 Reconstructions (`49,974..54,316`)**:
   - The local `patoshi` study (`review/late_368.csv`) originally could only test dormancy through block `59,571` (June 2010). Evaluated against Grogan's 17-year December 19, 2026 55,000-block spend atlas (`evidence.atlas`), **0 of 368 (`0.00%`)** timing-assisted candidates moved in 17 years, compared with **242 of 285 (`84.91%`)** other blocks in the exact same two active lanes `{0, 2}` over `50,000..54,316`.
   - Adding the 11.1-second timing rule dropped four time-blind candidates (`50908, 51323, 52688, 53734`), **two of which (`52688, 53734`, `50%`) were spent** (`p = 8.69e-5` Fisher exact vs `0/368` kept).
   - Comparing `Patoshi_368` with `Grogan_350` (`348` shared): the **20 blocks in `Patoshi_368 \ Grogan_350` (`1,000 BTC`) had `0 / 20` spent in 17 years** (16 were demoted by Grogan to `BORDERLINE` due to low `hdr79`), whereas **1 of the 2 blocks in `Grogan_350 \ Patoshi_368` (`#53,003`) was spent 8 days later alongside 16 outside-lane rewards** (a confirmed false positive automatically rejected by `Patoshi_368`).
3. **Resolving Grogan's 46 Double-Helix Exclusions (`1,400..1,916`, `2,300 BTC`)**:
   - Grogan's single-track classifier (`Run 13`) accepted `412` of the `458` Lopp/BenSig blocks in `1,400..1,916` and rejected **46 unspent blocks as `EXTERNAL_COLLISION`**, accounting for **39** of his `52` unanimous unspent exclusions (`40` including `#1,921`).
   - Under the two-track 11.1-second DP (`src/helix.py`), **46 / 46 (`100%`)** fit the two rising tracks (`45 / 46` on forced links common to all `2^30` optimal covers; `42 / 46` on timestamp-blind bipartite forced links; `45 / 46` with zero `[299, 1501] s` window misses).
   - **Independent `hdr79` byte-distribution test (zero counter or timing assumptions)**: All 46 rejected blocks have `hdr79 < 64` only because Grogan assigned automatic score `1.0` to `hdr79 >= 64`. Across quartiles `[0..15], [16..31], [32..47], [48..63]`, genuine January 2009 external miners (`lane not in {0,2,3,4,5}`, `h in 1..2532`, `n = 369`) concentrate sharply near zero at **`[336, 30, 2, 1]`** (mean `5.85`), whereas Grogan's 46 rejected Double-Helix blocks distribute uniformly at **`[12, 9, 14, 11]`** (mean `32.04`, matching flanking single-track Patoshi non-anchors `[64, 43, 68, 50]`, mean `31.06`, `p = 0.661`). Mann-Whitney U against external miners gives **`z = 8.68, p = 1.92e-18`**, and the quartile Bayes factor favors Patoshi over External Collision by **`2.0 x 10^39 : 1`** (`log10 BF = 39.31`).
4. **Spend-Blind 11.1-Second Clock Audit of Grogan's 22,368 Main Set & 34 Main-Set Spends**:
   - Within Grogan's main set, **6 / 6 (`100%`) Grade A** documented 2009 Satoshi spends and **13 / 14 (`92.9%`) Grade B** plausible 2010 Satoshi spends pass the in-run 11.1-second clock window (`0` floor violations). Notably, `#18,522` (Grogan's weakest Grade B block, `hdr79 = 40`) is **required** to keep Run 55 within Era 2's 2,700 s ceiling (`R_L = 2291.4 s, R_R = 2432.2 s`; removing `#18,522` yields `R_bypass = 4723.6 s > 2705 s`).
   - By contrast, **8 / 13 (`61.5%`) Grade C** external co-spent false positives inside Grogan's main set fail the in-run 11.1s clock/monotonicity check (`Fisher p = 0.000686`), and **2 more (`#25,163` and `#53,003`)** are one-sided run-edge additions failing the clock ceiling against the neighboring HIGH anchor (**10 / 13 = `76.9%` caught blindly**).
   - We also identified a code-vs-comment bug in `satoshi-bitcoin-ledger/verify.py:714` (`LEAD_EDGE` comment says `"strictly after previous run end"`, but code omitted `h > prev_run.h_end`), allowing Run 78 (`25593..25616`) to overlap Run 77 (`25539..25602`) and admit `#25,593` (a spent Grade C false positive).
   - Across all `20,395` post-2000 pre-50000 main-set blocks, a spend-blind floor/monotonicity DP flags `12` blocks (`6` of which are merged anchor mini-restarts with `hdr79 >= 80`, and `6` of which are interior collisions — yielding `6 / 12 = 50.0%` confirmed Grade C spends vs `22 / 20,383 = 0.11%` baseline, `Fisher p = 3.47e-15`).
5. **Reconciled Unspent Balance Sensitivity**:
   - Restoring the `45` strict two-track Double-Helix blocks (`+2,250 BTC`), reconciling Spring 2010 to `Patoshi_368` (`+20` unspent, `-1` unspent `#51,323`, `-1` spent `#53,003` = net `+950 BTC`), and removing spend-blind floor/monotonicity defects yields **`1,119,652.49 BTC`** across `22,393` unspent blocks (or **`1,119,952.49 BTC`** across `22,399` unspent blocks if the 6 anchor mini-restarts are split into runs rather than dropped), while cutting Grade C false-positive spends in the main set from `13` down to `6`. Pattern reconciliation estimates historical mining behavior, not legal ownership or current key control.
