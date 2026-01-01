import os
import re
import signal
import sys
import time

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import APP_ID, BOOT_ID, EXPECTED_MIGRATION
from app.db import connect
from app.jobs import run_job
from app.runner import InProcessRunner, JobRunner

app = FastAPI(title=APP_ID)
runner: JobRunner = InProcessRunner(run_job)

NONCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class JobRequest(BaseModel):
    source_url: str = Field(pattern=r"^https?://", max_length=2000)


def iso(value):
    return value.isoformat() if value else None


@app.post("/jobs", status_code=202)
def create_job(payload: JobRequest):
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO jobs (source_url) VALUES (%s) RETURNING id", (payload.source_url,)
        ).fetchone()
    runner.submit(row[0])
    return {"id": row[0], "status": "queued"}


@app.get("/jobs/{job_id}")
def get_job(job_id: int):
    with connect() as conn:
        row = conn.execute(
            "SELECT id, source_url, status, result, error, created_at, started_at, finished_at "
            "FROM jobs WHERE id = %s",
            (job_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="job not found")
        beats = conn.execute(
            "SELECT at, boot_id, progress FROM heartbeats WHERE job_id = %s ORDER BY at", (job_id,)
        ).fetchall()
    return {
        "id": row[0],
        "source_url": row[1],
        "status": row[2],
        "result": row[3],
        "error": row[4],
        "heartbeats": [{"at": iso(at), "boot_id": boot, "progress": progress} for at, boot, progress in beats],
        "created_at": iso(row[5]),
        "started_at": iso(row[6]),
        "finished_at": iso(row[7]),
    }


def kill_process_group():
    try:
        os.killpg(os.getpgrp(), signal.SIGKILL)
    except OSError:
        pass
    os._exit(1)


def exit_web_process():
    time.sleep(0.2)
    print("exit-web requested: the process group of the web process is killed", file=sys.stderr, flush=True)
    kill_process_group()


@app.post("/test/exit-web", status_code=202)
def exit_web(background_tasks: BackgroundTasks):
    background_tasks.add_task(exit_web_process)
    return {"exiting": "web process"}


def check_database(nonce):
    with connect() as conn:
        conn.execute("SELECT 1")
        if nonce:
            conn.execute(
                "INSERT INTO health_probe (nonce) VALUES (%s) "
                "ON CONFLICT (nonce) DO UPDATE SET created_at = now()",
                (nonce,),
            )
            row = conn.execute("SELECT nonce FROM health_probe WHERE nonce = %s", (nonce,)).fetchone()
            if row is None:
                raise RuntimeError("nonce round trip failed")
    return "database reachable"


def check_migrations():
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = %s", (EXPECTED_MIGRATION,)
        ).fetchone()
    if row is None:
        raise RuntimeError(f"migration {EXPECTED_MIGRATION} not applied")
    return f"{EXPECTED_MIGRATION} applied"


@app.get("/health")
def health(nonce: str | None = None):
    if nonce is not None and not NONCE_PATTERN.match(nonce):
        return JSONResponse({"error": "invalid nonce"}, status_code=400)
    checks = {}
    for name, step in [("database", lambda: check_database(nonce)), ("migrations", check_migrations)]:
        try:
            checks[name] = {"ok": True, "detail": step()}
        except Exception as error:
            checks[name] = {"ok": False, "detail": f"{type(error).__name__}: {str(error)[:120]}"}
    healthy = all(item["ok"] for item in checks.values())
    body = {"app": APP_ID, "boot_id": BOOT_ID, "status": "ok" if healthy else "fail", "checks": checks, "nonce": nonce}
    return JSONResponse(body, status_code=200 if healthy else 503)
