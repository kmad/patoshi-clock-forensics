"""Regenerate numeric artifacts from pinned inputs in a scratch workspace.

No network access. The original workspace is never used as an output path
except for the final digest report. By default the saved enumeration records
are inputs. --enumerate runs all four costly CPU searches in the scratch
directory. The OpenSSL spot checks have a separate rerun command.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
from shutil import copy2, copytree, ignore_patterns
from importlib.metadata import version
import json
import argparse
import os
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def run(full=True, enumerate_searches=False):
    if not __debug__:
        raise SystemExit("Assertions must be enabled.")
    with TemporaryDirectory(prefix="patoshi-verify-") as tmp:
        d = Path(tmp)
        copytree(ROOT / "src", d / "src", ignore=ignore_patterns("__pycache__"))
        copytree(ROOT / "data", d / "data")
        (d / "results").mkdir()
        (d / "review").mkdir()
        for pat in ["*.py", "clock_plan.csv", "twin_plan.csv", "*PROTOCOL.md"]:
            for f in (ROOT / "review").glob(pat):
                copy2(f, d / "review" / f.name)

        def command(*args):
            start = time.monotonic()
            p = subprocess.run(
                args, cwd=d, env=dict(os.environ, MPLCONFIGDIR=str(d / "mpl")), capture_output=True
            )
            print(" ".join(args[1:]), p.returncode, f"{time.monotonic() - start:.1f} s", flush=True)
            if p.returncode != 0:
                print(p.stdout.decode()[-1000:], p.stderr.decode()[-2000:], file=sys.stderr)
                p.check_returncode()
            return p.stdout

        def py(script, *args):
            return command(sys.executable, script, *args)

        py("src/acquire.py")
        (d / "results" / "verification.txt").write_bytes(py("src/verify.py"))
        if enumerate_searches:
            command(
                "clang",
                "-O3",
                "-mcpu=native",
                "-shared",
                "-fPIC",
                "src/historical.c",
                "-o",
                "historical.so",
            )
            py("src/replay.py", "primary")
            py("src/replicate.py")
            if full:
                py("review/clock_check.py", "run")
        else:
            for f in ["results/primary.jsonl", "results/replication.jsonl"] + (
                ["review/clock.jsonl", "review/helix_replay.jsonl"] if full else []
            ):
                copy2(ROOT / f, d / f)
        for task in [
            "timing",
            "peers",
            "lanes",
            "helix",
            "helix_check",
            "extension",
            "pizza",
            "recurrence",
            "evidence",
        ]:
            py(f"src/{task}.py")
        if full:
            py("review/clock_check.py", "analyze")
            # The double-helix sampling check needs the regenerated graph.
            py("review/twin.py", "run" if enumerate_searches else "analyze")
        py("review/audit_replay.py", "--write", *(() if full else ("--original-only",)))
        for task in ["helix_audit", "ledger", "time_checks", "sensitivity", "robustness",
                     "label_review", "december", "path_checks"]:
            py(f"review/{task}.py")
        checks = {}
        unmatched = []
        for folder in ["results", "review"]:
            for f in sorted((d / folder).iterdir()):
                if f.suffix not in {".csv", ".json", ".txt", ".jsonl"} or f.name in {
                    "clock_plan.csv",
                    "twin_plan.csv",
                }:
                    continue
                if f.suffix == ".jsonl" and not enumerate_searches:
                    continue
                key = str(f.relative_to(d))
                a = sha256(f.read_bytes()).hexdigest()
                b = (
                    sha256((ROOT / key).read_bytes()).hexdigest()
                    if (ROOT / key).is_file()
                    else None
                )
                if not full and key == "review/audit.json":
                    # The full audit has an additional study. Verify its
                    # original subset without replacing the full report.
                    original = json.loads((ROOT / key).read_text())
                    original.pop("clock", None)
                    b = sha256((json.dumps(original, indent=2) + "\n").encode()).hexdigest()
                checks[key] = a
                if a != b:
                    unmatched.append(key)
        result = dict(
            enumerated=enumerate_searches,
            include_followup=full,
            files=len(checks),
            different=unmatched,
            versions={m: version(m) for m in ["numpy", "scipy", "pandas", "matplotlib"]},
            sha256=checks,
        )
        print("Artifacts", len(checks), "changed", unmatched)
        if not unmatched:
            destination = (
                ROOT / "review" / ("reproduction.json" if full else "reproduction_original.json")
            )
            destination.write_text(json.dumps(result, indent=2) + "\n")
        if unmatched:
            raise SystemExit("Some artifacts differ. See the list above.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--original-only", action="store_true")
    parser.add_argument(
        "--enumerate",
        action="store_true",
        help="Repeat the costly historical enumerations from scratch on ARM64 with SHA-2 support.",
    )
    args = parser.parse_args()
    run(not args.original_only, args.enumerate)
