"""Job status and cooperative cancellation."""
import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, get_db
from app.models import Job
from app.workers.queue import ACTIVE

router = APIRouter()


def job_data(job):
    return {k: getattr(job, k) for k in ("id", "type", "status", "document_id", "progress", "result", "error_message")}


async def find_job(db, job_id):
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


@router.get("")
async def list_jobs(db: AsyncSession = Depends(get_db)):
    return [job_data(job) for job in (await db.scalars(select(Job).order_by(Job.created_at.desc()).limit(100))).all()]


@router.get("/{job_id}")
async def get_job(job_id: str, db: AsyncSession = Depends(get_db)):
    return job_data(await find_job(db, job_id))


@router.get("/{job_id}/events")
async def job_events(job_id: str, db: AsyncSession = Depends(get_db)):
    await find_job(db, job_id)

    async def stream():
        previous = None
        while True:
            async with AsyncSessionLocal() as session:
                job = await session.get(Job, job_id)
                if job is None:
                    break
                data = job_data(job)
            if data != previous:
                yield f"data: {json.dumps(data)}\n\n"
                previous = data
            if data["status"] not in ACTIVE:
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.post("/{job_id}/cancel")
async def cancel_job(job_id: str, db: AsyncSession = Depends(get_db)):
    job = await find_job(db, job_id)
    if job.status not in ACTIVE or job.type == "evaluate":
        raise HTTPException(409, "This job cannot be cancelled.")
    job.status = "cancelled"
    await db.commit()
    return job_data(job)
