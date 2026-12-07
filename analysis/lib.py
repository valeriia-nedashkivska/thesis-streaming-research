# Спільні утиліти аналізу: завантаження CSV, агрегація, статистичні тести.
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

# === Парсинг імені файлу ===
# Підтримує обидва порядки:
#   smoke:  echo_grpc_n10_f10_b256.csv
#   full:   grpc_echo_n10_f10_b256_rep1.csv
SUFFIX_RE = re.compile(
    r"n(?P<n>\d+)_f(?P<f>\d+)_b(?P<b>\d+)"
    r"(?:_(?P<profile>lan|regional|lossy))?"
    r"(?:_rep(?P<rep>\d+))?$"
)
KNOWN_METHODS = {"grpc", "websocket", "webtransport"}


def parse_filename(name: str) -> dict | None:
    stem = name[:-4] if name.endswith(".csv") else name
    sfx = SUFFIX_RE.search(stem)
    if not sfx:
        return None
    prefix = stem[: sfx.start()].rstrip("_")
    # У префіксі один з токенів — метод (grpc|websocket), решта склеюється у сценарій.
    parts = prefix.split("_")
    method = None
    scenario_parts: list[str] = []
    for p in parts:
        if p in KNOWN_METHODS and method is None:
            method = p
        else:
            scenario_parts.append(p)
    if method is None or not scenario_parts:
        return None
    return {
        "scenario": "_".join(scenario_parts),
        "method": method,
        "n": int(sfx.group("n")),
        "f": int(sfx.group("f")),
        "b": int(sfx.group("b")),
        "profile": sfx.group("profile") or "lan",
        "rep": int(sfx.group("rep")) if sfx.group("rep") else 1,
    }


# === Завантаження ===
def load_run(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    meta = parse_filename(path.name)
    if meta is None:
        return pd.DataFrame()
    for k, v in meta.items():
        df[k] = v
    df["rtt_ms"] = df["rtt_ns"] / 1e6
    df["t_send_s"] = df["t_send_ns"] / 1e9
    df["t_recv_s"] = df["t_recv_ns"] / 1e9
    df["source_file"] = path.name
    return df


def load_all(results_dir: Path) -> pd.DataFrame:
    """Завантажує всі CSV у одну довгу таблицю."""
    parts = []
    for csv in sorted(Path(results_dir).glob("*.csv")):
        df = load_run(csv)
        if not df.empty:
            parts.append(df)
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


# === Описова статистика ===
def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """Підсумкова таблиця: для кожної (method, scenario, n, f, b) — стандартні показники."""
    rows = []
    grouped = df.groupby(["scenario", "n", "f", "b", "method"], dropna=False)
    for (scenario, n, f, b, method), group in grouped:
        total = len(group)
        ok = group[group["ok"] == 1]
        if ok.empty:
            continue
        rtt = ok["rtt_ms"]
        duration_s = ok["t_recv_s"].max() - ok["t_recv_s"].min()
        rows.append({
            "scenario": scenario, "n": n, "f": f, "b": b,
            "method": method,
            "samples": len(ok),
            "loss_%": round((total - len(ok)) / max(total, 1) * 100, 2),
            "p50_ms": round(rtt.median(), 2),
            "p95_ms": round(rtt.quantile(0.95), 2),
            "p99_ms": round(rtt.quantile(0.99), 2),
            "mean_ms": round(rtt.mean(), 2),
            "tput_msg_s": round(len(ok) / max(duration_s, 1e-6), 1),
        })
    return pd.DataFrame(rows).sort_values(["scenario", "n", "f", "b", "method"]).reset_index(drop=True)


# === Статистичні тести ===
def mannwhitney_vs(df: pd.DataFrame, alpha: float = 0.01) -> pd.DataFrame:
    """Для кожної унікальної комбінації (scenario, n, f, b) порівнюємо WS vs gRPC."""
    rows = []
    for (scenario, n, f, b), group in df[df["ok"] == 1].groupby(["scenario", "n", "f", "b"]):
        ws = group[group["method"] == "websocket"]["rtt_ms"].values
        gc = group[group["method"] == "grpc"]["rtt_ms"].values
        if len(ws) < 30 or len(gc) < 30:
            continue
        u, p = stats.mannwhitneyu(ws, gc, alternative="two-sided")
        diff_median = float(np.median(gc) - np.median(ws))

        # бутстреп CI для (median_grpc - median_ws)
        rng = np.random.default_rng(42)
        n_bs = 5000
        bs = np.empty(n_bs)
        for i in range(n_bs):
            ws_s = rng.choice(ws, size=len(ws), replace=True)
            gc_s = rng.choice(gc, size=len(gc), replace=True)
            bs[i] = np.median(gc_s) - np.median(ws_s)
        ci_lo, ci_hi = np.quantile(bs, [alpha / 2, 1 - alpha / 2])

        significant = p < alpha and not (ci_lo <= 0 <= ci_hi)
        winner = "websocket" if significant and diff_median > 0 else \
                 "grpc" if significant and diff_median < 0 else "tie"

        rows.append({
            "scenario": scenario, "n": n, "f": f, "b": b,
            "ws_p50_ms": round(float(np.median(ws)), 2),
            "grpc_p50_ms": round(float(np.median(gc)), 2),
            "diff_grpc_minus_ws_ms": round(diff_median, 2),
            "ci_low_ms": round(float(ci_lo), 2),
            "ci_high_ms": round(float(ci_hi), 2),
            "p_value": float(f"{p:.2e}"),
            "significant": significant,
            "faster": winner,
        })
    return pd.DataFrame(rows).sort_values(["scenario", "n", "f", "b"]).reset_index(drop=True)