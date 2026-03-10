"""Marketplace routes: search, publish, fork, subscribe."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.models.workflow import WorkflowDefinition
from backend.routers.auth import get_user_id
from backend.services import embedder, scanner
from backend.storage import dynamo, opensearch

router = APIRouter(prefix="/marketplace", tags=["marketplace"])


class PublishRequest(BaseModel):
    workflow_id: str
    description: str = ""


class SearchQuery(BaseModel):
    query: str
    k: int = 10


class SearchResult(BaseModel):
    workflow_id: str
    name: str
    description: str
    score: float = 0.0


@router.post("/publish")
async def publish_workflow(body: PublishRequest, user_id: str = Depends(get_user_id)):
    wf = dynamo.get_workflow(body.workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if wf.owner_id != user_id:
        raise HTTPException(status_code=403, detail="Not the owner")

    # Security scan
    result = scanner.scan_code(wf.code)
    if not result.safe:
        raise HTTPException(status_code=400, detail=f"Code failed security scan: {result.violations}")

    # Mark public
    wf.is_public = True
    dynamo.put_workflow(wf)

    # Index for search
    embedding = embedder.embed_workflow(wf.name, wf.code, wf.target_domains)
    opensearch.index_workflow(wf.workflow_id, wf.name, body.description, embedding)

    return {"published": True}


@router.post("/search", response_model=list[SearchResult])
async def search_marketplace(body: SearchQuery, user_id: str = Depends(get_user_id)):
    embedding = embedder.embed_text(body.query)
    results = opensearch.search_similar(embedding, k=body.k)
    return [
        SearchResult(
            workflow_id=r["workflow_id"],
            name=r.get("name", ""),
            description=r.get("description", ""),
        )
        for r in results
    ]


@router.post("/{workflow_id}/fork")
async def fork_workflow(workflow_id: str, user_id: str = Depends(get_user_id)):
    wf = dynamo.get_workflow(workflow_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    if not wf.is_public:
        raise HTTPException(status_code=403, detail="Workflow is not public")

    forked = WorkflowDefinition(
        workflow_id=str(uuid.uuid4()),
        name=f"{wf.name} (fork)",
        code=wf.code,
        parameters=wf.parameters,
        target_domains=wf.target_domains,
        version=1,
        owner_id=user_id,
        created_at=datetime.utcnow(),
    )
    dynamo.put_workflow(forked)
    return {"forked_workflow_id": forked.workflow_id}


@router.post("/{workflow_id}/subscribe")
async def subscribe_workflow(workflow_id: str, user_id: str = Depends(get_user_id)):
    # Placeholder: in production, store subscription in DynamoDB
    return {"subscribed": True, "workflow_id": workflow_id}
