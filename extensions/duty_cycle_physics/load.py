"""Read-only access to repo data. Run with `python -B` so nothing is written outside this folder."""

import os, sys

for v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[v] = '1'
sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from common import h, t, e, n, d, lane, lopp, W  # noqa: E402,F401
from timing import intervals, select, epochs  # noqa: E402,F401
