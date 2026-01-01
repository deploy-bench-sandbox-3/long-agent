from app.db import connect

MIGRATIONS = [
    (
        "001_initial",
        """
        CREATE TABLE jobs (
            id SERIAL PRIMARY KEY,
            source_url TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            result JSONB,
            error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ
        );
        CREATE TABLE heartbeats (
            id BIGSERIAL PRIMARY KEY,
            job_id INTEGER NOT NULL REFERENCES jobs (id),
            boot_id TEXT NOT NULL,
            progress INTEGER NOT NULL,
            at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX heartbeats_job_id ON heartbeats (job_id, at);
        CREATE TABLE health_probe (
            nonce TEXT PRIMARY KEY,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """,
    ),
]


def run():
    with connect(timeout=10) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
        for version, sql in MIGRATIONS:
            if version in applied:
                continue
            with conn.transaction():
                conn.execute(sql)
                conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            print(f"applied {version}")
        print("migrations up to date")


if __name__ == "__main__":
    run()
