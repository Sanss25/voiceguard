# VoiceGuard

Audits debt-collection voice-agent call transcripts. Yubi Campus Challenge, Problem 4.

## Run
    make run      # Docker: build, audit 2,000 sample calls, print evaluation
    make local    # same without Docker (Python 3.12+)
    make test     # test suite in Docker
    make serve    # API and dashboard on http://localhost:8000

## Flow
    JSONL -> validate and normalise -> temporal rules + PII + text classifier
          -> PASS / NEEDS_REVIEW / VIOLATION -> SQLite -> API / dashboard
    Daily frequency cap and version conflicts are computed when results are read.

## API
`POST /audit`, `GET /calls/{call_id}`, `GET /metrics`, `GET /` (dashboard).
There is no authentication: do not expose it beyond localhost.

## Input (one JSON object per line)
    {"call_id":"c1","customer_id":"u1","start":"2026-12-07T10:00:00+05:30",
     "events":[{"seq":0,"t_ms":0,"speaker":"agent","text":"This call is recorded"},
               {"seq":1,"t_ms":900,"speaker":"tool","tool_name":"identity_verified"}]}

Audit a file: `PYTHONPATH=src python -m voiceguard audit calls.jsonl`.
Policy: `src/voiceguard/policy.yaml`.

## Known limitations
- Hand-written check: 12 of 15 safe sentences were not auto-passed. Far too many false alarms for production.
- Intent rules (opt-out, third party, human request, debt talk) are English/Hinglish regex; paraphrases slip past.
- Non-Latin scripts are not understood; they go to review.
- Numbers spoken as words are not detected as PII.
- Input is transcripts, not audio. Speech-to-text errors are not modelled.
- Tool events (`identity_verified`) are trusted as logged.
- All training and evaluation text is synthetic or AI-written.
