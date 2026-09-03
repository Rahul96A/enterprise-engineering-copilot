# Architecture

Engineering Copilot is a **modular monolith**: one deployable API, one worker, one web app, with domain packages that can be extracted later.

```
UI (Next.js)
   │
API (FastAPI) ── JWT / OIDC / RBAC / tenant context
   │
Domain packages
   auth · documents · knowledge · retrieval · ai · agents · workflow · connectors · observability
   │
PostgreSQL (+ pgvector)    Redis/Celery    S3/MinIO
```

## Core principle

The LLM is not the system. The system is data + knowledge model + retrieval + tools + workflows + policies + human approval, with an LLM that reasons over **controlled context** and **authorized tools**.

## Tenant isolation

- `organization_id` is on every tenant-scoped row.
- Tenant is taken from the authenticated principal (JWT `org` claim), never from the client body.
- Retrieval filters by organization and document ACLs before returning chunks.

## Document revisions

Chunks, embeddings, and citations always bind to a `DocumentRevision`. Current-revision search is the default. Agents must name the revision used.

## Prompt injection

Retrieved documents and tool results are wrapped as **untrusted data**. System policy cannot be overridden by document text.

## AI providers

`LLMProvider`, `EmbeddingProvider`, `Reranker`, `VisionModel` hide vendor SDKs.

Default chat provider: **SpaceXAI** (xAI OpenAI-compatible API, `https://api.x.ai/v1`, model `grok-4.6`).
Default embeddings: local hashing vectors so search works without an embedding API.
Fallback LLM: extractive mock that never invents citations.

## Knowledge graph

Postgres tables today (`knowledge_entities`, `knowledge_relationships`). `GraphStore` is the port; a Neo4j adapter can implement the same interface.

## Workflows

Server-side transition table. Approval-gated hops create `Approval` records; the agent cannot skip guards.
