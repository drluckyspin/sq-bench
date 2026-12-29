"""Timestamped progress output, shared by every step.

bench/__main__.py copies all output to run.log in the results directory, so tail -f follows a run.
"""
import time

EVERY_SECONDS = 15


def log(msg):
    print("%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S%z"), msg), flush=True)


def duration(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return "%dh%02dm%02ds" % (h, m, s) if h else "%dm%02ds" % (m, s) if m else "%ds" % s


class Progress:
    """Logs done / total, rate, time and running counts, at most once per EVERY_SECONDS.

    count() adds to a named tally, such as errors, that is shown in each line.
    """

    def __init__(self, label, total, unit="files", every=EVERY_SECONDS):
        self.label, self.total, self.unit, self.every = label, total, unit, every
        self.done = 0
        self.counts = {}
        self.start = self.last = time.monotonic()

    def count(self, name, n=1):
        self.counts[name] = self.counts.get(name, 0) + n

    def advance(self, n=1):
        """Returns True if a line was logged, so callers can flush their output files too."""
        self.done += n
        now = time.monotonic()
        if self.done < self.total and now - self.last < self.every:
            return False
        self.last = now
        elapsed = max(now - self.start, 1e-9)
        rate = self.done / elapsed
        line = "[%s] %d / %d %s (%.1f%%), %.1f/s, elapsed %s" % (
            self.label, self.done, self.total, self.unit, 100 * self.done / self.total, rate,
            duration(elapsed))
        if self.done < self.total:
            line += ", ETA %s" % duration((self.total - self.done) / rate)
        if self.counts:
            line += " | " + ", ".join("%s: %d" % kv for kv in sorted(self.counts.items()))
        log(line)
        return True
