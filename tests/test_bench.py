"""Unit tests that need no network and no sq. `make selftest` covers the real tools."""
import contextlib
import gzip
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bench import compare, config, fetch_datagov, fetch_sq, make_pairs, run_detect


class TempDirTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class Settings(TempDirTest):
    def write(self, name, text):
        path = self.dir / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        return path

    def test_priority(self):
        self.write("config/bench.env", "A=base\nB=base\nC=base\nD=base\n")
        self.write("config/quick.env", "B=quick\nC=quick\n")
        self.write(".env", "B=mine\nC=mine\nD=mine\n")
        got = config.load_settings(self.dir, {"BENCH_PROFILE": "quick", "C": "cli", "OTHER": "x"})
        self.assertEqual(got, {"A": ("base", "config/bench.env"), "B": ("quick", "config/quick.env"),
                               "C": ("cli", "environment"), "D": ("mine", ".env")})

    def test_values(self):
        path = self.write("x.env", "# note\nA=wiki datagov\nB= 'a # b' \nC=4  # four\nD=\nE=# none\nF=a#b\n")
        self.assertEqual(config.parse_env(path), {"A": "wiki datagov", "B": "a # b", "C": "4", "D": "",
                                                  "E": "", "F": "a#b"})

    def test_quoted_value_then_comment(self):
        path = self.write("x.env", """A="a # b"  # it's "c"\nB='/my dir/sq' # mine\nC="" # none\n""")
        self.assertEqual(config.parse_env(path), {"A": "a # b", "B": "/my dir/sq", "C": ""})

    def test_mistakes_are_errors(self):
        for text in ("JOBZ=4\n", "JOBS 4\n", "export JOBS=4\n"):
            with self.subTest(text), self.assertRaises(SystemExit):
                config.parse_env(self.write("x.env", text), allowed=["JOBS"])

    def test_example_names_are_real(self):
        """Every setting shown in .env.example exists."""
        lines = (config.ROOT / ".env.example").read_text().splitlines()
        shown = "\n".join(ln[2:] for ln in lines if ln.startswith("# ") and "=" in ln.split()[1])
        path = self.write("x.env", shown)
        self.assertTrue(config.parse_env(path, allowed=config.parse_env(config.ROOT / "config/bench.env")))


class FetchSq(TempDirTest):
    def test_asset_name(self):
        self.assertEqual(fetch_sq.asset_name("0.60.0", "Darwin", "arm64"), "sq-0.60.0-macos-arm64.tar.gz")
        self.assertEqual(fetch_sq.asset_name("0.60.0", "Linux", "x86_64"), "sq-0.60.0-linux-amd64.tar.gz")

    def test_wrong_checksum_is_refused(self):
        files = {"checksums.txt": b"%s  sq-1.0.0-linux-amd64.tar.gz\n" % (b"0" * 64),
                 "sq-1.0.0-linux-amd64.tar.gz": b"tampered"}
        with mock.patch.object(fetch_sq, "ROOT", self.dir), \
                mock.patch.object(fetch_sq, "get", lambda url: files[url.rsplit("/", 1)[1]]), \
                mock.patch("platform.system", lambda: "Linux"), \
                mock.patch("platform.machine", lambda: "x86_64"), \
                contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(SystemExit, "but the release says"):
            fetch_sq.download("1.0.0")
        self.assertFalse((self.dir / "bin").exists())


class Resume(TempDirTest):
    NOW = dict(sq="v2", sq_sha256="b", duckdb="1", python="3")

    def check(self, before):
        (self.dir / "wiki").mkdir()
        (self.dir / "wiki" / "detections.jsonl").touch()
        if before:
            (self.dir / "versions.json").write_text(json.dumps(before))
        with mock.patch.object(run_detect, "RESULTS", self.dir):
            run_detect.check_same_tools(self.NOW)

    def test_same_tools(self):
        self.check(self.NOW)

    def test_other_sq(self):
        with self.assertRaisesRegex(SystemExit, "sq was v1, now v2"):
            self.check(dict(self.NOW, sq="v1"))

    def test_rebuilt_sq_with_the_same_version(self):
        with self.assertRaisesRegex(SystemExit, "sq_sha256 was a, now b"):
            self.check(dict(self.NOW, sq_sha256="a"))

    def test_unknown_tools(self):
        with self.assertRaisesRegex(SystemExit, "not recorded"):
            self.check(None)


class Compare(TempDirTest):
    def results(self, name, preds, statuses=None):
        d = self.dir / name / "datagov"
        d.mkdir(parents=True)
        text = "".join(json.dumps(dict(id=i, copy="with_header", method="sq", pred=p,
                                       error=None if p is not None else "exit1:x")) + "\n"
                       for i, p in preds.items())
        if name == "base":
            (d / "detections.jsonl.gz").write_bytes(gzip.compress(text.encode()))
        else:
            (d / "detections.jsonl").write_text(text)
        if statuses:
            (d / "fetch_log.csv").write_text("id,url,status\n" + "".join("%s,u,%s\n" % kv
                                                                         for kv in statuses.items()))
        return self.dir / name

    def compare(self, a, b):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = compare.main(a, b)
        return rc, out.getvalue()

    def test_subset_with_same_answers(self):
        rc, out = self.compare(self.results("base", {"a": 1, "b": 0, "c": None}),
                               self.results("new", {"a": 1, "c": None}))
        self.assertEqual(rc, 0)
        self.assertIn("2 copies in both, 0 answers differ", out)

    def test_changed_answer(self):
        rc, out = self.compare(self.results("base", {"a": 1}), self.results("new", {"a": None}))
        self.assertEqual(rc, 1)
        self.assertIn("a (with_header): 1 -> exit1", out)

    def test_changed_file_is_left_out(self):
        rc, out = self.compare(self.results("base", {"a": 1, "b": 1}),
                               self.results("new", {"a": 1, "b": 0}, {"a": "ok", "b": "ok_changed"}))
        self.assertEqual(rc, 0)
        self.assertIn("Left out 1", out)

    def test_nothing_in_common(self):
        rc, _ = self.compare(self.results("base", {"a": 1}), self.results("new", {"b": 1}))
        self.assertEqual(rc, 1)


class DatagovSample(TempDirTest):
    def fetch(self, body, want):
        r = mock.MagicMock(status_code=200)
        r.__enter__.return_value = r
        r.iter_content.return_value = [body]
        with mock.patch.object(fetch_datagov.requests, "get", return_value=r):
            return fetch_datagov.fetch_one("x", "http://x", self.dir, want)[2]

    def test_change_since_pinned_is_flagged(self):
        body = b"a,b\n1,2\n3,4\n5,6\n"
        want = hashlib.sha256(body).hexdigest()
        self.assertEqual(self.fetch(body, want), "ok")
        self.assertEqual(self.fetch(body + b"7,8\n", want), "ok_changed")
        self.assertEqual(self.fetch(body, ""), "ok")

    def test_committed_sample(self):
        """The pinned sample is whole, and every usable file has a checksum."""
        path = config.ROOT / config.parse_env(config.ROOT / "config/bench.env")["DATAGOV_SAMPLE"]
        picked, want = fetch_datagov.pinned_sample(path, 10000)
        self.assertEqual(len(picked), 8506)
        self.assertTrue(all(len(h) == 64 for h in want.values()))


class Pairs(unittest.TestCase):
    def test_removes_whole_records(self):
        lines, ends, _ = make_pairs.split_records('id,note\r\n1,"one\ntwo"\r\n\r\n2,b\r\n3,c\r\n4,d\r\n')
        self.assertEqual("".join(lines[ends[2]:]), "3,c\r\n4,d\r\n")


if __name__ == "__main__":
    unittest.main()
