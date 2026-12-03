#!/usr/bin/env python3
"""Step 1: RTSP -> TrafficCamNet detector -> print car count per frame."""
import sys
from pyservicemaker import Pipeline, BatchMetadataOperator, Probe

RTSP_URI = sys.argv[1] if len(sys.argv) > 1 else "rtsp://localhost:8554/traffic"
CONFIG = "/workspace/phase2-deepstream/config_infer_primary.txt"
CAR_CLASS_ID = 0  # labels.txt: 0=car, 1=bicycle, 2=person, 3=road_sign


class CarCounter(BatchMetadataOperator):
    """Runs on every batch; counts cars in each frame."""

    def handle_metadata(self, batch_meta):
        for frame_meta in batch_meta.frame_items:
            cars = 0
            for obj in frame_meta.object_items:
                if obj.class_id == CAR_CLASS_ID:
                    cars += 1
            if frame_meta.frame_number % 10 == 0:
                print(f"frame={frame_meta.frame_number} cars={cars}", flush=True)


pipeline = Pipeline("step1-detect")
pipeline.add("nvurisrcbin", "src", {"uri": RTSP_URI})
pipeline.add("nvstreammux", "mux", {"batch-size": 1, "width": 1280, "height": 720, "live-source": 1})
pipeline.add("nvinferbin", "infer", {"config-file-path": CONFIG})
pipeline.add("fakesink", "sink")

pipeline.link(("src", "mux"), ("", "sink_%u")).link("mux", "infer", "sink")
pipeline.attach("infer", Probe("counter", CarCounter()))
pipeline.start().wait()