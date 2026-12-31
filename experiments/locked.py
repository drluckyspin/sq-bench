"""Run a command while nothing else uses the benchmark's data folder. `make run-header-training` uses this.

It takes the same lock as `make fetch` and `make run-quick`, because those replace files that the experiments
read, and two runs of the experiments would overwrite each other's.
"""
import subprocess
import sys

from paths import BENCH_DATA

from bench.__main__ import lock


def main(command):
    with lock(BENCH_DATA, "BENCH_DATA") as fd:
        p = subprocess.Popen(command, pass_fds=[fd])   # so that the lock lasts as long as the command
        try:
            return p.wait()
        except KeyboardInterrupt:
            p.wait()
            return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
