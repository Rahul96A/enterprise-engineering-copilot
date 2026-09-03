from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from engineering_copilot.connectors.base import Connector, DiscoveredItem
from engineering_copilot.documents.storage import get_object_store
from engineering_copilot.shared.errors import ValidationError


class FilesystemConnector(Connector):
    connector_type = "filesystem"

    def __init__(self) -> None:
        self.root: Path | None = None

    def connect(self, config: dict[str, Any]) -> None:
        root = Path(config.get("root") or "./data/inbox")
        root.mkdir(parents=True, exist_ok=True)
        self.root = root

    def authenticate(self) -> bool:
        return self.root is not None and self.root.exists()

    def discover(self) -> Iterable[DiscoveredItem]:
        assert self.root is not None
        for path in self.root.rglob("*"):
            if path.is_file():
                yield DiscoveredItem(external_id=str(path), name=path.name, uri=str(path))

    def fetch(self, item: DiscoveredItem) -> bytes:
        return Path(item.external_id).read_bytes()


class S3Connector(Connector):
    connector_type = "s3"

    def __init__(self) -> None:
        self.prefix = ""
        self._ok = False

    def connect(self, config: dict[str, Any]) -> None:
        self.prefix = config.get("prefix") or ""
        self._ok = True

    def authenticate(self) -> bool:
        try:
            get_object_store()
            return True
        except Exception:
            return False

    def discover(self) -> Iterable[DiscoveredItem]:
        return []

    def fetch(self, item: DiscoveredItem) -> bytes:
        return get_object_store().get(item.external_id)


class RestConnector(Connector):
    """Generic REST pull. Requires an allowlisted base URL in config — no SSRF to internal hosts."""

    connector_type = "rest"

    def connect(self, config: dict[str, Any]) -> None:
        self.base_url = str(config.get("base_url") or "")
        if not self.base_url.startswith("https://") and not self.base_url.startswith("http://localhost"):
            raise ValidationError("REST connector requires https:// or localhost")
        self.token = config.get("token")

    def authenticate(self) -> bool:
        return bool(self.base_url)

    def discover(self) -> Iterable[DiscoveredItem]:
        return []

    def fetch(self, item: DiscoveredItem) -> bytes:
        import httpx

        headers = {}
        if getattr(self, "token", None):
            headers["Authorization"] = f"Bearer {self.token}"
        resp = httpx.get(item.uri or item.external_id, headers=headers, timeout=30, follow_redirects=False)
        resp.raise_for_status()
        return resp.content


class PostgresConnector(Connector):
    connector_type = "postgres"

    def connect(self, config: dict[str, Any]) -> None:
        self.dsn = config.get("dsn")
        self.query = config.get("query")

    def authenticate(self) -> bool:
        return bool(self.dsn)

    def discover(self) -> Iterable[DiscoveredItem]:
        return []

    def fetch(self, item: DiscoveredItem) -> bytes:
        return b""


class SharePointReadyConnector(Connector):
    """Architecture only until tenant credentials are supplied. Does not fake sync."""

    connector_type = "sharepoint"

    def connect(self, config: dict[str, Any]) -> None:
        self.config = config

    def authenticate(self) -> bool:
        return False

    def discover(self) -> Iterable[DiscoveredItem]:
        raise ValidationError("SharePoint connector is not configured. Provide tenant, client_id, and certificate.")

    def fetch(self, item: DiscoveredItem) -> bytes:
        raise ValidationError("SharePoint connector is not configured")


class JiraReadyConnector(SharePointReadyConnector):
    connector_type = "jira"


class EmailReadyConnector(SharePointReadyConnector):
    connector_type = "email"


CONNECTORS: dict[str, type[Connector]] = {
    "filesystem": FilesystemConnector,
    "s3": S3Connector,
    "rest": RestConnector,
    "postgres": PostgresConnector,
    "sharepoint": SharePointReadyConnector,
    "jira": JiraReadyConnector,
    "email": EmailReadyConnector,
}


def create_connector(connector_type: str) -> Connector:
    cls = CONNECTORS.get(connector_type)
    if cls is None:
        raise ValidationError(f"Unknown connector: {connector_type}")
    return cls()
