#!/bin/bash
# Start live trader in background, then run dashboard as main process (keeps container alive)
mkdir -p logs database

echo "[startup] Starting live trader..."
python3 live_trader.py >> logs/trader.log 2>&1 &

echo "[startup] Starting dashboard..."
exec python3 dashboard/app.py
