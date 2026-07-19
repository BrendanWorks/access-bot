"""Smoke-test motor wiring. Run on Jetson with motors disconnected from wheels first!

    python scripts/test_motors.py
"""

import time

from bot.motors import motors


def main():
    print("Motor test — make sure wheels are off the ground or chassis is on blocks.")
    input("Press Enter to start...")

    with motors() as m:
        for label, l, r in [
            ("forward 50%", 0.5, 0.5),
            ("reverse 50%", -0.5, -0.5),
            ("turn left", -0.4, 0.4),
            ("turn right", 0.4, -0.4),
            ("stop", 0, 0),
        ]:
            print(f"  {label}")
            m.drive(l, r)
            time.sleep(1.5)
        m.stop()
    print("Done.")


if __name__ == "__main__":
    main()
