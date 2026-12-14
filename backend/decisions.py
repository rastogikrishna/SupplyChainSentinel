"""Human-in-the-loop decision log (audit trail), stored in the project database."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Literal, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import (Column, DateTime, Integer, MetaData, Numeric, String, Table, Text, func, insert, inspect,
                        select, text, update)

metadata = MetaData()
decision_log = Table(
    "decision_log", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("created_at", DateTime, nullable=False),
    Column("dataset_id", String(80), nullable=False, server_default="builtin"),
    Column("entity_type", String(20), nullable=False),
    Column("entity_id", String(60), nullable=False),
    Column("recommendation_code", String(40), nullable=False),
    Column("recommendation_text", String(500), nullable=False),
    Column("recommendation_source", String(40), nullable=False),
    Column("evidence_json", Text),
    Column("model_version", String(200)),
    Column("risk_probability", Numeric(6, 4)),
    Column("decision", String(12), nullable=False),
    Column("final_action", String(500)),
    Column("reason", String(500)),
    Column("decided_by", String(60)),
    Column("decided_at", DateTime, nullable=False),
    Column("outcome", String(30)),
    Column("outcome_note", String(500)),
    Column("outcome_recorded_at", DateTime),
)


class DecisionIn(BaseModel):
    dataset_id: Optional[str] = Field(default="builtin", max_length=80)
    entity_type: Literal["shipment", "supplier", "inventory"]
    entity_id: str = Field(min_length=1, max_length=60)
    recommendation_code: str = Field(min_length=1, max_length=40)
    recommendation_text: str = Field(min_length=1, max_length=500)
    recommendation_source: str = Field(default="RULE", max_length=40)
    evidence: dict = Field(default_factory=dict)
    model_version: Optional[str] = Field(default=None, max_length=200)
    risk_probability: Optional[float] = Field(default=None, ge=0, le=1)
    decision: Literal["accepted", "rejected", "modified"]
    final_action: Optional[str] = Field(default=None, max_length=500)
    reason: Optional[str] = Field(default=None, max_length=500)
    decided_by: Optional[str] = Field(default=None, max_length=60)


class OutcomeIn(BaseModel):
    outcome: Literal["problem_avoided", "problem_happened", "no_issue", "unknown"]
    outcome_note: Optional[str] = Field(default=None, max_length=500)


def _norm_ds(dataset_id: Optional[str]) -> str:
    if not dataset_id or dataset_id in ("default", "builtin"):
        return "builtin"
    return dataset_id[:80]


def ensure_table(engine) -> None:
    metadata.create_all(engine, tables=[decision_log], checkfirst=True)
    with engine.begin() as conn:
        cols = {c["name"] for c in inspect(conn).get_columns("decision_log")}
        if "dataset_id" not in cols:
            conn.execute(text("ALTER TABLE decision_log ADD COLUMN dataset_id VARCHAR(80) NOT NULL DEFAULT 'builtin'"))


def _row(r) -> dict:
    d = dict(r._mapping)
    for k in ("created_at", "decided_at", "outcome_recorded_at"):
        if d.get(k) is not None:
            d[k] = d[k].isoformat(sep=" ", timespec="seconds")
    if d.get("risk_probability") is not None:
        d["risk_probability"] = float(d["risk_probability"])
    d["evidence"] = json.loads(d.pop("evidence_json") or "{}")
    return d


def create(engine, body: DecisionIn) -> dict:
    if body.decision == "modified" and not (body.final_action and body.final_action.strip()):
        raise HTTPException(422, "A modified decision needs the new action text (final_action).")
    if body.decision in ("rejected", "modified") and not (body.reason and body.reason.strip()):
        raise HTTPException(422, "Please give a short reason when rejecting or modifying a suggestion.")
    now = datetime.now().replace(microsecond=0)
    final = body.final_action if body.decision == "modified" else (body.recommendation_text if body.decision == "accepted" else None)
    with engine.begin() as conn:
        res = conn.execute(insert(decision_log).values(
            created_at=now, dataset_id=_norm_ds(body.dataset_id), entity_type=body.entity_type, entity_id=body.entity_id,
            recommendation_code=body.recommendation_code, recommendation_text=body.recommendation_text,
            recommendation_source=body.recommendation_source, evidence_json=json.dumps(body.evidence, default=str),
            model_version=body.model_version, risk_probability=body.risk_probability, decision=body.decision,
            final_action=final, reason=body.reason, decided_by=body.decided_by or "manager", decided_at=now))
        new_id = res.inserted_primary_key[0]
        row = conn.execute(select(decision_log).where(decision_log.c.id == new_id)).first()
    return _row(row)


def record_outcome(engine, decision_id: int, body: OutcomeIn) -> dict:
    with engine.begin() as conn:
        n = conn.execute(update(decision_log).where(decision_log.c.id == decision_id).values(
            outcome=body.outcome, outcome_note=body.outcome_note,
            outcome_recorded_at=datetime.now().replace(microsecond=0))).rowcount
        if not n:
            raise HTTPException(404, f"Decision {decision_id} not found.")
        row = conn.execute(select(decision_log).where(decision_log.c.id == decision_id)).first()
    return _row(row)


def list_all(engine, entity_type: Optional[str] = None, entity_id: Optional[str] = None,
             limit: int = 200, dataset_id: Optional[str] = "builtin") -> list[dict]:
    q = select(decision_log).order_by(decision_log.c.id.desc()).limit(limit)
    if dataset_id is not None:
        q = q.where(decision_log.c.dataset_id == _norm_ds(dataset_id))
    if entity_type:
        q = q.where(decision_log.c.entity_type == entity_type)
    if entity_id:
        q = q.where(decision_log.c.entity_id == entity_id)
    with engine.connect() as conn:
        return [_row(r) for r in conn.execute(q)]


def summary(engine, dataset_id: Optional[str] = "builtin") -> dict:
    q = select(decision_log.c.decision, decision_log.c.recommendation_code, decision_log.c.entity_type,
               decision_log.c.outcome, func.count().label("n"))
    if dataset_id is not None:
        q = q.where(decision_log.c.dataset_id == _norm_ds(dataset_id))
    q = q.group_by(decision_log.c.decision, decision_log.c.recommendation_code,
                   decision_log.c.entity_type, decision_log.c.outcome)
    with engine.connect() as conn:
        rows = conn.execute(q).all()
    total = sum(r.n for r in rows)
    by_decision = {k: sum(r.n for r in rows if r.decision == k) for k in ("accepted", "rejected", "modified")}
    by_code: dict = {}
    for r in rows:
        d = by_code.setdefault(r.recommendation_code, dict(code=r.recommendation_code, entity_type=r.entity_type,
                                                          accepted=0, rejected=0, modified=0, with_outcome=0))
        d[r.decision] += r.n
        if r.outcome:
            d["with_outcome"] += r.n
    outcomes = {}
    for r in rows:
        if r.outcome:
            outcomes[r.outcome] = outcomes.get(r.outcome, 0) + r.n
    return dict(total=total, by_decision=by_decision,
                acceptance_rate=round(by_decision["accepted"] / total, 4) if total else None,
                by_recommendation=sorted(by_code.values(), key=lambda d: -(d["accepted"] + d["rejected"] + d["modified"])),
                outcomes=outcomes,
                note=("Real manager feedback only. Too few decisions means no conclusion can be drawn yet."
                      if total < 30 else "Summary of recorded manager decisions."))
