"""Pinecone policy retrieval and thread-isolated semantic memory."""

from functools import lru_cache
import hashlib
import json
import time

from pinecone import Pinecone, ServerlessSpec

from src.config import settings
from src.services.aws_client import bedrock_runtime_client

DIM = 1024
POLICY_NAMESPACE = "company-policy"
MEMORY_NAMESPACE = "customer-memory"


@lru_cache(maxsize=1)
def client() -> Pinecone:
    """Create and cache the Pinecone client."""
    if not settings.PINECONE_API_KEY:
        raise RuntimeError("PINECONE_API_KEY is required")
    return Pinecone(api_key=settings.PINECONE_API_KEY)


def ensure_index():
    """Create the Pinecone index if missing, wait until ready, and return it."""
    pc = client()
    index_name = settings.PINECONE_INDEX_NAME

    if not pc.has_index(index_name):
        pc.create_index(
            name=index_name,
            dimension=DIM,
            metric="cosine",
            spec=ServerlessSpec(
                cloud=settings.PINECONE_CLOUD,
                region=settings.PINECONE_REGION,
            ),
        )

    # Wait up to 120 seconds for the index to become ready
    for _ in range(60):
        info = pc.describe_index(index_name)
        if info.dimension != DIM:
            raise RuntimeError(f"Pinecone index has dimension {info.dimension}; expected {DIM}")
        if info.status.get("ready"):
            return pc.Index(index_name)
        time.sleep(2)

    raise RuntimeError("Pinecone index not ready within 120 seconds")


@lru_cache(maxsize=1)
def index():
    """Return a cached handle to the ready Pinecone index."""
    return ensure_index()


def embedding(text: str) -> list[float]:
    """Generate a 1024-dimension text embedding using Amazon Bedrock."""
    payload = json.dumps({"inputText": text, "dimensions": DIM, "normalize": True})
    response = bedrock_runtime_client().invoke_model(
        modelId=settings.BEDROCK_EMBED_MODEL,
        body=payload,
        contentType="application/json",
        accept="application/json",
    )
    result = json.loads(response["body"].read())
    vector = result["embedding"]

    if len(vector) != DIM:
        raise RuntimeError("Embedding dimension mismatch")
    return vector


def _search(namespace: str, question: str, top_k: int, filter_by: dict | None = None) -> list[str]:
    """Query a Pinecone namespace and return matching text strings."""
    result = index().query(
        vector=embedding(question),
        top_k=top_k,
        include_metadata=True,
        namespace=namespace,
        filter=filter_by,
    )
    texts = []
    for match in result.matches:
        if match.metadata and match.metadata.get("text"):
            texts.append(match.metadata["text"])
    return texts


def seed_policies(docs: list[dict]) -> dict:
    """Embed and upload company policy documents into Pinecone."""
    idx = index()
    for doc in docs:
        content = f"{doc['title']}\n{doc['body']}"
        idx.upsert(
            vectors=[
                {
                    "id": str(doc["id"]),
                    "values": embedding(content),
                    "metadata": {"text": content, "title": doc["title"]},
                }
            ],
            namespace=POLICY_NAMESPACE,
        )
    return {"indexed": len(docs), "namespace": POLICY_NAMESPACE}


def search_policies(question: str, top_k: int = 4) -> list[str]:
    """Return the most relevant company policy snippets for a question."""
    return _search(POLICY_NAMESPACE, question, top_k)


def upsert_fact(thread_id: str, key: str, value: str) -> None:
    """Save or overwrite a customer memory fact scoped to a single thread."""
    text = f"{key}: {value}"
    # Same (thread_id, key) always maps to the same ID so updates overwrite old values
    vector_id = hashlib.sha256(f"{thread_id}:{key}".encode()).hexdigest()
    index().upsert(
        vectors=[
            {
                "id": vector_id,
                "values": embedding(text),
                "metadata": {"text": text, "thread_id": thread_id, "key": key},
            }
        ],
        namespace=MEMORY_NAMESPACE,
    )


def search_memories(thread_id: str, question: str, top_k: int = 5) -> list[str]:
    """Return relevant saved facts for a specific thread."""
    return _search(MEMORY_NAMESPACE, question, top_k, filter_by={"thread_id": {"$eq": thread_id}})
