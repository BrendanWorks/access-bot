#!/usr/bin/env python3
"""Run autonomy sequence with video recording and real-time overlays.

Records the entire retrieval sequence (SCAN → APPROACH → GRASP → RETREAT → DROP)
with live overlays of:
- Timecode (HH:MM:SS.mmm)
- Autonomy state (SCAN, APPROACH, ALIGN, GRASP, RETREAT, DROP)
- Inference results (object, confidence, distance)
- Object bounding box

Output: MP4 file saved to data/videos/demo_run_TIMESTAMP.mp4

Usage:
    python3 scripts/run_autonomy_with_video.py

Or with environment variables:
    export ANTHROPIC_API_KEY="sk-ant-..."
    export DROPPED_OBJECT_ENDPOINT="https://..."
    python3 scripts/run_autonomy_with_video.py
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from bot.robot_controller import RobotController
from bot.inference_client import DroppedObjectClient
from bot.depth_camera_orbbecsdk import DepthCamera
from bot.autonomy import AutonomyStateMachine, AutonomyState
from bot.video_recorder import VideoRecorder, InferenceOverlay


def main():
    """Run autonomous sequence with video recording."""
    print("=" * 80)
    print("AccessBot Autonomy with Video Recording")
    print("=" * 80)

    # Initialize hardware
    print("\n[INIT] Initializing robot...")
    robot = RobotController(verbose=True)

    print("[INIT] Initializing inference client...")
    inference = DroppedObjectClient()

    print("[INIT] Initializing depth camera...")
    depth_cam = DepthCamera()

    print("[INIT] Creating state machine...")
    sm = AutonomyStateMachine(
        robot_controller=robot,
        inference_client=inference,
        depth_camera=depth_cam,
        verbose=True,
    )

    print("[INIT] Creating video recorder...")
    recorder = VideoRecorder()

    # Start recording
    print("\n[RECORD] Starting video recording...")
    video_path = recorder.start()
    print(f"[RECORD] Video will be saved to: {video_path}")

    # Start autonomy sequence
    print("\n[RUN] Starting autonomous sequence...")
    print("=" * 80)

    sm.start()  # IDLE → SCAN

    max_steps = 300
    step = 0

    try:
        while step < max_steps:
            step += 1

            # Capture RGB frame from depth camera
            rgb_frame = depth_cam.capture_rgb()
            if rgb_frame is None:
                print("[video] Warning: No RGB frame available")
                sm.step()
                continue

            frame = rgb_frame.rgb_image

            # Build inference overlay
            inference_overlay = None
            if sm.scan_result:
                inference_overlay = InferenceOverlay(
                    object_type=getattr(sm.scan_result, "object_type", "unknown"),
                    confidence=getattr(sm.scan_result, "confidence", 0.0),
                    apriltag_id=getattr(sm.scan_result, "apriltag_id", None),
                    image_center_x=getattr(sm.scan_result, "image_center_pixel_x", 640),
                    image_center_y=getattr(sm.scan_result, "image_center_pixel_y", 360),
                )

            # Write frame to video with overlays
            distance_mm = sm.last_reading.depth_center_mm if sm.last_reading else None
            recorder.write_frame(
                frame=frame,
                state=sm.state.value,
                inference_result=inference_overlay,
                distance_mm=distance_mm,
            )

            # Step the state machine
            sm.step()

            # Print progress
            state_name = sm.state.value.upper()
            depth_str = (
                f"{sm.last_reading.depth_center_mm:.0f}mm"
                if sm.last_reading and sm.last_reading.depth_center_mm
                else "unknown"
            )
            print(f"[{step:3d}] {state_name:12s} | Depth: {depth_str:8s} | "
                  f"Frame: {recorder.frame_count}")

            # Stop at terminal states
            if sm.state in (AutonomyState.IDLE, AutonomyState.ERROR):
                print("=" * 80)
                print(f"\n[DONE] Sequence reached {sm.state.value.upper()} after {step} steps")
                break

            time.sleep(0.05)  # Small delay for camera to settle

    except KeyboardInterrupt:
        print("\n[INTERRUPT] User stopped sequence")
    except Exception as e:
        print(f"\n[ERROR] Exception during sequence: {e}")
        import traceback
        traceback.print_exc()

    # Stop recording
    print("\n[RECORD] Stopping video recording...")
    output_path = recorder.stop()
    print(f"[RECORD] Video saved: {output_path}")

    # Print final state
    print("\n[SUMMARY] Final Robot State:")
    print("-" * 80)
    robot_state = robot.get_state()
    for key, value in robot_state.items():
        print(f"  {key:20s}: {value}")

    # Cleanup
    print("\n[CLEANUP] Releasing resources...")
    sm.cleanup()

    print("\n" + "=" * 80)
    if sm.state == AutonomyState.IDLE:
        print("✓ SEQUENCE COMPLETED SUCCESSFULLY")
        print(f"  Video: {output_path.name}")
        print(f"  Frames: {recorder.frame_count} @ 30 FPS")
        print(f"  Duration: {recorder.frame_count / 30:.1f} seconds")
        return 0
    elif sm.state == AutonomyState.ERROR:
        print("✗ SEQUENCE FAILED")
        print("  State machine entered ERROR state")
        return 1
    else:
        print("⚠ SEQUENCE INCOMPLETE")
        print(f"  State machine stopped at {sm.state.value}")
        return 2


if __name__ == "__main__":
    try:
        exit_code = main()
        sys.exit(exit_code)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(3)
