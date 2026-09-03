"""Prometheus metrics for API, LLM, retrieval, documents, and agents."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.request_latency = Histogram(
            "ec_request_latency_seconds",
            "HTTP request latency",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.request_errors = Counter(
            "ec_request_errors_total",
            "HTTP errors",
            ["method", "route", "status"],
            registry=self.registry,
        )
        self.llm_latency = Histogram(
            "ec_llm_latency_seconds",
            "LLM call latency",
            ["provider", "model"],
            registry=self.registry,
        )
        self.llm_tokens = Counter(
            "ec_llm_tokens_total",
            "LLM tokens",
            ["provider", "model", "direction"],
            registry=self.registry,
        )
        self.llm_cost = Counter(
            "ec_llm_cost_usd_total",
            "Estimated LLM cost in USD",
            ["provider", "model"],
            registry=self.registry,
        )
        self.retrieval_latency = Histogram(
            "ec_retrieval_latency_seconds",
            "Retrieval latency",
            ["method"],
            registry=self.registry,
        )
        self.document_processing_latency = Histogram(
            "ec_document_processing_latency_seconds",
            "Document processing latency",
            ["status"],
            registry=self.registry,
        )
        self.queue_depth = Gauge(
            "ec_queue_depth",
            "Background queue depth",
            ["queue"],
            registry=self.registry,
        )
        self.agent_runs = Counter(
            "ec_agent_runs_total",
            "Agent runs",
            ["agent", "status"],
            registry=self.registry,
        )
        self.tool_failures = Counter(
            "ec_tool_failures_total",
            "Tool call failures",
            ["tool"],
            registry=self.registry,
        )
        self.citation_coverage = Histogram(
            "ec_citation_coverage_ratio",
            "Fraction of claims with citations",
            ["agent"],
            registry=self.registry,
        )
        self.human_approvals = Counter(
            "ec_human_approvals_total",
            "Human approval outcomes",
            ["decision"],
            registry=self.registry,
        )

    def export(self) -> bytes:
        return generate_latest(self.registry)


metrics = Metrics()
CONTENT_TYPE = CONTENT_TYPE_LATEST
