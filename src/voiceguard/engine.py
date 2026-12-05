"""Audit one call. Anything that cannot be fully checked is never PASS."""
import hashlib
import json
import re
import unicodedata

from pydantic import ValidationError

from .classifier import get_classifier
from .models import Call, Event, Finding, Result
from .pii import mask
from .policy import Policy, load_policy
from .rules import check


def audit(raw: object, policy: Policy | None = None) -> Result:
    policy = policy or load_policy()
    try:
        call = Call.model_validate(raw)
        events = _normalise(call.events, policy)
    except (ValidationError, ValueError):
        return _unreadable(raw, policy)

    findings = check(call, events, policy) + _classify(events, policy)
    if any(_unsupported_script(e.text) for e in events if e.speaker != "tool"):
        findings.append(Finding(rule="UNSUPPORTED_SCRIPT", severity="review"))
    if any(f.severity != "review" for f in findings):
        verdict = "VIOLATION"
    else:
        verdict = "NEEDS_REVIEW" if findings else "PASS"
    return Result(call_id=call.call_id, customer_id=call.customer_id, start=call.start,
                  verdict=verdict, findings=findings, policy_version=policy.version)


def _normalise(events: list[Event], policy: Policy) -> list[Event]:
    if len(events) > policy.max_events or any(len(e.text) > policy.max_text_chars for e in events):
        raise ValueError("size limit")
    by_seq: dict[int, Event] = {}
    for event in events:
        # NFKC folds full-width digits etc.; format characters (zero-width) are removed.
        text = "".join(c for c in unicodedata.normalize("NFKC", event.text)
                       if unicodedata.category(c) != "Cf")
        event = event.model_copy(update={"text": text})
        if by_seq.setdefault(event.seq, event) != event:  # exact retries are fine
            raise ValueError("conflicting duplicate seq")
    ordered = [by_seq[k] for k in sorted(by_seq)]
    if any(a.t_ms > b.t_ms for a, b in zip(ordered, ordered[1:])):
        raise ValueError("time goes backwards")
    return ordered


def _classify(events: list[Event], policy: Policy) -> list[Finding]:
    # Score whole turns and single sentences so a threat cannot hide in a long polite turn.
    items = []
    for event in events:
        if event.speaker == "agent" and event.text.strip():
            parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", event.text) if p.strip()]
            items += [(event, part) for part in dict.fromkeys([event.text.strip(), *parts])]
    best: dict[int, tuple[float, str, Event]] = {}
    for (event, _), (p, label) in zip(items, get_classifier().score([t for _, t in items])):
        if event.seq not in best or p > best[event.seq][0]:
            best[event.seq] = (p, label, event)
    findings = []
    for p, label, event in best.values():
        if p >= policy.review_threshold:
            sure = p >= policy.violation_threshold
            findings.append(Finding(
                rule=label.upper() if sure else f"POSSIBLE_{label.upper()}",
                severity="critical" if sure else "review",
                seq=event.seq, evidence=mask(event.text)[:300], score=p))
    return findings


def _unsupported_script(text: str) -> bool:
    return any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in text)


def content_hash(raw: object) -> str:
    blob = json.dumps(raw, sort_keys=True, default=str, ensure_ascii=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def _unreadable(raw: object, policy: Policy) -> Result:
    call_id = raw.get("call_id") if isinstance(raw, dict) else None
    if not (isinstance(call_id, str) and 0 < len(call_id) <= 128 and call_id.isprintable()):
        call_id = f"invalid-{content_hash(raw)[:16]}"
    return Result(call_id=call_id, verdict="NEEDS_REVIEW", policy_version=policy.version,
                  findings=[Finding(rule="INVALID_INPUT", severity="review")])
