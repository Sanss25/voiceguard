import json
import random

from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from voiceguard import pipeline
from voiceguard.api import create_app
from voiceguard.datagen import generate
from voiceguard.engine import audit, content_hash
from voiceguard.policy import load_policy
from voiceguard.store import Store

LINES = ["Your EMI is overdue", "Please stop calling me", "I am his brother", "PAN ABCDE1234F",
         "Thank you", "This call is recorded", "I want to talk to a human", "We will break your legs"]
turn = st.tuples(st.sampled_from(["agent", "customer"]), st.one_of(st.sampled_from(LINES), st.text(max_size=60)))
turns = st.lists(turn, min_size=1, max_size=8)
FAST = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


def build(items):
    return {"call_id": "p", "customer_id": "u", "start": "2026-12-07T10:00:00+05:30",
            "events": [{"seq": i, "t_ms": i * 100, "speaker": s, "text": t} for i, (s, t) in enumerate(items)]}


def keys(result):
    return {(f.rule, f.seq) for f in result.findings
            if f.severity != "review" and f.rule != "ESCALATION_IGNORED"}


@FAST
@given(turns, turns)
def test_appending_never_erases_a_violation(first, more):
    assert keys(audit(build(first))) <= keys(audit(build(first + more)))


@FAST
@given(turns, st.randoms())
def test_deterministic_regardless_of_event_order(items, rnd):
    raw = build(items)
    shuffled = {**raw, "events": rnd.sample(raw["events"], len(raw["events"]))}
    assert audit(raw) == audit(shuffled)


@FAST
@given(st.recursive(st.none() | st.booleans() | st.integers() | st.text(),
                    lambda c: st.lists(c) | st.dictionaries(st.text(), c), max_leaves=10))
def test_arbitrary_json_never_passes(value):
    assert audit(value).verdict == "NEEDS_REVIEW"


def stored(tmp_path, name, calls):
    store = Store(str(tmp_path / name), load_policy())
    for raw in calls:
        store.save([(content_hash(raw), audit(raw))])
    return store


def test_retries_and_arrival_order(tmp_path):
    calls = [c for c, _ in generate(40)]
    for c in calls[:6]:
        c["customer_id"] = "same"
        c["start"] = "2026-12-07T10:00:00+05:30"
    once = stored(tmp_path, "a.db", calls)
    messy = calls * 2
    random.Random(1).shuffle(messy)
    again = stored(tmp_path, "b.db", messy)
    assert once.results() == again.results()
    assert once.metrics()["calls"] == 40
    assert once.metrics()["calls_per_rule"]["FREQUENCY_CAP"] == 3


def test_conflicting_versions_never_pass(tmp_path):
    clean = next(c for c, fault in generate(50) if fault is None)
    changed = {**clean, "customer_id": "other"}
    a = stored(tmp_path, "a.db", [clean, changed]).results()
    assert a == stored(tmp_path, "b.db", [changed, clean]).results()
    assert a[0]["verdict"] != "PASS"


def test_worker_count_does_not_change_results(tmp_path):
    lines = [json.dumps(c) for c, _ in generate(120)] + ["{broken"]
    views = []
    for workers in (1, 3):
        store = Store(str(tmp_path / f"{workers}.db"), load_policy())
        counts = pipeline.run(lines + lines[:10], store, workers, chunk=7)
        assert counts == {"read": 131, "new": 121, "duplicates": 10}
        views.append(store.results())
    assert views[0] == views[1]


def test_api(tmp_path):
    with TestClient(create_app(str(tmp_path / "api.db"))) as client:
        raw = build([("agent", "<script>alert(1)</script> your EMI")])
        assert client.post("/audit", json=raw).json()["verdict"] == "VIOLATION"
        assert client.get("/calls/p").status_code == 200
        assert client.get("/calls/nope").status_code == 404
        assert client.get("/metrics").json()["calls"] == 1
        assert "<script>" not in client.get("/").text
        assert client.post("/audit", content=b"x" * 1_000_001).status_code == 413
