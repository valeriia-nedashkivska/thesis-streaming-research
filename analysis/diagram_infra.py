from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

HERE = Path(__file__).resolve().parent
D = HERE / "figs" / "final_v2"
D.mkdir(parents=True, exist_ok=True)

C_CLOUD = "#232f3e"
C_REGION = "#1b6ec2"
C_VPC = "#2e8b57"
C_NODE = "#eef3fb"
C_NODE_EDGE = "#1f77b4"
C_SRV = "#ff7f0e"
C_WS = "#ff7f0e"
C_GRPC = "#1f77b4"
C_WT = "#2ca02c"


def _box(ax, xy, w, h, fc, ec, lw=1.6, rad=0.02, alpha=1.0, z=1):
    b = FancyBboxPatch(xy, w, h, boxstyle=f"round,pad=0.01,rounding_size={rad}",
                       fc=fc, ec=ec, lw=lw, alpha=alpha, zorder=z)
    ax.add_patch(b)
    return b


def _txt(ax, x, y, s, size=11, color="#111", weight="normal", ha="center", va="center", z=5):
    ax.text(x, y, s, fontsize=size, color=color, weight=weight, ha=ha, va=va, zorder=z)


def draw():
    fig, ax = plt.subplots(figsize=(13.5, 8.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    _box(ax, (2, 4), 96, 92, "#ffffff", C_CLOUD, lw=2.4, rad=0.015)
    _txt(ax, 8, 93.5, "AWS Cloud", size=14, color=C_CLOUD, weight="bold", ha="left")
    _txt(ax, 97, 93.5, "акаунт 6138527...", size=10, color="#555", ha="right")

    _box(ax, (5, 8), 90, 82, "#f5f9ff", C_REGION, lw=2.0)
    _txt(ax, 11, 86.5, "Регіон eu-north-1 (Stockholm)", size=12.5, color=C_REGION,
         weight="bold", ha="left")

    _box(ax, (9, 14), 82, 68, "#f2fbf5", C_VPC, lw=2.0)
    _txt(ax, 15.5, 78.5, "VPC 10.0.0.0/16", size=12, color=C_VPC, weight="bold", ha="left")

    _box(ax, (12, 18), 76, 56, "#ffffff", "#7fbf9a", lw=1.6)
    _txt(ax, 20, 70.5, "Public subnet 10.0.1.0/24", size=11, color="#2e8b57", ha="left")

    _box(ax, (14, 22), 36, 44, C_NODE, C_NODE_EDGE, lw=2.0)
    _txt(ax, 32, 62.5, "EC2 server — c6i.xlarge", size=12, color=C_NODE_EDGE,
         weight="bold")
    _txt(ax, 32, 59.5, "4 vCPU · 8 ГБ · Nitro · 10.0.1.173", size=9.5, color="#555")
    _box(ax, (17, 50), 30, 7, "#fff3e6", C_GRPC, lw=1.3)
    _txt(ax, 32, 53.5, "gRPC :50051  (HTTP/2, TLS)", size=10, color=C_GRPC)
    _box(ax, (17, 42), 30, 7, "#fff3e6", C_WS, lw=1.3)
    _txt(ax, 32, 45.5, "WebSocket :8080  (wss)", size=10, color=C_WS)
    _box(ax, (17, 34), 30, 7, "#eafaef", C_WT, lw=1.3)
    _txt(ax, 32, 37.5, "WebTransport :4433/udp  (QUIC/H3)", size=9.5, color=C_WT)
    _box(ax, (17, 26.5), 30, 6, "#eef0f2", "#7f7f7f", lw=1.1)
    _txt(ax, 32, 29.5, "Prometheus :9101–9103", size=9.5, color="#555")
    _txt(ax, 32, 23.5, "netem (tc) на ens5", size=9.5, color="#d62728", weight="bold")

    _box(ax, (52, 22), 34, 44, C_NODE, C_NODE_EDGE, lw=2.0)
    _txt(ax, 69, 62.5, "EC2 client — c6i.xlarge", size=12, color=C_NODE_EDGE,
         weight="bold")
    _txt(ax, 69, 59.5, "4 vCPU · 8 ГБ · Nitro · 10.0.1.218", size=9.5, color="#555")
    _box(ax, (55, 48), 28, 9, "#eef3fb", "#1f77b4", lw=1.3)
    _txt(ax, 69, 54.5, "loadgen", size=11, color="#1f77b4", weight="bold")
    _txt(ax, 69, 51, "n клієнтів, f Гц, payload b", size=9, color="#555")
    _box(ax, (55, 37), 28, 8, "#eafaef", "#2ca02c", lw=1.3)
    _txt(ax, 69, 42.5, "run_matrix_diploma", size=10, color="#2ca02c")
    _txt(ax, 69, 39.5, "+ брокер (дерево рішень)", size=9, color="#555")
    _txt(ax, 69, 29.5, "netem (tc) на ens5", size=9.5, color="#d62728", weight="bold")
    _txt(ax, 69, 25.5, "P = (L, X, O, C, R)", size=9.5, color="#555")

    for y, col, lbl in [(52.5, C_GRPC, "gRPC"), (45, C_WS, "WS"), (37.5, C_WT, "WT")]:
        a = FancyArrowPatch((55, y), (47, y), arrowstyle="<->", mutation_scale=16,
                            color=col, lw=2.2, zorder=4)
        ax.add_patch(a)

    _txt(ax, 49.5, 57.5, "TLS по трьох протоколах", size=9.5, color="#333")

    _box(ax, (12, 15.5), 76, 2.2, "#fdecef", "#d62728", lw=1.2)
    _txt(ax, 50, 16.6, "Security Group: SSH 22 · метрики 9090–9103 · intra-VPC TCP/UDP",
         size=9.5, color="#d62728")

    igw = _box(ax, (40, 82.5), 20, 5, "#eaf0ff", C_REGION, lw=1.6)
    _txt(ax, 50, 85, "Internet Gateway", size=10, color=C_REGION)
    a = FancyArrowPatch((50, 74), (50, 82.5), arrowstyle="-", mutation_scale=12,
                        color=C_REGION, lw=1.6, zorder=2)
    ax.add_patch(a)

    _box(ax, (9, 9), 40, 3.4, "#f0f0f0", "#999", lw=1.0)
    _txt(ax, 29, 10.7, "Terraform IaC · AWS Budgets $20 · mandatory destroy",
         size=9.5, color="#333")
    _box(ax, (51, 9), 40, 3.4, "#f0f0f0", "#999", lw=1.0)
    _txt(ax, 71, 10.7, "netem: LAN · regional (20±5 мс, 0.1%) · lossy (40±10 мс, 1%)",
         size=9, color="#333")

    fig.savefig(D / "fig_aws_infra.png", dpi=200)
    plt.close(fig)
    print("saved", D / "fig_aws_infra.png")


if __name__ == "__main__":
    draw()
