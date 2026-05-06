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
	@echo "  make modal-test      Hit the deployed endpoint with a test image"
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
