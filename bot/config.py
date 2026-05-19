"""Bot configuration. Override via environment variables in production."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class BotConfig:
    # API Keys (set via environment variables — NEVER hardcode secrets)
    anthropic_api_key: str = os.environ.get("ANTHROPIC_API_KEY", "")

    # Modal endpoints (set via env var after `modal deploy`)
    modal_endpoint_url: str = os.environ.get("PORCH_ENDPOINT_URL", "")
    dropped_object_endpoint_url: str = os.environ.get("DROPPED_OBJECT_ENDPOINT", "")
    molmo_classifier_endpoint_url: str = os.environ.get(
        "MOLMO_CLASSIFIER_ENDPOINT", ""
    )

    # Capture cadence
    reasoning_interval_sec: float = float(os.environ.get("PORCH_INTERVAL", "1.5"))
    image_max_dim: int = 1024
    jpeg_quality: int = 85
    molmo_poll_timeout_sec: float = float(
        os.environ.get("MOLMO_POLL_TIMEOUT", "600")
    )  # 10 min for cold start
    molmo_poll_interval_sec: float = float(
        os.environ.get("MOLMO_POLL_INTERVAL", "2")
    )  # 2s between polls

    # Camera (CSI / IMX219)
    camera_width: int = 1280
    camera_height: int = 720
    camera_framerate: int = 30
    camera_flip: int = 0  # 0=none, 1=cw90, 2=180, 3=ccw90

    # Motors (L298N pin assignments; BCM-style numbering on Jetson 40-pin header)
    motor_left_pwm_pin: int = 32
    motor_left_in1_pin: int = 29
    motor_left_in2_pin: int = 31
    motor_right_pwm_pin: int = 33
    motor_right_in3_pin: int = 18
    motor_right_in4_pin: int = 22
    motor_pwm_freq_hz: int = 1000

    # Servos (PCA9685 over I2C, default address 0x40)
    pca9685_address: int = 0x40
    pan_servo_channel: int = 0
    tilt_servo_channel: int = 1
    pan_min_angle: float = 0.0
    pan_max_angle: float = 180.0
    pan_center_angle: float = 90.0
    tilt_min_angle: float = 60.0
    tilt_max_angle: float = 130.0
    tilt_center_angle: float = 95.0

    # LEDs (WS2812B over SPI MOSI = pin 19)
    led_count: int = 60
    led_brightness: float = 0.5

    # Safety
    estop_pin: int = 16
    watchdog_timeout_sec: float = 5.0

    # Notifications
    ntfy_topic: str = os.environ.get("NTFY_TOPIC", "")
    ntfy_server: str = os.environ.get("NTFY_SERVER", "https://ntfy.sh")

    # Mode flags
    mock_hardware: bool = os.environ.get("PORCH_MOCK", "0") == "1"
    log_dir: str = os.environ.get("PORCH_LOG_DIR", "data/logs")


CONFIG = BotConfig()
