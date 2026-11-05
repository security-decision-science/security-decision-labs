#!/bin/bash

# FAIR Risk Quantification Tool - Quick Start Script
# Starts API server (FastAPI) + frontend (Vite)

set -e

echo "Starting FAIR Risk Quantification Tool..."
echo ""

# --- FRONTEND DEPENDENCIES -------------------------------------------------

if [ ! -d "node_modules" ]; then
  echo "First-time setup detected - installing frontend dependencies..."
  npm install
  echo ""
fi

# --- BACKEND DEPENDENCIES --------------------------------------------------

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment and installing dependencies..."
  python3 -m venv .venv
  # shellcheck disable=SC1091
  source .venv/bin/activate
  pip install -e .
  pip install -r risk_service/requirements.txt
  deactivate
  echo ""
fi

echo "Dependencies ready!"
echo ""
echo "Starting services..."
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:5173"
echo ""
echo "Press Ctrl+C to stop both services"
echo ""

# --- START BACKEND ---------------------------------------------------------

# shellcheck disable=SC1091
source .venv/bin/activate

uvicorn risk_service.app:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# Give API server a moment to start
sleep 2

# --- START FRONTEND --------------------------------------------------------

npm start &
FRONTEND_PID=$!

# --- OPTIONAL: OPEN BROWSER ------------------------------------------------

if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "http://localhost:5173" >/dev/null 2>&1 || true
elif [[ "$OSTYPE" == "darwin"* ]]; then
  open "http://localhost:5173" >/dev/null 2>&1 || true
fi

# --- WAIT FOR BOTH PROCESSES ----------------------------------------------

wait $BACKEND_PID $FRONTEND_PID
