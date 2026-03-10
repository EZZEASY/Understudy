"""Workflow definition model."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class WorkflowStats(BaseModel):
    total_runs: int = 0
    success_count: int = 0
    fail_count: int = 0

    @property
    def success_rate(self) -> float:
        return self.success_count / self.total_runs if self.total_runs else 0.0


class RepairRecord(BaseModel):
    version: int
    timestamp: datetime
    failure_type: str
    diff_summary: str


class WorkflowDefinition(BaseModel):
    """A synthesized automation workflow."""

    workflow_id: str
    name: str
    code: str = Field(..., description="Python source using nova_act semantic instructions")
    parameters: list[str] = Field(default_factory=list, description="Extracted function parameters")
    target_domains: list[str] = Field(default_factory=list)
    version: int = 1
    owner_id: str = ""
    is_public: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    stats: WorkflowStats = Field(default_factory=WorkflowStats)
    repair_history: list[RepairRecord] = Field(default_factory=list)
    deployment_id: Optional[str] = Field(None, description="Nova Act ACR deployment ID")
    schedule: Optional[str] = Field(None, description="Cron expression for scheduled runs")
