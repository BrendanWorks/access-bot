"""WS2812B LED strip control via SPI MOSI (Jetson 40-pin pin 19).

Uses adafruit-circuitpython-neopixel-spi which works on Jetson via blinka.
"""

from __future__ import annotations

import time

from .config import CONFIG

try:
    import board  # type: ignore
    import neopixel_spi as neopixel  # type: ignore
    HAS_NEOPIXEL = True
except ImportError:
    HAS_NEOPIXEL = False


RED = (255, 0, 0)
BLUE = (0, 0, 255)
WHITE = (255, 255, 255)
OFF = (0, 0, 0)


class Lights:
    def __init__(self):
        self._mock = CONFIG.mock_hardware or not HAS_NEOPIXEL
        self._pixels = None
        if not self._mock:
            spi = board.SPI()
            self._pixels = neopixel.NeoPixel_SPI(
                spi,
                CONFIG.led_count,
                brightness=CONFIG.led_brightness,
                auto_write=False,
            )

    def fill(self, color):
        if self._mock:
            print(f"[mock lights] fill {color}")
            return
        self._pixels.fill(color)
        self._pixels.show()

    def off(self):
        self.fill(OFF)

    def strobe(self, color=RED, cycles: int = 10, on_ms: int = 100, off_ms: int = 100):
        for _ in range(cycles):
            self.fill(color)
            time.sleep(on_ms / 1000.0)
            self.off()
            time.sleep(off_ms / 1000.0)

    def police(self, cycles: int = 10):
        """Alternating red/blue strobe."""
        for i in range(cycles):
            color = RED if i % 2 == 0 else BLUE
            self.fill(color)
            time.sleep(0.15)
        self.off()
