# BTS Tools: Step-by-Step Run Guide (No Coding Background Needed)

This guide explains exactly how to run the BTS backtest tool and how to interpret low-volume vs high-volume strategy outputs.

## What this tool does

When you run the program, it:
1. Downloads MLB Statcast data for the date range you choose.
2. Builds matchup features:
   - hitter platoon xBA,
   - pitcher platoon xBA allowed,
   - pitch-mix weighted matchup xBA.
3. Scores each hitter-game as a success if:
   - hitter gets at least 1 hit, **OR**
   - hitter produces at least `xhits` threshold (default `1.2`).
4. Uses rolling historical features for each day (season-to-date + prior seasons in the lookback window).
5. Prints threshold performance tables.
6. Prints a **volume strategy comparison** for:
   - `low_volume` (stricter filters, fewer play days),
   - `medium_volume`,
   - `high_volume` (looser filters, more play days).

## Before you start (one-time setup)

### 1) Install Python (if needed)
- Go to: https://www.python.org/downloads/
- Install Python 3.10+.
- During install, select "Add Python to PATH".

### 2) Open a terminal
- **Windows**: PowerShell
- **Mac**: Terminal

### 3) Go to your project folder
Use `cd` to change folder.

Example:
```bash
cd /workspace/BTSAssistant
```

### 4) Install required packages
```bash
pip install pandas pybaseball
```

## Run the tool (default settings)

```bash
python scripts/bts_backtest_metrics.py
```

This uses:
- start date: `2021-03-01`
- end date: `2024-06-30`
- split date: `2024-05-20`
- lookback years: `3`
- xHits threshold: `1.2`

## Run the tool with custom settings

### Change xHits threshold
```bash
python scripts/bts_backtest_metrics.py --xhits-threshold 1.1
```

### Change rolling lookback scope
```bash
python scripts/bts_backtest_metrics.py --lookback-years 3
```

### Use a larger season window
```bash
python scripts/bts_backtest_metrics.py --start-date 2024-04-01 --end-date 2024-09-30 --split-date 2024-07-15
```

## How to read the output

### `holdout_baseline_success_rate`
- Baseline success rate in the holdout period under your success definition.

### `top_threshold_rules`
- Best-performing hitter/pitcher platoon threshold pairs.

### `pitch_threshold_rules`
- Best-performing pitch-mix threshold cutoffs.

### `volume_strategy_comparison`
Columns:
- `strategy`: low / medium / high volume.
- `play_days`: how many holdout days had at least one qualifying pick.
- `coverage`: play_days divided by total holdout days.
- `pick_success_rate`: success rate of the model's top ranked pick on playable days.

### `metric_value_ablation`
This section tells you whether each metric really helps.
- `hitter_only`: only hitter split xBA
- `pitcher_only`: only pitcher split xBA allowed
- `pitch_only`: only pitch-mix matchup xBA
- `platoon_combo`: hitter + pitcher split model
- `platoon_plus_pitch`: adds pitch-mix to platoon model
- `platoon_plus_pitch_overlap`: same as above, but reduces pitch impact when pitch-mix overlap confidence is lower

Main thing to watch: `daily_pick_success_rate`.
If `platoon_plus_pitch` (or overlap variant) beats `platoon_combo`, pitch-level info is adding real value.

## How to choose low vs high volume

- Use **low volume** when your streak is valuable and you want to avoid marginal days.
- Use **high volume** when you need more playable days and can accept lower per-pick edge.
- In practice, choose the strategy that gives the best balance of:
  - high `pick_success_rate`, and
  - sufficient `coverage` for your contest goals.

## Common issues

### "No module named pybaseball"
Run:
```bash
pip install pybaseball
```

### Slow run time
- First run is slower (downloads data).
- Use shorter date windows to test quickly.

### Want confidence checks
Run multiple thresholds and compare:
```bash
python scripts/bts_backtest_metrics.py --xhits-threshold 1.0
python scripts/bts_backtest_metrics.py --xhits-threshold 1.1
python scripts/bts_backtest_metrics.py --xhits-threshold 1.2
python scripts/bts_backtest_metrics.py --xhits-threshold 1.3
```
