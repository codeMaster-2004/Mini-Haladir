"""Simulated source systems. Each module is independently queryable."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.domain.models import Forecast, Order, Wave, Worker, Zone
from app.infrastructure import seed


@dataclass
class WmsSource:
    zones: list[Zone] = field(default_factory=seed.zones)
    orders: list[Order] = field(default_factory=seed.orders)
    inventory_units: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.inventory_units:
            self.inventory_units = {zone.id: 18_000 + i * 2500 for i, zone in enumerate(self.zones)}

    def snapshot(self) -> dict[str, object]:
        return {
            "system": "WMS",
            "connected": True,
            "zones": [zone.model_dump() for zone in self.zones],
            "open_orders": len([order for order in self.orders if not order.completed]),
            "inventory_units": self.inventory_units,
        }


@dataclass
class LaborSource:
    workers: list[Worker] = field(default_factory=seed.workers)

    def snapshot(self) -> dict[str, object]:
        return {
            "system": "Labor Management",
            "connected": True,
            "headcount": len(self.workers),
            "available": len([w for w in self.workers if w.available and not w.callout]),
            "callouts": len([w for w in self.workers if w.callout]),
        }


@dataclass
class PlanningSource:
    waves: list[Wave] = field(default_factory=seed.waves)
    forecasts: list[Forecast] = field(default_factory=list)

    def snapshot(self) -> dict[str, object]:
        return {
            "system": "Planning",
            "connected": True,
            "waves": len(self.waves),
            "forecasts": [item.model_dump() for item in self.forecasts],
        }


@dataclass
class EventSource:
    events: list[dict[str, object]] = field(default_factory=list)

    def emit(self, event: dict[str, object]) -> None:
        self.events.append(event)

    def snapshot(self) -> dict[str, object]:
        return {
            "system": "Event Stream",
            "connected": True,
            "events": self.events[-25:],
        }
