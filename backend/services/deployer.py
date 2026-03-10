"""Workflow deployment and execution via Nova Act ACR (Autonomous Cloud Runner)."""

from __future__ import annotations

import json
import subprocess
import uuid
from datetime import datetime
from typing import Optional

from backend.config import settings
from backend.models.execution import ExecutionResult, RunStatus
from backend.storage import dynamo


def deploy_workflow(
    workflow_id: str,
    code: str,
    version: int,
    workflow_name: str,
) -> str:
    """Deploy synthesized workflow code to Nova Act ACR via CLI.

    Returns the ACR deployment ID.
    """
    # Write code to a temp file for the CLI
    import tempfile
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".py", delete=False, prefix="understudy_"
    ) as f:
        f.write(code)
        code_path = f.name

    cmd = [
        "nova-act", "deploy",
        "--name", f"understudy-{workflow_id}-v{version}",
        "--file", code_path,
    ]

    if settings.nova_act_api_key:
        cmd.extend(["--api-key", settings.nova_act_api_key])

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

    if result.returncode != 0:
        raise RuntimeError(f"nova-act deploy failed: {result.stderr}")

    # Parse deployment ID from CLI output
    output = result.stdout.strip()
    # Expected output contains a deployment/endpoint ID
    for line in output.splitlines():
        if "deployment" in line.lower() or "id" in line.lower():
            # Extract ID-like token
            parts = line.split()
            for part in parts:
                if len(part) > 8 and not part.startswith("-"):
                    return part
    return output.splitlines()[-1].strip()


def trigger_run(
    workflow_id: str,
    deployment_id: str,
    version: int,
    parameters: dict,
    user_id: str,
) -> ExecutionResult:
    """Trigger a workflow run on Nova Act ACR.

    Returns an ExecutionResult with run_id for status polling.
    """
    run_id = str(uuid.uuid4())
    result = ExecutionResult(
        run_id=run_id,
        workflow_id=workflow_id,
        version=version,
        status=RunStatus.RUNNING,
        parameters=parameters,
    )
    dynamo.put_run(result)

    try:
        cmd = [
            "nova-act", "run",
            "--deployment", deployment_id,
            "--payload", json.dumps(parameters),
        ]
        if settings.nova_act_api_key:
            cmd.extend(["--api-key", settings.nova_act_api_key])

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=settings.nova_act_timeout)

        if proc.returncode != 0:
            result.status = RunStatus.FAILED
            result.error_msg = proc.stderr
        else:
            result.status = RunStatus.SUCCESS
        result.end_time = datetime.utcnow()
    except subprocess.TimeoutExpired:
        result.status = RunStatus.FAILED
        result.error_msg = "Nova Act run timed out"
        result.end_time = datetime.utcnow()
    except Exception as e:
        result.status = RunStatus.FAILED
        result.error_msg = f"{type(e).__name__}: {e}"
        result.end_time = datetime.utcnow()

    dynamo.put_run(result)
    dynamo.increment_workflow_stats(
        workflow_id, version, success=(result.status == RunStatus.SUCCESS)
    )
    return result


def get_run_status(deployment_id: str, run_id: str) -> Optional[dict]:
    """Query Nova Act ACR for the status of a run."""
    cmd = [
        "nova-act", "status",
        "--deployment", deployment_id,
        "--run", run_id,
    ]
    if settings.nova_act_api_key:
        cmd.extend(["--api-key", settings.nova_act_api_key])

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"raw": proc.stdout.strip()}
