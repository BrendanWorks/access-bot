#!/usr/bin/env python3
"""Test depth camera independently (Astra Pro / OAK-D).

Usage:
    python3 depth_only.py

This validates the depth sensor before running full app.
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

from bot.depth_process import test_depth_camera

if __name__ == "__main__":
    test_depth_camera()
