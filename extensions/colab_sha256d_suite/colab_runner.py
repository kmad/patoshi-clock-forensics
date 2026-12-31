#!/usr/bin/env python3
"""
Timeout-protected Colab CLI wrapper & 60s atomic-sync loop for the Patoshi SHA-256d GPU suite.
Enforces:
  - Hard 75s timeout on every colab network call (Rule 7)
  - Retries on transient CLI/network timeouts
  - 60s atomic sync to local disk (tmp -> parse & verify non-decreasing count -> os.replace) (Rule 6)
  - Progress verification via remote wc -l, exit.code, nvidia-smi, log tail, and local size/count (Rule 8)
  - NEVER calls colab stop! Stopping is strictly manual after local verify_and_analyze.py passes (Rule 9).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

COLAB_BIN = os.environ.get("COLAB_BIN", "colab")
DEFAULT_TIMEOUT = 75
SESSION_NAME = "patoshi-sha256d"
REMOTE_DIR = "/content/patoshi_gpu"


def run_colab(args: list[str], timeout: int = DEFAULT_TIMEOUT, stdin_text: str | None = None, retries: int = 3) -> subprocess.CompletedProcess[str]:
    cmd = [COLAB_BIN] + args
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            res = subprocess.run(
                cmd,
                input=stdin_text,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            if res.returncode == 0:
                return res
            last_err = RuntimeError(
                f"colab {' '.join(args)} exited {res.returncode}: stdout={res.stdout[-400:]!r} stderr={res.stderr[-400:]!r}"
            )
        except subprocess.TimeoutExpired as exc:
            last_err = exc
            print(f"[colab_runner] TIMEOUT ({timeout}s) on attempt {attempt}/{retries}: {' '.join(args)}", file=sys.stderr, flush=True)
        if attempt < retries:
            time.sleep(3 * attempt)
    raise RuntimeError(f"colab command failed after {retries} attempts: {last_err}")


def count_valid_jsonl(path: Path) -> tuple[int, int, int]:
    """Return (valid_unique_task_ids, total_nonempty_lines, bad_lines)."""
    if not path.exists():
        return 0, 0, 0
    seen: set[str] = set()
    total = 0
    bad = 0
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            total += 1
            try:
                obj = json.loads(line)
                tid = obj.get("task_id")
                if isinstance(tid, str) and tid:
                    seen.add(tid)
                else:
                    bad += 1
            except json.JSONDecodeError:
                bad += 1
    return len(seen), total, bad


def atomic_sync_results(session: str, remote_path: str, local_path: Path) -> tuple[int, int, bool]:
    """
    Download remote_path to local_path.tmp, validate JSONL, and atomically swap ONLY if
    valid unique count >= existing local valid unique count (Rule 6).
    Returns (local_valid_before, local_valid_after, swapped).
    """
    before_valid, _, _ = count_valid_jsonl(local_path)
    tmp_path = local_path.with_name(local_path.name + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    run_colab(["download", "-s", session, remote_path, str(tmp_path)], timeout=75, retries=3)

    if not tmp_path.exists():
        print("[sync] WARNING: download produced no tmp file; keeping existing local file.", file=sys.stderr, flush=True)
        return before_valid, before_valid, False

    # Filter out at most a single trailing in-flight partial line if writer was mid-flush,
    # while checking strict validity of all complete lines!
    lines = tmp_path.read_text(encoding="utf-8", errors="replace").splitlines()
    clean_lines: list[str] = []
    seen: set[str] = set()
    bad_mid = 0
    for idx, raw in enumerate(lines):
        s = raw.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
            tid = obj.get("task_id")
            if isinstance(tid, str) and tid and tid not in seen:
                seen.add(tid)
                clean_lines.append(s)
            else:
                if idx < len(lines) - 1:
                    bad_mid += 1
        except json.JSONDecodeError:
            if idx < len(lines) - 1:
                bad_mid += 1
            # Last line might be mid-write on remote VM; skip partial tail cleanly!

    new_valid = len(seen)
    if bad_mid > 0:
        print(f"[sync] WARNING: {bad_mid} corrupt mid-file lines detected in downloaded tmp!", file=sys.stderr, flush=True)

    if new_valid < before_valid:
        print(
            f"[sync] REFUSING shrink swap: downloaded valid={new_valid} < existing local={before_valid}!",
            file=sys.stderr,
            flush=True,
        )
        tmp_path.unlink(missing_ok=True)
        return before_valid, before_valid, False

    # Write clean validated lines to tmp2 and atomically swap
    clean_tmp = local_path.with_name(local_path.name + ".swap_tmp")
    clean_tmp.write_text(("\n".join(clean_lines) + "\n") if clean_lines else "", encoding="utf-8")
    os.replace(clean_tmp, local_path)
    tmp_path.unlink(missing_ok=True)
    return before_valid, new_valid, True


def check_remote_status(session: str, remote_results: str, pid_file: str, exit_file: str, log_file: str) -> dict:
    py_probe = f"""
import json, os, subprocess
def rd(p):
    return open(p).read().strip() if os.path.exists(p) else None
res_lines = 0
res_bytes = 0
if os.path.exists({remote_results!r}):
    res_bytes = os.path.getsize({remote_results!r})
    with open({remote_results!r}, 'rb') as f:
        res_lines = sum(1 for _ in f)
pid_s = rd({pid_file!r})
alive = False
if pid_s and pid_s.isdigit():
    try:
        os.kill(int(pid_s), 0)
        alive = True
    except OSError:
        alive = False
exit_s = rd({exit_file!r})
tail = []
if os.path.exists({log_file!r}):
    tail = open({log_file!r}, errors='replace').read().splitlines()[-6:]
gpu = ""
try:
    gpu = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw", "--format=csv,noheader"],
        text=True, timeout=10
    ).strip()
except Exception as e:
    gpu = f"err:{{e}}"
print("PROBE_JSON:" + json.dumps({{
    "remote_lines": res_lines,
    "remote_bytes": res_bytes,
    "pid": pid_s,
    "alive": alive,
    "exit_code": exit_s,
    "gpu": gpu,
    "log_tail": tail,
}}))
"""
    res = run_colab(["exec", "-s", session, "--timeout", "45"], timeout=75, stdin_text=py_probe, retries=3)
    for line in res.stdout.splitlines():
        if line.startswith("PROBE_JSON:"):
            return json.loads(line[len("PROBE_JSON:"):])
    raise RuntimeError(f"Could not parse PROBE_JSON from stdout={res.stdout!r} stderr={res.stderr!r}")


def cmd_watch(args: argparse.Namespace) -> None:
    local_results = Path(args.local_out)
    local_log = Path(args.sync_log)
    start_ts = time.time()
    last_progress_ts = start_ts
    last_remote_lines = -1

    def log(msg: str) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line, flush=True)
        with local_log.open("a", encoding="utf-8") as lf:
            lf.write(line + "\n")

    log(
        f"Starting watch: session={args.session} target={args.target_records} "
        f"interval={args.interval}s max_wall={args.max_wall_sec}s"
    )

    while True:
        elapsed = time.time() - start_ts
        if elapsed > args.max_wall_sec:
            log(f"WATCHDOG: exceeded max_wall_sec={args.max_wall_sec}s; stopping watch (VM kept alive!).")
            sys.exit(3)

        try:
            st = check_remote_status(
                args.session,
                args.remote_out,
                args.pid_file,
                args.exit_file,
                args.log_file,
            )
        except Exception as exc:
            log(f"PROBE ERROR: {exc}")
            time.sleep(min(20, args.interval))
            continue

        if st["remote_lines"] > last_remote_lines:
            last_remote_lines = st["remote_lines"]
            last_progress_ts = time.time()

        # Sync results to local disk if remote has > 0 bytes
        before_v, after_v, swapped = 0, 0, False
        if st["remote_bytes"] > 0:
            try:
                before_v, after_v, swapped = atomic_sync_results(args.session, args.remote_out, local_results)
            except Exception as exc:
                log(f"SYNC ERROR: {exc}")
        local_bytes = local_results.stat().st_size if local_results.exists() else 0

        tail_short = " | ".join(st["log_tail"][-2:]) if st["log_tail"] else "(empty)"
        log(
            f"elapsed={elapsed:.0f}s remote_lines={st['remote_lines']} ({st['remote_bytes']}B) "
            f"local_valid={after_v} ({local_bytes}B) alive={st['alive']} exit={st['exit_code']} "
            f"gpu=[{st['gpu']}] tail=[{tail_short}]"
        )

        # Check completion
        if st["exit_code"] is not None:
            # Final sync to make sure every last record is pulled!
            try:
                _, after_v, _ = atomic_sync_results(args.session, args.remote_out, local_results)
            except Exception as exc:
                log(f"FINAL SYNC ERROR (KEEPING VM!): {exc}")
                sys.exit(4)
            log(
                f"REMOTE FINISHED: exit_code={st['exit_code']} remote_lines={st['remote_lines']} "
                f"local_valid={after_v} target={args.target_records}"
            )
            if st["exit_code"] != "0":
                log("FATAL: remote process exited non-zero! Keeping VM for diagnosis.")
                sys.exit(5)
            if after_v < args.target_records:
                log(f"FATAL: local_valid={after_v} < target={args.target_records}! Keeping VM for diagnosis.")
                sys.exit(6)
            log("WATCH COMPLETE: all target records synced atomically and exit_code==0.")
            sys.exit(0)

        if not st["alive"] and st["exit_code"] is None:
            log("WARNING: remote pid not alive and no exit_code file yet; retrying once after 5s...")
            time.sleep(5)
            continue

        # Stall watchdog (3 min without line count increase -> alert & exit non-zero, keeping VM!)
        if time.time() - last_progress_ts > args.stall_sec:
            log(f"STALL WATCHDOG: no remote line progress for >{args.stall_sec}s! Keeping VM for diagnosis.")
            sys.exit(7)

        time.sleep(args.interval)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_call = sub.add_parser("call", help="Run a single colab CLI command with hard timeout")
    p_call.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    p_call.add_argument("--retries", type=int, default=2)
    p_call.add_argument("colab_args", nargs=argparse.REMAINDER)

    p_watch = sub.add_parser("watch", help="Poll remote detached job and atomically sync every interval")
    p_watch.add_argument("--session", default=SESSION_NAME)
    p_watch.add_argument("--remote-out", default=f"{REMOTE_DIR}/results.jsonl")
    p_watch.add_argument("--local-out", required=True)
    p_watch.add_argument("--pid-file", required=True)
    p_watch.add_argument("--exit-file", required=True)
    p_watch.add_argument("--log-file", required=True)
    p_watch.add_argument("--sync-log", required=True)
    p_watch.add_argument("--target-records", type=int, required=True)
    p_watch.add_argument("--interval", type=int, default=60)
    p_watch.add_argument("--stall-sec", type=int, default=210)
    p_watch.add_argument("--max-wall-sec", type=int, default=3000)

    args = ap.parse_args()
    if args.cmd == "call":
        cargs = args.colab_args
        if cargs and cargs[0] == "--":
            cargs = cargs[1:]
        stdin_text = None if sys.stdin.isatty() else sys.stdin.read()
        res = run_colab(cargs, timeout=args.timeout, stdin_text=stdin_text, retries=args.retries)
        if res.stdout:
            sys.stdout.write(res.stdout)
        if res.stderr:
            sys.stderr.write(res.stderr)
    elif args.cmd == "watch":
        cmd_watch(args)


if __name__ == "__main__":
    main()
