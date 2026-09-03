from engineering_copilot.agents.tools import execute_tool
from engineering_copilot.auth.context import TenantContext
from engineering_copilot.shared.errors import PermissionDenied
from engineering_copilot.shared.ids import new_id


def test_tool_authorization_does_not_trust_llm(session, seeded):
    ctx = TenantContext(
        user_id=new_id(),
        organization_id=seeded["helios"],
        email="x@y.com",
        full_name="No Perms",
        permissions=set(),
    )
    try:
        execute_tool(session, ctx, "search_documents", {"query": "ECO-492"})
        raised = False
    except PermissionDenied:
        raised = True
    assert raised


def test_unknown_tool_rejected(session, seeded):
    from engineering_copilot.shared.errors import ValidationError

    ctx = TenantContext(
        user_id=new_id(),
        organization_id=seeded["helios"],
        email="x@y.com",
        full_name="Eng",
        permissions={"search.read"},
    )
    try:
        execute_tool(session, ctx, "drop_database", {})
        ok = False
    except ValidationError:
        ok = True
    assert ok
