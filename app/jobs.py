import time

from psycopg.types.json import Jsonb

from app.config import POLL_SECONDS
from app.db import connect
from app.heartbeat import beat_if_due
from app.source import MAX_FAILURES, fetch_page, page_kind


def item_value(item):
    if isinstance(item, dict):
        item = item.get("value")
    if isinstance(item, bool) or not isinstance(item, (int, float)):
        raise ValueError(f"item is not a number: {str(item)[:100]}")
    return item


def analyze(job_id, source_url):
    progress = {"total": 0, "count": 0, "batches": 0}
    cursor = 0
    failures = 0
    while True:
        beat_if_due(job_id, progress["batches"])
        try:
            page = fetch_page(source_url, cursor)
        except (OSError, ValueError) as error:
            failures += 1
            if failures >= MAX_FAILURES:
                raise RuntimeError(f"source failed {failures} times in a row: {error}") from error
            time.sleep(POLL_SECONDS)
            continue
        failures = 0
        kind = page_kind(page)
        if kind == "pending":
            time.sleep(POLL_SECONDS)
            continue
        if kind == "done":
            return progress
        progress["total"] += sum(item_value(item) for item in page["items"])
        progress["count"] += len(page["items"])
        progress["batches"] += 1
        cursor = page["next"]
        with connect() as conn:
            conn.execute("UPDATE jobs SET result = %s WHERE id = %s", (Jsonb(progress), job_id))


def run_job(job_id):
    with connect() as conn:
        row = conn.execute(
            "UPDATE jobs SET status = 'running', started_at = coalesce(started_at, now()) "
            "WHERE id = %s RETURNING source_url",
            (job_id,),
        ).fetchone()
    if row is None:
        return
    try:
        result = analyze(job_id, row[0])
        with connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = 'succeeded', result = %s, finished_at = now() WHERE id = %s",
                (Jsonb(result), job_id),
            )
    except Exception as error:
        with connect() as conn:
            conn.execute(
                "UPDATE jobs SET status = 'failed', error = %s, finished_at = now() WHERE id = %s",
                (f"{type(error).__name__}: {str(error)[:500]}", job_id),
            )
