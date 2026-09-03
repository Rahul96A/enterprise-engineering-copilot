"""Malicious file detection architecture. Local adapter validates magic bytes and allowlists."""

from __future__ import annotations

from dataclasses import dataclass

from engineering_copilot.config import get_settings
from engineering_copilot.shared.errors import ValidationError

MAGIC: list[tuple[bytes, str]] = [
    (b"%PDF", "application/pdf"),
    (b"PK\x03\x04", "application/zip"),  # docx/xlsx/pptx
    (b"\x89PNG", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
]

TEXT_EXT = {"txt", "csv", "html", "htm", "eml", "msg"}

BLOCKED_EXT = {"exe", "dll", "bat", "cmd", "ps1", "js", "msi", "scr", "com", "vbs"}


@dataclass
class ScanResult:
    ok: bool
    mime: str
    reason: str | None = None
    quarantined: bool = False


class MalwareScanner:
    def scan(self, data: bytes, *, filename: str, declared_mime: str | None) -> ScanResult:
        raise NotImplementedError


class MagicByteScanner(MalwareScanner):
    def scan(self, data: bytes, *, filename: str, declared_mime: str | None) -> ScanResult:
        settings = get_settings()
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext in BLOCKED_EXT:
            return ScanResult(False, declared_mime or "application/octet-stream", "blocked_extension", True)
        if ext not in settings.allowed_extensions:
            return ScanResult(False, declared_mime or "application/octet-stream", "extension_not_allowed", True)
        if len(data) > settings.upload_max_bytes:
            return ScanResult(False, declared_mime or "application/octet-stream", "file_too_large", True)
        if len(data) == 0:
            return ScanResult(False, "application/octet-stream", "empty_file", True)
        detected = _detect_mime(data, ext)
        return ScanResult(True, detected, None, False)


class ClamAVScanner(MalwareScanner):
    """Production path: clamd TCP. Falls back to magic-byte scan if daemon is unreachable."""

    def __init__(self, host: str = "clamav", port: int = 3310) -> None:
        self.host = host
        self.port = port
        self._fallback = MagicByteScanner()

    def scan(self, data: bytes, *, filename: str, declared_mime: str | None) -> ScanResult:
        base = self._fallback.scan(data, filename=filename, declared_mime=declared_mime)
        if not base.ok:
            return base
        try:
            import socket

            with socket.create_connection((self.host, self.port), timeout=5) as sock:
                sock.sendall(b"zINSTREAM\0")
                chunk_size = 2048
                for i in range(0, len(data), chunk_size):
                    chunk = data[i : i + chunk_size]
                    sock.sendall(len(chunk).to_bytes(4, "big") + chunk)
                sock.sendall((0).to_bytes(4, "big"))
                resp = sock.recv(4096).decode("utf-8", errors="replace")
            if "FOUND" in resp:
                return ScanResult(False, base.mime, "malware_detected", True)
            return base
        except OSError:
            return base


def _detect_mime(data: bytes, ext: str) -> str:
    for magic, mime in MAGIC:
        if data.startswith(magic):
            if mime == "application/zip":
                return {
                    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                }.get(ext, mime)
            return mime
    if ext in TEXT_EXT:
        return {
            "txt": "text/plain",
            "csv": "text/csv",
            "html": "text/html",
            "htm": "text/html",
            "eml": "message/rfc822",
            "msg": "application/vnd.ms-outlook",
        }[ext]
    return "application/octet-stream"


def get_scanner() -> MalwareScanner:
    name = get_settings().malware_scanner
    if name == "clamav":
        return ClamAVScanner()
    return MagicByteScanner()


def validate_upload(data: bytes, filename: str, declared_mime: str | None = None) -> ScanResult:
    result = get_scanner().scan(data, filename=filename, declared_mime=declared_mime)
    if not result.ok:
        raise ValidationError(
            "File rejected by security validation",
            details={"reason": result.reason, "quarantined": result.quarantined},
        )
    return result
