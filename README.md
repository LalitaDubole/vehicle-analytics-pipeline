# Real-Time Vehicle Analytics Pipeline

Detects vehicles in a live RTSP stream, tracks them with unique IDs, counts line crossings, stores every event in PostgreSQL and shows the results on a React dashboard.

```
MP4 -> FFmpeg -> MediaMTX (RTSP) -> DeepStream -> PostgreSQL -> FastAPI -> React dashboard
                       |                |
                       |                +--> annotated stream (boxes) -> MediaMTX -> WebRTC/HLS
                       +--> VLC / browser
```

## Status

| Part | Status |
|---|---|
| Phase 1: MediaMTX + FFmpeg RTSP ingestion | Done |
| Phase 2: detector (TrafficCamNet), tracker (NvDCF), line-crossing count | Done |
| Phase 2: colour classifier (secondary nvinfer) | In progress |
| Phase 3: PostgreSQL schema + asynchronous insert | Done |
| Phase 4: FastAPI backend + React dashboard | Done (basic) |
| Bonus: annotated live stream with bounding boxes | Done (stream), player in React in progress |

## Repository layout

```
mediamtx/              MediaMTX config (binary not included)
phase1-ingestion/      start_stream.bat  (loops an MP4 to rtsp://localhost:8554/traffic)
phase2-deepstream/     Dockerfile, run_container.sh, nvinfer config, step1..step5 pipelines
phase3-database/       schema.sql, db_writer.py (queue + background thread)
phase4-dashboard/
  backend/             FastAPI app (main.py, requirements.txt)
  frontend/            React (Vite) dashboard
```

## Tested environment

- Windows 11, NVIDIA GTX 1650 (4 GB), driver 621.47, 8 GB RAM
- WSL2 (Ubuntu 24.04) + Docker + NVIDIA Container Toolkit
- NVIDIA DeepStream 9.2 (`ghcr.io/nvidia/deepstream:9.2-samples-multiarch`)
- PostgreSQL 19 (port 5433 on this machine), Python 3, Node.js LTS

DeepStream needs Linux and an NVIDIA GPU. On Windows it runs through WSL2.

## Prerequisites

1. **MediaMTX**: download from https://github.com/bluenviron/mediamtx/releases, extract into `mediamtx/`.
2. **FFmpeg**: `winget install "FFmpeg (Essentials Build)"`.
3. **PostgreSQL**: install, remember the `postgres` password and port.
4. **Node.js LTS** and **Python 3** on Windows.
5. **WSL2 + Docker + NVIDIA Container Toolkit**, then build the image:
   ```bash
   cd phase2-deepstream
   sudo docker build -t ds-vehicle .
   ```
6. **Traffic video**: put an MP4 in `traffic/` (not included in the repo). Re-encode it so browsers and the decoder handle it well:
   ```
   ffmpeg -i input.mp4 -vf scale=1280:720,fps=30 -c:v libx264 -preset veryfast -crf 23 -maxrate 3M -bufsize 6M -profile:v main -bf 0 -g 30 -x264-params repeat-headers=1 -pix_fmt yuv420p -an traffic/traffic_ok.mp4
   ```
   `start_stream.bat` reads `traffic/traffic_ok.mp4`.

## Database setup

```sql
CREATE DATABASE vehicle_analytics;
\c vehicle_analytics
-- then run phase3-database/schema.sql
```

Table `vehicle_counts`: `id, vehicle_id, color, direction, counted_at`.

## Run (order matters)

**1. MediaMTX** (Windows): run `mediamtx/mediamtx.exe` and keep the window open.

**2. Stream** (Windows): run `phase1-ingestion/start_stream.bat`. Check it in VLC: `rtsp://localhost:8554/traffic`.

**3. DeepStream** (WSL Ubuntu):
```bash
bash /mnt/d/Real-Time-Vehicle-Analytics-Pipeline/phase2-deepstream/run_container.sh
# inside the container:
export DB_PORT=5433
export DB_PASSWORD='<your password>'
cd /workspace/phase2-deepstream
python3 step5_annotated.py
```
The annotated stream is available at `http://localhost:8889/annotated` (WebRTC) and `http://localhost:8888/annotated` (HLS).

**4. Backend** (Windows):
```
cd phase4-dashboard\backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
set DB_PASSWORD=<your password>
python -m uvicorn main:app --reload --port 8000
```
Endpoints: `/api/summary`, `/api/latest?limit=15`.

**5. Frontend** (Windows):
```
cd phase4-dashboard\frontend
npm install
npm run dev
```
Open http://localhost:5173. The dashboard polls the API every 2 seconds.

Never commit passwords. They are read from the `DB_PASSWORD` environment variable.

## Pipeline details

- **Source / batching**: `nvurisrcbin` (RTSP over TCP) -> `nvstreammux` (1280x720, live source).
- **Primary detector**: `nvinfer` with TrafficCamNet (`config_infer_primary.txt`, batch size 1, FP16). Only the `car` class is counted.
- **Tracker**: `nvtracker` with NvDCF (`config_tracker_NvDCF_perf.yml`). Every vehicle gets a unique ID.
- **Line crossing**: custom probe logic. The centre of each box is compared with the previous frame against `LINE_Y`. A set of already-counted tracker IDs guarantees each vehicle is counted once. Direction is `up` or `down`.
- **Asynchronous DB writes**: the probe only puts an event in a queue. A background thread (`db_writer.py`) inserts into PostgreSQL and retries if the DB is down, so inference never waits for the database.
- **Annotated output**: `nvvideoconvert` -> RGBA caps -> `nvdsosd` -> NV12 -> `nvv4l2h264enc` -> `rtspclientsink` to MediaMTX.
- **Python API**: DeepStream's `pyds` bindings are deprecated, so the pipelines use `pyservicemaker`.

## Known limitations

- Colour is currently stored as `unknown`; the secondary colour classifier is being added.
- The sample video is short and loops, so totals include the same vehicles repeatedly. Use a longer video for realistic numbers.
- Counts have not been verified against a manual count yet.
- In dense traffic the tracker can assign a new ID to the same vehicle.

## Notes

- Large or generated files (videos, TensorRT `.engine`, `venv`, `node_modules`) are git-ignored.
- The first run builds the TensorRT engine and can take a few minutes; later runs start in seconds.
