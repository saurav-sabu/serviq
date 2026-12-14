from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database (PostgreSQL / Neon)
    DATABASE_URL: str

    # Vector Store (Pinecone)
    PINECONE_API_KEY: str
    PINECONE_INDEX_NAME: str = "serviq-knowledge"
    PINECONE_CLOUD: str = "aws"
    PINECONE_REGION: str = "us-east-1"

    # AWS & Amazon Bedrock
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_REGION: str = "us-east-1"
    BEDROCK_CHAT_MODEL: str = "amazon.nova-lite-v1:0"
    BEDROCK_EMBED_MODEL: str = "amazon.titan-embed-text-v2:0"

    # LangSmith
    LANGSMITH_API_KEY: str | None = None
    LANGSMITH_TRACING: bool = False
    LANGSMITH_AGENT_ENVIRONMENT: str = "local"

    # NeMo Guardrails
    NEMOGUARDRAILS_LLM_FRAMEWORK: str = "langchain"
    ENABLE_NEMO: bool = True


settings = Settings()
