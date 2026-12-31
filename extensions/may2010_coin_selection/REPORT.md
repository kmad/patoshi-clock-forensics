# Why did the 500 BTC payment pass over the next 100 BTC?

**The historical wallet offers a direct explanation.** In the Grogan inventory ordered by descending serialized transaction ID, the May 17, 2010 payment for 500 BTC can take ten randomly included rewards out of the first 18. Once those ten are removed, the 100 BTC payment takes **the first two remaining rewards**, blocks **877 and 15,625**. Their maturity and value present no obstacle to either payment.

The strongest evidence for this explanation is the *order inside each transaction*, alongside the extreme ranks. The connection from serialized IDs to the historical wallet's object addresses remains an assumption. Other wallets and missing coins are possible. Neither a particular operator nor an exact wallet inventory can be recovered from these spends.

## What the raw blocks establish

| Spend | Block | Header time, UTC on May 17 | Inputs | Sole output | Fee | Grogan ranks in recorded input order |
|---|---:|---|---:|---:|---:|---|
| [S11](https://blockstream.info/tx/499d0f5d452891ebe18a8c23cc0a554459a0ba3341ef021f3fae15926a977ffd) | 56,173 | 22:04:33 | 10 | 500 BTC | 0 | 18, 17, 16, 13, 11, 8, 7, 5, 4, 2 |
| [S12](https://blockstream.info/tx/028ad2c836163295e4723a49dd418ee8fb55a14613b1186675f01124b60fb763) | 56,180 | 23:07:58 | 2 | 100 BTC | 0 | 3, 1 |

Each input spends output zero of a distinct 50 BTC coinbase. Each payment creates one P2PKH output. The destinations differ. The **3,805 seconds** separate block timestamps. There is no transaction dependency requiring the payments to have been created in that order.

I parsed the local raw archive through block 56,180, including Genesis. All 56,181 headers match the separate header file. The header links and Merkle roots match all 61,343 parsed transactions. Both full payment byte strings match the archived ledger. The first 55,000 non-Genesis coinbases and all 16,912 early input references agree with SQLite. This verifies inclusion and input order independently of the [spend write-up](../satoshi-bitcoin-ledger/docs/SPEND_AUDIT.md). It does not validate scripts, repeat mining work or query a live node.

## Two different orders matter

1. **Numeric order.** In [Bitcoin v0.2.7, `uint256.h`](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/uint256.h#L214-L224), the comparator examines the most significant word first. [Display formatting](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/uint256.h#L294-L299) reverses the internal bytes on the little-endian implementation. Consequently `mapWallet.begin()` traverses **ascending display-hex numeric order**. The 12 inputs span numeric Grogan ranks 3,186 to 18,862.
2. **Serialized order.** The requested rank sorts `bytes.fromhex(display_txid)[::-1]` **descending**, so a displayed suffix of `ff` comes first. [Wallet keys](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/db.h#L342-L345) pair a constant transaction tag with the [raw serialized hash](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/uint256.h#L366-L369). Berkeley DB's [default B-tree comparison](https://docs.oracle.com/database/bdb181/html/programmer_reference/bt_conf.html) is lexicographic. [LoadWallet](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/db.cpp#L514-L565) uses a [forward cursor](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/db.h#L158-L175) and populates the map one record at a time. New wallet objects could therefore be allocated in **ascending serialized order** on reload.

The second step is conditional. There is no rule that object addresses must increase with insertion order. Heap reuse, later arrivals, different builds or a partial reload could break it. The chain gives no allocation history.

### What the selector actually did

The [February 25 v0.2.7 code](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/main.cpp#L2713-L2812) uses a free function, `SelectCoins`. I compared the function body in v0.1.5, v0.2.0, v0.2.7, the March 5 snapshot, May 19 v0.2.8 and v0.3.0. After normalizing line endings and the maximum-integer macro, all six match. [The July 25 change](https://github.com/bitcoin/bitcoin/commit/3b7cd5d89a226426df9c723d1f9ddfe08b7d1def) adds an initial shuffle. [The November 9 change](https://github.com/bitcoin/bitcoin/commit/e2a186af10d81a0e27b2e7c34783711d65caeae7) introduces `SelectCoinsMinConf`. Neither later revision is needed to explain May.

- The wallet skips nonfinal, spent and zero-credit transactions. Coinbase credit requires [120 blocks of depth](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/main.cpp#L608-L613). At the parent of S11 the two S12 rewards already had depths of 55,296 and 40,548. Even the youngest of the top 18 had depth 10,009.
- A single exact credit returns immediately in numeric map order. Both May targets exceed 50 BTC. In the modeled pool there is no single exact credit and there is ample smaller credit. An eligible transaction with exactly 500 or 100 BTC of wallet credit at the corresponding selection would contradict this reconstruction for that payment.
- For subset selection the wallet reverse-sorts pairs of **credit and pointer**. Equal values thus depend on pointer order on conventional implementations. Under the monotone allocation hypothesis this puts the highest serialized keys first.
- In each of up to 1,000 rounds the first pass tests `rand() % 2` for each candidate. A second pass considers the complement if the first falls short. Only strict improvements replace the best subset. With equal 50 BTC credits the first exact set is the first ten included for S11, or the first two for S12. Scanning continues within that pass, but later ties cannot displace the exact result.
- [Input construction](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/main.cpp#L2876-L2880) iterates the chosen pointer set in ascending order. [Commit](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/main.cpp#L2928-L2936) marks those credits spent. The recorded inputs of **both** transactions are in ascending serialized order, exactly reversing the proposed search direction.

This ordering was common in the era. Among [625 earlier transactions](pre_may_controls.csv) with at least two inputs, each an original 50 BTC coinbase, **14 of 27** with exactly ten inputs and **51 of 175** with ten or more were serialized in ascending raw-hash order. Of the latter 175, zero ran in descending raw order and zero in ascending display order. None of the 625 used exclusively rewards ending in `ff`. The transactions may share wallets. A random-order calculation of 1/10! would be a poor historical baseline for identifying a sender.

## The 18 rewards

The first three columns are one-based ranks by **descending serialized bytes**. The key column shows the first five bytes in that order. Numeric rank is ascending within Grogan. A skip means unused by both May transactions. The six skips were unspent through S12 and are marked unspent in the ledger's December 19, 2026 snapshot.

| Grogan | All | BenSig | Height | Key prefix | Numeric rank | Result |
|---:|---:|---:|---:|---|---:|---|
| 1 | 2 | 1 | 877 | `fffdc0516a` | 5,195 | S12 |
| 2 | 5 | 2 | 1,760 | `fffc1776d5` | 15,850 | S11 |
| 3 | 10 | 3 | 15,625 | `fff46b573a` | 6,603 | S12 |
| 4 | 12 | 4 | 9,925 | `fff0aa896d` | 18,862 | S11 |
| 5 | 13 | 5 | 28,593 | `fff0577b48` | 4,774 | S11 |
| 6 | 24 | 6 | **16,914** | `ffe3dc38b0` | 18,122 | Skip |
| 7 | 25 | 7 | 23,014 | `ffe36335a4` | 7,512 | S11 |
| 8 | 28 | — | 14,450 | `ffde4384c8` | 6,944 | S11 |
| 9 | 33 | 8 | **15,449** | `ffda3afafb` | 12,601 | Skip |
| 10 | 36 | 9 | **1,603** | `ffd869ce04` | 15,741 | Skip |
| 11 | 45 | 10 | 10,645 | `ffcd078251` | 14,062 | S11 |
| 12 | 47 | 11 | **12,328** | `ffcc3608b8` | 6,294 | Skip |
| 13 | 49 | 12 | 19,093 | `ffcb02e3f6` | 6,928 | S11 |
| 14 | 50 | 13 | **46,164** | `ffcae746e1` | 8,494 | Skip |
| 15 | 53 | 14 | **29,812** | `ffc7bce7b6` | 16,748 | Skip |
| 16 | 55 | 15 | 9,443 | `ffc629cd9e` | 12,506 | S11 |
| 17 | 57 | 16 | 15,817 | `ffc485d70f` | 3,186 | S11 |
| 18 | 59 | 17 | 3,479 | `ffc1bb638b` | 9,700 | S11 |

The [ledger CSV](../satoshi-bitcoin-ledger/data/spent_rewards_audit.csv) records reversed-byte ranks *ascending*. Subtracting its `reverse_rank` from 22,369 reproduces all 34 main-set spend ranks. BenSig omits block 14,450. Its first 17 contain 11 of the 12 inputs and the same six skips. BenSig rank 18 is block 3,016. The reconstructed BenSig file matches the published digest and its heights equal the local Lopp list.

## How surprising is the concentration?

For a uniform sample without replacement of `k` items from a fixed population of `N`, the probability of a maximum rank at most `m` is `C(m,k) / C(N,k)`. This tests the concentration conditional on the ranking rule and chosen spends. It is not an ownership probability. The columns use overlapping data and should not be multiplied.

| Inventory | N | Ending in `ff` | Inputs counted | Worst rank | Exact upper-concentration tail | Given all end in `ff` |
|---|---:|---:|---:|---:|---:|---:|
| Grogan HIGH + MED | 22,368 | 83 | 12 | 18 | 5.685 × 10⁻⁴⁰ | 1.917 × 10⁻¹⁰ |
| BenSig, conditional on membership | 21,953 | 82 | 11 | 17 | 8.677 × 10⁻³⁷ | 8.838 × 10⁻¹⁰ |
| All non-Genesis | 55,000 | 241 | 12 | 59 | 7.007 × 10⁻³⁷ | 1.845 × 10⁻⁸ |

Excluding coinbases spent before S11 and requiring exact 50 BTC credits leaves **22,353** Grogan candidates. The first 18 are unchanged and the tail is 5.731 × 10⁻⁴⁰. Across all heights the same filter leaves 42,020 candidates and moves the last input to rank 41. In numeric map order the maximum Grogan rank is 18,862, with a uniform lower-tail probability of 0.129.

Extending the global comparison to height **56,053**, the last mature coinbase at S11's parent, adds 666 available 50 BTC rewards. All twelve ranks stay unchanged. Block 55,146 would have entered that prefix, but it was spent at 55,411. Against 42,686 eligible global rewards, the uniform top-41 tail is 1.035 × 10⁻³⁷. At S12's parent its two inputs rank 1 and 5 globally among mature, unspent 50 BTC rewards. Ranks 1 and 2 apply specifically to the remaining Grogan inventory.

Even with S11 fixed and the common `ff` suffix already known, a uniformly chosen S12 pair from the remaining 73 such Grogan credits would take the top two with probability **1/2,628**. These retrospective diagnostics lack an adjustment for the original search over historical payments and order conventions.


## Why the gaps are plausible

### Stochastic subset selection fits both payments

Take the serialized order as a proxy for descending addresses, assume the listed credits are present, and model each inclusion decision in a successful equal-value pass as an independent fair bit. In order from rank 1 to 18 the observed S11 prefix is `010110110010100111`. The remaining ranks are **1, 3, 6, 9, 10, 12, 14, 15**. S12 uses the first two, a prefix of `11`.

| Event under that model | Exact calculation | Probability |
|---|---|---:|
| S11 reaches ten by position 18 | At least 10 heads in 18 trials | 40.73% |
| S11 reaches ten exactly at 18 | `C(17,9) / 2^18` | 9.27% |
| S11 omits both fixed positions 1 and 3 given it finishes at 18 | `C(15,9) / C(17,9)` | 20.59% |
| Given S11, S12 takes the first two remaining | Two fresh heads | 25.00% |
| Both payments fit inside the original 18 | S11 fits, then at least 2 heads in 8 | 39.29% |

The individual 20-bit pattern has probability 2⁻²⁰. Every specific 20-bit pattern has that mass. The relevant check is whether these spends fit into a short prefix. With S12 created first, its prefix would be `101` and S11 would finish at remaining position 16. The chain cannot settle creation order.

The [reproduction](audit_may2010.py) also supplies explicit synthetic decisions to a Python version of the selector. It includes all four Grogan rewards above 50 BTC and the three archived change balances of 18, 25 and 30.99 BTC. No nonempty subset of these seven sums to a multiple of 50 BTC. A first round including the fee rewards misses and a second skipping them matches both payments in exact recorded input order. This demonstrates feasibility. The decisions were constructed from the data, and the original wallet, random state, software build and allocation order are unknown.

**Which of the six must have been present?** None. Keeping the twelve spent inputs and additional lower-ranked credits, I ran the selector with each possible combination of the six skips included or absent. **All 64 inventories** admit decisions that produce both recorded input lists. They have different probabilities under the model. A missing reward and a failed initial inclusion decision leave the same visible gap.

### A cutoff at 28,593 can account for two of six

The two newer rewards, 29,812 and 46,164, were both skipped. The four earlier skips remain. The nominal one-sided Fisher probability is `C(6,2) / C(18,2) = 0.0980`. The cutoff was suggested by the highest selected block. I therefore repeated the search over **every one of the 17 height splits** for each possible assignment and compared the minimum one-sided Fisher tail, including ties.

| Reference model | Enumerated assignments | Both newest skipped | Scan-adjusted p |
|---|---:|---:|---:|
| Uniform six skips in the fixed 18 | 18,564 | 0.0980 | 0.2301 |
| Also require rank 18 used | 12,376 | 0.1103 | 0.2868 |
| Fair S11 first reaches ten at 18, S12 takes first two remaining | 24,310 | 0.2059 | 0.4616 |
| Same, also fix S12 to original ranks 1 and 3 | 3,003 | 0.1648 | 0.4762 |

The scan calibrates the choice of **height**, with the direction of the alternative held fixed. The two-sided height rank-sum permutation gives p = 0.3355. In the full main inventory, 18,816 of 22,368 rewards are at or below 28,593. A uniform 12-subset would have that early a maximum with probability 0.1255.

A cutoff anywhere from 28,593 through 29,811 removes exactly two missed decisions from the observed prefix. This makes the specific pattern four times as likely under the simplified fair model. A cutoff between 29,812 and 46,163 gives a factor of two. The best fit is selected retrospectively, and all other missing-credit mechanisms that remove the same two candidates give the same gain. The data neither require rotation nor isolate a date.

### The Double Helix does not resolve the split

Only **1,603** (skipped) and **1,760** (S11) overlap the January 2009 [two-track window](../../review/TWIN_PROTOCOL.md). Seeing two in the first 18 has a nominal probability of 0.0426 under uniform ranks, but that concerns presence in the window. With two present, the one-sided Fisher probability for at least one among the six skips is **0.5686**. A separate exact omnibus test of the five nonce lanes gives p = 0.5068.

The two heights have different GPoet track IDs. I checked whether the data force that choice. On the 458 Lopp heights, connecting every nonincreasing pair of counters gives 69 independently flippable components. Blocks 1,603 and 1,760 are in components 47 and 52. With one overall orientation fixed, **2⁶⁷** valid splits put them together and **2⁶⁷** apart.

I also minimized violations of the [existing timing rule](../../src/helix.py), using integer tenths of a second. Both arrangements attain two violations and **536,870,912** optimal splits apiece. The nearest forced links run 1,602 → 1,603 → 1,605 and 1,757 → 1,760 → 1,762. Their four corrected gaps all fall inside the rule. Counts of possible reconstructions do not assign probabilities to physical machines.

### External misclassification remains possible

All six skips are Grogan HIGH, BenSig members and GPoet tier A. One of six has header byte 79 below 16, the same fraction as two of twelve selected. Skipped 15,449 and spent 15,625 even share Grogan run 41 and GPoet track 748. The shared labels use related data.

I extended the [ledger's competing-counter screen](../satoshi-bitcoin-ledger/docs/METHODOLOGY.md) to the whole main set and checked it against all 572 addition records. It looks within 100 heights for a block outside the five lanes whose count of prior transactions minus extraNonce agrees within two. A match flags a possible ordinary mining sequence.

| Group | At least one match |
|---|---:|
| Six skips | 0 / 6 |
| May inputs | 0 / 12 |
| Main HIGH + MED | 630 / 22,368 |
| Main grade C, classified likely external | 12 / 13 |

The grade C contrast with the six skips gives a one-sided Fisher p = 0.000258, or 0.00317 conditioning within the ledger's four lane eras. This compares **screen frequencies**. Grade C is selected through spending with outside-lane rewards. There is no equivalent spending evidence for these six. At a wider 200-height, four-count screen, one skip (29,812) and one input (15,817) match. These observations weaken a blanket explanation that all six resemble the grade C cases. They cannot establish that any skipped reward belonged to the payer.

### A check against later single-input spends

The numeric map branch makes a different prediction for an exact 50 BTC payment. Using Grogan credits through 55,000, removing prior spends and allowing 120 blocks of depth, the funding rewards for S08, S09 and July's S13 each rank first among then-eligible 50 BTC credits. S13's source is 29,097, above the proposed cutoff. July's S15 instead ranks **12,426**. Those July comparisons rely on the archive and omit any later mining or other wallet credits. They caution against treating the full Grogan set as one unchanged wallet.

## Global top 40

Seven of the 12 funding inputs occur here. Fourteen other rewards had already moved, three are Grogan skips, and 16 fall outside both lists with no spend through S12. “Spent” gives the prior spending height. “Other” covers those 16. These ranks use heights 1–55,000 without filtering.

| Rank | Height | Status | Rank | Height | Status |
|---:|---:|---|---:|---:|---|
| 1 | 45,992 | Spent 47,062 | 21 | 10,453 | Other |
| 2 | 877 | S12 | 22 | 3,456 | Spent 3,645 |
| 3 | 32,851 | Spent 45,614 | 23 | 18,947 | Other |
| 4 | 52,717 | Other | 24 | 16,914 | Skip |
| 5 | 1,760 | S11 | 25 | 23,014 | S11 |
| 6 | 3,489 | Other | 26 | 38,862 | Other |
| 7 | 9,234 | Spent 9,354 | 27 | 53,690 | Spent 54,023 |
| 8 | 24,546 | Spent 25,095 | 28 | 14,450 | S11 |
| 9 | 9,436 | Other | 29 | 54,974 | Other |
| 10 | 15,625 | S12 | 30 | 46,477 | Other |
| 11 | 45,811 | Spent 51,255 | 31 | 32,259 | Spent 38,330 |
| 12 | 9,925 | S11 | 32 | 17,233 | Other |
| 13 | 28,593 | S11 | 33 | 15,449 | Skip |
| 14 | 24,408 | Spent 51,049 | 34 | 11,021 | Spent 11,592 |
| 15 | 22,609 | Spent 23,079 | 35 | 52,447 | Spent 52,583 |
| 16 | 4,117 | Other | 36 | 1,603 | Skip |
| 17 | 49,833 | Other | 37 | 28,705 | Other |
| 18 | 37,320 | Other | 38 | 18,153 | Other |
| 19 | 37,602 | Spent 39,249 | 39 | 25,564 | Other |
| 20 | 33,398 | Spent 38,330 | 40 | 39,885 | Other |

The exact hypergeometric tail for at least seven of 12 uniform draws in the global top 40 is 4.877 × 10⁻²⁰. Within the 26 still available in that window, ten are Grogan members. All seven actual draws are among those ten, a conditional uniform tail of `C(10,7)/C(26,7) = 0.0001824`. Actual wallets do not draw uniformly from all unspent coinbases.

## Reproduce offline

From the Patoshi root, run the following commands with the existing interpreter. The source check reads pinned Git objects from `../btc/bitcoin` and can be omitted if that clone is unavailable. The main analysis uses one Python thread and the standard library.

```sh
../harvey-labs/.venv/bin/python -B -S extensions/may2010_coin_selection/audit_may2010.py --verify-source
../harvey-labs/.venv/bin/python -B -S extensions/may2010_coin_selection/audit_may2010.py --check
../harvey-labs/.venv/bin/python -B -S extensions/may2010_coin_selection/test_audit.py
```

- [results.json](results.json) gives the inputs' checksums, transaction bytes' verification results, exact test counts, model assumptions, complete global top 59 and sensitivities.
- [ranks.csv](ranks.csv) contains all 55,000 transaction IDs and their three serialized and three numeric ranks. Blank cohort ranks mean nonmembership. Spend fields through 56,180 are distinct from archived census status.
- [pre_may_controls.csv](pre_may_controls.csv) records the control transactions in chain order with each input's source height in its original position.
- [test_audit.py](test_audit.py) checks combinatorial tails, the scan by an independent counting method, small wallet cases, two-track assignments, recorded input order and all six rank columns.

The underlying data come from the [ledger](https://github.com/jconorgrogan/satoshi-bitcoin-ledger/tree/ebdaaf8864a81c484beeb0cf155bb1c3a2df9d0b) and the [workspace's pinned archives](../../src/acquire.py). The ledger's May concentration motivated this analysis. The calculations are retrospective, and none of the tests assigns an identity.

