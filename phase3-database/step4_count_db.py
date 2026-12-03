#!/usr/bin/env python3
"""Step 4: RTSP -> detector -> tracker -> line-crossing counter -> PostgreSQL.

Same as step3, but every counted vehicle is also queued for an asynchronous
insert into the vehicle_counts table.
"""
import sys
from datetime import datetime, timezone

from pyservicemaker import Pipeline, BatchMetadataOperator, Probe

from db_writer import DbWriter

RTSP_URI = sys.argv[1] if len(sys.argv) > 1 else "rtsp://localhost:8554/traffic"
DS = "/opt/nvidia/deepstream/deepstream"
INFER_CONFIG = "/workspace/phase2-deepstream/config_infer_primary.txt"
TRACKER_LIB = f"{DS}/lib/libnvds_nvmultiobjecttracker.so"
TRACKER_CONFIG = f"{DS}/samples/configs/deepstream-app/config_tracker_NvDCF_perf.yml"

CAR_CLASS_ID = 0   # labels.txt: 0=car, 1=bicycle, 2=person, 3=road_sign
LINE_Y = 360       # counting line, in pixels (frame is 1280x720)

writer = DbWriter()


def on_count(event):
    """Called once per counted vehicle: print it and queue it for the DB."""
    print(
        f"COUNT id={event['vehicle_id']} direction={event['direction']} "
        f"total={event['total']}",
        flush=True,
    )
    writer.submit(event)


class LineCounter(BatchMetadataOperator):
    def __init__(self):
        super().__init__()
        self.last_y = {}      # tracker id -> centre y in previous frame
        self.counted = set()  # tracker ids already counted
        self.total = 0

    def handle_metadata(self, batch_meta):
        for frame_meta in batch_meta.frame_items:
            for obj in frame_meta.object_items:
                if obj.class_id != CAR_CLASS_ID:
                    continue
                vid = obj.object_id
                box = obj.rect_params
                cy = box.top + box.height / 2.0

                prev = self.last_y.get(vid)
                self.last_y[vid] = cy
                if prev is None or vid in self.counted:
                    continue

                direction = None
                if prev < LINE_Y <= cy:
                    direction = "down"
                elif prev > LINE_Y >= cy:
                    direction = "up"

                if direction:
                    self.counted.add(vid)
                    self.total += 1
                    on_count({
                        "vehicle_id": int(vid),
                        "direction": direction,
                        "color": "unknown",   # colour classifier comes later
                        "total": self.total,
                        "timestamp": datetime.now(timezone.utc),
                    })


writer.start()

pipeline = Pipeline("step4-count-db")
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
pipeline.attach("tracker", Probe("line_counter", LineCounter()))
pipeline.start().wait()
writer.flush()