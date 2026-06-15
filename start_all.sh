#!/bin/bash
# Launches the AgentForge backend and frontend in two Terminal windows,
# then opens the app in your browser.
echo "Starting AgentForge..."
DIR="$(cd "$(dirname "$0")" && pwd)"

osascript -e "tell app \"Terminal\" to do script \"cd '$DIR' && ./start_backend.sh\""
osascript -e "tell app \"Terminal\" to do script \"cd '$DIR' && ./start_frontend.sh\""

echo "Backend  -> http://localhost:8000"
echo "Frontend -> http://localhost:3001"
echo "Opening browser..."
sleep 5
open http://localhost:3001
