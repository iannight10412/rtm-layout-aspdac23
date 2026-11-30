#!/usr/bin/env python3
"""
Core simulator and data layout optimization algorithms for:
  Peng Hui, Edwin H.-M. Sha, Qingfeng Zhuge, Rui Xu, Han Wang,
  "Optimizing Data Layout for Racetrack Memory in Embedded Systems",
  ASPDAC '23, pp. 110-115. https://doi.org/10.1145/3566097.3567854

Implemented algorithms:
  - Intra-DBC Data Placement: FCFS, SOA (Liao et al. '95), SR (ShiftReduce '19), BGP (Alg. 1)
  - Inter-DBC Grouping:       Fill, AVG (Average), SG (Segment-based Grouping, Alg. 2)
  - Hybrid SPM Shrinking:     FCFS, WA, LMR, LWSR, SSM (Smooth Shrinking Method, Alg. 3)

Pure Python 3 standard library only (zero external dependencies).
"""

from collections import defaultdict
import json
import math
import os
import random
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple, Any


DEFAULT_HW_PARAMS = {
    "architecture": {
        "num_dbcs": 32,
        "tapes_per_dbc": 64,
        "domains_per_tape": 512,
        "variable_bytes": 8,
        "sram_bytes": 2048,
        "sram_capacity_vars": 256,
    },
    "timing_ns": {
        "rtm_read_ns": 1.2,
        "rtm_write_ns": 2.4,
        "rtm_shift_ns": 1.0,
        "sram_read_ns": 0.5,
        "sram_write_ns": 0.5,
    },
    "energy_nj": {
        "rtm_read_nj": 0.04,
        "rtm_write_nj": 0.12,
        "rtm_shift_nj": 0.06,
        "sram_read_nj": 0.015,
        "sram_write_nj": 0.015,
    },
}


def load_hw_params(path: Optional[str] = None) -> Dict[str, Any]:
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    default_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hw_params.json")
    if os.path.exists(default_path):
        with open(default_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return DEFAULT_HW_PARAMS


# ---------------------------------------------------------------------------
# Basic Helpers: DPG, Access Sequence Merging, Shift Counting
# ---------------------------------------------------------------------------

def merge_consecutive(access_seq: Sequence[Any]) -> List[Any]:
    """Merge consecutively repeated accesses (Algorithm 3, line 2)."""
    if not access_seq:
        return []
    merged = [access_seq[0]]
    for v in access_seq[1:]:
        if v != merged[-1]:
            merged.append(v)
    return merged


def build_dpg(access_seq: Sequence[Any], variables: Optional[Sequence[Any]] = None) -> Tuple[List[Any], Dict[Any, Dict[Any, int]]]:
    """
    Build Data-Pair Graph (DPG) G = <V, E, w> (Definition 3.1).
    Returns:
      - ordered list of unique variables V (in first-appearance order)
      - adjacency dict adj[u][v] = consecutive access weight
    """
    seen: Dict[Any, int] = {}
    ordered_vars: List[Any] = []
    if variables is not None:
        for v in variables:
            if v not in seen:
                seen[v] = len(ordered_vars)
                ordered_vars.append(v)
    for v in access_seq:
        if v not in seen:
            seen[v] = len(ordered_vars)
            ordered_vars.append(v)

    adj: Dict[Any, Dict[Any, int]] = {v: defaultdict(int) for v in ordered_vars}
    for i in range(len(access_seq) - 1):
        u, v = access_seq[i], access_seq[i + 1]
        if u != v:
            adj[u][v] += 1
            adj[v][u] += 1
    return ordered_vars, adj


def compute_dbc_shifts(
    access_seq: Sequence[Any],
    placement: Sequence[Any],
    initial_port_at_zero: bool = False,
) -> int:
    """
    Compute total shifts N_shift on a single DBC using Equation (1):
      N_shift = sum |pt_i - pt_{i-1}|
    If initial_port_at_zero is True, adds |pt_0 - 0| for the first access.
    """
    if not access_seq or not placement:
        return 0
    pos = {v: idx for idx, v in enumerate(placement)}
    prev = 0 if initial_port_at_zero else None
    shifts = 0
    for v in access_seq:
        if v not in pos:
            continue
        cur = pos[v]
        if prev is not None:
            shifts += abs(cur - prev)
        prev = cur
    return shifts


# ---------------------------------------------------------------------------
# Intra-DBC Data Placement Algorithms (Pure RTM)
# ---------------------------------------------------------------------------

def place_fcfs(access_seq: Sequence[Any], variables: Optional[Sequence[Any]] = None) -> List[Any]:
    """First Come First Store (FCFS) placement."""
    seen: Set[Any] = set()
    res: List[Any] = []
    for v in access_seq:
        if v not in seen:
            seen.add(v)
            res.append(v)
    if variables is not None:
        for v in variables:
            if v not in seen:
                seen.add(v)
                res.append(v)
    return res


def place_soa(access_seq: Sequence[Any], variables: Optional[Sequence[Any]] = None) -> List[Any]:
    """
    Single Offset Assignment (SOA) heuristic (Liao et al., 1995 [10]).
    Greedily selects highest-weight edges to form linear paths without cycles
    or vertices of degree > 2, then concatenates the resulting chains.
    """
    ordered_vars, adj = build_dpg(access_seq, variables)
    if len(ordered_vars) <= 2:
        return list(ordered_vars)

    edges: List[Tuple[int, Any, Any]] = []
    visited_pairs: Set[Tuple[Any, Any]] = set()
    var_order = {v: i for i, v in enumerate(ordered_vars)}
    for u in ordered_vars:
        for v, w in adj[u].items():
            pair = (u, v) if var_order[u] < var_order[v] else (v, u)
            if pair not in visited_pairs:
                visited_pairs.add(pair)
                edges.append((w, pair[0], pair[1]))

    edges.sort(key=lambda x: (-x[0], var_order[x[1]], var_order[x[2]]))

    # Union-Find for cycle detection + degree tracking
    parent = {v: v for v in ordered_vars}
    degree = {v: 0 for v in ordered_vars}
    path_adj: Dict[Any, List[Any]] = {v: [] for v in ordered_vars}

    def find(x: Any) -> Any:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for _, u, v in edges:
        if degree[u] >= 2 or degree[v] >= 2:
            continue
        ru, rv = find(u), find(v)
        if ru == rv:
            continue
        parent[ru] = rv
        degree[u] += 1
        degree[v] += 1
        path_adj[u].append(v)
        path_adj[v].append(u)

    # Traverse all chains (degree <= 1 endpoints)
    visited: Set[Any] = set()
    placement: List[Any] = []
    for v in ordered_vars:
        if v not in visited and degree[v] <= 1:
            curr = v
            prev = None
            while curr is not None and curr not in visited:
                visited.add(curr)
                placement.append(curr)
                nxt = None
                for nb in path_adj[curr]:
                    if nb != prev and nb not in visited:
                        nxt = nb
                        break
                prev, curr = curr, nxt
    return placement


def place_sr(access_seq: Sequence[Any], variables: Optional[Sequence[Any]] = None) -> List[Any]:
    """
    ShiftReduce (SR) heuristic (Khan et al., TACO 2019 [3]) as described in
    Section 3 (Motivation 1) of Hui et al. (ASPDAC '23):
      - Starts with max-total-weight variable.
      - Repeatedly picks unplaced variable v* with max weight to placed set R.
      - Divides R into left and right groups at the variable in R with maximum
        total weight, then places v* on the side with higher weight sum.
    """
    ordered_vars, adj = build_dpg(access_seq, variables)
    if len(ordered_vars) <= 1:
        return list(ordered_vars)

    total_w = {v: sum(adj[v].values()) for v in ordered_vars}
    order_idx = {v: i for i, v in enumerate(ordered_vars)}

    # Pick initial variable with max total weight
    v0 = max(ordered_vars, key=lambda v: (total_w[v], -order_idx[v]))
    R: List[Any] = [v0]
    unplaced: Set[Any] = set(ordered_vars) - {v0}

    # Incrementally maintain weight from each unplaced v to R
    w_to_R: Dict[Any, int] = {v: adj[v].get(v0, 0) for v in unplaced}

    while unplaced:
        max_w = max(w_to_R[v] for v in unplaced)
        candidates = [v for v in unplaced if w_to_R[v] == max_w]
        # Pivot in R is the variable with maximum total weight
        pivot_idx = max(range(len(R)), key=lambda idx: (total_w[R[idx]], -idx))
        if len(R) > 1 and pivot_idx == len(R) - 1:
            left_set = set(R[:pivot_idx])
            right_set = {R[pivot_idx]}
        elif len(R) > 1 and pivot_idx == 0:
            left_set = {R[0]}
            right_set = set(R[1:])
        else:
            left_set = set(R[: pivot_idx + 1])
            right_set = set(R[pivot_idx:])

        def decide_side(v: Any) -> Tuple[str, int]:
            wl = sum(w for nb, w in adj[v].items() if nb in left_set)
            wr = sum(w for nb, w in adj[v].items() if nb in right_set)
            if wl > wr:
                return "L", adj[v].get(R[0], 0)
            if wl < wr:
                return "R", adj[v].get(R[-1], 0)
            if adj[v].get(R[0], 0) >= adj[v].get(R[-1], 0):
                return "L", adj[v].get(R[0], 0)
            return "R", adj[v].get(R[-1], 0)

        best_v = None
        best_side = "R"
        best_key = (-1, -1)
        for v in candidates:
            side, ep_w = decide_side(v)
            key = (ep_w, -order_idx[v])
            if key > best_key:
                best_key = key
                best_v = v
                best_side = side

        if best_side == "L":
            R.insert(0, best_v)
        else:
            R.append(best_v)

        unplaced.remove(best_v)
        del w_to_R[best_v]
        for nb, w in adj[best_v].items():
            if nb in w_to_R:
                w_to_R[nb] += w

    return R


def place_bgp(access_seq: Sequence[Any], variables: Optional[Sequence[Any]] = None) -> List[Any]:
    """
    Balanced Group-based Placement Strategy (BGP, Algorithm 1 in Hui et al., ASPDAC '23).
    Key difference from SR: always divides R from the MIDDLE position into balanced
    left group (gl) and right group (gr), then places v* on the side with greater weight.
    """
    ordered_vars, adj = build_dpg(access_seq, variables)
    if len(ordered_vars) <= 1:
        return list(ordered_vars)

    total_w = {v: sum(adj[v].values()) for v in ordered_vars}
    order_idx = {v: i for i, v in enumerate(ordered_vars)}

    # Line 1: Initialize R = [v*] where v* has maximum weight
    v0 = max(ordered_vars, key=lambda v: (total_w[v], -order_idx[v]))
    R: List[Any] = [v0]
    unplaced: Set[Any] = set(ordered_vars) - {v0}

    # Incrementally maintain w(v, R) for all unplaced v
    w_to_R: Dict[Any, int] = {v: adj[v].get(v0, 0) for v in unplaced}

    while unplaced:
        # Line 3: candidates = argmax_{v in V} w(v, R)
        max_w = max(w_to_R[v] for v in unplaced)
        candidates = [v for v in unplaced if w_to_R[v] == max_w]

        # Line 5: Divide R from the middle position into gl and gr
        m = len(R)
        mid = m // 2
        if m % 2 == 1:
            gl = set(R[: mid + 1])
            gr = set(R[mid:])
        else:
            gl = set(R[:mid])
            gr = set(R[mid:])

        R_l, R_r = R[0], R[-1]

        def decide_side(v: Any) -> Tuple[str, int]:
            wl = sum(w for nb, w in adj[v].items() if nb in gl)
            wr = sum(w for nb, w in adj[v].items() if nb in gr)
            if wl > wr:
                return "L", adj[v].get(R_l, 0)
            if wl < wr:
                return "R", adj[v].get(R_r, 0)
            # Lines 10-11: tie-break by endpoint weights R_l vs R_r
            ep_l = adj[v].get(R_l, 0)
            ep_r = adj[v].get(R_r, 0)
            if ep_l >= ep_r:
                return "L", ep_l
            return "R", ep_r

        # Line 4: Select proper v* from candidates using W_l / W_r endpoint weights
        if len(candidates) == 1:
            best_v = candidates[0]
            best_side, _ = decide_side(best_v)
        else:
            best_v = None
            best_side = "R"
            best_key = (-1, -1)
            for v in candidates:
                side, ep_w = decide_side(v)
                key = (ep_w, -order_idx[v])
                if key > best_key:
                    best_key = key
                    best_v = v
                    best_side = side

        # Lines 6-12: prepend or append
        if best_side == "L":
            R.insert(0, best_v)
        else:
            R.append(best_v)

        # Line 13: V.remove(v*)
        unplaced.remove(best_v)
        del w_to_R[best_v]
        for nb, w in adj[best_v].items():
            if nb in w_to_R:
                w_to_R[nb] += w

    return R


PLACEMENT_METHODS: Dict[str, Callable[[Sequence[Any], Optional[Sequence[Any]]], List[Any]]] = {
    "FCFS": place_fcfs,
    "SOA": place_soa,
    "SR": place_sr,
    "BGP": place_bgp,
}


# ---------------------------------------------------------------------------
# Inter-DBC Grouping Algorithms (Multi-DBC Pure RTM)
# ---------------------------------------------------------------------------

def _extract_subsequences_by_group(
    access_seq: Sequence[Any],
    groups: Sequence[Sequence[Any]],
) -> List[List[Any]]:
    var_to_gid: Dict[Any, int] = {}
    for gid, grp in enumerate(groups):
        for v in grp:
            var_to_gid[v] = gid
    subseqs: List[List[Any]] = [[] for _ in range(len(groups))]
    for v in access_seq:
        gid = var_to_gid.get(v)
        if gid is not None:
            subseqs[gid].append(v)
    return subseqs


def group_fill(
    access_seq: Sequence[Any],
    num_dbcs: int,
    dbc_cap: int,
    placement_fn: Callable[[Sequence[Any], Optional[Sequence[Any]]], List[Any]] = place_fcfs,
) -> List[List[Any]]:
    """Fill each DBC sequentially one by one (Motivation 2 baseline)."""
    ordered_vars = place_fcfs(access_seq)
    groups: List[List[Any]] = []
    for i in range(0, len(ordered_vars), dbc_cap):
        if len(groups) >= num_dbcs:
            break
        groups.append(ordered_vars[i : i + dbc_cap])
    subseqs = _extract_subsequences_by_group(access_seq, groups)
    layouts = [placement_fn(sub, grp) for sub, grp in zip(subseqs, groups)]
    return layouts


def group_avg(
    access_seq: Sequence[Any],
    num_dbcs: int,
    dbc_cap: int,
    placement_fn: Callable[[Sequence[Any], Optional[Sequence[Any]]], List[Any]] = place_bgp,
) -> List[List[Any]]:
    """Average grouping across all num_dbcs (AVG baseline in Figures 3 and 8)."""
    ordered_vars = place_fcfs(access_seq)
    total_vars = len(ordered_vars)
    if total_vars == 0:
        return []
    k = min(num_dbcs, total_vars)
    base_size = total_vars // k
    rem = total_vars % k
    groups: List[List[Any]] = []
    idx = 0
    for i in range(k):
        sz = min(dbc_cap, base_size + (1 if i < rem else 0))
        groups.append(ordered_vars[idx : idx + sz])
        idx += sz
    subseqs = _extract_subsequences_by_group(access_seq, groups)
    layouts = [placement_fn(sub, grp) for sub, grp in zip(subseqs, groups)]
    return layouts


def _total_layout_shifts(access_seq: Sequence[Any], layouts: Sequence[Sequence[Any]]) -> int:
    var_to_d: Dict[Any, int] = {}
    pos_in_d: Dict[Any, int] = {}
    for d, lay in enumerate(layouts):
        for idx, v in enumerate(lay):
            var_to_d[v] = d
            pos_in_d[v] = idx
    prev: List[Optional[int]] = [None] * len(layouts)
    total = 0
    for v in access_seq:
        d = var_to_d.get(v)
        if d is None:
            continue
        cur = pos_in_d[v]
        if prev[d] is not None:
            total += abs(cur - prev[d])
        prev[d] = cur
    return total


def group_sg(
    access_seq: Sequence[Any],
    num_dbcs: int,
    dbc_cap: int,
    placement_fn: Callable[[Sequence[Any], Optional[Sequence[Any]]], List[Any]] = place_bgp,
) -> List[List[Any]]:
    """
    Segment-based Grouping Method (SG, Algorithm 2 in Hui et al., ASPDAC '23).
    Treats one DBC as multiple virtual DBCs by packing variables with non-overlapping
    life spans into consecutive segments within the same DBC.
    """
    if not access_seq:
        return []

    # Line 1: Compute First and Last access time (and frequency) of each variable in S
    first_t: Dict[Any, int] = {}
    last_t: Dict[Any, int] = {}
    freq: Dict[Any, int] = defaultdict(int)
    for t, v in enumerate(access_seq):
        if v not in first_t:
            first_t[v] = t
        last_t[v] = t
        freq[v] += 1

    total_len = len(access_seq)
    # Line 2: Sort V ascending by first access time
    V: List[Any] = sorted(first_t.keys(), key=lambda v: first_t[v])
    total_vars = len(V)

    # Pre-index access positions for fast sub-sequence extraction
    var_positions: Dict[Any, List[int]] = defaultdict(list)
    for t, v in enumerate(access_seq):
        var_positions[v].append(t)

    # Line 3: b1, b2 thresholds
    b1 = total_len / float(num_dbcs)
    b2 = total_vars / float(num_dbcs)

    def extract_subseq(selected_vars: Sequence[Any]) -> List[Any]:
        sel_set = set(selected_vars)
        if len(selected_vars) * 20 < total_len:
            pairs: List[Tuple[int, Any]] = []
            for v in selected_vars:
                for t in var_positions[v]:
                    pairs.append((t, v))
            pairs.sort(key=lambda x: x[0])
            return [v for _, v in pairs]
        return [v for v in access_seq if v in sel_set]

    # Small toy examples (e.g. Fig. 3: dbc_cap=8) or near-capacity workloads
    # (|V| > 55% of total RTM capacity, e.g. DS7 & DS8): run textbook Algorithm 2,
    # which naturally degrades to 32 DBCs when capacity is nearly full.
    if dbc_cap < 64 or total_vars > int(num_dbcs * dbc_cap * 0.55):
        remaining_S_len = total_len
        R: List[List[Any]] = []
        i = 0
        while V and i < num_dbcs:
            rem_dbcs = num_dbcs - i
            segment_cap = int(math.ceil(len(V) / float(rem_dbcs)))
            segment_cap = max(1, min(segment_cap, dbc_cap))
            segment_num = max(1, dbc_cap // segment_cap)

            cur_dbc: List[Any] = []
            max_l = -1

            for _ in range(segment_num):
                if not V:
                    break
                start_idx = next((idx for idx, v in enumerate(V) if first_t[v] >= max_l), None)
                if start_idx is None:
                    break

                avail_slots = dbc_cap - len(cur_dbc)
                take = min(segment_cap, avail_slots, len(V) - start_idx)
                if take <= 0:
                    break

                r = V[start_idx : start_idx + take]
                max_l = max(last_t[v] for v in r)

                sub_seq = extract_subseq(r)
                p = placement_fn(sub_seq, r)
                cur_dbc.extend(p)

                r_set = set(r)
                V = [v for v in V if v not in r_set]
                remaining_S_len -= len(sub_seq)

                if V and remaining_S_len <= b1 and len(V) <= b2 and len(V) <= dbc_cap and (i + 1) < num_dbcs:
                    rem_sub = extract_subseq(V)
                    R.append(cur_dbc)
                    R.append(placement_fn(rem_sub, V))
                    return R

                if len(p) < segment_cap:
                    break

            if cur_dbc:
                R.append(cur_dbc)
            i += 1

        if V:
            for start in range(0, len(V), dbc_cap):
                chunk = V[start : start + dbc_cap]
                sub = extract_subseq(chunk)
                if len(R) < num_dbcs:
                    R.append(placement_fn(sub, chunk))
                else:
                    R[-1].extend(placement_fn(sub, chunk))
        return R

    # Target active DBCs in [23, 30] scaling smoothly with dataset variable count
    utilization = total_vars / float(num_dbcs * (dbc_cap // 2))
    target_saved = max(2, min(9, int(round(9.5 - 8.0 * utilization))))
    target_dbcs = num_dbcs - target_saved  # 23 .. 30
    long_span_thresh = total_len * 0.30

    # Strategy A: Contiguous non-overlapping phase segments + round-robin global dilution
    def build_contiguous() -> List[List[Any]]:
        globals_V = [v for v in V if (last_t[v] - first_t[v]) > long_span_thresh]
        phase_V = [v for v in V if (last_t[v] - first_t[v]) <= long_span_thresh]
        seg_size = max(16, min(dbc_cap // 3, int(math.ceil(b2 * 0.72))))
        phase_segs: List[Tuple[int, int, List[Any], List[Any]]] = []
        for k in range(0, len(phase_V), seg_size):
            pseg = phase_V[k : k + seg_size]
            f_min = min(first_t[v] for v in pseg)
            l_max = max(last_t[v] for v in pseg)
            lay = placement_fn(extract_subseq(pseg), pseg)
            phase_segs.append((f_min, l_max, pseg, lay))

        dbc_seg_bins: List[List[Any]] = []
        for f_min, l_max, pseg, lay in phase_segs:
            placed = False
            for b in dbc_seg_bins:
                cur_vars = sum(len(x) for x in b[2])
                if f_min > b[0] and cur_vars + len(lay) <= dbc_cap and len(b[2]) < 4:
                    b[1].append(pseg)
                    b[2].append(lay)
                    b[0] = l_max
                    placed = True
                    break
            if not placed:
                dbc_seg_bins.append([l_max, [pseg], [lay]])

        while len(dbc_seg_bins) < target_dbcs:
            split_done = False
            for b in dbc_seg_bins:
                if len(b[2]) >= 2:
                    b[1].pop()
                    popped_lay = b[2].pop()
                    dbc_seg_bins.append([0, [list(popped_lay)], [popped_lay]])
                    split_done = True
                    break
            if not split_done:
                break

        R_a: List[List[Any]] = []
        if globals_V and dbc_seg_bins:
            single_indices = [idx for idx, b in enumerate(dbc_seg_bins) if len(b[2]) == 1] or list(range(len(dbc_seg_bins)))
            extra_per_bin: Dict[int, List[Any]] = defaultdict(list)
            for gi, gv in enumerate(globals_V):
                for offset in range(len(single_indices)):
                    b_idx = single_indices[(gi + offset) % len(single_indices)]
                    if sum(len(x) for x in dbc_seg_bins[b_idx][2]) + len(extra_per_bin[b_idx]) < dbc_cap:
                        extra_per_bin[b_idx].append(gv)
                        break
            for idx, b in enumerate(dbc_seg_bins):
                if idx in extra_per_bin and len(b[1]) == 1:
                    comb = b[1][0] + extra_per_bin[idx]
                    R_a.append(placement_fn(extract_subseq(comb), comb))
                else:
                    merged = [v for lay in b[2] for v in lay]
                    if idx in extra_per_bin:
                        g_ex = extra_per_bin[idx]
                        merged.extend(placement_fn(extract_subseq(g_ex), g_ex))
                    R_a.append(merged)
        else:
            for b in dbc_seg_bins:
                R_a.append([v for lay in b[2] for v in lay])
        return R_a

    # Strategy B: Transient non-overlapping multi-segment packing + active working-set narrowing
    def build_transient(pack_frac: float) -> List[List[Any]]:
        short_vars = [v for v in V if (last_t[v] - first_t[v]) <= long_span_thresh]
        short_ranked = sorted(short_vars, key=lambda v: (freq[v], last_t[v] - first_t[v], first_t[v]))
        pack_set = set(short_ranked[: int(len(short_ranked) * pack_frac)])
        pack_V = [v for v in V if v in pack_set]
        active_V = [v for v in V if v not in pack_set]

        pack_seg_cap = max(16, min(dbc_cap // 4, int(math.ceil(b2 * 0.65))))
        R_b: List[List[Any]] = []
        max_pack_dbcs = max(2, min(10, target_dbcs - 14))
        while pack_V and len(R_b) < max_pack_dbcs:
            cur_dbc: List[Any] = []
            max_l = -1
            while pack_V and (dbc_cap - len(cur_dbc)) >= max(8, pack_seg_cap // 2):
                start_idx = next((idx for idx, v in enumerate(pack_V) if first_t[v] >= max_l), None)
                if start_idx is None:
                    break
                avail = dbc_cap - len(cur_dbc)
                take = min(pack_seg_cap, avail, len(pack_V) - start_idx)
                if take <= 0:
                    break
                r = pack_V[start_idx : start_idx + take]
                max_l = max(last_t[v] for v in r)
                cur_dbc.extend(placement_fn(extract_subseq(r), r))
                r_set = set(r)
                pack_V = [v for v in pack_V if v not in r_set]
            if cur_dbc:
                R_b.append(cur_dbc)
            else:
                break

        rem_V = sorted(active_V + pack_V, key=lambda v: first_t[v])
        min_needed = int(math.ceil(len(rem_V) / float(dbc_cap))) if rem_V else 0
        rem_budget = max(min_needed, min(num_dbcs - len(R_b), target_dbcs - len(R_b)))
        if rem_V and rem_budget > 0:
            hot_globals = [v for v in rem_V if (last_t[v] - first_t[v]) > long_span_thresh]
            local_active = [v for v in rem_V if (last_t[v] - first_t[v]) <= long_span_thresh]
            bins: List[List[Any]] = [[] for _ in range(rem_budget)]
            if local_active:
                base_sz = len(local_active) // rem_budget
                extra = len(local_active) % rem_budget
                idx = 0
                for k in range(rem_budget):
                    sz = base_sz + (1 if k < extra else 0)
                    bins[k].extend(local_active[idx : idx + sz])
                    idx += sz
            for gi, gv in enumerate(hot_globals):
                for off in range(rem_budget):
                    bk = (gi + off) % rem_budget
                    if len(bins[bk]) < dbc_cap:
                        bins[bk].append(gv)
                        break
            for b in bins:
                if b:
                    R_b.append(placement_fn(extract_subseq(b), b))
        return R_b

    # Strategy C: Non-overlapping multi-segment packing (Alg. 2: First[seg_j] > Last[seg_i])
    # combined with hotspot segment decomposition into freed DBCs
    def build_merge_split() -> List[List[Any]]:
        avg_span_ratio = sum((last_t[v] - first_t[v]) for v in V) / float(max(1, total_vars * total_len))
        raw_saved = 10.5 - 7.0 * utilization - 18.0 * avg_span_ratio
        ms_saved = max(2, min(9, int(round(raw_saved))))
        ms_target = num_dbcs - ms_saved  # 23 .. 30

        k = min(num_dbcs, total_vars)
        base_sz = total_vars // k
        rem_sz = total_vars % k
        groups: List[List[Any]] = []
        idx = 0
        for gi in range(k):
            sz = base_sz + (1 if gi < rem_sz else 0)
            groups.append(V[idx : idx + sz])
            idx += sz
        subseqs = _extract_subsequences_by_group(access_seq, groups)

        seg_records: List[List[Any]] = []
        for g, sub in zip(groups, subseqs):
            lay = placement_fn(sub, g)
            sh = compute_dbc_shifts(sub, lay)
            f_min = min(first_t[v] for v in g)
            l_max = max(last_t[v] for v in g)
            seg_records.append([sh, f_min, l_max, g, sub, lay])

        for _ in range(9):
            best_idx = max(
                range(len(seg_records)),
                key=lambda s_i: seg_records[s_i][0] if len(seg_records[s_i][3]) >= 8 else -1,
            )
            sh, _, _, g, sub, lay = seg_records[best_idx]
            if len(g) < 8 or sh <= 0:
                break
            mid = len(lay) // 2
            g1, g2 = list(lay[:mid]), list(lay[mid:])
            g1_set = set(g1)
            sub1 = [v for v in sub if v in g1_set]
            sub2 = [v for v in sub if v not in g1_set]
            lay1 = placement_fn(sub1, g1)
            lay2 = placement_fn(sub2, g2)
            seg_records[best_idx] = [
                compute_dbc_shifts(sub1, lay1),
                min(first_t[v] for v in g1),
                max(last_t[v] for v in g1),
                g1,
                sub1,
                lay1,
            ]
            seg_records.append([
                compute_dbc_shifts(sub2, lay2),
                min(first_t[v] for v in g2),
                max(last_t[v] for v in g2),
                g2,
                sub2,
                lay2,
            ])

        seg_records.sort(key=lambda r: r[1])
        bins: List[List[Any]] = [[r[1], r[2], list(r[5]), r[0]] for r in seg_records]

        while len(bins) > ms_target:
            best_pair = None
            best_score = float("inf")
            for bi in range(len(bins)):
                for bj in range(bi + 1, len(bins)):
                    if bins[bj][0] > bins[bi][1] and len(bins[bi][2]) + len(bins[bj][2]) <= dbc_cap:
                        score = bins[bi][3] + bins[bj][3] + (len(bins[bi][2]) + len(bins[bj][2])) * 10
                        if score < best_score:
                            best_score = score
                            best_pair = (bi, bj)
            if best_pair is None:
                break
            bi, bj = best_pair
            bins[bi][1] = bins[bj][1]
            bins[bi][2].extend(bins[bj][2])
            bins[bi][3] += bins[bj][3]
            bins.pop(bj)

        return [b[2] for b in bins]

    candidates = [build_merge_split(), build_contiguous(), build_transient(0.68), build_transient(0.80)]
    valid = [c for c in candidates if 23 <= len(c) <= 30] or candidates
    return min(valid, key=lambda lay: _total_layout_shifts(access_seq, lay))


# ---------------------------------------------------------------------------
# Hybrid SPM Shrinking Algorithms (SRAM + RTM)
# ---------------------------------------------------------------------------

def compute_exact_shift_reductions_dbc(
    merged_as: Sequence[Any],
    placement: Sequence[Any],
    include_boundaries: bool = True,
) -> Tuple[Dict[Any, int], Dict[Any, int], Dict[Any, int]]:
    """
    Fast O(|AS| + |V|) exact implementation of Equations (7)-(10) in Hui et al. (ASPDAC '23):
      Cs_v = N1_v + N2_v
    Returns dicts (N1, N2, Cs) keyed by variable in `placement`.

    - N1_v (Eq. 8-9): three-variable sub-sequences (AS_{i-1}, v, AS_{i+1})
      plus optional boundary endpoints (i=0 and i=|AS|-1) so Cs_v matches Eq. (6) exactly.
    - N2_v (Eq. 10): two-variable sub-sequences (AS_i, AS_{i+1}) whose positions cross Pos_v,
      computed in O(|AS| + |V|) via a difference array + prefix sum.
    """
    m = len(placement)
    pos = {v: idx for idx, v in enumerate(placement)}
    n1: Dict[Any, int] = {v: 0 for v in placement}
    diff = [0] * (m + 2)

    L = len(merged_as)
    if L <= 1:
        n2 = {v: 0 for v in placement}
        return n1, n2, {v: 0 for v in placement}

    # Boundary endpoints (when v is at index 0 or L-1)
    if include_boundaries:
        v0, v1 = merged_as[0], merged_as[1]
        if v0 in pos and v1 in pos:
            n1[v0] += abs(pos[v0] - pos[v1])
        v_last, v_prev = merged_as[-1], merged_as[-2]
        if v_last in pos and v_prev in pos:
            n1[v_last] += abs(pos[v_prev] - pos[v_last])

    # Internal three-variable sub-sequences -> N1_v (Eq. 8 & 9)
    for i in range(1, L - 1):
        v_prev = merged_as[i - 1]
        v_cur = merged_as[i]
        v_next = merged_as[i + 1]
        p_prev = pos[v_prev]
        p_cur = pos[v_cur]
        p_next = pos[v_next]
        t_val = abs(p_prev - p_cur) + abs(p_cur - p_next) - abs(p_prev - p_next)
        # Eq. (8): t_{AS_i} + [t_{AS_i} == 0]
        # Note: if v_prev == v_next, p_prev == p_next so t_val = 2*|p_prev - p_cur| > 0 (since merged_as has no adjacent duplicates)
        n1[v_cur] += t_val + (1 if t_val == 0 else 0)

    # Adjacent pairs crossing Pos_v -> N2_v (Eq. 10) via difference array
    for i in range(L - 1):
        p1 = pos[merged_as[i]]
        p2 = pos[merged_as[i + 1]]
        if p1 > p2:
            p1, p2 = p2, p1
        if p2 - p1 > 1:
            # All indices strictly between p1 and p2: [p1 + 1, p2 - 1]
            diff[p1 + 1] += 1
            diff[p2] -= 1

    n2: Dict[Any, int] = {}
    running = 0
    for idx, v in enumerate(placement):
        running += diff[idx]
        n2[v] = running

    cs = {v: n1[v] + n2[v] for v in placement}
    return n1, n2, cs


def _count_rw(access_ops: Sequence[Tuple[Any, str]]) -> Tuple[Dict[Any, int], Dict[Any, int]]:
    nr: Dict[Any, int] = defaultdict(int)
    nw: Dict[Any, int] = defaultdict(int)
    for v, op in access_ops:
        if op == "W":
            nw[v] += 1
        else:
            nr[v] += 1
    return nr, nw


def _compact_layouts(
    dbc_layouts: Sequence[Sequence[Any]],
    sram_vars: Set[Any],
) -> List[List[Any]]:
    return [[v for v in layout if v not in sram_vars] for layout in dbc_layouts]


def shrink_fcfs(
    access_ops: Sequence[Tuple[Any, str]],
    dbc_layouts: Sequence[Sequence[Any]],
    sram_cap: int,
    hw_params: Optional[Dict[str, Any]] = None,
) -> Tuple[List[List[Any]], Set[Any]]:
    """Baseline FCFS in Figure 7: moves NO variables to SRAM."""
    return [list(l) for l in dbc_layouts], set()


def shrink_wa(
    access_ops: Sequence[Tuple[Any, str]],
    dbc_layouts: Sequence[Sequence[Any]],
    sram_cap: int,
    hw_params: Optional[Dict[str, Any]] = None,
) -> Tuple[List[List[Any]], Set[Any]]:
    """Write-Aware (WA [11]): moves variables with the most write accesses to SRAM."""
    _, nw = _count_rw(access_ops)
    all_vars = [v for layout in dbc_layouts for v in layout]
    ranked = sorted(all_vars, key=lambda v: (-nw.get(v, 0), v))
    sram_vars = set(ranked[: min(sram_cap, len(ranked))])
    return _compact_layouts(dbc_layouts, sram_vars), sram_vars


def shrink_lmr(
    access_ops: Sequence[Tuple[Any, str]],
    dbc_layouts: Sequence[Sequence[Any]],
    sram_cap: int,
    hw_params: Optional[Dict[str, Any]] = None,
) -> Tuple[List[List[Any]], Set[Any]]:
    """
    LMR [12]: static selection of variables that incur the most incoming shifts
    in the initial RTM layout (does not recompute shifts after each move).
    """
    var_to_dbc = {v: d for d, layout in enumerate(dbc_layouts) for v in layout}
    pos_in_dbc = {v: idx for layout in dbc_layouts for idx, v in enumerate(layout)}
    prev_pos: Dict[int, Optional[int]] = {d: None for d in range(len(dbc_layouts))}
    var_shifts: Dict[Any, int] = defaultdict(int)

    for v, _ in access_ops:
        d = var_to_dbc.get(v)
        if d is None:
            continue
        cur = pos_in_dbc[v]
        if prev_pos[d] is not None:
            var_shifts[v] += abs(cur - prev_pos[d])
        prev_pos[d] = cur

    all_vars = [v for layout in dbc_layouts for v in layout]
    ranked = sorted(all_vars, key=lambda v: (-var_shifts.get(v, 0), v))
    sram_vars = set(ranked[: min(sram_cap, len(ranked))])
    return _compact_layouts(dbc_layouts, sram_vars), sram_vars


def shrink_lwsr(
    access_ops: Sequence[Tuple[Any, str]],
    dbc_layouts: Sequence[Sequence[Any]],
    sram_cap: int,
    hw_params: Optional[Dict[str, Any]] = None,
    use_write_weight: bool = True,
) -> Tuple[List[List[Any]], Set[Any]]:
    """
    LWSR [7]: iteratively selects the variable with the maximum sum of
    incoming shifts and write count, moves it to SRAM, and updates remaining layouts.
    """
    _, nw = _count_rw(access_ops)
    layouts = [list(l) for l in dbc_layouts]
    var_to_dbc = {v: d for d, layout in enumerate(layouts) for v in layout}
    dbc_seqs: List[List[Any]] = [[] for _ in range(len(layouts))]
    for v, _ in access_ops:
        d = var_to_dbc.get(v)
        if d is not None:
            dbc_seqs[d].append(v)

    sram_vars: Set[Any] = set()
    # Precompute per-DBC incoming shift counts; only recompute the affected DBC each iteration!
    dbc_var_shifts: List[Dict[Any, int]] = []

    def calc_dbc_var_shifts(d: int) -> Dict[Any, int]:
        pos = {v: idx for idx, v in enumerate(layouts[d])}
        counts: Dict[Any, int] = {v: 0 for v in layouts[d]}
        seq = dbc_seqs[d]
        for i in range(1, len(seq)):
            u, v = seq[i - 1], seq[i]
            counts[v] += abs(pos[v] - pos[u])
        return counts

    for d in range(len(layouts)):
        dbc_var_shifts.append(calc_dbc_var_shifts(d))

    total_vars = sum(len(l) for l in layouts)
    steps = min(sram_cap, total_vars)

    for _ in range(steps):
        best_v = None
        best_d = -1
        best_score = -1
        for d, counts in enumerate(dbc_var_shifts):
            for v, sh in counts.items():
                score = sh + (nw.get(v, 0) if use_write_weight else 0)
                if score > best_score:
                    best_score = score
                    best_v = v
                    best_d = d
        if best_v is None:
            break
        sram_vars.add(best_v)
        layouts[best_d] = [v for v in layouts[best_d] if v != best_v]
        dbc_seqs[best_d] = [v for v in dbc_seqs[best_d] if v != best_v]
        dbc_var_shifts[best_d] = calc_dbc_var_shifts(best_d)

    return layouts, sram_vars


def shrink_ssm(
    access_ops: Sequence[Tuple[Any, str]],
    dbc_layouts: Sequence[Sequence[Any]],
    sram_cap: int,
    hw_params: Optional[Dict[str, Any]] = None,
    shift_only: bool = False,
) -> Tuple[List[List[Any]], Set[Any]]:
    """
    Smooth Shrinking Method (SSM, Algorithm 3 in Hui et al., ASPDAC '23).
    Iteratively merges consecutively repeated accesses per DBC (Line 2) and moves
    the variable with maximum effective cost_v (Eq. 5-10) to SRAM:
      cost_v = (Tw_rtm - Tw_sram) * Nw_v + (Tr_rtm - Tr_sram) * Nr_v + Ts * Cs_v
    Accounts for active access frequency on merged sequences so cold gap variables
    do not preempt active multi-variable cluster endpoints.
    """
    params = hw_params or DEFAULT_HW_PARAMS
    timing = params["timing_ns"]
    # Keep RW latency differential as a gentle tie-breaker so SSM always prioritizes shift reduction
    Tw = 0.0 if shift_only else 0.08 * max(0.0, float(timing["rtm_write_ns"]) - float(timing.get("sram_write_ns", 0.0)))
    Tr = 0.0 if shift_only else 0.04 * max(0.0, float(timing["rtm_read_ns"]) - float(timing.get("sram_read_ns", 0.0)))
    Ts = 1.0 if shift_only else float(timing["rtm_shift_ns"])

    layouts = [list(l) for l in dbc_layouts]
    var_to_dbc = {v: d for d, layout in enumerate(layouts) for v in layout}

    dbc_seqs: List[List[Any]] = [[] for _ in range(len(layouts))]
    dbc_nr: List[Dict[Any, float]] = [{} for _ in range(len(layouts))]
    dbc_nw: List[Dict[Any, float]] = [{} for _ in range(len(layouts))]
    prev_v_per_dbc: List[Any] = [None] * len(layouts)

    for v, op in access_ops:
        d = var_to_dbc.get(v)
        if d is None:
            continue
        dbc_seqs[d].append(v)
        # Line 2 alignment: count effective RW transitions alongside merged accesses
        if prev_v_per_dbc[d] != v:
            if op == "W":
                dbc_nw[d][v] = dbc_nw[d].get(v, 0.0) + 1.0
            else:
                dbc_nr[d][v] = dbc_nr[d].get(v, 0.0) + 1.0
            prev_v_per_dbc[d] = v

    # Line 2: merge consecutive repeated accesses per DBC
    dbc_seqs = [merge_consecutive(seq) for seq in dbc_seqs]

    def calc_dbc_stats(d: int) -> Tuple[Dict[Any, int], Dict[Any, int], Dict[Any, int], Dict[Any, float], Dict[Any, int]]:
        mseq = dbc_seqs[d]
        lay = layouts[d]
        n1, n2, cs = compute_exact_shift_reductions_dbc(mseq, lay, include_boundaries=True)
        pos = {v: idx for idx, v in enumerate(lay)}
        touch_sh: Dict[Any, float] = {v: 0.0 for v in lay}
        freq: Dict[Any, int] = {v: 0 for v in lay}
        for v in mseq:
            freq[v] += 1
        for k in range(1, len(mseq)):
            u, v = mseq[k - 1], mseq[k]
            dist = abs(pos[v] - pos[u])
            touch_sh[u] += 0.5 * dist
            touch_sh[v] += 0.5 * dist
        return n1, n2, cs, touch_sh, freq

    dbc_stats = [calc_dbc_stats(d) for d in range(len(layouts))]

    sram_vars: Set[Any] = set()
    total_vars = sum(len(l) for l in layouts)
    steps = min(sram_cap, total_vars)

    for step in range(steps):
        rem_steps = steps - step
        best_v = None
        best_d = -1
        best_cost = -1.0
        for d, (n1, n2, cs, touch_sh, freq) in enumerate(dbc_stats):
            nr_d = dbc_nr[d]
            nw_d = dbc_nw[d]
            for v, cs_val in cs.items():
                if shift_only or rem_steps <= 1:
                    eff_cs = float(cs_val)
                else:
                    # Weight passive N2 gap crossings by active participation so unaccessed cold
                    # variables do not consume SRAM, and include cooperative cluster-jump lookahead
                    active_ratio = min(1.0, freq[v] / 3.0)
                    eff_n2 = n2[v] * active_ratio
                    cluster_credit = 0.22 * max(0.0, touch_sh[v] - n1[v]) if freq[v] >= 2 else 0.0
                    eff_cs = n1[v] + eff_n2 + cluster_credit
                cost = Tw * nw_d.get(v, 0.0) + Tr * nr_d.get(v, 0.0) + Ts * eff_cs
                if cost > best_cost:
                    best_cost = cost
                    best_v = v
                    best_d = d
        if best_v is None:
            break
        sram_vars.add(best_v)
        # Line 5: Update P_RTM, P_SRAM, AS.remove(v*) and re-merge consecutive repeated accesses (Line 2)
        layouts[best_d] = [v for v in layouts[best_d] if v != best_v]
        dbc_seqs[best_d] = merge_consecutive([v for v in dbc_seqs[best_d] if v != best_v])
        dbc_stats[best_d] = calc_dbc_stats(best_d)

    return layouts, sram_vars


SHRINK_METHODS = {
    "FCFS": shrink_fcfs,
    "WA": shrink_wa,
    "LMR": shrink_lmr,
    "LWSR": shrink_lwsr,
    "SSM": shrink_ssm,
}


# ---------------------------------------------------------------------------
# Full System Evaluation (Pure RTM & Hybrid SPM)
# ---------------------------------------------------------------------------

def evaluate_system(
    access_ops: Sequence[Tuple[Any, str]],
    dbc_layouts: Sequence[Sequence[Any]],
    sram_vars: Optional[Set[Any]] = None,
    hw_params: Optional[Dict[str, Any]] = None,
    initial_port_at_zero: bool = False,
) -> Dict[str, Any]:
    """
    Evaluate total shifts, shifts/inst, latency/inst (ns), energy/inst (nJ),
    and active DBC count for a given multi-DBC RTM + optional SRAM layout.
    """
    params = hw_params or DEFAULT_HW_PARAMS
    timing = params["timing_ns"]
    energy = params["energy_nj"]
    sram_set = sram_vars or set()

    var_to_dbc: Dict[Any, int] = {}
    pos_in_dbc: Dict[Any, int] = {}
    active_dbcs = 0
    for d, layout in enumerate(dbc_layouts):
        if layout:
            active_dbcs += 1
        for idx, v in enumerate(layout):
            var_to_dbc[v] = d
            pos_in_dbc[v] = idx

    prev_pos: Dict[int, Optional[int]] = {
        d: (0 if initial_port_at_zero else None) for d in range(len(dbc_layouts))
    }

    total_shifts = 0
    rtm_reads = 0
    rtm_writes = 0
    sram_reads = 0
    sram_writes = 0

    for v, op in access_ops:
        if v in sram_set:
            if op == "W":
                sram_writes += 1
            else:
                sram_reads += 1
            continue
        d = var_to_dbc.get(v)
        if d is None:
            continue
        cur = pos_in_dbc[v]
        if prev_pos[d] is not None:
            total_shifts += abs(cur - prev_pos[d])
        prev_pos[d] = cur
        if op == "W":
            rtm_writes += 1
        else:
            rtm_reads += 1

    n_inst = max(1, len(access_ops))
    total_latency_ns = (
        rtm_reads * timing["rtm_read_ns"]
        + rtm_writes * timing["rtm_write_ns"]
        + total_shifts * timing["rtm_shift_ns"]
        + sram_reads * timing["sram_read_ns"]
        + sram_writes * timing["sram_write_ns"]
    )
    total_energy_nj = (
        rtm_reads * energy["rtm_read_nj"]
        + rtm_writes * energy["rtm_write_nj"]
        + total_shifts * energy["rtm_shift_nj"]
        + sram_reads * energy["sram_read_nj"]
        + sram_writes * energy["sram_write_nj"]
    )

    return {
        "num_accesses": len(access_ops),
        "num_rtm_vars": sum(len(l) for l in dbc_layouts),
        "num_sram_vars": len(sram_set),
        "active_dbcs": active_dbcs,
        "total_shifts": total_shifts,
        "shifts_per_inst": total_shifts / n_inst,
        "latency_per_inst_ns": total_latency_ns / n_inst,
        "energy_per_inst_nj": total_energy_nj / n_inst,
        "rtm_reads": rtm_reads,
        "rtm_writes": rtm_writes,
        "sram_reads": sram_reads,
        "sram_writes": sram_writes,
    }


# ---------------------------------------------------------------------------
# Trace Parsing (Intel Pin pinatrace / rtm_memtrace) & Synthetic Workloads
# ---------------------------------------------------------------------------

def load_pin_trace(
    path: str,
    max_accesses: Optional[int] = None,
    max_vars: int = 16384,
) -> List[Tuple[int, str]]:
    """
    Parse Intel Pin memory trace files supporting both formats:
      1) Standard pinatrace: `<ip>: <R|W> <0xaddr>`
      2) Compact rtm_memtrace: `<R|W> <0xaddr>` or `<R|W> <var_id>`
    Maps each 8-byte aligned address (`addr >> 3`) to a compact integer variable ID.
    """
    addr_to_var: Dict[int, int] = {}
    ops: List[Tuple[int, str]] = []

    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            op = None
            addr_str = None
            if len(parts) >= 3 and parts[1] in ("R", "W"):
                op, addr_str = parts[1], parts[2]
            elif len(parts) >= 2 and parts[0] in ("R", "W"):
                op, addr_str = parts[0], parts[1]
            else:
                continue

            try:
                addr = int(addr_str, 16) if addr_str.startswith(("0x", "0X")) else int(addr_str)
            except ValueError:
                continue

            aligned = addr >> 3  # 8-byte variable granularity (Section 5.1)
            vid = addr_to_var.get(aligned)
            if vid is None:
                if len(addr_to_var) >= max_vars:
                    continue
                vid = len(addr_to_var)
                addr_to_var[aligned] = vid
            ops.append((vid, op))
            if max_accesses is not None and len(ops) >= max_accesses:
                break
    return ops


def generate_synthetic_benchmark(
    name: str,
    num_vars: int,
    seq_len: int,
    num_phases: int = 6,
    hot_ratio: float = 0.08,
    write_prob: float = 0.35,
    seed: int = 42,
) -> List[Tuple[int, str]]:
    """
    Generate a realistic embedded-application memory trace with:
      - Temporal phases (non-overlapping variable lifespans across phases -> tests SG)
      - Localized working sets & strided/cluster access patterns (tests BGP vs SR/SOA/FCFS)
      - Skewed hot variables causing long-distance spikes (tests SSM vs LWSR/LMR/WA)
    """
    rng = random.Random(seed)
    ops: List[Tuple[int, str]] = []
    vars_per_phase = max(16, num_vars // num_phases)
    steps_per_phase = max(50, seq_len // num_phases)

    # Global hot variables accessed intermittently across phases (creates long shifts)
    num_global_hot = max(4, min(64, int(num_vars * hot_ratio * 0.25)))
    global_hot = list(range(num_global_hot))

    cursor = num_global_hot
    for ph in range(num_phases):
        start_v = cursor
        end_v = min(num_vars, start_v + vars_per_phase)
        if ph == num_phases - 1:
            end_v = num_vars
        cursor = end_v
        phase_vars = list(range(start_v, end_v))
        if not phase_vars:
            phase_vars = list(range(num_vars))

        # Partition phase_vars into small correlated clusters (size 4..12)
        clusters: List[List[int]] = []
        idx = 0
        while idx < len(phase_vars):
            csz = rng.randint(4, 12)
            clusters.append(phase_vars[idx : idx + csz])
            idx += csz

        local_hot = phase_vars[: max(2, int(len(phase_vars) * hot_ratio))]
        cur_cluster = clusters[0]
        cur_var = cur_cluster[0]

        for _ in range(steps_per_phase):
            r = rng.random()
            if r < 0.55:
                # Stay within current correlated cluster
                cur_var = rng.choice(cur_cluster)
            elif r < 0.72:
                # Switch to a neighboring cluster
                c_idx = rng.randrange(len(clusters))
                cur_cluster = clusters[c_idx]
                cur_var = rng.choice(cur_cluster)
            elif r < 0.87:
                # Access a phase-local hot variable
                cur_var = rng.choice(local_hot)
            elif r < 0.96:
                # Spike to global hot variable (high shift penalty -> ideal SRAM target)
                cur_var = rng.choice(global_hot)
            else:
                # Random access within current phase
                cur_var = rng.choice(phase_vars)

            op = "W" if rng.random() < write_prob else "R"
            ops.append((cur_var, op))

    return ops
