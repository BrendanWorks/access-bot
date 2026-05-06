"""Sweep pan-tilt through its range to verify wiring and limits.

    python scripts/test_servos.py
"""

import time

from bot.servos import PanTilt


def main():
    pt = PanTilt()
    print("Centering...")
    pt.center()
    time.sleep(1.0)

    print("Pan sweep")
    for angle in (60, 90, 120, 90):
        pt.move_to(angle, pt.position[1], settle_sec=0.6)

    print("Tilt sweep")
    for angle in (75, 95, 115, 95):
        pt.move_to(pt.position[0], angle, settle_sec=0.6)

    pt.center()
    print("Done.")


if __name__ == "__main__":
    main()
