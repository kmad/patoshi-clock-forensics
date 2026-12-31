"""Build a compact, offline and inspectable evidence kit from public blocks."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import argparse
import json
import sys
import subprocess

from audit_replay import inspect
from helix_audit import datasets, audit
from december import window_bytes
from raw import ROOT, from_disk, chain_check

HERE = Path(__file__).resolve().parent


def build(full):
    report, _ = inspect(full)
    headers, coins = from_disk()
    chain_check(headers)
    _, raw, labels, second, *_ = datasets()
    files = {
        "chain.bin": headers,
        "helix.dat": raw,
        "december.dat": window_bytes(),
        "december.py": (HERE/"december.py").read_bytes(),
        "labels.json": json.dumps(labels, separators=(",", ":")).encode(),
        "comparison.json": json.dumps(second, separators=(",", ":")).encode(),
    }
    for name in ["raw.py", "audit_replay.py", "six_headers.py", "helix_audit.py"]:
        files[name] = (HERE / name).read_bytes()
    for name in ["primary.jsonl", "replication.jsonl", "replay.json"]:
        files[name] = (ROOT / "results" / name).read_bytes()
    for name in ["design.md", "replication.md"]:
        files[name] = (ROOT / "notes" / name).read_bytes()
    if full:
        for name in [
            "clock.jsonl",
            "clock_plan.csv",
            "clock_result.json",
            "PROTOCOL.md",
            "twin.py",
            "twin_plan.csv",
            "helix_replay.jsonl",
            "twin_result.json",
            "TWIN_PROTOCOL.md",
        ]:
            files[name] = (HERE / name).read_bytes()
    need = set()
    for name in ("primary", "replication", "clock", "helix_replay"):
        if name in ("clock", "helix_replay") and not full:
            continue
        for line in files[name + ".jsonl"].splitlines():
            r = json.loads(line)
            need.add(r["height"])
            if name in ("primary", "clock"):
                need.add(r["height"] - 1)
    files["coinbases.json"] = json.dumps(
        {i: coins[i].hex() for i in sorted(need)}, separators=(",", ":")
    ).encode()
    opts = "" if full else " --original-only"
    extra = "\npython3 twin.py" if full else ""
    twin_note = (
        "The two-track test reconstructs the eligible January sample from the raw blocks. "
        "It checks the original prefix plan, solution lists and probability bounds over all valid track assignments.\n\n"
        if full
        else ""
    )
    files["README.md"] = f"""# Early Bitcoin replay evidence

Python 3.9 or newer. No network, third-party modules or native library required. Unzip and run from this directory.

```sh
python3 helix_audit.py
python3 six_headers.py chain.bin
python3 december.py
python3 audit_replay.py{opts}{extra}
```

The double-helix audit reads the raw data through 2,532, checks transaction commitments, compares elapsed times, and counts time-blind track assignments by graph coloring. It uses the published label set as supplied. The second set is the attributed subset through 2,532 in the [GPoet file](https://github.com/GPoet/patoshi-check/blob/557d277a12a9ab8e7d622f20fb6e3f93180a1b86/dataset/patoshi-blocks.csv).

The December check parses raw blocks 30,129 through 30,256 and enumerates every increasing two-lane path between two fixed endpoints chosen retrospectively. It reports which points are forced by the timing rule. It uses no spending or ownership assumptions.

The six-header check verifies the mathematical counterexample and all six SHA-256d solutions. The larger check links every header from genesis through the [Bitcoin Core checkpoint at 33,333](https://github.com/bitcoin/bitcoin/blob/adc41cf3b22f8f168e88ce3ad5f27c1130f12beb/src/chainparams.cpp). It checks proof of work against encoded targets, verifies the included coinbases against the corresponding Merkle roots, reconstructs the modified templates, validates every reported solution, and independently recomputes the paired tests. It uses the supplied samples. The complete study contains the population data and selection scripts. A checksum manifest verifies file integrity inside a trusted copy of this archive.

{twin_note}Scope limits matter. A valid header is easy to check. A list of results cannot prove that the search missed nothing. Complete negative verification requires exhaustively enumerating the search spaces again. This kit does not validate transaction signatures, identify miners, or prove that an alternative solution was seen or published in 2009.

**Contents** include 33,334 linked headers, {len(need):,} coinbase transactions from single-transaction blocks, the replay records, the protocols, and the verifier. The Bitcoin bytes come from [the archived block sample](https://github.com/msgul/btcbp/blob/44dda2ff8192ca5cdf39aa1c46e30fc9d2f26949/blocks/blk00000.dat). The historical nonce ranges follow Kim Nilsson and [Sergio Demian Lerner](https://bitslog.com/2020/08/22/the-patoshi-mining-machine/). The selection uses a pinned [Lopp list](https://github.com/jlopp/bitcoin-utils/blob/fad3dc460e935d9eccefd6c5864695d91f3b2721/findPatoshiMiningStreaks.php). These labels are uncertain.
""".encode()
    files["SHA256SUMS"] = "".join(
        f"{sha256(buf).hexdigest()}  {name}\n" for name, buf in sorted(files.items())
    ).encode()
    name = "patoshi-evidence.zip" if full else "patoshi-evidence-original.zip"
    target = ROOT / name
    with TemporaryDirectory() as tmp:
        dest = Path(tmp) / name
        with ZipFile(dest, "w") as z:
            for path, raw in sorted(files.items()):
                info = ZipInfo(path, (2026, 12, 16, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                z.writestr(info, raw)
        with ZipFile(dest) as z:
            assert z.testzip() is None
            z.extractall(tmp)
        check = subprocess.check_output([sys.executable, "audit_replay.py"] + opts.split(), cwd=tmp)
        assert json.loads(check) == report
        if full:
            subprocess.run(
                [sys.executable, "twin.py"], cwd=tmp, check=True, stdout=subprocess.DEVNULL
            )
        helix = subprocess.check_output([sys.executable, "helix_audit.py"], cwd=tmp)
        december=json.loads(subprocess.check_output([sys.executable,"december.py"],cwd=tmp))
        stored=json.loads((HERE/"december.json").read_text())
        assert december=={k:v for k,v in stored.items() if k not in ("all_links","sensitivity")}
        wanted, _ = audit()
        assert json.loads(helix) == {
            k: v for k, v in wanted.items() if k not in ("boundaries", "sensitivity")
        }
        subprocess.run(
            [sys.executable, "six_headers.py", "chain.bin"],
            cwd=tmp,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        target.write_bytes(dest.read_bytes())
    print("Checked", name, target.stat().st_size, sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--original-only", action="store_true")
    build(not parser.parse_args().original_only)
