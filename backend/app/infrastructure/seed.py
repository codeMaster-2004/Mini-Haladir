"""Deterministic seed for the Chicago Fulfillment Center demo.

Calibrated so the afternoon volume-spike + 3 picker callouts yields a
large SLA miss on the incumbent plan, and a feasible reallocation
recovers most of it. Numbers are produced by the projector, not hardcoded
into the UI.
"""

from __future__ import annotations

import random
from datetime import datetime, timezone

from app.domain.models import (
    Forecast,
    Order,
    OrderPriority,
    Shift,
    Skill,
    TaskType,
    Warehouse,
    Wave,
    Worker,
    Zone,
)

NOW_MINUTE = 14 * 60  # 14:00
SEED = 42

FIRST_NAMES = [
    "Amina", "Luis", "Priya", "Marcus", "Elena", "Noah", "Sofia", "Jamal",
    "Hana", "Owen", "Mei", "Diego", "Ivy", "Chris", "Nadia", "Theo",
    "Grace", "Ravi", "Leah", "Samir", "Nora", "Kai", "Yara", "Ben",
    "Aisha", "Cole", "Jin", "Marta", "Evan", "Zara", "Hugo", "Iris",
    "Pablo", "Quinn", "Remy", "Sana", "Tariq", "Uma", "Vera", "Wes",
    "Xena", "Yuri", "Zoe", "Arjun", "Blair", "Cora", "Drew", "Eden",
    "Farah", "Gabe",
]
LAST_NAMES = [
    "Haddad", "Ortiz", "Shah", "Bennett", "Volkov", "Park", "Rossi", "Okoye",
    "Nakamura", "Walsh", "Chen", "Alvarez", "Brooks", "Nguyen", "Hassan",
    "Klein", "Patel", "Murray", "Khan", "Ibrahim",
]


def zones() -> list[Zone]:
    return [
        Zone(
            id="zone-a",
            name="Zone A — Ambient Pick",
            code="A",
            primary_task=TaskType.PICK,
            max_workers=12,
            min_workers=4,
            square_feet=42000,
            description="Standard each-pick for ambient grocery and GM.",
        ),
        Zone(
            id="zone-b",
            name="Zone B — Bulk Pick",
            code="B",
            primary_task=TaskType.BULK_PICK,
            max_workers=16,
            min_workers=6,
            square_feet=61000,
            description="Pallet and case-pick for wholesale and club orders.",
        ),
        Zone(
            id="zone-c",
            name="Zone C — Pack",
            code="C",
            primary_task=TaskType.PACK,
            max_workers=10,
            min_workers=6,
            square_feet=18000,
            description="Pack, label, and manifest.",
        ),
        Zone(
            id="zone-d",
            name="Zone D — High-Velocity Pick",
            code="D",
            primary_task=TaskType.HIVEL_PICK,
            max_workers=14,
            min_workers=4,
            square_feet=28000,
            description="Tight-SLA e-commerce and premium-customer each-pick.",
        ),
    ]


def _name(rng: random.Random, index: int) -> str:
    return f"{FIRST_NAMES[index % len(FIRST_NAMES)]} {LAST_NAMES[index % len(LAST_NAMES)]}"


def workers(rng: random.Random | None = None) -> list[Worker]:
    rng = rng or random.Random(SEED)
    # Healthy incumbent: A8 B12 C6 D8 = 34. Three D pickers (W031–W033) call out
    # in the demo disruption, leaving D at 5 — the CURRENT plan in Decision Center.
    incumbent = (
        ["zone-a"] * 8
        + ["zone-b"] * 12
        + ["zone-c"] * 6
        + ["zone-d"] * 8
    )
    result: list[Worker] = []
    for index in range(50):
        if index < 34:
            current = incumbent[index]
            available = True
            shift = Shift(start_minute=6 * 60, end_minute=16 * 60 + 30)
        elif index < 42:
            current = ["zone-a", "zone-b", "zone-c", "zone-d"][index % 4]
            available = True
            shift = Shift(start_minute=15 * 60, end_minute=23 * 60)
        else:
            current = None
            available = False
            shift = Shift(start_minute=6 * 60, end_minute=14 * 60)

        if current == "zone-c":
            skills = [Skill(task_type=TaskType.PACK, proficiency=1.05)]
        elif current == "zone-b":
            skills = [Skill(task_type=TaskType.BULK_PICK, proficiency=1.1)]
            # Cross-trained pickers currently in bulk — the optimizer's move pool
            if index in {8, 9, 10, 11}:  # four cross-trained pickers the solver can send to D
                skills.append(Skill(task_type=TaskType.HIVEL_PICK, proficiency=1.0))
                skills.append(Skill(task_type=TaskType.PICK, proficiency=0.9))
        elif current == "zone-a":
            skills = [Skill(task_type=TaskType.PICK, proficiency=1.05)]
            if index == 0:
                skills.append(Skill(task_type=TaskType.HIVEL_PICK, proficiency=1.0))
        elif current == "zone-d":
            skills = [
                Skill(task_type=TaskType.HIVEL_PICK, proficiency=1.0),
            ]
        else:
            skills = [Skill(task_type=TaskType.PICK, proficiency=1.0)]

        result.append(
            Worker(
                id=f"W{index:03d}",
                name=_name(rng, index),
                skills=skills,
                shift=shift,
                current_zone_id=current,
                available=available,
                hourly_cost=26.0 + (index % 7),
                overtime_hourly_cost=39.0 + (index % 7),
                base_units_per_hour=20,
            )
        )
    return result


def waves() -> list[Wave]:
    return [
        Wave(id="wave-08", name="Wave 8", zone_id="zone-a", scheduled_minute=12 * 60 + 30, description="Ambient replenishment"),
        Wave(id="wave-09", name="Wave 9", zone_id="zone-b", scheduled_minute=13 * 60, description="Club bulk"),
        Wave(id="wave-10", name="Wave 10", zone_id="zone-c", scheduled_minute=13 * 60 + 15, description="Pack catch-up"),
        Wave(id="wave-11", name="Wave 11", zone_id="zone-d", scheduled_minute=13 * 60 + 20, description="Priority e-com"),
        Wave(id="wave-12", name="Wave 12", zone_id="zone-a", scheduled_minute=13 * 60 + 40, description="Grocery AMZ"),
        Wave(id="wave-13", name="Wave 13", zone_id="zone-d", scheduled_minute=14 * 60, description="Same-day hivel"),
        Wave(id="wave-14", name="Wave 14", zone_id="zone-b", scheduled_minute=14 * 60 + 10, description="Wholesale pallet — slack SLA"),
        Wave(id="wave-15", name="Wave 15", zone_id="zone-d", scheduled_minute=14 * 60 + 15, description="Premium customer drop"),
        Wave(id="wave-16", name="Wave 16", zone_id="zone-c", scheduled_minute=14 * 60 + 20, description="Outbound pack"),
        Wave(id="wave-17", name="Wave 17", zone_id="zone-a", scheduled_minute=14 * 60 + 45, description="Late ambient"),
        Wave(id="wave-18", name="Wave 18", zone_id="zone-d", scheduled_minute=15 * 60, description="Evening e-com"),
    ]


CUSTOMERS = [
    "Northwind Retail", "Atlas Grocery", "Helios Market", "Cedar & Co",
    "Priority Plus", "Harbor Club", "Lumen Direct", "Oak Street",
]


def _priority(rng: random.Random, zone_id: str, spike: bool) -> OrderPriority:
    roll = rng.random()
    if zone_id == "zone-d":
        if roll < 0.18:
            return OrderPriority.CRITICAL
        if roll < 0.48:
            return OrderPriority.HIGH
        return OrderPriority.STANDARD
    if zone_id == "zone-a" and roll < 0.12:
        return OrderPriority.HIGH
    if spike and zone_id == "zone-d" and roll < 0.22:
        return OrderPriority.CRITICAL
    return OrderPriority.STANDARD


def orders(rng: random.Random | None = None, include_spike: bool = False) -> list[Order]:
    """Build the open-order book.

    Zone D is sized so that with 5 workers at 20 u/h over a ~76 minute
    effective SLA horizon, ~147 orders miss; with 10 workers, ~21 miss.
    """
    rng = rng or random.Random(SEED)
    wave_list = waves()
    waves_by_zone = {
        "zone-a": [wave for wave in wave_list if wave.zone_id == "zone-a"],
        "zone-b": [wave for wave in wave_list if wave.zone_id == "zone-b"],
        "zone-c": [wave for wave in wave_list if wave.zone_id == "zone-c"],
        "zone-d": [wave for wave in wave_list if wave.zone_id == "zone-d"],
    }

    # Forecasted book. Afternoon spike appends 28% more volume, almost all into Zone D.
    counts = {
        "zone-a": 96,
        "zone-b": 110,
        "zone-c": 40,
        "zone-d": 160,
    }

    result: list[Order] = []
    seq = 0
    sla_horizon = {
        "zone-a": 140,
        "zone-b": 160,
        "zone-c": 150,
        "zone-d": 76,
    }
    for zone_id, count in counts.items():
        zone_waves = waves_by_zone[zone_id]
        for local_index in range(count):
            wave = zone_waves[local_index % len(zone_waves)]
            seq += 1
            jitter = 0 if zone_id == "zone-d" else rng.randint(0, 12)
            result.append(
                Order(
                    id=f"ORD-{seq:04d}",
                    customer=rng.choice(CUSTOMERS),
                    wave_id=wave.id,
                    zone_id=zone_id,
                    priority=_priority(rng, zone_id, False),
                    sla_minute=NOW_MINUTE + sla_horizon[zone_id] + jitter,
                    remaining_units=1.0,
                    forecasted=True,
                )
            )
    if include_spike:
        result.extend(spike_orders(rng, start_seq=seq))
    return result


def spike_orders(rng: random.Random | None = None, start_seq: int = 406) -> list[Order]:
    """114 unforecasted orders (~28% of 406). 21 are already past SLA."""
    rng = rng or random.Random(SEED + 7)
    d_waves = [wave for wave in waves() if wave.zone_id == "zone-d"]
    extra: list[Order] = []
    for local_index in range(114):
        wave = d_waves[local_index % len(d_waves)]
        already_missed = local_index < 21
        extra.append(
            Order(
                id=f"ORD-{start_seq + local_index + 1:04d}",
                customer=rng.choice(CUSTOMERS),
                wave_id=wave.id,
                zone_id="zone-d",
                priority=OrderPriority.STANDARD if already_missed else _priority(rng, "zone-d", True),
                sla_minute=NOW_MINUTE - 3 if already_missed else NOW_MINUTE + 76,
                remaining_units=1.0,
                forecasted=False,
            )
        )
    return extra


def forecasts(order_book: list[Order]) -> list[Forecast]:
    items: list[Forecast] = []
    for zone_id in ("zone-a", "zone-b", "zone-c", "zone-d"):
        zone_orders = [order for order in order_book if order.zone_id == zone_id]
        expected = sum(1 for order in zone_orders if order.forecasted)
        actual = len(zone_orders)
        items.append(
            Forecast(
                zone_id=zone_id,
                window_start=NOW_MINUTE,
                window_end=NOW_MINUTE + 180,
                expected_order_count=expected,
                actual_order_count=actual,
            )
        )
    return items


def warehouse() -> Warehouse:
    return Warehouse(id="wh-ord-chi", name="Chicago Fulfillment Center")


def clock_iso(now_minute: int) -> datetime:
    hour, minute = divmod(now_minute, 60)
    return datetime(2026, 8, 27, hour, minute, tzinfo=timezone.utc)
