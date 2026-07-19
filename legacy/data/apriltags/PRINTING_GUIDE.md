# AprilTag Printing & Installation Guide

## Files

- `apriltags.pdf` — Main document with all 6 tags (one per page)
- `tag_0.png` through `tag_5.png` — Individual high-resolution images (optional)

## Printing Instructions

### ✅ DO:
1. **Print at 100% scale** — Use "Actual Size" or "100% scale" in print settings
2. **Use white paper** — 8.5" × 11" (A4) standard printing paper
3. **Print in color or B&W** — Both work fine (B&W is sufficient)
4. **Print one tag per page** — Each tag is 10cm × 10cm
5. **Use good quality printer** — Ensure crisp black lines for detection

### ❌ DON'T:
- **DO NOT scale to fit page** — Keep 100% scale
- **DO NOT use glossy paper** — Can cause glare/detection issues
- **DO NOT crop margins** — Leave white border for detection

---

## Tag Assignment

| Tag ID | Object | Notes |
|--------|--------|-------|
| **0** | Prescription Bottle A | Primary demo target |
| **1** | Prescription Bottle B | Secondary bottle |
| **2** | Keys | Small object test |
| **3** | Remote Control | Common household item |
| **4** | Coffee Mug | Large fragile object |
| **5** | Package/Delivery | Cardboard box |

---

## Installation Steps

### Materials Needed:
- ✂️ Scissors (for cutting)
- 📌 Laminating sheets (optional but recommended)
- 🔗 Strong tape or adhesive
- 🎯 Clear laminating pouches (optional)

### Process:

1. **Cut out the tag**
   - Leave the white border intact
   - Cut along the outer edge of the white border
   - Size: exactly 10cm × 10cm (measure to verify)

2. **Laminate (optional but recommended)**
   - Use self-adhesive laminating sheets
   - Provides waterproof protection
   - Helps with detection (flat surface)
   - Prevents wear and creasing

3. **Attach to object**
   - Clean the surface (remove dust/oils)
   - Use strong tape (Scotch, Gorilla tape) or contact cement
   - **Attach flat to the object** — must be perpendicular to camera
   - **Avoid creases or folds** — corners must be flat
   - **Avoid covering reflective surfaces** — matte background is best

4. **Test detection**
   - Position in front of robot camera
   - Run `python3 test_apriltag_detection.py --camera`
   - Should detect tag with >80% confidence

---

## Detection Parameters

| Parameter | Value | Notes |
|-----------|-------|-------|
| **Family** | 36h11 | 36-bit payload, 11 check bits |
| **Physical Size** | 10cm × 10cm | Measured edge-to-edge of black border |
| **Detection Range** | 0.5–3m | Depends on camera, lighting, tag size |
| **Min Confidence** | 0.3 | Normalized from decision margin |
| **Optimal Angle** | 0–30° | Keep tags mostly perpendicular to camera |

---

## Troubleshooting

### "No tags detected"

1. **Check tag size** — Verify printed at 100% scale (10cm × 10cm)
2. **Check contrast** — Ensure sharp black lines, white background
3. **Check lighting** — Tags need good lighting (not dark, not backlit)
4. **Check attachment** — Ensure tag is flat, no creases or folds
5. **Check angle** — Keep tag mostly facing camera (within 30°)

### "Detection is unreliable"

1. **Laminate the tag** — Protects from damage, improves flatness
2. **Clean the camera lens** — Dust reduces detection range
3. **Improve lighting** — Use side lighting, avoid shadows
4. **Verify 10cm size** — Use ruler to confirm exact size

### "Tag detected but position is wrong"

1. **Camera calibration** — Robot uses ~500px focal length (estimate)
2. **Check image resolution** — Expected 1280×720
3. **Verify tag is flat** — Even slight bends cause pose errors

---

## Integration with Robot

Once printed and attached:

1. **Place object in robot's view**
2. **Run autonomy state machine** — Will detect tag in <100ms
3. **Robot extracts tag center** — Uses for gripper pan/tilt
4. **Gripper approaches** — Moves to tag center position
5. **Grasp executes** — Closes claw to lift object

Speed: **<100ms detection + motion** vs 13.5s for Molmo fallback

---

## Questions?

See `APRILTAG_INTEGRATION.md` for technical details.

---

**Generated:** May 24, 2026
**AprilTag Family:** 36h11
**Print Resolution:** 300 DPI
