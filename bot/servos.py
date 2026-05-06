"""Pan-tilt servo control via PCA9685 over I2C."""

from __future__ import annotations

import time

from .config import CONFIG

try:
    from adafruit_servokit import ServoKit  # type: ignore
    HAS_SERVOKIT = True
except ImportError:
    HAS_SERVOKIT = False


class PanTilt:
    def __init__(self):
        self._mock = CONFIG.mock_hardware or not HAS_SERVOKIT
        self._kit = None
        self._pan = CONFIG.pan_center_angle
        self._tilt = CONFIG.tilt_center_angle
        if not self._mock:
            self._kit = ServoKit(channels=16, address=CONFIG.pca9685_address)
            self.center()

    def center(self):
        self.move_to(CONFIG.pan_center_angle, CONFIG.tilt_center_angle)

    def move_to(self, pan_angle: float, tilt_angle: float, settle_sec: float = 0.0):
        pan = _clamp(pan_angle, CONFIG.pan_min_angle, CONFIG.pan_max_angle)
        tilt = _clamp(tilt_angle, CONFIG.tilt_min_angle, CONFIG.tilt_max_angle)
        self._pan = pan
        self._tilt = tilt

        if self._mock:
            print(f"[mock pan-tilt] pan={pan:.1f} tilt={tilt:.1f}")
        else:
            self._kit.servo[CONFIG.pan_servo_channel].angle = pan
            self._kit.servo[CONFIG.tilt_servo_channel].angle = tilt

        if settle_sec:
            time.sleep(settle_sec)

    def scan(self, pan_steps=(45, 90, 135), tilt=None, dwell_sec: float = 0.4):
        """Sweep through a list of pan angles, capturing at each (caller handles capture)."""
        for pan in pan_steps:
            self.move_to(pan, tilt or self._tilt, settle_sec=dwell_sec)
            yield pan

    @property
    def position(self) -> tuple[float, float]:
        return (self._pan, self._tilt)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))
