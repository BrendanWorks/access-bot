"""OrbbecSDK C API wrapper for Astra Pro depth camera using ctypes.

Uses the native OrbbecSDK C library at ~/OrbbecSDK/lib/arm64/libOrbbecSDK.so
to initialize and stream depth frames, bypassing the broken pyorbbecsdk Python wrapper.

Usage:
    from bot.depth_camera_orbbecsdk import DepthCamera, DepthFrame
    depth_cam = DepthCamera()
    frame = depth_cam.capture_depth()
    if frame:
        print(f"Depth: {frame.depth_map.shape}, range: {frame.depth_map.min()}-{frame.depth_map.max()}mm")
"""

import ctypes
import numpy as np
import logging
from pathlib import Path
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Load the OrbbecSDK C library
SDK_LIB_PATH = Path.home() / "OrbbecSDK" / "lib" / "arm64" / "libOrbbecSDK.so"

try:
    _lib = ctypes.CDLL(str(SDK_LIB_PATH), use_errno=True)
    logger.info(f"✓ Loaded OrbbecSDK from {SDK_LIB_PATH}")
except OSError as e:
    logger.error(f"❌ Failed to load OrbbecSDK: {e}")
    _lib = None


# Define opaque pointer types
class _ObContext(ctypes.Structure):
    pass


class _ObPipeline(ctypes.Structure):
    pass


class _ObConfig(ctypes.Structure):
    pass


class _ObFrameSet(ctypes.Structure):
    pass


class _ObFrame(ctypes.Structure):
    pass


class _ObError(ctypes.Structure):
    pass


ob_context_p = ctypes.POINTER(_ObContext)
ob_pipeline_p = ctypes.POINTER(_ObPipeline)
ob_config_p = ctypes.POINTER(_ObConfig)
ob_frameset_p = ctypes.POINTER(_ObFrameSet)
ob_frame_p = ctypes.POINTER(_ObFrame)
ob_error_pp = ctypes.POINTER(ctypes.POINTER(_ObError))


# C API function signatures
def _setup_ctypes():
    """Setup ctypes function signatures for the C API."""
    if not _lib:
        return

    # Context creation
    _lib.ob_create_context.argtypes = [ob_error_pp]
    _lib.ob_create_context.restype = ob_context_p

    _lib.ob_delete_context.argtypes = [ob_context_p, ob_error_pp]
    _lib.ob_delete_context.restype = None

    # Device list
    _lib.ob_context_query_devices.argtypes = [ob_context_p, ob_error_pp]
    _lib.ob_context_query_devices.restype = ctypes.c_void_p  # ob_device_list

    _lib.ob_delete_device_list.argtypes = [ctypes.c_void_p, ob_error_pp]
    _lib.ob_delete_device_list.restype = None

    _lib.ob_device_list_device_count.argtypes = [ctypes.c_void_p, ob_error_pp]
    _lib.ob_device_list_device_count.restype = ctypes.c_uint32

    _lib.ob_device_list_get_device.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ob_error_pp]
    _lib.ob_device_list_get_device.restype = ctypes.c_void_p  # ob_device

    _lib.ob_delete_device.argtypes = [ctypes.c_void_p, ob_error_pp]
    _lib.ob_delete_device.restype = None

    # Pipeline
    _lib.ob_create_pipeline_with_device.argtypes = [ctypes.c_void_p, ob_error_pp]
    _lib.ob_create_pipeline_with_device.restype = ob_pipeline_p

    _lib.ob_delete_pipeline.argtypes = [ob_pipeline_p, ob_error_pp]
    _lib.ob_delete_pipeline.restype = None

    # Config
    _lib.ob_create_config.argtypes = [ob_error_pp]
    _lib.ob_create_config.restype = ob_config_p

    _lib.ob_delete_config.argtypes = [ob_config_p, ob_error_pp]
    _lib.ob_delete_config.restype = None

    # Enable streams (stream_type is int, format is int)
    _lib.ob_config_enable_video_stream.argtypes = [
        ob_config_p,
        ctypes.c_int,  # stream_type (OB_STREAM_DEPTH = 0)
        ctypes.c_int,  # format
        ctypes.c_int,  # width
        ctypes.c_int,  # height
        ctypes.c_int,  # fps
        ob_error_pp,
    ]
    _lib.ob_config_enable_video_stream.restype = None

    # Pipeline start/stop
    _lib.ob_pipeline_start_with_config.argtypes = [ob_pipeline_p, ob_config_p, ob_error_pp]
    _lib.ob_pipeline_start_with_config.restype = None

    _lib.ob_pipeline_stop.argtypes = [ob_pipeline_p, ob_error_pp]
    _lib.ob_pipeline_stop.restype = None

    # Wait for frames
    _lib.ob_pipeline_wait_for_frames.argtypes = [ob_pipeline_p, ctypes.c_uint32, ob_error_pp]
    _lib.ob_pipeline_wait_for_frames.restype = ob_frameset_p

    # FrameSet
    _lib.ob_delete_frame_set.argtypes = [ob_frameset_p, ob_error_pp]
    _lib.ob_delete_frame_set.restype = None

    _lib.ob_frameset_depth_frame.argtypes = [ob_frameset_p, ob_error_pp]
    _lib.ob_frameset_depth_frame.restype = ob_frame_p

    # Frame data access
    _lib.ob_frame_get_data.argtypes = [ob_frame_p, ob_error_pp]
    _lib.ob_frame_get_data.restype = ctypes.c_void_p

    _lib.ob_frame_get_width.argtypes = [ob_frame_p, ob_error_pp]
    _lib.ob_frame_get_width.restype = ctypes.c_uint32

    _lib.ob_frame_get_height.argtypes = [ob_frame_p, ob_error_pp]
    _lib.ob_frame_get_height.restype = ctypes.c_uint32

    _lib.ob_frame_get_data_size.argtypes = [ob_frame_p, ob_error_pp]
    _lib.ob_frame_get_data_size.restype = ctypes.c_uint32

    # Error handling
    _lib.ob_delete_error.argtypes = [ctypes.POINTER(_ObError), ob_error_pp]
    _lib.ob_delete_error.restype = None


_setup_ctypes()

# Stream type enum
OB_STREAM_DEPTH = 0

# Format enum
OB_FORMAT_Y16 = 19


def _check_error(error_p):
    """Check if an error occurred and raise if so."""
    if error_p and error_p.contents:
        # Try to extract error message if possible
        logger.error(f"OrbbecSDK error: {error_p.contents}")
        if _lib:
            _lib.ob_delete_error(error_p, None)
        raise RuntimeError("OrbbecSDK C API call failed")


@dataclass
class DepthFrame:
    """Depth frame data from Astra Pro."""

    depth_map: np.ndarray  # uint16 (640x480), values in mm
    frame_id: int
    timestamp_ms: int


class DepthCamera:
    """Astra Pro depth camera using OrbbecSDK C API."""

    def __init__(self):
        """Initialize depth camera via OrbbecSDK C API."""
        self._backend = None
        self._context = None
        self._device = None
        self._pipeline = None
        self._config = None
        self._frame_count = 0

        if not _lib:
            logger.warning("⚠️  OrbbecSDK library not loaded, depth camera in mock mode")
            self._backend = None
            return

        try:
            # Create context
            error = ctypes.POINTER(_ObError)()
            self._context = _lib.ob_create_context(ctypes.byref(error))
            if error:
                _check_error(error)

            logger.info("✓ Context created")

            # Query devices
            device_list = _lib.ob_context_query_devices(self._context, ctypes.byref(error))
            if error:
                _check_error(error)

            device_count = _lib.ob_device_list_device_count(device_list, ctypes.byref(error))
            if error:
                _check_error(error)

            if device_count == 0:
                raise RuntimeError("No Astra Pro devices found")

            logger.info(f"✓ Found {device_count} device(s)")

            # Get first device
            self._device = _lib.ob_device_list_get_device(device_list, 0, ctypes.byref(error))
            if error:
                _check_error(error)

            logger.info("✓ Device acquired")

            # Delete device list
            _lib.ob_delete_device_list(device_list, ctypes.byref(error))

            # Create pipeline with device
            self._pipeline = _lib.ob_create_pipeline_with_device(self._device, ctypes.byref(error))
            if error:
                _check_error(error)

            logger.info("✓ Pipeline created")

            # Create config and enable depth stream
            self._config = _lib.ob_create_config(ctypes.byref(error))
            if error:
                _check_error(error)

            _lib.ob_config_enable_video_stream(
                self._config, OB_STREAM_DEPTH, OB_FORMAT_Y16, 640, 480, 30, ctypes.byref(error)
            )
            if error:
                _check_error(error)

            logger.info("✓ Depth stream configured")

            # Start pipeline
            _lib.ob_pipeline_start_with_config(self._pipeline, self._config, ctypes.byref(error))
            if error:
                _check_error(error)

            logger.info("✓ Pipeline started")

            self._backend = "orbbecsdk"
            logger.info("✓ Depth camera initialized: orbbecsdk")

        except Exception as e:
            logger.error(f"❌ Depth camera init failed: {e}")
            self.close()
            self._backend = None

    def capture_depth(self) -> DepthFrame | None:
        """Capture a depth frame.

        Returns:
            DepthFrame with depth_map (numpy uint16 array) or None if unavailable
        """
        if not self._backend or not self._pipeline or not _lib:
            return None

        try:
            error = ctypes.POINTER(_ObError)()

            # Wait for frames (100ms timeout)
            frameset = _lib.ob_pipeline_wait_for_frames(self._pipeline, 100, ctypes.byref(error))
            if error:
                _check_error(error)

            if not frameset:
                return None

            # Get depth frame
            depth_frame = _lib.ob_frameset_depth_frame(frameset, ctypes.byref(error))
            if error:
                _check_error(error)

            if not depth_frame:
                _lib.ob_delete_frame_set(frameset, ctypes.byref(error))
                return None

            # Extract frame data
            width = _lib.ob_frame_get_width(depth_frame, ctypes.byref(error))
            height = _lib.ob_frame_get_height(depth_frame, ctypes.byref(error))
            data_size = _lib.ob_frame_get_data_size(depth_frame, ctypes.byref(error))
            data_ptr = _lib.ob_frame_get_data(depth_frame, ctypes.byref(error))

            if error:
                _check_error(error)

            # Copy data to numpy array
            data_array = ctypes.cast(data_ptr, ctypes.POINTER(ctypes.c_uint16 * (data_size // 2))).contents
            depth_map = np.ctypeslib.as_array(data_array).copy().reshape(height, width)

            # Cleanup
            _lib.ob_delete_frame_set(frameset, ctypes.byref(error))

            self._frame_count += 1
            return DepthFrame(depth_map=depth_map, frame_id=self._frame_count, timestamp_ms=0)

        except Exception as e:
            logger.error(f"❌ Depth capture error: {e}")
            return None

    def close(self):
        """Clean up resources."""
        error = ctypes.POINTER(_ObError)()

        if self._pipeline and _lib:
            _lib.ob_pipeline_stop(self._pipeline, ctypes.byref(error))
            _lib.ob_delete_pipeline(self._pipeline, ctypes.byref(error))
            self._pipeline = None

        if self._config and _lib:
            _lib.ob_delete_config(self._config, ctypes.byref(error))
            self._config = None

        if self._device and _lib:
            _lib.ob_delete_device(self._device, ctypes.byref(error))
            self._device = None

        if self._context and _lib:
            _lib.ob_delete_context(self._context, ctypes.byref(error))
            self._context = None

        logger.info("📡 Depth camera closed")
