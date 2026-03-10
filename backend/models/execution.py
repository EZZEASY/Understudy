"""Execution result model."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class RunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    HEALING = "healing"


class StepResult(BaseModel):
    step_index: int
    instruction: str
    status: RunStatus
    screenshot_key: Optional[str] = None
    error: Optional[str] = None
    duration_ms: int = 0


class ExecutionResult(BaseModel):
    """Result of running a workflow via Nova Act."""

    run_id: str
    workflow_id: str
    version: int = 1
    status: RunStatus = RunStatus.PENDING
    steps: list[StepResult] = Field(default_factory=list)
    error_msg: Optional[str] = None
    screenshots: list[str] = Field(default_factory=list, description="S3 keys")
    start_time: datetime = Field(default_factory=datetime.utcnow)
    end_time: Optional[datetime] = None
    parameters: dict = Field(default_factory=dict)
