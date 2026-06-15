#!/bin/bash
# Starts the AgentForge FastAPI backend on http://localhost:8000
set -e
echo "Starting AgentForge Backend..."
cd "$(dirname "$0")/backend"

if [ ! -d "venv" ]; then
  echo "ERROR: backend/venv not found. Run:  python3.11 -m venv venv && source venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi

source venv/bin/activate
exec uvicorn main:app --host 0.0.0.0 --port 8000 --reload
