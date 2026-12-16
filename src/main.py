"""FastAPI backend for Serviq: multi-agent support workflow, Postgres state, and Pinecone memory."""

from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from langsmith import traceable
from pydantic import BaseModel, Field

from src.agents.workflow import build
from src.config import settings
from src.db import (
    event,
    events as list_events,
    facts,
    history,
    init,
    message,
    orders as list_orders,
    policies,
    refund_requests as list_refund_requests,
    save_fact,
)
from src.services.facts import extract_facts
from src.services.guardrails import validate
from src.services.memory import MEMORY_NAMESPACE, seed_policies, upsert_fact

logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parent
workflow = None


def _configure_langsmith() -> None:
    """Export LangSmith settings to os.environ when configured in .env."""
    if settings.LANGSMITH_API_KEY:
        os.environ.setdefault("LANGSMITH_API_KEY", settings.LANGSMITH_API_KEY)
    if settings.LANGSMITH_TRACING:
        os.environ.setdefault("LANGSMITH_TRACING", "true")
        os.environ.setdefault("LANGSMITH_PROJECT", f"serviq-{settings.LANGSMITH_AGENT_ENVIRONMENT}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize Postgres, LangGraph checkpointer, and Pinecone policy index."""
    global workflow
    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is required")

    _configure_langsmith()
    init()

    with PostgresSaver.from_conn_string(settings.DATABASE_URL) as checkpointer:
        checkpointer.setup()
        workflow = build(checkpointer)

        # Seed company policies into Pinecone on startup so RAG fails fast if misconfigured
        seeded = seed_policies(policies())
        event("system", "knowledge_seeded", seeded)
        yield


app = FastAPI(title="Serviq – Enterprise Multi-Agent Support", lifespan=lifespan)

if (BASE_DIR / "static").is_dir():
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

templates = Jinja2Templates(directory=BASE_DIR / "templates") if (BASE_DIR / "templates").is_dir() else None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None


class ApprovalRequest(BaseModel):
    thread_id: str
    approved: bool


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def _read_result(thread_id: str) -> dict:
    """Return the current workflow status, approval prompt, or final answer."""
    state = workflow.get_state(_config(thread_id))
    if state.interrupts:
        return {
            "thread_id": thread_id,
            "status": "approval_required",
            "approval": state.interrupts[0].value,
        }

    answer = state.values.get("answer", "No response available.")
    message(thread_id, "assistant", answer)
    return {"thread_id": thread_id, "status": "completed", "answer": answer}


@app.get("/")
def home(request: Request):
    if templates and (BASE_DIR / "templates" / "index.html").is_file():
        return templates.TemplateResponse(request, "index.html", {})
    return {"service": "Serviq", "status": "ok"}


@app.post("/api/chat")
@traceable
def chat(req: ChatRequest):
    thread_id = req.thread_id or str(uuid.uuid4())

    if req.thread_id and workflow.get_state(_config(thread_id)).interrupts:
        raise HTTPException(409, "Resolve pending human approval before sending another message.")

    try:
        validate(req.question)
    except ValueError as exc:
        event(thread_id, "guardrail_blocked", {"reason": str(exc)})
        return {"thread_id": thread_id, "status": "completed", "answer": "I cannot help with that request."}

    try:
        for key, value in extract_facts(req.question).items():
            upsert_fact(thread_id, key, value)
            save_fact(thread_id, key, value)

        message(thread_id, "user", req.question)
        workflow.invoke({"question": req.question, "thread_id": thread_id}, config=_config(thread_id))
        return _read_result(thread_id)
    except Exception as exc:
        logger.exception("Chat workflow failed")
        event(thread_id, "error", {"error_type": type(exc).__name__, "message": str(exc)[:300]})
        raise HTTPException(500, "Workflow failed; inspect server logs and /api/events/{thread_id}.")


@app.post("/api/approve")
@traceable
def approve(req: ApprovalRequest):
    if not workflow.get_state(_config(req.thread_id)).interrupts:
        raise HTTPException(409, "No pending approval for this case.")

    try:
        workflow.invoke(Command(resume={"approved": req.approved}), config=_config(req.thread_id))
    except Exception:
        logger.exception("Approval workflow failed")
        raise HTTPException(500, "Approval failed; inspect server logs.")

    return _read_result(req.thread_id)


@app.get("/api/events/{thread_id}")
def get_events(thread_id: str):
    return list_events(thread_id)


@app.get("/api/health")
def health():
    return {
        "ok": workflow is not None,
        "index": settings.PINECONE_INDEX_NAME,
        "semantic_memory_namespace": MEMORY_NAMESPACE,
    }


@app.get("/api/knowledge")
def knowledge():
    return {
        "documents": [{"id": d["id"], "title": d["title"]} for d in policies()],
        "source": "pinecone",
    }


@app.get("/api/orders")
def get_orders():
    # Local demo endpoint: protect with authentication before public deployment.
    return {"orders": list_orders()}


@app.get("/api/history/{thread_id}")
def conversation_history(thread_id: str):
    return history(thread_id)


@app.get("/api/memory/{thread_id}")
def memory_info(thread_id: str):
    # Local demo endpoint: protect with authentication before public deployment.
    return {
        "thread_id": thread_id,
        "facts": facts(thread_id),
        "namespace": MEMORY_NAMESPACE,
        "index": settings.PINECONE_INDEX_NAME,
    }


@app.get("/api/refund-requests/{thread_id}")
def get_refund_requests(thread_id: str):
    # Local demo endpoint: protect with authentication before public deployment.
    return list_refund_requests(thread_id)
