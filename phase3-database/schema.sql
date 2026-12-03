CREATE TABLE IF NOT EXISTS vehicle_counts (
    id          SERIAL PRIMARY KEY,
    vehicle_id  INTEGER NOT NULL,
    color       TEXT NOT NULL DEFAULT 'unknown',
    direction   TEXT NOT NULL,
    counted_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);