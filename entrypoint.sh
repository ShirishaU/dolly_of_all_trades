#!/bin/bash
# Start live trader in background, then run dashboard as main process (keeps container alive)
mkdir -p logs database

# Initialise runtime JSON files if missing (e.g. fresh persistent volume on first deploy).
# These are NOT in the image (excluded by .dockerignore) so must be seeded here.
init_json() {
    local path="$1"
    local default="$2"
    if [ ! -f "$path" ]; then
        echo "[startup] Initialising $path"
        echo "$default" > "$path"
    fi
}
init_json database/manual_xi.json         '{}'
init_json database/locked_predictions.json '{}'
init_json database/model_convictions.json  '{}'
init_json database/live_state.json         '{"live_matches":[],"signals":[]}'
init_json database/seen_matches.json       '[]'
init_json database/player_match_log.json   '{}'
init_json database/player_stats_t20b.json  '{}'
init_json database/player_stats_2026.json  '{}'

echo "[startup] Clearing cache for fresh start..."
# Clear Python cache
find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find . -type f -name "*.pyc" -delete 2>/dev/null || true

echo "[startup] ✓ Filter: Women's T20 cricket only"
echo "[startup] Starting live trader..."
python3 live_trader.py >> logs/trader.log 2>&1 &

echo "[startup] Starting dashboard..."
exec python3 dashboard/app.py
