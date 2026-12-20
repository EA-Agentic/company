"""Bounded deterministic schedule preview; no occurrence materialization."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RoutineSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    cadence: Literal["daily", "weekly"]
    zone: str = Field(min_length=1, max_length=80)
    start_on: date
    local_time: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    weekday: int | None = Field(default=None, ge=0, le=6, strict=True)

    @field_validator("start_on", mode="before")
    @classmethod
    def calendar_date(cls, value):
        if type(value) is date:
            return value
        if not isinstance(value, str) or len(value) != 10 or value[4] != "-" or value[7] != "-":
            raise ValueError("Use a local calendar date in YYYY-MM-DD format")
        return value

    @model_validator(mode="after")
    def check_schedule(self):
        if not date(2000, 1, 1) <= self.start_on <= date(2100, 12, 31):
            raise ValueError("Start date outside supported routine range")
        if (self.cadence == "weekly") != (self.weekday is not None):
            raise ValueError("Weekly schedules need one weekday (Monday=0)")
        try:
            ZoneInfo(self.zone)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Unavailable IANA time zone") from None
        return self


def resolve_slot(day: date, schedule: RoutineSchedule):
    zone = ZoneInfo(schedule.zone)
    wall = datetime.combine(day, time.fromisoformat(schedule.local_time))
    candidates = set()
    for fold in (0, 1):
        instant = wall.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == wall:
            candidates.add(instant)
    # A missing wall time is skipped. A repeated wall time runs once at
    # the earliest corresponding UTC instant. No naive datetime fallback.
    return min(candidates) if candidates else None


def due_slot(schedule: RoutineSchedule, now: datetime):
    """The one live five-minute slot, including a local-midnight boundary."""
    if now.tzinfo is None:
        raise ValueError("Timezone-aware scheduler time required")
    now = now.astimezone(timezone.utc)
    zone = ZoneInfo(schedule.zone)
    # A midnight offset change can skip a whole date. Use the actual UTC
    # window endpoints, not calendar subtraction, to locate the prior slot.
    window_start = now - timedelta(minutes=5)
    for day in dict.fromkeys((now.astimezone(zone).date(), window_start.astimezone(zone).date())):
        if not schedule.start_on <= day <= date(2100, 12, 31):
            continue
        if schedule.cadence == "weekly" and day.weekday() != schedule.weekday:
            continue
        slot = resolve_slot(day, schedule)
        if slot is not None and window_start <= slot <= now:
            return slot
    return None


def preview_slots(schedule: RoutineSchedule, now: datetime, limit: int = 5):
    if now.tzinfo is None or not 1 <= limit <= 10:
        raise ValueError("Invalid preview bounds")
    zone = ZoneInfo(schedule.zone)
    start = max(schedule.start_on, now.astimezone(zone).date())
    occurrences, skipped = [], []
    for delta in range(366):
        day = start + timedelta(days=delta)
        if day > date(2100, 12, 31):
            break
        if schedule.cadence == "weekly" and day.weekday() != schedule.weekday:
            continue
        slot = resolve_slot(day, schedule)
        if slot is None:
            skipped.append(day.isoformat())
            continue
        if slot < now:
            continue
        occurrences.append({"local_date": day.isoformat(), "utc": slot.isoformat(),
                            "local": slot.astimezone(zone).isoformat()})
        if len(occurrences) >= limit:
            break
    return {"items": occurrences, "skipped_gap_dates": skipped,
            "gap_policy": "skip", "fold_policy": "earliest_utc_once",
            "missed_policy": "skip_old", "overlap_limit": 1,
            "preview_only": True, "evaluated_at": now.astimezone(timezone.utc).isoformat()}
