#!/usr/bin/env bash
set -euo pipefail

TARGET_DIR="${1:-/workspace/BTS_Codex}"
mkdir -p "$TARGET_DIR/scripts" "$TARGET_DIR/docs/content/challenges"

cp scripts/bts_backtest_metrics.py "$TARGET_DIR/scripts/"
cp docs/content/challenges/beat_the_streak_backtested_metrics.md "$TARGET_DIR/docs/content/challenges/"
cp docs/content/challenges/beat_the_streak_run_guide_for_non_coders.md "$TARGET_DIR/docs/content/challenges/"
cp docs/content/challenges/beat_the_streak_strategy.md "$TARGET_DIR/docs/content/challenges/"

cat > "$TARGET_DIR/README.md" <<'README'
# BTS Codex

Backtesting toolkit and documentation for MLB Beat the Streak strategy research.

## Included
- `scripts/bts_backtest_metrics.py`: rolling season-to-date + lookback backtest with metric ablation.
- `docs/content/challenges/beat_the_streak_strategy.md`: strategy blueprint.
- `docs/content/challenges/beat_the_streak_backtested_metrics.md`: backtested metric thresholds and interpretation.
- `docs/content/challenges/beat_the_streak_run_guide_for_non_coders.md`: beginner-friendly run guide.

## Quick start
```bash
pip install pandas pybaseball
python scripts/bts_backtest_metrics.py
```
README

echo "Exported BTS toolkit files to: $TARGET_DIR"
