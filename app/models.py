from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class CallStatus(str, Enum):
    INITIATED = "initiated"
    RINGING = "ringing"
    IN_PROGRESS = "in-progress"
    COMPLETED = "completed"
    FAILED = "failed"


STATUS_RANK: dict[CallStatus, int] = {
    CallStatus.INITIATED: 1,
    CallStatus.RINGING: 2,
    CallStatus.IN_PROGRESS: 3,
    CallStatus.COMPLETED: 4,
    CallStatus.FAILED: 4,
}


class WebhookEventRequest(BaseModel):
    event_id: str = Field(min_length=1, max_length=255)
    call_id: str = Field(min_length=1, max_length=255)
    status: CallStatus
    timestamp: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebhookEventResponse(BaseModel):
    event_id: str
    call_id: str
    duplicate: bool
    state_updated: bool
    current_status: CallStatus


class CallEventRecord(BaseModel):
    event_id: str
    status: CallStatus
    timestamp: datetime
    metadata: dict[str, Any]
    received_at: datetime


class CallStateResponse(BaseModel):
    call_id: str
    status: CallStatus
    last_event_timestamp: datetime
    metadata: dict[str, Any]
    updated_at: datetime
    events: list[CallEventRecord] | None = None
