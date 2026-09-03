from __future__ import annotations

from engineering_copilot.auth.permissions import SYSTEM_ROLES
from engineering_copilot.auth.security import hash_password, verify_password
from engineering_copilot.auth.tokens import create_access_token, decode_token
from engineering_copilot.shared.ids import new_id


def test_password_hash_roundtrip():
    h = hash_password("ChangeMe!Engineering1")
    assert verify_password("ChangeMe!Engineering1", h)
    assert not verify_password("wrong-password-long", h)


def test_jwt_contains_org_not_client_supplied():
    uid, oid = new_id(), new_id()
    token = create_access_token(
        user_id=uid, organization_id=oid, email="a@b.com", permissions=["documents.read"], is_super_admin=False
    )
    payload = decode_token(token)
    assert payload["org"] == str(oid)
    assert payload["sub"] == str(uid)
    assert payload["typ"] == "access"


def test_viewer_cannot_approve_changes():
    assert "engineering_changes.approve" not in SYSTEM_ROLES["VIEWER"]
    assert "engineering_changes.approve" in SYSTEM_ROLES["ENGINEERING_MANAGER"]
    assert "documents.read" in SYSTEM_ROLES["VIEWER"]
