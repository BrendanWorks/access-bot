import sys
import time
import cv2
import numpy as np

# Add Orbbec SDK to path
sys.path.append("/home/jetson/Downloads/OrbbecSDK_v1.10.35/SDK/lib")

try:
    from pyorbbecsdk import Context, Pipeline, Config, StreamType
except ImportError:
    print("pyorbbecsdk not installed yet. We'll install it next.")
    sys.exit(1)

context = Context()
pipeline = Pipeline(context)

config = Config()
config.enable_stream(StreamType.DEPTH, 640, 480, 30)
# config.enable_stream(StreamType.COLOR, 640, 480, 30)  # optional

pipeline.start(config)

print("✅ Streaming depth... Press Ctrl+C to stop")

try:
    for i in range(100):
        frames = pipeline.wait_for_frames(1000)
        depth_frame = frames.get_depth_frame()
        if depth_frame is not None:
            depth_data = depth_frame.get_data()
            depth_img = np.frombuffer(depth_data, dtype=np.uint16).reshape(
                depth_frame.get_height(), depth_frame.get_width()
            )
            
            print(f"Frame {i}: shape={depth_img.shape}, "
                  f"range={depth_img.min()}-{depth_img.max()} mm, "
                  f"avg={depth_img.mean():.0f} mm")
            
            # Optional: save one frame for inspection
            if i == 5:
                np.save("/tmp/depth_sample.npy", depth_img)
                print("Saved sample depth frame to /tmp/depth_sample.npy")
except KeyboardInterrupt:
    print("\nStopped by user")
finally:
    pipeline.stop()
    print("Pipeline stopped")
