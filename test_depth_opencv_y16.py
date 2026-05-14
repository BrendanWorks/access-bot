import cv2
import numpy as np
import time

print("Trying to get depth from /dev/video1 (Y16 format)...")

cap = cv2.VideoCapture(1)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc('Y', '1', '6', ' '))  # Important for depth

print("Opened:", cap.isOpened())

for i in range(30):
    ret, frame = cap.read()
    if ret:
        print(f"Frame {i}: shape={frame.shape}, dtype={frame.dtype}, min={frame.min() if frame.size > 0 else 0}, max={frame.max() if frame.size > 0 else 0}")
        if frame.dtype == np.uint16 or len(frame.shape) == 2:
            print("   → This looks like valid DEPTH data!")
    else:
        print("No frame")
    time.sleep(0.1)

cap.release()
