.PHONY: help test

# The gen-1 Makefile (watch/classify workflow, bot.main targets) lives in
# legacy/Makefile. See MAP.md for the live/legacy split.

help:
	@echo "AccessBot — common tasks"
	@echo ""
	@echo "  make test        Run the local test suite (Mac-safe, no robot needed)"
	@echo ""
	@echo "  On the Jetson, run the robot with:  python3 -u control_ui.py"
	@echo "  Headless autonomy:                  python3 run_autonomy.py"

test:
	pytest tests/ -v
