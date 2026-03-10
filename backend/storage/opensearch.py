"""OpenSearch Serverless kNN vector search for marketplace."""

from __future__ import annotations

from typing import Any

import boto3

from backend.config import settings


def _get_client():
    from opensearchpy import OpenSearch, RequestsHttpConnection
    from requests_aws4auth import AWS4Auth

    credentials = boto3.Session().get_credentials()
    auth = AWS4Auth(
        credentials.access_key,
        credentials.secret_key,
        settings.aws_region,
        "aoss",
        session_token=credentials.token,
    )
    return OpenSearch(
        hosts=[{"host": settings.opensearch_endpoint, "port": 443}],
        http_auth=auth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection,
    )


def ensure_index() -> None:
    """Create the kNN index if it doesn't exist."""
    client = _get_client()
    if client.indices.exists(settings.opensearch_index):
        return
    client.indices.create(
        settings.opensearch_index,
        body={
            "settings": {"index": {"knn": True}},
            "mappings": {
                "properties": {
                    "workflow_id": {"type": "keyword"},
                    "name": {"type": "text"},
                    "description": {"type": "text"},
                    "embedding": {
                        "type": "knn_vector",
                        "dimension": 1024,
                        "method": {
                            "name": "hnsw",
                            "space_type": "cosinesimil",
                            "engine": "nmslib",
                        },
                    },
                }
            },
        },
    )


def index_workflow(workflow_id: str, name: str, description: str, embedding: list[float]) -> None:
    client = _get_client()
    client.index(
        index=settings.opensearch_index,
        id=workflow_id,
        body={
            "workflow_id": workflow_id,
            "name": name,
            "description": description,
            "embedding": embedding,
        },
    )


def search_similar(embedding: list[float], k: int = 10) -> list[dict[str, Any]]:
    client = _get_client()
    resp = client.search(
        index=settings.opensearch_index,
        body={
            "size": k,
            "query": {
                "knn": {
                    "embedding": {"vector": embedding, "k": k}
                }
            },
        },
    )
    return [hit["_source"] for hit in resp["hits"]["hits"]]
