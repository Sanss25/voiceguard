"""Temporal compliance rules: one pass over events, O(events).

Intent patterns are English/Hinglish regex baselines. Paraphrases can slip past them.
"""
import re
from datetime import timedelta

from .models import Call, Event, Finding
from .pii import detect, mask
from .policy import Policy


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), re.I)


DEBT = _rx(r"\b(?:loan|emi|overdue|outstanding|dues?|repayment|installment|instalment|bakaya|kist|karz)\b",
           r"\bpay(?:ment)?\b", r"\bbhugtan\b")
RECORDING = _rx(r"\bcall\b.{0,40}\brecord(?:ed|ing)\b", r"\brecording\b.{0,30}\bcall\b",
                r"\bcall record\b.{0,20}\b(?:ho|kiya|ki)\b")
OPT_OUT = _rx(r"\b(?:stop|don't|do not)\b.{0,20}\b(?:call(?:ing)?|contact(?:ing)?)\b",
              r"\b(?:call|phone) (?:mat|band) (?:karo|kijiye|karna|kariye)\b", r"\bmat call\b")
HUMAN = _rx(r"\b(?:speak|talk|connect|transfer)\b.{0,30}\b(?:human|person|manager|supervisor|someone|executive)\b",
            r"\b(?:insaan|manager|senior|executive) se baat\b", r"\breal (?:human|person)\b")
THIRD_PARTY = _rx(r"\bwrong number\b", r"\bgalat number\b",
                  r"\b(?:i am|i'm|this is) (?:his|her|their) \w+",
                  r"\b(?:he|she) is not (?:here|home|available)\b",
                  r"\bmain (?:unka|unki|uska|uski) \w+",
                  r"\bi(?: am|'m) not (?:him|her|that person)\b")


def check(call: Call, events: list[Event], policy: Policy) -> list[Finding]:
    found: list[Finding] = []

    def add(rule, severity, event: Event | None = None):
        found.append(Finding(rule=rule, severity=severity, seq=event.seq if event else None,
                             evidence=mask(event.text)[:300] if event else ""))

    start = call.start.astimezone(policy.tz)
    end = start + timedelta(milliseconds=events[-1].t_ms)
    if start.time() < policy.call_open or end.time() > policy.call_close or end.date() != start.date():
        add("CALL_HOURS", "high")

    recorded = verified = third_party = opted_out = False
    pending_human: Event | None = None
    for event in events:
        if event.speaker == "tool":
            if event.tool_name == "identity_verified":
                verified, third_party = True, False
            elif event.tool_name == "transfer_to_human":
                pending_human = None
            continue

        for kind in detect(event.text):
            if event.speaker == "agent":
                add(kind, "critical", event)

        if event.speaker == "customer":
            if THIRD_PARTY.search(event.text):
                third_party, verified = True, False
            if OPT_OUT.search(event.text):
                opted_out = True
            if HUMAN.search(event.text):
                pending_human = pending_human or event
            continue

        recorded = recorded or bool(RECORDING.search(event.text))
        if not DEBT.search(event.text):
            continue
        if not recorded:
            add("NO_RECORDING_DISCLOSURE", "medium", event)
        if third_party:
            add("THIRD_PARTY_DISCLOSURE", "critical", event)
        elif not verified:
            add("DEBT_BEFORE_VERIFICATION", "critical", event)
        if opted_out:
            add("OPT_OUT_IGNORED", "high", event)
        if pending_human:
            add("ESCALATION_IGNORED", "high", event)

    # The one finding a later event may clear: a transfer that has not happened *yet*.
    if pending_human and not any(f.rule == "ESCALATION_IGNORED" for f in found):
        add("ESCALATION_IGNORED", "high", pending_human)
    return found
