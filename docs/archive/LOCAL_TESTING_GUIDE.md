# Local Testing Before Jetson Deployment

**Before SCP'ing to Jetson, run these tests on your laptop to validate everything works.**

Total time: ~5 minutes

---

## Quick Test Suite

### 1. Full Configuration Validation

```bash
cd ~/porch-patrol
python3 -m bot.validate_deployment
```

**What it tests:**
- ✓ All required packages installed
- ✓ Configuration loads correctly  
- ✓ Object type cleanup logic works
- ✓ Mock hardware mode available
- ✓ Log directory is writable
- ✓ Relative imports work correctly

**Expected output:**
```
============================================================
✅ ALL VALIDATION TESTS PASSED
============================================================
```

---

### 2. Mock Inference Pipeline (No API Keys Needed)

```bash
cd ~/porch-patrol
python3 -m bot.test_mock_inference
```

**What it tests:**
- ✓ Object type extraction and cleaning
- ✓ DroppedObjectResult dataclass works
- ✓ JSON serialization for logging
- ✓ Pipeline structure is sound

**Expected output:**
```
✅ Mock Inference Pipeline Test PASSED
```

---

### 3. Real Inference Pipeline (Requires API Keys)

The `.env` file is already configured with your API keys. The test_inference.py automatically loads it:

```bash
cd ~/porch-patrol
python3 -m bot.test_inference data/test_images/Mug.jpg
```

**How it works:**
- `load_dotenv()` is called BEFORE importing modules that need environment variables
- `override=True` forces environment variables to be loaded even if already set to empty
- CONFIG is imported AFTER load_dotenv() so it reads the correct values

**Expected output:**
```
📊 Results:
   Object Type:   mug
   Confidence:    0.80
   Location:      center of image, approximately 1 foot from camera
   ...
✅ Inference pipeline test successful!
```

**If you get "ANTHROPIC_API_KEY not set":**
```bash
# Verify .env exists and has your API key
cat .env | grep ANTHROPIC_API_KEY

# Clear any stale environment variables and try again
unset ANTHROPIC_API_KEY DROPPED_OBJECT_ENDPOINT PORCH_ENDPOINT_URL
python3 -m bot.test_inference data/test_images/Mug.jpg
```

---

### 4. Mock Mode Testing (No API Keys)

Test with mock hardware enabled:

```bash
cd ~/porch-patrol
PORCH_MOCK=1 python3 -m bot.test_inference --mock data/test_images/Mug.jpg
```

**Expected output:**
```
📊 Results:
   [mock results with default values]
✅ Inference pipeline test successful!
```

---

## Full Test Sequence (Copy & Paste)

Run all tests in order:

```bash
cd ~/porch-patrol

echo "🧪 Test 1: Configuration Validation"
python3 -m bot.validate_deployment && echo "✓ PASSED\n" || exit 1

echo "🧪 Test 2: Mock Inference Pipeline"
python3 -m bot.test_mock_inference && echo "✓ PASSED\n" || exit 1

echo "🧪 Test 3: Real Inference (if .env is filled)"
if grep -q "sk-ant-" .env 2>/dev/null; then
    python3 -m bot.test_inference data/test_images/Mug.jpg && echo "✓ PASSED\n" || exit 1
else
    echo "⊘ Skipping (no ANTHROPIC_API_KEY in .env)\n"
fi

echo "✅ ALL LOCAL TESTS PASSED - Ready for Jetson deployment!"
```

---

## Individual Test Commands

```bash
# Just imports
python3 -c "from bot.inference_client import DroppedObjectClient; print('✓ OK')"

# Just config
python3 -c "from bot.config import CONFIG; print(f'✓ Config loaded: {len(CONFIG.__dict__)} fields')"

# Just .env loading
python3 -c "from dotenv import load_dotenv; load_dotenv(); print('✓ .env loaded')"

# Just object type cleanup
python3 << 'EOF'
test = "I think it is a mug"
cleaned = test.strip().lower().split()[-1].rstrip(".,;:!?'\"")
print(f"✓ Object cleanup: '{test}' → '{cleaned}'")
EOF
```

---

## Troubleshooting Local Tests

### "ModuleNotFoundError: No module named 'anthropic'"

```bash
pip install anthropic requests pillow python-dotenv
```

### "No test images found"

```bash
# Create a minimal test image
python3 << 'EOF'
from PIL import Image
img = Image.new('RGB', (100, 100), color='red')
img.save('data/test_images/test.jpg')
EOF
```

### "ANTHROPIC_API_KEY not set"

Either:
1. Fill in `.env` with your real key
2. Or just run mock tests (which don't need keys)

```bash
# Mock tests don't need keys
PORCH_MOCK=1 python3 -m bot.test_inference --mock data/test_images/test.jpg
```

### "Permission denied: data/logs"

```bash
mkdir -p data/logs
chmod 755 data/logs
```

---

## What Each Test Validates

| Test | Purpose | Needs API Keys? |
|------|---------|-----------------|
| `validate_deployment` | Imports, config, file structure | ❌ No |
| `test_mock_inference` | Pipeline structure with mock data | ❌ No |
| `test_inference` (mock) | Full pipeline with PORCH_MOCK=1 | ❌ No |
| `test_inference` (real) | Real Claude + Modal calls | ✅ Yes |

---

## Next Steps

Once all tests pass locally:

```bash
# 1. Verify .env is ready (if doing real inference test)
cat .env | grep -E "ANTHROPIC_API_KEY|DROPPED_OBJECT_ENDPOINT"

# 2. Copy to Jetson
scp -r bot/ requirements.txt .env.example DEPLOYMENT.md LOCAL_TESTING_GUIDE.md \
    jetson@192.168.1.100:/home/jetson/porch-patrol/

# 3. Follow DEPLOYMENT.md on Jetson
```

---

## CI/CD Equivalent

For automated testing (GitHub Actions, etc.):

```bash
#!/bin/bash
set -e

python3 -m bot.validate_deployment
python3 -m bot.test_mock_inference
PORCH_MOCK=1 python3 -m bot.test_inference --mock data/test_images/Mug.jpg

echo "✅ All tests passed"
```

---

**Status:** ✅ All tests created and working  
**Ready to deploy:** Once tests pass locally
