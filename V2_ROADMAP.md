# V1 AccessBot Notes

Retrospective on the V1 proof of concept and direction for V2.
Source document: `V1 AccessBot Notes WriteUp July 2026.docx` (July 2026).

## Recommended next steps

- Design a larger, more stable V-slot extrusion platform with fewer stacked layers.
- Test caster-front-wheel configuration and add encoders to both drive wheels.
- Prototype a new end effector that can lift, release, and present objects accessibly.
- Evaluate RealSense versus Astra for perception reliability and setup effort.
- Evaluate pan-and-tilt camera options, including position feedback and repeatable return-to-home behavior.
- Research local inference requirements and identify the smallest practical Jetson-class compute option.
- Prototype a Milwaukee-battery-based power system with appropriate voltage regulation.
- Add basic safety cues such as sound and/or light before robot motion.
- Define accessible control options, including voice, tablet/phone, and alternatives for users who cannot use voice.

## Wheels + Motors

The current motors are inexpensive and functional but low quality. They were
sufficient for the POC, though future versions should consider better motors if
the robot needs smoother motion, more torque, or higher reliability.

Replacing the front wheels with casters could improve turning. Two Roomba-style
caster wheels were discussed as a simple upgrade, with the drive wheels
remaining at the rear.

Motor drivers were described as cheap but workable. No major
motor-control-board issues were identified during the POC.

## Encoders

The robot currently uses limited encoder feedback. Additional encoders,
especially on both drive wheels, could help detect stalls, support better
turning behavior, and improve distance estimation.

Some resolution limitations may be addressable in software by calculating speed
from wheel diameter and encoder pulse timing. This needs further exploration
before deciding whether higher-resolution hardware is required.

## Arduino

The Arduino performed well. It was inexpensive, easy to flash, well supported,
and had enough capacity for the current control needs. The team viewed it as
one of the strongest choices in the build.

## Jetson

The Jetson worked after a difficult setup process. A more powerful Jetson or
comparable local compute option could enable local inference, reducing latency
and avoiding long waits for cloud-based processing.

A key next question is the smallest affordable hardware capable of running the
needed models locally. Power consumption must be considered carefully,
especially for larger GPUs.

## Power

A Milwaukee tool-battery approach was discussed as a promising power
foundation. It would be modular, robust, easier to support, and could provide
significant runtime.

The power system would likely require voltage regulation, and the team may need
compatible 12V motor options or converters. The larger battery could also
support a bigger compute board.

## Platform

The next platform should likely be larger in both length and width for
stability and to better support mounted components. Reducing the current
three-layer stack to two layers may also simplify the build.

V-slot aluminum extrusions were identified as a good frame option. Custom
3D-printed plates, trays, and battery mounts could integrate with the rails and
improve fit.

## Cameras

The Astra camera eventually worked, but setup was difficult. The Intel
RealSense camera may be worth evaluating because it is more commonly used for
robotics applications, though it is more expensive.

Pan and tilt should be considered for the next version so the robot can inspect
the claw, search the room without rotating the whole base, and reposition the
camera toward objects or the end effector. A claw-mounted camera was also
discussed as an alternative, but pan and tilt may provide broader situational
awareness.

The main pan-and-tilt challenge is repeatable positioning: the system needs to
know how far the camera moved and reliably return it to a known orientation.
Future evaluation should focus on finding a mechanism with dependable control,
position feedback, and enough precision to support commands such as moving the
view a known number of degrees left, right, up, or down.

## Claw

The claw proved the basic pickup-and-return concept, but it is too limited for
the next version. It is clunky, has poor release behavior, and may strain the
motor because of insufficient release tension.

The next end effector should handle more varied real-world objects, including
pill bottles, keys, paper, and possibly a full soda can. A lift mechanism may
also be needed so the robot can deliver objects at a reachable height.

A tray or release platform may be more accessible than requiring a user to pull
an object from a clamp. This is especially important for assistive-use
scenarios.

## Software

The software should continue to improve planning, object targeting, and control
logic. Some encoder limitations may be solvable through software estimation
rather than hardware changes.

Voice commands remain an important open area. Options include running
recognition through the Jetson with a microphone and speaker or using a
dedicated Arduino voice-recognition module. The interface should support
multiple accessibility needs, since voice may work well for some users and
poorly for others.

## Test Environment / Will's Living Room

The drywall laser was helpful for alignment during test runs. A permanent
alignment laser could improve repeatable testing and target alignment.

The test environment would benefit from better distance measurement to targets,
clearer alignment procedures, and consistent repeatable test setups.

---
---

# Claude Code Commentary Appendix

*Added by Claude Code, July 25 2026. Everything above is the author's original
document, unchanged. Everything below is commentary from the robot session of
that afternoon, which produced the first filmed end-to-end autonomous
retrieval. Evidence lives in `docs/archive/HANDOFF_07252026_GRIP_CALIBRATION.md`
(read the ADDENDUM at the end) and commits `9bb0797` / `00cb959`.*

## 1. Power should move to the top of the next-steps list

The document treats power as promising but speculative. It is now the
highest-confidence finding in the project.

The evidence is stronger than "the servo sometimes lets go." Commanded to hold
a position with an **empty claw and no load at all**, the servo drifts open in
about five seconds. An angle sweep on the empty claw (20/45/65/90/120) held
only at 20, the position closest to rest. Everything that required the servo to
do work failed. That is a supply signature, not a mechanism signature.

So the requirement is more specific than "would likely require voltage
regulation": **actuators need their own regulated rail, isolated from compute,
with a common ground.** Today the Jetson, the Astra Pro, and the servo all
share one LM2596, and the Astra alone draws 1-2A. See `HARDWARE.md`.

## 2. The claw diagnosis is wrong, and correcting it changes the spec

The Claw section attributes the problem to "insufficient release tension." That
is not the mechanism. The servo goes limp because clamping draws current and
browns out the shared rail.

This was established by going the opposite way from intuition. Commanding a
*looser* grip fixed it:

| Claw angle | Result |
|---|---|
| 65 | Released ~10cm into retreat. Empty-claw drift in ~5s. |
| 80 | Released at the same ~10cm. +23% clamping force changed nothing. |
| 30 | Held through ~12m of driving and 8 in-place turns, then two clean autonomous retrievals. |

The design consequence: **the next end effector should hold position at zero
holding current.** A worm drive, lead screw, or over-center latch holds
mechanically with the motor unpowered. A hobby servo fundamentally cannot. That
constraint probably shapes the design more than the object list does.

## 3. Pan-and-tilt is a control prerequisite, not situational awareness

The document argues for pan-tilt so the robot can search without rotating the
base. The stronger argument is missing: **pan and the gripper are currently the
same physical servo.** Writing a pan angle opens the claw, which is why the
grasp path explicitly refuses to pan.

The consequence is that lateral misalignment cannot be corrected at all today,
and the ALIGN state is a no-op that prints a success message. Separating pan
from the gripper is therefore a prerequisite for any closed-loop alignment, not
an enhancement.

## 4. Missing section: instrumentation

There is no telemetry section anywhere in the document. The question that
consumed an entire afternoon, "is it the power rail?", is still only *inferred*,
never measured.

A current and voltage sensor on the actuator rail costs a few dollars and would
have answered it in minutes. For V2, **rail voltage and actuator current should
be first-class logged signals**, timestamped alongside state transitions. Most
of the hard bugs in this project would have been faster to find with that one
trace.

There is now a good trigger to measure against: `S0:65` on an empty claw fails
within five seconds, on demand, repeatably, with no object and no driving.

## 5. Missing section: what V1 actually achieved

The document is entirely forward-looking and never states the working baseline.
As of July 25 2026 that is a **full autonomous retrieval at ~1.4m, filmed**:
detect, approach, grasp, retreat, object still held at the end.

For a write-up this is the headline. Without it, V1 reads as a list of
shortcomings rather than a proof of concept that worked.

## 6. Smaller corrections, all evidence-backed

- **Encoders.** Sharpen the symptom: nearly every move logs
  `Still moving after stop (64→68 ticks), resending stop`. The robot does not
  reliably stop when told. The requirement is closed-loop stop verification,
  not only more encoders. Related: approach and retreat both logged an
  identical 1315mm / 62 ticks with a fixed short-stop offset, which is a
  miscalibrated coast margin rather than placement scatter.
- **Cameras.** The RealSense evaluation can cite numbers now. The depth wrapper
  stalls and force-restarts roughly every 60 seconds at idle, always at about
  1491 frames with the queue saturated, and it bit once mid-run costing 9
  seconds. Depth also arrives in raw units needing an 8x scale that the UI does
  not apply.
- **Perception reliability** deserves a line separate from camera hardware.
  MolmoPoint missed a plainly visible upright bottle four times in one
  afternoon, and `"pill bottle"` succeeded where `"bottle"` failed every time.
  Label sensitivity is a real design issue for a system meant to fetch
  arbitrary household objects.
- **Test environment.** Beyond the laser, the highest-value addition is a floor
  mark for **the claw's closing line**. That line is fixed relative to the robot
  body, so objects have to be placed on it; discovering this consumed several
  takes. A claw-line mark plus a known-distance mark would make runs
  repeatable.
- **Safety.** The document covers sound and light before motion but not
  control-path safety. A guard now exists because three autonomy state machines
  could drive the robot simultaneously, and emergency stop only reached the most
  recently created one. For V2 that is an architectural requirement, not a bug
  fix.

## 7. Structural note

The document is organized by component, which is good for a retrospective but
makes prioritization invisible. Consider ranking the next-steps list by what
blocks what. On current evidence the order is power, then end effector, then
pan-tilt separation, since the second and third are both partly gated by the
first.
