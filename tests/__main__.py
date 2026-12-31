"""Run the unit tests, with a line per test: python -m tests. `make test` uses this.

The lines look like those of bench/selftest.py, so scripts/colorize.bash colors both the same way.
"""
import sys
import time
import unittest
import warnings
from pathlib import Path


class Result(unittest.TestResult):
    group, groups = None, 0

    def startTest(self, test):
        super().startTest(test)
        self.heading(test)

    def heading(self, test):
        group = type(test).__name__
        if group != self.group:
            self.group = group
            self.groups += 1
            print("%d. %s" % (self.groups, group), flush=True)

    def line(self, status, test, note=""):
        name = getattr(test, "_testMethodName", str(test)).removeprefix("test_").replace("_", " ")
        print("  %-4s %s%s" % (status, name, note), flush=True)

    def addSuccess(self, test):
        super().addSuccess(test)
        self.line("ok", test)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.line("FAIL", test)

    def addError(self, test, err):
        super().addError(test, err)
        self.line("FAIL", test)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err:
            self.line("FAIL", test, " " + subtest._subDescription())

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.line("skip", test, ": " + reason)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        self.line("ok", test)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.line("FAIL", test, ": passed, but is marked as an expected failure")


def main():
    if not sys.warnoptions:
        warnings.simplefilter("default")
    suite = unittest.defaultTestLoader.discover(str(Path(__file__).parent))
    result = Result()
    start = time.monotonic()
    suite.run(result)
    took = time.monotonic() - start
    for test, trace in result.errors + result.failures:
        print("\nFAIL: %s\n%s" % (test, trace.rstrip()))
    failed = len(result.errors) + len(result.failures) + len(result.unexpectedSuccesses)
    print("\nRan %d tests in %.1fs%s" % (result.testsRun, took, ", %d failures" % failed if failed else ""))
    if not result.testsRun:
        sys.exit("ERROR: found no tests")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
