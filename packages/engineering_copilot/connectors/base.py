"""Connector abstraction. Working local adapters; enterprise connectors are configuration-ready."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass
class DiscoveredItem:
    external_id: str
    name: str
    mime_type: str | None = None
    uri: str | None = None
    extra: dict[str, Any] | None = None


class Connector(ABC):
    connector_type: str

    @abstractmethod
    def connect(self, config: dict[str, Any]) -> None: ...

    @abstractmethod
    def authenticate(self) -> bool: ...

    @abstractmethod
    def discover(self) -> Iterable[DiscoveredItem]: ...

    @abstractmethod
    def fetch(self, item: DiscoveredItem) -> bytes: ...

    def map(self, item: DiscoveredItem) -> dict[str, Any]:
        return {"title": item.name, "source": self.connector_type, "external_id": item.external_id}

    def disconnect(self) -> None:
        return None

    def sync(self) -> list[DiscoveredItem]:
        return list(self.discover())
