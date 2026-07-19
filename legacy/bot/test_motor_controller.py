"""Test harness for motor controller integration with Mega.

Run this after May 21 assembly to verify serial communication is working.
"""

from motor_controller import MotorController, CommandStatus
import time


def test_basic_commands():
    """Test basic movement commands."""
    print("=" * 60)
    print("MOTOR CONTROLLER TEST")
    print("=" * 60)

    try:
        controller = MotorController(port="/dev/ttyUSB0", timeout=5.0)
        print("✓ Serial connection established")
        print()

        # Test stop (safest first)
        print("[1] Testing STOP...")
        result = controller.stop()
        assert result.status == CommandStatus.OK, f"Stop failed: {result.message}"
        print(f"    Result: {result.status.value}")
        time.sleep(1)

        # Test move forward
        print("[2] Testing MOVE_FORWARD...")
        result = controller.move_forward()
        assert result.status == CommandStatus.OK, f"Move forward failed: {result.message}"
        print(f"    Result: {result.status.value}")
        time.sleep(2)

        # Test move backward
        print("[3] Testing MOVE_BACKWARD...")
        result = controller.move_backward()
        assert result.status == CommandStatus.OK, f"Move backward failed: {result.message}"
        print(f"    Result: {result.status.value}")
        time.sleep(2)

        # Test turn left
        print("[4] Testing TURN_LEFT...")
        result = controller.turn_left()
        assert result.status == CommandStatus.OK, f"Turn left failed: {result.message}"
        print(f"    Result: {result.status.value}")
        time.sleep(2)

        # Test turn right
        print("[5] Testing TURN_RIGHT...")
        result = controller.turn_right()
        assert result.status == CommandStatus.OK, f"Turn right failed: {result.message}"
        print(f"    Result: {result.status.value}")
        time.sleep(2)

        # Final stop
        print("[6] Testing final STOP...")
        result = controller.stop()
        assert result.status == CommandStatus.OK, f"Final stop failed: {result.message}"
        print(f"    Result: {result.status.value}")

        controller.close()
        print()
        print("=" * 60)
        print("✓ ALL TESTS PASSED")
        print("=" * 60)

    except AssertionError as e:
        print(f"✗ Test failed: {e}")
        return False
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

    return True


def test_context_manager():
    """Test using controller as context manager."""
    print("\nTesting context manager...")
    try:
        with MotorController() as controller:
            result = controller.move_forward()
            print(f"  Move forward: {result.status.value}")
            time.sleep(1)
            result = controller.stop()
            print(f"  Stop: {result.status.value}")
        print("✓ Context manager test passed")
        return True
    except Exception as e:
        print(f"✗ Context manager test failed: {e}")
        return False


if __name__ == "__main__":
    import sys

    success = test_basic_commands()
    if success:
        success = test_context_manager()

    sys.exit(0 if success else 1)
