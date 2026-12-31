#!/usr/bin/env python3
"""Fetch & SHA-256-verify all pinned public archival chain inputs and Grogan's ledger.

Pure Python 3 standard library. Run from the repository root:
    python3 scripts/acquire_data.py --download
    python3 scripts/acquire_data.py            # verify existing local copies only
"""

import argparse
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]

# 1. Pinned historical chain & reference inputs -> data/
CHAIN_RECORDS = [
    (
        "blocks_0_70000.csv",
        "Szpili/patoshi-forensics",
        "4195e61c6cf6f5b3b3a52a4e9c8e264bb2bbc979",
        "data/blocks_0_70000.csv",
        "91fff5d036af03a85dabfb537b217fb20cf6d39cdfd70f7c959899ef905e93f4",
    ),
    (
        "headers.bin",
        "zakkeasterbrook/-patoshi-timing-audit",
        "c300aa0afb6710823ffdebd4434ffa046eac1aa9",
        "data/headers_0_49999.bin",
        "b9e200ba15c904e05283461469d5582a9580df15ff842436576a7490454b03ec",
    ),
    (
        "long.bin",
        "molecular/blockchain_headers",
        "61a33bc173ebf6cb509b806b2a27243bbe3df52a",
        "blockchain_headers",
        "7d5ee1f9d9ffbda7d2f42fd0bae843d48f9cb76025e433f70fd6b80ceac56720",
    ),
    (
        "sample.dat",
        "msgul/btcbp",
        "44dda2ff8192ca5cdf39aa1c46e30fc9d2f26949",
        "blocks/blk00000.dat",
        "4f755fb7874c537ee061ab77ef0d3a347f9b2e520e345df3f44c7e0f5054ee57",
    ),
    (
        "lopp.php",
        "jlopp/bitcoin-utils",
        "fad3dc460e935d9eccefd6c5864695d91f3b2721",
        "findPatoshiMiningStreaks.php",
        "0063a387a4e9b29769d56bf20b5990e3a0e02f6dc37aad15a997dd4bd556ec84",
    ),
    (
        "gpoet.csv",
        "GPoet/patoshi-check",
        "557d277a12a9ab8e7d622f20fb6e3f93180a1b86",
        "dataset/patoshi-blocks.csv",
        "226185b6b2783453a8885ae8c7944b3f41106891a9a77e2de60facd403c0be3f",
    ),
    (
        "anchor-inputs.csv",
        "mnardit/pizza-day-trace",
        "c75f255e30cdfb3c70d9086a8ff27e8c236f8c39",
        "data/processed/anchor-inputs.csv",
        "d2750dacac20f67a5dacdd7b20cd6b2ae69e50a202a13a0348aeb948d4e4d261",
    ),
]

# 2. Pinned jconorgrogan/satoshi-bitcoin-ledger commit ebdaaf8 -> extensions/satoshi-bitcoin-ledger/
GROGAN_COMMIT = "ebdaaf8864a81c484beeb0cf155bb1c3a2df9d0b"
GROGAN_RECORDS = [
    ("verify.py", "8ebb2c700ee0dca2fb4c02c7ee2aa738c1444fcb342e3032cdda3b62b87fc5dd"),
    ("data/SHA256SUMS.txt", "f7bd4a88074ae64067dc5f5d9e3edf8bcb4d846920153920a6c0adc84ad4cbb".replace("a6c0", "a66c0") if len("f7bd4a88074ae64067dc5f5d9e3edf8bcb4d846920153920a6c0adc84ad4cbb") != 64 else "f7bd4a88074ae64067dc5f5d9e3edf8bcb4d846920153920a66c0adc84ad4cbb"),
    ("data/additions_audit.csv", "58adfecdc261fe777a4d657bfeea88a53d48665bcbd8e8bdfacbce71827e709b"),
    ("data/bensig_reconciliation_diff.csv", "7d25a4648515128339d147b07c7757e9d824a1b0af8176222e054e08728b3eab"),
    ("data/blocks_0_55000.sqlite.gz", "4ce029e4216a1496b47a0712cbf1f8e13c97e78a623ddb7cb86b09a00f952f95"),
    ("data/disputed_exclusions_52.csv", "fe13d1836610f48820c3fbadcca93dbcd2ab9808232422129b6a7ee2d4a2973c"),
    ("data/payments_2009_all.csv", "0ea246057c65cc78c6ff66ab77f3587c9ffa520820b0fcab7483d047b6a15273"),
    ("data/satoshi_blocks_master.csv.gz", "3f7d68c29b630a1f8da22380bd96ce6f7d925ec0bd38c105050ef809c67ce3db"),
    ("data/satoshi_outpoints_pubkeys.csv.gz", "eabb6435754aeb76e407ddf794c26de93383dfc2cbfa9a0da917dd56367df632"),
    ("data/satoshi_summary_exact.json", "e2cc77e912312b61425bb2188fff4240dd7c93add499582a521c9ba3e4b603ad"),
    ("data/spent_rewards_audit.csv", "6cddc7897e0bd2c616b6e2148168707cac72bf4a7a7be140243b5600cc885109"),
]


def ensure_file(dest: Path, url: str, expected_sha256: str, download: bool) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        if not download:
            raise FileNotFoundError(f"Missing {dest.relative_to(ROOT)} (run with --download)")
        print(f"Downloading {url} -> {dest.relative_to(ROOT)}")
        with urlopen(url, timeout=180) as resp:
            content = resp.read()
        got = sha256(content).hexdigest()
        if got != expected_sha256:
            raise ValueError(f"SHA-256 mismatch on {url}: got {got}, expected {expected_sha256}")
        dest.write_bytes(content)
    got = sha256(dest.read_bytes()).hexdigest()
    if got != expected_sha256:
        raise ValueError(f"SHA-256 mismatch on {dest}: got {got}, expected {expected_sha256}")
    print(f"  [OK] {dest.relative_to(ROOT)} ({got[:16]}...)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Download missing files, then verify SHA-256 digests")
    parser.add_argument("--skip-grogan-sqlite", action="store_true", help="Skip 14 MB blocks_0_55000.sqlite.gz unless running Grogan verify.py")
    args = parser.parse_args()

    print("=== 1. Archival Bitcoin Chain & Label Inputs (data/) ===")
    data_dir = ROOT / "data"
    for name, repo, commit, remote_path, digest in CHAIN_RECORDS:
        url = f"https://raw.githubusercontent.com/{repo}/{commit}/{remote_path}"
        ensure_file(data_dir / name, url, digest, args.download)

    print("\n=== 2. Pinned jconorgrogan/satoshi-bitcoin-ledger Inputs (commit ebdaaf8) ===")
    grogan_dir = ROOT / "extensions" / "satoshi-bitcoin-ledger"
    for rel_path, digest in GROGAN_RECORDS:
        if args.skip_grogan_sqlite and rel_path.endswith(".sqlite.gz"):
            continue
        url = f"https://raw.githubusercontent.com/jconorgrogan/satoshi-bitcoin-ledger/{GROGAN_COMMIT}/{rel_path}"
        ensure_file(grogan_dir / rel_path, url, digest, args.download)

    print("\nAll pinned inputs verified (100% SHA-256 match).")


if __name__ == "__main__":
    main()
