from fastapi import APIRouter, HTTPException

from app.api.schemas import AcceptRequest, AdvanceRequest, DisruptionRequest, OptimizeRequest, OverrideRequest
from app.application.decisions import (
    apply_override,
    feedback_payload,
    get_decision,
    list_decisions,
    record_decision,
    set_rule_status,
)
from app.application.explainer import explain
from app.application.simulation import runtime
from app.domain.models import DecisionAction

router = APIRouter()


@router.get("/warehouse/state")
def warehouse_state() -> dict:
    payload = runtime.state().model_dump(mode="json")
    if runtime.recommended:
        from app.application.explainer import explain

        payload["explanation"] = explain(runtime.recommended, runtime.overrides)
    return payload


@router.get("/operational-graph")
def operational_graph() -> dict:
    return runtime.state().graph.model_dump(mode="json")


@router.get("/integrations")
def integrations() -> dict:
    return {
        "sources": [
            runtime.wms.snapshot(),
            runtime.labor.snapshot(),
            runtime.planning.snapshot(),
            runtime.events.snapshot(),
        ],
        "graph": runtime.state().graph.model_dump(mode="json"),
        "note": "Source systems remain independent. Mini Haladir ingests them into one canonical operational graph.",
    }


@router.post("/simulation/start")
def simulation_start() -> dict:
    return runtime.start().model_dump(mode="json")


@router.post("/simulation/pause")
def simulation_pause() -> dict:
    return runtime.pause().model_dump(mode="json")


@router.post("/simulation/advance")
def simulation_advance(body: AdvanceRequest) -> dict:
    return runtime.advance(body.minutes).model_dump(mode="json")


@router.post("/simulation/reset")
def simulation_reset() -> dict:
    runtime.reset()
    return runtime.state().model_dump(mode="json")


@router.post("/simulation/disruption")
def simulation_disruption(body: DisruptionRequest) -> dict:
    return runtime.trigger_disruption(body.kind).model_dump(mode="json")


@router.post("/optimize")
def optimize(body: OptimizeRequest) -> dict:
    if body.weights is not None:
        runtime.weights = body.weights
    result = runtime.optimize()
    return {
        "result": result.model_dump(mode="json"),
        "explanation": explain(result, runtime.overrides),
        "stages": runtime.optimize_stages,
    }


@router.post("/override")
def override(body: OverrideRequest) -> dict:
    try:
        return apply_override(body.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/decisions/accept")
def accept_decision(body: AcceptRequest) -> dict:
    try:
        action = DecisionAction(body.action)
        return record_decision(action)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/decisions")
def decisions() -> dict:
    return {"items": list_decisions()}


@router.get("/decisions/{decision_id}")
def decision_detail(decision_id: str) -> dict:
    try:
        return get_decision(decision_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Decision not found") from None


@router.get("/feedback")
def feedback() -> dict:
    return feedback_payload()


@router.post("/feedback/rules/{rule_id}/accept")
def accept_rule(rule_id: str) -> dict:
    try:
        return set_rule_status(rule_id, "accepted")
    except KeyError:
        raise HTTPException(status_code=404, detail="Rule not found") from None


@router.post("/feedback/rules/{rule_id}/reject")
def reject_rule(rule_id: str) -> dict:
    try:
        return set_rule_status(rule_id, "rejected")
    except KeyError:
        raise HTTPException(status_code=404, detail="Rule not found") from None
