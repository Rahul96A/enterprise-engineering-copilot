# Operations

## Local

```bash
cp .env.example .env
docker compose up --build
```

API http://localhost:8000  UI http://localhost:3000  MinIO console http://localhost:9001

Without Docker:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
# start postgres+redis+minio or use sqlite via APP_ENV=test
python -m scripts.seed
uvicorn apps.api.main:app --reload --port 8000
cd apps/web && npm install && npm run dev
```

Worker:

```bash
celery -A apps.worker.celery_app.celery_app worker --loglevel=INFO
```

## Tests

```bash
pytest -q
python -m tests.evaluation.runner
```

## Production

- Multi-stage Dockerfiles, non-root user 10001
- Kubernetes manifests + Helm chart under `infrastructure/`
- Secrets via environment / secret manager — never commit `.env`
- Health: `/health/live`, `/health/ready`, `/metrics`
- Backups: PostgreSQL logical dumps + object-store versioning
- DR: restore DB, replay object storage, re-run Alembic (schema only)

## Known environment-dependent pieces

| Capability | Local | Production path |
|---|---|---|
| LLM | mock extractive if no key | SpaceXAI / OpenAI-compatible / Anthropic |
| Embeddings | local hash | OpenAI-compatible embeddings |
| OCR | off unless FEATURE_OCR + tesseract | enable in worker image |
| Malware scan | magic bytes | ClamAV (`MALWARE_SCANNER=clamav`) |
| OIDC | disabled | set AUTH_OIDC_* |
| SAML | architecture only | python3-saml + IdP metadata |
| CAD geometry | not implemented | do not claim it |
