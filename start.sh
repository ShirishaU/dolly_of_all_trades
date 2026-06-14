#!/bin/bash
set -e

PROJECT="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
CRICBUZZ="$PROJECT/../cricbuzz-live-master"

# Colours
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

cleanup() {
    echo -e "\n${YELLOW}  Shutting down...${NC}"
    kill "$CRICKET_PID" "$DASHBOARD_PID" "$TRADER_PID" 2>/dev/null
    exit 0
}
trap cleanup SIGINT SIGTERM

# Kill anything already on our ports
for PORT in 5050 8000; do
    EXISTING=$(lsof -ti tcp:$PORT 2>/dev/null || true)
    if [ -n "$EXISTING" ]; then
        echo -e "  ${YELLOW}⚠${NC}  Killing existing process on port $PORT (pid $EXISTING)"
        kill $EXISTING 2>/dev/null || true
        sleep 1
    fi
done

echo ""
echo "  ██████╗  ██████╗ ██╗     ██╗     ██╗   ██╗"
echo "  ██╔══██╗██╔═══██╗██║     ██║     ╚██╗ ██╔╝"
echo "  ██║  ██║██║   ██║██║     ██║      ╚████╔╝ "
echo "  ██║  ██║██║   ██║██║     ██║       ╚██╔╝  "
echo "  ██████╔╝╚██████╔╝███████╗███████╗   ██║   "
echo "  ╚═════╝  ╚═════╝ ╚══════╝╚══════╝   ╚═╝   "
echo ""
echo "  ANALYTICS — starting all services"
echo "  ✓ Women's T20-only filter active"
echo ""

# ── 1. Cricket data server ────────────────────────────────────────────────
if [ ! -d "$CRICBUZZ" ]; then
    echo -e "${RED}  ✗ cricbuzz-live-master not found at $CRICBUZZ${NC}"
    echo "  Clone it first: git clone <repo> $CRICBUZZ"
    exit 1
fi

echo -e "  ${YELLOW}[1/3]${NC} Starting cricket data server..."
cd "$CRICBUZZ"
npm start > "$PROJECT/logs/cricbuzz.log" 2>&1 &
CRICKET_PID=$!

# Wait for port 8000
for i in $(seq 1 15); do
    if curl -s http://localhost:8000 >/dev/null 2>&1; then
        echo -e "  ${GREEN}✓${NC} Cricket server running  (pid $CRICKET_PID)"
        break
    fi
    sleep 1
    if [ $i -eq 15 ]; then
        echo -e "  ${YELLOW}⚠${NC}  Cricket server slow to start — continuing anyway"
    fi
done

# ── 2. Dashboard ──────────────────────────────────────────────────────
cd "$PROJECT"
mkdir -p logs

echo -e "  ${YELLOW}[2/3]${NC} Clearing cache for fresh start..."
# Clear Python cache
find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find . -type f -name "*.pyc" -delete 2>/dev/null || true

# Clear match cache via Python
python3 << 'PYCACHE'
import sys
import os
sys.path.insert(0, '.')
try:
    # Clear any cached modules
    for mod in list(sys.modules.keys()):
        if 'dashboard' in mod or 'app' in mod or 'cricket' in mod:
            del sys.modules[mod]
    print("  ✓ Python modules cleared")
except Exception as e:
    print(f"  Note: {e}")
PYCACHE

echo -e "  ${YELLOW}[2/3]${NC} Starting dashboard (women's T20-only)..."
python3 dashboard/app.py > logs/dashboard.log 2>&1 &
DASHBOARD_PID=$!

for i in $(seq 1 10); do
    if curl -s http://localhost:5050 >/dev/null 2>&1; then
        echo -e "  ${GREEN}✓${NC} Dashboard running       (pid $DASHBOARD_PID)"
        break
    fi
    sleep 1
    if [ $i -eq 10 ]; then
        echo -e "  ${RED}✗${NC} Dashboard failed to start — check logs/dashboard.log"
        cleanup
    fi
done

# ── 3. Live trader ────────────────────────────────────────────────────────
echo -e "  ${YELLOW}[3/3]${NC} Starting live trader..."
python3 live_trader.py > logs/trader.log 2>&1 &
TRADER_PID=$!
sleep 1

if kill -0 "$TRADER_PID" 2>/dev/null; then
    echo -e "  ${GREEN}✓${NC} Live trader running     (pid $TRADER_PID)"
else
    echo -e "  ${RED}✗${NC} Live trader crashed — check logs/trader.log"
fi

echo ""
echo "  ─────────────────────────────────────────────"
echo -e "  ${GREEN}All services up.${NC}"
echo ""
echo "  Dashboard  →  http://localhost:5050"
echo "  Filter     →  Women's T20 cricket only"
echo "  Logs       →  ./logs/"
echo ""
echo "  Press Ctrl+C to stop everything"
echo "  ─────────────────────────────────────────────"
echo ""

# Tail all logs to terminal
tail -f logs/trader.log logs/dashboard.log logs/cricbuzz.log 2>/dev/null &
TAIL_PID=$!

wait "$TRADER_PID" "$DASHBOARD_PID" "$CRICKET_PID"
kill "$TAIL_PID" 2>/dev/null
