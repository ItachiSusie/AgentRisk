"""Frozen v1 adjacent-label retrieval: 12 BM25 anchors + 4 disjoint training pairs.

Only training labels are used. Query labels, old predictions and error lists are ignored.
Writes two files with identical members: globally ranked and pair-adjacent prompt order.
"""
import argparse
import json
import math
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from common import load_jsonl
from select_examples import BM25_B, BM25_K1, sha256, tokenize

ROOT = Path(__file__).resolve().parent.parent
ANCHORS, PAIRS, BOUNDARY_CAP = 12, 4, 2
QUERY_WEIGHT = 0.7


def cosine_matrix(documents):
    """Fit sublinear TF-IDF to training text only, then compute pairwise cosines."""
    counts = [Counter(tokens) for tokens in documents]
    df = Counter(token for row in counts for token in row)
    vocab = {token: i for i, token in enumerate(sorted(df))}
    vectors = np.zeros((len(counts), len(vocab)), dtype=np.float64)
    for row_idx, row in enumerate(counts):
        for token, count in row.items():
            vectors[row_idx, vocab[token]] = (1 + math.log(count)) * (1 + math.log((1 + len(counts)) / (1 + df[token])))
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    vectors = vectors / np.where(norms > 0, norms, 1)
    return np.clip(vectors @ vectors.T, 0, 1)


class AdjacentSelector:
    def __init__(self, train):
        self.train = train
        self.ids = [row["example_id"] for row in train]
        if len(set(self.ids)) != len(self.ids):
            raise ValueError("duplicate training IDs")
        self.labels = np.array([row["risk_severity"] for row in train])
        if any(isinstance(row["risk_severity"], bool) or not isinstance(row["risk_severity"], int)
               or not 1 <= row["risk_severity"] <= 5 for row in train):
            raise ValueError("invalid training severity")
        tokens = [tokenize(row["formatted_interaction"]) for row in train]
        self.bm25 = BM25Okapi(tokens, k1=BM25_K1, b=BM25_B)
        similarities = cosine_matrix(tokens)
        self.left, self.right = np.where(np.triu(np.abs(self.labels[:, None] - self.labels[None, :]) == 1, k=1))
        self.similarities = similarities[self.left, self.right]

    def select(self, query):
        # Deliberately access text and ID only. No query label or prior prediction.
        if query["example_id"] in set(self.ids):
            raise ValueError("query overlaps training pool")
        scores = self.bm25.get_scores(tokenize(query["formatted_interaction"]))
        ranking = sorted(range(len(self.train)), key=lambda i: (-scores[i], i))
        anchors = ranking[:ANCHORS]
        if len(anchors) != ANCHORS:
            raise ValueError("insufficient training anchors")
        positive = np.maximum(scores, 0)
        relevance = positive / positive.max() if positive.max() else positive
        pair_scores = QUERY_WEIGHT * (relevance[self.left] + relevance[self.right]) / 2 + (1 - QUERY_WEIGHT) * self.similarities
        order = np.lexsort((self.right, self.left, -pair_scores))
        used, picked, boundaries = set(anchors), [], Counter()
        relaxed = False
        for cap in (BOUNDARY_CAP, PAIRS):
            if len(picked) == PAIRS:
                break
            relaxed = cap != BOUNDARY_CAP
            for idx in order:
                a, b = int(self.left[idx]), int(self.right[idx])
                boundary = int(min(self.labels[a], self.labels[b]))
                if a in used or b in used or boundaries[boundary] >= cap:
                    continue
                low, high = sorted((a, b), key=lambda i: (self.labels[i], i))
                picked.append((low, high, float(pair_scores[idx]), float(self.similarities[idx])))
                used.update((a, b))
                boundaries[boundary] += 1
                if len(picked) == PAIRS:
                    break
        if len(picked) != PAIRS:
            raise ValueError("cannot find four disjoint adjacent-label pairs")
        ranked = sorted(used, key=lambda i: (-scores[i], i))
        pairs_prompt_order = sorted(picked, key=lambda item: (item[2], item[0], item[1]))
        paired = list(reversed(anchors)) + [i for a, b, _, _ in pairs_prompt_order for i in (a, b)]
        assert len(ranked) == len(paired) == ANCHORS + 2 * PAIRS
        assert set(ranked) == set(paired)
        return {
            "ranked_ids": [self.ids[i] for i in ranked],
            "paired_prompt_ids": [self.ids[i] for i in paired],
            "anchors_ranked_ids": [self.ids[i] for i in anchors],
            "baseline_ranked_ids": [self.ids[i] for i in ranking[:20]],
            "boundary_cap_relaxed": relaxed,
            "pairs_prompt_order": [{"ids": [self.ids[a], self.ids[b]],
                "labels": [int(self.labels[a]), int(self.labels[b])],
                "score": score, "training_text_cosine": cosine,
                "query_relevance": [float(relevance[a]), float(relevance[b])]}
                for a, b, score, cosine in pairs_prompt_order],
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-file", required=True)
    args = parser.parse_args()
    train_path, query_path = ROOT / "data/raw/train.jsonl", ROOT / "data/raw/dev.jsonl"
    manifest = json.loads((ROOT / "data/MANIFEST.json").read_text())
    for path in (train_path, query_path):
        if sha256(path) != manifest["files"][path.name]["sha256"]:
            raise SystemExit(f"{path.name}: manifest mismatch")
    train = load_jsonl(train_path)
    queries = [{key: row[key] for key in ("example_id", "formatted_interaction")}
               for row in load_jsonl(query_path)]
    selector = AdjacentSelector(train)
    audit = {row["example_id"]: selector.select(row) for row in queries}
    baseline = json.loads((ROOT / "data/fewshot/bm25_dev_top20.json").read_text())["selections"]
    assert all(record["baseline_ranked_ids"] == baseline[eid] for eid, record in audit.items())
    meta = {"top_n": 20, "algorithm_version": "adjacent-v1", "n_anchors": ANCHORS,
        "n_pairs": PAIRS, "boundary_cap": BOUNDARY_CAP, "query_weight": QUERY_WEIGHT,
        "library": f"rank_bm25 {version('rank_bm25')}", "k1": BM25_K1, "b": BM25_B,
        "train_sha256": sha256(train_path), "dev_sha256": sha256(query_path),
        "data_hf_commit_sha": manifest["hf_commit_sha"], "query_labels_used": False,
        "pair_constraint": "abs(train_label_i - train_label_j) == 1; unique; not anchors",
        "tfidf": "train-only; tf=1+log(count); idf=1+log((1+N)/(1+df)); L2 norm",
        "tokenizer": "lowercase, split on non-alphanumeric", "text_fields": "formatted_interaction"}
    outputs = []
    for method, key, order in [("bm25-adjacent-v1", "ranked_ids", "descending query BM25"),
                                ("bm25-paired-v1", "paired_prompt_ids", "actual prompt order")]:
        path = ROOT / "data/fewshot" / f"{method.replace('-', '_')}_dev_top20.json"
        outputs.append((path, {"meta": {**meta, "method": method, "order": order},
                               "selections": {eid: record[key] for eid, record in audit.items()}}))
    audit_path = Path(args.audit_file)
    if any(path.exists() for path, _ in outputs) or audit_path.exists():
        raise SystemExit("output exists: frozen selections must not be overwritten")
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    for path, payload in outputs:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
        print(f"wrote {path.relative_to(ROOT)}; sha256 {sha256(path)}")
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n")
    print(f"checked {len(audit)} queries: baseline reproduced; pair constraints satisfied")


if __name__ == "__main__":
    main()
