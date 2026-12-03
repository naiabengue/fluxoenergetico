"""Gráficos estáticos (PNG) para as peças de dados. Cores validadas para daltonismo (contraste ≥ 3:1)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

SERIES = ["#1f68c1", "#b8760a"]          # ordem fixa; validado com validate_palette.js (modo claro)
INK, MUTED, GRID = "#10324a", "#5a6872", "#e3e9e6"


def _num(v: float, d: int) -> str:
    return f"{v:,.{d}f}".replace(",", " ").replace(".", ",")


def _fit_labels(fig, labels, pad_px: float = 12) -> None:
    """Encolhe a área do gráfico até os rótulos finais caberem na imagem (nomes longos não ficam cortados)."""
    for _ in range(4):
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        width = fig.bbox.width
        overflow = max((t.get_window_extent(renderer).x1 for t in labels), default=0) + pad_px - width
        if overflow <= 0:
            return
        right = fig.subplotpars.right - overflow / width
        fig.subplots_adjust(right=max(0.5, right))


def line_chart(series: dict[str, list[tuple[str, float]]], path: Path, ylabel: str, decimals: int = 1,
               source: str = "") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    labels = []
    for i, (label, pts) in enumerate(series.items()):
        pts = sorted(pts)
        xs = [date.fromisoformat(d) for d, _ in pts]
        ys = [v for _, v in pts]
        color = SERIES[i % len(SERIES)]
        ax.plot(xs, ys, color=color, linewidth=2, solid_capstyle="round", label=label)
        ax.plot(xs[-1], ys[-1], "o", color=color, markersize=6, markeredgecolor="white", markeredgewidth=2)
        labels.append(ax.annotate(f"{label}: {_num(ys[-1], decimals)}", (xs[-1], ys[-1]), xytext=(8, 0),
                                  textcoords="offset points", va="center", fontsize=9, color=INK))
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis="y", color=GRID, linewidth=1)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: _num(v, 0 if decimals == 0 else 1)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.margins(x=0.02)
    if len(series) > 1:
        ax.legend(frameon=False, fontsize=9, labelcolor=INK, loc="upper left", ncols=len(series))
    if source:
        fig.text(0.01, 0.01, f"Fonte: {source}", fontsize=8, color=MUTED)
    fig.subplots_adjust(right=0.82, bottom=0.14)
    _fit_labels(fig, labels)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------------------------------------------
# Formatos informativos para notícias (linha editorial v3, secção 9). Os valores, eixos, escalas e proporções
# resultam sempre de dados verificados e de uma construção controlada — nunca de um gerador de imagens.

def _caption(fig, caption: str) -> None:
    if caption:
        fig.text(0.01, 0.015, caption, fontsize=10, color=MUTED, wrap=True)


def _finish(fig, path: Path, caption: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _caption(fig, caption)
    # bbox_inches="tight" corta a margem branca: no carrossel o gráfico tem de encher o diapositivo para ser
    # legível no telemóvel, e no artigo não ganha nada com espaço morto à volta.
    fig.savefig(path, facecolor="white", bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    return path


def composition_bar(values: list[tuple[str, float]], path: Path, unit: str = "%", caption: str = "",
                    decimals: int = 0) -> Path:
    """«De que se compõe?» — uma barra empilhada com as parcelas confirmadas, na escala real."""
    fig, ax = plt.subplots(figsize=(8, 2.6), dpi=150)
    palette = [SERIES[0], SERIES[1], MUTED, "#2e7d6b", "#8a5a9e"]
    left = 0.0
    for i, (label, value) in enumerate(values):
        colour = palette[i % len(palette)]
        ax.barh([0], [value], left=[left], color=colour, height=0.55)
        ax.text(left + value / 2, 0, f"{_num(value, decimals)}{unit}", ha="center", va="center",
                color="white", fontsize=10, fontweight="bold")
        ax.text(left + value / 2, -0.45, label, ha="center", va="top", color=INK, fontsize=9)
        left += value
    ax.set_xlim(0, left)
    ax.set_ylim(-0.9, 0.45)
    ax.axis("off")
    fig.subplots_adjust(left=0.03, right=0.97, top=0.92, bottom=0.22)
    return _finish(fig, path, caption)


def comparison_bars(values: list[tuple[str, float]], path: Path, unit: str = "%", caption: str = "",
                    decimals: int = 1) -> Path:
    """«Como se compara?» — barras horizontais com base em zero, para universos comparáveis."""
    labels = [a for a, _ in values]
    nums = [b for _, b in values]
    fig, ax = plt.subplots(figsize=(8, max(2.2, 0.6 * len(values) + 1.1)), dpi=150)
    colours = [SERIES[1] if v < 0 else SERIES[0] for v in nums]
    ax.barh(range(len(nums)), nums, color=colours, height=0.6)
    ax.set_yticks(range(len(nums)), labels, fontsize=9, color=INK)
    ax.invert_yaxis()
    ax.axvline(0, color=INK, linewidth=1)                       # base zero, sempre visível
    for i, v in enumerate(nums):
        pad = (max(map(abs, nums)) or 1) * 0.02
        ax.text(v + (pad if v >= 0 else -pad), i, f"{_num(v, decimals)}{unit}",
                va="center", ha="left" if v >= 0 else "right", fontsize=9, color=INK)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.grid(axis="x", color=GRID, linewidth=1)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.margins(x=0.18)
    fig.subplots_adjust(left=0.28, right=0.97, top=0.94, bottom=0.2)
    return _finish(fig, path, caption)


def indicator_card(values: list[tuple[str, float]], path: Path, unit: str = "%", caption: str = "",
                   decimals: int = 1, note: str = "") -> Path:
    """Poucos valores confirmados: cartão de indicadores. Nunca uma série inventada a partir deles."""
    fig, ax = plt.subplots(figsize=(8, 2.8), dpi=150)
    ax.axis("off")
    n = max(1, len(values))
    for i, (label, value) in enumerate(values):
        x = (i + 0.5) / n
        ax.text(x, 0.62, f"{_num(value, decimals)}{unit}", ha="center", va="center",
                fontsize=26, color=SERIES[0], fontweight="bold", transform=ax.transAxes)
        ax.text(x, 0.3, label, ha="center", va="top", fontsize=10, color=INK, transform=ax.transAxes, wrap=True)
    if note:
        ax.text(0.5, 0.06, note, ha="center", va="bottom", fontsize=8, color=MUTED, transform=ax.transAxes)
    fig.subplots_adjust(left=0.03, right=0.97, top=0.95, bottom=0.18)
    return _finish(fig, path, caption)


def table_figure(rows: list[list[str]], path: Path, header: list[str] | None = None, caption: str = "") -> Path:
    """Quadro antes/depois ou cronologia: o que mudou numa regra não é um gráfico."""
    body = ([header] if header else []) + rows
    cols = max(len(r) for r in body)
    fig, ax = plt.subplots(figsize=(8, max(2.0, 0.52 * len(body) + 1.0)), dpi=150)
    ax.axis("off")
    top, step = 0.92, 0.9 / max(1, len(body))
    for r, row in enumerate(body):
        y = top - r * step
        bold = bool(header) and r == 0
        if bold:
            ax.axhline(y - step * 0.42, color=GRID, linewidth=1, xmin=0.01, xmax=0.99)
        for c in range(cols):
            text = row[c] if c < len(row) else ""
            ax.text(0.02 + c * (0.96 / cols), y, text, ha="left", va="center", fontsize=10,
                    color=INK if bold or c == 0 else MUTED,
                    fontweight="bold" if bold else "normal", transform=ax.transAxes, wrap=True)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.97, bottom=0.16)
    return _finish(fig, path, caption)
