#!/usr/bin/env python3
"""Test script for voice command parsing and listening."""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.voice_commands import VoiceCommandParser, VoiceCommandListener

MODE = "text"  # "text" or "mic"


def test_text_mode():
    """Test parser with hardcoded phrases."""
    parser = VoiceCommandParser()

    test_phrases = [
        "find my cell phone",
        "get my prescription bottle",
        "bring it to me",
        "stop",
        "try again",
        "what are you doing",
        "hello",
        "find my",
    ]

    print("=== Text Mode: Testing VoiceCommandParser ===\n")
    for phrase in test_phrases:
        result = parser.parse(phrase)
        print(f"Input:  {phrase}")
        print(f"Output: {result}\n")


def test_mic_mode():
    """Test listener with actual microphone input."""
    print("=== Mic Mode: Voice Command Listener ===\n")

    listener = VoiceCommandListener()
    listener.list_input_devices()

    def callback(result):
        print(f"Parsed: {result}")
        return True

    print("Listening... (press Ctrl+C to stop)\n")
    try:
        listener.listen_loop(callback)
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    if MODE == "text":
        test_text_mode()
    elif MODE == "mic":
        test_mic_mode()
    else:
        print(f"Unknown MODE: {MODE}")
        sys.exit(1)

# pip install faster-whisper sounddevice numpy
