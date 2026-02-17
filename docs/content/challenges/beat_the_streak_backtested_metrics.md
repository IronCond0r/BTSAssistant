# Beat the Streak: Backtested Threshold Metrics (Statcast)

This page answers the practical question: **what exact numbers should I use today?**

## Data and backtest design

- Source: MLB Statcast pitch-level feed via `pybaseball.statcast`.
- Default run window: 2021-03-01 through 2024-06-30 (configurable).
- Feature computation is rolling by day (no single fixed train period).
- For each game date D in the evaluation period, features use prior data only from `[D - 3 years, D)`, so this includes current season-to-date plus prior seasons.
- Unit of evaluation: hitter-game, using hitter's first PA pitcher as SP-matchup proxy.
- Outcome: `success` where success = `hit_ge_1 OR xhits_ge_1_2`.
- `xhits` is computed as the sum of `estimated_ba_using_speedangle` across the hitter's plate appearances in that game.
- `xhits_ge_1_2` means `xhits >= 1.2`.
- Stability filters:
  - hitter split sample `>= 25` xBA balls in play,
  - pitcher split sample `>= 25` xBA balls in play,
  - pitch-mix overlap `>= 0.55`.

## Feature definitions

1. **Hitter platoon xBA** (`hitter_split_xba`): hitter xBA vs today pitcher hand (`R/L`).
2. **Pitcher platoon xBA allowed** (`pitcher_split_xba_allowed`): pitcher xBA allowed vs hitter hand (`R/L`).
3. **Pitch-mix matchup xBA** (`pitch_mix_xba`):

   `sum_over_pitch_types( hitter_xBA_vs_pitch_type * pitcher_usage_of_pitch_type_vs_handedness )`

4. **Combo score**:

   `combo_score = 0.55 * hitter_split_xba + 0.45 * pitcher_split_xba_allowed`

## Holdout results from a reference run

- Holdout sample size: `6,309` hitter-games.
- Holdout baseline success rate (`hit>=1 OR xhits>=1.2`): `62.62%`.

### Best simple platoon threshold rules

| Rule | Sample (n) | Success rate |
|---|---:|---:|
| hitter_split_xba `>= .315` AND pitcher_split_xba_allowed `>= .295` | 2,542 | **64.40%** |
| hitter_split_xba `>= .315` AND pitcher_split_xba_allowed `>= .285` | 2,813 | **64.38%** |
| hitter_split_xba `>= .305` AND pitcher_split_xba_allowed `>= .285` | 3,316 | **64.26%** |

### Pitch-level threshold rules

| Rule | Sample (n) | Success rate |
|---|---:|---:|
| pitch_mix_xba `>= .305` | 3,683 | **63.81%** |
| pitch_mix_xba `>= .315` | 3,243 | **63.74%** |
| pitch_mix_xba `>= .295` | 4,064 | **63.75%** |

### Ranking behavior (top-decile test)

- Top 10% by `combo_score`: `62.44%` (n=631).
- Top 10% by `pitch_mix_xba`: `65.61%` (n=631).

## Practical pick rules for now

1. Start with all projected starters.
2. Keep only hitters with:
   - `hitter_split_xba >= .305`,
   - `pitcher_split_xba_allowed >= .285`.
3. Within that pool, rank by `pitch_mix_xba` descending.
4. Prefer picks with `pitch_mix_xba >= .305`.
5. For double-down, require **both** picks to pass step 4 and come from different games.

## Important caveat

This short-window backtest still does **not** support claims like "95% success." Even with the new variance-aware success definition, holdout rates are in the ~63% to 66% range and should be treated as incremental edge, not certainty.

## Reproduce

Default run (rolling season-to-date + 3-year lookback):

```bash
python scripts/bts_backtest_metrics.py
```

Tune xHits threshold:

```bash
python scripts/bts_backtest_metrics.py --xhits-threshold 1.1
```

Change lookback length (example: 2 years):

```bash
python scripts/bts_backtest_metrics.py --lookback-years 2
```

Evaluate larger windows:

```bash
python scripts/bts_backtest_metrics.py --start-date 2024-04-01 --end-date 2024-09-30 --split-date 2024-07-15
```

### Volume strategy comparison (from current backtest run)

| Strategy | Play days | Coverage | Pick success rate | Candidate rows |
|---|---:|---:|---:|---:|
| low_volume | 42 | 100.0% | 71.43% | 1,896 |
| medium_volume | 42 | 100.0% | 73.81% | 2,336 |
| high_volume | 42 | 100.0% | 71.43% | 2,951 |

Interpretation for this window: **medium-volume** had the best top-pick success rate with full coverage.


For a beginner-friendly walkthrough with no coding background assumed, see `beat_the_streak_run_guide_for_non_coders.md`.


## Incremental value testing (which metrics actually help picks?)

The script now prints a `metric_value_ablation` table that tests each metric family as a standalone model and in combinations.

Variants reported:
- `hitter_only`
- `pitcher_only`
- `pitch_only`
- `platoon_combo`
- `platoon_plus_pitch`
- `platoon_plus_pitch_overlap`

Key columns:
- `daily_pick_success_rate`: success rate of the model's top daily pick (most BTS-relevant KPI).
- `lift_vs_holdout_baseline`: improvement over raw holdout baseline success.
- `lift_vs_platoon_combo`: incremental gain/loss versus the simpler platoon-only combo.

Use this table to decide if adding pitch-level info materially improves real pick accuracy before trusting the more complex model.
