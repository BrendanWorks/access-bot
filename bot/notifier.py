"""Push notifications via ntfy.sh (free, no account needed for public topics)."""

from __future__ import annotations

import requests

from .config import CONFIG


class Notifier:
    def __init__(self):
        self._enabled = bool(CONFIG.ntfy_topic)
        self._url = f"{CONFIG.ntfy_server}/{CONFIG.ntfy_topic}" if self._enabled else ""

    def send(self, title: str, message: str, priority: str = "default", tags: str = ""):
        if not self._enabled:
            print(f"[notifier disabled] {title}: {message}")
            return
        try:
            requests.post(
                self._url,
                data=message.encode("utf-8"),
                headers={
                    "Title": title,
                    "Priority": priority,
                    "Tags": tags,
                },
                timeout=10,
            )
        except Exception as e:
            print(f"[notifier error] {e}")

    def alert_theft(self, reasoning: str):
        self.send(
            title="Porch Patrol: THEFT DETECTED",
            message=reasoning,
            priority="urgent",
            tags="rotating_light,package",
        )

    def alert_suspicious(self, reasoning: str):
        self.send(
            title="Porch Patrol: Suspicious activity",
            message=reasoning,
            priority="high",
            tags="warning,eyes",
        )

    def info(self, message: str):
        self.send(title="Porch Patrol", message=message, priority="low", tags="information_source")
