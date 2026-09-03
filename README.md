# Engineering Copilot

Enterprise platform for **shared engineering context** across the product lifecycle.

Market discovery → requirements → design → drawings → BOM → validation → quality → manufacturing → release → support → NCRs → ECOs → lessons learned.

This is **not** a “chat with PDFs” demo and **not** one giant agent. It is:

**one agent platform + shared engineering context + document intelligence + knowledge graph + hybrid search + workflow engine + RBAC + human approval + audit**

---

## Features

- Multi-tenant FastAPI backend with JWT auth, RBAC, and tenant isolation
- Document ingestion (PDF, Office, text, HTML, images) with **revision history**
- Knowledge graph over customers, products, requirements, drawings, NCRs, ECOs, tickets, and decisions
- Hybrid retrieval: keyword + vector + graph + rerank + permission filters
- Six versioned agents (Document Intelligence, Requirements, Design Review, Change Impact, Quality, Customer Support)
- Citations required; invented citations are stripped
- Workflow engine with approval gates
- Next.js enterprise UI (dashboard, copilot, document viewer, entity pages, audit)
- Docker Compose, Kubernetes / Helm skeletons, Alembic migrations, seed data, evaluation tests

## Demo scenario

Northstar Energy ticket **TKT-8841**: premature **HV-900** valve failure on Platform Bravo.

Grounded trail in seed data:

| Record | What it shows |
|---|---|
| **VS-900** | Valve seat assembly |
| **DWG-VS-900** Rev A → Rev B | Stellite 6 → 316SS |
| **ECO-492** | Cost-reduction material change |
| **REQ-182 / REQ-194 / REQ-217** | Affected requirements |
| **TR-551 / TR-612** | Rev A pass vs Rev B 3.4× wear |
| **NCR-118 / NCR-203 / CAPA-44** | Prior and production failures |
| **ED-77** | Why Stellite was originally chosen |

**Demo login (Helios tenant)**

| Field | Value |
|---|---|
| Name | Rahul Madhav |
| Email | `emma.reed@helios.example` |
| Password | `ChangeMe!Engineering1` |
| Organization | `helios` |

Atlas and Meridian orgs are seeded as well to prove tenant isolation.

---

## Quick start

### Docker (API + UI + Postgres + Redis + MinIO)

```bash
cp .env.example .env
docker compose up --build
```

- UI: http://localhost:3000
- API docs: http://localhost:8000/api/docs

### Local development (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

$env:APP_ENV="development"
$env:LLM_PROVIDER="mock"
$env:EMBEDDING_PROVIDER="local"
$env:OBJECT_STORAGE_PROVIDER="local"
$env:DATABASE_URL="sqlite+aiosqlite:///./data/dev.db"
$env:DATABASE_URL_SYNC="sqlite:///./data/dev.db"

python -m scripts.seed
uvicorn apps.api.main:app --reload --port 8000
```

In a second terminal:

```powershell
cd apps\web
npm install
npm run dev
```

Open http://localhost:3000 and sign in as Rahul Madhav.

Without an LLM API key the copilot still runs: embeddings use local hashing, and chat uses an extractive fallback that **does not invent citations**.

To use SpaceXAI (xAI) instead:

```
LLM_PROVIDER=spacexai
LLM_MODEL=grok-4.6
XAI_API_KEY=your_key
LLM_BASE_URL=https://api.x.ai/v1
```

---

## Tests

```bash
pytest -q
```

Includes unit, integration, security (tenant isolation / tool auth), and AI evaluation cases such as:

> Which requirements are affected by ECO-492? → REQ-182, REQ-194, REQ-217

---

## Repository layout

```
apps/api                         FastAPI
apps/web                         Next.js 15 UI
apps/worker                      Celery document ingest
packages/engineering_copilot     Domain modules (auth, documents, knowledge, retrieval, ai, agents, workflow)
infrastructure/                  Docker, Kubernetes, Helm, Terraform, Alembic
tests/                           unit, integration, security, evaluation
docs/                            architecture and extension guides
scripts/seed.py                  synthetic engineering data
```

See [docs/architecture.md](docs/architecture.md) and [docs/operations.md](docs/operations.md).

---

## Stack

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| UI | Next.js 15, React, TypeScript, Tailwind, TanStack Query |
| Data | PostgreSQL + pgvector (SQLite for local/dev) |
| Jobs | Celery + Redis |
| Storage | S3-compatible (MinIO / local disk) |
| AI | Provider abstraction (SpaceXAI / OpenAI-compatible / Anthropic / local / mock) |

---

## Security defaults

- Tenant ID is taken from the JWT, never from the client body
- RBAC is enforced server-side
- Retrieved documents are treated as **untrusted data** (prompt-injection defense)
- LLM tool calls are authorized in application code
- High-impact workflow transitions require human approval
- Secrets belong in `.env` and are gitignored — never commit API keys
