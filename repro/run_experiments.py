#!/usr/bin/env python3
"""
Experiment runner reproducing Figures 6, 7, and 8 of:
  Peng Hui et al., "Optimizing Data Layout for Racetrack Memory in Embedded Systems",
  ASPDAC '23, pp. 110-115.

Supports two modes:
  1) --synthetic  : Built-in 8 synthetic workloads (DS1..DS8) scaled for fast local verification.
  2) --trace-dir  : Real Intel Pin memory traces collected from MiBench (DS1..DS8).

Outputs CSV tables and pure-Python SVG charts (no matplotlib required).
"""

import argparse
import csv
import glob
import os
import sys
import time
from typing import Any, Dict, List, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rtm_sim import (
    PLACEMENT_METHODS,
    SHRINK_METHODS,
    evaluate_system,
    generate_synthetic_benchmark,
    group_avg,
    group_sg,
    load_hw_params,
    load_pin_trace,
    place_bgp,
    place_fcfs,
    shrink_ssm,
)


SYNTHETIC_SPECS = [
    # (label, bench_name, num_vars_full, seq_len_full, num_phases, hot_ratio, write_prob, seed)
    ("DS1", "fft",          2000,   12000, 5, 0.08, 0.35, 101),
    ("DS2", "jpeg",         3200,   20000, 6, 0.09, 0.30, 102),
    ("DS3", "susan",        4400,   24000, 5, 0.07, 0.25, 103),
    ("DS4", "stringsearch", 5600,   30000, 7, 0.10, 0.32, 104),
    ("DS5", "qsort",        7200,   36000, 6, 0.08, 0.45, 105),
    ("DS6", "sha",          9600,   42000, 6, 0.09, 0.40, 106),
    ("DS7", "patricia",    14800,   50000, 5, 0.08, 0.35, 107),
    ("DS8", "dijkstra",    16384,   56000, 5, 0.08, 0.30, 108),
]


def save_csv(path: str, rows: List[Dict[str, Any]], fieldnames: Sequence[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def save_grouped_bar_svg(
    path: str,
    title: str,
    y_label: str,
    categories: Sequence[str],
    series_names: Sequence[str],
    series_values: Dict[str, Sequence[float]],
    colors: Sequence[str],
    line_series: Dict[str, Sequence[float]] = None,
    right_y_label: str = "",
) -> None:
    """Generate a clean publication-style grouped bar chart (with optional right-axis line) in pure SVG."""
    width, height = 860, 420
    margin_l, margin_r, margin_t, margin_b = 70, 70 if line_series else 30, 55, 70
    plot_w = width - margin_l - margin_r
    plot_h = height - margin_t - margin_b

    all_vals = [v for s in series_names for v in series_values[s]]
    max_y = max(all_vals) * 1.15 if all_vals and max(all_vals) > 0 else 1.0

    lines: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }</style>',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{width/2}" y="26" text-anchor="middle" font-size="16" font-weight="600" fill="#1f2937">{title}</text>',
    ]

    # Grid lines and left Y ticks
    n_ticks = 5
    for t in range(n_ticks + 1):
        val = max_y * t / n_ticks
        y = margin_t + plot_h - (plot_h * t / n_ticks)
        lines.append(f'<line x1="{margin_l}" y1="{y:.1f}" x2="{margin_l+plot_w}" y2="{y:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        lines.append(f'<text x="{margin_l-8}" y="{y+4:.1f}" text-anchor="end" font-size="11" fill="#4b5563">{val:.2f}</text>')

    lines.append(f'<text x="18" y="{margin_t + plot_h/2}" transform="rotate(-90 18 {margin_t + plot_h/2})" text-anchor="middle" font-size="12" fill="#374151">{y_label}</text>')

    # Bars
    n_cat = len(categories)
    n_ser = len(series_names)
    group_w = plot_w / max(1, n_cat)
    bar_pad = group_w * 0.16
    bar_w = (group_w - 2 * bar_pad) / max(1, n_ser)

    for ci, cat in enumerate(categories):
        gx = margin_l + ci * group_w + bar_pad
        for si, sname in enumerate(series_names):
            val = series_values[sname][ci]
            bh = (val / max_y) * plot_h
            bx = gx + si * bar_w
            by = margin_t + plot_h - bh
            col = colors[si % len(colors)]
            lines.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{max(1.0, bar_w-2):.1f}" height="{bh:.1f}" fill="{col}" rx="1"/>')
        cx = margin_l + (ci + 0.5) * group_w
        lines.append(f'<text x="{cx:.1f}" y="{margin_t+plot_h+18}" text-anchor="middle" font-size="11" fill="#374151">{cat}</text>')

    # Optional right-axis line overlay (e.g. #DBCs for Figure 8)
    if line_series:
        max_ry = max(v for vals in line_series.values() for v in vals) * 1.1
        max_ry = max(max_ry, 1.0)
        for t in range(5):
            rval = max_ry * t / 4
            y = margin_t + plot_h - (plot_h * t / 4)
            lines.append(f'<text x="{margin_l+plot_w+8}" y="{y+4:.1f}" text-anchor="start" font-size="11" fill="#4b5563">{rval:.0f}</text>')
        lines.append(f'<text x="{width-14}" y="{margin_t+plot_h/2}" transform="rotate(90 {width-14} {margin_t+plot_h/2})" text-anchor="middle" font-size="12" fill="#374151">{right_y_label}</text>')

        line_colors = ["#f59e0b", "#0ea5e9"]
        for li, (lname, lvals) in enumerate(line_series.items()):
            lcol = line_colors[li % len(line_colors)]
            pts = []
            for ci, v in enumerate(lvals):
                cx = margin_l + (ci + 0.5) * group_w
                cy = margin_t + plot_h - (v / max_ry) * plot_h
                pts.append((cx, cy, v))
            polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
            lines.append(f'<polyline fill="none" stroke="{lcol}" stroke-width="2.2" points="{polyline}"/>')
            for x, y, v in pts:
                lines.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{lcol}"/>')
                lines.append(f'<text x="{x:.1f}" y="{y-7:.1f}" text-anchor="middle" font-size="10" fill="{lcol}" font-weight="600">{int(v)}</text>')

    # Axes border
    lines.append(f'<line x1="{margin_l}" y1="{margin_t+plot_h}" x2="{margin_l+plot_w}" y2="{margin_t+plot_h}" stroke="#9ca3af" stroke-width="1.2"/>')
    lines.append(f'<line x1="{margin_l}" y1="{margin_t}" x2="{margin_l}" y2="{margin_t+plot_h}" stroke="#9ca3af" stroke-width="1.2"/>')

    # Legend
    legend_items = [(s, colors[i % len(colors)], "bar") for i, s in enumerate(series_names)]
    if line_series:
        line_colors = ["#f59e0b", "#0ea5e9"]
        for i, lname in enumerate(line_series.keys()):
            legend_items.append((lname, line_colors[i % len(line_colors)], "line"))

    lx = margin_l
    ly = height - 22
    for label, col, kind in legend_items:
        if kind == "bar":
            lines.append(f'<rect x="{lx}" y="{ly-9}" width="12" height="10" fill="{col}" rx="1"/>')
        else:
            lines.append(f'<line x1="{lx}" y1="{ly-4}" x2="{lx+12}" y2="{ly-4}" stroke="{col}" stroke-width="2.5"/>')
        lines.append(f'<text x="{lx+16}" y="{ly}" font-size="11" fill="#374151">{label}</text>')
        lx += 16 + len(label) * 7 + 18

    lines.append("</svg>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def run_all_experiments(
    workloads: List[Tuple[str, List[Tuple[int, str]]]],
    hw_params: Dict[str, Any],
    output_dir: str,
) -> None:
    os.makedirs(output_dir, exist_ok=True)
    arch = hw_params["architecture"]
    num_dbcs = int(arch["num_dbcs"])
    dbc_cap = int(arch["domains_per_tape"])
    sram_cap = int(arch["sram_capacity_vars"])

    exp1_rows: List[Dict[str, Any]] = []
    exp2_rows: List[Dict[str, Any]] = []
    exp3_rows: List[Dict[str, Any]] = []

    categories: List[str] = []

    print(f"Hardware config: {num_dbcs} DBCs x {dbc_cap} vars/DBC (cap={num_dbcs*dbc_cap}), SRAM={sram_cap} vars\n")

    for label, ops in workloads:
        t0 = time.time()
        categories.append(label)
        seq = [v for v, _ in ops]
        unique_vars = len(set(seq))
        print(f"Running {label} (vars={unique_vars}, accesses={len(ops)})...")

        # -------------------------------------------------------------------
        # Experiment 1 (Figure 6): Pure RTM Data Placement (AVG grouping + FCFS/SOA/SR/BGP)
        # -------------------------------------------------------------------
        row1: Dict[str, Any] = {"dataset": label, "vars": unique_vars, "accesses": len(ops)}
        avg_bgp_layout = None
        for pname in ("FCFS", "SOA", "SR", "BGP"):
            pfn = PLACEMENT_METHODS[pname]
            layouts = group_avg(seq, num_dbcs, dbc_cap, placement_fn=pfn)
            if pname == "BGP":
                avg_bgp_layout = layouts
            metrics = evaluate_system(ops, layouts, hw_params=hw_params)
            row1[pname] = round(metrics["shifts_per_inst"], 4)
        exp1_rows.append(row1)

        # -------------------------------------------------------------------
        # Experiment 2 (Figure 7): Hybrid SPM Shrinking (starting from AVG+FCFS baseline)
        # -------------------------------------------------------------------
        base_fcfs_layout = group_avg(seq, num_dbcs, dbc_cap, placement_fn=place_fcfs)
        row2: Dict[str, Any] = {"dataset": label}
        for sname in ("FCFS", "WA", "LMR", "LWSR", "SSM"):
            sfn = SHRINK_METHODS[sname]
            shrunk_lay, sram_vars = sfn(ops, base_fcfs_layout, sram_cap, hw_params)
            metrics = evaluate_system(ops, shrunk_lay, sram_vars=sram_vars, hw_params=hw_params)
            row2[f"{sname}_shifts"] = round(metrics["shifts_per_inst"], 4)
            row2[f"{sname}_latency_ns"] = round(metrics["latency_per_inst_ns"], 4)
            row2[f"{sname}_energy_nj"] = round(metrics["energy_per_inst_nj"], 4)
        exp2_rows.append(row2)

        # -------------------------------------------------------------------
        # Experiment 3 (Figure 8): AVG+BGP vs SG+BGP vs SG+BGP+SSM & #DBCs
        # -------------------------------------------------------------------
        m_avg_bgp = evaluate_system(ops, avg_bgp_layout, hw_params=hw_params)
        sg_bgp_layout = group_sg(seq, num_dbcs, dbc_cap, placement_fn=place_bgp)
        m_sg_bgp = evaluate_system(ops, sg_bgp_layout, hw_params=hw_params)
        sg_ssm_layout, sg_sram = shrink_ssm(ops, sg_bgp_layout, sram_cap, hw_params)
        m_sg_bgp_ssm = evaluate_system(ops, sg_ssm_layout, sram_vars=sg_sram, hw_params=hw_params)

        row3 = {
            "dataset": label,
            "AVG+BGP_shifts": round(m_avg_bgp["shifts_per_inst"], 4),
            "SG+BGP_shifts": round(m_sg_bgp["shifts_per_inst"], 4),
            "SG+BGP+SSM_shifts": round(m_sg_bgp_ssm["shifts_per_inst"], 4),
            "AVG_DBCs": m_avg_bgp["active_dbcs"],
            "SG_DBCs": m_sg_bgp["active_dbcs"],
        }
        exp3_rows.append(row3)
        print(f"  done in {time.time() - t0:.2f}s | Exp1 BGP={row1['BGP']} vs SR={row1['SR']} | Exp3 SG_DBCs={row3['SG_DBCs']}/{row3['AVG_DBCs']}")

    # Save CSVs
    save_csv(os.path.join(output_dir, "exp1_fig6_placement.csv"), exp1_rows, ["dataset", "vars", "accesses", "FCFS", "SOA", "SR", "BGP"])
    exp2_fields = ["dataset"] + [f"{s}_{m}" for s in ("FCFS", "WA", "LMR", "LWSR", "SSM") for m in ("shifts", "latency_ns", "energy_nj")]
    save_csv(os.path.join(output_dir, "exp2_fig7_shrinking.csv"), exp2_rows, exp2_fields)
    save_csv(os.path.join(output_dir, "exp3_fig8_combined.csv"), exp3_rows, ["dataset", "AVG+BGP_shifts", "SG+BGP_shifts", "SG+BGP+SSM_shifts", "AVG_DBCs", "SG_DBCs"])

    # Generate SVG charts
    save_grouped_bar_svg(
        os.path.join(output_dir, "fig6_placement.svg"),
        "Figure 6 Reproduction: Shifts per Instruction (Pure RTM Placement)",
        "Shifts per Instruction",
        categories,
        ["FCFS", "SOA", "SR", "BGP"],
        {k: [r[k] for r in exp1_rows] for k in ("FCFS", "SOA", "SR", "BGP")},
        ["#3b82f6", "#f97316", "#9ca3af", "#eab308"],
    )
    save_grouped_bar_svg(
        os.path.join(output_dir, "fig7a_shrinking_shifts.svg"),
        "Figure 7(a) Reproduction: Shifts per Instruction (Hybrid SPM)",
        "Shifts per Instruction",
        categories,
        ["FCFS", "WA", "LMR", "LWSR", "SSM"],
        {k: [r[f"{k}_shifts"] for r in exp2_rows] for k in ("FCFS", "WA", "LMR", "LWSR", "SSM")},
        ["#3b82f6", "#f97316", "#9ca3af", "#eab308", "#06b6d4"],
    )
    save_grouped_bar_svg(
        os.path.join(output_dir, "fig8_combined.svg"),
        "Figure 8 Reproduction: Combined Methods Shifts & Active DBCs",
        "Shifts per Instruction",
        categories,
        ["AVG+BGP", "SG+BGP", "SG+BGP+SSM"],
        {
            "AVG+BGP": [r["AVG+BGP_shifts"] for r in exp3_rows],
            "SG+BGP": [r["SG+BGP_shifts"] for r in exp3_rows],
            "SG+BGP+SSM": [r["SG+BGP+SSM_shifts"] for r in exp3_rows],
        },
        ["#3b82f6", "#f97316", "#9ca3af"],
        line_series={
            "AVG (#DBCs)": [r["AVG_DBCs"] for r in exp3_rows],
            "SG (#DBCs)": [r["SG_DBCs"] for r in exp3_rows],
        },
        right_y_label="#DBCs",
    )

    # Print aggregate summary statistics matching paper reporting style
    def avg_reduction(base_vals: Sequence[float], new_vals: Sequence[float]) -> float:
        reds = [(b - n) / b * 100.0 for b, n in zip(base_vals, new_vals) if b > 0]
        return sum(reds) / len(reds) if reds else 0.0

    print("\n================ SUMMARY STATISTICS ================")
    print("[Exp 1 / Fig 6] Average Shift Reduction of BGP:")
    for base in ("FCFS", "SOA", "SR"):
        red = avg_reduction([r[base] for r in exp1_rows], [r["BGP"] for r in exp1_rows])
        print(f"  BGP vs {base:4s}: {red:6.2f}%")

    print("\n[Exp 2 / Fig 7] Average Reduction of SSM (Hybrid SPM):")
    for base in ("FCFS", "WA", "LMR", "LWSR"):
        r_sh = avg_reduction([r[f"{base}_shifts"] for r in exp2_rows], [r["SSM_shifts"] for r in exp2_rows])
        r_lt = avg_reduction([r[f"{base}_latency_ns"] for r in exp2_rows], [r["SSM_latency_ns"] for r in exp2_rows])
        r_en = avg_reduction([r[f"{base}_energy_nj"] for r in exp2_rows], [r["SSM_energy_nj"] for r in exp2_rows])
        print(f"  SSM vs {base:4s}: shifts -{r_sh:5.2f}%, latency -{r_lt:5.2f}%, energy -{r_en:5.2f}%")

    sg_reds = [
        (r["AVG+BGP_shifts"] - r["SG+BGP_shifts"]) / r["AVG+BGP_shifts"] * 100.0
        for r in exp3_rows if r["AVG+BGP_shifts"] > 0
    ]
    print("\n[Exp 3 / Fig 8] Combined Grouping & DBC Savings:")
    print(f"  SG+BGP vs AVG+BGP max shift reduction: {max(sg_reds):.2f}% (avg: {sum(sg_reds)/len(sg_reds):.2f}%)")
    print(f"  SG active DBCs per dataset: {[r['SG_DBCs'] for r in exp3_rows]} (min={min(r['SG_DBCs'] for r in exp3_rows)}/{num_dbcs})")
    print(f"\nCSV & SVG results saved to: {output_dir}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    script_dir = os.path.dirname(os.path.abspath(__file__))
    default_out = os.path.join(script_dir, "results")

    parser = argparse.ArgumentParser(description="ASPDAC '23 RTM Data Layout Experiment Runner")
    parser.add_argument("--synthetic", action="store_true", help="Run built-in synthetic DS1..DS8 benchmarks")
    parser.add_argument("--scale", type=float, default=0.25, help="Scale factor for synthetic benchmark size (default: 0.25 for fast local run; use 1.0 for full 16384-var scale)")
    parser.add_argument("--trace-dir", type=str, default=None, help="Directory containing Intel Pin *.trace files")
    parser.add_argument("--max-accesses", type=int, default=None, help="Optional cap on memory accesses per trace file")
    parser.add_argument("--hw-params", type=str, default=None, help="Path to hw_params.json")
    parser.add_argument("--output-dir", type=str, default=default_out, help="Directory to save CSVs and SVG charts")
    args = parser.parse_args()

    hw_params = load_hw_params(args.hw_params)

    workloads: List[Tuple[str, List[Tuple[int, str]]]] = []
    if args.trace_dir:
        trace_files = sorted(glob.glob(os.path.join(args.trace_dir, "*.trace")))
        if not trace_files:
            print(f"No *.trace files found in {args.trace_dir}", file=sys.stderr)
            sys.exit(1)
        max_vars = int(hw_params["architecture"]["num_dbcs"]) * int(hw_params["architecture"]["domains_per_tape"])
        for tf in trace_files:
            label = os.path.splitext(os.path.basename(tf))[0]
            ops = load_pin_trace(tf, max_accesses=args.max_accesses, max_vars=max_vars)
            workloads.append((label, ops))
    else:
        # Default to synthetic mode
        scale = max(0.05, min(1.0, args.scale))
        if scale < 1.0:
            # Proportionally scale DBC capacity & SRAM so utilization ratios match full scale
            hw_params = {
                "architecture": dict(hw_params["architecture"]),
                "timing_ns": dict(hw_params["timing_ns"]),
                "energy_nj": dict(hw_params["energy_nj"]),
            }
            hw_params["architecture"]["domains_per_tape"] = max(32, int(round(512 * scale)))
            hw_params["architecture"]["sram_capacity_vars"] = max(16, int(round(256 * scale)))

        for label, bname, nvars, slen, phases, hratio, wprob, seed in SYNTHETIC_SPECS:
            nv = max(64, int(round(nvars * scale)))
            sl = max(1000, int(round(slen * scale)))
            ops = generate_synthetic_benchmark(bname, nv, sl, phases, hratio, wprob, seed)
            workloads.append((label, ops))

    run_all_experiments(workloads, hw_params, args.output_dir)


if __name__ == "__main__":
    main()
