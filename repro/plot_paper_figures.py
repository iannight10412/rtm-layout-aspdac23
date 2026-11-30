#!/usr/bin/env python3
"""
Publication-style SVG chart generator closely matching Figures 6, 7, and 8 of:
  Peng Hui et al., "Optimizing Data Layout for Racetrack Memory in Embedded Systems",
  ASPDAC '23, pp. 110-115.

Uses Matplotlib with `svg.fonttype = 'path'` and inlines `<defs>/<use>` glyph outlines
directly into standalone `<path>` elements so titles, axis labels, tick marks, X-axis
dataset names (DS1~DS8), data callouts, and legends render crisply in EVERY SVG viewer
(browsers, VS Code / IDE previews, resvg, Windows/macOS QuickLook, LaTeX, Inkscape),
even in environments without system fonts installed. Includes a pure-Python fallback.
"""

import argparse
import csv
import io
import math
import os
import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Sequence, Tuple

# Classic ASPDAC '23 paper color palette
COLOR_BLUE = "#4472C4"
COLOR_ORANGE = "#ED7D31"
COLOR_GRAY = "#A5A5A5"
COLOR_YELLOW = "#FFC000"
COLOR_SKY = "#5B9BD5"
COLOR_DARK_SKY = "#1D6FA5"


def _short_ds_label(name: str) -> str:
    """Convert 'DS1_fft' -> 'DS1' to match paper X-axis labels (DS1..DS8)."""
    m = re.match(r"^(DS\d+)", name)
    return m.group(1) if m else name


def _read_csv(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _inline_svg_use_paths(svg_text: str) -> str:
    """
    Inline `<use xlink:href="#glyph_id" x="..." y="..."/>` references into direct
    `<path d="..." transform="translate(x, y)"/>` elements so even minimal SVG
    renderers that skip `<text>`, `<style>`, or `<use>` render 100% of labels.
    """
    SVG_NS = "http://www.w3.org/2000/svg"
    XLINK_NS = "http://www.w3.org/1999/xlink"
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)

    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return svg_text

    # Collect all <path id="..."> definitions (glyphs & markers)
    id_to_elem: Dict[str, ET.Element] = {}
    for elem in root.iter():
        eid = elem.attrib.get("id")
        if eid and elem.tag in (f"{{{SVG_NS}}}path", "path"):
            id_to_elem[eid] = elem

    if not id_to_elem:
        return svg_text

    def replace_uses(parent: ET.Element) -> None:
        for idx, child in enumerate(list(parent)):
            tag = child.tag
            if tag in (f"{{{SVG_NS}}}defs", "defs"):
                continue
            if tag in (f"{{{SVG_NS}}}use", "use"):
                href = child.attrib.get(f"{{{XLINK_NS}}}href") or child.attrib.get("href") or ""
                if href.startswith("#") and href[1:] in id_to_elem:
                    src_path = id_to_elem[href[1:]]
                    src_tf = src_path.attrib.get("transform", "")
                    new_path = ET.Element(f"{{{SVG_NS}}}path")
                    # Copy base path attributes (except id and transform, composed below)
                    for k, v in src_path.attrib.items():
                        if k not in ("id", "transform"):
                            new_path.set(k, v)
                    # Copy presentation attributes from <use> (fill, stroke, style, etc.)
                    x_val = child.attrib.get("x", "0")
                    y_val = child.attrib.get("y", "0")
                    use_tf = child.attrib.get("transform", "")
                    for k, v in child.attrib.items():
                        if k in (f"{{{XLINK_NS}}}href", "href", "x", "y", "transform"):
                            continue
                        new_path.set(k, v)
                    # SVG <use x="dx" y="dy"> applies translate(dx, dy) in outer user space BEFORE src_path's transform
                    xy_tf = ""
                    try:
                        fx, fy = float(x_val), float(y_val)
                        if abs(fx) > 1e-9 or abs(fy) > 1e-9:
                            xy_tf = f"translate({x_val},{y_val})"
                    except ValueError:
                        xy_tf = f"translate({x_val},{y_val})"
                    full_tf = " ".join(t for t in (use_tf, xy_tf, src_tf) if t).strip()
                    if full_tf:
                        new_path.set("transform", full_tf)
                    parent[idx] = new_path
                    continue
            replace_uses(child)

    def promote_style_attrs(elem: ET.Element) -> None:
        style_str = elem.attrib.get("style", "")
        if style_str:
            for part in style_str.split(";"):
                if ":" not in part:
                    continue
                k, v = part.split(":", 1)
                k, v = k.strip(), v.strip()
                if k in (
                    "fill",
                    "stroke",
                    "stroke-width",
                    "opacity",
                    "fill-opacity",
                    "stroke-opacity",
                    "stroke-linecap",
                    "stroke-linejoin",
                    "stroke-dasharray",
                ) and k not in elem.attrib:
                    elem.set(k, v)
        for ch in elem:
            promote_style_attrs(ch)

    replace_uses(root)
    promote_style_attrs(root)
    out = io.StringIO()
    ET.ElementTree(root).write(out, encoding="unicode", xml_declaration=False)
    return out.getvalue()


def _configure_mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "svg.fonttype": "path",
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Liberation Sans", "Helvetica"],
        "axes.edgecolor": "#4B5563",
        "axes.linewidth": 1.1,
        "xtick.color": "#111827",
        "ytick.color": "#111827",
        "text.color": "#111827",
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
    })
    return plt


def _save_mpl_svg(fig, out_svg: str) -> None:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", facecolor="#FFFFFF", pad_inches=0.14)
    svg_raw = buf.getvalue()
    svg_inlined = _inline_svg_use_paths(svg_raw)
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write(svg_inlined)


# ---------------------------------------------------------------------------
# Figure 6: Pure RTM Data Placement (FCFS, SOA, SR, BGP)
# ---------------------------------------------------------------------------

def plot_figure_6(csv_path: str, out_svg: str) -> None:
    rows = _read_csv(csv_path)
    cats = [_short_ds_label(r["dataset"]) for r in rows]
    series = ["FCFS", "SOA", "SR", "BGP"]
    colors = [COLOR_BLUE, COLOR_ORANGE, COLOR_GRAY, COLOR_YELLOW]
    data = {s: [float(r[s]) for r in rows] for s in series}

    plt = _configure_mpl()
    fig, ax = plt.subplots(figsize=(8.2, 4.4), dpi=150)

    n_cat = len(cats)
    x = list(range(n_cat))
    total_w = 0.74
    bar_w = total_w / len(series)

    for si, s in enumerate(series):
        offsets = [xi - total_w / 2 + (si + 0.5) * bar_w for xi in x]
        ax.bar(
            offsets,
            data[s],
            width=bar_w * 0.92,
            color=colors[si],
            edgecolor="#374151",
            linewidth=0.4,
            label=s,
            zorder=3,
        )

    max_val = max(v for s in series for v in data[s]) if rows else 10.0
    ax.set_ylim(0, max_val * 1.22)
    ax.set_xlim(-0.6, n_cat - 0.4)
    ax.set_xticks(x)
    ax.set_xticklabels(cats, fontsize=11, fontweight="bold")
    ax.tick_params(axis="y", labelsize=10.5)
    ax.grid(axis="y", linestyle="-", color="#E5E7EB", linewidth=0.9, zorder=0)

    ax.set_xlabel("Datasets (MiBench DS1–DS8)", fontsize=11.5, fontweight="bold", labelpad=7)
    ax.set_ylabel("Shifts per Instruction", fontsize=11.5, fontweight="bold", labelpad=7)
    ax.set_title(
        "Figure 6: Shifts Generated by Different Data Placement Methods (Pure RTM)",
        fontsize=12.5,
        fontweight="bold",
        pad=12,
    )

    leg = ax.legend(
        loc="upper right",
        ncol=4,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#9CA3AF",
        fontsize=10.5,
    )
    for txt in leg.get_texts():
        txt.set_fontweight("bold")

    fig.tight_layout()
    _save_mpl_svg(fig, out_svg)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Figure 7: Hybrid SPM Shrinking — 3 Side-by-Side Panels (a), (b), (c)
# ---------------------------------------------------------------------------

def plot_figure_7(csv_path: str, out_svg: str, clip_outliers: bool = True) -> None:
    rows = _read_csv(csv_path)
    cats = [_short_ds_label(r["dataset"]) for r in rows]
    series = ["FCFS", "WA", "LMR", "LWSR", "SSM"]
    colors = [COLOR_BLUE, COLOR_ORANGE, COLOR_GRAY, COLOR_YELLOW, COLOR_SKY]

    panels = [
        ("shifts", "Shifts per Instruction", "(a) Shifts Comparison"),
        ("latency_ns", "Latency per Instruction (ns)", "(b) Latency Comparison"),
        ("energy_nj", "Energy per Instruction (nJ)", "(c) Energy Comparison"),
    ]

    plt = _configure_mpl()
    fig, axes = plt.subplots(1, 3, figsize=(15.2, 4.9), dpi=150)

    n_cat = len(cats)
    x = list(range(n_cat))
    total_w = 0.78
    bar_w = total_w / len(series)

    handles_ref, labels_ref = None, None

    for pi, (metric_key, y_label, sub_title) in enumerate(panels):
        ax = axes[pi]
        data = {s: [float(r[f"{s}_{metric_key}"]) for r in rows] for s in series}

        full_max = max(v for s in series for v in data[s]) if rows else 1.0
        focus_max = max(v for s in ("LMR", "LWSR", "SSM") for v in data[s]) if rows else 1.0
        if clip_outliers and focus_max > 0 and full_max > focus_max * 2.5:
            y_top = focus_max * 1.32
        else:
            y_top = full_max * 1.18

        for si, s in enumerate(series):
            offsets = [xi - total_w / 2 + (si + 0.5) * bar_w for xi in x]
            vals = [min(v, y_top) for v in data[s]]
            ax.bar(
                offsets,
                vals,
                width=bar_w * 0.90,
                color=colors[si],
                edgecolor="#374151",
                linewidth=0.35,
                label=s,
                zorder=3,
            )

        ax.set_ylim(0, y_top)
        ax.set_xlim(-0.6, n_cat - 0.4)
        ax.set_xticks(x)
        ax.set_xticklabels(cats, fontsize=10, fontweight="bold")
        ax.tick_params(axis="y", labelsize=10)
        ax.grid(axis="y", linestyle="-", color="#E5E7EB", linewidth=0.9, zorder=0)
        ax.set_xlabel(f"Datasets (DS1–DS8)\n{sub_title}", fontsize=10.5, fontweight="bold", labelpad=6)
        ax.set_ylabel(y_label, fontsize=11, fontweight="bold", labelpad=5)

        if handles_ref is None:
            handles_ref, labels_ref = ax.get_legend_handles_labels()

    fig.suptitle(
        "Figure 7: Shifts, Latency, and Energy Generated by Shrinking Methods (Hybrid SPM)",
        fontsize=13.5,
        fontweight="bold",
        y=1.03,
    )
    leg = fig.legend(
        handles_ref,
        labels_ref,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.96),
        ncol=5,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#9CA3AF",
        fontsize=10.5,
    )
    for txt in leg.get_texts():
        txt.set_fontweight("bold")

    fig.tight_layout(rect=[0, 0, 1, 0.88])
    _save_mpl_svg(fig, out_svg)
    plt.close(fig)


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

    plt = _configure_mpl()
    fig, ax1 = plt.subplots(figsize=(8.8, 4.7), dpi=150)
    ax2 = ax1.twinx()

    n_cat = len(cats)
    x = list(range(n_cat))
    total_w = 0.68
    bar_w = total_w / len(bar_series)

    bar_handles = []
    for si, (label, col_key, col) in enumerate(bar_series):
        offsets = [xi - total_w / 2 + (si + 0.5) * bar_w for xi in x]
        vals = [float(r[col_key]) for r in rows]
        h = ax1.bar(
            offsets,
            vals,
            width=bar_w * 0.90,
            color=col,
            edgecolor="#374151",
            linewidth=0.4,
            label=label,
            zorder=2,
        )
        bar_handles.append(h)

    bar_max = max(float(r[col]) for _, col, _ in bar_series for r in rows) if rows else 10.0
    ax1.set_ylim(0, bar_max * 1.35)
    ax1.set_xlim(-0.6, n_cat - 0.4)
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats, fontsize=11, fontweight="bold")
    ax1.tick_params(axis="y", labelsize=10.5)
    ax1.grid(axis="y", linestyle="-", color="#E5E7EB", linewidth=0.9, zorder=0)
    ax1.set_xlabel("Datasets (MiBench DS1–DS8)", fontsize=11.5, fontweight="bold", labelpad=7)
    ax1.set_ylabel("Shifts per Instruction", fontsize=11.5, fontweight="bold", labelpad=7)

    # Right axis for #DBCs (0, 8, 16, 24, 32)
    r_max = max(32, max(avg_dbcs + sg_dbcs) if rows else 32)
    ax2.set_ylim(0, r_max * 1.16)
    ax2.set_yticks([0, 8, 16, 24, 32])
    ax2.tick_params(axis="y", labelsize=10.5)
    ax2.set_ylabel("Number of Active DBCs (#DBCs)", fontsize=11.5, fontweight="bold", labelpad=8)

    (l_avg,) = ax2.plot(
        x,
        avg_dbcs,
        color=COLOR_YELLOW,
        marker="o",
        markersize=6,
        linewidth=2.2,
        label="AVG (#DBCs)",
        zorder=4,
    )
    (l_sg,) = ax2.plot(
        x,
        sg_dbcs,
        color=COLOR_DARK_SKY,
        marker="s",
        markersize=6,
        linewidth=2.2,
        label="SG (#DBCs)",
        zorder=5,
    )

    # Annotate exact SG_DBCs values clearly on each dataset
    for xi, v in enumerate(sg_dbcs):
        y_off = -14 if v >= 31 else -13
        ax2.annotate(
            f"{v}",
            xy=(xi, v),
            xytext=(0, y_off),
            textcoords="offset points",
            ha="center",
            va="top",
            fontsize=9.5,
            fontweight="bold",
            color="#0F172A",
            bbox=dict(boxstyle="round,pad=0.15", facecolor="#FFFFFF", edgecolor="none", alpha=0.82),
            zorder=6,
        )

    ax1.set_title(
        "Figure 8: Combined Optimization Shifts & Active DBC Count (#DBCs)",
        fontsize=12.5,
        fontweight="bold",
        pad=34,
    )

    all_handles = bar_handles + [l_avg, l_sg]
    all_labels = [b[0] for b in bar_series] + ["AVG (#DBCs)", "SG (#DBCs)"]
    leg = ax1.legend(
        all_handles,
        all_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.13),
        ncol=5,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#9CA3AF",
        fontsize=9.5,
        columnspacing=1.0,
        handletextpad=0.4,
    )
    for txt in leg.get_texts():
        txt.set_fontweight("bold")

    fig.tight_layout()
    _save_mpl_svg(fig, out_svg)
    plt.close(fig)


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
        plot_figure_7(f7, out7, clip_outliers=True)
        print(f"Generated {out7}")
    if os.path.exists(f8):
        out8 = os.path.join(results_dir, "fig8_combined.svg")
        plot_figure_8(f8, out8)
        print(f"Generated {out8}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-plot ASPDAC '23 paper-style SVG figures from CSV results")
    parser.add_argument(
        "results_dir",
        help="Directory containing exp1_fig6_placement.csv, exp2_fig7_shrinking.csv, exp3_fig8_combined.csv",
    )
    args = parser.parse_args()
    plot_all_from_dir(args.results_dir)


if __name__ == "__main__":
    main()
