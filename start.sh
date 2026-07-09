#!/bin/bash
set -e

PROJECT="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
CRICBUZZ="$PROJECT/../cricbuzz-live-master"

# Colours — defined BEFORE the interpreter-pin block below, which uses them.
# (Bug: they were previously defined further down, after first use, so the
# pin's warnings printed as plain uncoloured text instead of red/yellow.)
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

# ── Interpreter pin ────────────────────────────────────────────────────────
# database/ml_winner.pkl is trained against ONE specific sklearn version.
# Bare `python3` resolves via whatever the invoking shell's PATH happens to
# have active — it silently landed on a DIFFERENT interpreter once already,
# which made the ML blend fail to unpickle (ModuleNotFoundError) and degrade
# every call to rules-only with no visible error. Pin explicitly to the venv
# the model was actually trained under, and fail loudly if it's missing
# rather than falling through to an unpinned, unverified python3.
VENV_PY="$PROJECT/../.venv1/bin/python3"
if [ ! -x "$VENV_PY" ]; then
    echo -e "  ${RED}✗${NC} Expected interpreter not found: $VENV_PY"
    echo -e "  ${YELLOW}   Refusing to fall back to a bare 'python3' — that already caused a${NC}"
    echo -e "  ${YELLOW}   silent sklearn-version mismatch that killed the ML blend for a day.${NC}"
    echo -e "  ${YELLOW}   Fix the path above (or recreate the venv) and rerun.${NC}"
    exit 1
fi
PYTHON="$VENV_PY"
SKLEARN_VER=$("$PYTHON" -c "import sklearn; print(sklearn.__version__)" 2>/dev/null || echo "MISSING")
if [ "$SKLEARN_VER" = "MISSING" ]; then
    echo -e "  ${RED}✗${NC} Using interpreter: $PYTHON — sklearn import FAILED"
    echo -e "  ${YELLOW}   ml_winner.pkl will fail to load — dashboard will run rules-only,${NC}"
    echo -e "  ${YELLOW}   with a logged error, not a silent degradation. Fix the venv if this${NC}"
    echo -e "  ${YELLOW}   is unexpected (pip install scikit-learn in .venv1).${NC}"
else
    echo -e "  ${GREEN}✓${NC} Using interpreter: $PYTHON (sklearn $SKLEARN_VER)"
fi

cleanup() {
    echo -e "\n${YELLOW}  Shutting down...${NC}"
    kill "$CRICKET_PID" "$DASHBOARD_PID" "$TRADER_PID" "$TAIL_PID" 2>/dev/null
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
"$PYTHON" << 'PYCACHE'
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
# -u: unbuffered stdout/stderr — some paths (e.g. build_player_stats' print())
# go through bare print(), not the Flask logger, and would otherwise sit
# invisible in a block-buffered pipe for an unpredictable stretch.
"$PYTHON" -u dashboard/app.py > logs/dashboard.log 2>&1 &
DASHBOARD_PID=$!

for i in $(seq 1 25); do
    if curl -s http://localhost:5050 >/dev/null 2>&1; then
        echo -e "  ${GREEN}✓${NC} Dashboard running       (pid $DASHBOARD_PID)"
        break
    fi
    # Fail fast on a real crash instead of waiting out the full timeout
    if ! kill -0 "$DASHBOARD_PID" 2>/dev/null; then
        echo -e "  ${RED}✗${NC} Dashboard process died — check logs/dashboard.log"
        cleanup
    fi
    sleep 1
    if [ $i -eq 25 ]; then
        echo -e "  ${RED}✗${NC} Dashboard failed to start — check logs/dashboard.log"
        cleanup
    fi
done

# ── 3. Live trader ────────────────────────────────────────────────────────
echo -e "  ${YELLOW}[3/3]${NC} Starting live trader..."
# -u: unbuffered — confirmed bug (Jul 2026): without this, logs/trader.log sat
# at 0 bytes for hours despite the process being alive and polling correctly,
# because CPython fully block-buffers stdout once it's redirected to a file
# instead of a TTY. live_trader.py also self-reconfigures line-buffering at
# import time now, so this holds even if the script is run directly.
"$PYTHON" -u live_trader.py > logs/trader.log 2>&1 &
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
