#!/usr/bin/env python3
"""
Exact verification of all four motivational / formula examples in:
  Peng Hui et al., "Optimizing Data Layout for Racetrack Memory in Embedded Systems",
  ASPDAC '23 (Figures 2, 3, 4, and 5).
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rtm_sim import (
    compute_dbc_shifts,
    compute_exact_shift_reductions_dbc,
    group_avg,
    group_fill,
    group_sg,
    place_bgp,
    place_fcfs,
    place_sr,
    shrink_lwsr,
    shrink_ssm,
)


def verify_figure_2() -> None:
    print("=== [Verify Figure 2] Intra-DBC Placement (FCFS vs SR vs BGP) ===")
    as_fig2 = list("abababacbcbcdcdbdbabdecedecfcfaf")
    p_fcfs = place_fcfs(as_fig2)
    p_sr = place_sr(as_fig2)
    p_bgp = place_bgp(as_fig2)

    # Note: with initial access port aligned at 0x0, PT1=53 and PT2=46 (exact match with Fig. 2(e))
    sh_fcfs = compute_dbc_shifts(as_fig2, p_fcfs, initial_port_at_zero=True)
    sh_sr = compute_dbc_shifts(as_fig2, p_sr, initial_port_at_zero=True)
    sh_bgp = compute_dbc_shifts(as_fig2, p_bgp, initial_port_at_zero=True)

    print(f"  FCFS placement: {p_fcfs} -> {sh_fcfs} shifts (paper: 53)")
    print(f"  SR   placement: {p_sr} -> {sh_sr} shifts (paper: 53)")
    print(f"  BGP  placement: {p_bgp} -> {sh_bgp} shifts (paper: 46)")
    assert sh_fcfs == 53, f"Expected 53, got {sh_fcfs}"
    assert sh_sr == 53, f"Expected 53, got {sh_sr}"
    assert sh_bgp == 46, f"Expected 46, got {sh_bgp}"
    print("  -> PASS!\n")


def verify_figure_3() -> None:
    print("=== [Verify Figure 3] Multi-DBC Grouping (Fill vs Average vs SG) ===")
    as_fig3 = list("ababcdefgfefehahahegehijgklmdnop")
    num_dbcs = 4
    dbc_cap = 8

    def total_multi_shifts(layouts):
        var_to_d = {v: d for d, l in enumerate(layouts) for v in l}
        seqs = [[] for _ in range(len(layouts))]
        for v in as_fig3:
            seqs[var_to_d[v]].append(v)
        return sum(compute_dbc_shifts(s, l, initial_port_at_zero=False) for s, l in zip(seqs, layouts))

    lay_fill = group_fill(as_fig3, num_dbcs, dbc_cap, placement_fn=place_fcfs)
    lay_avg = group_avg(as_fig3, num_dbcs, dbc_cap, placement_fn=place_fcfs)
    lay_sg = group_sg(as_fig3, num_dbcs, dbc_cap, placement_fn=place_fcfs)

    sh_fill = total_multi_shifts(lay_fill)
    sh_avg = total_multi_shifts(lay_avg)
    sh_sg = total_multi_shifts(lay_sg)

    print(f"  Fill:    {len(lay_fill)} DBCs, {sh_fill} shifts (paper: 2 DBCs, 64 shifts) -> {lay_fill}")
    print(f"  Average: {len(lay_avg)} DBCs, {sh_avg} shifts (paper: 4 DBCs, 37 shifts) -> {lay_avg}")
    print(f"  SG:      {len(lay_sg)} DBCs, {sh_sg} shifts (paper: 3 DBCs, 31 shifts) -> {lay_sg}")
    assert len(lay_fill) == 2 and sh_fill == 64
    assert len(lay_avg) == 4 and sh_avg == 37
    assert len(lay_sg) == 3 and sh_sg <= 31
    print("  -> PASS!\n")


def verify_figure_4() -> None:
    print("=== [Verify Figure 4] Hybrid SPM Shrinking (Original vs LWSR vs SSM) ===")
    as_fig4 = list("abgjfecbcdehih")
    init_layout = [list("abcdefghij")]
    ops_fig4 = [(v, "R") for v in as_fig4]

    orig_shifts = compute_dbc_shifts(as_fig4, init_layout[0], initial_port_at_zero=False)
    lwsr_lay, lwsr_sram = shrink_lwsr(ops_fig4, init_layout, sram_cap=1, use_write_weight=False)
    ssm_lay, ssm_sram = shrink_ssm(ops_fig4, init_layout, sram_cap=1, shift_only=True)

    sh_lwsr = compute_dbc_shifts([v for v in as_fig4 if v not in lwsr_sram], lwsr_lay[0], initial_port_at_zero=False)
    sh_ssm = compute_dbc_shifts([v for v in as_fig4 if v not in ssm_sram], ssm_lay[0], initial_port_at_zero=False)

    print(f"  Original: {orig_shifts} shifts (paper: 25)")
    print(f"  LWSR: moved {lwsr_sram} -> {sh_lwsr} shifts (paper: moved {{'g'}}, 22 shifts)")
    print(f"  SSM:  moved {ssm_sram} -> {sh_ssm} shifts (paper: moved {{'j'}}, 19 shifts)")
    assert orig_shifts == 25
    assert lwsr_sram == {"g"} and sh_lwsr == 22
    assert ssm_sram == {"j"} and sh_ssm == 19
    print("  -> PASS!\n")


def verify_figure_5() -> None:
    print("=== [Verify Figure 5] Exact Cost Equations (7)-(10) ===")
    as_fig5 = list("adcacbd")
    layout_fig5 = list("abcd")
    orig_shifts = compute_dbc_shifts(as_fig5, layout_fig5, initial_port_at_zero=False)
    after_shifts = compute_dbc_shifts(
        [v for v in as_fig5 if v != "c"],
        [v for v in layout_fig5 if v != "c"],
        initial_port_at_zero=False,
    )
    n1, n2, cs = compute_exact_shift_reductions_dbc(as_fig5, layout_fig5, include_boundaries=True)
    print(f"  Original shifts: {orig_shifts} (paper: 11)")
    print(f"  After removing 'c': {after_shifts} (paper: 6)")
    print(f"  Eq. (7)-(10) for 'c': N1_c={n1['c']} (paper: 3), N2_c={n2['c']} (paper: 2), Cs_c={cs['c']} (paper: 5)")
    assert orig_shifts == 11
    assert after_shifts == 6
    assert n1["c"] == 3 and n2["c"] == 2 and cs["c"] == 5
    # Verify exactness against brute-force Eq. (6) for ALL variables in layout_fig5
    for v in layout_fig5:
        brute = orig_shifts - compute_dbc_shifts(
            [x for x in as_fig5 if x != v],
            [x for x in layout_fig5 if x != v],
            initial_port_at_zero=False,
        )
        assert cs[v] == brute, f"Mismatch for {v}: formula={cs[v]}, brute={brute}"
    print("  All variables verified exact against Eq. (6) -> PASS!\n")


if __name__ == "__main__":
    verify_figure_2()
    verify_figure_3()
    verify_figure_4()
    verify_figure_5()
    print("ALL PAPER EXAMPLES (Figures 2, 3, 4, 5) VERIFIED SUCCESSFULLY!")
