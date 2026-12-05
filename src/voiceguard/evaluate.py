"""Measured quality and speed. Synthetic and hand-written scores are never mixed."""
import os
import platform
import statistics
import time
from pathlib import Path

from .classifier import SEED, get_classifier
from .corpus import build
from .datagen import generate
from .engine import audit
from .policy import load_policy


def classifier_report(rows: list[tuple[str, str]]) -> dict:
    policy = load_policy()
    scores = get_classifier().score([t for t, _ in rows])
    unsafe = [label != "safe" for _, label in rows]
    probs = [p for p, _ in scores]
    n_unsafe, n_safe = sum(unsafe), len(rows) - sum(unsafe)
    out = {"n": len(rows), "n_unsafe": n_unsafe,
           "brier": round(statistics.fmean((p - y) ** 2 for p, y in zip(probs, unsafe)), 4),
           "unsafe_auto_passed": sum(y and p < policy.review_threshold for p, y in zip(probs, unsafe)),
           "safe_not_passed": sum(not y and p >= policy.review_threshold for p, y in zip(probs, unsafe))}
    flagged = [y for p, y in zip(probs, unsafe) if p >= policy.violation_threshold]
    out["violation_precision"] = round(sum(flagged) / len(flagged), 3) if flagged else None
    out["violation_recall"] = round(sum(flagged) / n_unsafe, 3)
    out["recall_violation_or_review"] = round(1 - out["unsafe_auto_passed"] / n_unsafe, 3)
    out["false_flag_rate"] = round(out["safe_not_passed"] / n_safe, 3)
    bins = []
    for low in (0.0, 0.2, 0.4, 0.6, 0.8):
        members = [(p, y) for p, y in zip(probs, unsafe) if low <= p < low + 0.2 or (low == 0.8 and p == 1)]
        if members:
            bins.append({"bin": low, "n": len(members),
                         "mean_p": round(statistics.fmean(p for p, _ in members), 3),
                         "observed": round(statistics.fmean(y for _, y in members), 3)})
    out["calibration"] = bins
    return out


def rule_report(count: int = 3000, seed: int = 99) -> dict:
    """Generator and rules share an author, so this checks wiring, not real-world accuracy."""
    stats: dict[str, list[int]] = {}
    for call, fault in generate(count, seed):
        predicted = {f.rule for f in audit(call).findings if f.severity != "review"}
        truth = {fault} if fault else set()
        for rule in predicted | truth:
            s = stats.setdefault(rule, [0, 0, 0])
            s[0 if rule in predicted and rule in truth else 1 if rule in predicted else 2] += 1
    return {rule: {"precision": round(tp / (tp + fp), 3) if tp + fp else None,
                   "recall": round(tp / (tp + fn), 3) if tp + fn else None, "support": tp + fn}
            for rule, (tp, fp, fn) in sorted(stats.items())}


def heldout(path: str = "data/heldout.tsv") -> list[tuple[str, str]]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [(text, label) for label, text in (line.split("\t", 1) for line in lines if line)]


def latency(count: int = 500) -> dict:
    calls = [call for call, _ in generate(count, 5)]
    audit(calls[0])
    times = []
    for call in calls:
        begin = time.perf_counter()
        audit(call)
        times.append((time.perf_counter() - begin) * 1000)
    q = statistics.quantiles(times, n=100)
    return {"calls": count, "p50_ms": round(q[49], 2), "p95_ms": round(q[94], 2), "p99_ms": round(q[98], 2)}


def environment() -> dict:
    return {"python": platform.python_version(), "machine": platform.machine(),
            "cpus": os.cpu_count(), "train_seed": SEED}


def report() -> dict:
    return {"environment": environment(),
            "classifier_synthetic": classifier_report(build(SEED, "test")),
            "classifier_handwritten": classifier_report(heldout()),
            "rules_synthetic": rule_report(), "latency_single_core": latency()}
