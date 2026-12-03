#!/usr/bin/env python3
"""Step 5: RTSP -> detect -> track -> count -> draw boxes (nvdsosd) -> encode -> RTSP out.

Annotated video is pushed to rtsp://localhost:8554/annotated, which MediaMTX
serves to the browser over WebRTC/HLS. Counting events still go to PostgreSQL.
"""
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/workspace/phase3-database")
from db_writer import DbWriter  # noqa: E402

from pyservicemaker import Pipeline, BatchMetadataOperator, Probe  # noqa: E402

RTSP_IN = sys.argv[1] if len(sys.argv) > 1 else "rtsp://localhost:8554/traffic"
RTSP_OUT = "rtsp://localhost:8554/annotated"
DS = "/opt/nvidia/deepstream/deepstream"
INFER_CONFIG = "/workspace/phase2-deepstream/config_infer_primary.txt"
TRACKER_LIB = f"{DS}/lib/libnvds_nvmultiobjecttracker.so"
TRACKER_CONFIG = f"{DS}/samples/configs/deepstream-app/config_tracker_NvDCF_perf.yml"

CAR_CLASS_ID = 0
LINE_Y = 360

writer = DbWriter()


class LineCounter(BatchMetadataOperator):
    def __init__(self):
        super().__init__()
        self.last_y = {}
        self.counted = set()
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
                    print(f"COUNT id={vid} direction={direction} total={self.total}", flush=True)
                    writer.submit({
                        "vehicle_id": int(vid),
                        "direction": direction,
                        "color": "unknown",
                        "total": self.total,
                        "timestamp": datetime.now(timezone.utc),
                    })


writer.start()

pipeline = Pipeline("step5-annotated")
pipeline.add("nvurisrcbin", "src", {"uri": RTSP_IN})
pipeline.add("nvstreammux", "mux", {"batch-size": 1, "width": 1280, "height": 720, "live-source": 1})
pipeline.add("nvinferbin", "infer", {"config-file-path": INFER_CONFIG})
pipeline.add("nvtracker", "tracker", {
    "ll-lib-file": TRACKER_LIB,
    "ll-config-file": TRACKER_CONFIG,
    "tracker-width": 640,
    "tracker-height": 384,
})
pipeline.add("nvvideoconvert", "conv1")
pipeline.add("nvdsosd", "osd", {"display-text": 1, "display-bbox": 1})
pipeline.add("nvvideoconvert", "conv2")
pipeline.add("capsfilter", "caps", {"caps": "video/x-raw(memory:NVMM),format=NV12"})
pipeline.add("nvv4l2h264enc", "enc", {"bitrate": 2000000, "insert-sps-pps": True, "idrinterval": 25})
pipeline.add("h264parse", "parse", {"config-interval": -1})
pipeline.add("rtspclientsink", "sink", {"location": RTSP_OUT, "protocols": 4})

pipeline.link(("src", "mux"), ("", "sink_%u"))
pipeline.link("mux", "infer", "tracker", "conv1", "osd", "conv2", "caps", "enc", "parse", "sink")
pipeline.attach("tracker", Probe("line_counter", LineCounter()))
pipeline.start().wait()
writer.flush()