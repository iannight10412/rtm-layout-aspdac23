#!/usr/bin/env python3
"""
Cross-platform CLI launcher for ASPDAC '23 RTM Data Layout Reproduction.
Works identically on macOS (Apple Silicon / Intel), Linux (x86-64 / ARM64),
and Windows (PowerShell / CMD / WSL2) using Python 3 standard library only.

Usage:
  python3 repro/run_repro.py check-env
  python3 repro/run_repro.py verify
  python3 repro/run_repro.py synthetic [--scale 0.25] [--output-dir ...]
  python3 repro/run_repro.py docker-build [--backend valgrind|pin]
  python3 repro/run_repro.py docker-collect [--backend valgrind|pin] [--max-accesses 200000]
  python3 repro/run_repro.py traces [--trace-dir ...] [--output-dir ...]
"""

import argparse
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import List


REPRO_DIR = Path(__file__).resolve().parent
DOCKER_DIR = REPRO_DIR / "docker"
TRACES_DIR = REPRO_DIR / "traces"
PINTOOL_DIR = REPRO_DIR / "pintool"
SCRIPTS_DIR = REPRO_DIR / "scripts"
IMAGE_NAME = "rtm-asdac23-env"


def _setup_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _run_cmd(cmd: List[str], cwd: Path = REPRO_DIR) -> int:
    print(f"[CMD] {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(cwd))
    return proc.returncode


def cmd_check_env(_args: argparse.Namespace) -> int:
    sys_name = platform.system()
    machine = platform.machine()
    py_ver = platform.python_version()
    docker_bin = shutil.which("docker")
    pin_tar = DOCKER_DIR / "pin-linux.tar.gz"

    print("=== Cross-Platform Environment Diagnostics ===")
    print(f"OS            : {sys_name} ({platform.release()})")
    print(f"Architecture  : {machine}")
    print(f"Python        : {py_ver} ({sys.executable})")
    print(f"Repro Dir     : {REPRO_DIR}")
    print(f"Docker CLI    : {docker_bin if docker_bin else 'NOT FOUND'}")
    print(f"Intel Pin pkg : {'FOUND' if pin_tar.exists() else 'OPTIONAL/NOT PRESENT'} ({pin_tar})")

    if docker_bin:
        res = subprocess.run([docker_bin, "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"Docker Daemon : {'RUNNING' if res.returncode == 0 else 'NOT RUNNING / NO PERMISSION'}")

    print("\n--- Recommendations ---")
    print("1. Pure Python simulator (`verify`, `synthetic`, `traces`) works natively on this machine.")
    print("2. Default Docker trace backend (`valgrind`) runs NATIVELY on macOS (Apple Silicon & Intel),")
    print("   Linux (x86-64 & ARM64), and Windows without requiring Intel Pin or Rosetta 2.")
    if sys_name == "Linux" and machine.lower() in ("x86_64", "amd64"):
        print("3. Native x86-64 Linux detected: optional `--backend pin` is also supported.")
    else:
        print("3. Note: Intel Pin (`--backend pin`) is only reliable on native x86-64 Linux/Windows;")
        print("   on Apple Silicon Macs, always use the default `--backend valgrind`.")
    return 0


def cmd_verify(_args: argparse.Namespace) -> int:
    return _run_cmd([sys.executable, str(REPRO_DIR / "verify_paper_examples.py")])


def cmd_synthetic(args: argparse.Namespace) -> int:
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (REPRO_DIR / "results_synthetic")
    cmd = [
        sys.executable,
        str(REPRO_DIR / "run_experiments.py"),
        "--synthetic",
        "--scale",
        str(args.scale),
        "--output-dir",
        str(out_dir),
    ]
    if args.hw_params:
        cmd.extend(["--hw-params", str(Path(args.hw_params).resolve())])
    return _run_cmd(cmd)


def cmd_traces(args: argparse.Namespace) -> int:
    trace_dir = Path(args.trace_dir).resolve() if args.trace_dir else TRACES_DIR
    out_dir = Path(args.output_dir).resolve() if args.output_dir else (REPRO_DIR / "results_mibench")
    if not trace_dir.exists() or not list(trace_dir.glob("*.trace")):
        print(f"[ERROR] No *.trace files found in: {trace_dir}", file=sys.stderr)
        print("Run `docker-collect` first or specify `--trace-dir <path>`.", file=sys.stderr)
        return 1
    cmd = [
        sys.executable,
        str(REPRO_DIR / "run_experiments.py"),
        "--trace-dir",
        str(trace_dir),
        "--output-dir",
        str(out_dir),
    ]
    if args.max_accesses is not None:
        cmd.extend(["--max-accesses", str(args.max_accesses)])
    if args.hw_params:
        cmd.extend(["--hw-params", str(Path(args.hw_params).resolve())])
    return _run_cmd(cmd)


def cmd_docker_build(args: argparse.Namespace) -> int:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        print("[ERROR] `docker` not found in PATH. Please install Docker Desktop / Docker Engine.", file=sys.stderr)
        return 1
    if args.backend == "pin":
        pin_tar = DOCKER_DIR / "pin-linux.tar.gz"
        if not pin_tar.exists():
            print(f"[ERROR] Missing Intel Pin archive: {pin_tar}", file=sys.stderr)
            print("Download Linux x86-64 Intel Pin tar.gz from Intel Developer Zone and place it there.", file=sys.stderr)
            return 1
        return _run_cmd(
            [
                docker_bin,
                "build",
                "--platform",
                "linux/amd64",
                "-t",
                f"{IMAGE_NAME}-pin",
                "-f",
                str(DOCKER_DIR / "Dockerfile.pin"),
                str(REPRO_DIR),
            ],
            cwd=REPRO_DIR,
        )

    # Default: native-architecture Valgrind Lackey image (works on Apple Silicon, Intel Mac, Linux, Windows)
    return _run_cmd(
        [
            docker_bin,
            "build",
            "-t",
            IMAGE_NAME,
            "-f",
            str(DOCKER_DIR / "Dockerfile"),
            str(REPRO_DIR),
        ],
        cwd=REPRO_DIR,
    )


def cmd_docker_collect(args: argparse.Namespace) -> int:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        print("[ERROR] `docker` not found in PATH.", file=sys.stderr)
        return 1
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    # Normalize CRLF inside container before executing bash script (critical for Windows hosts)
    inner_cmd = (
        "cp /workspace/scripts/collect_mibench_traces.sh /tmp/collect.sh && "
        "dos2unix -q /tmp/collect.sh && "
        f"TRACER_BACKEND={args.backend} MAX_ACCESSES={args.max_accesses} bash /tmp/collect.sh"
    )
    img = f"{IMAGE_NAME}-pin" if args.backend == "pin" else IMAGE_NAME
    cmd = [docker_bin, "run", "--rm"]
    if args.backend == "pin":
        cmd.extend(["--platform", "linux/amd64"])
    cmd.extend(
        [
            "-v",
            f"{TRACES_DIR}:/workspace/traces",
            "-v",
            f"{PINTOOL_DIR}:/workspace/pintool:ro",
            "-v",
            f"{SCRIPTS_DIR}:/workspace/scripts:ro",
            img,
            "bash",
            "-c",
            inner_cmd,
        ]
    )
    return _run_cmd(cmd, cwd=REPRO_DIR)


def cmd_docker_test(args: argparse.Namespace) -> int:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        print("[ERROR] `docker` not found in PATH.", file=sys.stderr)
        return 1
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    inner_cmd = (
        "python3 /workspace/verify_paper_examples.py && "
        "cp /workspace/scripts/collect_mibench_traces.sh /tmp/collect.sh && "
        "dos2unix -q /tmp/collect.sh && "
        f"TRACER_BACKEND={args.backend} MAX_ACCESSES={args.max_accesses} bash /tmp/collect.sh && "
        "python3 /workspace/run_experiments.py --trace-dir /workspace/traces --output-dir /workspace/results_mibench"
    )
    img = f"{IMAGE_NAME}-pin" if args.backend == "pin" else IMAGE_NAME
    cmd = [docker_bin, "run", "--rm"]
    if args.backend == "pin":
        cmd.extend(["--platform", "linux/amd64"])
    cmd.extend(["-v", f"{REPRO_DIR}:/workspace", img, "bash", "-c", inner_cmd])
    return _run_cmd(cmd, cwd=REPRO_DIR)


def main() -> None:
    _setup_stdout()
    parser = argparse.ArgumentParser(
        description="Cross-platform launcher (macOS / Linux / Windows) for ASPDAC '23 RTM Reproduction"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_env = sub.add_parser("check-env", help="Check OS, Python, Docker, and tracer setup")
    p_env.set_defaults(func=cmd_check_env)

    p_ver = sub.add_parser("verify", help="Verify paper Figures 2, 3, 4, and 5 exact numbers")
    p_ver.set_defaults(func=cmd_verify)

    p_syn = sub.add_parser("synthetic", help="Run synthetic DS1..DS8 experiments (Figures 6-8)")
    p_syn.add_argument("--scale", type=float, default=0.25, help="Scale factor 0.05..1.0 (default: 0.25)")
    p_syn.add_argument("--hw-params", type=str, default=None, help="Optional custom hw_params.json path")
    p_syn.add_argument("--output-dir", type=str, default=None, help="Output directory for CSV/SVG results")
    p_syn.set_defaults(func=cmd_synthetic)

    p_tr = sub.add_parser("traces", help="Run experiments on real *.trace files")
    p_tr.add_argument("--trace-dir", type=str, default=None, help="Directory with *.trace files (default: repro/traces)")
    p_tr.add_argument("--max-accesses", type=int, default=None, help="Optional max accesses per trace")
    p_tr.add_argument("--hw-params", type=str, default=None, help="Optional custom hw_params.json path")
    p_tr.add_argument("--output-dir", type=str, default=None, help="Output directory for CSV/SVG results")
    p_tr.set_defaults(func=cmd_traces)

    p_db = sub.add_parser("docker-build", help="Build MiBench trace-collection Docker image (default: native Valgrind)")
    p_db.add_argument("--backend", choices=["valgrind", "pin"], default="valgrind", help="Tracer backend (default: valgrind)")
    p_db.set_defaults(func=cmd_docker_build)

    p_dc = sub.add_parser("docker-collect", help="Run container to compile MiBench and collect 8 traces")
    p_dc.add_argument("--backend", choices=["valgrind", "pin"], default="valgrind", help="Tracer backend (default: valgrind)")
    p_dc.add_argument("--max-accesses", type=int, default=200000, help="Max memory accesses per benchmark (default: 200000)")
    p_dc.set_defaults(func=cmd_docker_collect)

    p_dt = sub.add_parser("docker-test", help="Run full verification, trace collection, and experiments inside Docker")
    p_dt.add_argument("--backend", choices=["valgrind", "pin"], default="valgrind", help="Tracer backend (default: valgrind)")
    p_dt.add_argument("--max-accesses", type=int, default=200000, help="Max memory accesses per benchmark (default: 200000)")
    p_dt.set_defaults(func=cmd_docker_test)

    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
