"""Exact SLA / late-order projector used by both the current plan and the solver output."""

from __future__ import annotations

from collections import defaultdict

from app.domain.models import (
    AssignmentPlan,
    Order,
    OrderPriority,
    PlanMetrics,
    PRIORITY_WEIGHT,
    Wave,
    WaveAction,
    Worker,
    WorkerAssignment,
    Zone,
    ZoneStaffing,
    Override,
    OverrideType,
)


HORIZON_DEFAULT = 90
SLA_RISK_WINDOW = 120


def _throughput(
    workers: list[Worker],
    zones: list[Zone],
    assignment: dict[str, str],
    now_minute: int,
) -> dict[str, float]:
    zone_by_id = {zone.id: zone for zone in zones}
    rates: dict[str, float] = {zone.id: 0.0 for zone in zones}
    worker_by_id = {worker.id: worker for worker in workers}
    for worker_id, zone_id in assignment.items():
        worker = worker_by_id.get(worker_id)
        zone = zone_by_id.get(zone_id)
        if worker is None or zone is None:
            continue
        if not worker.assignable(now_minute):
            continue
        rates[zone_id] += worker.productivity(zone)
    return rates


def _demand_by_zone(
    orders: list[Order],
    waves: list[Wave],
    now_minute: int,
    horizon_minutes: int,
    wave_delay: dict[str, int],
) -> dict[str, list[Order]]:
    wave_by_id = {wave.id: wave for wave in waves}
    grouped: dict[str, list[Order]] = defaultdict(list)
    for order in orders:
        if order.completed:
            continue
        wave = wave_by_id.get(order.wave_id)
        delay = wave_delay.get(order.wave_id, wave.delay_minutes if wave else 0)
        start = (wave.scheduled_minute if wave else now_minute) + delay
        if start > now_minute + horizon_minutes:
            continue
        grouped[order.zone_id].append(order)
    for zone_id, zone_orders in grouped.items():
        zone_orders.sort(
            key=lambda item: (
                -PRIORITY_WEIGHT[item.priority],
                item.sla_minute,
                item.id,
            )
        )
        grouped[zone_id] = zone_orders
    return grouped


def project_late_orders(
    orders: list[Order],
    workers: list[Worker],
    zones: list[Zone],
    waves: list[Wave],
    assignment: dict[str, str],
    now_minute: int,
    horizon_minutes: int = HORIZON_DEFAULT,
    wave_delay: dict[str, int] | None = None,
) -> tuple[int, dict[str, int], int]:
    """Return (late_count, late_by_zone, at_risk_count)."""
    delays = wave_delay or {}
    rates = _throughput(workers, zones, assignment, now_minute)
    grouped = _demand_by_zone(orders, waves, now_minute, horizon_minutes, delays)

    late_total = 0
    late_by_zone: dict[str, int] = {zone.id: 0 for zone in zones}
    at_risk = 0

    for zone in zones:
        zone_orders = grouped.get(zone.id, [])
        rate_per_min = rates[zone.id] / 60.0
        elapsed = 0.0
        for order in zone_orders:
            if order.sla_minute - now_minute <= SLA_RISK_WINDOW:
                at_risk += 1
            if order.sla_minute < now_minute:
                late_total += 1
                late_by_zone[zone.id] += 1
                continue
            if rate_per_min <= 1e-9:
                late_total += 1
                late_by_zone[zone.id] += 1
                continue
            elapsed += order.remaining_units / rate_per_min
            completion_minute = now_minute + elapsed
            if completion_minute > order.sla_minute:
                late_total += 1
                late_by_zone[zone.id] += 1
    return late_total, late_by_zone, at_risk


def required_workers(zone: Zone, demand_units: float, horizon_minutes: int) -> float:
    if horizon_minutes <= 0:
        return 0.0
    baseline = 20.0
    return demand_units / ((baseline / 60.0) * horizon_minutes)


def build_plan(
    *,
    zones: list[Zone],
    workers: list[Worker],
    orders: list[Order],
    waves: list[Wave],
    assignment: dict[str, str],
    now_minute: int,
    wave_delay: dict[str, int] | None = None,
    horizon_minutes: int = HORIZON_DEFAULT,
    movement_cost_per: float = 18.0,
    objective_score: float = 0.0,
) -> AssignmentPlan:
    delays = wave_delay or {wave.id: wave.delay_minutes for wave in waves}
    worker_by_id = {worker.id: worker for worker in workers}
    zone_by_id = {zone.id: zone for zone in zones}
    rates = _throughput(workers, zones, assignment, now_minute)
    grouped = _demand_by_zone(orders, waves, now_minute, horizon_minutes, delays)
    late_total, late_by_zone, at_risk = project_late_orders(
        orders, workers, zones, waves, assignment, now_minute, horizon_minutes, delays
    )

    assignments: list[WorkerAssignment] = []
    for worker_id, zone_id in assignment.items():
        worker = worker_by_id[worker_id]
        zone = zone_by_id[zone_id]
        assignments.append(
            WorkerAssignment(
                worker_id=worker.id,
                worker_name=worker.name,
                from_zone_id=worker.current_zone_id,
                to_zone_id=zone_id,
                moved=worker.current_zone_id is not None and worker.current_zone_id != zone_id,
                productivity=worker.productivity(zone),
            )
        )

    zone_staffing: list[ZoneStaffing] = []
    overload = 0
    assigned_counts: dict[str, int] = {zone.id: 0 for zone in zones}
    for item in assignments:
        assigned_counts[item.to_zone_id] += 1

    remaining_orders = [order for order in orders if not order.completed]
    for zone in zones:
        demand = sum(order.remaining_units for order in grouped.get(zone.id, []))
        workers_here = assigned_counts[zone.id]
        required = required_workers(zone, demand, horizon_minutes)
        util = 0.0 if workers_here == 0 else min(2.0, demand / max(rates[zone.id] * horizon_minutes / 60.0, 1e-6))
        if workers_here > zone.max_workers:
            overload += 1
        zone_staffing.append(
            ZoneStaffing(
                zone_id=zone.id,
                zone_name=zone.name,
                workers=workers_here,
                required_workers=round(required, 2),
                throughput_per_hour=round(rates[zone.id], 2),
                demand_units=round(demand, 2),
                projected_late=late_by_zone[zone.id],
                utilization=round(util, 3),
            )
        )

    movement = sum(1 for item in assignments if item.moved)
    active = [
        worker
        for worker in workers
        if worker.assignable(now_minute) and worker.id in assignment
    ]
    labor_cost = sum(worker.hourly_cost * (horizon_minutes / 60.0) for worker in active)
    overtime = 0.0
    for worker in active:
        remaining = worker.shift.remaining_minutes(now_minute)
        extra = max(0, horizon_minutes - remaining)
        overtime += worker.overtime_hourly_cost * (extra / 60.0)
    overtime += movement * 248.0

    completed_like = max(0, len(remaining_orders) - late_total)
    sla_pct = 100.0 * completed_like / max(len(remaining_orders), 1)
    on_time = max(0.05, min(0.995, sla_pct / 100.0))
    assigned_count = len(assignments)
    capacity_workers = sum(1 for worker in workers if worker.assignable(now_minute))
    utilization = assigned_count / max(capacity_workers, 1)

    metrics = PlanMetrics(
        projected_late_orders=late_total,
        sla_compliance_pct=round(sla_pct, 1),
        on_time_probability=round(on_time, 3),
        labor_cost=round(labor_cost, 2),
        overtime_cost=round(overtime, 2),
        movement_count=movement,
        zone_overload_count=overload,
        orders_remaining=len(remaining_orders),
        orders_at_sla_risk=at_risk,
        active_workers=assigned_count,
        labor_utilization=round(utilization, 3),
        objective_score=round(objective_score, 3),
    )

    wave_actions: list[WaveAction] = []
    for index, wave in enumerate(sorted(waves, key=lambda item: item.scheduled_minute)):
        delay = delays.get(wave.id, wave.delay_minutes)
        wave_actions.append(
            WaveAction(
                wave_id=wave.id,
                wave_name=wave.name,
                delay_minutes=delay,
                priority_rank=index + 1 + (-2 if delay == 0 else 1),
                rationale="Hold to free labor" if delay else "Process in current window",
            )
        )
    wave_actions.sort(key=lambda item: item.priority_rank)

    return AssignmentPlan(
        assignments=assignments,
        wave_actions=wave_actions,
        zone_staffing=zone_staffing,
        metrics=metrics,
    )


def current_assignment_map(workers: list[Worker], now_minute: int) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for worker in workers:
        if worker.assignable(now_minute) and worker.current_zone_id:
            mapping[worker.id] = worker.current_zone_id
    return mapping


def apply_overrides_to_assignment(
    assignment: dict[str, str],
    workers: list[Worker],
    overrides: list[Override],
) -> dict[str, str]:
    result = dict(assignment)
    worker_by_id = {worker.id: worker for worker in workers}
    for override in overrides:
        if override.type == OverrideType.LOCK_WORKER_ZONE and override.worker_id and override.zone_id:
            if override.worker_id in worker_by_id:
                result[override.worker_id] = override.zone_id
        if override.type == OverrideType.NO_MOVE_FROM_ZONE and override.zone_id:
            for worker in workers:
                if worker.current_zone_id == override.zone_id and worker.id in result:
                    result[worker.id] = override.zone_id
        if override.type == OverrideType.REJECT_REASSIGNMENT and override.worker_id:
            worker = worker_by_id.get(override.worker_id)
            if worker and worker.current_zone_id:
                result[worker.id] = worker.current_zone_id
    return result
