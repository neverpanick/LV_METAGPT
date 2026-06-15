#!/bin/bash
# Starts the AgentForge Next.js frontend on http://localhost:3001
set -e
echo "Starting AgentForge Frontend..."
cd "$(dirname "$0")/frontend"

if [ ! -d "node_modules" ]; then
  echo "ERROR: frontend/node_modules not found. Run:  npm install"
  exit 1
fi

exec npm run dev -- -p 3001
