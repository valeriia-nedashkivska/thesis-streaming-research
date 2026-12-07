import json
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.lib import load_all
from scripts.netem import PROFILES

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results" / "full_run_diploma"
OUT = HERE / "figs" / "final_v2"
OUT.mkdir(parents=True, exist_ok=True)

METHODS = ["websocket", "grpc", "webtransport"]
PROFILE_ORDER = ["lan", "regional", "lossy"]
KEYS = ["scenario", "n", "f", "b", "profile"]
L_STAR = {"lan": 10.0, "regional": 100.0, "lossy": 300.0}


def _lv(l_star, profile: str) -> float:
    if isinstance(l_star, dict):
        return float(l_star.get(profile, 100.0))
    return float(l_star)


def per_run(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    ok = df[df["ok"] == 1]
    for key, g in ok.groupby(KEYS + ["method", "rep"]):
        window = g["t_recv_s"].max() - g["t_recv_s"].min()
        rows.append(dict(zip(KEYS + ["method", "rep"], key)) | {
            "tput_msg_s": len(g) / max(window, 1e-6),
            "p50_ms": float(g["rtt_ms"].median()),
            "p95_ms": float(g["rtt_ms"].quantile(0.95)),
            "p99_ms": float(g["rtt_ms"].quantile(0.99)),
        })
    return pd.DataFrame(rows)


def build_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(KEYS + ["method"]):
        total = len(g)
        ok = g[g["ok"] == 1]
        if ok.empty:
            continue
        rtt = ok["rtt_ms"]
        reps = []
        for _, gr in ok.groupby("rep"):
            w = gr["t_recv_s"].max() - gr["t_recv_s"].min()
            reps.append(len(gr) / max(w, 1e-6))
        d = dict(zip(KEYS + ["method"], key))
        d |= {
            "samples": len(ok),
            "loss_pct": round((total - len(ok)) / max(total, 1) * 100, 3),
            "p50_ms": round(rtt.median(), 3),
            "p95_ms": round(rtt.quantile(0.95), 3),
            "p99_ms": round(rtt.quantile(0.99), 3),
            "tput_mean": round(float(np.mean(reps)), 1),
            "tput_std": round(float(np.std(reps)), 1),
        }
        rows.append(d)
    out = pd.DataFrame(rows)
    out["profile"] = pd.Categorical(out["profile"], PROFILE_ORDER, ordered=True)
    return out.sort_values(KEYS + ["method"]).reset_index(drop=True)


def best_method_table(runs: pd.DataFrame, l_star: float,
                      n_bs: int = 3000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for key, grp in runs.groupby(KEYS):
        profile = key[KEYS.index("profile")]
        lv = _lv(l_star, profile)
        per_method = {m: grp[grp["method"] == m]["p99_ms"].values for m in METHODS
                      if (grp["method"] == m).any()}
        per_method = {m: v for m, v in per_method.items() if len(v) >= 1}
        if not per_method:
            continue
        mean_p99 = {m: float(np.mean(v)) for m, v in per_method.items()}
        feasible = {m: v for m, v in mean_p99.items() if v <= lv}
        best = min(feasible, key=feasible.get) if feasible else min(mean_p99, key=mean_p99.get)
        order = sorted(mean_p99, key=mean_p99.get)
        runner = order[1] if len(order) > 1 else order[0]
        a, bvals = per_method[best], per_method[runner]
        if len(a) >= 2 and len(bvals) >= 2:
            diffs = np.empty(n_bs)
            for i in range(n_bs):
                diffs[i] = (np.mean(rng.choice(bvals, size=len(bvals), replace=True))
                            - np.mean(rng.choice(a, size=len(a), replace=True)))
            ci_lo, ci_hi = np.quantile(diffs, [0.025, 0.975])
        else:
            ci_lo = ci_hi = float("nan")
        d = dict(zip(KEYS, key))
        d |= {
            "best": best,
            "best_p99_ms": round(mean_p99[best], 3),
            "runner_up": runner,
            "runner_p99_ms": round(mean_p99[runner], 3),
            "gap_ms": round(mean_p99[runner] - mean_p99[best], 3),
            "gap_ci_low_ms": round(float(ci_lo), 3),
            "gap_ci_high_ms": round(float(ci_hi), 3),
            "l_star_ms": lv,
            "meets_l_star": bool(mean_p99[best] <= lv),
        }
        rows.append(d)
    out = pd.DataFrame(rows)
    out["profile"] = pd.Categorical(out["profile"], PROFILE_ORDER, ordered=True)
    return out.sort_values(KEYS).reset_index(drop=True)


def main():
    l_star = L_STAR
    df = load_all(RESULTS)
    if df.empty:
        print("НЕМАЄ ДАНИХ у", RESULTS)
        return
    print(f"loaded {len(df):,} rows; ok={int((df['ok']==1).sum()):,}; "
          f"files={df['source_file'].nunique()}")

    summary = build_summary(df)
    summary.to_csv(OUT / "table_summary_diploma.csv", index=False)

    runs = per_run(df)
    runs.to_csv(OUT / "table_runs_diploma.csv", index=False)

    best = best_method_table(runs, l_star)
    best.to_csv(OUT / "table_best_method_diploma.csv", index=False)

    counts = (df.groupby(KEYS + ["method"])["rep"].nunique()
              .reset_index(name="reps"))
    meta = {
        "methods": sorted(df["method"].unique().tolist()),
        "profiles": sorted(df["profile"].unique().tolist()),
        "cells": int(df.groupby(KEYS).ngroups),
        "l_star_ms": l_star,
        "profile_params": PROFILES,
        "min_reps": int(counts["reps"].min()),
        "max_reps": int(counts["reps"].max()),
    }
    (OUT / "meta_diploma.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                           encoding="utf-8")

    print("\n=== META ===")
    print(json.dumps(meta, indent=2, ensure_ascii=False))
    print("\n=== BEST METHOD PER CELL ===")
    print(best.to_string(index=False))
    print("\n=== LOSS where >0 ===")
    pos = summary[summary["loss_pct"] > 0][KEYS + ["method", "loss_pct"]]
    print(pos.to_string(index=False) if not pos.empty else "  (немає втрат > 0)")


if __name__ == "__main__":
    main()
