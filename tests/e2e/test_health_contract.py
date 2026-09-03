"""Contract checks that stand in for browser e2e when Playwright is not installed."""

from apps.api.main import create_app


def test_openapi_contains_core_paths():
    app = create_app()
    paths = app.openapi()["paths"]
    for p in [
        "/api/v1/auth/login",
        "/api/v1/documents",
        "/api/v1/search",
        "/api/v1/agent-runs",
        "/api/v1/workflows",
        "/health",
    ]:
        assert p in paths
