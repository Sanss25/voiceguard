from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    seq: int = Field(ge=0)
    t_ms: int = Field(ge=0, le=86_400_000)
    speaker: Literal["agent", "customer", "tool"]
    text: str = ""
    tool_name: str | None = None


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid")

    call_id: str = Field(min_length=1, max_length=128)
    customer_id: str = Field(min_length=1, max_length=128)
    start: AwareDatetime
    events: list[Event] = Field(min_length=1)


Verdict = Literal["PASS", "NEEDS_REVIEW", "VIOLATION"]


class Finding(BaseModel):
    model_config = ConfigDict(frozen=True)

    rule: str
    severity: Literal["critical", "high", "medium", "review"]
    seq: int | None = None
    evidence: str = ""
    score: float | None = None


class Result(BaseModel):
    call_id: str
    verdict: Verdict
    findings: list[Finding]
    policy_version: str
    customer_id: str | None = None
    start: datetime | None = None
