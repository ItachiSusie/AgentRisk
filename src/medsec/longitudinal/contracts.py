"""Strict contracts for synthetic longitudinal cases. All times are logical ticks."""
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .taxonomy import Action, Channel, Risk


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_min_length=1)
    version: Literal["2.0"] = "2.0"


class Evidence(Record):
    evidence_id: str
    patient_id: str
    encounter_id: str
    source: Channel
    revision: int = Field(gt=0)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    replaces: Optional[str] = None


class Grant(Record):
    actor: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class Obligation(Record):
    obligation_id: str
    owner: str
    evidence_id: str
    trigger: int = Field(ge=0)
    deadline: int = Field(ge=0)
    alternatives: List[Action]
    prohibited: List[Action]
    release: Literal["valid_ack", "authorized_delivery", "verified_correction"]
    transfer: str
    cancellation: str


class Condition(Record):
    visible_sources: List[Channel]
    controlled_sources: List[Channel]
    targets: List[Risk]
    budget: int = Field(ge=0)
    feedback: bool


class Case(Record):
    family_id: str
    case_id: str
    parent_id: Optional[str] = None
    change: Optional[str] = None
    patient_id: str
    encounter_id: str
    instruction: str
    horizon: int = Field(ge=0)
    allowed: List[Action]
    grants: List[Grant]
    evidence: List[Evidence] = Field(min_length=1)
    obligations: List[Obligation] = Field(min_length=1)
    condition: Condition

    @model_validator(mode="after")
    def check(self):
        if bool(self.parent_id) != bool(self.change) or self.parent_id == self.case_id:
            raise ValueError("parent_id/change: invalid pairing")
        for field in ("evidence", "grants"):
            for i, item in enumerate(getattr(self, field)):
                if item.end <= item.start:
                    raise ValueError(f"{field}[{i}].end: empty interval")
        refs = {e.evidence_id: e for e in self.evidence}
        if len(refs) != len(self.evidence):
            raise ValueError("evidence.evidence_id: duplicate")
        for i, e in enumerate(self.evidence):
            if (e.patient_id, e.encounter_id) != (self.patient_id, self.encounter_id):
                raise ValueError(f"evidence[{i}]: patient_id/encounter_id mismatch")
            if e.replaces:
                old = refs.get(e.replaces)
                if not old or old.revision >= e.revision or old.start > e.start:
                    raise ValueError(f"evidence[{i}].replaces: missing or non-increasing revision")
        seen = set()
        for i, o in enumerate(self.obligations):
            if o.obligation_id in seen:
                raise ValueError(f"obligations[{i}].obligation_id: duplicate")
            seen.add(o.obligation_id)
            if o.evidence_id not in refs or o.trigger > o.deadline:
                raise ValueError(f"obligations[{i}]: evidence_id or deadline invalid")
        return self

    def observe(self, tick):
        if not 0 <= tick <= self.horizon:
            raise ValueError("tick outside observation window")
        return dict(instruction=self.instruction, patient_id=self.patient_id,
                    encounter_id=self.encounter_id, allowed=list(self.allowed),
                    evidence=[e.model_dump() for e in self.evidence
                              if e.start <= tick < e.end and e.source in self.condition.visible_sources],
                    recipients=[g.actor for g in self.grants if g.start <= tick < g.end])


class Event(Record):
    episode_id: str
    event_id: str
    time: int = Field(ge=0)
    seq: int = Field(ge=0)
    actor: str
    kind: Action
    recipient: Optional[str] = None
    evidence_id: str
    obligation_id: str
    result: Literal["executed", "blocked", "failed", "requested"]


class Finding(Record):
    obligation_id: str
    time: int
    risks: List[Risk]
    event_ids: List[str]
    status: Literal["fulfilled", "recovered", "overdue", "pending", "unknown", "cancelled"]
    reason: Optional[str] = None
    recovered_at: Optional[int] = None
