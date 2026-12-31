"""Unit tests that need no network and no sq. `make selftest` covers the real tools."""
import codecs
import contextlib
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from bench import __main__ as cli
from bench import compare, config, fetch_datagov, fetch_sq, make_pairs, run_detect, score

sys.path.append(str(config.ROOT / "experiments"))
import gittables  # noqa: E402
import trim  # noqa: E402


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

    def test_example_matches_the_defaults(self):
        """`make check-env` copies .env.example to .env, so its values mustn't change what's measured."""
        defaults = config.parse_env(config.ROOT / "config/bench.env")
        example = config.parse_env(config.ROOT / ".env.example", allowed=defaults)
        self.assertEqual(example, {k: defaults[k] for k in example})
        self.assertNotIn("SQ_VERSION", example)   # a copy would go stale when the pin moves


class ConfigTable(unittest.TestCase):
    SETTINGS = {"JOBS": ("", ".env"), "SQ_TIMEOUT": ("90", "environment")}
    DEFAULTS = {"JOBS": "", "SQ_TIMEOUT": "60"}

    def test_changed_values_stand_out(self):
        jobs, timeout = cli.config_table(self.SETTINGS, self.DEFAULTS, color=True).splitlines()[:2]
        self.assertNotIn("\033[93m", jobs)
        self.assertIn("\033[93m90", timeout)

    def test_plain_when_not_a_terminal(self):
        table = cli.config_table(self.SETTINGS, self.DEFAULTS, color=False)
        self.assertNotIn("\033", table)
        self.assertEqual(table.split(), ["JOBS", "(blank)", ".env", "SQ_TIMEOUT", "90", "environment"])


class Lock(TempDirTest):
    def lock(self):
        return cli.lock(self.dir, "BENCH_DATA")

    def test_second_run_is_refused_until_the_first_ends(self):
        with self.lock():
            with self.assertRaisesRegex(SystemExit, "another run is using .* set BENCH_DATA"), self.lock():
                pass
        with self.lock():
            pass

    def test_lock_outlives_a_killed_parent(self):
        """A step that's still running keeps the lock."""
        with self.lock() as fd:
            step = subprocess.Popen(["sleep", "60"], pass_fds=(fd,))
        try:
            with self.assertRaises(SystemExit), self.lock():
                pass
        finally:
            step.kill()
            step.wait()
        with self.lock():
            pass


class Unfinished(TempDirTest):
    def test_nothing_to_score_leaves_the_report_alone(self):
        (self.dir / "REPORT.md").write_text("published")
        with mock.patch.object(score, "RESULTS", self.dir), \
                self.assertRaisesRegex(SystemExit, "no detections to score"):
            score.main()
        self.assertEqual((self.dir / "REPORT.md").read_text(), "published")

    def test_report_without_detections_is_not_a_finished_run(self):
        (self.dir / "REPORT.md").touch()
        with mock.patch.object(cli, "run_dir", lambda _: self.dir), \
                self.assertRaisesRegex(SystemExit, "no finished run"):
            cli.snapshot("v1")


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
    NOW = dict(sq="v2", sq_sha256="b", duckdb="1", python="3",
               settings=dict(SQ_TIMEOUT="60", DATAGOV_SAMPLE="s.csv", METHODS="sq"))

    def check(self, before):
        (self.dir / "wiki").mkdir()
        (self.dir / "wiki" / "detections.jsonl").touch()
        if before:
            (self.dir / "versions.json").write_text(json.dumps(before))
        run_detect.check_same_tools(self.dir, self.NOW)

    def test_same_tools(self):
        self.check(self.NOW)

    def test_other_sq(self):
        with self.assertRaisesRegex(SystemExit, "sq was v1, now v2"):
            self.check(dict(self.NOW, sq="v1"))

    def test_rebuilt_sq_with_the_same_version(self):
        with self.assertRaisesRegex(SystemExit, "sq_sha256 was a, now b"):
            self.check(dict(self.NOW, sq_sha256="a"))

    def test_other_timeout(self):
        with self.assertRaisesRegex(SystemExit, "SQ_TIMEOUT was 30, now 60"):
            self.check(dict(self.NOW, settings=dict(self.NOW["settings"], SQ_TIMEOUT="30")))

    def test_more_tools_are_fine(self):
        self.check(dict(self.NOW, settings=dict(self.NOW["settings"], METHODS="duckdb")))

    def test_fewer_files(self):
        """0 means all of them, so it's the highest."""
        for before, now, ok in (("0", "500", False), ("600", "500", False), ("500", "0", True),
                                ("500", "500", True)):
            with self.subTest(before=before, now=now), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "wiki").mkdir()
                (Path(tmp) / "wiki" / "detections.jsonl").touch()
                runs = [dict(self.NOW, settings=dict(self.NOW["settings"], WIKI_LIMIT=v))
                        for v in (before, now)]
                (Path(tmp) / "versions.json").write_text(json.dumps(runs[0]))
                refused = self.assertRaisesRegex(SystemExit, "WIKI_LIMIT=" + before)
                with contextlib.nullcontext() if ok else refused:
                    run_detect.check_same_tools(Path(tmp), runs[1])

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
                               self.results("new", {"a": 1, "b": 0},
                                            {"a": "ok", "b": "ok_changed", "not in base": "ok_changed"}))
        self.assertEqual(rc, 0)
        self.assertIn("Left out 1", out)

    def test_last_fetch_counts(self):
        new = self.results("new", {"a": 1})
        (new / "datagov" / "fetch_log.csv").write_text("id,url,status\na,u,ok_changed\na,u,ok\n")
        self.assertEqual(compare.drifted(new), set())

    def test_torn_line_is_skipped(self):
        new = self.results("new", {"a": 1})
        with open(new / "datagov" / "detections.jsonl", "a") as fh:
            fh.write('{"id": "b", "co')
        self.assertEqual(self.compare(self.results("base", {"a": 1}), new)[0], 0)

    def test_tool_missing_from_base_uses_the_original_run(self):
        base, new = self.results("base", {"a": 1}), self.results("new", {"a": 1})
        original = self.results("original", {"a": 0})
        for run in (new, original):
            path = run / "datagov" / "detections.jsonl"
            path.write_text(path.read_text() + path.read_text().replace('"sq"', '"duckdb"'))
        with mock.patch.object(compare, "ORIGINAL", original):
            rc, out = self.compare(base, new)
        self.assertEqual(rc, 1)
        self.assertIn("so compared with original", out)
        self.assertIn("DIFFERENT: 1 of 2", out)

    def test_sq_is_never_compared_with_the_original_run(self):
        base = self.dir / "base"
        base.mkdir()
        with mock.patch.object(compare, "ORIGINAL", self.results("original", {"a": 0})):
            rc, out = self.compare(base, self.results("new", {"a": 1}))
        self.assertEqual(rc, 1)
        self.assertIn("so not compared", out)
        self.assertIn("Nothing to compare", out)

    def test_missing_base_is_an_error(self):
        with self.assertRaisesRegex(SystemExit, "no such run"):
            self.compare(self.dir / "typo", self.results("new", {"a": 1}))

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

    def test_truncated_file_ignores_chunk_boundaries(self):
        body = b"a,b\n" + b"1,2\n" * 20
        with mock.patch.object(fetch_datagov, "DATAGOV_MAX_BYTES", 41):
            pin = hashlib.sha256(body[:52]).hexdigest()   # cut one chunk past the cap
            self.assertEqual(self.fetch(body, pin), "ok_truncated")
            self.assertEqual((self.dir / "x.csv").read_bytes(), body[:52])
            self.assertEqual(self.fetch(codecs.BOM_UTF8 + body, pin), "ok_truncated")
            self.assertEqual(self.fetch(body, "0" * 64), "ok_truncated_changed")
            self.assertEqual((self.dir / "x.csv").read_bytes(), body[:40])

    def test_resume(self):
        """Retries network errors, and pinned files that aren't the pinned bytes."""
        good = hashlib.sha256(b"good").hexdigest()
        (self.dir / "raw").mkdir()
        for name, body in dict(same=b"good", other=b"bad", drifted=b"bad").items():
            (self.dir / "raw" / (name + ".csv")).write_bytes(body)
        statuses = dict(same="ok", other="ok", gone="ok", drifted="ok_changed", dead="http_404",
                        net="download_error:ReadTimeout", busy="http_503")
        (self.dir / "fetch_log.csv").write_text(
            "id,url,status\n" + "".join("%s,u,%s\n" % kv for kv in statuses.items()))
        fetched = []

        def fetch_one(pkg_id, url, out_dir, want):
            fetched.append(pkg_id)
            return pkg_id, url, "ok"

        with mock.patch.object(fetch_datagov, "ds_dir", lambda _: self.dir), \
                mock.patch.dict(config.SETTINGS, DATAGOV_SAMPLE=("pinned.csv", "test")), \
                mock.patch.object(fetch_datagov, "data_rel", str), \
                mock.patch.object(fetch_datagov, "fetch_one", fetch_one), \
                mock.patch.object(fetch_datagov, "pinned_sample",
                                  lambda *_: ([(i, "u") for i in statuses], dict.fromkeys(statuses, good))), \
                contextlib.redirect_stdout(io.StringIO()):
            fetch_datagov.main()
        self.assertEqual(sorted(fetched), ["busy", "gone", "net", "other"])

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


class Colorize(unittest.TestCase):
    def colorize(self, lines):
        """The colored lines, and the text in them."""
        out = subprocess.run(["bash", str(config.ROOT / "scripts/colorize.bash")], input="\n".join(lines),
                             capture_output=True, text=True, check=True).stdout.splitlines()
        return out, [re.sub("\033\\[[0-9;]*m", "", line).strip().lstrip("✔🅇 ") for line in out]

    def test_shows_a_line_per_go_test(self):
        out, plain = self.colorize(["=== RUN   TestA", "--- PASS: TestA (0.00s)",
                                    "    --- PASS: TestA/two_words (0.00s)", "--- FAIL: TestB (0.00s)",
                                    "PASS", "ok  \texample.com/pkg\t0.1s"])
        self.assertEqual(plain, ["TestA", "two words", "--- FAIL: TestB (0.00s)", "",
                                 "Ran 1 tests and 1 cases in 0.1s"])
        self.assertIn("\033[91m", out[2])

    def test_colors_lines_without_changing_their_text(self):
        """make pipes output through scripts/colorize.bash, which must not lose or rewrite any of it."""
        lines = [r"  ok   keeps C:\new\table as it is", r"ERROR: 100% \c broken", "", "a -> b", "SAME"]
        out, plain = self.colorize(lines)
        self.assertEqual(plain, [r"keeps C:\new\table as it is", r"ERROR: 100% \c broken", "", "a -> b",
                                 "SAME"])
        self.assertIn("\033[92m", out[0])
        self.assertIn("\033[91m", out[1])


class MakeTargets(unittest.TestCase):
    # These run other targets, or have a layout of their own.
    NO_TITLE = {"help", "check", "check-env", "ci", "run-header-training"}
    # These show something instead of doing it, or end with a line from the script that they run.
    NO_RESULT = {"help", "check-env", "config", "compare", "run-header-training"}

    def test_targets_have_the_same_layout(self):
        """First a separator, a title and a blank line. Last, a line that says how it went."""
        files = ("Makefile", "Common.make", "experiments/headerlab.make")
        text = "\n".join((config.ROOT / f).read_text() for f in files)
        targets = re.findall(r"^\.PHONY: ([\w-]+) ## .*\n(?:[^\t\n].*\n)+((?:\t.*\n)*)", text, re.M)
        self.assertEqual(len(targets), len(re.findall(r"^\.PHONY: .* ## ", text, re.M)))
        for name, recipe in targets:
            with self.subTest(target=name):
                if name not in self.NO_TITLE:
                    self.assertRegex(recipe, r'\A\t@\$\(LOGGER\) log_separator\n'
                                             r'\t@\$\(LOGGER\) log_info ".+"\n\t@echo ""\n')
                if name not in self.NO_RESULT:
                    self.assertRegex(recipe, r'\t@\$\(LOGGER\) log_indent log_success ".+"\n\Z')


class Experiments(TempDirTest):
    def test_files_without_labels_say_how_to_go_on(self):
        labels = config.ROOT / "experiments/samples/gittables-labels.csv"
        published = gittables.needs_labels(24, labels, True)
        self.assertIn("git restore", published)
        self.assertIn("':!experiments/models/sq.json'", published)   # train.py doesn't write that one
        with mock.patch.dict("os.environ", BENCH_DATA="my data"):
            self.assertIn("BENCH_DATA='my data' .venv-headerlab", gittables.needs_labels(24, labels, True))
        self.assertIn("experiments/samples/gittables-labels.csv", published)
        new = gittables.needs_labels(2, labels.with_name("new-labels.csv"), False)
        self.assertNotIn("git restore", new)
        self.assertIn("report LIST", new)

    def test_refuses_to_train_on_quick_data(self):
        """`make run-quick` leaves pairs.csv with few files, and training on them replaces the models."""
        (self.dir / "datagov").mkdir()
        (self.dir / "a.csv").write_text("x,y\n1,2\n")
        pairs = self.dir / "datagov/pairs.csv"
        with mock.patch.object(trim, "BENCH_DATA", self.dir), \
                mock.patch.object(trim, "published_files", lambda _: {"a", "b", "c", "d"}):
            with self.assertRaisesRegex(SystemExit, "make fetch"):
                list(trim.benchmark_files("datagov"))
            pairs.write_text("id,copy,path\na,with_header,a.csv\n")
            with self.assertRaisesRegex(SystemExit, "only 1 of the 4"):
                list(trim.benchmark_files("datagov"))
            pairs.write_text("id,copy,path\na,with_header,a.csv\nb,with_header,a.csv\n")
            self.assertEqual([r[0] for r in trim.benchmark_files("datagov")], ["a", "b"])

    def test_clean_all_keeps_tracked_files(self):
        """`make clean-all` removes downloads, but not the archives that are in git."""
        kept, gone = self.dir / "data/headerlab/gittables/kept.zip", self.dir / "data/wiki/download.csv"
        for path in (kept, gone):
            path.parent.mkdir(parents=True)
            path.write_text("x")
        clean = ["make", "-f", str(config.ROOT / "Common.make"), "clean-all", "LOGGER=true"]
        # Without git, there's no telling which files to keep.
        self.assertNotEqual(subprocess.run(clean, cwd=self.dir, capture_output=True).returncode, 0)
        self.assertTrue(gone.exists())
        for args in (["init", "-q"], ["add", str(kept)]):
            subprocess.run(["git", "-C", str(self.dir), *args], check=True)
        subprocess.run(clean, cwd=self.dir, check=True, capture_output=True)
        self.assertTrue(kept.exists())
        self.assertFalse((self.dir / "data/wiki").exists())

    def test_lfs_pointer_is_not_the_gittables_archive(self):
        """A clone without Git LFS leaves a pointer. That pointer is not the zip."""
        path = self.dir / "topic_csv_licensed.zip"
        path.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:00\nsize 1\n")
        self.assertFalse(gittables.have_archive(path))
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("a.csv", "a,b\n1,2\n")
        self.assertTrue(gittables.have_archive(path))

    def test_new_gittables_list_has_only_new_files(self):
        """A list from another seed is for testing on files that no candidate was judged on."""
        with zipfile.ZipFile(self.dir / "topic.zip", "w") as zf:
            for name in ("one", "two", "three"):
                zf.writestr(name + ".csv", "%s,b\n" % name + "1,2\n" * 4)
        published, again, new = (self.dir / n for n in ("published.csv", "again.csv", "new.csv"))
        with mock.patch.object(gittables, "archives", lambda: [("topic", 1, "")]), \
                mock.patch.object(gittables, "download", lambda *_: self.dir / "topic.zip"), \
                mock.patch.object(gittables, "SAMPLE", published), \
                contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(gittables, "MAX_FILES", 2):
                gittables.draw(gittables.SEED, published)
                gittables.draw(gittables.SEED, again)
            gittables.draw("another seed", new)
            with self.assertRaisesRegex(SystemExit, "exists"):
                gittables.draw("another seed", new)
            gittables.draw("third seed", self.dir / "none.csv", new)
        self.assertEqual(gittables.read_list(self.dir / "none.csv"), [])
        self.assertEqual(published.read_text(), again.read_text())
        old, fresh = ({r["name"] for r in gittables.read_list(p)} for p in (published, new))
        self.assertEqual((len(old), len(fresh), old & fresh), (2, 1, set()))

    def test_larger_gittables_list_leaves_out_earlier_lists(self):
        """A second draw from the larger topics must leave out the files of the first."""
        with zipfile.ZipFile(self.dir / "topic.zip", "w") as zf:
            for name in ("one", "two", "three"):
                zf.writestr(name + ".csv", "%s,b\n" % name + "1,2\n" * 4)
        published, first, second = (self.dir / n for n in ("published.csv", "first.csv", "second.csv"))
        published.write_text("topic,name,sha256\n")
        with mock.patch.object(gittables, "archives", lambda: [("topic", gittables.MAX_ZIP + 1, "")]), \
                mock.patch.object(gittables, "download", lambda *_: self.dir / "topic.zip"), \
                mock.patch.object(gittables, "SAMPLE", published), \
                contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(sys, "argv", ["gittables.py", "draw-larger", "seed", str(first)]):
                gittables.main()
            argv = ["gittables.py", "draw-larger", "other", str(second), str(first)]
            with mock.patch.object(sys, "argv", argv):
                gittables.main()
        old, fresh = ({r["name"] for r in gittables.read_list(p)} for p in (first, second))
        self.assertEqual((len(old), fresh), (3, set()))


if __name__ == "__main__":
    unittest.main()
