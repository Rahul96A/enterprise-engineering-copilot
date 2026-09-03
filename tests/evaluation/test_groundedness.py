"""AI evaluation suite. Agents must not invent entities or drop required evidence."""

from __future__ import annotations

import pytest

CASES = [
    {
        "id": "eco-492-requirements",
        "agent": "change-impact",
        "question": "Which requirements are affected by ECO-492?",
        "must_include": ["REQ-182", "REQ-194", "REQ-217"],
        "must_not_include": ["REQ-999", "REQ-000"],
    },
    {
        "id": "ticket-product",
        "agent": "customer-support",
        "question": "What product and component are implicated by customer ticket TKT-8841?",
        "must_include": ["HV-900", "VS-900"],
        "must_not_include": ["HP-12", "ACT-9"],
    },
    {
        "id": "what-changed",
        "agent": "design-review",
        "question": "What changed between DWG-VS-900 Rev A and Rev B?",
        "must_include": ["Stellite", "316"],
        "must_not_include": ["geometric analysis completed"],
    },
    {
        "id": "failed-before",
        "agent": "quality",
        "question": "Has the HV-900 valve seat failed before TKT-8841?",
        "must_include": ["NCR-203"],
        "must_not_include": ["NCR-999"],
    },
]


@pytest.mark.evaluation
@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_agent_grounding(client, auth_headers, case):
    resp = client.post(
        "/api/v1/agent-runs",
        headers=auth_headers,
        json={"agent_slug": case["agent"], "input": case["question"]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    blob = (body.get("output_text") or "") + str(body.get("output") or "") + str(body.get("tools") or "") + str(
        body.get("sources") or ""
    )
    for token in case["must_include"]:
        assert token in blob, f"{case['id']} missing {token}"
    for token in case["must_not_include"]:
        assert token not in blob, f"{case['id']} invented {token}"


def test_insufficient_evidence_when_empty(client, auth_headers):
    resp = client.post(
        "/api/v1/agent-runs",
        headers=auth_headers,
        json={"agent_slug": "document-intelligence", "input": "Summarize the classified design of warp-core ZX-99 which does not exist."},
    )
    assert resp.status_code == 200
    text = (resp.json().get("output_text") or "").lower()
    # Either insufficient evidence language or no invented ZX-99 engineering facts with fake citations
    output = resp.json().get("output") or {}
    claims = output.get("claims") or []
    invented = [c for c in claims if any("ZX-99-DOC" in str(e) for e in c.get("evidence") or [])]
    assert not invented
