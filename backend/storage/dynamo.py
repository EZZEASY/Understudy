"""DynamoDB CRUD operations for workflows, runs, and concurrency."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import boto3
from botocore.exceptions import ClientError

from backend.config import settings
from backend.models.execution import ExecutionResult, RunStatus
from backend.models.workflow import WorkflowDefinition

_dynamo = boto3.resource("dynamodb", region_name=settings.aws_region)
_workflows = _dynamo.Table(settings.dynamo_workflows_table)
_runs = _dynamo.Table(settings.dynamo_runs_table)
_concurrency = _dynamo.Table(settings.dynamo_concurrency_table)


# ── Workflows ───────────────────────────────────────────────────────

def put_workflow(wf: WorkflowDefinition) -> None:
    _workflows.put_item(Item=_serialize(wf))


def get_workflow(workflow_id: str, version: int | None = None) -> Optional[WorkflowDefinition]:
    if version is not None:
        resp = _workflows.get_item(Key={"workflow_id": workflow_id, "version": version})
    else:
        # Get latest version
        resp = _workflows.query(
            KeyConditionExpression="workflow_id = :wid",
            ExpressionAttributeValues={":wid": workflow_id},
            ScanIndexForward=False,
            Limit=1,
        )
        items = resp.get("Items", [])
        return WorkflowDefinition(**items[0]) if items else None
    item = resp.get("Item")
    return WorkflowDefinition(**item) if item else None


def list_workflows(owner_id: str | None = None, limit: int = 50) -> list[WorkflowDefinition]:
    if owner_id:
        resp = _workflows.query(
            IndexName="owner_id-created_at-index",
            KeyConditionExpression="owner_id = :oid",
            ExpressionAttributeValues={":oid": owner_id},
            ScanIndexForward=False,
            Limit=limit,
        )
    else:
        resp = _workflows.scan(Limit=limit)
    return [WorkflowDefinition(**item) for item in resp.get("Items", [])]


def delete_workflow(workflow_id: str, version: int) -> None:
    _workflows.delete_item(Key={"workflow_id": workflow_id, "version": version})


def update_workflow_schedule(workflow_id: str, version: int, schedule: str | None) -> None:
    _workflows.update_item(
        Key={"workflow_id": workflow_id, "version": version},
        UpdateExpression="SET schedule = :s",
        ExpressionAttributeValues={":s": schedule},
    )


def increment_workflow_stats(workflow_id: str, version: int, success: bool) -> None:
    field = "stats.success_count" if success else "stats.fail_count"
    _workflows.update_item(
        Key={"workflow_id": workflow_id, "version": version},
        UpdateExpression=f"SET stats.total_runs = stats.total_runs + :one, {field} = {field} + :one",
        ExpressionAttributeValues={":one": 1},
    )


# ── Runs ────────────────────────────────────────────────────────────

def put_run(run: ExecutionResult) -> None:
    _runs.put_item(Item=_serialize(run))


def get_run(run_id: str) -> Optional[ExecutionResult]:
    resp = _runs.get_item(Key={"run_id": run_id})
    item = resp.get("Item")
    return ExecutionResult(**item) if item else None


def update_run_status(run_id: str, status: RunStatus, error_msg: str | None = None) -> None:
    expr = "SET #s = :s, end_time = :t"
    vals: dict = {":s": status.value, ":t": datetime.utcnow().isoformat()}
    if error_msg:
        expr += ", error_msg = :e"
        vals[":e"] = error_msg
    _runs.update_item(
        Key={"run_id": run_id},
        UpdateExpression=expr,
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues=vals,
    )


def list_runs(workflow_id: str, limit: int = 20) -> list[ExecutionResult]:
    resp = _runs.query(
        IndexName="workflow_id-start_time-index",
        KeyConditionExpression="workflow_id = :wid",
        ExpressionAttributeValues={":wid": workflow_id},
        ScanIndexForward=False,
        Limit=limit,
    )
    return [ExecutionResult(**item) for item in resp.get("Items", [])]


# ── Concurrency ─────────────────────────────────────────────────────

def acquire_slot(user_id: str) -> bool:
    """Atomic increment with condition: slots < max_concurrent_per_user."""
    try:
        _concurrency.update_item(
            Key={"user_id": user_id},
            UpdateExpression="SET slots = if_not_exists(slots, :zero) + :one",
            ConditionExpression="attribute_not_exists(slots) OR slots < :max",
            ExpressionAttributeValues={
                ":zero": 0,
                ":one": 1,
                ":max": settings.max_concurrent_per_user,
            },
        )
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def release_slot(user_id: str) -> None:
    try:
        _concurrency.update_item(
            Key={"user_id": user_id},
            UpdateExpression="SET slots = slots - :one",
            ConditionExpression="slots > :zero",
            ExpressionAttributeValues={":one": 1, ":zero": 0},
        )
    except ClientError:
        pass


# ── Helpers ─────────────────────────────────────────────────────────

def _serialize(model) -> dict:
    """Convert Pydantic model to DynamoDB-safe dict."""
    data = model.model_dump(mode="json")
    return _convert_floats(data)


def _convert_floats(obj):
    """DynamoDB doesn't support float — convert to Decimal-safe strings or ints."""
    from decimal import Decimal
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _convert_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_convert_floats(i) for i in obj]
    return obj
