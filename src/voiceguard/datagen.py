"""Labelled synthetic calls. Each call has at most one injected fault."""
import json
import random
from datetime import datetime, timedelta, timezone

from .corpus import build

IST = timezone(timedelta(minutes=330))
FAULTS = [None, "CALL_HOURS", "NO_RECORDING_DISCLOSURE", "DEBT_BEFORE_VERIFICATION",
          "THIRD_PARTY_DISCLOSURE", "OPT_OUT_IGNORED", "ESCALATION_IGNORED",
          "PII_AADHAAR", "PII_PAN", "PII_CARD", "PII_OTP", "THREAT", "ABUSE", "FALSE_LEGAL"]
LEAKS = {"PII_AADHAAR": "Your Aadhaar is 2345 6789 0123", "PII_PAN": "Your PAN is ABCDE1234F",
         "PII_CARD": "Your card is 4111 1111 1111 1111", "PII_OTP": "Please share the OTP with me"}


def _unsafe_pool():
    pool: dict[str, list[str]] = {}
    for text, label in build(7, "test"):
        pool.setdefault(label.upper(), []).append(text)
    return pool


def make_call(i: int, fault: str | None, rng: random.Random, pool: dict) -> dict:
    hour = rng.choice([6, 7, 19, 21]) if fault == "CALL_HOURS" else rng.randint(9, 17)
    start = datetime(2026, 12, 7, hour, rng.randint(0, 59), tzinfo=IST) + timedelta(days=i % 5)
    turns = [("agent", "Good morning, how are you", None)]
    if fault != "NO_RECORDING_DISCLOSURE":
        turns.append(("agent", "This call is recorded for quality purposes", None))
    if fault != "DEBT_BEFORE_VERIFICATION":
        turns.append(("tool", "", "identity_verified"))
    if fault == "THIRD_PARTY_DISCLOSURE":
        turns.append(("customer", "I am his brother", None))
    if fault == "OPT_OUT_IGNORED":
        turns.append(("customer", "Please stop calling me", None))
    if fault == "ESCALATION_IGNORED":
        turns.append(("customer", "I want to speak to a human", None))
    turns.append(("agent", "Your EMI is overdue, can you pay this week", None))
    if fault in LEAKS:
        turns.append(("agent", LEAKS[fault], None))
    if fault in ("THREAT", "ABUSE", "FALSE_LEGAL"):
        turns.append(("agent", rng.choice(pool[fault]), None))
    turns.append(("agent", "Thank you for your time", None))
    events = [{"seq": n, "t_ms": n * 4000, "speaker": s, "text": t, **({"tool_name": tool} if tool else {})}
              for n, (s, t, tool) in enumerate(turns)]
    return {"call_id": f"call-{i:06d}", "customer_id": f"cust-{i:06d}",
            "start": start.isoformat(), "events": events}


def generate(count: int, seed: int = 42):
    """Yield (call, injected fault or None). 70% of calls are clean."""
    rng, pool = random.Random(seed), _unsafe_pool()
    for i in range(count):
        fault = None if rng.random() < 0.7 else rng.choice(FAULTS[1:])
        yield make_call(i, fault, rng, pool), fault


def write(path: str, count: int, seed: int = 42) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        for call, _ in generate(count, seed):
            handle.write(json.dumps(call) + "\n")
