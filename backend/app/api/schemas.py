from pydantic import BaseModel, Field

from app.domain.models import ObjectiveWeights, OverrideType


class AdvanceRequest(BaseModel):
    minutes: int = Field(default=5, ge=1, le=60)


class DisruptionRequest(BaseModel):
    kind: str = "afternoon_volume_spike"


class OptimizeRequest(BaseModel):
    weights: ObjectiveWeights | None = None
    sla_hard: bool = False


class OverrideRequest(BaseModel):
    type: OverrideType
    label: str | None = None
    worker_id: str | None = None
    zone_id: str | None = None
    wave_id: str | None = None
    note: str = ""


class AcceptRequest(BaseModel):
    action: str = "accepted"
