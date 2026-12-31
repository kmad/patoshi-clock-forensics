# Eleven missing blocks in a disputed stretch of Bitcoin history

**The December 2009 gap has a plausible alternative path.** Keep the published labels at heights 30,143 and 30,218. Between them, the most complete sequence consistent with the later two nonce ranges, a rising counter and the timing rule contains eleven blocks missing from [Jameson Lopp’s list](https://github.com/jlopp/bitcoin-utils/blob/fad3dc460e935d9eccefd6c5864695d91f3b2721/findPatoshiMiningStreaks.php). Six of those eleven occur on *every* path satisfying those rules. The five others depend on which path one prefers.

This is a retrospective case study. A [December 2026 report](https://news.bitcoin.com/featured/patoshi-pattern-decoded-investigating-satoshi-nakamotos-bitcoin-fortune/) called attention to heights 30,150, 30,169, 30,178 and 30,250. It already noted that three miss the narrower nonce ranges. The experiment here asks whether a positive alternative is visible in the 2009 data. Later transactions are never used for selection. The [GPoet comparison list](https://github.com/GPoet/patoshi-check/blob/557d277a12a9ab8e7d622f20fb6e3f93180a1b86/dataset/patoshi-blocks.csv) already includes all eleven candidates as borderline. The additional evidence concerns their ordering and timing.

## The missing stretch

| Height | Counter | Lane | Adjusted seconds from prior row | Status under timing rule |
|---:|---:|---:|---:|---|
| 30,143 | 7 | 2 | | Fixed endpoint |
| **30,152** | 27 | 0 | 4,048.0 | Required |
| 30,156 | 34 | 0 | 2,628.3 | Optional |
| 30,162 | 37 | 0 | 2,311.7 | Optional |
| **30,166** | 38 | 0 | 2,296.9 | Required |
| **30,177** | 55 | 0 | 4,187.3 | Required |
| 30,181 | 85 | 0 | 1,963.0 | Optional |
| 30,183 | 91 | 2 | 1,664.4 | Optional |
| **30,189** | 92 | 2 | 2,859.9 | Required |
| 30,196 | 105 | 0 | 2,998.7 | Optional |
| **30,198** | 113 | 0 | 899.2 | Required |
| **30,211** | 117 | 2 | 5,076.6 | Required |
| 30,218 | 137 | 0 | 3,652.0 | Fixed endpoint |

For these 76 consecutive heights, read the four nonce bytes in wire order as a big-endian integer, divide by 163,840,000 and take the integer quotient. Keep the 19 blocks in lanes 0 and 2. Require the coinbase counter to increase at each link. There are **3,520** ways to connect the two endpoints, including the direct link. Just two paths attain the maximum length of 13 blocks.

The two longest paths differ at one point. One picks 30,167. The other picks 30,177. Each follows 30,166. Apply the adjustment learned on the wider sample, subtracting 11.1 seconds per counter step. The window runs from 300 to 5,100 seconds with one second of tolerance.

| Proposed link | Header seconds | Counter rise | Adjusted seconds |
|---|---:|---:|---:|
| 30,166 → 30,167 | 181 | 18 | −18.8 |
| 30,166 → 30,177 | 4,376 | 17 | 4,187.3 |

Only the second works. The timing constraint leaves **18 possible paths**, of which **one** includes all eleven candidates. This means every required height is conditional on the two endpoints, uninterrupted operation, the two-lane assumption and the timing window. An interruption or change of configuration could invalidate the entire exercise.

The 5,121 raw seconds between 30,198 and 30,211 exceed the 5,100-second ceiling. Four steps bring this interval to 5,076.6 seconds. Raw timing alone admits zero complete paths with a one-second tolerance. The result is insensitive to using 10, 11, 11.1, 11.2 or 12 seconds per step. Even the raw times admit the same number of paths if we relax the tolerance to 30 seconds. This case cannot measure a precise tick length.

## What about the four disputed labels?

Heights 30,150, 30,178 and 30,250 are in lanes 3, 5 and 4 respectively. Height 30,169 is a harder case. It is in lane 2, and the counter reaches 113. **No later two-lane block with a rising counter can follow it under the rule.** The first higher counter in those lanes occurs at 30,211, with an adjusted gap of 19,489.6 seconds. The path instead reaches 113 at 30,198. The separate disagreement at 30,250 is easy to bridge. Going straight from 30,247 to 30,256 gives an adjusted 4,883 seconds.

I screened the complete 27,000–32,255 frame for a lane match and at least one valid neighbor on each side, allowing rises of 1–1,000 and searching candidate neighbors across the full 0–70,000 input. The screen flags **45 of 1,331** Lopp labels, including all four examples, and 17 of 836 high-confidence comparison labels. A genuine restart or end of a run can fail the same screen. Only 30,169 entered the original replication pool. No example appears as a sampled height or its previous label in the 384-block experiment.

A second check runs the existing [path finder](../src/extension.py) across the full 27,000–32,255 interval without providing the two endpoints or any labels. It gives preference to ordinary nonces in the upper 80% of their range before maximizing path length. With timing switched off it selects exactly the eleven intervening heights in the table. The same holds with timing on. All 36 settings in each mode do so, and all skip the four disputed labels. The 72 runs share inputs and code. They measure sensitivity to settings, not independent replications.

The full-frame procedures disagree on other blocks. The default timestamp-blind search adds 18 and omits 30 Lopp labels. The timing-assisted search adds 20 and omits 36. They share 15 additions. No claim is made about an owner, a new balance or the exact number of blocks attributable to a particular miner.

## Verify from raw blocks

Run `python3 review/december.py` in the full workspace or `python3 december.py` in the standalone evidence kit. It reads all transactions in blocks 30,129–30,256, checks the Merkle roots and header chain, and enumerates the alternatives without an attribution list. The two full-frame scripts use the pinned data and analysis dependencies.

[All local blocks](december_blocks.csv) · [Path counts and sensitivities](december.json) · [Neighbor screen](label_review.json) · [All 72 settings](december_sensitivity.csv) · [Full list of changes](december_differences.csv) · [Raw verifier](december.py)
