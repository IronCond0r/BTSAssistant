"""Backtest BTS matchup thresholds using rolling season-to-date + 3-season scope.

Usage examples:
    python scripts/bts_backtest_metrics.py
    python scripts/bts_backtest_metrics.py --xhits-threshold 1.1
    python scripts/bts_backtest_metrics.py --start-date 2021-03-01 --end-date 2024-09-30 --split-date 2024-04-01

Feature scope per game date D:
- history window is [D - lookback_years, D), default 3 years.
- this naturally includes current season-to-date before D plus prior seasons.

Success definition for hitter-game outcomes:
    hit_ge_1 OR xhits_ge_threshold
where xhits_ge_threshold means sum(estimated_ba_using_speedangle by PA) >= threshold.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass

import numpy as np
import pandas as pd
from pybaseball import statcast

HIT_EVENTS = {"single", "double", "triple", "home_run"}


@dataclass(frozen=True)
class StrategySpec:
    name: str
    hitter_thr: float
    pitcher_thr: float
    pitch_mix_thr: float


@dataclass(frozen=True)
class VariantSpec:
    name: str
    hitter_w: float
    pitcher_w: float
    pitch_w: float
    use_overlap: bool = False


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backtest BTS matchup thresholds")
    parser.add_argument("--start-date", default="2021-03-01")
    parser.add_argument("--end-date", default="2024-06-30")
    parser.add_argument("--split-date", default="2024-05-20")
    parser.add_argument("--lookback-years", type=int, default=3)
    parser.add_argument("--xhits-threshold", type=float, default=1.2)
    parser.add_argument("--min-hitter-sample", type=int, default=25)
    parser.add_argument("--min-pitcher-sample", type=int, default=25)
    parser.add_argument("--min-pitch-overlap", type=float, default=0.55)
    return parser.parse_args()


def evaluate_volume_strategy(test: pd.DataFrame, spec: StrategySpec) -> dict:
    candidates = test[
        (test["hitter_split_xba"] >= spec.hitter_thr)
        & (test["pitcher_split_xba_allowed"] >= spec.pitcher_thr)
        & (test["pitch_mix_xba"] >= spec.pitch_mix_thr)
    ].copy()

    if candidates.empty:
        return {
            "strategy": spec.name,
            "play_days": 0,
            "total_holdout_days": test["game_date"].nunique(),
            "coverage": 0.0,
            "pick_success_rate": float("nan"),
            "candidate_rows": 0,
        }

    daily_pick = (
        candidates.sort_values(["game_date", "pitch_mix_xba", "combo_score"], ascending=[True, False, False])
        .groupby("game_date", as_index=False)
        .first()
    )

    total_days = test["game_date"].nunique()
    play_days = daily_pick["game_date"].nunique()

    return {
        "strategy": spec.name,
        "play_days": play_days,
        "total_holdout_days": total_days,
        "coverage": play_days / total_days if total_days else float("nan"),
        "pick_success_rate": daily_pick["success"].mean(),
        "candidate_rows": len(candidates),
    }


def evaluate_variants(test: pd.DataFrame) -> pd.DataFrame:
    variants = [
        VariantSpec("hitter_only", 1.0, 0.0, 0.0),
        VariantSpec("pitcher_only", 0.0, 1.0, 0.0),
        VariantSpec("pitch_only", 0.0, 0.0, 1.0),
        VariantSpec("platoon_combo", 0.55, 0.45, 0.0),
        VariantSpec("platoon_plus_pitch", 0.45, 0.35, 0.20),
        VariantSpec("platoon_plus_pitch_overlap", 0.45, 0.35, 0.20, use_overlap=True),
    ]

    rows = []
    for v in variants:
        df = test.copy()
        pitch_component = df["pitch_mix_xba"]
        if v.use_overlap:
            pitch_component = pitch_component * df["pitch_mix_overlap"].clip(0.0, 1.0)

        df["variant_score"] = (
            v.hitter_w * df["hitter_split_xba"]
            + v.pitcher_w * df["pitcher_split_xba_allowed"]
            + v.pitch_w * pitch_component
        )

        # Daily top-pick outcome: primary KPI for BTS usefulness
        daily = (
            df.sort_values(["game_date", "variant_score", "pitch_mix_xba"], ascending=[True, False, False])
            .groupby("game_date", as_index=False)
            .first()
        )

        q90 = df["variant_score"].quantile(0.9)
        top_decile = df[df["variant_score"] >= q90]

        rows.append(
            {
                "variant": v.name,
                "daily_pick_success_rate": daily["success"].mean(),
                "daily_pick_n": len(daily),
                "top_decile_success_rate": top_decile["success"].mean() if len(top_decile) else float("nan"),
                "top_decile_n": len(top_decile),
            }
        )

    out = pd.DataFrame(rows).sort_values("daily_pick_success_rate", ascending=False)
    out["lift_vs_holdout_baseline"] = out["daily_pick_success_rate"] - test["success"].mean()

    # Incremental lift against the simple platoon model as reference
    ref = out.loc[out["variant"] == "platoon_combo", "daily_pick_success_rate"]
    ref_val = float(ref.iloc[0]) if not ref.empty else np.nan
    out["lift_vs_platoon_combo"] = out["daily_pick_success_rate"] - ref_val
    return out


def build_rolling_features(base: pd.DataFrame, xbb: pd.DataFrame, all_pitches: pd.DataFrame, args: argparse.Namespace) -> pd.DataFrame:
    eval_dates = sorted(base[base["game_date"] >= pd.Timestamp(args.split_date)]["game_date"].unique())
    rows = []

    for game_date in eval_dates:
        start_window = game_date - pd.DateOffset(years=args.lookback_years)

        hist_xbb = xbb[(xbb["game_date"] < game_date) & (xbb["game_date"] >= start_window)]
        hist_pitches = all_pitches[(all_pitches["game_date"] < game_date) & (all_pitches["game_date"] >= start_window)]

        day_base = base[base["game_date"] == game_date][
            ["game_date", "game_pk", "batter", "pitcher", "stand", "p_throws", "hit_ge_1", "xhits", "xhits_ge_threshold", "success"]
        ].copy()

        hitter_split = hist_xbb.groupby(["batter", "p_throws"], as_index=False).agg(
            hitter_split_xba=("xba", "mean"),
            hitter_split_n=("xba", "size"),
        )
        pitcher_split = hist_xbb.groupby(["pitcher", "stand"], as_index=False).agg(
            pitcher_split_xba_allowed=("xba", "mean"),
            pitcher_split_n=("xba", "size"),
        )

        pitch_mix = (
            hist_pitches.groupby(["pitcher", "stand", "pitch_type"], as_index=False)
            .size()
            .rename(columns={"size": "pitch_ct"})
        )
        if not pitch_mix.empty:
            pitch_mix["pitch_usage"] = pitch_mix["pitch_ct"] / pitch_mix.groupby(["pitcher", "stand"])["pitch_ct"].transform("sum")
        else:
            pitch_mix["pitch_usage"] = pd.Series(dtype=float)

        hitter_pitch_xba = hist_xbb.groupby(["batter", "pitch_type"], as_index=False).agg(
            hitter_pitch_xba=("xba", "mean"),
            hitter_pitch_n=("xba", "size"),
        )

        pitch_metric = hitter_pitch_xba.merge(pitch_mix, on="pitch_type", how="inner")
        if not pitch_metric.empty:
            pitch_metric["weighted"] = pitch_metric["hitter_pitch_xba"] * pitch_metric["pitch_usage"]
            pitch_metric = pitch_metric.groupby(["batter", "pitcher", "stand"], as_index=False).agg(
                pitch_mix_xba=("weighted", "sum"),
                pitch_mix_overlap=("pitch_usage", "sum"),
            )
        else:
            pitch_metric = pd.DataFrame(columns=["batter", "pitcher", "stand", "pitch_mix_xba", "pitch_mix_overlap"])

        day_df = day_base.merge(hitter_split, on=["batter", "p_throws"], how="left")
        day_df = day_df.merge(pitcher_split, on=["pitcher", "stand"], how="left")
        day_df = day_df.merge(pitch_metric, on=["batter", "pitcher", "stand"], how="left")

        rows.append(day_df)

    if not rows:
        return pd.DataFrame()
    return pd.concat(rows, ignore_index=True)


def main() -> None:
    args = parse_args()

    df = statcast(args.start_date, args.end_date)
    df = df[df["game_type"] == "R"].copy()
    df["game_date"] = pd.to_datetime(df["game_date"])

    pa = df[df["events"].notna()].copy()
    pa = pa.sort_values(["game_date", "game_pk", "batter", "at_bat_number", "pitch_number"])
    first_pa = pa.groupby(["game_date", "game_pk", "batter"], as_index=False).first()

    outcomes = pa.assign(
        hit_ge_1_pa=pa["events"].isin(HIT_EVENTS).astype(int),
        xba_pa=pa["estimated_ba_using_speedangle"].fillna(0.0).astype(float),
    ).groupby(["game_date", "game_pk", "batter"], as_index=False).agg(
        hit_ge_1=("hit_ge_1_pa", "max"),
        xhits=("xba_pa", "sum"),
    )
    outcomes["xhits_ge_threshold"] = (outcomes["xhits"] >= args.xhits_threshold).astype(int)
    outcomes["success"] = ((outcomes["hit_ge_1"] == 1) | (outcomes["xhits_ge_threshold"] == 1)).astype(int)

    base = first_pa[["game_date", "game_pk", "batter", "pitcher", "stand", "p_throws"]].merge(
        outcomes, on=["game_date", "game_pk", "batter"], how="left"
    )

    xbb = df[df["estimated_ba_using_speedangle"].notna()].copy()
    xbb["xba"] = xbb["estimated_ba_using_speedangle"].astype(float)

    model_df = build_rolling_features(base=base, xbb=xbb, all_pitches=df, args=args)
    if model_df.empty:
        print("No evaluation rows. Check date range / split date.")
        return

    model_df = model_df[
        (model_df["hitter_split_n"] >= args.min_hitter_sample)
        & (model_df["pitcher_split_n"] >= args.min_pitcher_sample)
        & (model_df["pitch_mix_overlap"] >= args.min_pitch_overlap)
    ].copy()

    if model_df.empty:
        print("No rows after sample filters. Lower min sample thresholds.")
        return

    # Fill missing values conservatively to keep model variants comparable
    for col in ["hitter_split_xba", "pitcher_split_xba_allowed", "pitch_mix_xba", "pitch_mix_overlap"]:
        model_df[col] = model_df[col].fillna(model_df[col].median())

    test = model_df.copy()
    test["combo_score"] = 0.55 * test["hitter_split_xba"] + 0.45 * test["pitcher_split_xba_allowed"]

    rule_rows = []
    for h_thr in [0.285, 0.295, 0.305, 0.315]:
        for p_thr in [0.265, 0.275, 0.285, 0.295]:
            s = test[(test["hitter_split_xba"] >= h_thr) & (test["pitcher_split_xba_allowed"] >= p_thr)]
            if len(s) >= 30:
                rule_rows.append(
                    {
                        "hitter_xba_threshold": h_thr,
                        "pitcher_xba_allowed_threshold": p_thr,
                        "n": len(s),
                        "success_rate": s["success"].mean(),
                    }
                )

    rule_df = pd.DataFrame(rule_rows).sort_values(["success_rate", "n"], ascending=[False, False])

    pitch_rows = []
    for pm_thr in [0.285, 0.295, 0.305, 0.315]:
        s = test[test["pitch_mix_xba"] >= pm_thr]
        if len(s) >= 30:
            pitch_rows.append({"pitch_mix_xba_threshold": pm_thr, "n": len(s), "success_rate": s["success"].mean()})

    pitch_rule_df = pd.DataFrame(pitch_rows).sort_values(["success_rate", "n"], ascending=[False, False])

    strategies = [
        StrategySpec("low_volume", 0.315, 0.295, 0.305),
        StrategySpec("medium_volume", 0.305, 0.285, 0.305),
        StrategySpec("high_volume", 0.295, 0.275, 0.295),
    ]
    volume_df = pd.DataFrame([evaluate_volume_strategy(test, s) for s in strategies])

    variant_df = evaluate_variants(test)

    print("CONFIG")
    print(
        f"start={args.start_date} end={args.end_date} split={args.split_date} "
        f"xhits_threshold={args.xhits_threshold} lookback_years={args.lookback_years}"
    )
    print("holdout_n", len(test))
    print("holdout_baseline_success_rate", test["success"].mean())
    print("top_threshold_rules")
    print(rule_df.head(10).to_string(index=False))
    print("pitch_threshold_rules")
    print(pitch_rule_df.to_string(index=False))

    top_combo = test[test["combo_score"] >= test["combo_score"].quantile(0.9)]
    top_pitch = test[test["pitch_mix_xba"] >= test["pitch_mix_xba"].quantile(0.9)]
    print("top_decile_combo_success_rate", top_combo["success"].mean(), "n", len(top_combo))
    print("top_decile_pitch_success_rate", top_pitch["success"].mean(), "n", len(top_pitch))
    print("volume_strategy_comparison")
    print(volume_df.to_string(index=False))
    print("metric_value_ablation")
    print(variant_df.to_string(index=False))


if __name__ == "__main__":
    main()
