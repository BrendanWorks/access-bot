#!/bin/bash
#
# AccessBot Demo Simulator Launcher
#
# Starts the Flask demo simulator on http://localhost:5001
# Shows interactive UI with 4 scenarios: Banana, Keys, Phone, Wildcard
#
# Usage:
#   ./run_demo.sh              # Run demo simulator
#   ./run_demo.sh --help       # Show this help
#

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Show help if requested
if [[ "$1" == "-h" || "$1" == "--help" ]]; then
    cat << 'EOF'
AccessBot Demo Simulator Launcher

Starts a local Flask server with a beautiful web UI for demoing the AccessBot
without requiring hardware. Perfect for presentations and testing.

Features:
  • 4 pre-configured scenarios (Banana 95%, Keys 80%, Phone 85%, Wildcard 70%)
  • ~15 second simulation per scenario with realistic inference timing
  • Live status indicator, timer, and results display
  • Dark theme with cyan/lime neon accents
  • Mobile-friendly responsive design
  • Real-time updates via WebSocket polling

Usage:
  ./run_demo.sh              # Start demo simulator on http://localhost:5001
  ./run_demo.sh --help       # Show this help

Instructions:
  1. Run: ./run_demo.sh
  2. Open: http://localhost:5001 in your browser
  3. Select scenarios and click "Start"
  4. Watch the realistic 15-second inference simulation
  5. Press Ctrl+C to stop the server

Requirements:
  • Python 3.9+
  • Flask (installed automatically if missing)
  • Virtual environment recommended (but optional)

EOF
    exit 0
fi

echo "🤖 AccessBot Demo Simulator"
echo "=============================="
echo ""

# Activate virtual environment if it exists
if [[ -f ".venv/bin/activate" ]]; then
    echo "📦 Activating virtual environment..."
    source .venv/bin/activate
else
    echo "⚠️  No virtual environment found at .venv/"
    echo "   Tip: Create one with: python3 -m venv .venv"
    echo "   Then: source .venv/bin/activate && pip install -r requirements.txt"
    echo ""
fi

# Install dependencies if needed
echo "📥 Checking dependencies..."
python3 -c "import flask" 2>/dev/null || {
    echo "   Flask not found. Installing..."
    pip install flask -q
}

echo "   ✓ Flask installed"
echo ""

# Show startup message
echo "🚀 Starting server on http://localhost:5001"
echo "📝 Press Ctrl+C to stop"
echo ""
echo "═══════════════════════════════════════════════════════════════"
echo ""

# Run the Flask app
python3 demo_sim_local.py
