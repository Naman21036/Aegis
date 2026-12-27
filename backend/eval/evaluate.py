"""Reproducible evaluation and latency benchmark runner for DPDP Shield Phase 2.

Computes precision, recall, F1, false positive/negative counts, per-entity and
per-language metrics, and detection latency against a synthetic JSON corpus.
"""

from __future__ import annotations

import json
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.detection.engine import DetectionEngine


def _spans_match(
    gold_type: str,
    gold_start: int,
    gold_end: int,
    pred_type: str,
    pred_start: int,
    pred_end: int,
) -> bool:
    if gold_type != pred_type:
        return False
    # Exact match or >= 80% overlap (handles minor separator/space trimming differences)
    overlap = max(0, min(gold_end, pred_end) - max(gold_start, pred_start))
    gold_len = max(1, gold_end - gold_start)
    pred_len = max(1, pred_end - pred_start)
    return (overlap / gold_len >= 0.8) and (overlap / pred_len >= 0.8)


def _compute_prf(tp: int, fp: int, fn: int) -> dict[str, float | int]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fnr = fn / (tp + fn) if (tp + fn) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "fnr": round(fnr, 4),
    }


def evaluate_corpus(corpus_path: Path, *, enable_nlp: bool = True) -> dict[str, Any]:
    data = json.loads(corpus_path.read_text(encoding="utf-8"))
    samples = data["samples"]

    engine = DetectionEngine(enable_nlp=enable_nlp)
    engine.load_models()

    total_tp = total_fp = total_fn = 0
    neg_total = neg_fp_samples = 0

    by_entity: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # tp, fp, fn
    by_lang: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    latencies_ms: list[float] = []
    errors: list[dict[str, Any]] = []

    for sample in samples:
        text = sample["text"]
        lang = sample["language"]
        gold_entities = sample["entities"]

        t0 = time.perf_counter()
        result = engine.detect(text, language=lang)
        latencies_ms.append((time.perf_counter() - t0) * 1000)

        preds = result.entities
        matched_pred: set[int] = set()

        for g in gold_entities:
            g_type = g["entity_type"]
            g_start = g["start"]
            g_end = g["end"]
            found_idx = None
            for idx, p in enumerate(preds):
                if idx in matched_pred:
                    continue
                if _spans_match(g_type, g_start, g_end, p.entity_type.value, p.start, p.end):
                    found_idx = idx
                    break
            if found_idx is not None:
                matched_pred.add(found_idx)
                total_tp += 1
                by_entity[g_type][0] += 1
                by_lang[lang][0] += 1
            else:
                total_fn += 1
                by_entity[g_type][2] += 1
                by_lang[lang][2] += 1
                errors.append(
                    {
                        "sample_id": sample["id"],
                        "language": lang,
                        "kind": "FN",
                        "entity_type": g_type,
                    }
                )

        sample_fp = 0
        for idx, p in enumerate(preds):
            if idx not in matched_pred:
                sample_fp += 1
                total_fp += 1
                by_entity[p.entity_type.value][1] += 1
                by_lang[lang][1] += 1
                errors.append(
                    {
                        "sample_id": sample["id"],
                        "language": lang,
                        "kind": "FP",
                        "entity_type": p.entity_type.value,
                        "recognizer": p.recognizer,
                    }
                )

        if not gold_entities:
            neg_total += 1
            if sample_fp > 0:
                neg_fp_samples += 1

    sorted_lat = sorted(latencies_ms)
    p50 = statistics.median(sorted_lat) if sorted_lat else 0.0
    p95 = sorted_lat[int(0.95 * (len(sorted_lat) - 1))] if sorted_lat else 0.0

    # Larger realistic payload latency benchmark (~2 KB text)
    sample_block = " ".join(s["text"] for s in samples[:8])
    long_text = (sample_block + "\n") * 4
    long_runs: list[float] = []
    for _ in range(10):
        t0 = time.perf_counter()
        engine.detect(long_text, language="auto")
        long_runs.append((time.perf_counter() - t0) * 1000)

    return {
        "dataset_version": data["version"],
        "sample_count": len(samples),
        "nlp_status": engine.nlp_status,
        "nlp_model": engine.nlp_model,
        "overall": _compute_prf(total_tp, total_fp, total_fn),
        "negative_sample_fpr": round(neg_fp_samples / neg_total, 4) if neg_total else 0.0,
        "negative_samples": neg_total,
        "negative_samples_with_fp": neg_fp_samples,
        "per_entity": {k: _compute_prf(*v) for k, v in sorted(by_entity.items())},
        "per_language": {k: _compute_prf(*v) for k, v in sorted(by_lang.items())},
        "latency_ms": {
            "mean": round(statistics.mean(sorted_lat), 3) if sorted_lat else 0.0,
            "p50": round(p50, 3),
            "p95": round(p95, 3),
            "max": round(max(sorted_lat), 3) if sorted_lat else 0.0,
            "long_text_chars": len(long_text),
            "long_text_mean_ms": round(statistics.mean(long_runs), 3),
        },
        "errors": errors,
    }


def main() -> None:
    corpus_path = Path(__file__).parent / "synthetic_corpus_v1.json"
    report = evaluate_corpus(corpus_path, enable_nlp=True)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
