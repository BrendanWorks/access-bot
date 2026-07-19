"""Audio output for warnings and alarms via the USB speaker."""

from __future__ import annotations

import shutil
import subprocess

from .config import CONFIG


WARNING_MESSAGES = {
    "warning": "Hello. The owner has been notified. You are being recorded.",
    "alarm": "Alert. Alert. Suspicious activity detected. Authorities have been notified.",
    "greeting": "Hello. This porch is monitored.",
}


class Audio:
    def __init__(self):
        self._mock = CONFIG.mock_hardware
        self._has_espeak = shutil.which("espeak-ng") is not None or shutil.which("espeak") is not None
        self._has_aplay = shutil.which("aplay") is not None

    def say(self, message_key: str):
        text = WARNING_MESSAGES.get(message_key, message_key)
        if self._mock:
            print(f"[mock audio] {text}")
            return
        self._speak(text)

    def play_alarm(self, repeat: int = 3):
        for _ in range(repeat):
            self.say("alarm")

    def _speak(self, text: str):
        if self._has_espeak:
            cmd = ["espeak-ng" if shutil.which("espeak-ng") else "espeak", "-s", "160", text]
            subprocess.run(cmd, check=False)
        else:
            print(f"[audio fallback] {text}")
