"""Execution routes: deploy and run workflows via Nova Act ACR."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from backend.models.execution import ExecutionResult
from backend.routers.auth import get_user_id
from backend.services import deployer
from backend.storage import dynamo

router = APIRouter(tags=["execution"])


class RunRequest(BaseModel):
    parameters: dict = {}


class RunResponse(BaseModel):
    run_id: str
    status: str


class DeployResponse(BaseModel):
    deployment_id: str


@router.post("/workflows/{workflow_id}/deploy", response_model=DeployResponse)
async def deploy_workflow(
    workflow_id: str,
    user_id: str = Depends(get_user_id),
):
    """Deploy a workflow to Nova Act ACR."""
    wf = dynamo.get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")

    deployment_id = deployer.deploy_workflow(
        workflow_id=wf.workflow_id,
        code=wf.code,
        version=wf.version,
        workflow_name=wf.name,
    )
    return DeployResponse(deployment_id=deployment_id)


@router.post("/workflows/{workflow_id}/run", response_model=RunResponse)
async def run_workflow(
    workflow_id: str,
    body: RunRequest,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_user_id),
):
    """Trigger a workflow run on Nova Act ACR."""
    wf = dynamo.get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")

    if not wf.deployment_id:
        raise HTTPException(status_code=400, detail="Workflow not deployed. Call /deploy first.")

    import uuid
    run_id = str(uuid.uuid4())

    def _execute():
        deployer.trigger_run(
            workflow_id=wf.workflow_id,
            deployment_id=wf.deployment_id,
            version=wf.version,
            parameters=body.parameters,
            user_id=user_id,
        )

    background_tasks.add_task(_execute)
    return RunResponse(run_id=run_id, status="pending")


@router.get("/workflows/{workflow_id}/runs", response_model=list[ExecutionResult])
async def list_runs(
    workflow_id: str,
    user_id: str = Depends(get_user_id),
):
    """List execution runs for a workflow, most recent first."""
    return dynamo.list_runs(workflow_id)


@router.get("/runs/{run_id}", response_model=ExecutionResult)
async def get_run(run_id: str, user_id: str = Depends(get_user_id)):
    result = dynamo.get_run(run_id)
    if not result:
        raise HTTPException(status_code=404, detail="Run not found")
    return result
