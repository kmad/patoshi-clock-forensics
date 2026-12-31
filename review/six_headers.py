"""Six historical Bitcoin headers, one falsifiable claim. Python stdlib only.

Run: python3 six_headers.py [raw_80_byte_headers_from_genesis.bin]
Without the optional chain, compare the printed winning hashes with any Bitcoin
node (bitcoin-cli getblockhash HEIGHT). With it, verify the chain back from the
Bitcoin Core checkpoint at 33,333. No network, mining or external packages.

Assumption under test: on every one of these fixed templates two full nonce
ranges scan downwards at fixed (possibly different) speeds and fixed relative
start times. A valid solution found earlier would take precedence. Positions
are the big-endian interpretation of the four nonce bytes, modulo 163,840,000.
This does not test every form of parallelism or identify an operator.
"""

from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import sys

WIDTH = 163_840_000
# Tuples contain height, canonical 80-byte header, alternative last four bytes
# in wire order, and the published hash of the canonical block.
CASES = [
    (
        4124,
        "0100000074243f1f31be36f0e721c514b95d1b8e69f8b475a019d65815cf878c00000000"
        "9b538c2a8ee1c2ee52d05ba34a9de0dcf2e3a869f1d5f4afcce0319b2ca217a26b6d9549ffff001d30ddda19",
        "059471e3",
        "00000000ba4aea45f66f61f79d87a62349ac6fd7173b6240ac77454a04686c41",
    ),
    (
        4758,
        "010000005689b0780ff08ec687465febaf6f5cad8ce72d155716b0c968ddc4e400000000"
        "5c45da03236a98a701cb960cbfc053206fc54cd14c2742b8140ec636d535b682dd219c49ffff001d371aee2d",
        "09468c96",
        "00000000e4c19a39bb0c60a79fc5a0ff27d2d00757b0071ae683c322b42eeef1",
    ),
    (
        15481,
        "0100000042769af2c5b1efdb7cc5aa63614122d1ccfc5335f4b2de5420efe46d00000000"
        "f4830262208d27610d7df2262fa7bc5fd2540cfea77cbda49a2ed54bf1b1aa5bf1411a4affff001d07ec3f7e",
        "36e6605b",
        "00000000b126e8c252e56d41d20093a2381dab1d630823203fac78708ee60253",
    ),
]


def sha256d(header):
    return sha256(sha256(header).digest()).digest()


def proof(chain=None, verbose=True):
    if not __debug__:
        raise SystemExit("Run without -O so that checks are active.")
    if chain is not None:
        previous = bytes(32)
        for i in range(33334):
            header = chain[i * 80 : i * 80 + 80]
            assert len(header) == 80 and header[4:36] == previous
            previous = sha256d(header)
        assert (
            previous[::-1].hex()
            == "000000002dd5588a74784eaa7ab0507a18ad16a236e7b1ce69f00d7ddfb5d0a6"
        )
        if verbose:
            print("Winning headers anchored through block 33,333.")
    points = []
    for height, main, replacement, published_hash in CASES:
        actual = bytes.fromhex(main)
        alternative = actual[:76] + bytes.fromhex(replacement)
        if chain is not None:
            assert actual == chain[height * 80 : height * 80 + 80]
        assert sha256d(actual)[::-1].hex() == published_hash
        positions = {}
        for header in (actual, alternative):
            assert len(header) == 80 and header[72:76].hex() == "ffff001d"
            digest = sha256d(header)
            assert int.from_bytes(digest, "little") <= (0xFFFF << 208)
            lane, p = divmod(int.from_bytes(header[-4:], "big"), WIDTH)
            positions[lane] = p
            if header == actual:
                winner = lane
            if verbose:
                tag = "chain" if header == actual else "other"
                print(f"{height:5d}  {tag}  lane {lane}  {p:11,d}  {digest[::-1].hex()}")
        assert set(positions) == {0, 5}
        points.append((positions[5], positions[0], winner))
    # Finish times A5-B5*x and A0-B0*y with both B positive. Therefore
    # lane 5 winning implies y <= intercept + slope*x, slope = B5/B0.
    # Lane 0 winning implies the reverse. Allow ties to favor either lane.
    (x1, y1, w1), (x2, y2, w2), (x3, y3, w3) = points
    assert (w1, w2, w3) == (5, 5, 0) and x1 < x3 < x2
    upper = Fraction(y3 - y1, x3 - x1)
    lower = Fraction(y2 - y3, x2 - x3)
    r = Fraction(x3 - x1, x2 - x1)
    gap = (1 - r) * y1 + r * y2 - y3
    assert lower > upper and gap > 0
    if verbose:
        print(f"The same speed ratio must be <= {float(upper):.6f} and >= {float(lower):.6f}.")
        print(
            f"Contradiction by {float(gap):,.1f} positions, or {float(gap / WIDTH):.2%} of a lane."
        )
        print(
            "Fixed descending races with stable relative starts cannot explain all three winners."
        )
    return points, upper, lower, gap


if __name__ == "__main__":
    proof(Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else None)
