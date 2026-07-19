# AccessBot Grasp Verification System

The robot uses vision (MolmoPoint) to locate dropped objects and plan a grasp. But vision alone can't tell you if the grasp actually succeeded — the object might slip, be pushed away, or the claw might close on air.

We're adding a microswitch on the claw finger that physically detects contact. When the claw closes, if an object is between the fingers, it presses the lever. The Arduino reads this signal and sends a simple message to the Jetson: `GRASP_OK` or `GRASP_FAIL`.

The system works like this:

1. **Vision phase:** MolmoPoint finds the object, Molmo2-ER decides it's graspable
2. **Grasp phase:** Robot approaches and closes the claw
3. **Verification phase:** Microswitch tells us if something is actually in the claw
4. **Decision phase:** If yes, proceed to lift and deliver. If no, retry or log failure.

This closes the loop: we don't just *think* we grabbed it, we *know* we did. For Week 2, we'll add pressure sensors (FSRs) for richer feedback, but the microswitch alone gives us a rock-solid binary answer.

It's simple, reliable, and honest — no pretending the robot succeeded when it didn't.

---

# AccessBot Grasp Verification — Implementation Plan

**Goal:** Add tactile sensing to confirm the robot successfully grabbed an object before attempting to lift/transport it.

## Part 1: Hardware (Week 1 — Microswitch)

Order arriving by Tuesday Jun 16:

- Omron D2F-01L microswitch pack ($7.99) — use 1 switch, keep rest as spares
- 2PCS FSR402 sensors ($12.95) — save for Week 2
- QWORK 1" × 1" L-bracket pack ($6.97) — use 1-2 brackets

Still need from hardware store:

- Small epoxy (2-part, $4-6)
- 10kΩ resistors (pack, $1-2)
- Silicone wire 26-30 AWG (~$3-5)
- Heat shrink tubing assortment (~$2-3)
- High-density foam pad for compliance (~$3-5)

**Total: ~$50-70**

## Part 2: Mechanical Assembly

1. **Mount the microswitch:**
   - Epoxy one arm of the L-bracket flat to the interior of one claw finger (the side facing inward)
   - Once dry, bolt/screw the microswitch to the other arm of the bracket
   - Position the lever to face inward toward where objects will be
   - Add a small foam pad on the lever for compliance

2. **Wire routing:**
   - Solder the switch leads to flexible wire (26-30 AWG)
   - Route wires along the claw arm, secured with zip ties
   - Leave a small service loop near the servo joint
   - Use heat shrink for strain relief at solder points

## Part 3: Arduino Code

The microswitch connects to Arduino Mega:

- COM pin → Arduino GND
- NO pin → Arduino digital pin 22
- Uses `INPUT_PULLUP` mode (no external resistor needed)

Logic:

- Jetson sends `CLOSE_GRIPPER` command over serial
- Arduino closes the claw servo
- Arduino samples the microswitch for 800ms while claw is closing and settling
- Arduino reports back: `GRASP_OK` or `GRASP_FAIL`
- Jetson reads response and decides whether to proceed or retry

Complete Arduino code provided in the planning docs above (search for `runGraspVerification()`).

### Mechanical Bounce Fix

When the claw closes and first contacts an object, the microswitch lever may bounce or chatter as it settles into a firm press. We need to verify the switch is held stable, not just momentarily triggered.

Update to `runGraspVerification()`: replace the simple contact check with a stability requirement. The final version uses a fixed-count sampling loop so the stability check runs in a deterministic ~50ms (no unbounded `millis()` reset on bounce).

```cpp
bool readSwitchStable(int stabilityWindowMs = 50) {
  // Calculate how many 5ms samples we need
  int requiredSamples = stabilityWindowMs / 5; // e.g., 10 samples for 50ms
  int consecutiveLow = 0;

  // Fixed loop: runs exactly requiredSamples times, takes ~50ms total
  for (int i = 0; i < requiredSamples; i++) {
    if (digitalRead(SWITCH_PIN) == LOW) {
      consecutiveLow++;
    } else {
      consecutiveLow = 0; // Reset counter if switch bounces back HIGH
    }
    delay(5);
  }

  // Success if switch held LOW for at least 80% of the window
  return (consecutiveLow >= requiredSamples * 0.8);
}

void runGraspVerification() {
  // ... existing servo close and sample code (800ms) ...

  // After the claw settles, check for stable contact
  delay(100);

  bool switchStable = readSwitchStable(50); // Deterministic 50ms check

  if (switchStable) {
    Serial.println("GRASP_OK switch=1");
  } else {
    Serial.println("GRASP_FAIL switch=0");
  }
}
```

**Key change:** We're not looking for "switch went LOW sometime during close." We're checking at the end: "Is the switch still being pressed with stable contact?" That filters out bounce and only confirms a real grasp. The fixed-count loop also guarantees the check returns in a bounded ~50ms, so it can't stall if the lever keeps chattering.

## Part 4: Jetson Integration

Jetson sends simple serial commands:

```
CLOSE_GRIPPER
```

Arduino responds:

```
GRASP_OK switch=1 max_left=150 max_right=0
GRASP_FAIL switch=0 max_left=0 max_right=0
```

Jetson reads the response and uses it to decide next state:

- `GRASP_OK` → proceed to lift/retreat
- `GRASP_FAIL` → retry once or log failure

Python code provided in docs above.

## Part 5: Week 2 (Optional FSR Refinement)

If time allows, add the two FSR402 sensors (already ordered):

- Mount one on each claw finger interior with foam overlay
- Wire as voltage dividers (FSR + 10kΩ resistor to Arduino ADC)
- Empirically calibrate thresholds by collecting baseline (empty close) and object data
- Upgrade logic to: `GRASP_OK` if microswitch contact OR (FSR peak + FSR hold)

## Timeline

- **Today:** Order parts (already done)
- **Tomorrow:** Bracket arrives, buy epoxy/wire/foam from hardware store
- **Tuesday:** Microswitch and FSRs arrive
- **Tue-Wed (Week 1):** Mount bracket, wire microswitch, test debounce logic
- **Wed-Thu:** Integrate with Arduino, test grasp verification end-to-end
- **Friday:** Film demo with working microswitch verification
- **Week 2 (optional):** Add FSRs for richer signal and portfolio story

## Success Criteria

- Robot closes claw on object → microswitch lever is pressed → Arduino reports `GRASP_OK`
- Robot closes claw on empty air → no contact → Arduino reports `GRASP_FAIL`
- Jetson receives response and makes correct decision (proceed vs. retry)
- Demo video shows: SCAN → GRASP → VERIFY (tactile) → RETREAT → DELIVER
