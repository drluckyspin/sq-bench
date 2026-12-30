"""Train the model that sq uses, on files cut to every length from 2 rows to 256.

    python experiments/train_sq.py

`trees` in train.py learned from files as they are, which taught it two things that don't hold elsewhere.
The copy without a header is always three rows shorter than the file, so it learned that few rows mean no
header. And it hardly saw any small files. Over a single row of data, it misses half of the headers.

So here both copies of a file are cut to the same length, and count at every length that both of them have.
The model also gets a list of words that column names often have, taken from the same files.

Those words are English, as nearly all of Data.gov is. A model that trains on it alone hardly recognizes a
header in another language if every column is text. So it also trains on copies of the files with every word
replaced by a made-up one, in Latin letters, Arabic letters or Chinese characters: see headerlab/disguise.go.

This writes models/sq.json, which sq embeds as it is, and results/sq-crossval.json.
"""
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
from sklearn.model_selection import GroupKFold
from train import DATA, FOLDS, HERE, Trees, run_headerlab, write_check_sample

LENGTHS = [2, 3, 4, 6, 11, 21, 51, 256]
LIMITS = ["-limits", ",".join(map(str, LENGTHS))]
DECIDES = {"types", "mixed", "clear", "repeat", "open"}   # sqStages in headerlab/rules.go
KEEP = ["years", "index", "data"]
FEATURES, NAME_FEATURES = 43, 4
THRESHOLD = 0.5
# How much a copy with made-up words counts, when a copy with the real words counts for 1.
LANGUAGES = {"": 1, "latin": 0.15, "arabic": 0.08, "han": 0.08}
MAX_NAMES, MIN_PUBLISHERS = 1000, 5

LETTERS = re.compile(r"[^\W\d_]+")
CAMEL = re.compile(r"[^\W\d_]*?[a-zß-ÿ](?=[A-Z])|[^\W\d_]+")


def words(cells):
    return {w.lower() for c in cells for run in LETTERS.findall(c.strip()[:100]) for w in CAMEL.findall(run)}


def read_words(dataset="datagov"):
    """[(publisher, words in the header, words in the three rows below)]"""
    out = []
    with gzip.open(DATA / (dataset + ".jsonl.gz"), "rt", encoding="utf-8") as fh:
        for sample in map(json.loads, fh):
            rows = []
            try:
                for row in csv.reader(io.StringIO(sample["text"], newline="")):
                    rows += [row] if row else []
                    if len(rows) == 4:
                        break
            except csv.Error:
                pass
            if len(rows) > 1:
                out.append((sample["group"], words(rows[0]), words(c for r in rows[1:] for c in r[:40])))
    return out


def name_words(samples, skip=()):
    """The words that most publishers have in their column names, and that at most as many have below them."""
    names, values = defaultdict(set), defaultdict(set)
    for group, header, below in samples:
        if group not in skip:
            for w in header:
                names[w].add(group)
            for w in below:
                values[w].add(group)
    score = {w: len(g) ** 2 / (len(g) + len(values[w])) for w, g in names.items()
             if len(w) > 1 and len(g) >= max(MIN_PUBLISHERS, len(values[w]))}
    return sorted(score, key=lambda w: (-score[w], w))[:MAX_NAMES]


def pairs(rows):
    """Which rows are of a file whose two copies both have all the rows that they were cut to."""
    titles = {r["id"] for r in rows if r.get("title")}
    full = Counter((r["id"], r["view"], r["limit"]) for r in rows
                   if not r.get("error") and r["rows"] == r["limit"] and r["id"] not in titles)
    return np.array([full[r["id"], r["view"], r["limit"]] == 2 and r["rows"] == r["limit"] for r in rows])


def by_length(cases, answers, truth):
    """{view: {length: [headers, headers missed, data, data read as headers]}}"""
    out = {v: {n: [0, 0, 0, 0] for n in LENGTHS} for v in ("all", "text")}
    for r, a, t in zip(cases, answers, truth, strict=True):
        c = out[r["view"]][r["limit"]]
        c[0 if t else 2] += 1
        c[1 if t else 3] += bool(a) != bool(t)
    return out


def total(counts):
    return sum(c[1] + c[3] for view in counts.values() for c in view.values())


def columns(names):
    """The features of a model that uses list number `names`."""
    first = FEATURES + NAME_FEATURES * names
    return [*range(FEATURES), *range(first, first + NAME_FEATURES)]


@dataclass
class Copies:
    cases: list
    x: np.ndarray
    truth: np.ndarray
    weight: np.ndarray
    asks: np.ndarray    # the model decides
    sure: np.ndarray    # a rule says that there's a header

    @property
    def sq(self):
        return [r["answers"]["sq"] for r in self.cases]

    def publisher_in(self, groups):
        return np.array([r["group"] in groups for r in self.cases])


def load(language, names):
    """Every copy of the Data.gov files to train on, with the features for every list of names."""
    out = DATA / ("sq-train%s.jsonl" % (language and "-" + language))
    rows = run_headerlab("datagov", out, *LIMITS, "-always", "-features", "sq,names",
                         "-names", ",".join(map(str, names)), *(["-disguise", language] if language else []))
    rows = [r for r in rows if not r.get("error") and r["base"] != "short"]
    table = np.memmap(out.with_suffix(".f32"), np.float32, "r").reshape(
        len(rows), FEATURES + NAME_FEATURES * len(names))
    use = pairs(rows)
    cases = [r for r, u in zip(rows, use, strict=True) if u]
    files = defaultdict(set)
    for r in cases:
        files[r["group"]].add(r["id"])
    return Copies(cases, np.array(table[use]), np.array([r["copy"] == "header" for r in cases]),
                  np.array([len(files[r["group"]]) ** -0.5 for r in cases]),   # as in train.py
                  np.array([r["new"] in DECIDES for r in cases]),
                  np.array([r["new"] in ("years", "index") for r in cases]))


def main():
    samples = read_words()
    groups = np.array([g for g, _, _ in samples])
    folds = [set(groups[test]) for _, test in
             GroupKFold(FOLDS, shuffle=True, random_state=1).split(samples, groups=groups)]
    # A model is measured on publishers that it knows nothing about, so its words can't come from them either.
    lists = [name_words(samples, skip=fold) for fold in folds] + [name_words(samples)]
    paths = [DATA / ("sq-names-%d.txt" % i) for i in range(len(lists))]
    for path, names in zip(paths, lists, strict=True):
        path.write_text("\n".join(names) + "\n")

    sets = {language: load(language, paths) for language in LANGUAGES}

    def fit(names, skip=None):
        """Trains on all publishers, except for those in the fold to skip."""
        x, truth, weight = [], [], []
        for language, d in sets.items():
            use = d.asks if skip is None else d.asks & ~d.publisher_in(folds[skip])
            x.append(d.x[use][:, columns(names)])
            truth.append(d.truth[use])
            weight.append(d.weight[use] * LANGUAGES[language])
        weight = np.concatenate(weight)
        return Trees().fit(np.concatenate(x), np.concatenate(truth), weight / weight.mean())

    models = [fit(i, skip=i) for i in range(FOLDS)]
    counts = {}
    for language, d in sets.items():
        p = d.sure.astype(float)
        for i, fold in enumerate(folds):
            test = d.asks & d.publisher_in(fold)
            p[test] = models[i].predict(d.x[test][:, columns(i)])
        counts[language or "real words"] = {"sq": by_length(d.cases, d.sq, d.truth),
                                            "model": by_length(d.cases, p >= THRESHOLD, d.truth)}
    for language, c in counts.items():
        print("%-10s  sq %6d errors on Data.gov, model %6d" % (language, total(c["sq"]), total(c["model"])))

    final = fit(FOLDS)
    path = HERE / "models/sq.json"
    path.write_text(json.dumps(dict(
        name="sq-model", features=["sq", "names"], threshold=THRESHOLD, always=True, keep=KEEP,
        names=lists[-1], **final.export()), separators=(",", ":")) + "\n")
    (HERE / "results/sq-crossval.json").write_text(json.dumps(
        dict(threshold=THRESHOLD, bytes=path.stat().st_size, words=len(lists[-1]), by_length=counts)) + "\n")

    write_check_sample()
    d = sets[""]
    keys = [(r["id"], r["view"], r["copy"], r["limit"]) for r, a in zip(d.cases, d.asks, strict=True) if a]
    want = dict(zip(keys, final.predict(d.x[d.asks][:, columns(FOLDS)]), strict=True))
    got = run_headerlab("datagov-check", DATA / "check.jsonl", *LIMITS, "-models", path)
    off = [abs(want[k] - r["scores"]["sq-model"]) for r in got if r.get("scores")
           and (k := (r["id"], r["view"], r["copy"], r["limit"])) in want]
    if not off or max(off) > 1e-3:
        raise SystemExit("ERROR: headerlab's scores differ from those in training")
    print("headerlab gives the same scores on %d copies, within %.1g" % (len(off), max(off)))


if __name__ == "__main__":
    main()
