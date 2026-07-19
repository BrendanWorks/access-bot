.PHONY: help install install-bot test lint modal-deploy modal-test bot-run \
        bot-test-camera bot-test-motors bot-test-servos bot-test-lights bot-test-audio bot-test-e2e \
        clean-logs

help:
	@echo "Porch Patrol — common tasks"
	@echo ""
	@echo "Local (laptop/dev):"
	@echo "  make install         Install local Python deps"
	@echo "  make test            Run pytest"
	@echo "  make modal-deploy    Deploy the Modal inference app"
	@echo "  make modal-deploy-fresh  Stop running app + redeploy (forces fresh container)"
	@echo "  make modal-test IMG=...  Hit endpoint with a test image"
	@echo "  make watch           Auto-classify new images in data/test_images/ (continuous)"
	@echo "  make watch-once      Process new images and exit"
	@echo "  make watch-reprocess Clear cache and reclassify everything"
	@echo "  make ui              Launch local browser UI at http://localhost:8000"
	@echo ""
	@echo "Jetson (bot):"
	@echo "  make install-bot     Install bot deps on the Jetson"
	@echo "  make bot-test-camera"
	@echo "  make bot-test-motors"
	@echo "  make bot-test-servos"
	@echo "  make bot-test-lights"
	@echo "  make bot-test-audio"
	@echo "  make bot-test-e2e    Capture frame, call Modal, print decision"
	@echo "  make bot-run         Run the main porch-patrol loop"
	@echo ""
	@echo "Maintenance:"
	@echo "  make clean-logs      Delete data/logs/*.jsonl"

install:
	pip install -r requirements.txt

install-bot:
	bash scripts/setup_jetson.sh

test:
	pytest tests/ -v

modal-deploy:
	modal deploy modal_app/inference.py

modal-test:
	@if [ -z "$$IMG" ]; then echo "Usage: make modal-test IMG=path/to/image.jpg"; exit 1; fi
	python scripts/test_inference.py $$IMG

modal-deploy-fresh:
	modal app stop -y porch-patrol-inference || true
	modal deploy -m modal_app.inference

watch:
	python scripts/watch_and_classify.py

watch-once:
	python scripts/watch_and_classify.py --once

watch-reprocess:
	python scripts/watch_and_classify.py --once --reprocess-all

ui:
	@command -v open >/dev/null && (sleep 1 && open http://localhost:8000) &
	uvicorn ui.server:app --host 127.0.0.1 --port 8000 --reload

bot-test-camera:
	python3 scripts/test_camera.py

bot-test-motors:
	python3 scripts/test_motors.py

bot-test-servos:
	python3 scripts/test_servos.py

bot-test-lights:
	python3 scripts/test_lights.py

bot-test-audio:
	python3 scripts/test_audio.py

bot-test-e2e:
	python3 scripts/test_e2e.py

bot-run:
	python3 -m bot.main

clean-logs:
	rm -f data/logs/*.jsonl
