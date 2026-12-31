# Does the clock keep time two attempts back?

**Local plan, 30 December 2026 UTC.** The first clock experiment is complete. It gave 11 and 12 solutions at −11 and −12 seconds for counter jumps of 6 or 7, and 0 and 22 for jumps of 5 or 8. The original primary and two-lane results were also known. The January two-track test is running. Its outcomes have not been consulted. No two-step search has started. This is a separate prospective computational sample, designed using earlier results on the same chain. It is not an external preregistration.

## Prediction

Let d be the increase in the reward counter from the actual parent to the current labelled block. If a run starts at step 1, an increase of 2 leaves just one failed attempt. Moving back twice reaches the previous block’s counter value. On the current parent that candidate should behave like fresh work. If d is 5 there should be two prior 11-second updates. When d is 7 the last two updates cross both steps 6 and 7. If one often lasts an extra second, their sum should often be 23 seconds.

Keep the current block’s parent, version, reward key and difficulty. Rebuild the coinbase with the counter reduced by **two**. On the two timestamps shown below, count every valid solution in the five historically selected nonce ranges. An unsuccessful full search leaves fewer solutions than fresh work.

| d | Earlier by 22 s | Earlier by 23 s |
|---:|---|---|
| 2 | Fresh | Fresh |
| 5 | Depleted | Fresh |
| 7 | Fresh | Depleted |

This is a directional prediction. It need not be true for every header. There are no new outcomes at the one-step offsets in this experiment.

## Sample

Start with the original primary pool at heights 2,000–15,999. Both adjacent blocks have one transaction and appear on the pinned list. Discard all 256 primary heights and all 224 one-step clock heights. The other completed or planned samples are outside this height range. Restrict d to 2, 5 and 7. Within each of the 28 consecutive 500-height strata and each d, order eligible heights by the SHA-256 digest of the ASCII text `Patoshi two-step v1/HEIGHT` with the decimal height substituted. Keep the first three. Match within each stratum by rank 1 through 3. Verify every height, coinbase, target, median time constraint and both modified prefixes. The frozen manifest is [two_step_plan.csv](two_step_plan.csv). There are 252 distinct winning blocks and 504 new header prefixes. Each gets 819,200,000 guesses, for 412,876,800,000 historical SHA-256d evaluations. Each of the six cells has 84 headers and an expectation of approximately 16.02 hits if all guesses are fresh.

## Fixed analysis order

Write H(d,s) for the count of solutions at d and s seconds earlier. Use all heights. The following tests are one-sided with inclusive ties. For every sign randomization use exact integer weights. Report all results unconditionally and interpret in the following fixed sequence, stopping formal claims at the first failed step. The level is 0.05 per stage in this gatekeeping order. Each stage requiring both component comparisons uses their maximum p-value, an intersection-union test. There is no adjustment for hypotheses investigated in other experiments.

1. **Does the preferred offset change?** In each height stratum calculate H(5,23) − H(5,22) + H(7,22) − H(7,23), summing the three heights per group. Compare the total with the exact sign-randomization distribution over 28 strata. Exchanging the complete d = 5 and d = 7 groups independently within each stratum is the null. A common preference for one offset is allowed.
2. **Do both predictions work separately?** At d = 5 use the paired H(5,23) − H(5,22). At d = 7 use H(7,22) − H(7,23). Use one sign per height. Each null assumes within-height exchangeability of offsets.
3. **Does the deficit weaken at the boundary?** Compare H(2,22) − H(5,22) and H(2,23) − H(7,23) at matched stratum and rank. Each null assumes exchangeability of matched heights at that offset. Success at this stage supports a relative change only. The two boundary rates must also be shown against the fresh expectation. We do not test exact equivalence to fresh hashes.

Report solution and nonempty counts by cell, the primary analysis with nonempty indicators as a sensitivity check, the effects by stratum, and the range of primary p-values after deleting each stratum in turn. No optional stopping, subdivision, alternative offsets or post hoc exclusion. Save positive headers for verification. The primary code uses the historical ARM enumerator. For an independent check using OpenSSL, take both offsets for the first three ranks at each d in the first and last 500-height strata, for 36 searches fixed before seeing any of their results. No change in sample if a result is surprising.

## Limits

The counter and labels are historical observations, not randomized treatments. Adjacent sampled heights can share a block as context. Prefixes, controls and work from previous experiments are disjoint. Mistaken attribution, a different payout key, changes in parent or transactions, partial searches, variation in start time and selection on a published winner are possible. Even a perfect pattern cannot distinguish programmed timestamp arithmetic from the duration of a physical scan or identify the miner. The experiment concerns candidate headers in 2009 only.
