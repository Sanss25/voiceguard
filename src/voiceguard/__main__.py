import argparse
import json
import os
import tempfile
import time

from . import datagen, pipeline
from .evaluate import environment, report
from .policy import load_policy
from .store import Store


def main() -> None:
    parser = argparse.ArgumentParser(prog="voiceguard")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("demo", "audit", "eval", "serve", "bench"):
        p = sub.add_parser(name)
        p.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
        p.add_argument("--db", default="voiceguard.db")
        if name in ("demo", "bench"):
            p.add_argument("--calls", type=int, default=2000 if name == "demo" else 100_000)
        if name == "audit":
            p.add_argument("input")
        if name == "serve":
            p.add_argument("--host", default="127.0.0.1")
            p.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.command == "eval":
        print(json.dumps(report(), indent=2))
    elif args.command == "serve":
        import uvicorn

        from .api import create_app
        uvicorn.run(create_app(args.db), host=args.host, port=args.port)
    elif args.command == "audit":
        store = Store(args.db, load_policy())
        with open(args.input, encoding="utf-8", errors="replace") as lines:
            print(json.dumps(pipeline.run(lines, store, args.workers)))
        print(json.dumps(store.metrics(), indent=2))
    else:  # demo / bench: fresh temporary database
        with tempfile.TemporaryDirectory() as tmp:
            source = os.path.join(tmp, "calls.jsonl")
            datagen.write(source, args.calls)
            store = Store(os.path.join(tmp, "audit.db"), load_policy())
            begin = time.perf_counter()
            with open(source, encoding="utf-8") as lines:
                counts = pipeline.run(lines, store, args.workers)
            elapsed = time.perf_counter() - begin
            print(json.dumps({**counts, "workers": args.workers, "seconds": round(elapsed, 2),
                              "calls_per_second": round(args.calls / elapsed, 1),
                              **environment()}, indent=2))
            print(json.dumps(store.metrics(), indent=2))
        if args.command == "demo":
            print(json.dumps(report(), indent=2))


if __name__ == "__main__":
    main()
