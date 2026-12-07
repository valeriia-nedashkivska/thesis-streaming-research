from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon

HERE = Path(__file__).resolve().parent
D = HERE / "figs" / "final_v2"
D.mkdir(parents=True, exist_ok=True)

C_EDGE = "#1f77b4"
C_FILL = "#eef3fb"
C_DEC = "#fff3e6"
C_DEC_EDGE = "#ff7f0e"
C_ACT = "#eafaef"
C_ACT_EDGE = "#2ca02c"
C_FB = "#d62728"
C_WS = "#ff7f0e"
C_GRPC = "#1f77b4"
C_WT = "#2ca02c"


def _box(ax, xy, w, h, fc, ec, lw=1.6, rad=0.03, z=2):
    b = FancyBboxPatch(xy, w, h, boxstyle=f"round,pad=0.01,rounding_size={rad}",
                       fc=fc, ec=ec, lw=lw, zorder=z)
    ax.add_patch(b)


def _txt(ax, x, y, s, size=11, color="#111", weight="normal", ha="center", va="center", z=5):
    ax.text(x, y, s, fontsize=size, color=color, weight=weight, ha=ha, va=va, zorder=z)


def _arrow(ax, p1, p2, color="#333", lw=2.0, style="->", z=3):
    a = FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=16, color=color, lw=lw, zorder=z)
    ax.add_patch(a)


def draw_algorithm():
    fig, ax = plt.subplots(figsize=(9.2, 11.0))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")
    cx = 50

    _box(ax, (18, 90), 64, 7.5, C_FILL, C_EDGE, lw=1.8)
    _txt(ax, cx, 93.8, "Збір метрик за минуле вікно (Prometheus):", size=11, weight="bold")
    _txt(ax, cx, 91.3, "n, f, b, профіль ν=(d, j, l), cur_p99 інкумбента", size=10)

    _box(ax, (22, 79), 56, 6.5, C_FILL, C_EDGE, lw=1.6)
    _txt(ax, cx, 82.2, "Формування вектора ознак сценарію та стану", size=10.5)

    _box(ax, (22, 68), 56, 6.5, C_DEC, C_DEC_EDGE, lw=1.8)
    _txt(ax, cx, 71.9, "Дерево рішень (CART, h \u2264 4):", size=10.5, weight="bold")
    _txt(ax, cx, 69.4, "метод-кандидат на наступне вікно", size=10)

    diamond = Polygon([(cx, 62), (84, 52), (cx, 42), (16, 52)], closed=True,
                      fc=C_DEC, ec=C_DEC_EDGE, lw=1.8, zorder=2)
    ax.add_patch(diamond)
    _txt(ax, cx, 54.5, "Гістерезис:", size=10.5, weight="bold")
    _txt(ax, cx, 51.5, "кандидат кращий за інкумбента", size=10)
    _txt(ax, cx, 48.8, "на max(3 мс, 10%)?", size=10)

    _box(ax, (6, 30), 34, 7.5, C_FILL, "#7f7f7f", lw=1.6)
    _txt(ax, 23, 34.6, "Ні \u2192 зберегти", size=10.5, weight="bold")
    _txt(ax, 23, 32.0, "інкумбента (без перемикання)", size=9.5)

    _box(ax, (60, 30), 34, 7.5, C_ACT, C_ACT_EDGE, lw=1.6)
    _txt(ax, 77, 34.6, "Так \u2192 перемкнути", size=10.5, weight="bold")
    _txt(ax, 77, 32.0, "протокол на кандидата", size=9.5)

    _box(ax, (22, 18), 56, 7.0, C_ACT, C_ACT_EDGE, lw=1.6)
    _txt(ax, cx, 21.5, "Відкриття з'єднань наступного вікна", size=10)

    _box(ax, (18, 6), 64, 7.0, "#fdecef", C_FB, lw=1.6)
    _txt(ax, cx, 9.5, "Фіксація фактичних P=(L,X,O,C,R) \u2192", size=10, color=C_FB)
    _txt(ax, cx, 7.2, "періодичне перенавчання дерева", size=10, color=C_FB)

    _arrow(ax, (cx, 90), (cx, 85.5))
    _arrow(ax, (cx, 79), (cx, 74.5))
    _arrow(ax, (cx, 68), (cx, 62))
    _arrow(ax, (16, 52), (23, 52), color="#7f7f7f")
    _arrow(ax, (23, 52), (23, 37.5), color="#7f7f7f")
    _arrow(ax, (84, 52), (77, 52), color=C_ACT_EDGE)
    _arrow(ax, (77, 52), (77, 37.5), color=C_ACT_EDGE)
    _arrow(ax, (23, 30), (40, 25), color="#7f7f7f")
    _arrow(ax, (77, 30), (60, 25), color=C_ACT_EDGE)
    _arrow(ax, (cx, 18), (cx, 13))
    _arrow(ax, (18, 9.5), (8, 9.5), color=C_FB)
    _arrow(ax, (8, 9.5), (8, 93.8), color=C_FB, lw=1.4, style="-")
    _arrow(ax, (8, 93.8), (18, 93.8), color=C_FB, lw=1.4)

    fig.savefig(D / "fig_broker_algorithm.png", dpi=200)
    plt.close(fig)
    print("saved", D / "fig_broker_algorithm.png")


def draw_integration():
    fig, ax = plt.subplots(figsize=(12.2, 7.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    GRAY = "#7f7f7f"

    _box(ax, (4, 28), 38, 60, "#ffffff", C_EDGE, lw=2.2)
    _txt(ax, 23, 85, "Мікросервіс-клієнт", size=12.5, color=C_EDGE, weight="bold")
    _box(ax, (9, 66), 28, 13, C_FILL, C_EDGE, lw=1.6)
    _txt(ax, 23, 74, "Прикладна логіка", size=11.5, weight="bold")
    _txt(ax, 23, 70.5, "(без змін)", size=10, color="#555")
    _box(ax, (9, 40), 28, 18, C_ACT, C_ACT_EDGE, lw=1.8)
    _txt(ax, 23, 54.5, "Брокер", size=12, color=C_ACT_EDGE, weight="bold")
    _txt(ax, 23, 51.2, "(бібліотека / sidecar)", size=9.5, color="#555")
    _txt(ax, 23, 47.5, "дерево рішень + гістерезис", size=9.5)
    _txt(ax, 23, 44, "вибір протоколу на вікно", size=9.5)

    _arrow(ax, (23, 58), (23, 66), color=GRAY)
    _txt(ax, 31.5, 62, "обраний\nпротокол", size=8.5, color=GRAY)

    _box(ax, (60, 28), 36, 60, "#ffffff", C_EDGE, lw=2.2)
    _txt(ax, 78, 85, "Мікросервіси-сервери", size=12.5, color=C_EDGE, weight="bold")
    _box(ax, (64, 64), 28, 8, "#fff3e6", C_GRPC, lw=1.4)
    _txt(ax, 78, 68, "gRPC :50051 (HTTP/2)", size=10, color=C_GRPC)
    _box(ax, (64, 52), 28, 8, "#fff3e6", C_WS, lw=1.4)
    _txt(ax, 78, 56, "WebSocket :8080 (wss)", size=10, color=C_WS)
    _box(ax, (64, 40), 28, 8, "#eafaef", C_WT, lw=1.4)
    _txt(ax, 78, 44, "WebTransport :4433 (QUIC)", size=9.5, color=C_WT)

    _arrow(ax, (37, 72), (64, 68), color=C_GRPC, lw=2.0, style="<->")
    _arrow(ax, (37, 72), (64, 56), color=C_WS, lw=2.0, style="<->")
    _arrow(ax, (37, 72), (64, 44), color=C_WT, lw=2.0, style="<->")
    _txt(ax, 50, 94, "двосторонній обмін даними\nза обраним протоколом (TLS)", size=9.5, color="#333")

    _box(ax, (33, 8), 34, 11, "#eef0f2", GRAY, lw=1.6)
    _txt(ax, 50, 15.5, "Моніторинг (Prometheus)", size=10.5, weight="bold")
    _txt(ax, 50, 12, "метрики вікна: L, X, O, C, R", size=9.5, color="#555")

    _arrow(ax, (78, 28), (61, 18), color=GRAY)
    _txt(ax, 86, 23, "вимірювання\nз'єднань", size=8.5, color=GRAY)
    _arrow(ax, (39, 17), (23, 40), color=GRAY)
    _txt(ax, 45, 25, "метрики\nза вікно", size=8.5, color=GRAY)

    _txt(ax, 50, 3,
         "Суцільні кольорові стрілки \u2013 потік даних; сірі \u2013 контур керування (метрики та вибір протоколу)",
         size=9, color="#555")

    fig.savefig(D / "fig_broker_integration.png", dpi=200)
    plt.close(fig)
    print("saved", D / "fig_broker_integration.png")


if __name__ == "__main__":
    draw_algorithm()
    draw_integration()
