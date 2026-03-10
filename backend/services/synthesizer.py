"""Workflow synthesis: recorded events → Nova Act Python code via Bedrock Nova 2 Lite."""

from __future__ import annotations

import ast
import json
import re

import boto3

from backend.config import settings
from backend.models.event import RecordedEvent

_bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)

SYSTEM_PROMPT = """\
You are Understudy Synthesizer. Given a sequence of recorded browser events, \
produce a Python function that uses the Nova Act SDK to replay the workflow.

RULES — you MUST follow every one:
1. Use ONLY semantic natural-language instructions for nova.act(), e.g. nova.act("click the search button").
   NEVER use pixel coordinates, CSS selectors, or XPaths inside act() calls.
2. Parameterize any value that varies between runs (URLs, search queries, usernames).
   Read them from the `payload` dict with sensible defaults: payload.get("key", "default").
3. Credentials must be typed into form fields using nova.page.keyboard.type(), never hardcoded.
   Read credential values from payload (they are injected at runtime from Secrets Manager).
4. Import only: nova_act. No other imports allowed.
5. Add a module-level docstring summarizing what the workflow does.
6. Wrap the workflow in a function named `main(payload=None)` that:
   - Accepts an optional payload dict
   - Creates a Workflow context manager internally
   - Creates NovaAct sessions inside the Workflow context
7. Return a dict summarizing what was done.

TEMPLATE:
```python
\"\"\"<Workflow description>\"\"\"
from nova_act import NovaAct, Workflow

def main(payload=None):
    payload = payload or {}
    url = payload.get("start_url", "<default_url>")

    with Workflow("<workflow_name>") as wf:
        with NovaAct(starting_page=url) as nova:
            # Steps here using nova.act("semantic instruction")
            ...
    return {"status": "done"}
```

Output ONLY the Python code block, no explanation."""


def synthesize(events: list[RecordedEvent]) -> str:
    """Call Nova 2 Lite to synthesize workflow code from recorded events."""
    event_descriptions = _events_to_text(events)

    body = json.dumps({
        "schemaVersion": "messages-v1",
        "messages": [
            {
                "role": "user",
                "content": [{"text": f"Recorded browser events:\n\n{event_descriptions}\n\nProduce the Python workflow function."}],
            }
        ],
        "system": [{"text": SYSTEM_PROMPT}],
        "inferenceConfig": {
            "maxTokens": 4096,
            "temperature": 0.2,
        },
    })

    response = _bedrock.invoke_model(
        modelId=settings.nova_model_id,
        contentType="application/json",
        accept="application/json",
        body=body,
    )

    result = json.loads(response["body"].read())
    # Extract text from the response content blocks
    for block in result.get("output", {}).get("message", {}).get("content", []):
        if "text" in block:
            return _extract_code(block["text"])
    return ""


def extract_parameters(code: str) -> list[str]:
    """Parse the synthesized code and extract payload parameter keys."""
    # Look for payload.get("key", ...) patterns
    matches = re.findall(r'payload\.get\(\s*["\'](\w+)["\']', code)
    # Deduplicate while preserving order
    seen: set[str] = set()
    params: list[str] = []
    for m in matches:
        if m not in seen:
            seen.add(m)
            params.append(m)
    return params


def _events_to_text(events: list[RecordedEvent]) -> str:
    lines = []
    for i, e in enumerate(events, 1):
        parts = [f"Step {i}: {e.type} on '{e.selector}' at {e.url}"]
        if e.value:
            parts.append(f"  value: {e.value}")
        if e.semantic_role:
            parts.append(f"  role: {e.semantic_role}")
        lines.append("\n".join(parts))
    return "\n\n".join(lines)


def _extract_code(text: str) -> str:
    """Extract Python code from markdown fences or raw text."""
    match = re.search(r"```python\s*\n(.*?)```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    match = re.search(r"```\s*\n(.*?)```", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()
