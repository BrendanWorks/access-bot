# Test Scenarios — Staged Photos

For prompt iteration and demo footage. Capture before hardware is fully assembled — you can iterate on the Modal app using staged photos alone.

## Capture Plan (10–15 photos)

Capture from approximately the same camera angle the bot will eventually have (low, ~1 ft off the ground, looking outward from porch toward walkway).

### Control / Negative Cases
1. **Empty porch, daytime** — no people, package on porch
2. **Empty porch, dusk/night** — no people, package on porch (low light)
3. **Pedestrian walking past** — person on sidewalk, NOT entering porch

### Delivery
4. **Delivery driver approaching** — person carrying box, walking toward porch
5. **Delivery driver placing package** — person bent over near package
6. **Delivery driver leaving** — person walking away from porch, no package

### Pickup (homeowner)
7. **Homeowner approaching package** — you, walking toward porch from house
8. **Homeowner picking up package** — you, lifting the package
9. **Homeowner with package** — you, holding it, walking back inside

### Suspicious
10. **Person lingering** — someone standing near porch, not interacting
11. **Person inspecting** — someone leaning over package but not lifting

### Theft
12. **Person grabbing package** — staged, friend grabs your fake package
13. **Person leaving with package** — friend walking away with package
14. **Person looking around evasively** — friend acting "shifty"

### Edge Cases
15. **Multiple people** — delivery driver + homeowner both present
16. **Bad weather** — rain, snow, glare (if available)

## Tips

- **Use a stand-in package** — old Amazon box with packing tape works fine
- **Recruit a friend** for the suspect role; do NOT use a stranger
- **Vary distances** — close, medium, far
- **Vary times of day** — bright sun, overcast, dusk; lighting matters
- **Same camera angle** for the demo set — easier to compare

## Naming Convention

Save under `data/test_images/` with clear names:

```
data/test_images/
  01_empty_day.jpg
  02_empty_night.jpg
  03_pedestrian_passing.jpg
  04_delivery_approach.jpg
  05_delivery_placing.jpg
  06_delivery_leaving.jpg
  07_homeowner_approach.jpg
  08_homeowner_picking_up.jpg
  09_homeowner_walking_back.jpg
  10_suspicious_lingering.jpg
  11_suspicious_inspecting.jpg
  12_theft_grabbing.jpg
  13_theft_leaving.jpg
  14_theft_evasive.jpg
  15_multiple_people.jpg
```

## Use for Prompt Iteration

Once you have these 15 photos:

```bash
# Deploy Modal app
make modal-deploy

# Set the endpoint URL
export PORCH_ENDPOINT_URL=https://...modal.run

# Run inference on each test image
for img in data/test_images/*.jpg; do
  echo "=== $img ==="
  python scripts/test_inference.py "$img"
done
```

Build a small spreadsheet or markdown table of expected vs. actual classifications. Iterate on `modal_app/prompts.py` until you hit ≥75% accuracy on the labeled set.

This work is doable BEFORE the Jetson arrives.
