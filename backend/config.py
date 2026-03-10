"""Application configuration via environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    aws_region: str = "us-east-1"
    s3_bucket: str = "understudy-artifacts"
    dynamo_workflows_table: str = "understudy-workflows"
    dynamo_runs_table: str = "understudy-runs"
    dynamo_concurrency_table: str = "understudy-concurrency"
    opensearch_endpoint: str = ""
    opensearch_index: str = "understudy-workflows"
    cognito_user_pool_id: str = ""
    cognito_region: str = "us-east-1"
    nova_model_id: str = "amazon.nova-2-lite-v1:0"
    nova_embed_model_id: str = "amazon.nova-2-multimodal-embeddings-v1:0"
    nova_act_api_key: str = ""
    max_concurrent_per_user: int = 10
    max_heal_rewrites: int = 2
    nova_act_timeout: int = 300
    dev_mode: bool = True  # 开发模式：跳过 Cognito 认证

    model_config = {"env_prefix": "UNDERSTUDY_", "env_file": ".env"}


settings = Settings()
