# Two-track test on the double helix

**Recorded locally on December 16, 2026 UTC.** This plan uses the completed original experiments. The earlier exception table motivated the short-jump subset. The new 11 versus 12 second experiment is still running and its cell counts have not been consulted. All 267 heights here precede both original samples and the new offset sample. This is an internal design record. There is no external preregistration or independent lab.

## Question

Do the historical templates support the same eleven-second reconstruction during January’s double helix? Could an entire one of the two rising tracks behave like fresh, unsearched guesses under that reconstruction?

## Fix the frame before searching

Take the 458 Lopp labels at 1,400–1,916 inclusive. Connect two labels if the earlier counter is at least the later counter. A valid split into two strictly rising tracks must put connected endpoints on opposite sides. The 69 components can flip independently. Take the 349 consecutive links present under every valid coloring. No timestamp enters that graph.

Require an ExtraNonce rise of 2–40, a single transaction at the end, and at least 60 header seconds from the actual chain parent to the end. Keep all 267 eligible ends. There are 151 with rises 2–5. Keep the actual parent even when the start of the same-track link is further back. The parent-gap filter uses timestamps. Track construction does not. The frozen manifest is [twin_plan.csv](twin_plan.csv).

For each end, keep the payout and version, reconstruct ExtraNonce minus one and its Merkle root, and enumerate timestamp minus 11 and plus 11 in the five historical lanes 0, 2, 3, 4, 5 of width 163,840,000. This is 534 prefixes and 437,452,800,000 SHA-256d evaluations. Expect 50.93 solutions per full arm under fresh independent hashes. No interim adjustment, alternate lag, or early stop. Report both solution and nonempty counts, and validate every reported solution against its target using raw block data.

## Decision order

1. **All 267 ends.** Compare the total solution counts paired by end height. The positive direction is control minus earlier. Use an exact one-sided sign randomization with the actual absolute differences and inclusive ties, as in the original experiment. The null is exchangeability of the two offsets independently within pairs. Evaluate at 0.05.
2. **Is one entire track untouched?** Only if the first test passes, use a one-sided lower-tail bound at 0.05 on the fixed 151 short-jump ends. Test the composite null that there exists one fixed, true two-track split for which one whole track has fresh, independent, difficulty-one hashes on its reconstructed earlier prefixes. The other track is unrestricted. Count the total earlier solutions on the 151 ends without selecting a split. For each component, count eligible ends in each color. The smaller count, summed over components, is 63. Thus the null guarantees at least 63 fresh prefixes worth of guesses somewhere in the total, regardless of the split. Report the lower-tail probability at the observed total under Binomial(63 × 819,200,000, (target + 1)/2^256). This bounds the false positive probability since any additional solutions can only increase the total. No multiple testing over splits is needed for that bound. If the gate fails, report this as descriptive.
3. **Check the stronger assumptions.** Report the maximum exact one-sided paired p-value for a single track over all possible orientations, separately for all cases and short jumps. This conservative intersection-union diagnostic uses the control instead of assuming uniform absolute hit rates. Dynamic programming retains attainable weighted sign histograms over component flips. Report it even if it disagrees with the second result. It is a sensitivity analysis. Also tabulate adjacent versus interleaved links descriptively.

## Boundaries

The null in step 2 requires a genuinely unconditioned track, given the supplied labels, eligibility and canonical blocks. It would not cover a miner that intermittently searched the same historical templates, a shared scheduler, an incorrect two-track model, selection based on off-chain hashes or correlated failures in enumeration. Even a rejection cannot tell us which individual templates were used, whether two machines existed, whether two copies of software ran simultaneously, or who operated them. The estimand is depletion of potential solutions in historical header space. All computation is offline.
