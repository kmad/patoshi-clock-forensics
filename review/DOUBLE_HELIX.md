# Bitcoin’s double helix, measured two ways

**The early miner’s output roughly doubled during the January 2009 double helix.** An influential argument for two mining programs fighting over one CPU rests on a duration I cannot reproduce. The block headers and the counter slopes both point to a different reading. They still leave the hardware question open.

In [his discussion of the double helix](https://blog.lopp.net/was-satoshi-a-greedy-miner/), Jameson Lopp reports 458 Patoshi blocks in 99 hours, equivalent to about 5.5 million hashes per second and a 28% increase over a 4.3 MH/s baseline. [A December 2026 account](https://news.bitcoin.com/featured/patoshi-pattern-decoded-investigating-satoshi-nakamotos-bitcoin-fortune/) repeats this inference. Lopp’s numerator agrees with the [published block list](https://github.com/jlopp/bitcoin-utils/blob/fad3dc460e935d9eccefd6c5864695d91f3b2721/findPatoshiMiningStreaks.php). The denominator is the problem.

## Check four headers

| Height | Header timestamp, UTC | Unix seconds | On the list |
|---:|---|---:|:---:|
| 1,399 | 2009-01-23 15:13:44 | 1,232,723,624 | No |
| 1,400 | 2009-01-23 15:59:13 | 1,232,726,353 | Yes |
| 1,915 | 2009-01-26 06:28:46 | 1,232,951,326 | Yes |
| 1,916 | 2009-01-26 09:03:52 | 1,232,960,632 | No |

The first and last labels are **224,973 seconds apart**. That is 62 h 29 m 33 s, spanning 457 inter-label intervals. From 1,400 to 1,916, the heights in the published description, the difference is 65 h 04 m 39 s. The two headers that bracket all 458 labels span 65 h 50 m 08 s. Even including the long gaps to the previous and next labels, 1,386 to 1,921, yields only 87.21 hours.

For any one hash at these heights the probability of success is `p = (target + 1) / 2^256`, with `target = 65535 × 2^208`. Use the number of labelled wins after the left boundary through the right boundary, divided by elapsed header seconds and by p. This is a conventional effective rate estimate with ≈4.295 billion expected guesses per win. It includes pauses and sampling variation. It does not measure peak hash speed.

| Comparison | Labelled intervals or wins | Hours | Effective MH/s |
|---|---:|---:|---:|
| Preceding 458 labels, 800–1,386 | 457 | 131.68 | 4.14 |
| **Double helix, 1,400–1,915** | **457** | **62.49** | **8.72** |
| Following 458 labels, 1,921–2,532 | 457 | 126.64 | 4.31 |
| Bracket all labels, 1,399–1,916 | 458 | 65.84 | 8.30 |
| Named header interval, 1,400–1,916 | 457 | 65.08 | 8.38 |
| Published arithmetic, with its stated duration | 458 | 99.00 | 5.52 |

## Why both slopes looked flatter

![The same 709 labels drawn first by block height and then by elapsed time. The two central tracks advance at about half the slope per height but a similar slope per hour.](figures/double-helix.svg)

The ExtraNonce counter lives in the transaction that pays each block reward. A height plot divides counter advances by chain growth. If two tracks each maintain their hourly pace while the chain grows faster, the slope of each track per block shrinks. The pattern [Lerner called the double helix](https://bitslog.com/2020/06/22/a-new-mystery-in-patoshi-timestamps/) illustrates this distinction.

| Counter run | Counter steps per block of chain growth | Counter steps per hour |
|---|---:|---:|
| Immediately before, 1,300–1,386 | 5.37 | 22.29 |
| Either rising track, conservative bounds | 2.65–2.78 | 21.84–22.81 |
| Immediately after, 1,921–2,126 | 5.03 | 21.46 |

The adjacent single runs end at counter resets. The middle row requires no guess about which track won each block.

1. Assume all 458 labels split into two strictly increasing counters. The fall from 21 to 15 at heights 1,402–1,403 requires both tracks to have started by 1,403. The fall from 1,403 to 1,386 at heights 1,910–1,911 requires both tracks to be present at or after 1,910.
2. The possible start region has counters from 7 to 21. The possible end region runs from 1,386 to 1,418. Each track must therefore advance between 1,365 and 1,411 steps. These are outer bounds, with no assumption that every endpoint combination is feasible.
3. Divide by the widest and narrowest possible spans. The block spans are 507–515 heights. The elapsed spans are 222,732–224,973 seconds. This yields the two bounds in the table. The conclusion concerns endpoint slopes. Short bursts and slowdowns remain possible.

## Three sensitivity checks

**Use the clocks of other blocks.** Take only the 60 unlabelled timestamps from 1,399 through 1,916. For each pair with a positive difference in cumulative Patoshi labels, divide the elapsed seconds by that difference. The median of 1,763 pairwise slopes is 494.71 seconds per label, or 8.68 MH/s. The labelled headers give 492.28 seconds per interval. These overlapping slopes are dependent. Header clocks can drift, and these are no substitute for historical reception times.

**Change the labels.** In the same bracketed interval, the [GPoet snapshot](https://github.com/GPoet/patoshi-check/blob/557d277a12a9ab8e7d622f20fb6e3f93180a1b86/dataset/patoshi-blocks.csv) attributes 412 blocks. The implied rate is 7.47 MH/s, versus 4.12 and 4.15 in the two flanking windows. This weakens the size of the increase. Using only a raw criterion, ordinary header nonces in the upper half of the word occurred 45.4, 88.2 and 44.3 times per day before, during and after. The three windows are (800, 1,386], (1,399, 1,916] and (1,921, 2,532]. The criterion is a proxy. Other miners can also produce those nonces.

**Remove timestamps from the track assignment.** Connect any two labels that cannot share a strictly increasing counter, then color the graph with two colors. The 848 incompatible pairs form 69 components. Each component can flip independently. There are 2⁶⁸ unordered assignments, with 349 within-track consecutive links common to all of them. The first-era timing window of 299–1,501 seconds fits 327 of those 349 links directly, and 348 after subtracting 11.1 seconds per counter step. This rule was fitted on later data. A separate optimization using timestamps has 2³⁰ best assignments with 401 forced edges and two misses. It adds 52 forced links. Neither method identifies people or machines.

## What changed

The 28% number and the shallower height slopes do not provide a sound basis for inferring CPU contention. The same hardware could run two processes with spare capacity, two machines could operate in parallel, and scheduling or template changes could produce other explanations. The calculations do not distinguish them.

This check concerns elapsed time and units on the horizontal axis. [Zakk Easterbrook’s timing audit](https://github.com/zakkeasterbrook/-patoshi-timing-audit) examines a separate timestamp-assignment bug in a streak-counting program.

## Reproduce

Run `python3 review/helix_audit.py` from the workspace, or `python3 helix_audit.py` inside the unpacked evidence kit. The script uses the Python standard library. It checks header links, encoded proof of work, the [Bitcoin Core checkpoint at 33,333](https://github.com/bitcoin/bitcoin/blob/adc41cf3b22f8f168e88ce3ad5f27c1130f12beb/src/chainparams.cpp) and transaction commitments for the raw blocks through 2,532. It verifies the pinned height list by digest. The labels themselves remain assumptions.

[Machine-readable checks](helix_audit.json) · [349 links obtained without timestamps](helix_time_blind.csv) · [Interactive chart](../index.html)

