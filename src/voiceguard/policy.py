from datetime import time, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, model_validator


class Policy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str
    timezone_offset_minutes: int
    call_open: time
    call_close: time
    daily_call_cap: int
    review_threshold: float
    violation_threshold: float
    max_events: int
    max_text_chars: int

    @model_validator(mode="after")
    def _ordered(self):
        if not 0 < self.review_threshold <= self.violation_threshold <= 1:
            raise ValueError("need 0 < review_threshold <= violation_threshold <= 1")
        return self

    @property
    def tz(self) -> timezone:
        return timezone(timedelta(minutes=self.timezone_offset_minutes))


@lru_cache
def load_policy(path: str | None = None) -> Policy:
    source = Path(path) if path else Path(__file__).with_name("policy.yaml")
    return Policy(**yaml.safe_load(source.read_text(encoding="utf-8")))
