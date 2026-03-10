"""Workflow CRUD routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.models.workflow import WorkflowDefinition
from backend.routers.auth import get_user_id
from backend.storage import dynamo

router = APIRouter(prefix="/workflows", tags=["workflows"])


class ScheduleUpdate(BaseModel):
    schedule: Optional[str] = None


@router.get("/", response_model=list[WorkflowDefinition])
async def list_workflows(user_id: str = Depends(get_user_id)):
    return dynamo.list_workflows(owner_id=user_id)


@router.get("/{workflow_id}", response_model=WorkflowDefinition)
async def get_workflow(workflow_id: str, user_id: str = Depends(get_user_id)):
    wf = dynamo.get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return wf


@router.delete("/{workflow_id}")
async def delete_workflow(workflow_id: str, version: int = 1, user_id: str = Depends(get_user_id)):
    wf = dynamo.get_workflow(workflow_id, version)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if wf.owner_id != user_id:
        raise HTTPException(status_code=403, detail="Not the owner")
    dynamo.delete_workflow(workflow_id, version)
    return {"deleted": True}


@router.put("/{workflow_id}/schedule")
async def update_schedule(
    workflow_id: str, body: ScheduleUpdate, version: int = 1, user_id: str = Depends(get_user_id)
):
    wf = dynamo.get_workflow(workflow_id, version)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    dynamo.update_workflow_schedule(workflow_id, version, body.schedule)
    return {"schedule": body.schedule}
