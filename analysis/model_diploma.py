from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from analysis.lib import load_all
from analysis.simulation.mg1 import ServiceTimeParams, run_mg1

sns.set_theme(style="whitegrid", context="talk")
plt.rcParams["figure.dpi"] = 110
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"
plt.rcParams["hatch.linewidth"] = 0.6

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results" / "full_run_diploma"
D = HERE / "figs" / "final_v2"
D.mkdir(parents=True, exist_ok=True)

METHOD_ORDER = ["websocket", "grpc", "webtransport"]
METHOD_LABEL = {"grpc": "gRPC", "websocket": "WebSocket", "webtransport": "WebTransport"}
PROFILE_LABEL = {"lan": "LAN", "regional": "регіональний", "lossy": "з втратами"}
PROFILE_ORDER = ["lan", "regional", "lossy"]

BAR_GRAY = {"websocket": "0.90", "grpc": "0.62", "webtransport": "0.35"}
BAR_HATCH = {"websocket": "////", "grpc": "....", "webtransport": "xxxx"}
LINE_STYLE = {"websocket": "-", "grpc": "--", "webtransport": "-."}
LINE_MARKER = {"websocket": "o", "grpc": "s", "webtransport": "^"}
THRESH = dict(color="black", ls=":", lw=1.6)


def _style_bars(axes, legend=None, order=METHOD_ORDER):
    for ax in axes:
        for cont, m in zip(ax.containers, order):
            for bar in cont:
                bar.set_facecolor(BAR_GRAY[m])
                bar.set_edgecolor("black")
                bar.set_linewidth(0.8)
                bar.set_hatch(BAR_HATCH[m])
    if legend is not None:
        handles = getattr(legend, "legend_handles", None)
        if handles is None:
            handles = getattr(legend, "legendHandles", [])
        for h, m in zip(handles, order):
            h.set_facecolor(BAR_GRAY[m])
            h.set_edgecolor("black")
            h.set_hatch(BAR_HATCH[m])


def parse_es_ms():
    raw = (RESULTS / "_server_metrics_raw.txt").read_text(encoding="utf-8", errors="ignore")
    sums, counts = {}, {}
    for m in re.finditer(
            r'benchmark_server_processing_seconds_(sum|count)\{method="(\w+)",rpc="echo"\}\s+([0-9.eE+-]+)',
            raw):
        kind, method, val = m.group(1), m.group(2), float(m.group(3))
        (sums if kind == "sum" else counts)[method] = val
    es = {}
    for method in sums:
        if counts.get(method):
            es[method] = sums[method] / counts[method] * 1000.0
    return es


def calib_sigma(df, method):
    sub = df[(df["scenario"] == "echo") & (df["n"] == 10) & (df["profile"] == "lan") &
             (df["method"] == method) & (df["ok"] == 1)]
    rtt_s = sub["rtt_ms"].values / 1000.0
    rtt_s = rtt_s[rtt_s > 0]
    if len(rtt_s) < 50:
        return 0.5
    return float(np.log(rtt_s).std())


def _plot_sim_sweep(sim):
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    for method in METHOD_ORDER:
        s = sim[sim["method"] == method].sort_values("rho")
        if s.empty:
            continue
        ax.plot(s["rho"], s["sojourn_p99_ms"], color="black", lw=1.8,
                ls=LINE_STYLE[method], marker=LINE_MARKER[method], ms=7,
                markerfacecolor="white", markeredgecolor="black",
                label=METHOD_LABEL[method])
    ax.axvline(0.6, **THRESH)
    ax.set_xlabel("Завантаження сервера ρ = λ · E[S]")
    ax.set_ylabel("p99 часу в системі, мс")
    ax.set_yscale("log")
    ax.legend(title="метод", fontsize=11, title_fontsize=11)
    fig.savefig(D / "fig_sim_sweep_v2.png")
    plt.close(fig)


def _plot_capacity(es_ms):
    lambdas = np.linspace(2000, 200000, 60)
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    for method in METHOD_ORDER:
        if method not in es_ms:
            continue
        es = es_ms[method] / 1000.0
        c = [max(1, math.ceil(lam * es / 0.6)) for lam in lambdas]
        ax.plot(lambdas / 1000.0, c, color="black", lw=1.8,
                ls=LINE_STYLE[method], marker=LINE_MARKER[method], ms=6,
                markevery=8, markerfacecolor="white", markeredgecolor="black",
                label=METHOD_LABEL[method])
    ax.set_xlabel("Цільовий сукупний потік Λ, тис. повід./с")
    ax.set_ylabel("Потрібно екземплярів сервера c")
    ax.legend(title="метод", fontsize=11, title_fontsize=11)
    fig.savefig(D / "fig_capacity_v2.png")
    plt.close(fig)


def sim_and_capacity(df, es_ms):
    sweep_rows = []
    diag = {}
    for method in METHOD_ORDER:
        if method not in es_ms:
            continue
        es = es_ms[method] / 1000.0
        sigma = calib_sigma(df, method)
        svc = ServiceTimeParams(mu_log=float(-sigma ** 2 / 2), sigma_log=sigma)
        diag[method] = {"E_S_ms": round(es_ms[method], 4), "sigma_log": round(sigma, 3),
                        "mu_per_channel": round(1 / es, 1)}
        for rho in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]:
            d = run_mg1(rho, svc, duration_s=20000, warmup_s=2000)
            if d.empty:
                continue
            s = d["sojourn_ms"] * es_ms[method] / 1000.0
            sweep_rows.append({"method": method, "rho": rho,
                               "sojourn_p50_ms": round(s.quantile(0.5), 4),
                               "sojourn_p95_ms": round(s.quantile(0.95), 4),
                               "sojourn_p99_ms": round(s.quantile(0.99), 4)})
    sim = pd.DataFrame(sweep_rows)
    sim.to_csv(D / "table_sim_diploma.csv", index=False)
    pd.DataFrame(diag).T.to_csv(D / "table_service_diploma.csv")

    _plot_sim_sweep(sim)
    _plot_capacity(es_ms)
    return diag


def latency_percentiles():
    df = pd.read_csv(D / "table_summary_diploma.csv")
    sel = df[(df["scenario"] == "echo") & (df["n"] == 50) & (df["b"] == 256)].copy()
    sel["profile_l"] = sel["profile"].map(PROFILE_LABEL)
    long = sel.melt(id_vars=["profile", "profile_l", "method"],
                    value_vars=["p50_ms", "p95_ms", "p99_ms"],
                    var_name="percentile", value_name="latency_ms")
    long["percentile"] = long["percentile"].str.replace("_ms", "")
    long["method_l"] = long["method"].map(METHOD_LABEL)
    g = sns.catplot(data=long, kind="bar", x="profile", y="latency_ms", hue="method_l",
                    col="percentile", col_order=["p50", "p95", "p99"],
                    order=PROFILE_ORDER,
                    hue_order=[METHOD_LABEL[m] for m in METHOD_ORDER],
                    palette={METHOD_LABEL[m]: BAR_GRAY[m] for m in METHOD_ORDER},
                    height=4.3, aspect=1.0, sharey=False)
    for ax in g.axes.flat:
        plt.setp(ax.get_xticklabels(), rotation=20, fontsize=10)
    g.set_axis_labels("", "RTT, мс")
    g.set_titles("{col_name}")
    _style_bars(g.axes.flat, g.legend)
    if g.legend is not None:
        g.legend.set_title("метод")
    g.savefig(D / "fig_latency_percentiles_v2.png")
    plt.close(g.figure)


def throughput():
    df = pd.read_csv(D / "table_summary_diploma.csv")
    sel = df[(df["scenario"] == "echo") & (df["n"] == 50) & (df["b"] == 256)].copy()
    sel["method_l"] = sel["method"].map(METHOD_LABEL)
    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    sns.barplot(data=sel, x="profile", y="tput_mean", hue="method_l",
                order=PROFILE_ORDER,
                hue_order=[METHOD_LABEL[m] for m in METHOD_ORDER],
                palette={METHOD_LABEL[m]: BAR_GRAY[m] for m in METHOD_ORDER}, ax=ax)
    ax.set_xticklabels([PROFILE_LABEL[p] for p in PROFILE_ORDER])
    ax.set_xlabel("")
    ax.set_ylabel("Пропускна здатність, повід./с")
    _style_bars([ax], ax.get_legend())
    ax.legend(title="метод", fontsize=10, title_fontsize=11)
    _style_bars([ax], ax.get_legend())
    fig.savefig(D / "fig_throughput_v2.png")
    plt.close(fig)


def replot_from_csv():
    sim = pd.read_csv(D / "table_sim_diploma.csv")
    _plot_sim_sweep(sim)
    svc = pd.read_csv(D / "table_service_diploma.csv", index_col=0)
    es_ms = {m: float(svc.loc[m, "E_S_ms"]) for m in svc.index}
    _plot_capacity(es_ms)
    latency_percentiles()
    throughput()
    print("model figs re-styled from CSV at", D)


def main():
    df = load_all(RESULTS)
    es_ms = parse_es_ms()
    print("E_S_ms:", {k: round(v, 4) for k, v in es_ms.items()})
    diag = sim_and_capacity(df, es_ms)
    print("diag:", diag)
    latency_percentiles()
    throughput()
    print("model figs written to", D)


if __name__ == "__main__":
    main()
