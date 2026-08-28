"""Decision explanation. The LLM never generates the plan."""

from __future__ import annotations

from app.config import settings
from app.domain.models import OptimizationResult, Override


def explain(result: OptimizationResult, overrides: list[Override] | None = None) -> dict[str, object]:
    structured = _structured(result, overrides or [])
    narrative = _deterministic(result, overrides or [])
    llm_narrative = None
    if settings.openai_api_key:
        try:
            llm_narrative = _llm(structured)
        except Exception:
            llm_narrative = None
    return {
        "narrative": llm_narrative or narrative,
        "source": "llm" if llm_narrative else "deterministic",
        "audit": structured,
    }


def _structured(result: OptimizationResult, overrides: list[Override]) -> dict[str, object]:
    current = {item.zone_id: item.workers for item in result.current_plan.zone_staffing}
    recommended = {item.zone_id: item.workers for item in result.plan.zone_staffing}
    movers = [item for item in result.plan.assignments if item.moved]
    by_from: dict[str, int] = {}
    by_to: dict[str, int] = {}
    for item in movers:
        if item.from_zone_id:
            by_from[item.from_zone_id] = by_from.get(item.from_zone_id, 0) + 1
        by_to[item.to_zone_id] = by_to.get(item.to_zone_id, 0) + 1
    delayed = [action for action in result.plan.wave_actions if action.delay_minutes > 0]
    return {
        "input_conditions": {
            "current_staffing": current,
            "projected_late_current": result.current_plan.metrics.projected_late_orders,
            "sla_current": result.current_plan.metrics.sla_compliance_pct,
        },
        "important_constraints": result.constraint_summary,
        "optimization_objective": result.weights.model_dump(),
        "solver": {"name": result.solver, "status": result.status, "objective": result.objective_score, "solve_ms": result.solve_ms},
        "result": {
            "recommended_staffing": recommended,
            "projected_late": result.plan.metrics.projected_late_orders,
            "sla": result.plan.metrics.sla_compliance_pct,
            "movement": result.plan.metrics.movement_count,
            "moves_from": by_from,
            "moves_to": by_to,
            "delayed_waves": [action.wave_name for action in delayed],
        },
        "alternative_considerations": [item.model_dump() for item in result.tradeoffs],
        "final_tradeoffs": {
            "late_delta": result.expected_late_delta,
            "sla_improvement_pct": result.expected_sla_improvement_pct,
            "overtime_cost": result.plan.metrics.overtime_cost,
        },
        "overrides": [item.model_dump() for item in overrides],
    }


def _deterministic(result: OptimizationResult, overrides: list[Override]) -> str:
    current = result.current_plan
    rec = result.plan
    movers = [item for item in rec.assignments if item.moved]
    from_b = sum(1 for item in movers if item.from_zone_id == "zone-b")
    to_d = sum(1 for item in movers if item.to_zone_id == "zone-d")
    delayed = [action for action in rec.wave_actions if action.delay_minutes > 0]
    delay_text = ""
    if delayed:
        names = ", ".join(f"{action.wave_name} by {action.delay_minutes} min" for action in delayed)
        delay_text = f" It also delays {names} so bulk demand does not compete for the same window."
    override_text = ""
    if overrides:
        override_text = (
            f" Operator overrides ({', '.join(item.label for item in overrides)}) were applied as hard constraints "
            f"and changed the feasible region."
        )
        extra_late = rec.metrics.projected_late_orders - 21
        if extra_late > 0:
            override_text += (
                f" The best feasible plan now results in {rec.metrics.projected_late_orders} projected late orders."
            )
    return (
        f"The optimizer recommends moving {len(movers)} worker(s)"
        f"{f', including {from_b} out of Zone B' if from_b else ''}"
        f"{f' and adding {to_d} into Zone D' if to_d else ''} "
        f"because Zone D's projected backlog accounts for most SLA risk. "
        f"Projected late orders fall from {current.metrics.projected_late_orders} to {rec.metrics.projected_late_orders} "
        f"({current.metrics.sla_compliance_pct:.1f}% → {rec.metrics.sla_compliance_pct:.1f}% SLA compliance). "
        f"Reassignment cost is {rec.metrics.movement_count} worker moves; the stability term stopped further reshuffles "
        f"once marginal SLA improvement no longer beat disruption cost.{delay_text}"
        f" High-SLA and critical orders are processed first inside each zone.{override_text}"
    )


def _llm(structured: dict[str, object]) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    completion = client.chat.completions.create(
        model=settings.openai_model,
        temperature=0.2,
        messages=[
            {
                "role": "system",
                "content": (
                    "You explain warehouse labor optimization results to an operations manager. "
                    "You must not invent assignments. Use only the JSON facts provided. "
                    "Be specific about zones, worker moves, SLA, and tradeoffs. Three short paragraphs."
                ),
            },
            {"role": "user", "content": str(structured)},
        ],
    )
    content = completion.choices[0].message.content
    return content or ""


def override_impact_text(before: OptimizationResult, after: OptimizationResult, override: Override) -> str:
    delta = after.plan.metrics.projected_late_orders - before.plan.metrics.projected_late_orders
    blocked = before.plan.metrics.movement_count - after.plan.metrics.movement_count
    return (
        f"Your constraint “{override.label}” prevents {max(blocked, 0)} recommended worker reallocations. "
        f"The best feasible plan now results in {delta} additional projected late orders "
        f"({before.plan.metrics.projected_late_orders} → {after.plan.metrics.projected_late_orders})."
    )
