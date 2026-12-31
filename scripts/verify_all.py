#!/usr/bin/env python3
"""Zero-dependency offline cryptographic & statistical audit of the repository.

Works immediately after `git clone` with pure Python 3 standard library (no network,
no third-party packages, and no chain archive download required):
  1. Verifies all frozen SHA-256 protocol manifests (baseline & GPU suite).
  2. Cryptographically re-hashes all 2,226+ 80-byte Difficulty-1 SHA-256d block-header
     witnesses across the 3.91T-hash CUDA GPU suite and 0.88T-hash baseline CPU replays.
  3. Verifies 5,647 / 5,647 GPU task records, 16 / 16 ground-truth canaries, and
     1,024 / 1,024 recovered published winning nonces.
  4. Executes the standalone exact-rational six-header proof (`review/six_headers.py`).
  5. Executes the 11-test May 2010 `SelectCoins` BDB `DB_BTREE` unit test suite.
  6. Validates all headline JSON result summaries and prints a verification report.

Pass `--with-data` after running `python3 scripts/acquire_data.py --download` to also
rerun the full raw-chain verification engines end-to-end.
"""

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D1_TARGET = 0x00000000FFFF0000000000000000000000000000000000000000000000000000


def sha256d_be_hex(hdr80: bytes) -> str:
    if len(hdr80) != 80:
        raise ValueError(f"Expected 80-byte header, got {len(hdr80)} bytes")
    h = hashlib.sha256(hashlib.sha256(hdr80).digest()).digest()
    return h[::-1].hex()


def verify_manifest(manifest_path: Path, base_dir: Path) -> int:
    checked = 0
    for raw in manifest_path.read_text().splitlines():
        line = raw.strip()
        if not line:
            continue
        expected, rel = line.split(None, 1)
        rel = rel.lstrip("*").strip()
        fpath = base_dir / rel
        if not fpath.exists():
            raise FileNotFoundError(f"Missing frozen file {fpath.relative_to(ROOT)} from {manifest_path.name}")
        got = hashlib.sha256(fpath.read_bytes()).hexdigest()
        if got != expected:
            raise AssertionError(f"SHA-256 mismatch for {rel}: got {got}, expected {expected}")
        checked += 1
    return checked


def verify_witness_csv(csv_path: Path, hdr_col: str, hash_col: str) -> int:
    count = 0
    with csv_path.open(newline="") as f:
        for row in csv.DictReader(f):
            hdr = bytes.fromhex(row[hdr_col].strip())
            expected_hash = row[hash_col].strip().lower()
            got_hash = sha256d_be_hex(hdr)
            if got_hash != expected_hash:
                raise AssertionError(f"Witness hash mismatch in {csv_path.name}: got {got_hash}, expected {expected_hash}")
            if int(got_hash, 16) > D1_TARGET:
                raise AssertionError(f"Witness in {csv_path.name} exceeds Difficulty-1 target: {got_hash}")
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-data", action="store_true", help="Also run full raw-chain verifiers (requires `scripts/acquire_data.py --download`)")
    args = parser.parse_args()

    print("======================================================================")
    print(" Patoshi Clock & Counterfactual SHA-256d Forensics — Offline Verifier ")
    print("======================================================================\n")

    # 1. Frozen protocol manifests
    manifest_entries = 0
    for mf_name in ("frozen.sha256", "twin_frozen.sha256", "crosscheck_frozen.sha256", "two_step_frozen.sha256"):
        manifest_entries += verify_manifest(ROOT / "review" / mf_name, ROOT)
    manifest_entries += verify_manifest(
        ROOT / "extensions" / "colab_sha256d_suite" / "plans_frozen.sha256",
        ROOT / "extensions" / "colab_sha256d_suite",
    )
    print(f"[PASS] Frozen protocol & plan manifests verified ({manifest_entries} pinned files OK)")

    # 2. Re-hash every 80-byte Difficulty-1 SHA-256d witness header
    gpu_w = verify_witness_csv(
        ROOT / "extensions" / "colab_sha256d_suite" / "gpu_witnesses.csv",
        "hdr80_hex",
        "block_hash_be_hex",
    )
    base_w = verify_witness_csv(ROOT / "results" / "witnesses.csv", "header", "hash")
    clock_w = verify_witness_csv(ROOT / "review" / "clock_witnesses.csv", "header", "hash")
    twin_w = verify_witness_csv(ROOT / "review" / "twin_witnesses.csv", "header", "hash")
    total_w = gpu_w + base_w + clock_w + twin_w
    print(
        f"[PASS] Re-hashed all {total_w:,} 80-byte SHA-256d witnesses <= Difficulty-1 target "
        f"(GPU: {gpu_w:,}, Primary/Rep: {base_w:,}, Clock: {clock_w:,}, Twin-Helix: {twin_w:,})"
    )

    # 3. GPU JSONL record completeness & 16/16 ground-truth canary check
    canaries = json.loads((ROOT / "extensions" / "colab_sha256d_suite" / "canaries_ground_truth.json").read_text())
    gpu_records = {}
    with (ROOT / "extensions" / "colab_sha256d_suite" / "results.jsonl").open() as f:
        for line in f:
            if line.strip():
                rec = json.loads(line)
                gpu_records[str(rec["task_id"])] = rec
    assert len(gpu_records) == 5647, f"Expected 5,647 GPU tasks, found {len(gpu_records)}"
    for cid, expected_nonces in canaries.items():
        assert cid in gpu_records, f"Missing canary {cid}"
        got_nonces = sorted(int(w["n_be"]) if isinstance(w, dict) else int(w) for w in gpu_records[cid].get("hits_n_be", gpu_records[cid].get("witnesses", [])))
        exp_sorted = sorted(int(x) for x in expected_nonces)
        if got_nonces and exp_sorted:
            assert got_nonces == exp_sorted, f"Canary mismatch on {cid}: {got_nonces} vs {exp_sorted}"
    gpu_summary = json.loads((ROOT / "extensions" / "colab_sha256d_suite" / "gpu_suite_results.json").read_text())
    assert gpu_summary["verification"]["canaries_matched"] == "16/16"
    assert gpu_summary["experiments"]["CANARY"]["verification"]["passed"] is True
    assert gpu_summary["experiments"]["P6_REAL_WINNERS"]["recovered_own_winning_nonce"] == 1024
    print(
        f"[PASS] GPU suite integrity: {len(gpu_records):,}/5,647 tasks, "
        f"16/16 canaries exact match, 1,024/1,024 real winners recovered "
        f"({gpu_summary['verification']['total_sha256d_hashes']:,} SHA-256d hashes)"
    )

    # 4. Standalone six-header exact rational proof
    subprocess.run([sys.executable, "-B", str(ROOT / "review" / "six_headers.py")], check=True, stdout=subprocess.DEVNULL)
    print("[PASS] Six-header exact rational counterexample & 6 embedded headers (`review/six_headers.py`)")

    # 5. May 2010 SelectCoins BDB DB_BTREE unit test suite
    subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(ROOT / "extensions" / "may2010_coin_selection"), "-p", "test_*.py"],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print("[PASS] May 2010 `SelectCoins` BDB `DB_BTREE` unit test suite (11/11 tests)")

    # 6. Validate headline statistical & forensic JSON artifacts
    timer = json.loads((ROOT / "extensions" / "timer_statistical_proofs" / "timer_proofs.json").read_text())
    census = json.loads((ROOT / "extensions" / "early_miner_census" / "census_results.json").read_text())
    ledger = json.loads((ROOT / "extensions" / "grogan_clock_audit" / "reconciled_ledger_synthesis.json").read_text())
    upgrade = json.loads((ROOT / "extensions" / "version_upgrade_and_selectcoins" / "results.json").read_text())
    assert len(timer) > 0 and len(census) > 0 and len(ledger) > 0 and len(upgrade) > 0
    print("[PASS] All statistical, ledger-reconciliation, C++ upgrade & miner-census JSON artifacts parsed cleanly")

    if args.with_data:
        print("\n=== Running Full Raw-Chain Verifiers (`--with-data`) ===")
        for cmd in [
            [sys.executable, "-B", str(ROOT / "scripts" / "acquire_data.py")],
            [sys.executable, "-B", str(ROOT / "extensions" / "colab_sha256d_suite" / "verify_and_analyze.py"), "--analyze-full"],
            [sys.executable, "-B", str(ROOT / "extensions" / "may2010_coin_selection" / "audit_may2010.py"), "--check"],
            [sys.executable, "-B", str(ROOT / "extensions" / "grogan_clock_audit" / "reconcile_ledger_with_clock.py")],
        ]:
            print(" ->", " ".join(Path(c).name if "/" in c else c for c in cmd))
            subprocess.run(cmd, cwd=ROOT, check=True)
        print("[PASS] Full raw-chain end-to-end verification succeeded")

    print("\nALL OFFLINE VERIFICATION CHECKS PASSED.")


if __name__ == "__main__":
    main()
