"""Self-healing loop: classify failures, analyze with Nova 2 Lite, rewrite and redeploy."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from enum import Enum
from typing import Optional

import boto3

from backend.config import settings
from backend.models.execution import ExecutionResult, RunStatus
from backend.models.workflow import RepairRecord, WorkflowDefinition
from backend.services import deployer, synthesizer
from backend.storage import dynamo, s3

_bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)


class FailureType(str, Enum):
    TRANSIENT = "transient"
    AUTH_EXPIRED = "auth_expired"
    UI_CHANGE = "ui_change"
    LOGIC_ERROR = "logic_error"
    LOOP_DETECTED = "loop_detected"
    ACT_AGENT_FAILED = "act_agent_failed"
    ACT_MAX_STEPS = "act_max_steps"
    ACT_UNAVAILABLE = "act_unavailable"


def classify_failure(result: ExecutionResult) -> FailureType:
    """Heuristic failure classification."""
    err = (result.error_msg or "").lower()

    # Nova Act specific errors
    if "actagentfailed" in err or "act agent failed" in err:
        return FailureType.ACT_AGENT_FAILED
    if "actexceededmaxstepserror" in err or "max steps" in err:
        return FailureType.ACT_MAX_STEPS
    if "actserviceunavailableerror" in err or "service unavailable" in err:
        return FailureType.ACT_UNAVAILABLE

    if any(kw in err for kw in ("timeout", "connection", "network", "dns")):
        return FailureType.TRANSIENT
    if any(kw in err for kw in ("401", "403", "auth", "login", "expired", "token")):
        return FailureType.AUTH_EXPIRED
    if any(kw in err for kw in ("not found", "element", "selector", "stale", "no such")):
        return FailureType.UI_CHANGE
    return FailureType.LOGIC_ERROR


HEAL_SYSTEM_PROMPT = """\
You are Understudy Healer. Fix broken workflow code using semantic instructions only.

The code must follow this structure:
- Function: def main(payload=None)
- Use Workflow context manager and NovaAct sessions
- Parameters via payload.get("key", default)
- ONLY semantic nova.act() instructions (no coordinates, no selectors)
- Credentials typed via nova.page.keyboard.type()

Output ONLY the fixed Python code block."""


def analyze_failure(
    workflow: WorkflowDefinition,
    result: ExecutionResult,
    last_success_screenshot_key: Optional[str] = None,
) -> str:
    """Use Nova 2 Lite to analyze the failure and suggest a fix."""
    content: list[dict] = []

    # Add failure screenshot if available
    if result.screenshots:
        try:
            png_bytes = s3.download_bytes(result.screenshots[-1])
            content.append({
                "image": {
                    "format": "png",
                    "source": {"bytes": png_bytes},
                }
            })
            content.append({"text": "Above: screenshot at the point of failure."})
        except Exception:
            pass

    # Add last success screenshot if available
    if last_success_screenshot_key:
        try:
            png_bytes = s3.download_bytes(last_success_screenshot_key)
            content.append({
                "image": {
                    "format": "png",
                    "source": {"bytes": png_bytes},
                }
            })
            content.append({"text": "Above: screenshot from last successful run."})
        except Exception:
            pass

    content.append({
        "text": (
            f"Workflow code:\n```python\n{workflow.code}\n```\n\n"
            f"Error message: {result.error_msg}\n\n"
            "Analyze the failure. If the UI has changed, produce a FIXED version of the code. "
            "The code must define main(payload=None) using Workflow and NovaAct context managers. "
            "Use ONLY semantic nova.act() instructions (no coordinates). "
            "Output ONLY the fixed Python code block."
        )
    })

    body = json.dumps({
        "schemaVersion": "messages-v1",
        "messages": [{"role": "user", "content": content}],
        "system": [{"text": HEAL_SYSTEM_PROMPT}],
        "inferenceConfig": {"maxTokens": 4096, "temperature": 0.1},
        "additionalModelRequestFields": {
            "thinking": {
                "type": "enabled",
                "budget_tokens": 8000,
            },
        },
    })

    response = _bedrock.invoke_model(
        modelId=settings.nova_model_id,
        contentType="application/json",
        accept="application/json",
        body=body,
    )

    result_body = json.loads(response["body"].read())
    for block in result_body.get("output", {}).get("message", {}).get("content", []):
        if "text" in block:
            return block["text"]
    return ""


def run_healing_loop(
    workflow: WorkflowDefinition,
    failed_result: ExecutionResult,
    user_id: str,
) -> ExecutionResult | None:
    """
    State machine:
    - TRANSIENT / ACT_UNAVAILABLE → retry once (redeploy + run)
    - AUTH_EXPIRED → return None (notify user)
    - UI_CHANGE / ACT_AGENT_FAILED / ACT_MAX_STEPS → rewrite up to max_heal_rewrites times
    - LOOP_DETECTED → return None
    """
    failure_type = classify_failure(failed_result)

    if failure_type in (FailureType.TRANSIENT, FailureType.ACT_UNAVAILABLE):
        # Simple retry via ACR
        if not workflow.deployment_id:
            return None
        return deployer.trigger_run(
            workflow.workflow_id, workflow.deployment_id, workflow.version,
            failed_result.parameters, user_id,
        )

    if failure_type in (FailureType.AUTH_EXPIRED, FailureType.LOOP_DETECTED):
        return None  # Escalate to user

    # UI_CHANGE, LOGIC_ERROR, ACT_AGENT_FAILED, ACT_MAX_STEPS → attempt rewrite
    seen_hashes: set[str] = {_code_hash(workflow.code)}

    for attempt in range(settings.max_heal_rewrites):
        fixed_text = analyze_failure(workflow, failed_result)
        fixed_code = synthesizer._extract_code(fixed_text)

        # Loop detection: if we've seen this code before, stop
        h = _code_hash(fixed_code)
        if h in seen_hashes:
            return None
        seen_hashes.add(h)

        # Deploy fixed code
        try:
            new_deployment_id = deployer.deploy_workflow(
                workflow.workflow_id, fixed_code, workflow.version + 1, workflow.name,
            )
        except RuntimeError:
            return None

        # Canary run via ACR
        canary_result = deployer.trigger_run(
            workflow.workflow_id, new_deployment_id, workflow.version + 1,
            failed_result.parameters, user_id,
        )

        if canary_result.status == RunStatus.SUCCESS:
            # Upgrade workflow version
            workflow.code = fixed_code
            workflow.version += 1
            workflow.deployment_id = new_deployment_id
            workflow.repair_history.append(RepairRecord(
                version=workflow.version,
                timestamp=datetime.utcnow(),
                failure_type=failure_type.value,
                diff_summary=f"Healed on attempt {attempt + 1}",
            ))
            dynamo.put_workflow(workflow)
            return canary_result

        # Update for next iteration
        failed_result = canary_result

    return None  # Max rewrites exceeded


def _code_hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()
