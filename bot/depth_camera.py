"""Astra Pro depth camera capture for distance and 3D coordinates.

Integrates Orbbec Astra Pro's depth sensor with RGB camera.
Provides depth map retrieval and coordinate conversion.

On Jetson, install via:
  Option 1 (recommended): pip install pyorbbecsdk
  Option 2: pip install openni-python + udev rules for Astra USB

Off-Jetson (development): Falls back to mock depth data.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from .config import CONFIG

# Try to import depth SDKs in order of preference
HAS_ORBBECSDK_C = False
HAS_PYORBBECSDK = False
HAS_OPENNI = False

try:
    # Highest priority: OrbbecSDK C API via ctypes (most reliable on Jetson)
    from .depth_camera_orbbecsdk import DepthCamera as OrbBecSDKDepthCamera
    HAS_ORBBECSDK_C = True
except ImportError:
    pass

if not HAS_ORBBECSDK_C:
    try:
        # Fallback: Orbbec's official Python SDK (newer, better ARM support)
        import pyorbbecsdk as ob
        HAS_PYORBBECSDK = True
    except ImportError:
        pass

if not HAS_ORBBECSDK_C and not HAS_PYORBBECSDK:
    try:
        # Last resort: OpenNI2 (older but widely used)
        from openni import Device, InitializationException
        HAS_OPENNI = True
    except ImportError:
        pass


@dataclass
class DepthFrame:
    """Depth sensor capture result."""
    timestamp_ms: int
    depth_map: np.ndarray  # Shape (height, width), dtype uint16, mm units
    confidence_map: Optional[np.ndarray] = None  # Shape (height, width), dtype uint8
    frame_id: int = 0


@dataclass
class DepthPoint:
    """3D coordinate in camera space."""
    x_mm: float  # Horizontal offset from camera center (mm)
    y_mm: float  # Vertical offset from camera center (mm)
    z_mm: float  # Distance from camera (mm)
    confidence: int  # 0-255, where 255 is most confident


class DepthCamera:
    """Astra Pro depth sensor interface.

    Supports multiple backends:
    - pyorbbecsdk (recommended for Jetson)
    - OpenNI2 (fallback)
    - Mock mode (for development/testing)
    """

    def __init__(self, use_pyorbbecsdk: bool = True, use_openni: bool = True):
        """Initialize depth camera.

        Args:
            use_pyorbbecsdk: Try pyorbbecsdk first if available
            use_openni: Try OpenNI2 if pyorbbecsdk unavailable
        """
        self._mock = CONFIG.mock_hardware
        self._backend = None
        self._device = None
        self._depth_stream = None
        self._frame_count = 0
        self._start_time_ms = int(time.time() * 1000)

        # Camera intrinsics (typical Astra Pro values in pixels)
        # These should be calibrated per device for precise 3D coordinates
        self.fx = CONFIG.camera_width / 2  # Focal length x (pixels)
        self.fy = CONFIG.camera_height / 2  # Focal length y (pixels)
        self.cx = CONFIG.camera_width / 2  # Principal point x (pixels)
        self.cy = CONFIG.camera_height / 2  # Principal point y (pixels)

        if self._mock or (not HAS_ORBBECSDK_C and not HAS_PYORBBECSDK and not HAS_OPENNI):
            if not self._mock:
                print("⚠️  No depth SDK available, using mock mode")
            return

        # Try OrbbecSDK C API first (most reliable on Jetson)
        if HAS_ORBBECSDK_C:
            try:
                self._backend = "orbbecsdk_c"
                self._device = OrbBecSDKDepthCamera()
                if self._device._backend:
                    print("✓ Initialized depth camera with OrbbecSDK C API")
                    return
                else:
                    print("⚠️  OrbbecSDK C API initialized but in mock mode")
                    self._device = None
            except Exception as e:
                print(f"⚠️  OrbbecSDK C API failed: {e}, trying pyorbbecsdk...")
                self._device = None

        # Try pyorbbecsdk second (if OrbbecSDK C failed)
        if use_pyorbbecsdk and HAS_PYORBBECSDK and not self._device:
            try:
                self._backend = "pyorbbecsdk"
                self._init_pyorbbecsdk()
                print("✓ Initialized depth camera with pyorbbecsdk")
                return
            except Exception as e:
                print(f"⚠️  pyorbbecsdk init failed: {e}, trying OpenNI2...")
                self._backend = None
                self._device = None

        # Fallback to OpenNI2
        if use_openni and HAS_OPENNI:
            try:
                self._backend = "openni2"
                self._init_openni2()
                print("✓ Initialized depth camera with OpenNI2")
                return
            except Exception as e:
                print(f"⚠️  OpenNI2 init failed: {e}, using mock mode")
                self._backend = None
                self._device = None
                self._mock = True

    def _init_pyorbbecsdk(self):
        """Initialize using Orbbec's official SDK."""
        import pyorbbecsdk as ob

        # Initialize SDK (set logger if available)
        try:
            ob.set_logger_severity(ob.OBLogSeverity.OB_LOG_SEVERITY_INFO)
        except AttributeError:
            # Logger severity not available in this version
            pass

        # Create context and query devices
        ctx = ob.Context()
        device_list = ctx.query_devices()

        # Try to get first device - pyorbbecsdk API supports iteration
        device = None
        device_index = 0

        # Pattern 1: Try iteration (most common)
        try:
            for dev in device_list:
                device = dev
                break  # Get first device
            if device:
                print(f"  ✓ Got device via iteration (index {device_index})")
        except (TypeError, StopIteration):
            pass

        # Pattern 2: Try indexing if iteration didn't work
        if device is None:
            try:
                device = device_list[0]
                print(f"  ✓ Got device via indexing [0]")
            except (TypeError, IndexError):
                pass

        # Pattern 3: Try get_device_by_index method
        if device is None:
            try:
                device = device_list.get_device_by_index(0)
                print(f"  ✓ Got device via get_device_by_index(0)")
            except AttributeError:
                pass

        # If all patterns failed, raise error
        if device is None:
            raise RuntimeError(
                "Could not enumerate Astra devices. "
                "Check: (1) USB connection, (2) udev rules, (3) pyorbbecsdk installation"
            )

        self._device = device

        # Enable depth stream
        try:
            config = ob.StreamProfileFactory.create_stream_profile(
                ob.OBStreamType.OB_STREAM_DEPTH
            )
            self._device.start(config)
        except Exception as e:
            raise RuntimeError(f"Failed to start depth stream: {e}")

    def _init_openni2(self):
        """Initialize using OpenNI2."""
        # Initialize OpenNI2
        from openni import OpenNI
        OpenNI.initialize()

        # Open device
        self._device = Device.open_any()

        # Create depth stream
        self._depth_stream = self._device.create_depth_stream()
        self._depth_stream.start()

    def capture_depth(self) -> DepthFrame:
        """Capture one depth frame.

        Returns:
            DepthFrame with depth map (uint16, mm units)

        Raises:
            RuntimeError: Capture failed
        """
        if self._mock:
            return self._mock_depth_frame()

        if self._backend == "orbbecsdk_c":
            return self._capture_orbbecsdk_c()
        elif self._backend == "pyorbbecsdk":
            return self._capture_pyorbbecsdk()
        elif self._backend == "openni2":
            return self._capture_openni2()
        else:
            return self._mock_depth_frame()

    def _capture_orbbecsdk_c(self) -> DepthFrame:
        """Capture depth frame with OrbbecSDK C API."""
        try:
            frame = self._device.capture_depth()
            if frame is None:
                raise RuntimeError("No frame captured")

            self._frame_count += 1
            timestamp_ms = int(time.time() * 1000) - self._start_time_ms

            return DepthFrame(
                timestamp_ms=timestamp_ms,
                depth_map=frame.depth_map,
                frame_id=self._frame_count
            )
        except Exception as e:
            raise RuntimeError(f"OrbbecSDK C API capture failed: {e}")

    def _capture_pyorbbecsdk(self) -> DepthFrame:
        """Capture depth frame with pyorbbecsdk."""
        import pyorbbecsdk as ob

        try:
            frame = self._device.wait_for_frames(100)  # 100ms timeout
            if frame is None:
                raise RuntimeError("No frame captured (timeout)")

            depth_frame = frame.get_depth_frame()
            if depth_frame is None:
                raise RuntimeError("No depth frame in result")

            # Extract depth data as numpy array
            width = depth_frame.get_width()
            height = depth_frame.get_height()
            depth_data = depth_frame.get_data()
            depth_map = np.array(depth_data, dtype=np.uint16).reshape((height, width))

            self._frame_count += 1
            timestamp_ms = int(time.time() * 1000) - self._start_time_ms

            return DepthFrame(
                timestamp_ms=timestamp_ms,
                depth_map=depth_map,
                frame_id=self._frame_count
            )
        except Exception as e:
            raise RuntimeError(f"pyorbbecsdk capture failed: {e}")

    def _capture_openni2(self) -> DepthFrame:
        """Capture depth frame with OpenNI2."""
        try:
            frame = self._depth_stream.read_frame()
            if frame is None:
                raise RuntimeError("No frame captured")

            # Extract depth data
            depth_data = frame.get_buffer_as_uint16()
            height = frame.get_height()
            width = frame.get_width()
            depth_map = np.frombuffer(depth_data, dtype=np.uint16).reshape((height, width))

            self._frame_count += 1
            timestamp_ms = int(time.time() * 1000) - self._start_time_ms

            return DepthFrame(
                timestamp_ms=timestamp_ms,
                depth_map=depth_map,
                frame_id=self._frame_count
            )
        except Exception as e:
            raise RuntimeError(f"OpenNI2 capture failed: {e}")

    def get_depth_at_pixel(
        self,
        depth_map: np.ndarray,
        pixel_x: int,
        pixel_y: int
    ) -> Optional[int]:
        """Get depth value at specific pixel (mm).

        Args:
            depth_map: Depth frame from capture_depth()
            pixel_x: Horizontal pixel coordinate
            pixel_y: Vertical pixel coordinate

        Returns:
            Depth in millimeters, or None if invalid
        """
        height, width = depth_map.shape[:2]

        if not (0 <= pixel_x < width and 0 <= pixel_y < height):
            return None

        depth_mm = int(depth_map[pixel_y, pixel_x])
        return depth_mm if depth_mm > 0 else None  # 0 = invalid/no depth

    def pixel_to_3d(
        self,
        pixel_x: int,
        pixel_y: int,
        depth_mm: int
    ) -> DepthPoint:
        """Convert pixel coordinates + depth to 3D point in camera space.

        Using standard pinhole camera model:
            X = (x - cx) * Z / fx
            Y = (y - cy) * Z / fy
            Z = depth

        Args:
            pixel_x: Horizontal pixel coordinate
            pixel_y: Vertical pixel coordinate
            depth_mm: Depth in millimeters

        Returns:
            DepthPoint with 3D coordinates relative to camera
        """
        z_mm = float(depth_mm)
        x_mm = (pixel_x - self.cx) * z_mm / self.fx
        y_mm = (pixel_y - self.cy) * z_mm / self.fy

        return DepthPoint(
            x_mm=x_mm,
            y_mm=y_mm,
            z_mm=z_mm,
            confidence=255  # Mock confidence
        )

    def center_distance_mm(
        self,
        depth_map: np.ndarray
    ) -> Optional[int]:
        """Get distance to object at frame center.

        Args:
            depth_map: Depth frame from capture_depth()

        Returns:
            Distance in millimeters, or None if no valid depth
        """
        height, width = depth_map.shape[:2]
        center_x = width // 2
        center_y = height // 2
        return self.get_depth_at_pixel(depth_map, center_x, center_y)

    def close(self):
        """Clean up depth camera resources."""
        if self._backend == "pyorbbecsdk" and self._device:
            try:
                self._device.stop()
                self._device.close()
            except:
                pass
        elif self._backend == "openni2" and self._device:
            try:
                self._depth_stream.stop()
                self._device.close()
            except:
                pass

    def _mock_depth_frame(self) -> DepthFrame:
        """Generate mock depth frame for testing."""
        height, width = 480, 640

        # Create a simple gradient: closer in center, farther at edges
        y = np.linspace(-1, 1, height)
        x = np.linspace(-1, 1, width)
        xx, yy = np.meshgrid(x, y)
        distance_from_center = np.sqrt(xx**2 + yy**2)

        # Depth map: 500mm in center, up to 2000mm at edges
        depth_map = (500 + distance_from_center * 1500).astype(np.uint16)

        self._frame_count += 1
        timestamp_ms = int(time.time() * 1000) - self._start_time_ms

        return DepthFrame(
            timestamp_ms=timestamp_ms,
            depth_map=depth_map,
            frame_id=self._frame_count
        )
