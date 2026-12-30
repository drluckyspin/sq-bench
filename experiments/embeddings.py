"""The two public embedding models that some candidates use.

    .venv-headerlab/bin/python experiments/embeddings.py   # download them and check their checksums
"""
import hashlib
import sys
from pathlib import Path

import numpy as np
import requests
from paths import LAB_DATA

HOST = "https://huggingface.co/%s/resolve/%s/%s"
MODELS = LAB_DATA / "models"
FILES = {
    # Model2Vec: a table of word vectors. 7.6 MB, MIT license.
    "potion-base-2M": ("minishlab/potion-base-2M", "389b9f64be5aa4ae7a6bc6fe95ef20ce485ae5da", {
        "model.safetensors": "f95ffde02ad06f63ae38eb9d400038cd5ccaf8411ec3cb650c6025113f96cbb8",
        "tokenizer.json": "e67e803f624fb4d67dea1c730d06e1067e1b14d830e2c2202569e3ef0f70bb50",
    }),
    # The neural network that the paper uses. 90 MB, Apache 2.0 license.
    "all-MiniLM-L6-v2": ("sentence-transformers/all-MiniLM-L6-v2",
                         "1110a243fdf4706b3f48f1d95db1a4f5529b4d41", {
        "onnx/model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
        "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    }),
}
MAX_TOKENS = 128   # the model's own limit


def fetch():
    for name, (repo, revision, files) in FILES.items():
        for file, sha in files.items():
            path = MODELS / name / Path(file).name
            new = not path.exists()
            if new:
                r = requests.get(HOST % (repo, revision, file), timeout=300)
                r.raise_for_status()
            data = r.content if new else path.read_bytes()
            got = hashlib.sha256(data).hexdigest()
            if got != sha:
                sys.exit("ERROR: %s has the checksum %s, not %s" % (path.name if new else path, got, sha))
            if new:
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_name(path.name + ".part")
                part.write_bytes(data)
                part.rename(path)
            print("%s: %.1f MB" % (path, path.stat().st_size / 1e6), flush=True)


class MiniLM:
    """Embeds short texts with all-MiniLM-L6-v2, as the sentence-transformers library does."""

    def __init__(self):
        import onnxruntime
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(str(MODELS / "all-MiniLM-L6-v2/tokenizer.json")).compile()
        self.session = onnxruntime.InferenceSession(str(MODELS / "all-MiniLM-L6-v2/model.onnx"),
                                                    providers=["CPUExecutionProvider"])
        self.dim = 384

    def embed(self, texts, batch=64):
        out = np.zeros((len(texts), self.dim), np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for start in range(0, len(order), batch):
            ids = order[start:start + batch]
            encoded = [e.ids[:MAX_TOKENS] for e in
                       self.tokenizer.encode_batch([texts[i] for i in ids], padding=None)]
            tokens = np.zeros((len(ids), max(map(len, encoded))), np.int64)
            mask = np.zeros_like(tokens)
            for i, e in enumerate(encoded):
                tokens[i, :len(e)], mask[i, :len(e)] = e, 1
            hidden = self.session.run(None, dict(input_ids=tokens, attention_mask=mask,
                                                 token_type_ids=np.zeros_like(tokens)))[0]
            v = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            out[ids] = v / np.linalg.norm(v, axis=1, keepdims=True)
        return out


class Potion:
    """The Python version of wordVectors in headerlab/wordvec.go, to check that one against."""

    def __init__(self):
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(str(MODELS / "potion-base-2M/tokenizer.json")).compile()
        self.unknown = self.tokenizer.token_to_id("[UNK]")
        raw = (MODELS / "potion-base-2M/model.safetensors").read_bytes()
        self.table = np.frombuffer(raw[8 + int.from_bytes(raw[:8], "little"):], np.float32).reshape(-1, 64)
        self.dim = 64

    def embed(self, texts):
        out = np.zeros((len(texts), self.dim), np.float32)
        for i, e in enumerate(self.tokenizer.encode_batch(texts, add_special_tokens=False,
                                                                padding=None, truncation=None)):
            v = self.table[[t for t in e.ids if t != self.unknown]].sum(0)
            out[i] = v / (np.linalg.norm(v) or 1)
        return out


def table_features(tables, model):
    """The same features as wordVectors.features in headerlab/wordvec.go, from another model.

    tables is a list of tables' first four rows.
    """
    texts = sorted({c.strip() for rows in tables for row in rows for c in row[:40] if c.strip()})
    index = {t: i for i, t in enumerate(texts)}
    vectors = model.embed(texts)
    index = {t: i for t, i in index.items() if vectors[i].any()}   # leave out texts with only unknown words
    out = np.zeros((len(tables), 6 + 2 * model.dim), np.float32)
    for n, rows in enumerate(tables):
        cells = [[index.get(c.strip(), -1) for c in row[:40]] for row in rows]
        header, data = [], []
        for c in range(len(cells[0])):
            vecs = [vectors[row[c]] if c < len(row) and row[c] >= 0 else None for row in cells]
            pairs = [(i, float(vecs[i] @ vecs[j])) for i in range(len(vecs)) for j in range(i + 1, len(vecs))
                     if vecs[i] is not None and vecs[j] is not None]
            hs, ds = [s for i, s in pairs if i == 0], [s for i, s in pairs if i > 0]
            if hs and ds:
                header.append(np.mean(hs))
                data.append(np.mean(ds))
        if header:
            out[n, :6] = [np.mean(header), min(header), max(header), np.mean(data), min(data), max(data)]
        first = [i for i in cells[0] if i >= 0]
        below = [i for row in cells[1:] for i in row[:len(cells[0])] if i >= 0]
        if first:
            out[n, 6:6 + model.dim] = vectors[first].mean(0)
        out[n, 6 + model.dim:] = out[n, 6:6 + model.dim] - (vectors[below].mean(0) if below else 0)
    return out


if __name__ == "__main__":
    fetch()
