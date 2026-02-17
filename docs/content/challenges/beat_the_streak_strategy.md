# Beat the Streak (BTS) Strategy Blueprint

This document outlines a practical, testable strategy for improving BTS pick quality while reducing variance. The core idea is to model each matchup as a **probability of at least one hit today**, then optimize daily picks and staking strategy (single vs. double down) for long-run streak growth.

## 1) Objective and Decision Frame

### Contest objective
- Maximize probability of reaching long streak targets (not just maximize expected hits on one day).
- Avoid fragile strategies that look good in mean outcomes but increase bust risk.

### Daily decision
For each slate and each eligible hitter:
1. Estimate `P(hit >= 1 today)` and the variance-aware success proxy `P(hit>=1 OR xhits>=1.2)`.
2. Quantify uncertainty and downside risk.
3. Decide:
   - pick or pass,
   - single or double down,
   - rank top alternatives if lineups/weather change.

---

## 2) Data Foundation

Build a daily feature table keyed by `(game_date, hitter_id, pitcher_id)`.

Use rolling feature generation: for each game date `D`, compute matchup features from prior data only in `[D - 3 seasons, D)`, which includes season-to-date information plus prior seasons.

### Minimum required data
- **Hitter-level**:
  - xBA overall and platoon split (vs RHP/LHP),
  - projected lineup spot,
  - recent PA volume (for playing-time confidence),
  - probable pinch-hit/sub risk.
- **Pitcher-level**:
  - xBA allowed overall and platoon split allowed,
  - expected innings/through-order length,
  - handedness,
  - strikeout and walk tendencies.
- **Context**:
  - park effects,
  - weather (wind, temp, precipitation risk),
  - opposing bullpen quality and platoon profile,
  - team implied runs / game total proxy.
- **Availability / status**:
  - confirmed starting lineup,
  - injuries/rest flags,
  - postponement risk.

### Pitch-level extension (phase 2)
For each hitter-pitcher pair, add pitch-mix interaction terms:
- pitcher pitch usage by handedness,
- hitter xBA or run value vs each pitch type,
- contact quality by pitch type and zone,
- mismatch score: hitter skill on pitcher’s top 2–3 pitch types weighted by expected usage.

---

## 3) Core Modeling Approach

Use a two-stage model:

### Stage A — Expected batting average for the matchup (per AB)
Estimate `p_ab` (hit probability per AB) from:
- hitter split xBA,
- pitcher split xBA allowed,
- context adjustments,
- pitch-level mismatch features (phase 2).

A practical baseline formula before ML:

`p_ab = w1 * hitter_split_xBA + w2 * pitcher_split_xBA_allowed + w3 * context_adj + w4 * pitch_mix_adj`

with calibrated weights and shrinkage toward league mean to avoid overfitting small samples.

### Stage B — Convert per-AB probability to per-game probability
Given projected plate appearances `PA_proj`, transform:

`P(hit >= 1) = 1 - (1 - p_ab)^(AB_eff)`

where `AB_eff` is expected official at-bats (PA adjusted for walk/HBP/sac/bunt probabilities).

This conversion is essential because BTS cares about **at least one hit**, not average hits.

---

## 4) Variance Control Framework

Reducing variance is mostly about avoiding fragile picks whose median looks fine but tail risk is bad.

### Guardrails
- Require confirmed lineup slot (or materially downgrade uncertain starters).
- Penalize low-PA risk profiles (bottom lineup spots, platoon bench risk).
- Penalize high-K, low-BIP hitters even with good raw xBA.
- Penalize weather and postponement uncertainty.
- Cap exposure to extreme pitcher quality even if split sample says “advantage.”

### Robust pick score
Use:

`RobustScore = Mean[P(hit>=1)] - lambda * SD[P(hit>=1)] - TailPenalty`

Rank by RobustScore, not just mean projection.

### Double down policy
Only double when both conditions hold:
1. Top pick and second pick exceed a strict probability threshold.
2. Correlation risk is acceptable (avoid same game in bad weather; avoid similar failure modes).

---

## 5) Hypotheses to Test (with your 20+ years of domain insight)

Turn your experience into explicit falsifiable rules.

### Initial hypothesis set
1. **Platoon edge persistence**: Hitter split xBA vs SP handedness remains predictive after controlling for park and lineup slot.
2. **Pitcher split suppressor effect**: SP split xBA allowed is equally or more predictive than hitter split.
3. **Top-of-order stability**: #1–#3 lineup hitters have lower variance in `P(hit>=1)` than #6–#9 at equal projected quality.
4. **Pitch-mix reinforcement**: Hitters with strong xBA against the SP’s primary pitch types outperform baseline split-only model.
5. **Bullpen leakage**: In games with short-leash starters, bullpen platoon profile materially affects hit probability.

### Testing protocol
- Use rolling-origin backtests by date (no leakage from future data).
- Evaluate calibration (Brier score/log loss), ranking quality (top-k hit rate), and BTS-specific outcomes (streak survival curves).
- Compare baseline vs incremental models:
  - M0: hitter split only,
  - M1: hitter + pitcher split,
  - M2: + context,
  - M3: + pitch-level interactions.
- Track incremental value with top-pick success ablation so each added metric must improve `daily_pick_success_rate` to stay in production.

---

## 6) BTS-Specific Decision Policy

### Daily pick algorithm
1. Build candidate list from confirmed starters only.
2. Score each hitter with `P(hit>=1)` and RobustScore.
3. Apply exclusion filters (weather, injury, pinch-hit risk).
4. Output:
   - best single pick,
   - optional double pair,
   - 2 contingency backups.

### Streak-state adaptation
- Early streak: prioritize stable high-floor picks.
- Mid streak: maintain discipline; do not chase “hot streak” narratives without model support.
- Late streak/high value: tighten variance limits further and consider skipping marginal edges.

---

## 7) Implementation Roadmap

### Phase 1 (2–3 weeks)
- Build reproducible ETL for daily hitter/pitcher/context features.
- Implement split-only baseline + per-game conversion.
- Start logging picks and outcomes daily.

### Phase 2 (2–4 weeks)
- Add pitch-mix interaction features.
- Calibrate and compare model variants.
- Introduce robust ranking and double-down policy.

### Phase 3 (ongoing)
- Add lineup-lock automation and failover pick generation.
- Continuous monitoring dashboard:
  - calibration drift,
  - model edge by segment (handedness, park, lineup spot),
  - streak simulation vs realized outcomes.

---

## 8) Governance: Avoiding Common Failure Modes

- **No small-sample overreaction**: aggressively shrink early-season or sparse split stats.
- **No post-hoc story fitting**: lock hypotheses before each evaluation window.
- **No untracked overrides**: if you override the model with expert judgment, log reason and track whether overrides help.
- **No hidden leakage**: ensure features are available pregame only.

---

## 9) Practical Next Step

Create a first production table with one row per projected hitter today containing:
- hitter split xBA,
- pitcher split xBA allowed,
- PA projection,
- context adjustments,
- computed `P(hit>=1)`,
- uncertainty band,
- final action label: `single`, `double_candidate`, `pass`.

Once this baseline is stable, layer in pitch-level matchup quality and re-benchmark.


## 10) Backtested threshold rules

For concrete, out-of-sample threshold rules (including platoon-xBA cutoffs and a pitch-mix xBA metric), see `beat_the_streak_backtested_metrics.md`.

## 11) Low-volume vs high-volume play mode

Use the backtest script's `volume_strategy_comparison` table to choose between strict and loose filters.
- Low-volume: stricter filters, usually better per-pick quality, potentially more skipped days.
- High-volume: looser filters, more candidates, potentially lower per-pick quality.
- Choose the setting that best balances coverage and top-pick success rate in your latest backtest window.

If you are new to coding, follow `beat_the_streak_run_guide_for_non_coders.md` for step-by-step setup and execution instructions.
