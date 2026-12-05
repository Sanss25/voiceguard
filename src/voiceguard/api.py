import html
import os
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from .classifier import get_classifier
from .engine import audit, content_hash
from .policy import load_policy
from .store import RANK, Store

MAX_BODY = 1_000_000


def create_app(db_path: str | None = None) -> FastAPI:
    policy = load_policy()
    store = Store(db_path or os.getenv("VOICEGUARD_DB", "voiceguard.db"), policy)

    @asynccontextmanager
    async def lifespan(_):
        get_classifier()
        yield

    app = FastAPI(title="VoiceGuard", lifespan=lifespan)

    @app.middleware("http")
    async def limit(request: Request, call_next):
        if request.method == "POST":
            size = request.headers.get("content-length", "")
            if not size.isdigit() or int(size) > MAX_BODY:
                return JSONResponse({"detail": "body too large or length missing"}, 413)
        return await call_next(request)

    @app.post("/audit")
    def post_audit(call: dict = Body(...)):
        result = audit(call, policy)
        store.save([(content_hash(call), result)])
        return store.results(result.call_id)[0]

    @app.get("/calls/{call_id}")
    def get_call(call_id: str):
        found = store.results(call_id)
        if not found:
            raise HTTPException(404, "unknown call_id")
        return found[0]

    @app.get("/metrics")
    def metrics():
        return store.metrics()

    @app.get("/", response_class=HTMLResponse)
    def dashboard():
        summary = store.metrics()
        flagged = sorted((r for r in store.results() if r["verdict"] != "PASS"),
                         key=lambda r: (-RANK[r["verdict"]], r["call_id"]))[:100]
        esc = lambda v: html.escape(str(v))
        cards = "".join(f"<div class=card><b>{n}</b>{esc(k)}</div>" for k, n in summary["verdicts"].items())
        rules = "".join(f"<tr><td>{esc(k)}</td><td>{n}</td></tr>" for k, n in summary["calls_per_rule"].items())
        rows = "".join(
            f"<tr><td><a href='calls/{html.escape(r['call_id'], quote=True)}'>{esc(r['call_id'])}</a></td>"
            f"<td>{r['verdict']}</td><td>{esc(', '.join(sorted({f['rule'] for f in r['findings']})))}</td>"
            f"<td>{esc(next((f['evidence'] for f in r['findings'] if f['evidence']), ''))}</td></tr>"
            for r in flagged)
        return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                "<title>VoiceGuard</title><style>body{font:14px system-ui;margin:24px}"
                ".card{display:inline-block;border:1px solid #ccc;border-radius:8px;padding:12px 24px;margin:0 8px 8px 0}"
                ".card b{display:block;font-size:28px}table{border-collapse:collapse;margin:12px 0}"
                "td,th{border:1px solid #ddd;padding:6px 10px;text-align:left}</style>"
                f"<h1>VoiceGuard audit</h1><p>{summary['calls']} calls, policy {esc(policy.version)}</p>{cards}"
                f"<h2>Calls per rule</h2><table>{rules}</table><h2>Needs attention (first 100)</h2>"
                f"<table><tr><th>Call<th>Verdict<th>Rules<th>Evidence (masked)</tr>{rows}</table>")

    return app
