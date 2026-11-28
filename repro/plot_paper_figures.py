#!/usr/bin/env python3
"""
Publication-style SVG chart generator closely matching Figures 6, 7, and 8 of:
  Peng Hui et al., "Optimizing Data Layout for Racetrack Memory in Embedded Systems",
  ASPDAC '23, pp. 110-115.

Matches the paper's visual design:
  - Times New Roman serif typography, bold axis titles and tick labels
  - Classic Excel/Office color palette (#4472C4, #ED7D31, #A5A5A5, #FFC000, #5B9BD5)
  - Full rectangular plot borders with horizontal gridlines
  - Figure 6: 2x2 boxed legend inside top-left of plot area
  - Figure 7: 3-panel side-by-side (a) shifts, (b) latency(ns), (c) energy(nJ) with shared top boxed legend
  - Figure 8: Dual-axis grouped bars + line overlays with top boxed legend and #DBCs right axis (0, 8, 16, 24, 32)

Pure Python 3 standard library only (zero external dependencies).
"""

import argparse
import csv
import math
import os
import re
from typing import Dict, List, Optional, Sequence, Tuple


FONT_FAMILY = '"Times New Roman", Times, Georgia, serif'

# Exact paper Excel/Office palette
COLOR_BLUE = "#4472C4"
COLOR_ORANGE = "#ED7D31"
COLOR_GRAY = "#A5A5A5"
COLOR_YELLOW = "#FFC000"
COLOR_SKY = "#5B9BD5"


def _short_ds_label(name: str) -> str:
    """Convert 'DS1_fft' -> 'DS1' to match paper X-axis labels (DS1..DS8)."""
    m = re.match(r"^(DS\d+)", name)
    return m.group(1) if m else name


def _nice_ceiling(val: float, n_ticks: int = 5) -> Tuple[float, float]:
    """Compute a clean ceiling and step size for Y-axis ticks."""
    if val <= 0:
        return float(n_ticks), 1.0
    raw_step = val / n_ticks
    mag = 10 ** math.floor(math.log10(raw_step))
    norm = raw_step / mag
    if norm <= 1.0:
        step = 1.0 * mag
    elif norm <= 1.5:
        step = 1.5 * mag
    elif norm <= 2.0:
        step = 2.0 * mag
    elif norm <= 2.5:
        step = 2.5 * mag
    elif norm <= 5.0:
        step = 5.0 * mag
    else:
        step = 10.0 * mag
    ceil_val = math.ceil(val / step) * step
    if ceil_val < val * 1.02:
        ceil_val += step
    return ceil_val, step


def _fmt_tick(v: float) -> str:
    if abs(v - round(v)) < 1e-6:
        return str(int(round(v)))
    if abs(v * 10 - round(v * 10)) < 1e-6:
        return f"{v:.1f}"
    return f"{v:.2f}"


def _read_csv(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------------------
# Figure 6: Pure RTM Data Placement (FCFS, SOA, SR, BGP)
# ---------------------------------------------------------------------------

def plot_figure_6(csv_path: str, out_svg: str) -> None:
    rows = _read_csv(csv_path)
    cats = [_short_ds_label(r["dataset"]) for r in rows]
    series = ["FCFS", "SOA", "SR", "BGP"]
    colors = [COLOR_BLUE, COLOR_ORANGE, COLOR_GRAY, COLOR_YELLOW]
    data = {s: [float(r[s]) for r in rows] for s in series}

    max_val = max(v for s in series for v in data[s])
    y_max, y_step = _nice_ceiling(max_val, n_ticks=5)
    # Match paper's clean 0..50 ticks if max is around 40-52
    if 40.0 <= max_val <= 52.0:
        y_max, y_step = 50.0, 10.0
        if max_val > 50.0:
            y_max, y_step = 60.0, 10.0

    W, H = 560, 285
    ml, mr, mt, mb = 68, 16, 16, 40
    pw, ph = W - ml - mr, H - mt - mb

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<style>text {{ font-family: {FONT_FAMILY}; }}</style>',
        f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>',
    ]

    # Gridlines & Y ticks
    n_steps = int(round(y_max / y_step))
    for i in range(n_steps + 1):
        val = i * y_step
        y = mt + ph - (val / y_max) * ph
        lines.append(f'<line x1="{ml}" y1="{y:.2f}" x2="{ml+pw}" y2="{y:.2f}" stroke="#D9D9D9" stroke-width="1"/>')
        lines.append(f'<text x="{ml-8}" y="{y+5:.2f}" text-anchor="end" font-size="14" font-weight="bold" fill="#1F1F1F">{_fmt_tick(val)}</text>')

    # Y-axis title
    cy = mt + ph / 2
    lines.append(
        f'<text x="20" y="{cy:.1f}" transform="rotate(-90 20 {cy:.1f})" '
        f'text-anchor="middle" font-size="16" font-weight="bold" fill="#000000">shifts per instruction</text>'
    )

    # Bars
    n_cat = len(cats)
    group_w = pw / max(1, n_cat)
    pad = group_w * 0.14
    bar_w = (group_w - 2 * pad) / len(series)

    for ci, cat in enumerate(cats):
        gx = ml + ci * group_w + pad
        for si, s in enumerate(series):
            val = min(data[s][ci], y_max)
            bh = (val / y_max) * ph
            bx = gx + si * bar_w
            by = mt + ph - bh
            lines.append(f'<rect x="{bx:.2f}" y="{by:.2f}" width="{max(1.0, bar_w - 1.2):.2f}" height="{bh:.2f}" fill="{colors[si]}"/>')
        cx = ml + (ci + 0.5) * group_w
        lines.append(f'<text x="{cx:.2f}" y="{mt+ph+22}" text-anchor="middle" font-size="14" font-weight="bold" fill="#000000">{cat}</text>')

    # Plot frame border
    lines.append(f'<rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" fill="none" stroke="#8C8C8C" stroke-width="1.2"/>')

    # Paper-style 2x2 boxed legend inside top-left of plot area
    lx, ly, lw, lh = ml + 10, mt + 6, 170, 52
    lines.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" fill="#FFFFFF" stroke="#8C8C8C" stroke-width="1"/>')
    legend_coords = [
        (0, lx + 12, ly + 19),
        (1, lx + 96, ly + 19),
        (2, lx + 12, ly + 42),
        (3, lx + 96, ly + 42),
    ]
    for idx, x0, y0 in legend_coords:
        lines.append(f'<rect x="{x0}" y="{y0-10}" width="11" height="11" fill="{colors[idx]}"/>')
        lines.append(f'<text x="{x0+16}" y="{y0}" font-size="14" font-weight="bold" fill="#000000">{series[idx]}</text>')

    lines.append("</svg>")
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------------
# Figure 7: Hybrid SPM Shrinking — 3 Side-by-Side Panels (a), (b), (c)
# ---------------------------------------------------------------------------

def plot_figure_7(csv_path: str, out_svg: str, clip_outliers: bool = True) -> None:
    rows = _read_csv(csv_path)
    cats = [_short_ds_label(r["dataset"]) for r in rows]
    series = ["FCFS", "WA", "LMR", "LWSR", "SSM"]
    colors = [COLOR_BLUE, COLOR_ORANGE, COLOR_GRAY, COLOR_YELLOW, COLOR_SKY]

    panels = [
        ("shifts", ["shifts per", "instruction"], "(a)"),
        ("latency_ns", ["latency per", "instruction(ns)"], "(b)"),
        ("energy_nj", ["energy per", "instruction(nJ)"], "(c)"),
    ]

    W, H = 1290, 320
    top_legend_h = 42
    panel_w = 420
    panel_gap = 10
    ml, mr, mt, mb = 78, 12, top_legend_h + 10, 52
    pw = panel_w - ml - mr
    ph = H - mt - mb

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<style>text {{ font-family: {FONT_FAMILY}; }}</style>',
        f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>',
    ]

    # Shared top centered boxed legend (matching Page 6 Figure 7)
    leg_w, leg_h = 560, 28
    leg_x = (W - leg_w) / 2
    leg_y = 8
    lines.append(f'<rect x="{leg_x:.1f}" y="{leg_y}" width="{leg_w}" height="{leg_h}" fill="#FFFFFF" stroke="#BFBFBF" stroke-width="1"/>')
    item_step = leg_w / len(series)
    for si, s in enumerate(series):
        ix = leg_x + 28 + si * item_step
        iy = leg_y + 19
        lines.append(f'<rect x="{ix:.1f}" y="{iy-10}" width="10" height="10" fill="{colors[si]}"/>')
        lines.append(f'<text x="{ix+15:.1f}" y="{iy}" font-size="14" font-weight="bold" fill="#000000">{s}</text>')

    for pi, (metric_key, y_title_lines, sub_label) in enumerate(panels):
        ox = 10 + pi * (panel_w + panel_gap)
        data = {s: [float(r[f"{s}_{metric_key}"]) for r in rows] for s in series}

        # Smart paper-style Y-axis scaling:
        # In Figure 7 of the paper, FCFS (and sometimes WA) bars are intentionally clipped
        # at the top frame so LMR, LWSR, and SSM differences remain clearly visible.
        full_max = max(v for s in series for v in data[s])
        focus_max = max(v for s in ("LMR", "LWSR", "SSM") for v in data[s])
        if clip_outliers and focus_max > 0 and full_max > focus_max * 2.4:
            target_max = focus_max * 1.25
        else:
            target_max = full_max

        y_max, y_step = _nice_ceiling(target_max, n_ticks=5)
        n_steps = int(round(y_max / y_step))

        # Horizontal gridlines & Y ticks
        for ti in range(n_steps + 1):
            val = ti * y_step
            y = mt + ph - (val / y_max) * ph
            lines.append(f'<line x1="{ox+ml}" y1="{y:.2f}" x2="{ox+ml+pw}" y2="{y:.2f}" stroke="#D9D9D9" stroke-width="1"/>')
            lines.append(f'<text x="{ox+ml-7}" y="{y+5:.2f}" text-anchor="end" font-size="13" font-weight="bold" fill="#1F1F1F">{_fmt_tick(val)}</text>')

        # 2-line rotated Y-axis label matching paper style
        cy = mt + ph / 2
        lines.append(
            f'<text x="{ox+18}" y="{cy:.1f}" transform="rotate(-90 {ox+18} {cy:.1f})" '
            f'text-anchor="middle" font-size="15" font-weight="bold" fill="#000000">{y_title_lines[0]}</text>'
        )
        lines.append(
            f'<text x="{ox+35}" y="{cy:.1f}" transform="rotate(-90 {ox+35} {cy:.1f})" '
            f'text-anchor="middle" font-size="15" font-weight="bold" fill="#000000">{y_title_lines[1]}</text>'
        )

        # Bars
        n_cat = len(cats)
        group_w = pw / max(1, n_cat)
        pad = group_w * 0.12
        bar_w = (group_w - 2 * pad) / len(series)

        for ci, cat in enumerate(cats):
            gx = ox + ml + ci * group_w + pad
            for si, s in enumerate(series):
                raw_v = data[s][ci]
                val = min(raw_v, y_max)
                bh = (val / y_max) * ph
                bx = gx + si * bar_w
                by = mt + ph - bh
                lines.append(f'<rect x="{bx:.2f}" y="{by:.2f}" width="{max(1.0, bar_w - 0.8):.2f}" height="{bh:.2f}" fill="{colors[si]}"/>')
            cx = ox + ml + (ci + 0.5) * group_w
            lines.append(f'<text x="{cx:.2f}" y="{mt+ph+19}" text-anchor="middle" font-size="13" font-weight="bold" fill="#000000">{cat}</text>')

        # Panel border
        lines.append(f'<rect x="{ox+ml}" y="{mt}" width="{pw}" height="{ph}" fill="none" stroke="#8C8C8C" stroke-width="1.2"/>')

        # Sub-caption (a), (b), (c)
        lines.append(f'<text x="{ox+ml+pw/2:.1f}" y="{H-8}" text-anchor="middle" font-size="16" fill="#000000">{sub_label}</text>')

    lines.append("</svg>")
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---------------------------------------------------------------------------
# Figure 8: Combined Methods (AVG+BGP, SG+BGP, SG+BGP+SSM) + #DBCs Lines
# ---------------------------------------------------------------------------

def plot_figure_8(csv_path: str, out_svg: str) -> None:
    rows = _read_csv(csv_path)
    cats = [_short_ds_label(r["dataset"]) for r in rows]

    bar_series = [
        ("AVG+BGP", "AVG+BGP_shifts", COLOR_BLUE),
        ("SG+BGP", "SG+BGP_shifts", COLOR_ORANGE),
        ("SG+BGP+SSM", "SG+BGP+SSM_shifts", COLOR_GRAY),
    ]
    avg_dbcs = [int(float(r["AVG_DBCs"])) for r in rows]
    sg_dbcs = [int(float(r["SG_DBCs"])) for r in rows]

    bar_max = max(float(r[col]) for _, col, _ in bar_series for r in rows)
    y_max, y_step = _nice_ceiling(bar_max, n_ticks=6)
    if 8.0 <= bar_max <= 12.0:
        y_max, y_step = 12.0, 2.0

    # Right axis fixed at 0, 8, 16, 24, 32 (exact match with paper Figure 8)
    r_max = max(32, max(avg_dbcs + sg_dbcs))
    r_step = 8 if r_max == 32 else max(1, int(math.ceil(r_max / 4)))

    W, H = 600, 295
    ml, mr, mt, mb = 64, 62, 50, 40
    pw, ph = W - ml - mr, H - mt - mb

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        f'<style>text {{ font-family: {FONT_FAMILY}; }}</style>',
        f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>',
    ]

    # Top centered boxed legend (matching Page 6 Figure 8)
    leg_w, leg_h = 528, 28
    leg_x = (W - leg_w) / 2
    leg_y = 10
    lines.append(f'<rect x="{leg_x:.1f}" y="{leg_y}" width="{leg_w}" height="{leg_h}" fill="#FFFFFF" stroke="#8C8C8C" stroke-width="1"/>')

    lx = leg_x + 12
    ly = leg_y + 19
    for label, _, col in bar_series:
        lines.append(f'<rect x="{lx:.1f}" y="{ly-10}" width="18" height="9" fill="{col}"/>')
        lines.append(f'<text x="{lx+22:.1f}" y="{ly}" font-size="13" font-weight="bold" fill="#000000">{label}</text>')
        lx += 22 + len(label) * 8.5 + 14

    # Line legends (AVG and SG)
    for label, col in [("AVG", COLOR_YELLOW), ("SG", COLOR_SKY)]:
        lines.append(f'<line x1="{lx:.1f}" y1="{ly-5}" x2="{lx+20:.1f}" y2="{ly-5}" stroke="{col}" stroke-width="2.2"/>')
        lines.append(f'<circle cx="{lx+10:.1f}" cy="{ly-5}" r="3.5" fill="{col}"/>')
        lines.append(f'<text x="{lx+24:.1f}" y="{ly}" font-size="13" font-weight="bold" fill="#000000">{label}</text>')
        lx += 24 + len(label) * 9 + 14

    # Left Y gridlines & ticks
    n_steps = int(round(y_max / y_step))
    for i in range(n_steps + 1):
        val = i * y_step
        y = mt + ph - (val / y_max) * ph
        lines.append(f'<line x1="{ml}" y1="{y:.2f}" x2="{ml+pw}" y2="{y:.2f}" stroke="#D9D9D9" stroke-width="1"/>')
        lines.append(f'<text x="{ml-8}" y="{y+5:.2f}" text-anchor="end" font-size="14" font-weight="bold" fill="#1F1F1F">{_fmt_tick(val)}</text>')

    # Right Y ticks (0, 8, 16, 24, 32)
    for rv in range(0, r_max + 1, r_step):
        y = mt + ph - (rv / r_max) * ph
        lines.append(f'<text x="{ml+pw+8}" y="{y+5:.2f}" text-anchor="start" font-size="14" font-weight="bold" fill="#1F1F1F">{rv}</text>')

    # Left & Right Y-axis titles
    cy = mt + ph / 2
    lines.append(
        f'<text x="19" y="{cy:.1f}" transform="rotate(-90 19 {cy:.1f})" '
        f'text-anchor="middle" font-size="15" font-weight="bold" fill="#000000">shifts per instruction</text>'
    )
    lines.append(
        f'<text x="{W-15}" y="{cy:.1f}" transform="rotate(-90 {W-15} {cy:.1f})" '
        f'text-anchor="middle" font-size="15" font-weight="bold" fill="#000000">#DBCs</text>'
    )

    # Bars
    n_cat = len(cats)
    group_w = pw / max(1, n_cat)
    pad = group_w * 0.16
    bar_w = (group_w - 2 * pad) / len(bar_series)

    for ci, cat in enumerate(cats):
        gx = ml + ci * group_w + pad
        for si, (_, col_key, col) in enumerate(bar_series):
            val = min(float(rows[ci][col_key]), y_max)
            bh = (val / y_max) * ph
            bx = gx + si * bar_w
            by = mt + ph - bh
            lines.append(f'<rect x="{bx:.2f}" y="{by:.2f}" width="{max(1.0, bar_w - 1.2):.2f}" height="{bh:.2f}" fill="{col}"/>')
        cx = ml + (ci + 0.5) * group_w
        lines.append(f'<text x="{cx:.2f}" y="{mt+ph+22}" text-anchor="middle" font-size="14" font-weight="bold" fill="#000000">{cat}</text>')

    # Plot border
    lines.append(f'<rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" fill="none" stroke="#8C8C8C" stroke-width="1.2"/>')

    # Overlay lines: AVG (yellow) and SG (sky blue)
    avg_pts = [(ml + (ci + 0.5) * group_w, mt + ph - (v / r_max) * ph, v) for ci, v in enumerate(avg_dbcs)]
    sg_pts = [(ml + (ci + 0.5) * group_w, mt + ph - (v / r_max) * ph, v) for ci, v in enumerate(sg_dbcs)]

    lines.append(f'<polyline fill="none" stroke="{COLOR_YELLOW}" stroke-width="2.2" points="' + " ".join(f"{x:.2f},{y:.2f}" for x, y, _ in avg_pts) + '"/>')
    for x, y, _ in avg_pts:
        lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.8" fill="{COLOR_YELLOW}"/>')

    lines.append(f'<polyline fill="none" stroke="{COLOR_SKY}" stroke-width="2.2" points="' + " ".join(f"{x:.2f},{y:.2f}" for x, y, _ in sg_pts) + '"/>')
    for x, y, v in sg_pts:
        lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.8" fill="{COLOR_SKY}"/>')
        # Place numeric DBC label neatly to the right of marker (just like paper Figure 8)
        label_y = y + 4 if v < r_max else y + 15
        lines.append(f'<text x="{x+7:.2f}" y="{label_y:.2f}" text-anchor="start" font-size="12" font-weight="bold" fill="#000000">{v}</text>')

    lines.append("</svg>")
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def plot_all_from_dir(results_dir: str) -> None:
    f6 = os.path.join(results_dir, "exp1_fig6_placement.csv")
    f7 = os.path.join(results_dir, "exp2_fig7_shrinking.csv")
    f8 = os.path.join(results_dir, "exp3_fig8_combined.csv")

    if os.path.exists(f6):
        out6 = os.path.join(results_dir, "fig6_placement.svg")
        plot_figure_6(f6, out6)
        print(f"Generated {out6}")
    if os.path.exists(f7):
        out7 = os.path.join(results_dir, "fig7_shrinking.svg")
        plot_figure_7(f7, out7, clip_outliers=False)
        print(f"Generated {out7}")
    if os.path.exists(f8):
        out8 = os.path.join(results_dir, "fig8_combined.svg")
        plot_figure_8(f8, out8)
        print(f"Generated {out8}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-plot ASPDAC '23 paper-style SVG figures from CSV results")
    parser.add_argument("results_dir", help="Directory containing exp1_fig6_placement.csv, exp2_fig7_shrinking.csv, exp3_fig8_combined.csv")
    args = parser.parse_args()
    plot_all_from_dir(args.results_dir)


if __name__ == "__main__":
    main()
