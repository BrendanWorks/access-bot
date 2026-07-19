"""Verify the USB speaker plays warning audio.

    python scripts/test_audio.py
"""

from bot.audio import Audio


def main():
    a = Audio()
    a.say("greeting")
    a.say("warning")
    a.say("alarm")


if __name__ == "__main__":
    main()
