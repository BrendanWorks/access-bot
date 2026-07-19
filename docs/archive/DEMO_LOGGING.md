# Demo Results Logging

**Purpose:** Automatically track all inference results during demo day for analytics and learning

**File Location:** `~/porch-patrol/results/demo_results.csv`

---

## Overview

The Flask app automatically logs every inference result to a CSV file. This provides:
- Complete record of all detections during the demo
- Confidence scores and success rates
- Grasp planning details for each object
- Manual notes for later analysis

---

## How It Works

### Automatic Logging (After Inference)

When the Flask app completes an inference, it automatically logs:

```
Inference completes → Results stored in inference_state → 
  Logged to CSV via log_inference_result() → 
  Row appended to ~/porch-patrol/results/demo_results.csv
```

**Trigger:** Every time the user clicks "Locate Object" and inference completes.

### Manual Logging (Optional)

You can also manually log results via the `/api/log-result` endpoint:

```bash
curl -X POST http://192.168.0.174:5000/api/log-result \
  -H "Content-Type: application/json" \
  -d '{
    "filename": "porch_001.jpg",
    "object_type": "package",
    "confidence": 0.87,
    "grasp_point": "top corner",
    "approach_angle": "30°",
    "location": "left side of porch, 2 feet away",
    "success": true,
    "success_notes": "Good lighting, clear edges"
  }'
```

---

## CSV Schema

**File:** `demo_results.csv`

**Headers:**
```
timestamp,filename,object_type,confidence,grasp_point,approach_angle,location,success,success_notes
```

**Columns:**

| Column | Type | Example | Auto-Filled |
|--------|------|---------|------------|
| timestamp | ISO 8601 | `2026-05-15T14:23:45.123456` | ✅ Yes |
| filename | string | `inference_frame.jpg` | ✅ Yes (from image path) |
| object_type | string | `mug` | ✅ Yes (from Claude) |
| confidence | float | `0.85` | ✅ Yes (from Claude) |
| grasp_point | string | `handle` | ✅ Yes (from Molmo2-ER) |
| approach_angle | string | `45°` | ✅ Yes (from Molmo2-ER) |
| location | string | `center of frame, 1 foot away` | ✅ Yes (from Molmo2-ER) |
| success | boolean | `Yes` or `No` | ✅ Yes (auto if confidence > 0.7) |
| success_notes | string | `Good lighting, clear object` | ⚠️ Manual (optional) |

---

## Example CSV Output

```csv
timestamp,filename,object_type,confidence,grasp_point,approach_angle,location,success,success_notes
2026-05-15T14:23:45.123456,inference_frame.jpg,mug,0.92,handle,45°,center of frame 1 foot away,Yes,Good lighting clear object
2026-05-15T14:24:12.456789,inference_frame.jpg,box,0.78,top edge,90°,right side of frame 18 inches,Yes,Slight shadows but detectable
2026-05-15T14:25:33.789012,inference_frame.jpg,unknown,0.45,N/A,N/A,background clutter,No,Low confidence cluttered background
```

---

## Success Auto-Detection

The "success" column is automatically set based on confidence:
- **Confidence > 0.70:** `Yes`
- **Confidence ≤ 0.70:** `No`

This can be overridden manually by passing `"success": true/false` in the API request.

---

## Testing the Endpoint

### Test Script

```bash
python3 test_csv_logging.py
```

This will:
1. Log 3 test cases to the CSV
2. Display the results
3. Show CSV contents

**Requirements:**
- Flask app running on http://localhost:5000
- `requests` library (`pip install requests`)

### Manual Test

```bash
# Single request
curl -X POST http://localhost:5000/api/log-result \
  -H "Content-Type: application/json" \
  -d '{"filename":"test.jpg","object_type":"mug","confidence":0.85,"grasp_point":"handle"}'

# View response
# Expected: {"status": "success", "message": "Logged result for mug", "csv_path": "/home/..."}
```

### Check CSV

```bash
# View all logged results
cat ~/porch-patrol/results/demo_results.csv

# Count results
wc -l ~/porch-patrol/results/demo_results.csv

# View latest 5 rows
tail -5 ~/porch-patrol/results/demo_results.csv
```

---

## Demo Day Usage

### Before Demo
```bash
# Clear old results (optional)
rm ~/porch-patrol/results/demo_results.csv

# Restart Flask
bash restart.sh

# Verify CSV is created with headers
head -1 ~/porch-patrol/results/demo_results.csv
```

### During Demo
1. User clicks "Locate Object"
2. Inference runs and completes
3. **Automatically logged to CSV** — no manual action needed
4. User can optionally add notes via the web UI (future enhancement)

### After Demo
```bash
# Analyze results
python3 analyze_demo_results.py

# Generate statistics
# - Total detections: 47
# - Success rate: 85.1% (40/47)
# - Avg confidence: 0.81
# - Most common object: package (15x)
```

---

## Integration with Web UI

### Future Enhancement: Manual Notes Field

The web UI could add a "Notes" field that allows users to add context:
- "Good lighting"
- "Cluttered background"
- "Gripper test"
- "Calibration run"

This would populate the `success_notes` column with user feedback.

---

## Data Analysis

### View Summary Statistics

```bash
python3 << 'EOF'
import csv
from collections import Counter
from pathlib import Path

csv_path = Path.home() / "porch-patrol" / "results" / "demo_results.csv"

if csv_path.exists():
    with open(csv_path) as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    
    if rows:
        objects = [r['object_type'] for r in rows]
        confidences = [float(r['confidence']) for r in rows if r['confidence']]
        successes = sum(1 for r in rows if r['success'] == 'Yes')
        
        print(f"Total detections: {len(rows)}")
        print(f"Success rate: {100*successes/len(rows):.1f}%")
        print(f"Avg confidence: {sum(confidences)/len(confidences):.2f}")
        print(f"Object distribution: {dict(Counter(objects))}")
EOF
```

---

## Troubleshooting

### CSV not being created
1. Check Flask is running: `ps aux | grep python3 | grep app.py`
2. Check directory permissions: `ls -la ~/porch-patrol/results/`
3. Check logs: `tail -f ~/.porch-patrol.log | grep "csv\|log"`

### Missing rows
1. Verify inference completed: Check `inference_state["status"] == "complete"`
2. Check for errors in logs: `grep "error\|ERROR" ~/.porch-patrol.log`
3. Verify endpoint is accessible: `curl http://localhost:5000/api/state`

### CSV parsing errors
1. Check for special characters in values (quotes, commas)
2. Verify headers match expectations
3. Use LibreOffice/Excel to validate CSV format

---

## Files

- **app.py** — Flask endpoints and logging logic
  - `log_inference_result()` — Appends CSV rows
  - `/api/log-result` — Manual logging endpoint
  
- **test_csv_logging.py** — Test script with sample data

- **demo_results.csv** — Output file (created on first inference)

---

## Next Steps

### Phase 1 (Demo - May 24)
- [x] Automatic logging after each inference
- [x] CSV created on first run
- [x] Manual endpoint for testing

### Phase 2 (Analysis - May 25)
- [ ] Add notes field to web UI
- [ ] Real-time result count display
- [ ] Success rate indicator

### Phase 3 (Insights - June)
- [ ] Generate demo report (HTML summary)
- [ ] Visualize confidence distribution
- [ ] Identify high-confidence object types
- [ ] Compare performance across different lighting conditions

---

**Last Updated:** May 15, 2026  
**Status:** Ready for demo day integration
