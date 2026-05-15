from openni import openni2
import numpy as np
import cv2

openni2.initialize()
dev = openni2.Device.open_any()
print("✅ Device:", dev.get_device_info())

depth_stream = dev.create_depth_stream()
depth_stream.start()

print("Streaming depth... Press 'q' to quit")
while True:
    frame = depth_stream.read_frame()
    depth_data = np.frombuffer(frame.get_buffer_as_uint16(), dtype=np.uint16).reshape(frame.height, frame.width)
    
    # Display
    depth_norm = cv2.normalize(depth_data, None, 0, 255, cv2.NORM_MINMAX)
    depth_colormap = cv2.applyColorMap(depth_norm.astype(np.uint8), cv2.COLORMAP_JET)
    
    cv2.imshow("Astra Depth", depth_colormap)
    
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

depth_stream.stop()
openni2.unload()
cv2.destroyAllWindows()
