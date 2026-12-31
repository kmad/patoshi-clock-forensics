# Three blocks rule out a fixed race between two nonce ranges

A miner can test the same candidate block with many nonce values. Some templates have multiple solutions. Once the chain tells us which solution was published, a second solution is evidence about the order in which the miner could have searched.

[Sergio Demian Lerner’s 2020 re-mining experiment](https://bitslog.com/2020/08/22/the-patoshi-mining-machine/) found a strong preference for higher values of the inner nonce and proposed parallel scanning of several ranges. His article credits Kim Nilsson for the exact boundaries. Here I test a **narrow, deterministic version** of that idea. The argument does not rule out parallel mining.

## The claim to test

On each of these three fixed block templates, lanes 0 and 5 are active. They would cover their full ranges going downward, each at its own constant speed. Their relative start times and speed ratio are stable across the three races. The earliest solution is selected. Ties can break either way. This is a model of the time a solution becomes available, including any fixed per-lane reporting delay.

Read the final four bytes of each serialized header as an unsigned **big-endian** integer N. This is the byte reversal of the usual displayed nonce. Write W = 163,840,000. Lane j covers the integers jW through (j+1)W−1. Positions count from the bottom of the lane.

| Height | Position x in lane 5 | Position y in lane 0 | Published lane | Published nonce bytes | Other valid nonce bytes |
|---:|---:|---:|---:|---|---|
| 4,124 | 645,657 | 93,614,563 | 5 | `30ddda19` | `059471e3` |
| 4,758 | 105,311,789 | 155,618,454 | 5 | `371aee2d` | `09468c96` |
| 15,481 | 101,867,611 | 132,923,262 | 0 | `07ec3f7e` | `36e6605b` |

Both headers in each row pass the difficulty-one target. Their first 76 bytes are identical. The alternative is a valid proof of work for the same parent, transaction commitment, time and difficulty. It is a mathematical witness. No evidence suggests that anyone broadcast it.

## The contradiction

Let lane 5 reach position x at time A₅ − x/v₅, and lane 0 reach y at time A₀ − y/v₀. The positive speeds are v₅ and v₀. Shift both clocks by any common offset per block. What matters is the difference in their intercepts. Set r = v₀/v₅ and a = v₀(A₀ − A₅).

* A lane 5 win requires y ≤ a + r x.
* A lane 0 win requires y ≥ a + r x.

Eliminate a between the first and third rows. This requires

```
r ≤ (132,923,262 − 93,614,563) / (101,867,611 − 645,657)
  = 39,308,699 / 101,221,954 ≈ 0.388342
```

Eliminate a between the second and third rows. This requires

```
r ≥ (155,618,454 − 132,923,262) / (105,311,789 − 101,867,611)
  = 22,695,192 / 3,444,178 ≈ 6.589436
```

No ratio satisfies both. The gap is large. At the third x coordinate, the line through the first two points lies 20,654,871.7 lane-0 positions above the observed y, a separation of 12.61% of a lane. A shared affine boundary high enough for the first two wins must miss the third.

The examples were selected after inspecting the data. They disprove a universal rule conditional on the three headers belonging to one stable strategy. They do not estimate how often the rule fails. A different operator on one block, variable starting positions, work chunks, changing relative speed, inactive lanes, changed timestamps during a scan or a policy for selecting among multiple hits can break the assumptions.

## Why the alternative count is a different question

The 256 real headers yielded 20 additional solutions on 19 templates. Seventeen alternatives are in lower lanes. One is lower within the same lane. Two are in higher lanes. Ten have lower within-lane position, versus 9.87 expected for uniform positions conditional on the observed winners. Only one pair is within the same lane, far too little to estimate its scan direction separately.

A predesignated winning nonce with all other hashes independent predicts 48.83 extras. Selecting a template because it contains **at least one** success changes the expectation. Suppose each fresh template has X successes in 819,200,000 independent trials, with the difficulty-one probability p. Conditional on X ≥ 1, the expected number besides the chosen one is

```
E[X − 1 | X ≥ 1] = 819,200,000 p / (1 − (1 − p)^819,200,000) − 1.
```

That model predicts **25.19** extras across 256 retained templates. An exact binomial convolution puts the central 95% range at 16–36. Twenty falls comfortably inside. This is an illustrative conditioning model. The prescribed tests on hypothetical earlier templates still use the fresh-header expectations. See [the calculation](sensitivity.py) and [numbers](sensitivity.json).

## Verify

Run `python3 review/six_headers.py data/headers.bin` in this workspace. The [standalone script](six_headers.py) embeds all six headers in less than 5 KB, checks both targets in each pair and uses exact rational arithmetic. Without the optional chain file, it checks the listed block hashes. With the file, it also connects the winners to a [Bitcoin Core checkpoint](https://github.com/bitcoin/bitcoin/blob/adc41cf3b22f8f168e88ce3ad5f27c1130f12beb/src/chainparams.cpp). Each block hash can also be compared with `bitcoin-cli getblockhash HEIGHT`.

The proof needs six positive witnesses. Even if a further exhaustive search found more solutions, these same pairwise constraints would still have to hold under the model.

