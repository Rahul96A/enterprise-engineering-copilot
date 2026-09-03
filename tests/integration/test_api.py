from __future__ import annotations


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_login_and_me(client, auth_headers):
    me = client.get("/api/v1/auth/me", headers=auth_headers)
    assert me.status_code == 200
    body = me.json()
    assert body["email"] == "emma.reed@helios.example"
    assert "documents.read" in body["permissions"]
    assert body["organization_id"]


def test_login_rejects_short_password(client):
    resp = client.post("/api/v1/auth/login", json={"email": "emma.reed@helios.example", "password": "short"})
    assert resp.status_code == 422


def test_tenant_isolation_products(client, auth_headers, atlas_headers):
    helios = client.get("/api/v1/products", headers=auth_headers).json()["items"]
    atlas = client.get("/api/v1/products", headers=atlas_headers).json()["items"]
    helios_codes = {p["code"] for p in helios}
    atlas_codes = {p["code"] for p in atlas}
    assert "HV-900" in helios_codes
    assert "HV-900" not in atlas_codes
    assert "HP-12" in atlas_codes
    assert "HP-12" not in helios_codes


def test_viewer_cannot_list_users(client):
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "priya.shah@helios.example", "password": "ChangeMe!Engineering1", "organization_slug": "helios"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    resp = client.get("/api/v1/users", headers=headers)
    assert resp.status_code == 403


def test_documents_processed(client, auth_headers):
    docs = client.get("/api/v1/documents", headers=auth_headers).json()
    assert docs["total"] >= 1
    assert any(d["status"] == "PROCESSED" for d in docs["items"])


def test_upload_and_revision(client, auth_headers):
    files = {"file": ("note.txt", b"REQ-182 shall remain validated by TR-551.", "text/plain")}
    up = client.post("/api/v1/documents", headers=auth_headers, files=files, data={"title": "Note"})
    assert up.status_code == 201, up.text
    doc_id = up.json()["document"]["id"]
    rev = client.post(
        f"/api/v1/documents/{doc_id}/revisions",
        headers=auth_headers,
        files={"file": ("note-b.txt", b"REQ-182 still applies. Revision B.", "text/plain")},
        data={"revision_code": "B"},
    )
    assert rev.status_code == 201
    assert rev.json()["revision_code"] == "B"
    assert rev.json()["version_number"] == 2


def test_search_finds_eco(client, auth_headers):
    resp = client.post("/api/v1/search", headers=auth_headers, json={"query": "ECO-492 seat material"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    blob = str(body).lower()
    assert "eco-492" in blob or "seat" in blob


def test_graph_trace_eco(client, auth_headers):
    resp = client.get("/api/v1/graph/trace", headers=auth_headers, params={"code": "ECO-492", "depth": 3})
    assert resp.status_code == 200
    types = {n["entity_type"] for n in resp.json().get("nodes", [])}
    assert "eco" in types
    assert "requirement" in types or "component" in types


def test_requirements_seeded(client, auth_headers):
    resp = client.get("/api/v1/requirements", headers=auth_headers)
    codes = {r["code"] for r in resp.json()["items"]}
    assert {"REQ-182", "REQ-194", "REQ-217"} <= codes


def test_agent_run_customer_ticket(client, auth_headers):
    resp = client.post(
        "/api/v1/agent-runs",
        headers=auth_headers,
        json={
            "agent_slug": "customer-support",
            "input": "Customer ticket TKT-8841: premature HV-900 valve failure. What changed? Has this failed before?",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "completed"
    assert body["output_text"]
    # Mock/extractive path must not invent empty success without retrieval attempt
    assert body["sources"] is not None


def test_change_impact_agent_eco(client, auth_headers):
    resp = client.post(
        "/api/v1/agent-runs",
        headers=auth_headers,
        json={"agent_slug": "change-impact", "input": "Which requirements are affected by ECO-492?"},
    )
    assert resp.status_code == 200, resp.text
    text = (resp.json().get("output_text") or "") + str(resp.json().get("output") or "") + str(resp.json().get("tools") or "")
    assert "REQ-182" in text or "REQ-194" in text or "requirement" in text.lower() or "ECO-492" in text


def test_workflow_start_and_transition(client, auth_headers):
    started = client.post(
        "/api/v1/workflows/instances",
        headers=auth_headers,
        json={"workflow_slug": "engineering-lifecycle", "title": "Test RFQ"},
    )
    assert started.status_code == 201, started.text
    iid = started.json()["id"]
    moved = client.post(
        f"/api/v1/workflows/instances/{iid}/transition",
        headers=auth_headers,
        json={"target_state": "DISCOVERY"},
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["current_state"] == "DISCOVERY"


def test_invalid_workflow_transition_rejected(client, auth_headers):
    started = client.post(
        "/api/v1/workflows/instances",
        headers=auth_headers,
        json={"workflow_slug": "engineering-lifecycle", "title": "Bad hop"},
    )
    iid = started.json()["id"]
    bad = client.post(
        f"/api/v1/workflows/instances/{iid}/transition",
        headers=auth_headers,
        json={"target_state": "RELEASE"},
    )
    assert bad.status_code == 409


def test_task_create(client, auth_headers):
    resp = client.post("/api/v1/tasks", headers=auth_headers, json={"title": "Review NCR-203", "priority": "high"})
    assert resp.status_code == 201
    listed = client.get("/api/v1/tasks", headers=auth_headers)
    assert any(t["title"] == "Review NCR-203" for t in listed.json())


def test_dashboard(client, auth_headers):
    resp = client.get("/api/v1/dashboard", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["products"] >= 1
    assert "knowledge_coverage" in body


def test_audit_requires_permission(client, auth_headers):
    # Engineer role does not include audit.read
    resp = client.get("/api/v1/audit", headers=auth_headers)
    assert resp.status_code == 403


def test_unauthenticated_rejected(client):
    assert client.get("/api/v1/products").status_code == 401
