#!/usr/bin/env python3
"""Test RGB camera independently (IMX219 via GStreamer).

Usage:
    python3 rgb_only.py

This validates the GStreamer pipeline before running full app.
"""

import sys
from pathlib import Path

# Add bot package to path
sys.path.insert(0, str(Path(__file__).parent))

import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from bot.camera_process import test_rgb_camera

if __name__ == "__main__":
    test_rgb_camera()
