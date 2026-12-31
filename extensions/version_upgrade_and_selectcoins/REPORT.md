# When did early Bitcoin miners change their fee policy?

**#29,664 is the first block in the archive that the old stock miner could not assemble. #44,410 is the first such block in Grogan’s main set.** The first marks an outside-lane observation on December 14, 2009. The second puts an upper bound of March 8, 2010 on the use of a more permissive rule in that labeled set. The evidence cannot date an installation, identify an operator or establish a particular executable.

## What changed in Git

I checked all 83 commits in the linear history from `v0.1.5` through `v0.3.0`, including untagged revisions. The single fee switch is [`107d9e288df8207e83f4273a8dcd631412f89889`](https://github.com/bitcoin/bitcoin/commit/107d9e288df8207e83f4273a8dcd631412f89889), SVN r42, **2009-12-06 00:29:09 UTC**. Its [parent](https://github.com/bitcoin/bitcoin/blob/52f4cb48590a706caf7a492e8d94b85620d5cd33/main.cpp#L2485) still uses the count rule. Assembly is inline in `BitcoinMiner()`. There is no separate `CreateNewBlock()` in this range.

| Stock source | Exact before | Exact after |
|---|---|---|
| [Miner call](https://github.com/bitcoin/bitcoin/blob/107d9e288df8207e83f4273a8dcd631412f89889/main.cpp#L2469-L2492) | `tx.GetMinFee(pblock->vtx.size() < 100)` | `tx.GetMinFee(nBlockSize)` |
| [Free eligibility](https://github.com/bitcoin/bitcoin/blob/107d9e288df8207e83f4273a8dcd631412f89889/main.h#L515-L537) for size `s`, prior ordinary bytes `B` and one-based ordinary position `i` | `i < 100 && s < 10000` | `(s < 60000 && B < 80000)` or `(s < 3000 && B < 200000)` |
| [Wallet](https://github.com/bitcoin/bitcoin/blob/107d9e288df8207e83f4273a8dcd631412f89889/main.cpp#L2763-L2821) | `GetMinFee(true)` and mutable target | `GetMinFee()` with default `B=1` and separate `nTotalValue` |

The coinbase occupies slot zero, leaving **99** free ordinary positions under the old rule. The new counter starts at zero and grows after each accepted ordinary transaction. Both versions otherwise charge `(1 + floor(s/1000)) × 0.01 BTC`, with a 0.01 BTC minimum if any output is below one cent. No ordinary output in this sample triggers that minimum. These are template and wallet policies. Block validation does not impose this same miner fee floor.

The last tagged old rule is `v0.1.6test1`. The first tagged descendants are `v0.2rc2` and [`v0.2.0`](https://github.com/bitcoin/bitcoin/tree/e2c2648c14f4b87d331dbc30f0f2bd4aab9ce7e6), both pointing to `e2c2648c1`, committed December 14 at 02:12:01 UTC. Lightweight tags have no separate tag timestamp. A [December 11 forum post](https://bitcointalk.org/index.php?topic=12.0) already described public development source. The [release email](https://satoshi.nakamotoinstitute.org/emails/bitcoin-list/29/) followed on December 17.

## On-chain timeline

I resolved every input, calculated fees in satoshis, checked each observed position, then reassembled each block from just its included transactions under both policies. The stock loop scans numeric transaction IDs ascending, retrying children in later passes. All **2,114** nonempty blocks reproduced in exact order under the byte rule. Only **487** allowed any alternative topological ordering. All 487 matched stock, 418 matched plain numeric sorting and 182 matched repeated wire-byte sorting. Unseen mempools remain unknown.

| Block population excluding genesis | Blocks | With ordinary payments | Ordinary tx | Blocks excluding old rule | Tx below old floor | Below new |
|---|---:|---:|---:|---:|---:|---:|
| Grogan HIGH + MED | 22,368 | 243 | 1,000 | 4 | 396 | 0 |
| Outside five lanes | 30,024 | 1,495 | 4,565 | 17 | 1,568 | 0 |
| Other in-lane through #55,000 | 6,342 | 223 | 376 | 4 | 5 | 0 |
| In-lane after label coverage | 837 | 153 | 285 | 0 | 0 | 0 |
| **Total** | **59,571** | **2,114** | **6,226** | **25** | **1,969** | **0** |

The 1,969 fixed-position failures split into 22 size cases and 1,947 position cases. Reassembly drops **1,970** transactions. It also loses a child each in #51,049 and #51,973, and allows transaction 100 in #51,741 after dropping transaction 3. Across all blocks 19 transactions paid 14.17 BTC. Every coinbase claims exactly 50 BTC plus fees.

| First or diagnostic block | UTC header time | Observation |
|---|---|---|
| #28,507 | 2009-12-01 21:45:59 | Grogan HIGH. A 19,569-byte payment paid 0.22 BTC, sufficient under both rules. This gives no last-old date. |
| **#29,664** | 2009-12-14 03:28:09 | Lane 20. One free 36,526-byte payment, old minimum 0.37 BTC. The youngest of 319 rewards was #29,542, eligible from #29,662 under the 120-confirmation wallet rule. |
| #38,330 | 2010-02-05 00:47:22 | First unassigned in-lane case. A free 27,308-byte payment. |
| #39,413 | 2010-02-10 07:24:57 | Outside. Three free 200-input payments totaling 68,567 bytes. They spend 35 RUN_0704 rewards. |
| **#44,410** | **2010-03-08 13:01:15** | HIGH, run 109, S0. One free 18,737-byte payment, old minimum 0.19 BTC. Of 164 funding rewards 131 were outside the five lanes. |
| **#51,728** | **2010-04-18 17:57:26** | HIGH, run 121, S0. 378 free payments, 97,776 bytes. 279 fail the old rule and 68 need the second branch. |
| **#51,730** | **2010-04-18 18:19:38** | Same run. 113 free payments, 29,117 bytes. 14 fail. |
| **#51,737** | **2010-04-18 18:46:36** | Same run. 201 free payments, 51,770 bytes. 102 fail. |
| #51,741 | 2010-04-18 19:43:23 | Outside. 706 payments, 200,141 ordinary bytes. The next block continues its final payment chain. |
| #55,058 | 2010-05-08 20:30:49 | Last exclusion in the raw sample. One free 18,541-byte payment at position five. |

#29,664’s header is 76 minutes 8 seconds after the tagged commit. Its 11-block median time was 00:36:12, earlier than that commit. The timing cannot establish download or installation. From the first header after r42 (#28,800) through #44,409, **37** Grogan blocks included **42** ordinary transactions, all compatible with both rules. Only #44,410 distinguishes them in that set before April.

**Attribution sensitivity matters.** All four Grogan observations are HIGH. BenSig includes only #44,410 of those four. GPoet A and the late 368 include only the April three. The intersection of Grogan, BenSig and GPoet A has 20,916 blocks and **zero** fee exclusions. The outside comparison group uses the big-endian reading of the four serialized nonce bytes divided by 163,840,000, rounded down, outside {0, 2, 3, 4, 5}. Software and ownership are unknown in both groups.

All 17 outside exclusions occur at #29,664, #39,413, #41,741, #41,794, #43,026, #43,789, #49,827, #49,902, #51,049, #51,729, #51,734, #51,735, #51,738, #51,741, #52,744, #54,778 and #55,058. The four other in-lane exclusions are #38,330, #47,062, #51,111 and #51,973.


## The April payments form seven chains

From #51,728 through #51,742, **3,028 of 3,038** transactions sent 0.01 BTC to the same script that later funded all 131 Pizza inputs. Following actual outpoints gives seven unbranched payment chains of lengths 26, 90, 300, 400, 600, 1,000 and 612. They cover 688 of the 692 Grogan payments in the interval and **all 1,947 position failures** in the archive. Of the eventual Pizza inputs, 111 spend these April credits. Many payments share one workload. Neither the recipient nor the miner can be assumed to be the sender.

**A boundary test at #51,741.** The last 259-byte payment starts at 199,882 ordinary bytes. Adding the 135-byte coinbase to the counter gives 200,017 before admission. Checking after append gives 200,141. Each convention falsely rejects exactly this payment. The actual pre-append rule admits it. #51,742 opens with its direct child, which would have required 0.01 BTC at the earlier template’s end.

I pooled each of the 14 consecutive block pairs in this interval and simulated one template. Only the pair starting at #51,741 reproduces the earlier block’s entire order and cutoff. **If** the next child was already queued and only the byte ceiling stopped it, an integer cutoff from 199,883 to 200,141 fits. Arrival times are unobserved. Dropping the second branch rejects 943 actual payments. A blanket waiver under 60,000 bytes also fits every observed inclusion. Git supplies the exact constants.

## Other observable changes

`K` denotes uncompressed pay-to-public-key and `H` pay-to-public-key-hash, in output order. These are wallet fingerprints under a one-recipient-plus-change assumption. They do not identify the block producer.

| Code path | Earliest evidence and overlap |
|---|---|
| [v0.1.5 change](https://github.com/bitcoin/bitcoin/blob/8dca7864f793072701f810e4c5ea12a6e1087085/main.cpp#L2572-L2599) | Change goes second and reuses the first selected input key. 80 payments show that exact pattern, including S01–S06. It persists to #49,579. |
| [`99cef996c`](https://github.com/bitcoin/bitcoin/commit/99cef996c788755af95a0a614d7154a30928d4b9), October 21, 2009 | Introduces a fresh key and randomized change position. #28,507 is the first KK with neither key matching an input. The first KH, #28,775, sends 4.35 BTC to output 0. **#29,664 consumes that exact output** alongside 319 coinbases. Mixed outputs with a K distinct from all inputs split 165 KH and 167 HK. |
| [`75199de53`](https://github.com/bitcoin/bitcoin/commit/75199de534a590329a3b636d63fade2e4544ce97), v0.2.4, February 20, 2010 | Change matches the payment’s script type. First HH at #44,734, transaction 2, March 10. Its 49.99 BTC output is spent by transaction 3. The same block also has KH. Of 3,222 HH payments, only 200 remain outside the April window. Fresh-looking mixed payments persist to #59,569. |
| [Time lock](https://github.com/bitcoin/bitcoin/commit/dd519206a684c772a4a06ceecc87c665ad09d8be) and finality | Time semantics added October 29, 2009. The block check’s tip-height gate changed from above 31,000 to above 36,000 in `b075bbf98`. v0.2.6 made the check unconditional. No ordinary transaction exercises these differences. |

Three later payments at #34,402 and #39,318 paid the exact old size fee and repeated the first input key. A newer miner could accept these payments too. The [wallet selector](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/main.cpp#L2715-L2809) is identical across all 83 commits after normalizing `_I64_MAX` to `INT64_MAX`. Among 552 pure coinbase spends with three or more inputs, 188 have ascending wire-ID order and 26 ascending numeric order. S11 and S12 have ascending wire order. Both pay zero and fit either wallet fee rule. Pointer allocation and the wallet inventory remain unobserved.

### July extension using CSV alone

The last raw header is June 6 at 08:02:37 UTC. [v0.3.0](https://github.com/bitcoin/bitcoin/tree/d77eac25b2ecd8e6ff5619cfa57d0ebc0682ed09) is dated July 4 at 06:15:06 UTC. Its first subsequent header is #64,192. The fee rule and selector do not distinguish the releases.

For #59,572–70,000 I used only aggregate fields and headers. Assuming stock framing, a single standard coinbase output and full fee collection, subtract header, count and coinbase to get ordinary bytes. At most 99 free items occupy at most 9,999 bytes each. A paid set of `k` items costing `F` cents can occupy at most `1000F − k` bytes. This bound detects 21 of 25 raw exclusions with zero false positives, missing #43,026, #52,744, #54,778 and #55,058. It excludes the old rule in **21 additional blocks** among 4,003 transaction-bearing blocks, two before and 19 after the v0.3.0 commit. All 4,003 admit a size-only split compatible with the byte rule. Actual positions, fees and signatures require the missing bodies.

## Signature and transaction formats

All **22,521** ordinary inputs have one recognized, minimally pushed, strictly encoded DER signature with `SIGHASH_ALL`. This includes 16,912 inputs through #55,000 and 5,609 later ones. All 6,226 ordinary transactions are version 1 with `nLockTime=0`. Every sequence is `0xffffffff`. DER lengths excluding the hash-type byte are 69/70/71/72 bytes in 34/5,595/11,272/5,620 cases. The scripts spend 15,886 K and 6,635 H outputs.

| Disjoint sample groups | Tx | Inputs | DER R bytes 33 / 32 / 31 | DER S bytes 33 / 32 / 31 | Pass later LOW_S |
|---|---:|---:|---:|---:|---:|
| S01–S10 | 10 | 11 | 5 / 6 / 0 | 3 / 8 / 0 | 8 |
| S11–S12, May 17 | 2 | 12 | 7 / 5 / 0 | 7 / 5 / 0 | 5 |
| S14, 2009, separate | 1 | 1 | 1 / 0 / 0 | 0 / 1 / 0 | 1 |
| Pizza funding-script spends | 10 | 2,039 | 1,038 / 997 / 4 | 1,055 / 982 / 2 | 984 |
| RUN_0704 co-spends | 6 | 1,040 | 511 / 528 / 1 | 535 / 504 / 1 | 505 |
| Background | 6,197 | 19,418 | 9,679 / 9,707 / 32 | 9,717 / 9,661 / 40 | 9,701 |
| **Total** | **6,226** | **22,521** | **11,241 / 11,243 / 37** | **11,317 / 11,161 / 43** | **11,204** |

The Pizza group spends at least one output with the script common to the [131 anchor inputs](../../data/anchor-inputs.csv). 2,038 inputs match directly. Only 52 inputs in the six RUN transactions are rewards in the [91-block track](../lane_transitions_and_december/december_external_miner_track_RUN0704.csv). The rest are co-inputs. Input-only and individual Pizza views are in the JSON. None of the 91 track blocks itself included an ordinary transaction.

**S13 is July 23 at #69,714.** I separately checked its [archived raw transaction](../satoshi-bitcoin-ledger/data/satoshi_summary_exact.json) against the recorded txid, reward #29,097 and header metadata. Its single signature is 71 DER bytes, with 32/33-byte fields, ordinary defaults and no later LOW_S compatibility. The full block and Merkle path are absent. It never enters the raw totals.

The build notes name OpenSSL 0.9.8h in v0.1.5 and 0.9.8k in v0.2.0, v0.2.7 and v0.3.0. [Bitcoin’s signing wrapper](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/key.h#L133-L143) copies the returned encoding. Both [0.9.8h](https://github.com/openssl/openssl/blob/OpenSSL_0_9_8h/crypto/ecdsa/ecs_sign.c#L88) and [0.9.8k](https://github.com/openssl/openssl/blob/OpenSSL_0_9_8k/crypto/ecdsa/ecs_sign.c#L88) call `i2d_ECDSA_SIG`. [Strict DER](https://bips.dev/66/) and [LOW_S policy](https://github.com/bitcoin/bitcoin/blob/v27.0/src/script/interpreter.cpp#L160-L199) are retrospective compatibility checks. DER requires minimal sign padding. The exact encoding identity here is `length = 6 + R width + S width`. The serializer specifies no length probabilities. These counts cannot identify an OpenSSL build or signer. Cryptographic uniformity and signature-value bias tests are outside this audit.

## What C++ changes are actually identifiable?

No Patoshi source tree is available. The table gives the smallest behavioral differences supported by the evidence relative to [stock v0.2.7](https://github.com/bitcoin/bitcoin/blob/c2430126d75318508836a24f90d3524320190465/main.cpp#L2459-L2666). Multiple implementations can produce the same published blocks.

| Stock `main.cpp` | Observation | Minimum supported inference |
|---|---|---|
| 2489–2494, 2545. Push bits and incremented extraNonce, pay P2PK and fees | All 59,571 non-genesis coinbases match the two pushes and all fees reconcile | No format change required |
| 2508–2545. Repeated numeric map passes and byte fee test | All 36 order-informative Grogan blocks match. Eight require more than plain sorting. | No template change required against v0.2.7. The older count gate cannot explain four blocks. |
| 2575, 2628. Start nonce at 1, increment by one and poll every 65,536 | Five lanes define the Grogan selection. The six direct S01–S10 rewards are inside, as are 27 of 122 Pizza-parent rewards. | A lane constraint is a candidate search-model change. The selection rule cannot independently prove a stride, worker count or source edit. |
| 2469, 2623, 2636–2662. Short sleeps after work, rebuild on wrap or tip change, or after a transaction update **and** template age over 60 s | 11,666 of 11,668 adjacent same-run links have `Δtime − 11.1 ΔE ≥ 299 s`, versus 171 of 275 outside-lane co-spent pairs. #51,730 to #51,737 advances E by only three. | A scheduling or work-allocation difference is plausible. There is no stock 300-second sleep. Skipped tips, synchronization, restarts and multiple counters prevent recovery of an exact patch. |

For those pair counts, the later height is 2,000–49,973 and `1 ≤ ΔE ≤ 1000`. No residual filter was applied. The comparison groups have different selection mechanisms. A header timestamp is not elapsed wall time.

## Reproduce

From the project root, run the following single-threaded check. Removing `--check` regenerates only `results.json`.

```sh
../harvey-labs/.venv/bin/python -B -S extensions/version_upgrade_and_selectcoins/audit_upgrade_and_sigs.py --check
```

The [script](audit_upgrade_and_sigs.py) verifies input checksums and local Git objects without checkout. It reconciles frame sizes, header linkage, CSV data, Merkle roots, 65,798 transaction reserializations, previous outputs, public-key script links, fees and the SQLite spend register through #55,000. The final 44 bytes are the start of an incomplete frame. No mining, ECDSA verification or full consensus validation was performed.

[Results](results.json) contain `source.source_index`, `policy.all_multi_columns` and `policy.all_multi_rows` for all 2,114 blocks, all exclusion records, alternative fee models, the seven April paths, wallet links, signature cohorts and the separately labeled CSV supplement. All dates are UTC. [The spend register](../satoshi-bitcoin-ledger/docs/SPEND_AUDIT.md) supplies the S-series designations.

