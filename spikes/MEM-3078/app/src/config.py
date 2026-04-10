from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "context-frame-benchmark"
    app_env: str = "local"

    redis_url: str = "redis://redis:6379/0"
    redis_ttl_seconds: int = 300

    neo4j_uri: str = "bolt://neo4j:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"

    milvus_host: str = "milvus"
    milvus_port: int = 19530
    milvus_collection: str = "rag_documents"
    milvus_top_k: int = 4
    milvus_embedding_dim: int = 128

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
