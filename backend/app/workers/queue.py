"""In-process, bounded local job runner with persisted lifecycle status."""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import Document, EvaluationRun, Index, Job, ProcessingStatus

_tasks = set()
_limit = asyncio.Semaphore(settings.worker_concurrency)
_log = logging.getLogger(__name__)
ACTIVE = ("pending", "running")


class JobCancelled(Exception):
    pass


async def progress(db, job, current, total, message):
    await db.refresh(job)
    if job.status == "cancelled":
        raise JobCancelled
    job.progress = {**(job.progress or {}), "current": current, "total": total, "message": message}
    await db.commit()


def schedule(job_id, callback, *args):
    async def run():
        async with _limit, AsyncSessionLocal() as db:
            job = await db.get(Job, job_id)
            if not job:
                return
            try:
                if job.status == "cancelled":
                    raise JobCancelled
                job.status = "running"
                job.started_at = datetime.now(timezone.utc)
                await db.commit()
                job.result = await callback(db, job, *args)
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                await db.commit()
            except Exception as exc:
                await db.rollback()
                job = await db.get(Job, job_id)
                if job is None:
                    return
                cancelled = isinstance(exc, JobCancelled) or job.status == "cancelled"
                job.status = "cancelled" if cancelled else "failed"
                job.error_message = None if cancelled else (
                    str(exc) if isinstance(exc, (ValueError, RuntimeError))
                    else "Processing failed. Check the source file and provider configuration."
                )
                job.completed_at = datetime.now(timezone.utc)
                if job.type == "ingest":
                    doc = await db.get(Document, job.document_id)
                    if doc and doc.status != ProcessingStatus.DELETING:
                        doc.status = ProcessingStatus.COMPLETED if doc.extracted_text else ProcessingStatus.FAILED
                        doc.error_message = job.error_message or "Processing cancelled."
                elif job.type == "index":
                    index = await db.get(Index, (job.progress or {}).get("index_id"))
                    if index and index.status != "deleting":
                        index.status = job.status
                        index.error_message = job.error_message
                elif job.type == "evaluate":
                    evaluation = await db.get(EvaluationRun, (job.progress or {}).get("evaluation_id"))
                    if evaluation:
                        evaluation.status = job.status
                        evaluation.results = {"error": job.error_message}
                        evaluation.completed_at = job.completed_at
                if not cancelled:
                    _log.warning("job_failed type=%s id=%s error_type=%s", job.type, job.id, type(exc).__name__)
                await db.commit()

    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def recover_jobs():
    async with AsyncSessionLocal() as db:
        for job in (await db.scalars(select(Job).where(Job.status.in_(ACTIVE)))).all():
            job.status = "failed"
            job.error_message = "Worker restarted. Retry this operation."
            job.completed_at = datetime.now(timezone.utc)
            if job.type == "ingest":
                doc = await db.get(Document, job.document_id)
                if doc:
                    doc.status = ProcessingStatus.COMPLETED if doc.extracted_text else ProcessingStatus.FAILED
                    doc.error_message = job.error_message
        for idx in (await db.scalars(select(Index).where(Index.status.in_(ACTIVE)))).all():
            idx.status = "failed"
            idx.error_message = "Worker restarted. Retry this index."
        for run in (await db.scalars(select(EvaluationRun).where(EvaluationRun.status.in_(ACTIVE)))).all():
            run.status = "failed"
            run.results = {"error": "Worker restarted. Start a new benchmark."}
            run.completed_at = datetime.now(timezone.utc)
        await db.commit()


async def drain():
    if _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)
