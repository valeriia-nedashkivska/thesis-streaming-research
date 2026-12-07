from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.patches import Patch

from analysis.lib import load_all

sns.set_theme(style="whitegrid", context="talk")
plt.rcParams["figure.dpi"] = 110
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["savefig.bbox"] = "tight"
plt.rcParams["hatch.linewidth"] = 0.6

METHOD_ORDER = ["websocket", "grpc", "webtransport"]
BAR_GRAY = {"websocket": "0.90", "grpc": "0.62", "webtransport": "0.35"}
BAR_HATCH = {"websocket": "////", "grpc": "....", "webtransport": "xxxx"}
LINE_STYLE = {"websocket": "-", "grpc": "--", "webtransport": "-."}
LINE_MARKER = {"websocket": "o", "grpc": "s", "webtransport": "^"}
GRAY_PALETTE = {m: BAR_GRAY[m] for m in METHOD_ORDER}

PROFILE_ORDER = ["lan", "regional", "lossy"]
PROFILE_TITLE = {"lan": "LAN", "regional": "regional (20±5 мс, 0.1%)",
                 "lossy": "lossy (40±10 мс, 1%)"}
SCEN_TITLE = {"echo": "echo", "server_stream": "server-stream",
              "bidirectional": "bidirectional"}

HERE = Path(__file__).resolve().parent
D = HERE / "figs" / "final_v2"
RESULTS = HERE / "results" / "full_run_diploma"
L_STAR = {"lan": 10.0, "regional": 100.0, "lossy": 300.0}
THRESH = dict(color="black", ls=":", lw=1.6)


def _profile_cat(df):
    df = df.copy()
    df["profile"] = pd.Categorical(df["profile"], PROFILE_ORDER, ordered=True)
    return df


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


def latency_by_load():
    df = pd.read_csv(D / "table_summary_diploma.csv")
    df = df[(df["scenario"] == "echo") & (df["f"] == 100) & (df["b"] == 256)]
    df = _profile_cat(df)
    g = sns.catplot(data=df, kind="bar", x="n", y="p99_ms", hue="method",
                    col="profile", col_order=PROFILE_ORDER,
                    palette=GRAY_PALETTE, hue_order=METHOD_ORDER,
                    height=4.3, aspect=1.0, sharey=False)
    for ax, prof in zip(g.axes.flat, PROFILE_ORDER):
        ax.axhline(L_STAR[prof], **THRESH)
        ax.set_title(PROFILE_TITLE[prof])
    g.set_axis_labels("Кількість клієнтів n", "p99 RTT, мс")
    _style_bars(g.axes.flat, g.legend)
    if g.legend is not None:
        g.legend.set_title("метод")
    g.savefig(D / "fig_latency_by_load.png")
    plt.close(g.figure)


def payload_sweep():
    df = pd.read_csv(D / "table_summary_diploma.csv")
    df = df[(df["scenario"] == "echo") & (df["n"] == 10) & (df["f"] == 100)]
    bs = sorted(df["b"].unique())
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), sharey=False)
    for ax, prof in zip(axes, PROFILE_ORDER):
        for m in METHOD_ORDER:
            sub = df[(df["profile"] == prof) & (df["method"] == m)].sort_values("b")
            if sub.empty:
                continue
            ax.plot(sub["b"].astype(str), sub["p99_ms"], color="black",
                    ls=LINE_STYLE[m], marker=LINE_MARKER[m], lw=1.8, ms=7,
                    markerfacecolor="white", markeredgecolor="black", label=m)
        ax.set_title(PROFILE_TITLE[prof])
        ax.set_xlabel("Розмір повідомлення, байт")
    axes[0].set_ylabel("p99 RTT, мс")
    axes[0].legend(title="метод", fontsize=11)
    fig.savefig(D / "fig_payload_sweep.png")
    plt.close(fig)


def scenario_compare():
    df = pd.read_csv(D / "table_summary_diploma.csv")
    df = df[(df["n"] == 10) & (df["f"] == 100) & (df["b"] == 256)]
    df = _profile_cat(df)
    df["scen"] = df["scenario"].map(SCEN_TITLE).fillna(df["scenario"])
    g = sns.catplot(data=df, kind="bar", x="scen", y="p99_ms", hue="method",
                    col="profile", col_order=PROFILE_ORDER,
                    palette=GRAY_PALETTE, hue_order=METHOD_ORDER,
                    height=4.3, aspect=1.05, sharey=False)
    for ax, prof in zip(g.axes.flat, PROFILE_ORDER):
        ax.set_title(PROFILE_TITLE[prof])
        plt.setp(ax.get_xticklabels(), rotation=20, fontsize=11)
    g.set_axis_labels("", "p99 RTT, мс")
    _style_bars(g.axes.flat, g.legend)
    if g.legend is not None:
        g.legend.set_title("метод")
    g.savefig(D / "fig_scenario_compare.png")
    plt.close(g.figure)


def broker_plot():
    path = D / "table_broker.csv"
    if not path.exists():
        return
    df = pd.read_csv(path)
    order = ["websocket", "grpc", "webtransport", "broker", "oracle"]
    gray = {"websocket": "0.90", "grpc": "0.62", "webtransport": "0.35",
            "broker": "0.20", "oracle": "0.78"}
    hatch = {"websocket": "////", "grpc": "....", "webtransport": "xxxx",
             "broker": "++", "oracle": "oo"}
    df = df.set_index("policy").reindex(order).reset_index()
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6))
    specs = [("budget_hit_rate_%", "Частка комірок у межах бюджету L*", "budget hit rate, %"),
             ("mean_p99_ms", "Середній p99 за політикою", "середній p99, мс")]
    for ax, (col, title, ylabel) in zip(axes, specs):
        for i, pol in enumerate(order):
            val = df.loc[df["policy"] == pol, col]
            if val.empty:
                continue
            ax.bar(i, float(val.iloc[0]), color=gray[pol], edgecolor="black",
                   linewidth=0.8, hatch=hatch[pol])
        ax.set_title(title)
        ax.set_xlabel("")
        ax.set_ylabel(ylabel)
        ax.set_xticks(range(len(order)))
        ax.set_xticklabels(order, rotation=15, fontsize=11)
    axes[0].set_ylim(0, 105)
    fig.savefig(D / "fig_broker.png")
    plt.close(fig)


def cdf_plot():
    df = load_all(RESULTS)
    if df.empty:
        return
    sub = df[(df["scenario"] == "echo") & (df["n"] == 50) & (df["f"] == 100) &
             (df["b"] == 256) & (df["ok"] == 1)]
    sub = _profile_cat(sub)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), sharey=True)
    for ax, prof in zip(axes, PROFILE_ORDER):
        for m in METHOD_ORDER:
            vals = sub[(sub["profile"] == prof) & (sub["method"] == m)]["rtt_ms"].values
            if len(vals) == 0:
                continue
            xs = np.sort(vals)
            ys = np.arange(1, len(xs) + 1) / len(xs)
            me = max(1, len(xs) // 8)
            ax.plot(xs, ys, color="black", ls=LINE_STYLE[m], lw=1.8,
                    marker=LINE_MARKER[m], markevery=me, ms=6,
                    markerfacecolor="white", markeredgecolor="black", label=m)
        ax.axvline(L_STAR[prof], **THRESH)
        ax.set_title(PROFILE_TITLE[prof])
        ax.set_xlabel("RTT, мс")
        ax.set_xscale("log")
    axes[0].set_ylabel("CDF")
    axes[0].legend(title="метод", fontsize=11)
    fig.savefig(D / "fig_cdf_by_profile.png")
    plt.close(fig)


if __name__ == "__main__":
    latency_by_load()
    payload_sweep()
    scenario_compare()
    broker_plot()
    cdf_plot()
    print("figs written to", D)
