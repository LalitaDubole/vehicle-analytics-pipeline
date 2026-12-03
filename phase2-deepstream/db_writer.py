"""Background PostgreSQL writer.

The video pipeline puts events into a queue (instant). A worker thread takes
events from the queue and inserts them, so the DB never slows down inference.
Connection settings come from environment variables (no password in code).
"""
import os
import queue
import threading
import time

import psycopg2

INSERT_SQL = (
    "INSERT INTO vehicle_counts (vehicle_id, color, direction, counted_at) "
    "VALUES (%s, %s, %s, %s)"
)


def connect():
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=os.environ.get("DB_NAME", "vehicle_analytics"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ["DB_PASSWORD"],
        connect_timeout=5,
    )


class DbWriter:
    def __init__(self, max_queue=1000):
        self.q = queue.Queue(maxsize=max_queue)
        self.conn = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def submit(self, event):
        """Called from the pipeline probe. Never blocks."""
        try:
            self.q.put_nowait(event)
        except queue.Full:
            print("WARN: DB queue full, event dropped", flush=True)

    def flush(self, timeout=10):
        """Wait (up to timeout seconds) until queued events are written."""
        end = time.time() + timeout
        while not self.q.empty() and time.time() < end:
            time.sleep(0.2)

    def _insert(self, event):
        while not self._stop.is_set():
            try:
                if self.conn is None:
                    self.conn = connect()
                    self.conn.autocommit = True
                with self.conn.cursor() as cur:
                    cur.execute(INSERT_SQL, (
                        event["vehicle_id"],
                        event["color"],
                        event["direction"],
                        event["timestamp"],
                    ))
                return
            except Exception as exc:  # DB down, bad password, etc. Retry.
                print(f"WARN: DB insert failed ({exc}); retrying in 2s", flush=True)
                try:
                    if self.conn is not None:
                        self.conn.close()
                except Exception:
                    pass
                self.conn = None
                time.sleep(2)

    def _run(self):
        while not self._stop.is_set():
            try:
                event = self.q.get(timeout=1)
            except queue.Empty:
                continue
            self._insert(event)