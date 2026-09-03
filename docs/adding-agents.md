# Adding an agent

1. Add a spec in `packages/engineering_copilot/agents/definitions.py` (slug, version, tools, system prompt).
2. Do **not** overwrite a published version — increment `version`.
3. Register tools in `packages/engineering_copilot/agents/tools.py` if you need new capabilities.
4. Add evaluation cases in `tests/evaluation/test_groundedness.py`.
5. Re-run seed or insert the new `AgentVersion` for each organization.

Business rules (authorization, revision binding, approval) stay in application code, not only in the prompt.
