#!/usr/bin/env python3
"""Cross-check the 0..55000 ledger cohorts across the independent data sources.

Read-only inputs:
  data/blocks_0_70000.csv
  data/lopp.php
  data/gpoet.csv
  results/late_candidates.csv
  review/late_368.csv
  review/path_checks.json
  review/december_blocks.csv
  extensions/satoshi-bitcoin-ledger/data/{satoshi_blocks_master.csv.gz,
      satoshi_summary_exact.json,bensig_reconciliation_diff.csv,
      disputed_exclusions_52.csv,spent_rewards_audit.csv}

Writes only to this directory:
  summary.json
  discrepancies_0_55000.csv
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
REVIEW = ROOT / "review"
GROGAN_DATA = ROOT / "extensions" / "satoshi-bitcoin-ledger" / "data"

START, END = 0, 55000
ALL_HEIGHTS = set(range(START, END + 1))


def as_bool(value: str) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def read_blocks() -> dict[int, dict]:
    path = DATA / "blocks_0_70000.csv"
    rows: dict[int, dict] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            height = int(row["height"])
            if START <= height <= END:
                rows[height] = {
                    "height": height,
                    "time": int(row["time"]),
                    "nonce": int(row["nonce"]),
                    "extranonce": int(row["extranonce"]),
                    "ntx": int(row["ntx"]),
                }
    assert set(rows) == ALL_HEIGHTS, (len(rows), len(ALL_HEIGHTS))
    return rows


def read_lopp() -> set[int]:
    text = (DATA / "lopp.php").read_text(encoding="utf-8")
    match = re.search(r"\$patoshiBlocks = array\(([^)]+)\)", text)
    assert match is not None, "Lopp array not found"
    values = {
        int(token.strip())
        for token in match.group(1).split(",")
        if token.strip()
    }
    return values


def read_gpoet() -> dict[int, dict]:
    path = DATA / "gpoet.csv"
    rows: dict[int, dict] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            height = int(row["height"])
            if START <= height <= END:
                assert height not in rows, f"Duplicate GPoet height {height}"
                rows[height] = {
                    "confidence": row["confidence"].strip(),
                    "attributed": as_bool(row["attributed"]),
                }
    return rows


def read_late_candidates() -> list[dict]:
    path = RESULTS / "late_candidates.csv"
    rows: list[dict] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                {
                    "height": int(row["height"]),
                    "blind": as_bool(row["blind"]),
                    "timed": as_bool(row["timed"]),
                    "lopp": as_bool(row["lopp"]),
                    "spent_by_59571_at": row.get("spent_by_59571_at", ""),
                }
            )
    return rows


def read_late_368() -> set[int]:
    path = REVIEW / "late_368.csv"
    heights: set[int] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            height = int(row["height"])
            assert height not in heights, f"Duplicate late_368 height {height}"
            heights.add(height)
    return heights


def read_path_checks(lopp: set[int]) -> dict:
    raw = json.loads((REVIEW / "path_checks.json").read_text(encoding="utf-8"))
    frame = {height for height in lopp if 27000 <= height <= 32255}
    reconstructed: dict[str, set[int]] = {}
    for mode in ("blind", "timed"):
        item = raw["main"][mode]
        omitted = set(map(int, item["omitted"]))
        added = set(map(int, item["added"]))
        selected = (frame - omitted) | added
        assert len(selected) == int(item["n"])
        assert len(frame & selected) == int(item["intersection"])
        assert selected - frame == added
        assert frame - selected == omitted
        reconstructed[mode] = selected
    return {
        "raw": raw,
        "frame": frame,
        "blind": reconstructed["blind"],
        "timed": reconstructed["timed"],
    }


def read_december_blocks() -> set[int]:
    path = REVIEW / "december_blocks.csv"
    candidates: set[int] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if as_bool(row["candidate"]):
                candidates.add(int(row["height"]))
    return candidates


def read_grogan_master() -> tuple[dict[str, set[int]], dict[str, int]]:
    path = GROGAN_DATA / "satoshi_blocks_master.csv.gz"
    by_label: dict[str, set[int]] = {}
    spent_status_counts: dict[str, int] = {}
    heights: set[int] = set()
    with gzip.open(path, "rt", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            height = int(row["height"])
            assert height not in heights, f"Duplicate master height {height}"
            heights.add(height)
            label = row["label"].strip()
            by_label.setdefault(label, set()).add(height)
            status = row["spent_status"].strip()
            spent_status_counts[status] = spent_status_counts.get(status, 0) + 1
    return by_label, spent_status_counts


def read_atlas_spend_flags() -> tuple[set[int], str, int]:
    path = GROGAN_DATA / "satoshi_summary_exact.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    atlas = document["evidence"]["atlas"]
    assert len(atlas) == 55000 and set(atlas) <= {"0", "1"}
    # verify.py indexes the atlas as flags[height - 1] for heights 1..55000.
    spent = {height for height in range(1, 55001) if atlas[height - 1] == "1"}
    assert 0 not in spent
    return spent, atlas, len(document["evidence"]["verified"])


def read_bensig_diff(grogan_main: set[int]) -> tuple[set[int], set[int], set[int], dict[str, int]]:
    path = GROGAN_DATA / "bensig_reconciliation_diff.csv"
    plus: set[int] = set()
    minus: set[int] = set()
    spring: set[int] = set()
    windows: dict[str, int] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            height = int(row["height"])
            comparison = row["comparison"].strip()
            window = row["window"].strip()
            windows[window] = windows.get(window, 0) + 1
            if comparison == "only_in_ours":
                plus.add(height)
                if window == "late" or height > 49973:
                    spring.add(height)
            elif comparison == "only_in_bensig":
                minus.add(height)
            else:
                raise AssertionError(f"Unexpected comparison {comparison!r}")
    assert len(plus) == 572 and len(minus) == 157
    assert plus <= grogan_main and not (minus & grogan_main)
    bensig = (grogan_main - plus) | minus
    assert len(bensig) == 21953
    assert len(spring) == 350
    assert min(spring) == 50878 and max(spring) == 54316
    return bensig, plus, minus, {"spring": len(spring), **windows}


def read_height_set(path: Path) -> set[int]:
    heights: set[int] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            height = int(row["height"])
            assert height not in heights, f"Duplicate height {height} in {path}"
            heights.add(height)
    return heights


def cohort_record(name: str, heights: set[int], spent: set[int], description: str) -> dict:
    spent_heights = sorted(heights & spent)
    unspendable = 1 if 0 in heights else 0
    unspent = len(heights) - len(spent_heights) - unspendable
    digest = hashlib.sha256(
        ",".join(map(str, sorted(heights))).encode("ascii")
    ).hexdigest()
    return {
        "description": description,
        "n": len(heights),
        "height_min": min(heights) if heights else None,
        "height_max": max(heights) if heights else None,
        "spent_dec2026": len(spent_heights),
        "unspent_dec2026": unspent,
        "unspendable_count": unspendable,
        "spent_rate_pct": round(100.0 * len(spent_heights) / len(heights), 6)
        if heights
        else 0.0,
        "spent_heights_dec2026": spent_heights,
        "height_list_sha256": digest,
    }


def counts_for_pair(a: set[int], b: set[int], spent: set[int]) -> dict:
    inter = a & b
    sym = a ^ b
    a_only = a - b
    b_only = b - a
    return {
        "n_a": len(a),
        "n_b": len(b),
        "intersection_count": len(inter),
        "union_count": len(a | b),
        "symmetric_difference_count": len(sym),
        "a_only_count": len(a_only),
        "b_only_count": len(b_only),
        "intersection_spent_dec2026_count": len(inter & spent),
        "symmetric_difference_spent_dec2026_count": len(sym & spent),
        "a_only_spent_dec2026_count": len(a_only & spent),
        "b_only_spent_dec2026_count": len(b_only & spent),
    }


def full_comparison(
    a_name: str,
    a: set[int],
    b_name: str,
    b: set[int],
    spent: set[int],
) -> dict:
    inter = a & b
    sym = a ^ b
    a_only = a - b
    b_only = b - a
    record = counts_for_pair(a, b, spent)
    record.update(
        {
            "a": a_name,
            "b": b_name,
            "intersection": sorted(inter),
            "symmetric_difference": sorted(sym),
            "a_only": sorted(a_only),
            "b_only": sorted(b_only),
            "spent_dec2026": {
                "intersection": sorted(inter & spent),
                "symmetric_difference": sorted(sym & spent),
                "a_only": sorted(a_only & spent),
                "b_only": sorted(b_only & spent),
                "intersection_count": len(inter & spent),
                "symmetric_difference_count": len(sym & spent),
                "a_only_count": len(a_only & spent),
                "b_only_count": len(b_only & spent),
            },
        }
    )
    return record


def main() -> None:
    blocks = read_blocks()
    lopp = read_lopp()
    gpoet = read_gpoet()
    late_candidates = read_late_candidates()
    late_368 = read_late_368()
    path_checks = read_path_checks(lopp)
    december_13 = read_december_blocks()
    grogan_by_label, grogan_spent_status_counts = read_grogan_master()
    spent_dec2026, atlas, verified_spent_count = read_atlas_spend_flags()

    grogan_main = grogan_by_label.get("PATOSHI_HIGH", set()) | grogan_by_label.get(
        "PATOSHI_MED", set()
    )
    grogan_borderline = grogan_by_label.get("BORDERLINE", set())
    grogan_genesis = grogan_by_label.get("GENESIS", set())
    grogan_ledger = set().union(*grogan_by_label.values())
    assert len(grogan_main) == 22368
    assert len(grogan_borderline) == 61
    assert len(grogan_genesis) == 1
    assert len(grogan_ledger) == 22430

    bensig, bensig_plus, bensig_minus, bensig_windows = read_bensig_diff(grogan_main)
    spring_350 = {
        height
        for height in bensig_plus
        if height > 49973
    }
    disputed_52 = read_height_set(GROGAN_DATA / "disputed_exclusions_52.csv")
    spent_audit_58 = read_height_set(GROGAN_DATA / "spent_rewards_audit.csv")
    assert len(disputed_52) == 52 and len(spent_audit_58) == 58

    # Independent consistency checks.
    assert lopp == bensig, (len(lopp - bensig), len(bensig - lopp))
    assert spent_audit_58 <= spent_dec2026
    assert not (disputed_52 & spent_dec2026)
    master_spent = set()
    # Re-read the master spend status for the ledger rows.
    with gzip.open(
        GROGAN_DATA / "satoshi_blocks_master.csv.gz", "rt", newline="", encoding="utf-8"
    ) as handle:
        for row in csv.DictReader(handle):
            if row["spent_status"].strip() == "spent":
                master_spent.add(int(row["height"]))
    assert master_spent == (grogan_ledger & spent_dec2026)
    assert len(master_spent) == 43

    # Late cohorts.
    late_blind_all = {row["height"] for row in late_candidates if row["blind"]}
    late_timed_all = {row["height"] for row in late_candidates if row["timed"]}
    late_blind_371 = {h for h in late_blind_all if h >= 50000}
    late_timed_368 = {h for h in late_timed_all if h >= 50000}
    assert len(late_blind_371) == 371
    assert len(late_timed_368) == 368
    assert late_timed_368 == late_368
    assert len(late_blind_all) == 441 and len(late_timed_all) == 438

    # GPoet cohorts within 0..55000.
    gpoet_high = {
        h for h, item in gpoet.items() if item["confidence"] == "high"
    }
    gpoet_medium = {
        h for h, item in gpoet.items() if item["confidence"] == "medium"
    }
    gpoet_borderline = {
        h for h, item in gpoet.items() if item["confidence"] == "borderline"
    }
    gpoet_attributed = {h for h, item in gpoet.items() if item["attributed"]}
    assert gpoet_attributed == (gpoet_high | gpoet_medium)
    gpoet_all = set(gpoet)

    # Range-restricted cohorts used for the 27000..32255 and spring checks.
    lopp_27000_32255 = {h for h in lopp if 27000 <= h <= 32255}
    grogan_main_27000_32255 = {h for h in grogan_main if 27000 <= h <= 32255}
    grogan_ledger_27000_32255 = {h for h in grogan_ledger if 27000 <= h <= 32255}
    path_blind = path_checks["blind"]
    path_timed = path_checks["timed"]
    assert path_checks["frame"] == lopp_27000_32255
    assert len(path_blind) == 1319 and len(path_timed) == 1315

    cohorts: dict[str, set[int]] = {
        "lopp": lopp,
        "bensig": bensig,
        "grogan_main": grogan_main,
        "grogan_ledger": grogan_ledger,
        "grogan_borderline": grogan_borderline,
        "grogan_genesis": grogan_genesis,
        "grogan_spring_350": spring_350,
        "gpoet_high": gpoet_high,
        "gpoet_medium": gpoet_medium,
        "gpoet_borderline": gpoet_borderline,
        "gpoet_attributed": gpoet_attributed,
        "gpoet_all_0_55000": gpoet_all,
        "late_blind_371": late_blind_371,
        "late_timed_368": late_timed_368,
        "late_blind_49000_55000": late_blind_all,
        "late_timed_49000_55000": late_timed_all,
        "lopp_27000_32255": lopp_27000_32255,
        "grogan_main_27000_32255": grogan_main_27000_32255,
        "grogan_ledger_27000_32255": grogan_ledger_27000_32255,
        "path_blind_27000_32255": path_blind,
        "path_timed_27000_32255": path_timed,
        "december_13": december_13,
        "disputed_exclusions_52": disputed_52,
        "spent_rewards_audit_58": spent_audit_58,
    }

    descriptions = {
        "lopp": "Lopp $patoshiBlocks list from data/lopp.php, heights 0..55000",
        "bensig": "BenSig 21,953 reconstructed as (Grogan HIGH+MED minus 572 additions) plus 157 removals",
        "grogan_main": "Grogan main ledger: satoshi_blocks_master label PATOSHI_HIGH or PATOSHI_MED",
        "grogan_ledger": "All 22,430 rows of satoshi_blocks_master (includes Genesis and 61 borderline)",
        "grogan_borderline": "Grogan BORDERLINE rows (label BORDERLINE)",
        "grogan_genesis": "Grogan GENESIS row (height 0, unspendable)",
        "grogan_spring_350": "Grogan spring 2010 additions: only_in_ours in bensig diff with height > 49973",
        "gpoet_high": "GPoet confidence=high, heights 0..55000",
        "gpoet_medium": "GPoet confidence=medium, heights 0..55000",
        "gpoet_borderline": "GPoet confidence=borderline (attributed=False), heights 0..55000",
        "gpoet_attributed": "GPoet attributed=True (high+medium), heights 0..55000",
        "gpoet_all_0_55000": "All GPoet rows in heights 0..55000 (high+medium+borderline)",
        "late_blind_371": "Timestamp-blind late Patoshi candidates, height >= 50000 (results/late_candidates.csv blind)",
        "late_timed_368": "Timing-assisted late Patoshi candidates, height >= 50000 (review/late_368.csv / late_candidates timed)",
        "late_blind_49000_55000": "All timestamp-blind late candidate rows in late_candidates.csv (49000..55000)",
        "late_timed_49000_55000": "All timing-assisted late candidate rows in late_candidates.csv (49000..55000)",
        "lopp_27000_32255": "Lopp frame restricted to 27000..32255 (path_checks frame)",
        "grogan_main_27000_32255": "Grogan main restricted to 27000..32255",
        "grogan_ledger_27000_32255": "Grogan full ledger restricted to 27000..32255",
        "path_blind_27000_32255": "path_checks.json main.blind reconstructed against Lopp frame 27000..32255",
        "path_timed_27000_32255": "path_checks.json main.timed reconstructed against Lopp frame 27000..32255",
        "december_13": "review/december_blocks.csv candidate=True path (13 heights)",
        "disputed_exclusions_52": "Grogan disputed_exclusions_52.csv",
        "spent_rewards_audit_58": "Grogan spent_rewards_audit.csv (58 rewards in 45 first spends)",
    }
    assert set(cohorts) == set(descriptions)

    cohort_summary = {
        name: cohort_record(name, heights, spent_dec2026, descriptions[name])
        for name, heights in cohorts.items()
    }

    pairwise = {}
    for a_name, b_name in combinations(cohorts, 2):
        pairwise[f"{a_name}__vs__{b_name}"] = counts_for_pair(
            cohorts[a_name], cohorts[b_name], spent_dec2026
        )

    named_pairs = [
        ("lopp", "bensig"),
        ("lopp", "grogan_main"),
        ("bensig", "grogan_main"),
        ("grogan_main", "grogan_ledger"),
        ("gpoet_attributed", "grogan_main"),
        ("gpoet_attributed", "grogan_ledger"),
        ("gpoet_high", "grogan_main"),
        ("gpoet_high", "grogan_ledger"),
        ("gpoet_all_0_55000", "grogan_main"),
        ("gpoet_all_0_55000", "grogan_ledger"),
        ("gpoet_attributed", "lopp"),
        ("late_blind_371", "grogan_spring_350"),
        ("late_timed_368", "grogan_spring_350"),
        ("late_blind_371", "late_timed_368"),
        ("late_blind_371", "grogan_main"),
        ("late_timed_368", "grogan_main"),
        ("grogan_spring_350", "grogan_main"),
        ("path_blind_27000_32255", "grogan_main_27000_32255"),
        ("path_timed_27000_32255", "grogan_main_27000_32255"),
        ("path_blind_27000_32255", "grogan_ledger_27000_32255"),
        ("path_timed_27000_32255", "grogan_ledger_27000_32255"),
        ("path_blind_27000_32255", "path_timed_27000_32255"),
        ("path_blind_27000_32255", "lopp_27000_32255"),
        ("path_timed_27000_32255", "lopp_27000_32255"),
        ("december_13", "grogan_main_27000_32255"),
        ("december_13", "grogan_ledger_27000_32255"),
        ("december_13", "path_blind_27000_32255"),
        ("december_13", "path_timed_27000_32255"),
        ("december_13", "lopp_27000_32255"),
        ("disputed_exclusions_52", "grogan_ledger"),
        ("spent_rewards_audit_58", "grogan_ledger"),
        ("spent_rewards_audit_58", "grogan_main"),
    ]
    comparisons = {}
    for a_name, b_name in named_pairs:
        key = f"{a_name}__vs__{b_name}"
        comparisons[key] = full_comparison(
            a_name, cohorts[a_name], b_name, cohorts[b_name], spent_dec2026
        )

    # Per-height join and discrepancy table for 0..55000.
    primary_names = ["lopp", "bensig", "gpoet_attributed", "grogan_main"]
    flag_names = [
        "lopp",
        "bensig",
        "gpoet_high",
        "gpoet_medium",
        "gpoet_borderline",
        "gpoet_attributed",
        "grogan_main",
        "grogan_borderline",
        "grogan_ledger",
        "grogan_genesis",
        "grogan_spring_350",
        "late_blind_371",
        "late_timed_368",
        "late_blind_49000_55000",
        "late_timed_49000_55000",
        "path_blind_27000_32255",
        "path_timed_27000_32255",
        "december_13",
        "disputed_exclusions_52",
        "spent_rewards_audit_58",
    ]
    fieldnames = [
        "height",
        "time",
        "extranonce",
        "nonce",
        "ntx",
        *[f"in_{name}" for name in flag_names],
        "spent_dec2026",
        "primary_attribution_disagreement",
        "discrepancy",
        "discrepancy_detail",
    ]
    rows_with_any_discrepancy = 0
    rows_with_primary_disagreement = 0
    csv_path = HERE / "discrepancies_0_55000.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for height in range(START, END + 1):
            memberships = {name: height in cohorts[name] for name in flag_names}
            primary_values = {memberships[name] for name in primary_names}
            primary_disagreement = len(primary_values) > 1
            details: list[str] = []
            if primary_disagreement:
                detail = ",".join(
                    f"{name}={'1' if memberships[name] else '0'}"
                    for name in primary_names
                )
                details.append(f"primary_attribution_disagreement[{detail}]")
            if memberships["late_blind_371"] != memberships["late_timed_368"]:
                details.append("late_blind_371!=late_timed_368")
            if memberships["path_blind_27000_32255"] != memberships["path_timed_27000_32255"]:
                details.append("path_blind!=path_timed")
            if memberships["december_13"] and not memberships["lopp"]:
                details.append("december_13_not_in_lopp")
            if memberships["december_13"] and not memberships["grogan_main"]:
                details.append("december_13_not_in_grogan_main")
            if memberships["disputed_exclusions_52"]:
                details.append("disputed_exclusion_52")
            if memberships["spent_rewards_audit_58"] and not memberships["grogan_main"]:
                details.append("spent_audit_58_outside_grogan_main")
            if memberships["grogan_spring_350"] and not memberships["grogan_main"]:
                details.append("spring_350_outside_grogan_main")
            if memberships["path_timed_27000_32255"] and not memberships["grogan_ledger"]:
                details.append("path_timed_not_in_grogan_ledger")
            discrepancy = bool(details)
            if discrepancy:
                rows_with_any_discrepancy += 1
            if primary_disagreement:
                rows_with_primary_disagreement += 1
            row = {
                "height": height,
                "time": blocks[height]["time"],
                "extranonce": blocks[height]["extranonce"],
                "nonce": blocks[height]["nonce"],
                "ntx": blocks[height]["ntx"],
                **{
                    f"in_{name}": 1 if memberships[name] else 0
                    for name in flag_names
                },
                "spent_dec2026": 1 if height in spent_dec2026 else 0,
                "primary_attribution_disagreement": 1 if primary_disagreement else 0,
                "discrepancy": 1 if discrepancy else 0,
                "discrepancy_detail": ";".join(details),
            }
            writer.writerow(row)

    summary = {
        "range": {
            "start_height": START,
            "end_height": END,
            "n_heights": len(ALL_HEIGHTS),
        },
        "sources": {
            "blocks": "data/blocks_0_70000.csv (heights 0..55000 joined; 55001/70001 rows used)",
            "lopp": "data/lopp.php $patoshiBlocks",
            "gpoet": "data/gpoet.csv (rows <= 55000)",
            "late_candidates": "results/late_candidates.csv",
            "late_368": "review/late_368.csv",
            "path_checks": "review/path_checks.json",
            "december_blocks": "review/december_blocks.csv",
            "grogan_master": "extensions/satoshi-bitcoin-ledger/data/satoshi_blocks_master.csv.gz",
            "grogan_summary": "extensions/satoshi-bitcoin-ledger/data/satoshi_summary_exact.json",
            "bensig_diff": "extensions/satoshi-bitcoin-ledger/data/bensig_reconciliation_diff.csv",
            "disputed_exclusions": "extensions/satoshi-bitcoin-ledger/data/disputed_exclusions_52.csv",
            "spent_rewards_audit": "extensions/satoshi-bitcoin-ledger/data/spent_rewards_audit.csv",
        },
        "dec2026_spend_flag_source": {
            "file": "extensions/satoshi-bitcoin-ledger/data/satoshi_summary_exact.json",
            "field": "evidence.atlas",
            "mapping": "height h in 1..55000 -> atlas[h-1] == '1'; height 0 is unspendable",
            "atlas_length": len(atlas),
            "atlas_sha256": hashlib.sha256(atlas.encode("ascii")).hexdigest(),
            "atlas_ones_total": atlas.count("1"),
            "atlas_zeros_total": atlas.count("0"),
            "verified_spent_rows_in_summary": verified_spent_count,
            "master_spent_status_counts": grogan_spent_status_counts,
        },
        "cohorts": cohort_summary,
        "comparisons": comparisons,
        "pairwise_all_cohorts": pairwise,
        "discrepancies_csv": {
            "file": str(csv_path.relative_to(ROOT)),
            "rows_total": len(ALL_HEIGHTS),
            "rows_any_discrepancy": rows_with_any_discrepancy,
            "rows_primary_attribution_disagreement": rows_with_primary_disagreement,
            "columns": fieldnames,
        },
        "checks": {
            "lopp_count": len(lopp),
            "lopp_equals_bensig": lopp == bensig,
            "lopp_vs_bensig_symmetric_difference": len(lopp ^ bensig),
            "bensig_reconstructed_count": len(bensig),
            "bensig_plus_additions": len(bensig_plus),
            "bensig_minus_removals": len(bensig_minus),
            "bensig_windows": bensig_windows,
            "grogan_spring_350_count": len(spring_350),
            "grogan_main_count": len(grogan_main),
            "grogan_ledger_count": len(grogan_ledger),
            "gpoet_rows_0_55000": len(gpoet),
            "late_blind_371_count": len(late_blind_371),
            "late_timed_368_count": len(late_timed_368),
            "late_368_matches_late_candidates_timed_ge_50000": late_timed_368
            == late_368,
            "path_checks_frame_count": len(lopp_27000_32255),
            "path_blind_count": len(path_blind),
            "path_timed_count": len(path_timed),
            "december_candidate_count": len(december_13),
            "disputed_exclusions_52_count": len(disputed_52),
            "spent_rewards_audit_58_count": len(spent_audit_58),
            "master_spent_equals_ledger_atlas_spent": master_spent
            == (grogan_ledger & spent_dec2026),
            "spent_audit_58_all_atlas_spent": spent_audit_58 <= spent_dec2026,
            "disputed_52_none_atlas_spent": not (disputed_52 & spent_dec2026),
        },
    }

    summary_path = HERE / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Compact console report of the exact requested comparisons.
    print(f"wrote {summary_path} ({summary_path.stat().st_size} bytes)")
    print(f"wrote {csv_path} ({csv_path.stat().st_size} bytes)")
    print("\nCohort counts and Dec 2026 spend counts:")
    for name in [
        "lopp",
        "bensig",
        "grogan_main",
        "grogan_ledger",
        "grogan_borderline",
        "grogan_genesis",
        "grogan_spring_350",
        "gpoet_attributed",
        "gpoet_high",
        "gpoet_medium",
        "gpoet_borderline",
        "gpoet_all_0_55000",
        "late_blind_371",
        "late_timed_368",
        "path_blind_27000_32255",
        "path_timed_27000_32255",
        "december_13",
        "disputed_exclusions_52",
        "spent_rewards_audit_58",
    ]:
        c = cohort_summary[name]
        print(
            f"{name:28s} n={c['n']:5d} spent={c['spent_dec2026']:4d} "
            f"unspent={c['unspent_dec2026']:5d}"
        )
    print("\nRequested comparisons (intersection / symdiff / a_only / b_only / spent):")
    for key in [
        "lopp__vs__bensig",
        "gpoet_attributed__vs__grogan_main",
        "gpoet_all_0_55000__vs__grogan_main",
        "gpoet_high__vs__grogan_main",
        "late_timed_368__vs__grogan_spring_350",
        "late_blind_371__vs__grogan_spring_350",
        "late_blind_371__vs__late_timed_368",
        "path_blind_27000_32255__vs__grogan_main_27000_32255",
        "path_timed_27000_32255__vs__grogan_main_27000_32255",
        "path_blind_27000_32255__vs__grogan_ledger_27000_32255",
        "path_timed_27000_32255__vs__grogan_ledger_27000_32255",
        "path_blind_27000_32255__vs__path_timed_27000_32255",
        "december_13__vs__grogan_main_27000_32255",
        "december_13__vs__path_blind_27000_32255",
        "december_13__vs__path_timed_27000_32255",
    ]:
        c = comparisons[key]
        print(
            f"{key}: inter={c['intersection_count']} sym={c['symmetric_difference_count']} "
            f"a_only={c['a_only_count']} b_only={c['b_only_count']} "
            f"inter_spent={c['intersection_spent_dec2026_count']} "
            f"sym_spent={c['symmetric_difference_spent_dec2026_count']} "
            f"a_only_spent={c['a_only_spent_dec2026_count']} "
            f"b_only_spent={c['b_only_spent_dec2026_count']}"
        )
    print(
        f"\nCSV rows={len(ALL_HEIGHTS)} any_discrepancy={rows_with_any_discrepancy} "
        f"primary_disagreement={rows_with_primary_disagreement}"
    )


if __name__ == "__main__":
    main()
