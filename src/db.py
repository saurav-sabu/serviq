"""PostgreSQL database models and helper functions using SQLAlchemy."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    create_engine,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from src.config import settings

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

if not settings.DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")


# Engine manages the connection pool; SessionLocal creates per-operation sessions
engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


# --- Database Tables ---


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    customer: Mapped[str | None] = mapped_column(String)
    status: Mapped[str | None] = mapped_column(String)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    delivered: Mapped[bool] = mapped_column(Boolean, default=False)
    days_since_delivery: Mapped[int] = mapped_column(Integer, default=0)
    category: Mapped[str | None] = mapped_column(String)
    refunded: Mapped[bool] = mapped_column(Boolean, default=False)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    thread_id: Mapped[str | None] = mapped_column(String, index=True)
    kind: Mapped[str | None] = mapped_column(String)
    detail: Mapped[dict | list | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    thread_id: Mapped[str | None] = mapped_column(String, index=True)
    role: Mapped[str | None] = mapped_column(String)
    content: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RefundRequest(Base):
    __tablename__ = "refund_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    thread_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    order_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MemoryFact(Base):
    __tablename__ = "memory_facts"

    thread_id: Mapped[str] = mapped_column(String, primary_key=True)
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str | None] = mapped_column(String)
    body: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# --- Session Helper ---


@contextmanager
def get_session():
    """Open a database session, commit on success, or roll back on error."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# --- Setup & Seeding ---


def init() -> None:
    """Create tables if needed and insert initial orders and policies once."""
    Base.metadata.create_all(bind=engine)

    orders = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))
    policies_list = json.loads((DATA_DIR / "policies.json").read_text(encoding="utf-8"))

    with get_session() as s:
        for order in orders:
            # Skip if this order already exists
            if not s.get(Order, order["id"]):
                s.add(Order(**order))

        for doc in policies_list:
            if not s.get(KnowledgeDocument, doc["id"]):
                s.add(KnowledgeDocument(id=doc["id"], title=doc["title"], body=doc["text"]))


# --- Logging & Chat History ---


def event(thread: str, kind: str, detail: object) -> None:
    detail_json = json.loads(json.dumps(detail, default=str))
    with get_session() as s:
        s.add(Event(thread_id=thread, kind=kind, detail=detail_json))


def events(thread_id: str) -> list[dict]:
    with get_session() as s:
        rows = s.scalars(
            select(Event).where(Event.thread_id == thread_id).order_by(Event.created_at)
        ).all()
        return [
            {
                "kind": r.kind,
                "detail": r.detail,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]


def message(thread: str, role: str, content: str) -> None:
    with get_session() as s:
        s.add(Message(thread_id=thread, role=role, content=content))


def history(thread: str, limit: int = 12) -> list[dict]:
    with get_session() as s:
        rows = s.scalars(
            select(Message)
            .where(Message.thread_id == thread)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        ).all()
        return [{"role": m.role, "content": m.content} for m in reversed(rows)]


# --- Policies & Orders ---


def policies() -> list[dict]:
    with get_session() as s:
        docs = s.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.id)).all()
        return [{"id": d.id, "title": d.title, "body": d.body} for d in docs]


def orders() -> list[dict]:
    with get_session() as s:
        rows = s.scalars(select(Order).order_by(Order.id)).all()
        return [
            {
                "id": o.id,
                "status": o.status,
                "amount": float(o.amount) if o.amount is not None else None,
                "refunded": o.refunded,
            }
            for o in rows
        ]


def get_order(order_id: str) -> dict | None:
    with get_session() as s:
        order = s.get(Order, order_id)
        if not order:
            return None
        return {
            "id": order.id,
            "customer": order.customer,
            "status": order.status,
            "amount": float(order.amount) if order.amount is not None else None,
            "delivered": order.delivered,
            "days_since_delivery": order.days_since_delivery,
            "category": order.category,
            "refunded": order.refunded,
        }


def refund(order_id: str) -> bool:
    with get_session() as s:
        order = s.get(Order, order_id)
        if not order or order.refunded:
            return False
        order.refunded = True
        order.status = "Refund approved"
        return True


# --- Memory Facts ---


def save_fact(thread_id: str, key: str, value: str) -> None:
    with get_session() as s:
        fact = s.get(MemoryFact, (thread_id, key))
        if fact:
            fact.value = value
        else:
            s.add(MemoryFact(thread_id=thread_id, key=key, value=value))


def facts(thread_id: str) -> dict[str, str]:
    with get_session() as s:
        rows = s.scalars(select(MemoryFact).where(MemoryFact.thread_id == thread_id)).all()
        return {r.key: r.value for r in rows}


# --- Refund Approval Workflow ---


def refund_requests(thread_id: str) -> list[dict]:
    with get_session() as s:
        rows = s.scalars(
            select(RefundRequest)
            .where(RefundRequest.thread_id == thread_id)
            .order_by(RefundRequest.created_at.desc())
        ).all()
        return [
            {
                "id": str(r.id),
                "order_id": r.order_id,
                "decision": r.decision,
                "amount": float(r.amount),
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            }
            for r in rows
        ]


def record_refund_request(thread_id: str, order_id: str, amount: float | Decimal) -> str:
    with get_session() as s:
        existing = s.scalar(
            select(RefundRequest).where(
                RefundRequest.thread_id == thread_id,
                RefundRequest.order_id == order_id,
                RefundRequest.decision == "pending",
            )
        )
        if existing:
            return str(existing.id)

        req = RefundRequest(
            id=uuid.uuid4(),
            thread_id=thread_id,
            order_id=order_id,
            decision="pending",
            amount=Decimal(str(amount)),
        )
        s.add(req)
        return str(req.id)


def decide_refund_request(request_id: str | uuid.UUID, approved: bool) -> str:
    """Lock the request and order in one transaction to prevent duplicate approvals."""
    try:
        req_uuid = request_id if isinstance(request_id, uuid.UUID) else uuid.UUID(str(request_id))
    except ValueError as exc:
        raise ValueError("Unknown refund request") from exc

    with get_session() as s:
        # with_for_update() locks these rows until the transaction commits
        req = s.scalar(select(RefundRequest).where(RefundRequest.id == req_uuid).with_for_update())
        if not req:
            raise ValueError("Unknown refund request")
        if req.decision != "pending":
            return req.decision

        order = s.scalar(select(Order).where(Order.id == req.order_id).with_for_update())
        if not order:
            raise ValueError("Order not found")

        if approved and order.refunded:
            outcome = "already_refunded"
        elif approved and order.delivered:
            outcome = "needs_return_review"
        elif approved:
            order.refunded = True
            order.status = "Refund approved"
            outcome = "approved"
        else:
            outcome = "rejected"

        req.decision = outcome
        req.decided_at = datetime.now(timezone.utc)
        return outcome
