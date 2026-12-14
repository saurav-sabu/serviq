from functools import lru_cache
from langchain_aws import ChatBedrock
from src.config import settings
from src.services.aws_client import bedrock_runtime_client


@lru_cache
def chat_model():
    """Create and cache the Bedrock chat model."""
    return ChatBedrock(
        model_id=settings.BEDROCK_CHAT_MODEL,
        client=bedrock_runtime_client(),
        temperature=0,
    )


def respond(system: str, question: str) -> str:
    """Send a system + user prompt to the chat model and return the text reply."""
    response = chat_model().invoke([("system", system), ("human", question)])
    return response.text
