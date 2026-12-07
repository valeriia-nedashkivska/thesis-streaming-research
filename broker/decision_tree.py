import argparse
import os

import numpy as np
import pandas as pd
from sklearn.model_selection import LeaveOneOut
from sklearn.tree import DecisionTreeClassifier, export_text

try:
    import joblib
except Exception:
    joblib = None

from scripts.netem import PROFILES

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCEN_CODE = {"echo": 0, "server_stream": 1, "bidirectional": 2}
METHODS = ["websocket", "grpc", "webtransport"]
INCUMBENT = "websocket"
FEATURES = ["scenario_code", "n", "f", "b", "intensity", "d_ms", "j_ms", "loss_pct", "cur_p99"]
MARGIN_ABS = 3.0
MARGIN_REL = 0.10
L_STAR = {"lan": 10.0, "regional": 100.0, "lossy": 300.0}
DEFAULT_L_STAR = 100.0


def _lv(l_star, profile: str) -> float:
    if isinstance(l_star, dict):
        return float(l_star.get(profile, DEFAULT_L_STAR))
    return float(l_star)


def _label(p99: dict, l_star: float) -> str:
    feasible = {m: v for m, v in p99.items() if v <= l_star}
    pool = feasible if feasible else p99
    best = min(pool, key=pool.get)
    if INCUMBENT in pool:
        inc = pool[INCUMBENT]
        if inc <= pool[best] + max(MARGIN_ABS, MARGIN_REL * inc):
            return INCUMBENT
    return best


def _profile_params(profile: str):
    p = PROFILES.get(profile, {"delay_ms": 0, "jitter_ms": 0, "loss_pct": 0.0})
    return p["delay_ms"], p["jitter_ms"], p["loss_pct"]


def build_dataset(summary: pd.DataFrame, l_star: float):
    keys = ["scenario", "n", "f", "b", "profile"]
    rows, labels, groups = [], [], []
    for key, g in summary.groupby(keys):
        scenario, n, f, b, profile = key
        p99 = {m: float(g[g["method"] == m]["p99_ms"].mean()) for m in METHODS
               if (g["method"] == m).any()}
        if not p99:
            continue
        best = _label(p99, _lv(l_star, profile))
        d, j, loss = _profile_params(profile)
        cur = p99.get(INCUMBENT, float(np.median(list(p99.values()))))
        rows.append({
            "scenario_code": SCEN_CODE[scenario], "n": n, "f": f, "b": b,
            "intensity": n * f, "d_ms": d, "j_ms": j, "loss_pct": loss, "cur_p99": cur,
        })
        labels.append(best)
        groups.append({"key": key, "p99": p99, "profile": profile})
    X = pd.DataFrame(rows, columns=FEATURES)
    return X, np.array(labels), groups


def evaluate(clf, X, y, groups, l_star: float):
    loo = LeaveOneOut()
    cv_choice = [None] * len(y)
    for train_idx, test_idx in loo.split(X):
        c = DecisionTreeClassifier(max_depth=4, min_samples_leaf=1, random_state=0)
        c.fit(X.iloc[train_idx], y[train_idx])
        cv_choice[test_idx[0]] = c.predict(X.iloc[test_idx])[0]
    model_choice = list(clf.predict(X))

    order = ["websocket", "grpc", "webtransport", "broker", "oracle"]
    policies = {k: [] for k in order}
    regrets = {k: [] for k in order}
    hit = {k: 0 for k in order}
    switches = 0
    by_profile = {}
    for i, grp in enumerate(groups):
        p99 = grp["p99"]
        prof = grp["profile"]
        lv = _lv(l_star, prof)
        oracle = min(p99.values())
        choice = model_choice[i] if model_choice[i] in p99 else min(p99, key=p99.get)
        chosen = {"websocket": p99.get(INCUMBENT), "grpc": p99.get("grpc"),
                  "webtransport": p99.get("webtransport"),
                  "broker": p99[choice], "oracle": oracle}
        for k in order:
            v = chosen[k]
            if v is None:
                continue
            policies[k].append(v)
            regrets[k].append(v - oracle)
            hit[k] += int(v <= lv)
        bp = by_profile.setdefault(prof, {k: [] for k in order} | {"_hit": {k: 0 for k in order}, "_n": 0})
        bp["_n"] += 1
        for k in order:
            if chosen[k] is not None:
                bp[k].append(chosen[k])
                bp["_hit"][k] += int(chosen[k] <= lv)
        if choice != INCUMBENT:
            switches += 1

    n_groups = len(groups)
    summary_rows = []
    for k in order:
        vals = policies[k]
        summary_rows.append({
            "policy": k,
            "budget_hit_rate_%": round(100.0 * hit[k] / n_groups, 1),
            "mean_p99_ms": round(float(np.mean(vals)), 2),
            "median_p99_ms": round(float(np.median(vals)), 2),
            "max_p99_ms": round(float(np.max(vals)), 2),
            "mean_regret_ms": round(float(np.mean(regrets[k])), 2),
            "max_regret_ms": round(float(np.max(regrets[k])), 2),
        })
    prof_rows = []
    for prof in ["lan", "regional", "lossy"]:
        if prof not in by_profile:
            continue
        bp = by_profile[prof]
        for k in order:
            if not bp[k]:
                continue
            prof_rows.append({
                "profile": prof, "policy": k, "cells": bp["_n"],
                "budget_hit_rate_%": round(100.0 * bp["_hit"][k] / bp["_n"], 1),
                "mean_p99_ms": round(float(np.mean(bp[k])), 2),
                "median_p99_ms": round(float(np.median(bp[k])), 2),
            })
    acc = float(np.mean([cv_choice[i] == y[i] for i in range(len(y))]))
    return pd.DataFrame(summary_rows), pd.DataFrame(prof_rows), acc, switches, cv_choice


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary", default=os.path.join(
        REPO, "analysis", "figs", "final_v2", "table_summary_diploma.csv"))
    ap.add_argument("--l-star", type=float, default=None)
    ap.add_argument("--out-dir", default=os.path.join(REPO, "analysis", "figs", "final_v2"))
    args = ap.parse_args()

    l_star = args.l_star if args.l_star is not None else L_STAR
    summary = pd.read_csv(args.summary)
    X, y, groups = build_dataset(summary, l_star)
    print(f"dataset: {len(y)} груп, розподіл міток: {dict(pd.Series(y).value_counts())}")

    clf = DecisionTreeClassifier(max_depth=4, min_samples_leaf=1, random_state=0)
    clf.fit(X, y)

    eval_df, prof_df, acc, switches, cv_choice = evaluate(clf, X, y, groups, l_star)
    os.makedirs(args.out_dir, exist_ok=True)
    eval_df.to_csv(os.path.join(args.out_dir, "table_broker.csv"), index=False)
    prof_df.to_csv(os.path.join(args.out_dir, "table_broker_by_profile.csv"), index=False)

    importances = pd.DataFrame({
        "feature": FEATURES,
        "importance": clf.feature_importances_.round(3),
    }).sort_values("importance", ascending=False)
    importances.to_csv(os.path.join(args.out_dir, "table_broker_importance.csv"), index=False)

    rules = export_text(clf, feature_names=FEATURES)
    with open(os.path.join(args.out_dir, "broker_tree_rules.txt"), "w", encoding="utf-8") as f:
        f.write(f"L* = {l_star} ms\nLOO accuracy = {acc:.3f}\n"
                f"switch rate vs {INCUMBENT} = {switches}/{len(y)}\n\n")
        f.write(rules)

    if joblib is not None:
        joblib.dump({"model": clf, "features": FEATURES, "l_star": l_star,
                     "scen_code": SCEN_CODE}, os.path.join(args.out_dir, "broker_model.joblib"))

    print(eval_df.to_string(index=False))
    print("\n=== BY PROFILE ===")
    print(prof_df.to_string(index=False))
    print(f"\nLOO accuracy = {acc:.3f}; switches vs {INCUMBENT} = {switches}/{len(y)}")
    print(importances.to_string(index=False))


if __name__ == "__main__":
    main()
