# dummy_data.py
# ─────────────────────────────────────────────────────────────────────────────
# ALL mock values live here. To wire real data, replace each function with
# one that reads from your actual hardware/model output.
# ─────────────────────────────────────────────────────────────────────────────

def get_system_status():
    """System health & connectivity.
    TODO: replace with actual robot connection status from robot_controller.py
    """
    return {
        "connected": True,
        "battery": 75,           # TODO: battery_monitor.level
        "wifi_ssid": "AccessBot-WiFi",  # TODO: wifi_manager.ssid
        "jetson_ok": True,       # TODO: jetson_health_check()
    }


def get_pipeline_state():
    """Current pipeline stage.
    TODO: replace with pipeline_manager.current_state
    State options: "idle" | "molmo7b" | "molmo2er" | "molmopoint" | "done" | "error"
    """
    return "molmo2er"


def get_pipeline_steps():
    """Three-stage inference pipeline with status.
    TODO: derive from pipeline_manager.steps instead of hardcoding
    Each step: label, role, state ("done"|"running"|"pending"), latency (str|None),
               output (str|None), conf (int|None)
    """
    return [
        {
            "label":   "MOLMO-7B",
            "role":    "Object Detection",
            "state":   "done",
            "latency": "1.2s",
            "output":  "Detected: Pill bottle on table, near center",
            "conf":    None,
        },
        {
            "label":   "MOLMO2-ER",
            "role":    "Grasp Planning",
            "state":   "running",
            "latency": None,
            "output":  "Recommended grasp: Top grip, vertical approach",
            "conf":    85,
        },
        {
            "label":   "MOLMOPOINT",
            "role":    "Point Prediction",
            "state":   "pending",
            "latency": None,
            "output":  None,
            "conf":    None,
        },
    ]


def get_stage_message(pipeline_state):
    """Status bar message & model name.
    TODO: keep this mapping, just change get_pipeline_state() above
    """
    return {
        "idle":        ("Ready to detect", None),
        "molmo7b":     ("detecting object…",          "Molmo-7B"),
        "molmo2er":    ("reasoning — grasp planning…", "Molmo2-ER"),
        "molmopoint":  ("predicting grasp point…",    "MolmoPoint"),
        "done":        ("Grasp ready",                 None),
        "error":       ("Error — see status panel",   None),
    }.get(pipeline_state, ("Ready", None))


def get_grasp_plan():
    """Grasp planning result from MolmoPoint.
    TODO: replace with last result from MolmoPoint inference
    point_x/y are pixel coords in the camera frame; conf is 0-100
    overlay_cx/cy are percentage positions (0-100) for SVG rendering
    """
    return {
        "available":   True,
        "approach":    "Vertical ↓",
        "grip_style":  "Top grip",
        "point_x":     1243,
        "point_y":     892,
        "depth_mm":    472,
        "conf":        85,
        # Percentage position on camera view for SVG overlay (0-100)
        "overlay_cx":  62,
        "overlay_cy":  54,
    }


def get_depth_stats():
    """Depth camera statistics.
    TODO: replace with depth_camera.get_stats()
    """
    return {
        "valid":   "8445 / 19200",
        "min":     "320 mm",
        "max":     "732 mm",
        "mean":    "472.9 mm",
        "median":  "477.0 mm",
        "stddev":  "90.4 mm",
        "range_min_mm": 320,
        "range_max_mm": 732,
    }


def get_detection_hint():
    """Inference result hint / feedback.
    TODO: replace with last inference result / error classifier
    hint_type: "warning" | "success" | "error" | "idle"
    """
    return {
        "hint_type": "warning",
        "title":     "Low confidence region",
        "body":      "Object partially occluded. Try moving camera 15–20cm closer.",
    }


def get_inference_progress():
    """Inference progress bar state.
    TODO: replace with pipeline_manager.progress (0-100) and eta
    """
    return {
        "progress_pct":        38,
        "seconds_remaining":   18,
    }


def get_camera_feed_url():
    """URL for live camera stream.
    TODO: change to "/api/camera/frame" when live camera is available
    """
    # Using a Pexels image as placeholder (pill bottles on shelf scene)
    return "https://images.pexels.com/photos/1571459/pexels-photo-1571459.jpeg?auto=compress&cs=tinysrgb&w=1400"


def get_depth_feed_url():
    """URL for live depth visualization.
    TODO: change to "/api/depth/frame" when live depth camera is available
    """
    # Using same placeholder with color shift to simulate depth
    return "https://images.pexels.com/photos/1571459/pexels-photo-1571459.jpeg?auto=compress&cs=tinysrgb&w=800"
