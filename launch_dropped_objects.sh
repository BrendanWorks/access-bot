#!/bin/bash
# Launch the dropped objects web page

cd "$(dirname "$0")"

# Find an available port
PORT=8001
while netstat -tuln 2>/dev/null | grep -q ":$PORT "; do
  PORT=$((PORT + 1))
done

echo "🚀 Starting web server on http://localhost:$PORT"
echo "📁 Serving: ui/dropped-objects.html"
echo ""
echo "Press Ctrl+C to stop"
echo ""

# Simple Python HTTP server
python3 -m http.server $PORT --directory ui &
SERVER_PID=$!

# Open in browser (macOS)
sleep 1
if command -v open &> /dev/null; then
  open "http://localhost:$PORT/dropped-objects.html"
fi

# Wait for server
wait $SERVER_PID
