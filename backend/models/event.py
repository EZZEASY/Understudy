"""Recorded browser event model."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class RecordedEvent(BaseModel):
    """A single user interaction captured by the content script."""

    type: str = Field(..., description="Event type: click | input | change | submit | navigate")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    url: str
    selector: str = Field(..., description="CDP-style selector: id > aria-label > name > tag+class")
    semantic_role: Optional[str] = Field(None, description="ARIA role or inferred semantic purpose")
    value: Optional[str] = Field(None, description="Input value (redacted if sensitive)")
    screenshot_key: Optional[str] = Field(None, description="S3 key for step screenshot")


class SessionEvents(BaseModel):
    """Batch of events for a recording session."""

    session_id: str
    events: list[RecordedEvent]
