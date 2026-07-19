import os
import time
import numpy as np

os.environ["LD_LIBRARY_PATH"] = "/home/jetson/Downloads/OrbbecSDK_v1.10.35/SDK/lib:" + os.environ.get("LD_LIBRARY_PATH", "")

from pyorbbecsdk import Context, Pipeline, Config, OBStreamType, OBFormat

context = Context()
device_list = context.query_devices()
device = device_list.get_device(0) if device_list.get_device_count() > 0 else None

print(f"✅ Found device: {device.get_device_info().get_name() if device else 'None'}")

pipeline = Pipeline(device)   # Pass the device

config = Config()
config.enable_stream(OBStreamType.DEPTH, 640, 480, 30, OBFormat.Y16)

print("🚀 Starting depth stream...")
pipeline.start(config)

print("✅ Streaming! (Ctrl+C to stop)")

try:
    for i in range(50):
        frames = pipeline.wait_for_frames(1200)
        if frames:
            depth_frame = frames.get_depth_frame()
            if depth_frame:
                h, w = depth_frame.height, depth_frame.width
                depth_data = np.frombuffer(depth_frame.data, dtype=np.uint16).reshape(h, w)
                
                print(f"Frame {i:2d} | {h}x{w} | Min:{depth_data.min():4d} Max:{depth_data.max():4d} Avg:{depth_data.mean():.0f} mm")
except KeyboardInterrupt:
    print("\n🛑 Stopped")
except Exception as e:
    print("Error:", e)
finally:
    pipeline.stop()
    print("Pipeline stopped.")
