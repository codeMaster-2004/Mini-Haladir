from app.domain.models import ObjectiveWeights, OptimizationProblem, Override, OverrideType
from app.domain.projection import build_plan, current_assignment_map, project_late_orders
from app.infrastructure.optimization import ORToolsOptimizationEngine
from app.infrastructure.seed import NOW_MINUTE, orders, workers, waves, zones


def _problem(include_spike: bool = True, overrides: list[Override] | None = None) -> OptimizationProblem:
    labor = workers()
    if include_spike:
        for worker in labor:
            if worker.id in {"W031", "W032", "W033"}:
                worker.callout = True
                worker.available = False
    book = orders(include_spike=include_spike)
    assignment = current_assignment_map(labor, NOW_MINUTE)
    return OptimizationProblem(
        now_minute=NOW_MINUTE,
        horizon_minutes=90,
        zones=zones(),
        workers=labor,
        orders=book,
        waves=waves(),
        current_assignments=assignment,
        overrides=overrides or [],
        weights=ObjectiveWeights(),
    )


def test_single_zone_assignment() -> None:
    engine = ORToolsOptimizationEngine()
    result = engine.solve(_problem())
    seen: dict[str, int] = {}
    for item in result.plan.assignments:
        seen[item.worker_id] = seen.get(item.worker_id, 0) + 1
    assert all(count == 1 for count in seen.values())


def test_unqualified_workers_not_in_pack() -> None:
    engine = ORToolsOptimizationEngine()
    result = engine.solve(_problem())
    pack_ids = {item.worker_id for item in result.plan.assignments if item.to_zone_id == "zone-c"}
    labor = {worker.id: worker for worker in workers()}
    for worker_id in pack_ids:
        assert labor[worker_id].qualified_for(zones()[2].primary_task) or labor[worker_id].skill_for(
            __import__("app.domain.models", fromlist=["TaskType"]).TaskType.PACK
        )


def test_unavailable_workers_excluded() -> None:
    engine = ORToolsOptimizationEngine()
    result = engine.solve(_problem())
    assigned = {item.worker_id for item in result.plan.assignments}
    assert "W031" not in assigned
    assert "W032" not in assigned
    assert "W033" not in assigned


def test_zone_capacity_respected() -> None:
    engine = ORToolsOptimizationEngine()
    result = engine.solve(_problem())
    caps = {zone.id: zone.max_workers for zone in zones()}
    counts = result.plan.workers_by_zone()
    for zone_id, count in counts.items():
        assert count <= caps[zone_id]


def test_demo_improves_late_orders() -> None:
    engine = ORToolsOptimizationEngine()
    result = engine.solve(_problem(include_spike=True))
    current = result.current_plan.metrics.projected_late_orders
    recommended = result.plan.metrics.projected_late_orders
    assert current >= 100
    assert recommended < current
    assert recommended <= 60
    staffing = result.plan.workers_by_zone()
    assert staffing.get("zone-d", 0) > result.current_plan.workers_by_zone().get("zone-d", 0)


def test_no_move_override_keeps_zone_b() -> None:
    engine = ORToolsOptimizationEngine()
    override = Override(
        id="ov-1",
        type=OverrideType.NO_MOVE_FROM_ZONE,
        label="Do not move workers from Zone B",
        zone_id="zone-b",
    )
    unconstrained = engine.solve(_problem())
    constrained = engine.solve(_problem(overrides=[override]))
    current_b = unconstrained.current_plan.workers_by_zone()["zone-b"]
    assert constrained.plan.workers_by_zone()["zone-b"] == current_b
    assert constrained.plan.metrics.projected_late_orders >= unconstrained.plan.metrics.projected_late_orders


def test_projector_is_deterministic() -> None:
    labor = workers()
    book = orders(include_spike=True)
    assignment = current_assignment_map(labor, NOW_MINUTE)
    first = project_late_orders(book, labor, zones(), waves(), assignment, NOW_MINUTE)
    second = project_late_orders(book, labor, zones(), waves(), assignment, NOW_MINUTE)
    assert first == second
    plan = build_plan(
        zones=zones(),
        workers=labor,
        orders=book,
        waves=waves(),
        assignment=assignment,
        now_minute=NOW_MINUTE,
    )
    assert plan.metrics.projected_late_orders == first[0]
