"""Normalize independent source snapshots into the canonical operational model."""

from __future__ import annotations

from app.domain.models import (
    CanonicalState,
    Disruption,
    Forecast,
    GraphEdge,
    GraphNode,
    OperationalGraph,
    OperationalHealth,
    SystemStatus,
    Warehouse,
)
from app.domain.projection import build_plan, current_assignment_map
from app.infrastructure.seed import clock_iso, warehouse as seed_warehouse
from app.infrastructure.sources import EventSource, LaborSource, PlanningSource, WmsSource


def ingest(
    *,
    wms: WmsSource,
    labor: LaborSource,
    planning: PlanningSource,
    events: EventSource,
    now_minute: int,
    status: SystemStatus,
    simulation_running: bool,
    disruptions: list[Disruption],
    overrides: list,
    recommended,
) -> CanonicalState:
    assignment = current_assignment_map(labor.workers, now_minute)
    plan = build_plan(
        zones=wms.zones,
        workers=labor.workers,
        orders=wms.orders,
        waves=planning.waves,
        assignment=assignment,
        now_minute=now_minute,
    )
    health = OperationalHealth(
        orders_remaining=plan.metrics.orders_remaining,
        orders_at_sla_risk=plan.metrics.orders_at_sla_risk,
        active_workers=plan.metrics.active_workers,
        labor_utilization=plan.metrics.labor_utilization,
        estimated_fulfillment_cost=plan.metrics.labor_cost + plan.metrics.overtime_cost,
        on_time_fulfillment_probability=plan.metrics.on_time_probability,
        projected_late_orders=plan.metrics.projected_late_orders,
        sla_compliance_pct=plan.metrics.sla_compliance_pct,
    )
    forecasts = planning.forecasts or _forecasts_from_orders(wms)
    expected = sum(item.expected_order_count for item in forecasts)
    actual = sum(item.actual_order_count for item in forecasts)
    volume_pct = 0.0 if expected == 0 else (actual - expected) / expected * 100.0
    graph = build_graph(
        warehouse=seed_warehouse(),
        wms=wms,
        labor=labor,
        planning=planning,
        now_minute=now_minute,
        disruptions=disruptions,
    )
    return CanonicalState(
        warehouse=seed_warehouse(),
        now_minute=now_minute,
        clock_iso=clock_iso(now_minute),
        status=status,
        simulation_running=simulation_running,
        zones=wms.zones,
        workers=labor.workers,
        orders=wms.orders,
        waves=planning.waves,
        forecasts=forecasts,
        disruptions=disruptions,
        current_plan=plan,
        recommended=recommended,
        overrides=overrides,
        health=health,
        graph=graph,
        volume_vs_forecast_pct=round(volume_pct, 1),
    )


def _forecasts_from_orders(wms: WmsSource) -> list[Forecast]:
    from app.infrastructure.seed import forecasts as build_forecasts

    return build_forecasts(wms.orders)


def build_graph(
    *,
    warehouse: Warehouse,
    wms: WmsSource,
    labor: LaborSource,
    planning: PlanningSource,
    now_minute: int,
    disruptions: list[Disruption],
) -> OperationalGraph:
    nodes: list[GraphNode] = [
        GraphNode(
            id="warehouse",
            type="warehouse",
            label=warehouse.name,
            data={"kind": "site"},
        )
    ]
    edges: list[GraphEdge] = []

    for zone in wms.zones:
        open_orders = [o for o in wms.orders if o.zone_id == zone.id and not o.completed]
        nodes.append(
            GraphNode(
                id=zone.id,
                type="zone",
                label=zone.code,
                data={
                    "name": zone.name,
                    "task": zone.primary_task.value,
                    "max_workers": zone.max_workers,
                    "open_orders": len(open_orders),
                },
            )
        )
        edges.append(GraphEdge(id=f"wh-{zone.id}", source="warehouse", target=zone.id, label="contains", kind="contains"))
        nodes.append(
            GraphNode(
                id=f"orders-{zone.id}",
                type="orders",
                label=f"{len(open_orders)} orders",
                data={"zone_id": zone.id, "count": len(open_orders)},
            )
        )
        edges.append(
            GraphEdge(
                id=f"ord-{zone.id}",
                source=f"orders-{zone.id}",
                target=zone.id,
                label="picked in",
                kind="processed_in",
            )
        )
        nodes.append(
            GraphNode(
                id=f"cap-{zone.id}",
                type="constraint",
                label=f"Cap {zone.max_workers}",
                data={"zone_id": zone.id, "max_workers": zone.max_workers},
            )
        )
        edges.append(
            GraphEdge(
                id=f"cape-{zone.id}",
                source=f"cap-{zone.id}",
                target=zone.id,
                label="limits",
                kind="constrains",
            )
        )

    sla_node = GraphNode(
        id="constraint-sla",
        type="constraint",
        label="SLA",
        data={"window_minutes": 120},
    )
    nodes.append(sla_node)

    for worker in labor.workers:
        if not worker.current_zone_id:
            continue
        if not worker.is_on_shift(now_minute) and not worker.callout:
            continue
        nodes.append(
            GraphNode(
                id=worker.id,
                type="worker",
                label=worker.name.split()[0],
                data={
                    "name": worker.name,
                    "available": worker.assignable(now_minute),
                    "callout": worker.callout,
                    "skills": [s.task_type.value for s in worker.skills],
                    "zone_id": worker.current_zone_id,
                },
            )
        )
        if worker.current_zone_id:
            edges.append(
                GraphEdge(
                    id=f"{worker.id}-zone",
                    source=worker.id,
                    target=worker.current_zone_id,
                    label="assigned",
                    kind="assigned_to",
                )
            )
        if len(worker.skills) > 1:
            for skill in worker.skills:
                for zone in wms.zones:
                    if zone.primary_task == skill.task_type and zone.id != worker.current_zone_id:
                        edges.append(
                            GraphEdge(
                                id=f"{worker.id}-can-{zone.id}",
                                source=worker.id,
                                target=zone.id,
                                label="capable",
                                kind="capable_of",
                            )
                        )

    for wave in planning.waves:
        nodes.append(
            GraphNode(
                id=wave.id,
                type="wave",
                label=wave.name,
                data={
                    "zone_id": wave.zone_id,
                    "scheduled_minute": wave.scheduled_minute,
                    "delay_minutes": wave.delay_minutes,
                },
            )
        )
        edges.append(
            GraphEdge(
                id=f"{wave.id}-zone",
                source=wave.id,
                target=wave.zone_id,
                label="processed in",
                kind="processed_in",
            )
        )
        count = sum(1 for order in wms.orders if order.wave_id == wave.id)
        edges.append(
            GraphEdge(
                id=f"{wave.id}-sla",
                source=wave.id,
                target="constraint-sla",
                label=f"{count} orders constrained by",
                kind="constrained_by",
            )
        )

    for disruption in disruptions:
        if not disruption.active:
            continue
        node_id = f"disruption-{disruption.id}"
        nodes.append(
            GraphNode(
                id=node_id,
                type="constraint",
                label=disruption.title,
                data={"type": disruption.type.value, "description": disruption.description},
            )
        )
        edges.append(GraphEdge(id=f"{node_id}-wh", source=node_id, target="warehouse", label="impacts", kind="constrains"))

    return OperationalGraph(nodes=nodes, edges=edges)
