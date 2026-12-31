"""Read raw 2009 blocks independently of the CSV / NumPy analysis."""

import hashlib
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
C33333 = "000000002dd5588a74784eaa7ab0507a18ad16a236e7b1ce69f00d7ddfb5d0a6"
W = 163_840_000
D1 = 0xFFFF << 208


def sha(b):
    return hashlib.sha256(hashlib.sha256(b).digest()).digest()


def from_disk(path=ROOT / "data" / "sample.dat"):
    """The pinned file is height-ordered for this section. Check all links."""
    blocks = path.read_bytes()
    cursor = 0
    headers = []
    coins = {}
    for height in range(33_334):
        magic, size = struct.unpack_from("<4sI", blocks, cursor)
        assert magic == bytes.fromhex("f9beb4d9")
        start = cursor + 8
        body = blocks[start : start + size]
        cursor = start + size
        headers.append(body[:80])
        if body[80] == 1:
            assert sha(body[81:]) == body[36:68]
            coins[height] = body[81:]
    return b"".join(headers), coins


def chain_check(headers):
    previous = bytes(32)
    assert len(headers) == 33334 * 80
    for i in range(0, len(headers), 80):
        header = headers[i : i + 80]
        assert header[4:36] == previous
        previous = sha(header)
        bits = int.from_bytes(header[72:76], "little")
        target = (bits & 0x7FFFFF) << (8 * ((bits >> 24) - 3))
        assert 0 < target <= D1 and int.from_bytes(previous, "little") <= target
    assert previous[::-1].hex() == C33333


def counter(tx):
    assert tx[4:41] == bytes([1]) + bytes(32) + bytes.fromhex("ffffffff")
    assert tx[42:47] == bytes.fromhex("04ffff001d")
    size = tx[47]
    assert size in (1, 2) and tx[41] == 6 + size
    v = int.from_bytes(tx[48 : 48 + size], "little", signed=True)
    assert v > 0
    return v


def prefix(actual, tx, delta, offset):
    """Use the raw coinbase verbatim except for the script length and counter."""
    assert sha(tx) == actual[36:68] and actual[72:76].hex() == "ffff001d"
    if not delta:
        assert offset == 0
        return actual[:76]
    assert delta == -1 and offset in (-12, -11, 11)
    value = counter(tx) - 1
    assert 0 < value < 32768
    body = value.to_bytes(1 if value < 128 else 2, "little", signed=True)
    script = tx[42:47] + bytes([len(body)]) + body
    new = tx[:41] + bytes([len(script)]) + script + tx[42 + tx[41] :]
    stamp = int.from_bytes(actual[68:72], "little") + offset
    return actual[:36] + sha(new) + stamp.to_bytes(4, "little") + actual[72:76]
