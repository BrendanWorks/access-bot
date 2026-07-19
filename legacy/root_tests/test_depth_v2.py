import os
import time
import numpy as np

os.environ["LD_LIBRARY_PATH"] = "/home/jetson/Downloads/OrbbecSDK_v1.10.35/SDK/lib:" + os.environ.get("LD_LIBRARY_PATH", "")

from pyorbbecsdk2 import Context, Pipeline, Config, StreamType

context = Context()
pipeline = Pipeline(context)

config = Config()
config.enable_stream(StreamType.DEPTH, 640, 480, 30)

print("Starting pipeline...")
pipeline.start(config)

print("✅ Depth streaming (V2) - Ctrl+C to stop")

try:
    for i in range(30):
        frames = pipeline.wait_for_frames(1000)
        if frames:
            depth_frame = frames.get_depth_frame()
            if depth_frame:
                h = depth_frame.height
                w = depth_frame.width
                depth_data = np.frombuffer(depth_frame.data, dtype=np.uint16).reshape(h, w)
                
                print(f"Frame {i:2d} | {h}x{w} | Depth: {depth_data.min():4d} - {depth_data.max():4d} mm | Avg: {depth_data.mean():.0f} mm")
except KeyboardInterrupt:
    print("\nStopped by user")
finally:
    pipeline.stop()
    print("Pipeline stopped.")
