from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_warehouse_state_healthy() -> None:
    client.post("/api/simulation/reset")
    response = client.get("/api/warehouse/state")
    assert response.status_code == 200
    body = response.json()
    assert body["warehouse"]["name"] == "Chicago Fulfillment Center"
    assert len(body["zones"]) == 4
    assert len(body["workers"]) == 50
    assert body["health"]["orders_remaining"] >= 200
    assert body["status"] == "normal"


def test_graph_uses_domain_entities() -> None:
    client.post("/api/simulation/reset")
    graph = client.get("/api/operational-graph").json()
    types = {node["type"] for node in graph["nodes"]}
    assert {"warehouse", "zone", "worker", "wave", "orders", "constraint"} <= types
    kinds = {edge["kind"] for edge in graph["edges"]}
    assert "assigned_to" in kinds
    assert "processed_in" in kinds


def test_demo_disruption_then_optimize() -> None:
    client.post("/api/simulation/reset")
    disrupted = client.post("/api/simulation/disruption", json={"kind": "afternoon_volume_spike"})
    assert disrupted.status_code == 200
    state = disrupted.json()
    assert state["status"] == "disruption_detected"
    assert state["health"]["projected_late_orders"] >= 80
    assert any(item["type"] == "volume_spike" for item in state["disruptions"])
    assert any(item["type"] == "worker_callout" for item in state["disruptions"])

    optimized = client.post("/api/optimize", json={})
    assert optimized.status_code == 200
    payload = optimized.json()
    result = payload["result"]
    assert result["status"] in {"optimal", "feasible"}
    current_late = result["current_plan"]["metrics"]["projected_late_orders"]
    rec_late = result["plan"]["metrics"]["projected_late_orders"]
    assert rec_late < current_late
    assert payload["explanation"]["narrative"]
    assert "Analyzing operational graph" in payload["stages"]


def test_override_reoptimizes() -> None:
    client.post("/api/simulation/reset")
    client.post("/api/simulation/disruption", json={"kind": "afternoon_volume_spike"})
    client.post("/api/optimize", json={})
    response = client.post(
        "/api/override",
        json={"type": "no_move_from_zone", "zone_id": "zone-b", "label": "Do not move workers from Zone B"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["impact"]
    staffing = {item["zone_id"]: item["workers"] for item in body["result"]["plan"]["zone_staffing"]}
    # Zone B should keep its incumbent headcount under a no-move constraint.
    assert staffing["zone-b"] >= 10


def test_decision_history_and_feedback() -> None:
    client.post("/api/simulation/reset")
    client.post("/api/simulation/disruption", json={"kind": "afternoon_volume_spike"})
    client.post("/api/optimize", json={})
    accepted = client.post("/api/decisions/accept", json={"action": "accepted"})
    assert accepted.status_code == 200
    listed = client.get("/api/decisions").json()["items"]
    assert listed
    detail = client.get(f"/api/decisions/{listed[0]['id']}")
    assert detail.status_code == 200
    assert "expected_outcome" in detail.json()["payload"]
    feedback = client.get("/api/feedback").json()
    assert feedback["rules"]
    rule_id = feedback["rules"][0]["id"]
    accepted_rule = client.post(f"/api/feedback/rules/{rule_id}/accept")
    assert accepted_rule.status_code == 200
    assert accepted_rule.json()["status"] == "accepted"
