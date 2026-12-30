"""Where the benchmark's downloads are, and where the experiments keep theirs."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))   # so that these scripts can import bench

from bench.config import DATA as BENCH_DATA  # noqa: E402

LAB_DATA = BENCH_DATA / "headerlab"
PUBLISHED = ROOT / "results-v0.60.1"   # the same sq version as in headerlab/go.mod
