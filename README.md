# Serviq

**Serviq** is an AI-powered enterprise customer support platform built with multi-agent LangGraph orchestration, Pinecone RAG, PostgreSQL transactional state, conversational memory, NeMo Guardrails, LangSmith observability, and human-in-the-loop (HITL) refund approvals.

*Intelligent service, powered by AI.*

---

## Features

- **Multi-Agent Support Workflow (`src/agents/workflow.py`):** Stateful LangGraph pipeline with `supervisor`, `order_agent`, `policy_agent`, `approval_agent`, and `answer_agent`, backed by `PostgresSaver` checkpoints.
- **Human-in-the-Loop Refund Approvals (`approval_agent` & `src/db.py`):** Pauses refund execution with LangGraph `interrupt()` and locks `refund_requests` and `orders` rows with `SELECT ... FOR UPDATE` (`with_for_update()`) to prevent duplicate approvals.
- **Policy RAG (`src/services/memory.py`):** Indexes `data/policies.json` into Pinecone (`company-policy` namespace) using Amazon Bedrock Titan Text Embeddings V2 (`1024` dimensions).
- **Thread-Isolated Memory (`src/services/facts.py` & `memory.py`):** Extracts user-declared facts (name, preferences, order ID) into both PostgreSQL (`memory_facts`) and Pinecone (`customer-memory` namespace, filtered by `thread_id`).
- **Input Guardrails (`src/services/guardrails.py` & `rails/`):** Enforces message length limits, deterministic regex security patterns, and NeMo Guardrails (`self_check_input`) before reaching the agent graph.
- **Interactive Web UI (`src/templates/index.html`, `src/static/`):** Chat interface with inline human approval cards and a live inspector for Orders, Memory/Facts, Refund Requests, Agent Trace Events, and Policies.
- **Observability & CI/CD:** End-to-end LangSmith `@traceable` tracing, containerized via `Dockerfile`, and deployed via GitHub Actions (`.github/workflows/ci-cd.yaml`) to GHCR and EC2.

---

## Architecture

```mermaid
flowchart LR
    U["User / Web UI"] --> API["FastAPI (src/main.py)"]
    API --> GR["Guardrails (Regex + NeMo)"]
    GR --> SUP["Supervisor (Intent + Memory)"]
    SUP -->|refund / status| ORD["Order Agent (PostgreSQL)"]
    SUP -->|policy| POL["Policy Agent (Pinecone RAG)"]
    SUP -->|memory / general| ANS["Answer Agent (Bedrock Nova Lite)"]
    ORD -->|refund| POL
    ORD -->|status| ANS
    POL -->|refund + valid order| HITL["Approval Agent (HITL Interrupt)"]
    POL -->|policy / missing order| ANS
    HITL --> ANS
    ANS --> U
```

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| API & UI | FastAPI, Jinja2, Vanilla HTML/CSS/JS |
| Agent Orchestration | LangGraph, `langgraph-checkpoint-postgres` |
| LLM & Embeddings | AWS Bedrock (`amazon.nova-lite-v1:0`, `amazon.titan-embed-text-v2:0`), `langchain-aws` |
| Database | PostgreSQL (Neon), SQLAlchemy 2.x, `psycopg[binary]` |
| Vector Store | Pinecone (`serviq-knowledge`) |
| Guardrails | NVIDIA NeMo Guardrails + regex input filters |
| Observability | LangSmith (`@traceable`) |
| Container & CI/CD | Docker, GitHub Actions, GitHub Container Registry (`ghcr.io`), AWS EC2 |

---

## Project Structure

```text
serviq/
├── .github/workflows/ci-cd.yaml   # CI/CD: lint/validate, GHCR push, EC2 deploy
├── data/
│   ├── orders.json                # Seed synthetic order records
│   └── policies.json              # Seed support policy documents
├── rails/
│   ├── config.yml                 # NeMo Guardrails model & self_check_input prompt
│   └── rails.co                   # Colang input check flow & refusal message
├── src/
│   ├── agents/
│   │   └── workflow.py            # LangGraph state, routing, HITL & agent nodes
│   ├── services/
│   │   ├── aws_client.py          # Boto3 Bedrock Runtime client
│   │   ├── facts.py               # Explicit fact extraction & memory question detection
│   │   ├── guardrails.py          # Input length, regex, and NeMo validation
│   │   ├── llm.py                 # Cached ChatBedrock wrapper
│   │   └── memory.py              # Pinecone index setup, policy RAG & semantic memory
│   ├── static/
│   │   ├── app.js                 # Frontend logic, chat & inspector polling
│   │   └── styles.css             # UI styles
│   ├── templates/
│   │   └── index.html             # Web UI template
│   ├── config.py                  # Pydantic Settings configuration
│   ├── db.py                      # SQLAlchemy models & transactional DB helpers
│   └── main.py                    # FastAPI app, lifespan startup & REST routes
├── Dockerfile                     # Non-root Python 3.12 container image
├── project_structure.py           # Project scaffolding helper script
└── requirements.txt               # Python dependencies
```

---

## Configuration

Create a `.env` file in the project root (ignored by `.gitignore`) with the following variables:

```env
# Database (PostgreSQL / Neon)
DATABASE_URL="postgresql://user:password@host/serviq_db?sslmode=require"

# Vector Store (Pinecone)
PINECONE_API_KEY="your-pinecone-api-key"
PINECONE_INDEX_NAME="serviq-knowledge"
PINECONE_CLOUD="aws"
PINECONE_REGION="us-east-1"

# AWS & Amazon Bedrock
AWS_ACCESS_KEY_ID="your-aws-access-key-id"
AWS_SECRET_ACCESS_KEY="your-aws-secret-access-key"
AWS_REGION="us-east-1"
BEDROCK_CHAT_MODEL="amazon.nova-lite-v1:0"
BEDROCK_EMBED_MODEL="amazon.titan-embed-text-v2:0"

# LangSmith
LANGSMITH_API_KEY="your-langsmith-api-key"
LANGSMITH_TRACING="true"
LANGSMITH_AGENT_ENVIRONMENT="local"

# NeMo Guardrails
NEMOGUARDRAILS_LLM_FRAMEWORK="langchain"
ENABLE_NEMO="true"
```

> [!NOTE]
> On startup, `src/main.py` creates PostgreSQL tables (`init()`), sets up LangGraph checkpoint tables (`PostgresSaver.setup()`), ensures the Pinecone index exists (`1024` dimensions), and embeds/upserts `data/policies.json`. Initial startup can take ~15–45 seconds.

---

## Running Locally

1. **Create and activate a Python 3.12 virtual environment:**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # Linux/macOS
   source venv/bin/activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Start the development server:**
   ```bash
   fastapi dev src/main.py
   ```

4. **Open the app:**
   - Web UI: `http://127.0.0.1:8000`
   - API Docs (Swagger): `http://127.0.0.1:8000/docs`

---

## Running with Docker

```bash
docker build -t serviq .
docker run --rm -p 8000:8000 --env-file .env serviq
```

---

## API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Renders the Serviq web UI |
| `POST` | `/api/chat` | Validates input, extracts facts, and runs the LangGraph workflow |
| `POST` | `/api/approve` | Resumes a paused workflow with a human approval/rejection decision |
| `GET` | `/api/health` | Returns service readiness, Pinecone index name, and memory namespace |
| `GET` | `/api/orders` | Lists orders from PostgreSQL *(demo/inspector endpoint)* |
| `GET` | `/api/knowledge` | Lists policy document titles seeded into Pinecone |
| `GET` | `/api/history/{thread_id}` | Returns conversation history for a thread |
| `GET` | `/api/memory/{thread_id}` | Returns saved facts and Pinecone memory metadata for a thread |
| `GET` | `/api/events/{thread_id}` | Returns workflow execution events for a thread |
| `GET` | `/api/refund-requests/{thread_id}` | Returns refund approval records for a thread |

---

## CI/CD Deployment

[.github/workflows/ci-cd.yaml](.github/workflows/ci-cd.yaml) runs three stages on push to `main`:

1. **`integration`:** Compiles Python sources and validates `data/orders.json` and `data/policies.json`.
2. **`build-and-push-image`:** Builds `Dockerfile` and pushes the image to GitHub Container Registry (`ghcr.io/saurav-sabu/serviq`).
3. **`continuous-deployment`:** Runs on a self-hosted EC2 runner (`[self-hosted, linux, x64, serviq-ec2]`), validates all 15 `production` environment secrets, restarts the `serviq` container on port `8000`, and polls `/api/health`.

For step-by-step cloud and runner instructions, see the [AWS & GitHub Deployment Setup Guide](docs/aws-github-setup.md).

---

## License

Licensed under the [Apache License 2.0](LICENSE).
