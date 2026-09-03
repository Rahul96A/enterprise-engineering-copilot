# Environment variables

Copy `.env.example` to `.env`. Never commit `.env`.

Required for a real LLM: `XAI_API_KEY` or `LLM_API_KEY`.

Without a key the platform still runs: embeddings use local hashing, chat uses the extractive fallback. That fallback **does not invent citations**; it quotes retrieved records or states evidence is insufficient.

See `.env.example` for the full list (database, redis, object storage, auth, quotas, OpenTelemetry).
