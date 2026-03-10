"""Passive discovery: detect repetitive browsing patterns and suggest workflows."""

from __future__ import annotations

import json
from collections import Counter
from typing import Optional

import boto3

from backend.config import settings

_bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)


class PatternSuggestion:
    def __init__(self, domain: str, path_pattern: str, frequency: int, confidence: float, description: str):
        self.domain = domain
        self.path_pattern = path_pattern
        self.frequency = frequency
        self.confidence = confidence
        self.description = description

    def to_dict(self) -> dict:
        return {
            "domain": self.domain,
            "path_pattern": self.path_pattern,
            "frequency": self.frequency,
            "confidence": self.confidence,
            "description": self.description,
        }


class PassiveRecord:
    """Minimal anonymized browsing record: domain + path + time + action_count."""

    def __init__(self, domain: str, path: str, timestamp: str, action_count: int):
        self.domain = domain
        self.path = path
        self.timestamp = timestamp
        self.action_count = action_count


def detect_patterns(records: list[PassiveRecord], min_frequency: int = 3) -> list[PatternSuggestion]:
    """Detect repetitive patterns from anonymized records."""
    # Group by domain+path
    counter: Counter = Counter()
    for r in records:
        key = (r.domain, r.path)
        counter[key] += 1

    candidates = [(domain, path, count) for (domain, path), count in counter.items() if count >= min_frequency]

    if not candidates:
        return []

    # Use Nova 2 Lite to describe what the pattern likely does
    return _analyze_candidates(candidates)


def _analyze_candidates(candidates: list[tuple[str, str, int]]) -> list[PatternSuggestion]:
    """Ask Nova 2 Lite to interpret browsing patterns."""
    descriptions = "\n".join(
        f"- {domain}{path} (visited {count} times)"
        for domain, path, count in candidates
    )

    response = _bedrock.converse(
        modelId=settings.nova_model_id,
        messages=[{
            "role": "user",
            "content": [{"text": (
                f"These URLs are visited repeatedly by a user:\n{descriptions}\n\n"
                "For each URL pattern, respond with a JSON array. Each element: "
                '{"domain": "...", "path": "...", "confidence": 0.0-1.0, "description": "what the user likely does there"}. '
                "Output ONLY the JSON array."
            )}],
        }],
        system=[{"text": "You analyze browsing patterns to suggest automatable workflows. Be concise."}],
        inferenceConfig={"maxTokens": 2048, "temperature": 0.3},
    )

    raw = response["output"]["message"]["content"][0]["text"]
    return _parse_suggestions(raw, candidates)


def _parse_suggestions(raw: str, candidates: list[tuple[str, str, int]]) -> list[PatternSuggestion]:
    """Parse Nova's JSON response into PatternSuggestion objects."""
    try:
        # Strip markdown fences if present
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        items = json.loads(text)
    except (json.JSONDecodeError, IndexError):
        return []

    freq_map = {(d, p): c for d, p, c in candidates}
    suggestions = []
    for item in items:
        domain = item.get("domain", "")
        path = item.get("path", "")
        suggestions.append(PatternSuggestion(
            domain=domain,
            path_pattern=path,
            frequency=freq_map.get((domain, path), 0),
            confidence=float(item.get("confidence", 0.5)),
            description=item.get("description", ""),
        ))
    return suggestions
