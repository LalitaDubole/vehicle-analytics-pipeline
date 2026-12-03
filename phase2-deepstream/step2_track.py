#!/usr/bin/env python3
"""Step 2: RTSP -> detector -> tracker -> print car IDs per frame."""
import sys
from pyservicemaker import Pipeline, BatchMetadataOperator, Probe

RTSP_URI = sys.argv[1] if len(sys.argv) > 1 else "rtsp://localhost:8554/traffic"
DS = "/opt/nvidia/deepstream/deepstream"
INFER_CONFIG = "/workspace/phase2-deepstream/config_infer_primary.txt"
TRACKER_LIB = f"{DS}/lib/libnvds_nvmultiobjecttracker.so"
TRACKER_CONFIG = f"{DS}/samples/configs/deepstream-app/config_tracker_NvDCF_perf.yml"
CAR_CLASS_ID = 0  # labels.txt: 0=car, 1=bicycle, 2=person, 3=road_sign


class TrackPrinter(BatchMetadataOperator):
    """Runs after the tracker; prints the tracker ID of every car."""

    def handle_metadata(self, batch_meta):
        for frame_meta in batch_meta.frame_items:
            if frame_meta.frame_number % 10 != 0:
                continue
            ids = []
            for obj in frame_meta.object_items:
                if obj.class_id == CAR_CLASS_ID:
                    ids.append(obj.object_id)
            print(f"frame={frame_meta.frame_number} cars={len(ids)} ids={sorted(ids)}", flush=True)


pipeline = Pipeline("step2-track")
pipeline.add("nvurisrcbin", "src", {"uri": RTSP_URI})
pipeline.add("nvstreammux", "mux", {"batch-size": 1, "width": 1280, "height": 720, "live-source": 1})
pipeline.add("nvinferbin", "infer", {"config-file-path": INFER_CONFIG})
pipeline.add("nvtracker", "tracker", {
    "ll-lib-file": TRACKER_LIB,
    "ll-config-file": TRACKER_CONFIG,
    "tracker-width": 640,
    "tracker-height": 384,
})
pipeline.add("fakesink", "sink")

pipeline.link(("src", "mux"), ("", "sink_%u")).link("mux", "infer", "tracker", "sink")
pipeline.attach("tracker", Probe("track_printer", TrackPrinter()))
pipeline.start().wait()