from __future__ import annotations

from uuid import UUID

from apps.worker.celery_app import celery_app
from engineering_copilot.db.session import get_sync_session_factory
from engineering_copilot.documents.pipeline import process_revision
from engineering_copilot.observability.logging import configure_logging, get_logger

configure_logging()
log = get_logger(__name__)


@celery_app.task(bind=True, name="documents.ingest", max_retries=3, autoretry_for=(Exception,), retry_backoff=True)
def ingest_document(self, revision_id: str) -> dict:  # type: ignore[no-untyped-def]
    with get_sync_session_factory()() as session:
        process_revision(session, UUID(revision_id))
        session.commit()
    log.info("ingest_complete", revision_id=revision_id, task_id=self.request.id)
    return {"revision_id": revision_id, "status": "ok"}
