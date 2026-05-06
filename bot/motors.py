"""4WD motor control via L298N. Left/right wired in parallel pairs."""

from __future__ import annotations

from contextlib import contextmanager

from .config import CONFIG

try:
    import Jetson.GPIO as GPIO  # type: ignore
    HAS_GPIO = True
except ImportError:
    HAS_GPIO = False


class Motors:
    def __init__(self):
        self._mock = CONFIG.mock_hardware or not HAS_GPIO
        self._left_pwm = None
        self._right_pwm = None
        if not self._mock:
            self._setup()

    def _setup(self):
        GPIO.setmode(GPIO.BOARD)
        GPIO.setwarnings(False)
        for pin in (
            CONFIG.motor_left_pwm_pin,
            CONFIG.motor_left_in1_pin,
            CONFIG.motor_left_in2_pin,
            CONFIG.motor_right_pwm_pin,
            CONFIG.motor_right_in3_pin,
            CONFIG.motor_right_in4_pin,
        ):
            GPIO.setup(pin, GPIO.OUT)

        self._left_pwm = GPIO.PWM(CONFIG.motor_left_pwm_pin, CONFIG.motor_pwm_freq_hz)
        self._right_pwm = GPIO.PWM(CONFIG.motor_right_pwm_pin, CONFIG.motor_pwm_freq_hz)
        self._left_pwm.start(0)
        self._right_pwm.start(0)

    def drive(self, left: float, right: float):
        """Drive each side with a value in [-1.0, 1.0]. Negative = reverse."""
        left = _clamp(left, -1.0, 1.0)
        right = _clamp(right, -1.0, 1.0)

        if self._mock:
            print(f"[mock motors] left={left:+.2f} right={right:+.2f}")
            return

        self._set_side(
            CONFIG.motor_left_in1_pin, CONFIG.motor_left_in2_pin, self._left_pwm, left
        )
        self._set_side(
            CONFIG.motor_right_in3_pin, CONFIG.motor_right_in4_pin, self._right_pwm, right
        )

    def stop(self):
        self.drive(0, 0)

    def _set_side(self, in_a, in_b, pwm, value):
        if value > 0:
            GPIO.output(in_a, GPIO.HIGH)
            GPIO.output(in_b, GPIO.LOW)
        elif value < 0:
            GPIO.output(in_a, GPIO.LOW)
            GPIO.output(in_b, GPIO.HIGH)
        else:
            GPIO.output(in_a, GPIO.LOW)
            GPIO.output(in_b, GPIO.LOW)
        pwm.ChangeDutyCycle(abs(value) * 100.0)

    def cleanup(self):
        if self._mock:
            return
        try:
            self.stop()
            if self._left_pwm:
                self._left_pwm.stop()
            if self._right_pwm:
                self._right_pwm.stop()
        finally:
            GPIO.cleanup()


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


@contextmanager
def motors():
    m = Motors()
    try:
        yield m
    finally:
        m.cleanup()
