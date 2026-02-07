#!/bin/bash
# Run backtest in background, save output to log
# Usage: ./scripts/run_backtest.sh [--append]
cd "$(dirname "$0")/.."
source venv/bin/activate
export PYTHONUNBUFFERED=1
LOG=backtest_strict.log
[ "$1" = "--append" ] || : > "$LOG"
echo "=== Started $(date) ===" >> "$LOG"
exec python scripts/backtest.py --years 0.5 --llm-filter strict -v >> "$LOG" 2>&1
