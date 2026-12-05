"""Bounded multiprocessing: at most 2 chunks per worker are in flight."""
import json
import multiprocessing as mp
from collections import deque
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from typing import Iterable, Iterator

from .classifier import get_classifier
from .engine import audit, content_hash
from .models import Result
from .store import Store


def _parse(line: str) -> object:
    try:
        return json.loads(line)
    except (ValueError, RecursionError):
        return {"unparseable": line[:10_000]}


def _work(lines: list[str]) -> list[tuple[str, Result]]:
    out = []
    for line in lines:
        raw = _parse(line)
        out.append((content_hash(raw), audit(raw)))
    return out


def _chunks(lines: Iterable[str], size: int) -> Iterator[list[str]]:
    iterator = (line for line in lines if line.strip())
    while chunk := list(islice(iterator, size)):
        yield chunk


def run(lines: Iterable[str], store: Store, workers: int = 2, chunk: int = 200) -> dict:
    seen = new = 0

    def drain(rows):
        nonlocal seen, new
        seen += len(rows)
        new += store.save(rows)

    context = mp.get_context("spawn")
    with ProcessPoolExecutor(workers, mp_context=context, initializer=get_classifier) as pool:
        pending: deque = deque()
        for batch in _chunks(lines, chunk):
            pending.append(pool.submit(_work, batch))
            if len(pending) >= workers * 2:
                drain(pending.popleft().result())
        while pending:
            drain(pending.popleft().result())
    return {"read": seen, "new": new, "duplicates": seen - new}
