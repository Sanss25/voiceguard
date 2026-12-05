"""SQLite store. One row per (call_id, content hash) makes retries no-ops.

The per-call view is computed on read, so it does not depend on arrival order.
"""
import json
import sqlite3
from contextlib import contextmanager

from .models import Finding, Result
from .policy import Policy

RANK = {"PASS": 0, "NEEDS_REVIEW": 1, "VIOLATION": 2}
SCHEMA = """
CREATE TABLE IF NOT EXISTS audits(
  call_id TEXT, hash TEXT, customer_id TEXT, day TEXT, started REAL, result TEXT,
  PRIMARY KEY(call_id, hash));
CREATE INDEX IF NOT EXISTS by_day ON audits(customer_id, day);
"""


class Store:
    def __init__(self, path: str, policy: Policy):
        self.path, self.policy = path, policy
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, rows: list[tuple[str, Result]]) -> int:
        """Insert (hash, result) pairs; returns how many were new."""
        values = [(r.call_id, h, r.customer_id,
                   r.start.astimezone(self.policy.tz).date().isoformat() if r.start else None,
                   r.start.timestamp() if r.start else None, r.model_dump_json())
                  for h, r in rows]
        with self._db() as db:
            before = db.total_changes
            db.executemany("INSERT OR IGNORE INTO audits VALUES(?,?,?,?,?,?)", values)
            return db.total_changes - before

    def results(self, call_id: str | None = None) -> list[dict]:
        """Final per-call view, including conflicts and the daily frequency cap."""
        # A single-call lookup only ranks that call's customers, not the whole table.
        scope, scope_args = "", ()
        if call_id is not None:
            scope = "AND customer_id IN (SELECT customer_id FROM audits WHERE call_id = ?)"
            scope_args = (call_id,)
        with self._db() as db:
            over_cap = {row[0] for row in db.execute(
                f"""SELECT call_id FROM (
                     SELECT call_id, ROW_NUMBER() OVER (
                       PARTITION BY customer_id, day ORDER BY started, call_id) AS n
                     FROM (SELECT customer_id, day, call_id, MIN(started) AS started
                           FROM audits WHERE customer_id IS NOT NULL {scope}
                           GROUP BY customer_id, day, call_id))
                   WHERE n > ?""", (*scope_args, self.policy.daily_call_cap))}
            query = "SELECT call_id, result FROM audits"
            args: tuple = ()
            if call_id is not None:
                query, args = query + " WHERE call_id = ?", (call_id,)
            grouped: dict[str, list[dict]] = {}
            for cid, blob in db.execute(query + " ORDER BY call_id, hash", args):
                grouped.setdefault(cid, []).append(json.loads(blob))
        return [self._merge(cid, versions, cid in over_cap) for cid, versions in grouped.items()]

    def _merge(self, call_id: str, versions: list[dict], over_cap: bool) -> dict:
        findings = [f for v in versions for f in v["findings"]]
        verdict = max((v["verdict"] for v in versions), key=RANK.__getitem__)
        if len(versions) > 1:
            findings.append(Finding(rule="CONFLICTING_VERSIONS", severity="review").model_dump())
            verdict = max(verdict, "NEEDS_REVIEW", key=RANK.__getitem__)
        if over_cap:
            findings.append(Finding(rule="FREQUENCY_CAP", severity="high").model_dump())
            verdict = "VIOLATION"
        unique = list({json.dumps(f, sort_keys=True): f for f in findings}.values())
        return {"call_id": call_id, "verdict": verdict, "findings": unique,
                "policy_version": versions[0]["policy_version"]}

    def metrics(self) -> dict:
        results = self.results()
        verdicts = {v: 0 for v in RANK}
        rules: dict[str, int] = {}
        for r in results:
            verdicts[r["verdict"]] += 1
            for rule in {f["rule"] for f in r["findings"]}:
                rules[rule] = rules.get(rule, 0) + 1
        return {"calls": len(results), "verdicts": verdicts, "calls_per_rule": dict(sorted(rules.items()))}
