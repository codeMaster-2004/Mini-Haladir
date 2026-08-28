from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from app.application.explainer import explain, override_impact_text
from app.application.feedback import HeuristicRuleLearner
from app.application.simulation import runtime
from app.domain.models import DecisionAction, Override, OverrideType
from app.infrastructure.database import DecisionRow, LearnedRuleRow, SessionLocal, init_db


def record_decision(action: DecisionAction, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    init_db()
    state = runtime.state()
    result = runtime.recommended
    if result is None:
        raise ValueError("Optimize before recording a decision")

    # Simulated actuals: accepted plans land close to expectation; ignored plans drift worse.
    expected_late = result.plan.metrics.projected_late_orders
    if action == DecisionAction.ACCEPTED:
        noise = 4 if expected_late > 10 else 1
        actual_late = max(0, expected_late + (1 if state.now_minute % 2 else -1) * min(noise, 3))
        actual_sla = min(99.5, result.plan.metrics.sla_compliance_pct + 0.4)
    elif action == DecisionAction.OVERRIDDEN:
        actual_late = expected_late + 8
        actual_sla = max(50.0, result.plan.metrics.sla_compliance_pct - 1.8)
    else:
        actual_late = result.current_plan.metrics.projected_late_orders + 12
        actual_sla = max(40.0, result.current_plan.metrics.sla_compliance_pct - 3.5)

    payload = {
        "action": action.value,
        "clock_minute": state.now_minute,
        "disruptions": [item.model_dump() for item in state.disruptions],
        "overrides": [item.model_dump() for item in state.overrides],
        "current_plan": result.current_plan.model_dump(),
        "recommended_plan": result.plan.model_dump(),
        "objective_score": result.objective_score,
        "constraint_summary": result.constraint_summary,
        "tradeoffs": [item.model_dump() for item in result.tradeoffs],
        "explanation": explain(result, state.overrides),
        "extra": extra or {},
        "expected_outcome": {
            "late_orders": expected_late,
            "sla_compliance_pct": result.plan.metrics.sla_compliance_pct,
            "movement": result.plan.metrics.movement_count,
        },
        "actual_outcome": {
            "late_orders": actual_late,
            "sla_compliance_pct": round(actual_sla, 1),
            "note": "Simulated realization after the remainder of the window.",
        },
    }
    row_id = str(uuid.uuid4())
    with SessionLocal() as session:
        session.add(
            DecisionRow(
                id=row_id,
                created_at=datetime.now(timezone.utc),
                action=action.value,
                disruption_summary="; ".join(item.title for item in state.disruptions) or "None",
                expected_late=expected_late,
                actual_late=actual_late,
                expected_sla=result.plan.metrics.sla_compliance_pct,
                actual_sla=round(actual_sla, 1),
                movement=result.plan.metrics.movement_count,
                objective_score=result.objective_score,
                payload=payload,
            )
        )
        session.commit()
    if action == DecisionAction.ACCEPTED:
        runtime.accept_recommended()
    return get_decision(row_id)


def list_decisions() -> list[dict[str, Any]]:
    init_db()
    with SessionLocal() as session:
        rows = session.query(DecisionRow).order_by(DecisionRow.created_at.desc()).all()
        return [_summary(row) for row in rows]


def get_decision(decision_id: str) -> dict[str, Any]:
    init_db()
    with SessionLocal() as session:
        row = session.get(DecisionRow, decision_id)
        if row is None:
            raise KeyError(decision_id)
        return {
            **_summary(row),
            "payload": row.payload,
        }


def _summary(row: DecisionRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "action": row.action,
        "disruption_summary": row.disruption_summary,
        "expected_late": row.expected_late,
        "actual_late": row.actual_late,
        "expected_sla": row.expected_sla,
        "actual_sla": row.actual_sla,
        "movement": row.movement,
        "objective_score": row.objective_score,
        "outcome_delta_late": row.actual_late - row.expected_late,
        "better_than_expected": row.actual_late <= row.expected_late,
    }


def apply_override(body: dict[str, Any]) -> dict[str, Any]:
    before = runtime.recommended
    override = Override(
        id=str(uuid.uuid4())[:8],
        type=OverrideType(body["type"]),
        label=body.get("label") or body["type"],
        worker_id=body.get("worker_id"),
        zone_id=body.get("zone_id"),
        wave_id=body.get("wave_id"),
        note=body.get("note") or "",
    )
    after = runtime.add_override(override)
    impact = None
    if before is not None:
        impact = override_impact_text(before, after, override)
    return {
        "override": override.model_dump(),
        "result": after.model_dump(),
        "explanation": explain(after, runtime.overrides),
        "impact": impact,
        "stages": runtime.optimize_stages,
    }


def feedback_payload() -> dict[str, Any]:
    init_db()
    learner = HeuristicRuleLearner()
    decisions = list_decisions()
    rules = learner.propose(runtime.overrides, decisions)
    with SessionLocal() as session:
        stored = {row.id: row for row in session.query(LearnedRuleRow).all()}
        hydrated = []
        for rule in rules:
            row = stored.get(rule.id)
            if row:
                rule.status = row.status  # type: ignore[assignment]
            else:
                session.add(LearnedRuleRow(id=rule.id, status=rule.status, payload=rule.model_dump()))
            hydrated.append(rule)
        session.commit()
    accepted = sum(1 for item in decisions if item["action"] == "accepted")
    overridden = sum(1 for item in decisions if item["action"] == "overridden")
    better = sum(1 for item in decisions if item["better_than_expected"])
    worse = sum(1 for item in decisions if not item["better_than_expected"])
    return {
        "stats": {
            "accepted": accepted,
            "overridden": overridden,
            "better_than_expected": better,
            "worse_than_expected": worse,
        },
        "rules": [rule.model_dump() for rule in hydrated],
        "learner": learner.source,
    }


def set_rule_status(rule_id: str, status: str) -> dict[str, Any]:
    init_db()
    with SessionLocal() as session:
        row = session.get(LearnedRuleRow, rule_id)
        if row is None:
            payload = next((r for r in feedback_payload()["rules"] if r["id"] == rule_id), None)
            if payload is None:
                raise KeyError(rule_id)
            row = LearnedRuleRow(id=rule_id, status=status, payload=payload)
            session.add(row)
        row.status = status
        row.payload = {**row.payload, "status": status}
        session.commit()
        return row.payload
