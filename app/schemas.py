from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

# Fictional demonstration ranges only
LIMITS = {
    "temperature": ("°C", 30, 40),
    "pressure": ("bar", 1, 3),
    "gas_flow": ("m³/h", 100, 200),
    "ph": ("pH", 6.5, 8),
    "voltage": ("V", 210, 250),
}
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}$")]


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    event_id: Identifier
    sensor_id: Identifier
    equipment_id: Identifier
    metric: Literal["temperature", "pressure", "gas_flow", "ph", "voltage"]
    unit: str
    value: float = Field(strict=True, allow_inf_nan=False, ge=-1000000, le=1000000)
    timestamp: AwareDatetime

    @field_validator("timestamp", mode="before")
    @classmethod
    def timestamp_format(cls, value):
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("Use an ISO 8601 timestamp with a timezone")
        return value

    @model_validator(mode="after")
    def check_measurement(self):
        if self.unit != LIMITS[self.metric][0]:
            raise ValueError(f"Expected unit {LIMITS[self.metric][0]}")
        if self.metric == "ph" and not 0 <= self.value <= 14:
            raise ValueError("pH must be between 0 and 14")
        if (
            self.timestamp > datetime.now(UTC) + timedelta(minutes=5)
            or self.timestamp.year < 1970
        ):
            raise ValueError("Timestamp outside supported range")
        self.timestamp = self.timestamp.astimezone(UTC).replace(tzinfo=None)
        return self


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int = Field(default=1, ge=1, le=1000000)
    per_page: int = Field(default=20, ge=1, le=100)
    sensor_id: Identifier | None = None
    equipment_id: Identifier | None = None
    metric: str | None = None
    status: Literal["normal", "high", "low"] | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    q: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def validate_range(self):
        for bound in (self.start, self.end):
            if bound and not 2 <= bound.year <= 9998:
                raise ValueError("Unsupported date range")
        if self.metric and self.metric not in LIMITS:
            raise ValueError("Unknown metric")
        if self.start and self.end and self.start >= self.end:
            raise ValueError("End must follow start")
        return self
