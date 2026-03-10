"""Passive discovery routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.routers.auth import get_user_id
from backend.services.discovery import PassiveRecord, detect_patterns

router = APIRouter(prefix="/passive", tags=["passive"])


class PassiveRecordInput(BaseModel):
    domain: str
    path: str
    timestamp: str
    action_count: int


class AnalyzeRequest(BaseModel):
    records: list[PassiveRecordInput]


class SuggestionOutput(BaseModel):
    domain: str
    path_pattern: str
    frequency: int
    confidence: float
    description: str


@router.post("/analyze", response_model=list[SuggestionOutput])
async def analyze_passive(body: AnalyzeRequest, user_id: str = Depends(get_user_id)):
    records = [
        PassiveRecord(
            domain=r.domain,
            path=r.path,
            timestamp=r.timestamp,
            action_count=r.action_count,
        )
        for r in body.records
    ]
    suggestions = detect_patterns(records)
    return [
        SuggestionOutput(
            domain=s.domain,
            path_pattern=s.path_pattern,
            frequency=s.frequency,
            confidence=s.confidence,
            description=s.description,
        )
        for s in suggestions
    ]
