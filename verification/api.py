"""FastAPI entry point for the local verification service."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import cv2
import torch

from extractor_phase.ocr import get_reader
from .pipeline import MAX_BYTES, process
from .store import StateConflict, Store


STATIC = Path(__file__).with_name("static")


class Decision(BaseModel):
    decision: Literal["approve", "reject"]


def create_app(db_path=None, reader_factory=None):
    path = db_path or os.environ.get("VERIFICATION_DB", "data/verification.sqlite")
    store = Store(path)

    @asynccontextmanager
    async def lifespan(app):
        store.initialize()
        cv2.setNumThreads(1)
        torch.set_num_threads(int(os.environ.get("VERIFICATION_THREADS", "2")))
        app.state.reader = (reader_factory or (
            lambda: get_reader(download_enabled=False)
        ))()
        app.state.executor = ThreadPoolExecutor(max_workers=1)
        app.state.slots = BoundedSemaphore(4)
        try:
            yield
        finally:
            app.state.executor.shutdown(wait=True)

    app = FastAPI(title="Document Verification", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    @app.get("/health")
    def health():
        return {"status": "ready"}

    def require_job(job_id):
        job = store.job(job_id.hex)
        if job is None:
            raise HTTPException(404, "Submission not found")
        return job

    @app.post("/api/jobs", status_code=202)
    async def upload(request: Request, file: UploadFile = File(...)):
        slots = request.app.state.slots
        if not slots.acquire(blocking=False):
            raise HTTPException(503, "Processing queue is full. Try again shortly.")
        job_id = None
        try:
            try:
                contents = await file.read(MAX_BYTES + 1)
            finally:
                await file.close()
            if not contents:
                raise HTTPException(400, "The upload is empty.")
            if len(contents) > MAX_BYTES:
                raise HTTPException(413, "The image exceeds the 12 MB limit.")
            job_id = store.create(len(contents))
            task = request.app.state.executor.submit(
                process, store, job_id, contents, request.app.state.reader
            )
        except Exception:
            slots.release()
            if job_id:
                store.fail(job_id, "intake", "The job could not be queued.")
            raise
        task.add_done_callback(lambda _: slots.release())
        return {"id": job_id, "status": "queued"}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: UUID):
        return require_job(job_id)

    @app.get("/api/jobs/{job_id}/preview")
    def preview(job_id: UUID):
        image = store.preview(job_id.hex)
        if image is None:
            raise HTTPException(404, "Preview not available")
        return Response(image, media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/jobs/{job_id}/audit")
    def audit(job_id: UUID):
        require_job(job_id)
        return store.events(job_id.hex)

    @app.get("/api/jobs/{job_id}/events")
    def events(request: Request, job_id: UUID, last_event_id: str | None = Header(None)):
        require_job(job_id)
        try:
            cursor = max(0, int(last_event_id or 0))
            if cursor > 2**63 - 1:
                raise ValueError
        except ValueError:
            raise HTTPException(400, "Invalid event cursor") from None

        async def stream():
            offset = cursor
            ticks = 0
            while not await request.is_disconnected():
                for event in await asyncio.to_thread(store.events, job_id.hex, offset):
                    offset = event["sequence"]
                    yield f"id: {offset}\ndata: {json.dumps(event)}\n\n"
                ticks += 1
                if ticks % 40 == 0:
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.25)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={
            "Cache-Control": "no-store", "X-Accel-Buffering": "no",
        })

    @app.post("/api/jobs/{job_id}/decision")
    def decide(job_id: UUID, body: Decision):
        require_job(job_id)
        try:
            return store.decide(job_id.hex, body.decision)
        except StateConflict as exc:
            raise HTTPException(409, str(exc)) from None

    return app


app = create_app()
