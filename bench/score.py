"""Score detections and write results/REPORT.md + results/summary.json.

Metric definitions match the paper's Table 1:
  TP = has header, predicted header      FN = has header, predicted no header
  TN = no header,  predicted no header   FP = no header,  predicted header
  FP rate = FP / (FP + TN)               FN rate = FN / (FN + TP)
Errors (detector crashed / timed out) are counted separately and excluded from the rates;
the 'Err' column shows how many there were. 'Acc (strict)' counts errors as wrong.
"""
import csv
import json
import shutil
import statistics
from datetime import datetime

from .config import ALL_DATASETS, ALL_METHODS, DATA, PAPER_TABLE1, RESULTS, choices, ds_dir

LABEL = {"sq": "sq", "duckdb": "DuckDB", "python": "Python Sniffer", "ours": "Paper's method"}
DS_LABEL = {"wiki": "Wiki (WikiDBs-10k)", "datagov": "Data.gov"}


def load(dataset):
    pairs_path = ds_dir(dataset) / "pairs.csv"
    det_path = RESULTS / dataset / "detections.jsonl"
    if not pairs_path.exists() or not det_path.exists():
        return None, None
    with open(pairs_path, newline="") as fh:
        pairs = {(r["id"], r["copy"]): r for r in csv.DictReader(fh)}
    dets = {}
    with open(det_path) as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            dets[(r["id"], r["copy"], r["method"])] = r
    return pairs, dets


def confusion(pairs, dets, method, keyfilter=None):
    c = dict(TP=0, FP=0, TN=0, FN=0, Err=0)
    ms = []
    for key, p in pairs.items():
        if keyfilter and not keyfilter(p):
            continue
        d = dets.get(key + (method,))
        if d is None:
            continue
        ms.append(d["ms"])
        if d["pred"] is None:
            c["Err"] += 1
            continue
        truth, pred = int(p["truth"]), int(d["pred"])
        c[("T" if truth == pred else "F") + ("P" if pred else "N")] += 1
    c["median_ms"] = round(statistics.median(ms), 1) if ms else None
    return c


def rates(c):
    fp = c["FP"] / (c["FP"] + c["TN"]) if (c["FP"] + c["TN"]) else float("nan")
    fn = c["FN"] / (c["FN"] + c["TP"]) if (c["FN"] + c["TP"]) else float("nan")
    tot = c["TP"] + c["TN"] + c["FP"] + c["FN"] + c.get("Err", 0)
    acc = (c["TP"] + c["TN"]) / tot if tot else float("nan")
    return fp, fn, acc


def pct(x):
    return "n/a" if x != x else "%.2f%%" % (100 * x)


def table(rows_by_method, with_err=True):
    hdr = "| Method | TP | FP | TN | FN |" + (" Err |" if with_err else "") + \
          " FP rate | FN rate | Acc (strict) |" + (" Median ms |" if with_err else "")
    sep = "|" + "---|" * (hdr.count("|") - 1)
    out = [hdr, sep]
    for m, c in rows_by_method:
        fp, fn, acc = rates(c)
        line = "| %s | %d | %d | %d | %d |" % (LABEL.get(m, m), c["TP"], c["FP"], c["TN"], c["FN"])
        if with_err:
            line += " %d |" % c["Err"]
        line += " %s | %s | %s |" % (pct(fp), pct(fn), pct(acc))
        if with_err:
            line += " %s |" % (c["median_ms"] if c["median_ms"] is not None else "n/a")
        out.append(line)
    return "\n".join(out)


def preview(path, n=4, width=140):
    try:
        with open(DATA / path, encoding="utf-8-sig", errors="replace") as fh:
            lines = [fh.readline().rstrip("\r\n") for _ in range(n)]
    except OSError:
        return ["(unreadable)"]
    return [(ln[:width] + ("…" if len(ln) > width else "")).replace("`", "'") for ln in lines if ln]


def examples(pairs, dets, method, kind, limit=10):
    want_truth, want_pred = (0, 1) if kind == "FP" else (1, 0)
    out = []
    for key, p in sorted(pairs.items()):
        d = dets.get(key + (method,))
        if d and d["pred"] is not None and int(p["truth"]) == want_truth and int(d["pred"]) == want_pred:
            out.append(p)
            if len(out) >= limit:
                break
    return out


def main():
    summary, md = {}, []
    try:
        vers = json.load(open(RESULTS / "versions.json"))
    except OSError:
        vers = {}
    md.append("# CSV header detection: sq vs DuckDB vs Python (replicating QDB'26 Table 1)\n")
    md.append("Generated %s.\n" % datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %z"))
    md.append("\n".join("- %s: `%s`" % (k, v if isinstance(v, str) else json.dumps(v))
                        for k, v in vers.items()) + "\n")
    md.append("Method: each CSV is evaluated twice: as-is (truth: has header) and with its first "
              "3 records removed (truth: no header), as in van Renen et al., *Improving Data "
              "Preparation for CSV Files with LLMs* (QDB'26), Section 2.4.\n")

    for ds in choices("DATASETS", ALL_DATASETS):
        pairs, dets = load(ds)
        if not pairs:
            continue
        n_files = len(pairs) // 2
        methods = [m for m in ALL_METHODS if any(k[2] == m for k in dets)]
        ours = [(m, confusion(pairs, dets, m)) for m in methods]
        summary[ds] = {m: c for m, c in ours}
        fetch_log = ds_dir(ds) / "fetch_log.csv"
        if fetch_log.exists():   # compare.py reads it, to leave out files that changed upstream
            shutil.copyfile(fetch_log, RESULTS / ds / "fetch_log.csv")
        md.append("\n## %s: %d files (%d labeled copies)\n" % (DS_LABEL[ds], n_files, len(pairs)))
        md.append("### This run\n")
        md.append(table(ours))
        md.append("\n### Paper's Table 1 (for reference)\n")
        paper = [(m, dict(c, Err=0, median_ms=None)) for m, c in PAPER_TABLE1[ds].items()]
        md.append(table(paper, with_err=False))

        strs = [(m, confusion(pairs, dets, m, lambda p: p["all_string"] == "1")) for m in methods]
        n_str = sum(1 for p in pairs.values() if p["all_string"] == "1") // 2
        md.append("\n### Slice: all-string files (%d files, no numeric cell in first 20 data rows)\n"
                  % n_str)
        md.append("This is where type-based sniffers are expected to struggle.\n")
        md.append(table(strs))
        summary[ds + "_all_string"] = {m: c for m, c in strs}

        errs = {}
        for (_, _, m), d in dets.items():
            if m == "sq" and d["error"]:
                k = d["error"].split(":")[0]
                errs[k] = errs.get(k, 0) + 1
        if errs:
            md.append("\n**sq error kinds:** " + ", ".join("%s: %d" % kv for kv in
                                                          sorted(errs.items(), key=lambda kv: -kv[1])))
        for kind, desc in (("FP", "no header, but sq said header"),
                           ("FN", "has header, but sq said no header")):
            ex = examples(pairs, dets, "sq", kind)
            if not ex:
                continue
            md.append("\n### sq %s examples (%s)\n" % (kind, desc))
            for p in ex:
                md.append("- `%s`\n  ```\n  %s\n  ```" % (p["path"], "\n  ".join(preview(p["path"]))))

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n".join(md[:1]))
    for ds in summary:
        if ds.endswith("_all_string"):
            continue
        print("\n" + DS_LABEL.get(ds, ds))
        print(table([(m, c) for m, c in summary[ds].items()]))
    print("\nFull report: %s" % (RESULTS / "REPORT.md"))


if __name__ == "__main__":
    main()
