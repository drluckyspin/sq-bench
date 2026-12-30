"""Train the candidate models on Data.gov, and measure them on publishers that they weren't trained on.

    .venv-headerlab/bin/python experiments/train.py

Go writes the features (see headerlab/features.go and headerlab/wordvec.go), and this only finds the
weights. It writes experiments/models/*.json, which headerlab can run, and results/crossval.json.
"""
import gzip
import hashlib
import itertools
import json
import subprocess
import sys
from collections import Counter
from functools import partial

import embeddings
import numpy as np
from paths import LAB_DATA as DATA
from paths import ROOT
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss
from sklearn.model_selection import GroupKFold

HERE = ROOT / "experiments"
HEADERLAB = ROOT / "bin/headerlab"
SIZES = dict(shape=39, stage=7, letters=4096, similar=6, vectors=128)

# name: (features, whether it decides every file, type)
CANDIDATES = {
    "shape": (["shape"], False, "linear"),
    "letters": (["shape", "letters"], False, "linear"),
    "vectors": (["similar", "vectors"], False, "linear"),
    "letters+vectors": (["shape", "letters", "similar", "vectors"], False, "linear"),
    "trees": (["shape", "stage"], True, "trees"),
    "minilm-paper": (["minilm-similar"], False, "linear"),
    "minilm": (["minilm-similar", "minilm-vectors"], False, "linear"),
}
FOLDS = 8
PENALTIES = [0.0003, 0.001, 0.003, 0.01, 0.03, 0.1]
THRESHOLDS = [round(0.3 + 0.05 * i, 2) for i in range(13)]


def run_headerlab(dataset, out, *flags):
    subprocess.run([HEADERLAB, "cases", "-out", out, *flags, DATA / (dataset + ".jsonl.gz")], check=True)
    with open(out, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


class Linear:
    """Logistic regression. Every feature is scaled, and the scaling is then folded into the weights."""

    def __init__(self, penalty, hashed):
        self.penalty, self.hashed = penalty, hashed

    def fit(self, x, y, weight):
        mean, scale = x.mean(0), np.maximum(x.std(0), 1e-3)
        # Letter patterns share one scale, so that rare ones don't count for more.
        if self.hashed.any():
            mean[self.hashed], scale[self.hashed] = 0, np.sqrt((x[:, self.hashed] ** 2).mean())
        lr = LogisticRegression(C=self.penalty, max_iter=1000)
        lr.fit((x - mean) / scale, y, sample_weight=weight)
        self.weights = (lr.coef_[0] / scale).astype(np.float32)
        self.bias = float(lr.intercept_[0] - (mean * self.weights).sum())
        return self

    def predict(self, x):
        return 1 / (1 + np.exp(-(x @ self.weights + self.bias)))

    def export(self):
        return dict(bias=round(self.bias, 6), weights=[float("%.5g" % w) for w in self.weights])


class Trees:
    def fit(self, x, y, weight):
        self.model = HistGradientBoostingClassifier(
            max_iter=100, max_leaf_nodes=8, learning_rate=0.08, min_samples_leaf=40, l2_regularization=1,
            early_stopping=False, random_state=0).fit(x, y, sample_weight=weight)
        return self

    def predict(self, x):
        return self.model.predict_proba(x)[:, 1]

    def export(self):
        trees = []
        for (tree,) in self.model._predictors:
            trees.append([dict(v=float("%.6g" % n["value"])) if n["is_leaf"] else
                          dict(f=int(n["feature_idx"]), t=float(n["num_threshold"]), l=int(n["left"]),
                               r=int(n["right"])) for n in tree.nodes])
        return dict(bias=float(self.model._baseline_prediction.item()), trees=trees)


def key(r):
    return r["id"], r["view"], r["copy"]


def errors(cases, answers):
    """{view: [headers missed, data read as headers]}"""
    out = {v: [0, 0] for v in ("all", "text")}
    for r, a in zip(cases, answers, strict=True):
        truth = r["copy"] == "header"
        out[r["view"]][0 if truth else 1] += bool(a) != truth
    return out


def crossval(make, x, y, w, fold_of):
    """The score of every case, from a model that was trained on other publishers."""
    p = np.empty(len(y))
    for i in range(FOLDS):
        test = fold_of == i
        p[test] = make().fit(x[~test], y[~test], w[~test]).predict(x[test])
    return p


def minilm_features(cases):
    """These take minutes, so they're kept. The name has a hash of the rows, because which ones there are
    depends on the rules and the files."""
    tops = [r["top"] for r in cases]
    digest = hashlib.sha256(json.dumps(tops).encode()).hexdigest()[:12]
    path = DATA / ("datagov-minilm-%s.npy" % digest)
    if not path.exists():
        part = path.with_name(path.name + ".part")
        with open(part, "wb") as fh:
            np.save(fh, embeddings.table_features(tops, embeddings.MiniLM()))
        part.rename(path)
        for old in DATA.glob("datagov-minilm*.npy"):
            if old != path:
                old.unlink()
    return np.load(path)


def check_word_vectors(rows, features):
    """headerlab reads the word vectors with its own code, so compare that with the tokenizers library."""
    worst = np.abs(features - embeddings.table_features(rows, embeddings.Potion())).max()
    if worst > 1e-3:
        sys.exit("ERROR: headerlab's word vectors differ by up to %g" % worst)
    print("headerlab gives the same word vectors on %d copies, within %.1g" % (len(rows), worst), flush=True)


def write_check_sample():
    with gzip.open(DATA / "datagov.jsonl.gz") as src, gzip.open(DATA / "datagov-check.jsonl.gz", "w") as fh:
        fh.writelines(itertools.islice(src, 600))


def main():
    sets = list(SIZES)
    rows = run_headerlab("datagov", DATA / "datagov-train.jsonl", "-always", "-top",
                         "-vectors", embeddings.MODELS / "potion-base-2M", "-features", ",".join(sets))
    cases = [r for r in rows if not r.get("error") and r["base"] != "short"]
    table = np.memmap(DATA / "datagov-train.f32", np.float32, "r").reshape(len(cases), sum(SIZES.values()))
    asked = np.array([bool(r.get("asked")) for r in cases])
    title = np.array([bool(r.get("title")) for r in cases])
    minilm = np.zeros((len(cases), 6 + 768), np.float32)
    minilm[asked] = minilm_features([r for r in cases if r.get("asked")])
    start = np.cumsum([0, *SIZES.values()])
    columns = {s: (table, start[i], start[i + 1]) for i, s in enumerate(sets)}
    check_word_vectors([r["top"] for r in cases if r.get("asked")],
                       table[asked, columns["similar"][1]:columns["vectors"][2]])
    columns |= {"minilm-similar": (minilm, 0, 6), "minilm-vectors": (minilm, 6, 774)}

    truth = np.array([r["copy"] == "header" for r in cases])
    group = np.array([r["group"] for r in cases])
    # A few publishers have most of the files, often much alike, so each file of theirs counts for less.
    files = Counter(group)
    weight = np.array([files[g] ** -0.5 for g in group])
    base = np.array([r["answers"]["base"] for r in cases])
    scored = [r for r in cases if not r.get("title")]
    write_check_sample()
    results = dict(rules={n: errors(scored, [r["answers"][n] for r in scored]) for n in scored[0]["answers"]},
                   models={}, copies=dict(Counter("%(view)s %(copy)s" % r for r in scored)),
                   asked=dict(Counter("%(view)s %(copy)s" % r for r in scored if r.get("asked"))))
    limit = sum(false for _, false in results["rules"]["sq"].values())
    folds = list(GroupKFold(FOLDS, shuffle=True, random_state=1).split(cases, groups=group))
    (HERE / "models").mkdir(exist_ok=True)

    for name, (features, always, kind) in CANDIDATES.items():
        use = ~title & (always | asked)
        x = np.concatenate([columns[s][0][:, columns[s][1]:columns[s][2]][use] for s in features], 1)
        hashed = np.concatenate([np.full(columns[s][2] - columns[s][1], s == "letters") for s in features])
        y, w = truth[use], weight[use] / weight[use].mean()
        fold_of = np.empty(len(cases), int)
        for i, (_, test) in enumerate(folds):
            fold_of[test] = i
        fold_of = fold_of[use]

        if kind == "linear":
            tried = {c: crossval(partial(Linear, c, hashed), x, y, w, fold_of) for c in PENALTIES}
            penalty = min(tried, key=lambda c: log_loss(y, tried[c], sample_weight=w))
            p, final = tried[penalty], Linear(penalty, hashed)
        else:
            penalty, p, final = None, crossval(Trees, x, y, w, fold_of), Trees()

        options = []
        for threshold in THRESHOLDS:
            answers = base.copy()
            answers[use] = p >= threshold
            e = errors(scored, answers[~title])
            if e["all"][1] + e["text"][1] <= limit:
                options.append((sum(map(sum, e.values())), -threshold, e))
        if not options:
            sys.exit("ERROR: %s reads more data as headers than sq does at every threshold" % name)
        total, threshold, e = min(options, key=lambda o: o[:2])
        model = dict(name=name, features=features, threshold=-threshold)
        if always:
            model["always"] = True
        path = HERE / "models" / (name + ".json")
        path.write_text(json.dumps(model | final.fit(x, y, w).export(), separators=(",", ":")) + "\n")
        results["models"][name] = dict(errors=e, threshold=-threshold, penalty=penalty,
                                       weights=x.shape[1] if kind == "linear" else None,
                                       bytes=path.stat().st_size)
        print("%-16s threshold %.2f  penalty %s  %s" % (name, -threshold, penalty, e), flush=True)

        answers = base.copy()
        answers[use] = p >= -threshold
        with open(DATA / ("crossval-%s.json" % name), "w") as fh:
            json.dump([[*key(cases[i]), bool(answers[i])] for i in np.flatnonzero(~title)], fh)
        if name.startswith("minilm"):
            continue
        # The model that headerlab runs must say the same as the one that was measured here.
        check = run_headerlab("datagov-check", DATA / "check.jsonl", "-models", path,
                              "-vectors", embeddings.MODELS / "potion-base-2M")
        want = {key(cases[i]): p for i, p in zip(np.flatnonzero(use), final.predict(x), strict=True)}
        got = [(want[key(r)], r["scores"][name]) for r in check if r.get("scores") and key(r) in want]
        if not got:
            sys.exit("ERROR: headerlab gave no scores for %s, so they can't be checked" % name)
        worst = max(abs(a - b) for a, b in got)
        if worst > 1e-3:
            sys.exit("ERROR: headerlab's scores for %s differ by up to %g" % (name, worst))
        print("%16s headerlab gives the same scores on %d copies, within %.1g" % ("", len(got), worst))

    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results/crossval.json").write_text(json.dumps(results, indent=1) + "\n")


if __name__ == "__main__":
    main()
