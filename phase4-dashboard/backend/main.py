"""FastAPI backend: exposes vehicle_counts data from PostgreSQL to the React dashboard."""
import os

import psycopg2
from psycopg2.extras import RealDictCursor
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Vehicle Analytics API")

# Allow the React dev server to call this API from the browser
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def get_conn():
    """One short-lived connection per request. Settings come from env variables."""
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5433")),
        dbname=os.environ.get("DB_NAME", "vehicle_analytics"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ["DB_PASSWORD"],
        connect_timeout=5,
    )


@app.get("/api/summary")
def summary():
    """Total count, breakdown by colour and by direction."""
    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT COUNT(*) AS total FROM vehicle_counts")
        total = cur.fetchone()["total"]
        cur.execute("SELECT color, COUNT(*) AS count FROM vehicle_counts "
                    "GROUP BY color ORDER BY count DESC")
        by_color = cur.fetchall()
        cur.execute("SELECT direction, COUNT(*) AS count FROM vehicle_counts "
                    "GROUP BY direction")
        by_direction = cur.fetchall()
    return {"total": total, "by_color": by_color, "by_direction": by_direction}


@app.get("/api/latest")
def latest(limit: int = Query(20, ge=1, le=200)):
    """Most recent rows, newest first."""
    with get_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT id, vehicle_id, color, direction, counted_at "
                    "FROM vehicle_counts ORDER BY id DESC LIMIT %s", (limit,))
        rows = cur.fetchall()
    for r in rows:
        r["counted_at"] = r["counted_at"].isoformat()
    return rows