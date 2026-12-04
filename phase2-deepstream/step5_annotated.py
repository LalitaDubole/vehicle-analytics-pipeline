#!/usr/bin/env python3
"""Step 5: RTSP -> detect -> track -> count -> draw boxes (nvdsosd) -> encode -> RTSP out.

Usage: python3 step5_annotated.py [stage]
  track : infer + tracker + counter, no video output   (debug)
  osd   : + draw boxes, fakesink                        (debug)
  enc   : + H.264 encoder, fakesink                     (debug)
  full  : push annotated video to MediaMTX              (default)
"""
import sys
from datetime import datetime, timezone

sys.path.insert(0, "/workspace/phase3-database")
from db_writer import DbWriter  # noqa: E402

from pyservicemaker import Pipeline, BatchMetadataOperator, Probe  # noqa: E402

STAGE = sys.argv[1] if len(sys.argv) > 1 else "full"
RTSP_IN = "rtsp://localhost:8554/traffic"
RTSP_OUT = "rtsp://localhost:8554/annotated"
DS = "/opt/nvidia/deepstream/deepstream"
INFER_CONFIG = "/workspace/phase2-deepstream/config_infer_primary.txt"
TRACKER_LIB = f"{DS}/lib/libnvds_nvmultiobjecttracker.so"
TRACKER_CONFIG = f"{DS}/samples/configs/deepstream-app/config_tracker_NvDCF_perf.yml"

CAR_CLASS_ID = 0   # labels.txt: 0=car, 1=bicycle, 2=person, 3=road_sign
LINE_Y = 400       # counting line (pixels, frame is 1280x720)

writer = DbWriter()


class LineCounter(BatchMetadataOperator):
    """Counts each tracked car once when its box centre crosses LINE_Y."""

    def __init__(self):
        super().__init__()
        self.last_y = {}      # tracker id -> centre y in the previous frame
        self.counted = set()  # tracker ids already counted
        self.total = 0

    def handle_metadata(self, batch_meta):
        for frame_meta in batch_meta.frame_items:
            cars = 0
            for obj in frame_meta.object_items:
                if obj.class_id != CAR_CLASS_ID:
                    continue
                cars += 1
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
            if frame_meta.frame_number % 30 == 0:   # heartbeat: about once per second
                print(f"alive frame={frame_meta.frame_number} cars={cars}", flush=True)


writer.start()
print(f"STAGE = {STAGE}", flush=True)

pipeline = Pipeline("step5-annotated")
pipeline.add("nvurisrcbin", "src", {"uri": RTSP_IN, "select-rtp-protocol": 4})  # 4 = TCP
pipeline.add("nvstreammux", "mux", {"batch-size": 1, "width": 1280, "height": 720, "live-source": 1})
pipeline.add("nvinferbin", "infer", {"config-file-path": INFER_CONFIG})
pipeline.add("nvtracker", "tracker", {
    "ll-lib-file": TRACKER_LIB,
    "ll-config-file": TRACKER_CONFIG,
    "tracker-width": 640,
    "tracker-height": 384,
})

chain = ["mux", "infer", "tracker"]

if STAGE != "track":
    # nvdsosd needs RGBA frames, so convert + force the format before it
    pipeline.add("nvvideoconvert", "conv1")
    pipeline.add("capsfilter", "caps_rgba", {"caps": "video/x-raw(memory:NVMM),format=RGBA"})
    pipeline.add("nvdsosd", "osd", {"display-text": 1, "display-bbox": 1})
    chain += ["conv1", "caps_rgba", "osd"]

if STAGE in ("enc", "full"):
    pipeline.add("nvvideoconvert", "conv2")
    pipeline.add("capsfilter", "caps_nv12", {"caps": "video/x-raw(memory:NVMM),format=NV12"})
    pipeline.add("nvv4l2h264enc", "enc", {"bitrate": 2000000, "insert-sps-pps": True, "idrinterval": 25})
    pipeline.add("h264parse", "parse", {"config-interval": -1})
    chain += ["conv2", "caps_nv12", "enc", "parse"]

if STAGE == "full":
    pipeline.add("rtspclientsink", "sink", {"location": RTSP_OUT, "protocols": 4})
else:
    pipeline.add("fakesink", "sink")
chain.append("sink")

pipeline.link(("src", "mux"), ("", "sink_%u"))
pipeline.link(*chain)
pipeline.attach("tracker", Probe("line_counter", LineCounter()))
pipeline.start().wait()
writer.flush()