import cv2

# Try both video devices
for i in [0, 1]:
    cap = cv2.VideoCapture(i)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    print(f"Device {i}:", cap.isOpened(), "- Backend:", cap.getBackendName())
    
    ret, frame = cap.read()
    if ret:
        print(f"  Frame shape: {frame.shape}")
        cv2.imshow(f"Camera {i}", frame)
    cap.release()

print("Press 'q' to close windows")
cv2.waitKey(0)
cv2.destroyAllWindows()
