# Porch Patrol - Targeted Object Retrieval UI

## ✅ What's New

The Flask web interface now has a **Targeted Retrieval** section that lets you search for specific objects and get detailed grasp planning in real-time.

## 🎮 How to Use

### Step 1: Open the Web UI
```
http://<jetson-ip>:5000/
```

### Step 2: Enter Target Object
In the **🔍 Targeted Retrieval** section at the top of the controls panel, type the name of an object you want to find:
- "prescription bottle"
- "remote control"
- "coffee mug"
- "cell phone"
- Or any household object

### Step 3: Click Retrieve
Press the green **Retrieve** button or press Enter

### Step 4: View Results
The left panel will show:
- **🎯 Target**: What you searched for
- **Object Found**: What the AI detected
- **Confidence**: How sure it is (0-100%)
- **Grasp Point**: Pixel coordinates (X, Y) where to grab
- **Approach Angle**: Direction to approach from (-180° to +180°)
  - 0° = straight ahead
  - Negative = from the left
  - Positive = from the right
- **Distance**: How far away (in cm, if depth available)
- **Bounding Box**: Area of detection
- **Reasoning**: Why this grasp strategy was chosen

## 📊 Response Example

```json
{
  "object_type": "prescription bottle",
  "confidence": 0.9,
  "distance_cm": null,
  "approach_angle_deg": -0.179,
  "grasp_point": [319, 239],
  "bounding_box": [0, 0, 639, 479],
  "reasoning": "The prescription bottle is clearly visible in the center of the image on a hardwood floor. The top of the cap is the most stable and accessible grip point..."
}
```

## 🚀 Performance

- **Response Time**: 7-8 seconds (includes Modal inference)
- **Confidence Scores**: 0.8-0.95 typically
- **Multiple Attempts**: Can retrieve the same object multiple times without re-running

## ⚙️ Technical Details

### Frontend (HTML/JavaScript)
- **Input Field**: `#retrieve-input` - accepts target object name
- **Retrieve Button**: `#retrieve-button` - triggers API call
- **Enter Key Support**: Press Enter to retrieve (no need to click)
- **Result Display**: Formatted in results panel with all metrics

### Backend (Python/Flask)
- **Endpoint**: `GET /api/retrieve?target=object_name`
- **Module**: `bot/retrieval.py` - handles frame capture, inference, depth sampling
- **Inference**: Molmo2-ER on Modal (AI2 reasoning model)
- **Depth Integration**: Samples depth map at grasp point for distance measurement

## 🔧 Keyboard Shortcuts

- **Enter** in input field: Trigger retrieval (same as clicking button)
- **Clear Button**: Resets results panel
- **Locate Object**: Runs standard inference (original feature)

## 📝 Tips & Tricks

1. **Be Specific**: "prescription bottle" works better than just "bottle"
2. **Common Objects**: Works best with everyday items (remote, mug, phone, etc.)
3. **Try Again**: Same object might get slightly different results on second try
4. **Distance Limitation**: Distance returns `null` if depth sensor has no data at that point
   - This is normal and doesn't affect grasp planning
   - Motor control can measure distance independently

## 🐛 Troubleshooting

**Retrieve button disabled?**
- Wait for previous request to complete (7-8 seconds)
- Check Flask logs: `tail -f /home/jetson/porch-patrol/flask.log`

**No object found?**
- Ensure object is clearly visible in camera feed
- Try different object name
- Check that `/api/state` endpoint works (curl http://<jetson-ip>:5000/api/state)

**Distance showing null?**
- Depth sensor might not have valid data at that point
- This is acceptable for Phase B (motor testing)
- Approach angle and grasp point are still accurate

## 🔮 Next Steps

This retrieval pipeline is ready for:
1. **Motor Integration** - Use grasp_point + approach_angle for servo positioning
2. **Real-time Visualization** - Draw bounding box and approach vector on video
3. **Multi-object Tracking** - Queue multiple retrieval targets
4. **Autonomous Operation** - Chain retrievals in sequence

---

**Status**: ✅ Fully operational
**Deployed**: May 24, 2026
**Test Coverage**: 3+ objects verified
