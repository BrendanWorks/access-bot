"""Emergency stop monitoring. The lever switch on estop_pin breaks the loop."""

from __future__ import annotations

import threading
import time

from .config import CONFIG

try:
    import Jetson.GPIO as GPIO  # type: ignore
    HAS_GPIO = True
except ImportError:
    HAS_GPIO = False


class EStop:
    def __init__(self):
        self._mock = CONFIG.mock_hardware or not HAS_GPIO
        self._tripped = threading.Event()
        if not self._mock:
            GPIO.setmode(GPIO.BOARD)
            GPIO.setup(CONFIG.estop_pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(
                CONFIG.estop_pin,
                GPIO.FALLING,
                callback=self._on_pressed,
                bouncetime=200,
            )

    def _on_pressed(self, _channel):
        print("[ESTOP] Triggered.")
        self._tripped.set()

    @property
    def tripped(self) -> bool:
        return self._tripped.is_set()

    def reset(self):
        self._tripped.clear()


class Watchdog:
    """Trip if the main loop hasn't called `kick()` within `timeout_sec`."""

    def __init__(self, timeout_sec: float | None = None):
        self.timeout = timeout_sec or CONFIG.watchdog_timeout_sec
        self._last_kick = time.time()

    def kick(self):
        self._last_kick = time.time()

    @property
    def expired(self) -> bool:
        return (time.time() - self._last_kick) > self.timeout
