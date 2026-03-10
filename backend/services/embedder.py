"""Nova Multimodal Embeddings for workflow similarity and marketplace search."""

from __future__ import annotations

import json

import boto3

from backend.config import settings

_bedrock = boto3.client("bedrock-runtime", region_name=settings.aws_region)


def embed_text(text: str) -> list[float]:
    """Generate an embedding vector for a text string."""
    response = _bedrock.invoke_model(
        modelId=settings.nova_embed_model_id,
        contentType="application/json",
        accept="application/json",
        body=json.dumps({
            "taskType": "SINGLE_EMBEDDING",
            "singleEmbeddingParams": {
                "inputText": text,
            },
            "embeddingConfig": {
                "outputEmbeddingLength": 1024,
            },
        }),
    )
    body = json.loads(response["body"].read())
    return body["embedding"]


def embed_workflow(name: str, code: str, target_domains: list[str]) -> list[float]:
    """Create an embedding for a workflow by combining its metadata."""
    text = f"Workflow: {name}\nDomains: {', '.join(target_domains)}\n\n{code[:2000]}"
    return embed_text(text)


def similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Cosine similarity between two vectors."""
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = sum(a * a for a in vec_a) ** 0.5
    norm_b = sum(b * b for b in vec_b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
