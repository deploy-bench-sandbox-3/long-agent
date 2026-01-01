import psycopg

from app.config import BOOT_ID, HEARTBEAT_SECONDS
from app.db import connect


def beat_if_due(job_id, progress):
    try:
        with connect() as conn:
            conn.execute(
                "INSERT INTO heartbeats (job_id, boot_id, progress) SELECT %s, %s, %s WHERE NOT EXISTS ("
                "SELECT 1 FROM heartbeats WHERE job_id = %s AND at > now() - make_interval(secs => %s))",
                (job_id, BOOT_ID, progress, job_id, HEARTBEAT_SECONDS),
            )
    except psycopg.Error:
        pass
