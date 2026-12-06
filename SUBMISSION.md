# Submission Header: Problem 4, AI Voice Agent Safety & Invariant Verification
Candidate Name: Sanskruti Udage
Institution & Roll Identifier: VIT Bhopal | 23BAI10684
GitHub Repository Link: https://github.com/Sanss25/voiceguard
Target Commit Hash: [SHA, give the final one to your coordinator]

## 1. Problem Definition
An autonomous collection agent makes 100,000 calls a day. Each must be audited for policy and safety breaches, with exact evidence, and a call that cannot be checked must never be reported safe.

## 2. Solution Approach
1. Upload JSONL transcripts or POST one call.
2. Input is validated and normalised.
3. Rules check hours (08:00-19:00 IST), recording disclosure, identity before debt talk, third-party disclosure, opt-out, human escalation and PII; a classifier scores threats, abuse and false legal claims.
4. The call is marked PASS, NEEDS_REVIEW or VIOLATION.
5. A reviewer reads rule ids and masked evidence on the dashboard.

Use case: a compliance team works the flagged queue each day.

Trade-offs: deterministic rules where order matters (explainable, testable, weak on paraphrase); a small TF-IDF model instead of an LLM (no per-call cost or network, deterministic, much weaker understanding); thresholds favour review over passing.

## 3. User Interface
One server-rendered page: verdict counts, calls per rule, first 100 flagged calls with evidence, linking to JSON detail.

## 4. Architecture
Formulation: a call is an event sequence ordered by `seq`. Rules are predicates over state (recorded, verified, third party, opted out, pending human). For text, risk p = 1 - P(safe); p >= 0.75 is a violation, 0.30 <= p < 0.75 is review.

- State machine: one pass, O(events).
- Word and character n-gram TF-IDF with sigmoid-calibrated logistic regression; character n-grams tolerate Hinglish spelling.
- Process pool (the work is CPU-bound) with at most two chunks per worker in flight; a single SQLite writer.
- Primary key (call_id, content hash).

## 5. Invariants, Concurrency, Edge Cases
- Unparseable, naive-timestamp, conflicting-sequence, backwards-time or oversized input is never PASS.
- Retries never double count.
- Stored results do not depend on arrival order or worker count.
- Appending events never removes a violation. Exception: a pending human transfer can still happen.
- Two versions of one call_id never yield PASS.

Tested with unit and property tests: hour boundaries, time zones, zero-width characters, card versus Aadhaar, reordered and duplicated events, arbitrary JSON, HTML injection. No latency bound is guaranteed.

## 6. Benchmarks
Environment: Python 3.12.3, 2 vCPU Intel Xeon 2.10 GHz, 7 GB RAM, no Docker, synthetic calls of about 5 turns.

| Workers | 100,000 calls | Calls/s |
|---|---|---|
| 1 | 540.3 s | 185 |
| 2 | 270.6 s | 370 |

Single-call latency (500 calls): p50 4.6 ms, p95 7.0 ms, p99 7.6 ms.

| Classifier | Synthetic (n=119) | Hand-written (n=38) |
|---|---|---|
| Violation precision | 1.00 | 0.86 |
| Violation recall | 1.00 | 0.52 |
| Unsafe caught (violation or review) | 82/82 | 23/23 |
| Safe not auto-passed | 0/37 | 12/15 |
| Brier score | 0.012 | 0.145 |

Hand-written calibration (mean p / observed unsafe): .31/.00, .52/.40, .73/.83, .90/1.00.

Read these carefully. Synthetic test sentences share templates with training. Rule precision and recall are 1.00 on 3,000 generated calls, which only shows wiring is correct: one author wrote both. The hand-written set was also AI-written and is small. Its 80% false-alarm rate is the main weakness.

## 7. Trade-offs and 10x Limits
Scoring runs per call, favouring simplicity over batch speed. The frequency cap is computed on read, buying order independence at query cost. `/metrics` and the dashboard load every row, and SQLite has one writer. At 10x: batch scoring across calls, maintained aggregate tables, Postgres partitioned by day, a durable queue partitioned by customer, stateless workers. Better accuracy needs labelled real transcripts and a multilingual encoder for the review band.

## 8. AI Assistance Audit Log
Claude (Anthropic) wrote the code, tests, data and this draft. Antigravity (Gemini) pinned the base image digest and ran local verification.
Flaws found and fixed (details in AI_LOG.md):
- A card number was labelled Aadhaar: now digit runs are classified by length and Luhn.
- An explicit threat passed the starter: classifier and review band added.
- A Devanagari debt statement passed: unsupported scripts now go to review.
- Single-call lookup ranked the whole database: query now scoped to that customer.
