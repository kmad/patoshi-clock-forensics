# Era-3 Lane-Retirement Audit & December 2009 Falsification / External-Track Reconstruction

Zero external dependencies (Python 3.9+ standard library only). Strictly read-only on all parent workspace and `satoshi-bitcoin-ledger` files.

## Reproduce

```sh
python3 extensions/lane_transitions_and_december/audit_lanes_and_december.py
```

## Summary of Findings

1. **Staggered Lane Retirements vs. Clock-Ceiling Transitions (`21,309..26,918`)**:
   - Using a **100% label-free** `hdr79 >= 64` filter against 20 full-width control lanes (`{1, 6..24}`), we resolve a discrepancy between `patoshi` (`review/ledger.py`, which assumed 2 active lanes after counter 255 in `21,467..24,228` and omitted `24,229..26,918`) and Grogan's `epoch_info`:
     - In **both** `21,309..24,228` (ceiling `2,700 s`) and `24,229..25,023` (where the clock ceiling jumps to `7,200 s`), the `S0 <= 255` restart fingerprint holds identically: for `extraNonce <= 255`, **three lanes `{S0, S2, S3}`** are active (`equivalent_lanes = 3.06` and `3.46`); for `extraNonce > 255`, **`S0` drops to zero (`0` high-byte blocks across `2,239` chain blocks!)** and the two active lanes are **`{S2, S3}`** (`equivalent_lanes = 2.05` and `2.24`), *not* `{S0, S2}`.
     - In `25,024..25,735` (ceiling `7,200 s`), `S0` begins reappearing above `255` (`4` high-byte blocks vs `0.15` background/lane, `p = 1.6e-4`) alongside `{S2, S3}`.
     - At **`25,736`**, **`S3` shuts off abruptly** (`S3_hi79` drops from `73` in `25,024..25,735` to `2` in `25,736..26,918`, matching the `2.35`/lane background, `p = 0.684`) and **`{S0, S2}`** become the sole two active lanes across all counter values — **1,183 blocks before** the clock ceiling drops from `7,200 s` to `5,100 s` at `26,919`.
     - Conclusion: Lane configuration (`S5`, `S4`, `S0<=255`, `S3` shutdowns) and the `[300, U]` timer ceiling (`1500 -> 2700 -> 7200 -> 5100 s`) changed at distinct block heights, showing they were independent operational parameters.
2. **Positive Spend-Blind Reconstruction of the External Stock-Miner Track (`RUN_0704`) Behind the December 5–7, 2026 Polymarket Spends**:
   - Using only the stock Bitcoin v0.1 cumulative-transaction invariant `C_tx(h) - extraNonce(h) in [30268..30271]` (`h - extraNonce(h) in [30052..30058]`) across `29,950..30,500`, we reconstruct a **91-block single stock-miner counter track** (`extraNonce` advancing from `5` at `#30,061` to `439` at `#30,491`) across all 27 lanes (`66` outside Patoshi's 5 lanes, `25` inside vs `17.4` expected under uniform hashing, `p = 0.046`; mean `hdr79 = 11.85`).
   - Joining the 2026 spend census afterward reveals that **`86 of 91` (`94.5%`)** blocks on this track were spent — including **100% (`86 / 86`)** outside the narrow crossing window `30,241..30,259`, and **all four** disputed December 5–7, 2026 transfers (`#30,150, #30,169, #30,178, #30,250`).
3. **Falsification & Irreducible Uncertainty Stress-Test of December 2009 (`HANDOFF.md` Direction 3)**:
   - Across `27,000..32,255`, **all 20** of `patoshi`'s timing-assisted additions (including all **11** December gap blocks `30,152..30,211`) were **independently selected by Grogan's main ledger**, and **0 / 20 (`0.00%`)** moved in the 17-year 2026 spend census (while 4 of `patoshi`'s 36 omissions moved — the four Dec 2026 transfers).
   - However, our wide-window (`30,129..30,256`) stress test highlights two concrete sources of attribution uncertainty that neither repository emphasized:
     1. **Non-anchor interpolants with competing stock witnesses**: While 9 of the 11 proposed gap blocks (`30156, 30162, 30166, 30177, 30181, 30189, 30196, 30198, 30211`) are strong high-byte anchors (`hdr79 in 66..188`), **`#30,152` (`hdr79 = 48`, required on all 540 spanning timed paths)** and **`#30,183` (`hdr79 = 47`, optional on 360/540 paths)** are non-anchors that lie near outside-lane stock witnesses (`#30,131` and `#30,185..30,210`).
     2. **The `30,241..30,259` Trajectory-Crossing Zone**: Because Patoshi's `extraNonce` climbed faster (~2.7 steps/chain-block) than `RUN_0704`'s (~1.0 step/chain-block), the two miners' counter lines intersected at heights `30,241..30,259` (`extraNonce 187..205`). All 5 unspent blocks on the `RUN_0704` diagonal (`#30,241, #30,243, #30,247, #30,256, #30,259`) lie inside lanes `{0, 2}` right at this crossing. While `#30,243` (`hdr79 = 208`) is a strong anchor, `#30,247` (`hdr79 = 52`) and `#30,256` (`hdr79 = 38`) — kept by both Lopp and Grogan — have **indistinguishable `(height, extraNonce)` coordinates from `RUN_0704`**, while `#30,241` (`hdr79 = 6`) and `#30,259` (`hdr79 = 22`) were kept by `patoshi`'s timed pathfinder (`only_patoshi_timed_not_grogan`) and dropped by Grogan. At an exact `(height, extraNonce)` trajectory crossing inside `{0, 2}`, low/moderate-`hdr79` blocks carry irreducible attribution uncertainty.
