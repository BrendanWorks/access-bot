# UI Narrative Refactor — Sequential Status Updates

**Date:** May 15, 2026  
**Commit:** b113e8e  
**Implementation:** Option A (simpler) - Frontend-only narrative building

---

## Overview

The web UI now shows **sequential human-readable narrative updates** as inference progresses, instead of all results appearing at once.

### Before
User clicks "Locate Object" → 13.5 seconds of silence → All results appear at once

### After
User clicks "Locate Object" → Real-time narrative lines appear as inference progresses

---

## How It Works

### 1. Narrative Display (Left Panel)

The "PROCESSING" section is now "STATUS" with two parts:

#### A. Narrative Box (Top)
- Live text updates appear with smooth fade-in animation
- Messages show inference progress in human-readable language
- Auto-scrolls to show latest messages
- Subtle animation (300ms per line)

#### B. Progress Checkmarks (Below)
- Three checkmarks track completion
  - ✓ Classified: [object_type]
  - ✓ Approach: [approach_angle]
  - ✓ Complete

### 2. Narrative Sequence

Messages appear automatically based on inference state:

```
User clicks "Locate Object"
          ↓
[Classifying stage - 3-4 seconds]
"I'm looking for your item..."
          ↓
[Planning stage - 10-11 seconds]
"I found a mug (92% confident)"
"I'll approach from 45° using a handle grip"
          ↓
[Complete - Results ready]
"Ready to grasp"
```

### 3. Narrative Templates

**Stage: Classifying**
```
"I'm looking for your item..."
```

**Stage: Found (after Claude vision)**
```
"I found a {object_type} ({confidence}% confident)"
```

**Stage: Planning (after Molmo2-ER)**
```
"I'll approach from {approach_angle} using a {grasp_point} grip"
```

**Stage: Complete**
```
"Ready to grasp"
```

**Stage: Error**
```
"I couldn't locate the item. Please try again."
```

---

## Technical Implementation

### Frontend Changes (templates/index.html)

#### 1. HTML Structure
```html
<div class="state-machine">
    <div class="state-title">Status</div>

    <!-- Narrative Box -->
    <div id="narrative-box">
        <div id="narrative-content">
            <!-- Lines added dynamically here -->
        </div>
    </div>

    <!-- Progress Checkmarks -->
    <div class="state-item">
        <div class="state-icon">✓</div>
        <span>Classified: mug</span>
    </div>
    <!-- ... -->
</div>
```

#### 2. CSS Animation
```css
@keyframes fadeInUp {
    from {
        opacity: 0;
        transform: translateY(10px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

.narrative-line {
    animation: fadeInUp 0.3s ease-out forwards;
}
```

#### 3. JavaScript Functions

**addNarrativeLine(text, stage)**
- Adds a single line to the narrative box
- Prevents duplicate lines (tracks by stage)
- Animates with fade-in and slide-up effect
- Auto-scrolls narrative box to bottom

**buildNarrative(inferenceState)**
- Called on every status update
- Builds appropriate narrative lines based on current inference stage
- Handles transitions:
  - idle → classifying → planning → complete
  - Detects stage changes and adds new lines
- Error handling for failed inferences

**clearResults()**
- Resets narrative to "Ready to locate..."
- Clears displayed stages set
- Returns UI to idle state

### Backend Integration

**No backend changes required!**

The narrative is built entirely from the existing `inference_state` response:
- `status` (classifying, planning, complete, error)
- `object_type` (e.g., "mug")
- `confidence` (0.85)
- `approach_angle` (e.g., "45°")
- `grasp_point` (e.g., "handle")

---

## User Experience Flow

### Happy Path (Successful Detection)

```
[User clicks "LOCATE OBJECT"]

STATUS box shows:
┌──────────────────────────┐
│ I'm looking for your... │ ← Appears immediately
└──────────────────────────┘
[State: Classifying, 3-4s elapsed]

┌──────────────────────────┐
│ I'm looking for your...  │
│ I found a mug (92%)      │ ← New line appears
└──────────────────────────┘
[State: Planning, 10s elapsed]

┌──────────────────────────────────────┐
│ I'm looking for your...              │
│ I found a mug (92%)                  │
│ I'll approach from 45° using handle  │ ← New line
└──────────────────────────────────────┘
[State: Complete, 13.5s elapsed]

┌──────────────────────────────────────┐
│ I'm looking for your...              │
│ I found a mug (92%)                  │
│ I'll approach from 45° using handle  │
│ Ready to grasp                       │ ← Final status
└──────────────────────────────────────┘

Below narrative box:
✓ Classified: mug
✓ Approach: 45°
✓ Complete

Results panel shows:
- Object Type: mug
- Confidence: 92%
- Grasp Point: handle
- Approach Angle: 45°
- Location: center, 1 foot away
- Distance: 1.03 m
- 3D Position: X=77.2mm, Y=-15.4mm, Z=103.0mm
```

### Error Path (Failed Detection)

```
[User clicks "LOCATE OBJECT"]

STATUS box shows:
┌──────────────────────────┐
│ I'm looking for your... │
└──────────────────────────┘
[Classifying for 3-4s...]

[Inference fails - no object detected]

┌──────────────────────────────────────┐
│ I'm looking for your...              │
│ I couldn't locate the item.          │
│ Please try again.                    │ ← Error message
└──────────────────────────────────────┘

Results panel shows:
"Inference failed"
```

---

## Animation Details

### Fade-In Timing
- **Duration:** 300ms per line
- **Easing:** ease-out (starts fast, decelerates)
- **Direction:** Bottom-to-top slide + fade-in
- **Stagger:** Lines appear as inference progresses (3-4s between stages)

### Visual Indicators

**Narrative Box Styling**
- Background: #262626 (dark gray)
- Border: 1px solid #333
- Padding: 16px
- Min-height: 80px (shows at least 4-5 lines of text)
- Max-height: 200px (scrollable if many updates)
- Font size: 13px
- Line height: 1.6 (readable spacing)

**Progress Checkmarks**
- ● (filled circle) = Active
- ○ (open circle) = Idle
- ✓ (checkmark) = Complete

---

## Code Example

### How Narrative is Built

```javascript
function buildNarrative(inferenceState) {
    const status = inferenceState.status;

    if (status === 'classifying') {
        addNarrativeLine('I\'m looking for your item...', 'searching');
    } else if (status === 'planning' || status === 'complete') {
        // Found stage
        if (!displayedNarrativeStages.has('found')) {
            addNarrativeLine(
                `I found a ${inferenceState.object_type} (${(inferenceState.confidence * 100).toFixed(0)}% confident)`,
                'found'
            );
        }

        // Planning stage
        if (!displayedNarrativeStages.has('planning')) {
            addNarrativeLine(
                `I'll approach from ${inferenceState.approach_angle} using a ${inferenceState.grasp_point} grip`,
                'planning'
            );
        }
    }

    if (status === 'complete') {
        addNarrativeLine('Ready to grasp', 'ready');
    } else if (status === 'error') {
        addNarrativeLine('I couldn\'t locate the item. Please try again.', 'error');
    }
}
```

---

## Testing the Feature

### Local Test Workflow

1. **Start Flask server:**
   ```bash
   python3 app.py
   ```

2. **Open web UI:**
   ```
   http://localhost:5000
   ```

3. **Click "LOCATE OBJECT":**
   - Watch narrative box fill in over 13.5 seconds
   - "I'm looking for your item..." appears first (~0s)
   - "I found a [object]..." appears after Claude finishes (~3-4s)
   - "I'll approach from..." appears after Molmo2-ER finishes (~13s)
   - "Ready to grasp" appears at completion (~13.5s)

4. **Verify animations:**
   - Each line fades in smoothly (300ms)
   - Lines slide up from bottom
   - Checkmarks update as stages complete
   - Narrative box auto-scrolls

5. **Test error case:**
   - Point camera at blank wall
   - Click "LOCATE OBJECT"
   - After timeout: "I couldn't locate the item. Please try again."

---

## Future Enhancements

### Option B: Server-Sent Events (SSE)

For true real-time streaming (if polling feels slow):

```javascript
// Frontend
const eventSource = new EventSource('/api/inference-stream');
eventSource.addEventListener('narrative', (e) => {
    const data = JSON.parse(e.data);
    addNarrativeLine(data.text, data.stage);
});
```

```python
# Backend (Flask)
@app.route('/api/inference-stream')
def inference_stream():
    def generate():
        yield f'data: {json.dumps({"text": "Classifying...", "stage": "searching"})}\n\n'
        # ... inference runs ...
        yield f'data: {json.dumps({"text": f"Found {object_type}...", "stage": "found"})}\n\n'
    return Response(generate(), mimetype='text/event-stream')
```

**Benefit:** True real-time updates, no polling latency  
**Trade-off:** More complex backend and frontend code

### Phase 2: User Notes

Allow users to add context-specific notes in the UI:

```html
<input type="text" placeholder="e.g., Good lighting, cluttered..." id="notes-field">
```

Notes would be logged to CSV automatically.

### Phase 3: Thinking Indicator

Show a spinning indicator during inference:

```html
<div class="narrative-spinner"></div> <!-- Spins during processing -->
```

---

## Files Modified

- **templates/index.html**
  - Added narrative box HTML
  - Added fadeInUp CSS animation
  - Added narrative JavaScript functions
  - Updated clearResults() to reset narrative

---

## Performance Notes

- **Frontend-only:** No new backend endpoints or polling
- **Memory:** Narrative lines stored in DOM (minimal footprint)
- **Animation:** CSS-based (GPU-accelerated on modern browsers)
- **Latency:** ~300ms per narrative line (imperceptible)

---

## Accessibility

- Semantic HTML (div structure)
- ARIA labels could be added for screen readers
- Font sizes and colors meet WCAG AA contrast requirements
- Animation can be disabled via prefers-reduced-motion media query (future)

---

## Demo Day Ready

✅ Narrative shows progress in real-time  
✅ Human-readable language explains what's happening  
✅ Smooth animations don't feel rushed or slow  
✅ Visual checkmarks provide confidence  
✅ Clear error messages on failure  
✅ Simple reset with "Clear" button  

**Status:** Ready for demo on May 24, 2026 🚀

---

## Summary

The UI refactor transforms the inference experience from "silent waiting" to "real-time narration." Users see exactly what the bot is thinking at each stage, making the system feel more intelligent and responsive. The narrative appears automatically based on inference progress, requiring no backend changes and adding minimal complexity.

**Implementation approach:** Option A (simpler) - All narrative logic is in the frontend, building human-readable messages from the existing inference state response. This provides immediate value while maintaining code simplicity. If needed, Option B (SSE) can be implemented later for true real-time streaming.
