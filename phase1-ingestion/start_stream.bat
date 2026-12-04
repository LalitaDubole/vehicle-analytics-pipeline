@echo off
REM Phase 1: loop an MP4 as a live RTSP stream into MediaMTX
cd /d %~dp0
ffmpeg -re -stream_loop -1 -i ..\traffic\traffic_ok.mp4 -c copy -rtsp_transport tcp -f rtsp rtsp://localhost:8554/traffic