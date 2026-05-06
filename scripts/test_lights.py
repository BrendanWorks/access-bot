"""Test the WS2812B LED strip with a few patterns.

    python scripts/test_lights.py
"""

import time

from bot.lights import BLUE, OFF, RED, WHITE, Lights


def main():
    lights = Lights()
    print("Solid red, blue, white...")
    for color in (RED, BLUE, WHITE):
        lights.fill(color)
        time.sleep(1.0)
    lights.off()

    print("Strobe red")
    lights.strobe(RED, cycles=10)

    print("Police pattern")
    lights.police(cycles=8)

    lights.off()
    print("Done.")


if __name__ == "__main__":
    main()
