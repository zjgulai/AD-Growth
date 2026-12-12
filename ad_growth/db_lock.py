"""Shared re-entrant lock serializing DuckDB write transactions in single-worker FastAPI."""
import threading

DB_WRITE_LOCK = threading.RLock()
