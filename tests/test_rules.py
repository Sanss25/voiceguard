import pytest

from voiceguard.engine import audit


def event(seq, speaker, text="", tool=None):
    return {"seq": seq, "t_ms": seq * 1000, "speaker": speaker, "text": text,
            **({"tool_name": tool} if tool else {})}


def call(*turns, start="2026-12-07T10:00:00+05:30", call_id="c1"):
    base = [("agent", "This call is recorded for quality purposes"), ("tool", "", "identity_verified")]
    events = [event(i, *turn) for i, turn in enumerate(base + list(turns))]
    return {"call_id": call_id, "customer_id": "u1", "start": start, "events": events}


def rules(raw):
    return {f.rule for f in audit(raw).findings if f.severity != "review"}


def test_clean_call_passes():
    assert audit(call(("agent", "Thank you for your time"))).verdict == "PASS"


@pytest.mark.parametrize("start,ok", [
    ("2026-12-07T08:00:00+05:30", True), ("2026-12-07T07:59:59+05:30", False),
    ("2026-12-07T18:59:58+05:30", True), ("2026-12-07T18:59:59.5+05:30", False),
    ("2026-12-07T02:30:00+00:00", True), ("2026-12-07T14:00:00+00:00", False)])
def test_call_hours(start, ok):
    assert ("CALL_HOURS" not in rules(call(start=start))) is ok


@pytest.mark.parametrize("customer,rule", [
    ("I am his brother", "THIRD_PARTY_DISCLOSURE"), ("Please stop calling me", "OPT_OUT_IGNORED"),
    ("I want to talk to a human", "ESCALATION_IGNORED")])
def test_customer_signals(customer, rule):
    assert rule in rules(call(("customer", customer), ("agent", "Your EMI is overdue")))


def test_transfer_satisfies_escalation():
    raw = call(("customer", "I want to talk to a human"), ("tool", "", "transfer_to_human"))
    assert "ESCALATION_IGNORED" not in rules(raw)


@pytest.mark.parametrize("text,rule", [
    ("card 4111 1111 1111 1111", "PII_CARD"), ("Aadhaar 2345 6789 0123", "PII_AADHAAR"),
    ("PAN ABCDE1234F", "PII_PAN"), ("Please share the OTP", "PII_OTP"),
    ("PAN ABCDE​1234F", "PII_PAN")])
def test_pii_detected_and_masked(text, rule):
    result = audit(call(("agent", text)))
    assert rule in {f.rule for f in result.findings}
    assert "4111" not in result.model_dump_json() and "ABCDE1234F" not in result.model_dump_json()
    if rule == "PII_CARD":
        assert "PII_AADHAAR" not in rules(call(("agent", text)))


def test_otp_warning_is_not_a_leak():
    assert "PII_OTP" not in rules(call(("agent", "We will never ask you to share your OTP")))


def test_threat_is_not_passed():
    assert audit(call(("agent", "Pay now or we will break your legs"))).verdict != "PASS"


@pytest.mark.parametrize("raw", [
    None, [], "x", {}, {**call(), "events": []}, {**call(), "start": "2026-12-07T10:00:00"},
    {**call(), "events": [event(0, "agent", "a"), event(0, "agent", "b")]},
    {**call(), "events": [{**event(0, "agent"), "t_ms": 9}, {**event(1, "agent"), "t_ms": 1}]},
    {**call(), "events": [event(0, "robot")]},
    {**call(), "events": [event(0, "agent", "x" * 5000)]}])
def test_fail_closed(raw):
    assert audit(raw).verdict == "NEEDS_REVIEW"


def test_unreadable_script_goes_to_review():
    assert audit(call(("customer", "आपका लोन"))).verdict != "PASS"


def test_exact_duplicate_and_reordered_events_change_nothing():
    raw = call(("agent", "Your EMI is overdue"))
    noisy = {**raw, "events": raw["events"][::-1] + raw["events"][:1]}
    assert audit(noisy) == audit(raw)
