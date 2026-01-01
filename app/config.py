import os
import secrets

APP_ID = "long-agent"
EXPECTED_MIGRATION = "001_initial"
BOOT_ID = secrets.token_hex(8)

DATABASE_URL = os.environ.get("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/postgres")
HEARTBEAT_SECONDS = float(os.environ.get("HEARTBEAT_SECONDS", "30"))
POLL_SECONDS = float(os.environ.get("POLL_SECONDS", "5"))
