"""Revision-aware chunking. Chunks never mix document revisions."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Chunk:
    index: int
    text: str
    page_number: int | None
    section: str | None
    token_count: int


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def chunk_pages(
    pages: list[tuple[int, str]],
    *,
    target_tokens: int = 400,
    overlap_tokens: int = 60,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    idx = 0
    current_section = None
    for page_number, text in pages:
        paragraphs = _split_paragraphs(text)
        buf: list[str] = []
        buf_tokens = 0
        for para in paragraphs:
            heading = _maybe_heading(para)
            if heading:
                current_section = heading
            t = estimate_tokens(para)
            if buf and buf_tokens + t > target_tokens:
                body = "\n\n".join(buf).strip()
                if body:
                    chunks.append(Chunk(idx, body, page_number, current_section, estimate_tokens(body)))
                    idx += 1
                overlap = _tail(buf, overlap_tokens)
                buf = overlap + [para]
                buf_tokens = sum(estimate_tokens(x) for x in buf)
            else:
                buf.append(para)
                buf_tokens += t
        if buf:
            body = "\n\n".join(buf).strip()
            if body:
                chunks.append(Chunk(idx, body, page_number, current_section, estimate_tokens(body)))
                idx += 1
    if not chunks:
        joined = "\n\n".join(t for _, t in pages).strip()
        if joined:
            chunks.append(Chunk(0, joined[:4000], pages[0][0] if pages else 1, None, estimate_tokens(joined[:4000])))
    return chunks


def _split_paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", text)
    out: list[str] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if estimate_tokens(p) > 500:
            sentences = re.split(r"(?<=[.!?])\s+", p)
            out.extend(sentences)
        else:
            out.append(p)
    return out


def _maybe_heading(para: str) -> str | None:
    line = para.strip().split("\n", 1)[0]
    if len(line) < 80 and (
        line.isupper() or re.match(r"^(\d+(\.\d+)*|[A-Z]\.)\s+\S+", line) or line.startswith("#")
    ):
        return line.lstrip("# ").strip()[:255]
    return None


def _tail(paragraphs: list[str], overlap_tokens: int) -> list[str]:
    acc: list[str] = []
    tokens = 0
    for p in reversed(paragraphs):
        acc.insert(0, p)
        tokens += estimate_tokens(p)
        if tokens >= overlap_tokens:
            break
    return acc
