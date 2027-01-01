from pydantic import AfterValidator, BaseModel, field_validator, model_validator, Field
from typing import Annotated, List, Literal, Optional
from datetime import datetime, timedelta, timezone

# The event QR opens this long before the start unless the admin picks a time.
QR_OPENS_BEFORE_START = timedelta(hours=12)
# Events stored before ends_at was required are treated as lasting this long.
DEFAULT_EVENT_LENGTH = timedelta(hours=3)
# Scheduled event reminder defaults & bounds (Q-d).
DEFAULT_REMINDER_OFFSETS_MINUTES = [1440]
MIN_REMINDER_OFFSET_MINUTES = 5
MAX_REMINDER_OFFSET_MINUTES = 43200  # 30 days
MAX_REMINDER_OFFSETS = 5


def _to_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


# A time sent by a client. Without an offset it is read as UTC, so event times can always be compared.
UtcDatetime = Annotated[datetime, AfterValidator(_to_utc)]


def normalize_reminder_offsets(values: Optional[List[int]]) -> List[int]:
    if values is None:
        return list(DEFAULT_REMINDER_OFFSETS_MINUTES)
    cleaned: set[int] = set()
    for val in values:
        if isinstance(val, bool) or not isinstance(val, int):
            raise ValueError("reminder_offsets_minutes entries must be integers")
        if val < MIN_REMINDER_OFFSET_MINUTES or val > MAX_REMINDER_OFFSET_MINUTES:
            raise ValueError(
                f"reminder_offsets_minutes entries must be between {MIN_REMINDER_OFFSET_MINUTES} and {MAX_REMINDER_OFFSET_MINUTES}"
            )
        cleaned.add(val)
    if len(cleaned) > MAX_REMINDER_OFFSETS:
        raise ValueError(f"At most {MAX_REMINDER_OFFSETS} reminders can be configured per event")
    return sorted(cleaned, reverse=True)


def event_times_error(starts_at: datetime, ends_at: datetime, qr_opens_at: datetime, qr_closes_at: datetime) -> Optional[str]:
    """Why these event times aren't allowed, or None. One rule for create, update and check-in."""
    if ends_at <= starts_at:
        return "ends_at_before_starts_at"
    if qr_closes_at > ends_at:
        return "qr_window_after_event_end"
    if qr_opens_at >= qr_closes_at:
        return "qr_opens_after_closes"
    return None

def _as_datetime(value) -> Optional[datetime]:
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def stored_event_times(row: dict) -> tuple[datetime, datetime, datetime, datetime]:
    """(start, end, QR opens, QR closes) of a stored event, filling the defaults for
    events saved before an end and a QR window were required."""
    starts_at = _as_datetime(row["starts_at"])
    ends_at = _as_datetime(row.get("ends_at")) or starts_at + DEFAULT_EVENT_LENGTH
    qr_opens_at = _as_datetime(row.get("qr_opens_at")) or starts_at - QR_OPENS_BEFORE_START
    qr_closes_at = _as_datetime(row.get("qr_closes_at")) or ends_at
    return starts_at, ends_at, qr_opens_at, qr_closes_at


class EventType(BaseModel):
    id: str
    slug: str
    name: str
    description: Optional[str] = None
    active: bool = True
    sort_order: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class EventTypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    slug: Optional[str] = Field(default=None, max_length=80)
    description: Optional[str] = Field(default=None, max_length=300)
    sort_order: int = 0


class EventTypeUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    description: Optional[str] = Field(default=None, max_length=300)
    active: Optional[bool] = None
    sort_order: Optional[int] = None


class EventTypeListResponse(BaseModel):
    items: List[EventType]


class Event(BaseModel):
    id: str   
    title: str
    description: Optional[str]
    event_type_id: Optional[str] = None
    event_type_name: Optional[str] = None
    starts_at: datetime
    ends_at: Optional[datetime]
    qr_opens_at: Optional[datetime] = Field(default=None, description="When the event QR starts being accepted")
    qr_closes_at: Optional[datetime] = Field(default=None, description="When the event QR stops being accepted (at the latest the end)")
    location: Optional[str]
    image_path: Optional[str] = None
    image_alt: Optional[str] = None
    image_url: Optional[str] = Field(default=None, description="Publicly accessible URL for the image (server-computed)")
    created_at: datetime
    updated_at: Optional[datetime] = None
    attended: bool = Field(False, description="Whether the calling student attended this event")
    reminder_offsets_minutes: List[int] = Field(
        default_factory=lambda: list(DEFAULT_REMINDER_OFFSETS_MINUTES),
        description="Minutes before event start to send scheduled reminders ([] = disabled)",
    )

    @field_validator("reminder_offsets_minutes", mode="before")
    @classmethod
    def _default_event_reminders(cls, v):
        if v is None:
            return list(DEFAULT_REMINDER_OFFSETS_MINUTES)
        return v


class EventListResponse(BaseModel):
    items: List[Event]
    next_cursor: Optional[str] = None


class EventAttendee(BaseModel):
    name: str
    batch_year: Optional[int] = Field(None, description="The student's batch (E.C. year joined) when known")
    timestamp: datetime
    method: Literal["qr", "manual"]


class EventAttendeesResponse(BaseModel):
    items: List[EventAttendee]


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, description="Optional markdown description")
    event_type_id: Optional[str] = None
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    qr_opens_at: Optional[UtcDatetime] = Field(default=None, description="Default: 12 hours before the start")
    qr_closes_at: Optional[UtcDatetime] = Field(default=None, description="Default: the end; never after it")
    location: Optional[str] = Field(default=None, max_length=160)
    image_path: Optional[str] = None
    image_alt: Optional[str] = Field(default=None, max_length=140)
    reminder_offsets_minutes: List[int] = Field(
        default_factory=lambda: list(DEFAULT_REMINDER_OFFSETS_MINUTES),
        description="Minutes before start to send scheduled reminders (default [1440] = 1 day before, [] = none)",
    )

    @field_validator("reminder_offsets_minutes")
    @classmethod
    def validate_reminder_offsets(cls, v):
        return normalize_reminder_offsets(v)

    @model_validator(mode="after")
    def fill_and_check_times(self):
        if self.qr_opens_at is None:
            self.qr_opens_at = self.starts_at - QR_OPENS_BEFORE_START
        if self.qr_closes_at is None:
            self.qr_closes_at = self.ends_at
        problem = event_times_error(self.starts_at, self.ends_at, self.qr_opens_at, self.qr_closes_at)
        if problem:
            raise ValueError(problem)
        return self

    @field_validator("description")
    @classmethod
    def validate_description(cls, v):  # type: ignore[override]
        if v is None:
            return v
        if not v.strip():
            # Normalize empty/whitespace-only to None to satisfy DB check constraints
            return None
        return v

class EventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    event_type_id: Optional[str] = None
    starts_at: Optional[UtcDatetime] = None
    ends_at: Optional[UtcDatetime] = None
    qr_opens_at: Optional[UtcDatetime] = None
    qr_closes_at: Optional[UtcDatetime] = None
    location: Optional[str] = None
    image_path: Optional[str] = None
    image_alt: Optional[str] = None
    reminder_offsets_minutes: Optional[List[int]] = None

    @field_validator("reminder_offsets_minutes")
    @classmethod
    def validate_update_reminder_offsets(cls, v):
        if v is None:
            return None
        return normalize_reminder_offsets(v)

    @field_validator("description")
    @classmethod
    def validate_update_description(cls, v):  # type: ignore[override]
        if v is None:
            return v
        if not v.strip():
            # Treat empty string as request to clear description
            return None
        return v

    # Times are checked in the service against the stored event merged with the change.


class EventReminderDispatchedItem(BaseModel):
    event_id: str
    event_title: str
    offset_minutes: int
    scheduled_for: datetime
    recipient_count: int


class EventRemindersRunResponse(BaseModel):
    sent_count: int
    items: List[EventReminderDispatchedItem]
