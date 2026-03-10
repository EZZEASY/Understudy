"""Recording session routes: start, collect events, synthesize."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.models.event import RecordedEvent, SessionEvents
from backend.models.workflow import WorkflowDefinition
from backend.routers.auth import get_user_id
from backend.services import synthesizer
from backend.storage import dynamo, s3

router = APIRouter(prefix="/sessions", tags=["sessions"])

# In-memory session store (for hackathon; production would use DynamoDB/Redis)
_sessions: dict[str, list[RecordedEvent]] = {}


class StartSessionResponse(BaseModel):
    session_id: str


class SynthesizeResponse(BaseModel):
    workflow_id: str
    name: str
    code: str
    parameters: list[str]


@router.post("/start", response_model=StartSessionResponse)
async def start_session(user_id: str = Depends(get_user_id)):
    session_id = str(uuid.uuid4())
    _sessions[session_id] = []
    return StartSessionResponse(session_id=session_id)


@router.post("/{session_id}/events")
async def add_events(session_id: str, payload: SessionEvents, user_id: str = Depends(get_user_id)):
    if session_id not in _sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    _sessions[session_id].extend(payload.events)

    # Persist to S3
    s3.upload_json(
        f"sessions/{session_id}/{datetime.utcnow().isoformat()}.json",
        [e.model_dump(mode="json") for e in payload.events],
    )
    return {"received": len(payload.events), "total": len(_sessions[session_id])}


@router.post("/{session_id}/synthesize", response_model=SynthesizeResponse)
async def synthesize_session(session_id: str, user_id: str = Depends(get_user_id)):
    events = _sessions.get(session_id)
    if not events:
        raise HTTPException(status_code=404, detail="Session not found or empty")

    code = synthesizer.synthesize(events)
    parameters = synthesizer.extract_parameters(code)

    workflow = WorkflowDefinition(
        workflow_id=str(uuid.uuid4()),
        name=f"Workflow from session {session_id[:8]}",
        code=code,
        parameters=parameters,
        target_domains=list({_extract_domain(e.url) for e in events}),
        owner_id=user_id,
    )
    dynamo.put_workflow(workflow)

    # Cleanup session
    del _sessions[session_id]

    return SynthesizeResponse(
        workflow_id=workflow.workflow_id,
        name=workflow.name,
        code=workflow.code,
        parameters=workflow.parameters,
    )


def _extract_domain(url: str) -> str:
    from urllib.parse import urlparse
    parsed = urlparse(url)
    return parsed.netloc or url
