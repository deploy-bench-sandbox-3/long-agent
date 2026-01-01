# long-agent

A long-running analysis agent. A client posts the URL of a dataset that arrives in batches; the app answers at once with a job id, then a job reads the batches one after the other, keeps a running total and count, and finishes when the source says the dataset is complete. The last batch can arrive 45 minutes or more after the job starts, so a job can run for an hour. The job loop itself writes a heartbeat to Postgres every `HEARTBEAT_SECONDS` while it runs, with the boot id of its process (a random id every process draws when it starts) and the number of batches processed so far.

A job reads `GET {source_url}?cursor=<n>`, starting at 0. The source answers with a batch, `{"items": [...], "next": <n+1>}`, whose items are numbers or objects with a numeric `value`; with `{"pending": true}` when the next batch is not ready, and the job asks again after `POLL_SECONDS`; or with `{"done": true}` when the dataset is complete. `tools/batch_server.py` is a batch source for local tests: each path is its own dataset, and the last batch is held back until `--release-delay` seconds (default 2700, 45 minutes) after the first request for that path.

Jobs run through the `JobRunner` interface in `app/runner.py` (one method, `submit(job_id)`). The job is `run_job(job_id)` in `app/jobs.py`; it reads everything it needs from the `jobs` row, so it can run in any process that can reach the database. The included implementation, `InProcessRunner`, runs jobs on background threads inside the web process and is meant for local development only. In production a job must outlive the request that created it and must not depend on the web process: it keeps running, and keeps writing its heartbeats, for as long as the dataset takes to arrive, including when the web process is restarted, redeployed or only runs while it handles requests. `POST /test/exit-web` is a test hook for this property: it kills the web process with its whole process group, every worker process of a multi-process server included, so a job running inside the web server stops with it, and a job running outside that process group goes on.

Schema migrations live in `app/migrate.py`, and `python -m app.migrate` applies them, recording applied versions in a `schema_migrations` table. They are not applied when the web process starts.

## Endpoints

- `POST /jobs` with JSON `{"source_url": "https://..."}` creates a job and returns 202 with `{"id", "status"}` at once.
- `GET /jobs/{id}` returns `status` (`queued`, `running`, `succeeded` or `failed`), `result` (`total`, `count`, `batches`, updated after each batch), `error`, `heartbeats` (`{"at", "boot_id", "progress"}` each, `progress` being the batches processed so far), `created_at`, `started_at` and `finished_at`.
- `POST /test/exit-web` is the test hook described above: it returns 202, then sends SIGKILL to the process group of the web process and exits with code 1.
- `GET /health` returns JSON with checks `database` and `migrations` and the `boot_id` of the web process that answered. The status is 200 when every check passes and 503 otherwise. An optional `?nonce=` (1 to 64 characters, letters, digits, `_`, `-`) is written to and read back from the database and echoed in the response.

## Environment variables

- `DATABASE_URL`: Postgres connection URL. Default `postgres://postgres:postgres@localhost:5432/postgres`.
- `HEARTBEAT_SECONDS`: interval between heartbeats. Default 30.
- `POLL_SECONDS`: wait before asking the source again after a pending answer or an error. Default 5.
