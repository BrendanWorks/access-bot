"""Modal endpoint URLs and proxy-auth headers, read from the environment.

Every call the robot makes to Modal goes through the values here, so nothing
account-specific lives in source. Set them in `.env` at the repo root (see
`.env.example`) or export them in the shell. Values already in the
environment win over `.env`.

    DROPPED_OBJECT_ENDPOINT  MolmoPoint, the `dropped_object_endpoint` URL
                             printed by `modal deploy modal_app/inference.py`
    MOLMO2ER_ENDPOINT        Molmo2-ER base URL printed by
                             `modal deploy modal_app/molmo2_er.py`
    MODAL_PROXY_KEY          Proxy token key (wk-...) and secret (ws-...),
    MODAL_PROXY_SECRET       from `modal workspace proxy-tokens create`.
                             Required once the endpoints are deployed with
                             requires_proxy_auth=True. Not Modal API tokens.
"""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

MOLMOPOINT_ENDPOINT = os.environ.get("DROPPED_OBJECT_ENDPOINT", "").rstrip("/")
MOLMO2ER_ENDPOINT = os.environ.get("MOLMO2ER_ENDPOINT", "").rstrip("/")

_PROXY_KEY = os.environ.get("MODAL_PROXY_KEY", "")
_PROXY_SECRET = os.environ.get("MODAL_PROXY_SECRET", "")


def modal_auth_headers() -> dict:
    """Headers for Modal proxy auth, or {} if no proxy token is configured."""
    if _PROXY_KEY and _PROXY_SECRET:
        return {"Modal-Key": _PROXY_KEY, "Modal-Secret": _PROXY_SECRET}
    return {}


def missing_settings() -> list:
    """Names of required settings that are not set."""
    missing = []
    if not MOLMOPOINT_ENDPOINT:
        missing.append("DROPPED_OBJECT_ENDPOINT")
    if not MOLMO2ER_ENDPOINT:
        missing.append("MOLMO2ER_ENDPOINT")
    return missing


if missing_settings():
    print(
        f"[endpoints] WARNING: not set: {', '.join(missing_settings())}. "
        "Inference calls will fail. See .env.example.",
        flush=True,
    )
elif not modal_auth_headers():
    print(
        "[endpoints] Note: MODAL_PROXY_KEY/MODAL_PROXY_SECRET not set; calling "
        "Modal without proxy auth.",
        flush=True,
    )
