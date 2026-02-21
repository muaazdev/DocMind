from pydantic import field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # PostgreSQL
    postgres_url: str = "postgresql+asyncpg://docmind:docmind@postgres:5432/docmind"

    # Redis
    redis_url: str = "redis://redis:6379/0"

    # ChromaDB
    chroma_host: str = "chromadb"
    chroma_port: int = 8000

    # Vector store toggle: "chroma" or "pinecone"
    vector_store: str = "chroma"

    # OpenAI
    openai_api_key: str = ""

    # Cohere
    cohere_api_key: str = ""

    # Pinecone (optional)
    pinecone_api_key: str = ""
    pinecone_env: str = ""

    # Application
    secret_key: str = "change-me-to-a-random-string"
    backend_cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    # Conversation memory
    conv_memory_ttl_hours: int = 24

    @field_validator("vector_store")
    @classmethod
    def validate_vector_store(cls, v: str) -> str:
        if v not in ("chroma", "pinecone"):
            msg = "VECTOR_STORE must be 'chroma' or 'pinecone'"
            raise ValueError(msg)
        return v

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
