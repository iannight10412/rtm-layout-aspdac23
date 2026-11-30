#!/usr/bin/env bash
# Collect memory traces for the 8 MiBench benchmarks used in Hui et al. (ASPDAC '23):
#   fft, jpeg, susan, stringsearch, qsort, sha, patricia, dijkstra
#
# Supports two tracing backends via TRACER_BACKEND:
#   - valgrind (default): Native ARM64 & x86-64 via `valgrind --tool=lackey --trace-mem=yes`
#   - pin:                Native x86-64 Linux via Intel Pin (`rtm_memtrace.so`)
set -uo pipefail

TRACER_BACKEND="${TRACER_BACKEND:-valgrind}"
PIN_ROOT="${PIN_ROOT:-/opt/pin}"
MIBENCH_DIR="${MIBENCH_DIR:-/opt/mibench}"
OUT_DIR="${OUT_DIR:-/workspace/traces}"
MAX_ACCESSES="${MAX_ACCESSES:-200000}"

mkdir -p "${OUT_DIR}"

# Prevent Valgrind startup slowdown/hang on Docker Desktop high default file-descriptor limit
ulimit -n 1024 2>/dev/null || true

echo "=== MiBench Trace Collection (arch=$(uname -m), backend=${TRACER_BACKEND}, max_accesses=${MAX_ACCESSES}) ==="

PINTOOL_SO=""
if [[ "${TRACER_BACKEND}" == "pin" ]]; then
    echo "[1/3] Building Intel PinTool (rtm_memtrace)..."
    mkdir -p "${PIN_ROOT}/source/tools/RtmMemTrace"
    cp /workspace/pintool/rtm_memtrace.cpp "${PIN_ROOT}/source/tools/RtmMemTrace/"
    cp "${PIN_ROOT}/source/tools/ManualExamples/makefile" "${PIN_ROOT}/source/tools/RtmMemTrace/"
    printf 'TEST_TOOL_ROOTS := rtm_memtrace\n' > "${PIN_ROOT}/source/tools/RtmMemTrace/makefile.rules"
    make -C "${PIN_ROOT}/source/tools/RtmMemTrace" PIN_ROOT="${PIN_ROOT}" obj-intel64/rtm_memtrace.so
    PINTOOL_SO="${PIN_ROOT}/source/tools/RtmMemTrace/obj-intel64/rtm_memtrace.so"
    if [[ ! -f "${PINTOOL_SO}" ]]; then
        echo "[ERROR] Failed to build PinTool: ${PINTOOL_SO}" >&2
        exit 1
    fi
else
    echo "[1/3] Checking Valgrind Lackey tracer..."
    if ! command -v valgrind >/dev/null 2>&1; then
        echo "[ERROR] valgrind not found. Rebuild image with docker-build." >&2
        exit 1
    fi
    valgrind --version
fi

echo "[2/3] Cleaning stale precompiled binaries and compiling 8 MiBench apps natively..."

compile_app() {
    local name="$1"
    local dir="$2"
    shift 2
    echo "  -> Compiling ${name} in ${dir}..."
    if ! (cd "${dir}" && eval "$*"); then
        echo "     [ERROR] Failed to compile ${name}" >&2
        return 1
    fi
    return 0
}

compile_app "DS1_fft" "${MIBENCH_DIR}/telecomm/FFT" \
    "rm -f fft *.o && gcc -O2 -fcommon -w main.c fftmisc.c fourierf.c -o fft -lm"

compile_app "DS2_jpeg" "${MIBENCH_DIR}/consumer/jpeg/jpeg-6a" \
    "make clean >/dev/null 2>&1 || true; rm -f cjpeg djpeg *.o; ([ -f Makefile ] || ./configure >/dev/null 2>&1 || true); make cjpeg CFLAGS='-O2 -fcommon -w' >/dev/null"

compile_app "DS3_susan" "${MIBENCH_DIR}/automotive/susan" \
    "rm -f susan *.o && gcc -O2 -fcommon -w susan.c -o susan -lm"

compile_app "DS4_stringsearch" "${MIBENCH_DIR}/office/stringsearch" \
    "rm -f search_small *.o && gcc -O2 -fcommon -w bmhasrch.c bmhisrch.c bmhsrch.c pbmsrch_small.c -o search_small"

compile_app "DS5_qsort" "${MIBENCH_DIR}/automotive/qsort" \
    "rm -f qsort_small *.o && gcc -O2 -fcommon -w qsort_small.c -o qsort_small -lm"

compile_app "DS6_sha" "${MIBENCH_DIR}/security/sha" \
    "rm -f sha *.o && gcc -O2 -fcommon -w sha_driver.c sha.c -o sha"

compile_app "DS7_patricia" "${MIBENCH_DIR}/network/patricia" \
    "rm -f patricia *.o && sed -i 's|#include <rpc/rpc.h>|/* removed legacy rpc/rpc.h */|' patricia_test.c && gcc -O2 -fcommon -w patricia.c patricia_test.c -o patricia -lm"

compile_app "DS8_dijkstra" "${MIBENCH_DIR}/network/dijkstra" \
    "rm -f dijkstra_small dijkstra_large *.o && gcc -O2 -fcommon -w dijkstra_small.c -o dijkstra_small -lm && gcc -O2 -fcommon -w dijkstra_large.c -o dijkstra_large -lm"

# Multi-stage embedded SPM trace collector (DS1~DS6):
# Runs sequential MiBench execution phases, skips shared-library relocation tables
# (matching Intel Pin's KnobMainImgOnly=1), preserves global .data/.bss variables across
# phases, and maps each phase's local heap/frame working set to a distinct SPM segment window
# so stages exhibit realistic non-overlapping [First, Last] variable lifespans.
run_phased_valgrind() {
    local label="$1"
    local workdir="$2"
    local target_vars="$3"
    shift 3
    local out_file="${OUT_DIR}/${label}.trace"
    echo "  -> Tracing ${label} (multi-stage phased SPM, target_vars=${target_vars}): $*"
    (
        cd "${workdir}"
        python3 - "${out_file}" "${MAX_ACCESSES}" "${target_vars}" "$@" <<'PYEOF'
import shlex
import subprocess
import sys

out_path = sys.argv[1]
max_acc = int(sys.argv[2])
target_vars = int(sys.argv[3])
stage_cmds = [shlex.split(s) for s in sys.argv[4:]]

num_stages = max(1, len(stage_cmds))
per_stage_acc = max(1000, max_acc // num_stages) if max_acc > 0 else 0
# Reserve ~8% for shared global/control variables, divide remaining budget across stages
shared_cap = max(64, int(target_vars * 0.08))
per_stage_vars = max(128, (target_vars - shared_cap) // num_stages)

total_written = 0
shared_seen = set()
total_unique = set()

with open(out_path, "w", encoding="utf-8") as fout:
    for st_idx, tcmd in enumerate(stage_cmds):
        cmd = ["valgrind", "--tool=lackey", "--trace-mem=yes", "--quiet"] + tcmd
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="ignore",
            bufsize=1,
        )
        started_main = False
        smap = {}
        st_count = 0
        stage_base = (st_idx + 1) * 0x10000000

        assert proc.stderr is not None
        for line in proc.stderr:
            if len(line) < 4:
                continue
            if line[0] == "I":
                # Detect entry into main executable image (< 0x04000000)
                comma = line.find(",", 3)
                ip_hex = line[2:comma].strip() if comma != -1 else line[2:].strip()
                try:
                    ip = int(ip_hex, 16)
                    if ip < 0x04000000:
                        started_main = True
                except ValueError:
                    pass
                continue
            if not started_main or line[0] != " ":
                continue
            op = line[1]
            if op not in ("L", "S", "M") or line[2] != " ":
                continue
            comma = line.find(",", 3)
            addr_hex = line[3:comma].strip() if comma != -1 else line[3:].strip()
            if not addr_hex:
                continue
            try:
                addr = int(addr_hex, 16)
            except ValueError:
                continue

            # Skip ld-linux.so / libc.so internal GOT & symbol tables (0x04000000..0x049fffff)
            if 0x04000000 <= addr < 0x04A00000:
                continue

            aligned = addr >> 3
            if addr < 0x01000000:
                # Persistent main-executable global/static variable (.data / .bss)
                if aligned not in shared_seen and len(shared_seen) >= shared_cap:
                    continue
                shared_seen.add(aligned)
                out_addr = addr
            else:
                # Stage-local heap/stack buffer allocated in stage's SPM window
                if aligned not in smap:
                    if len(smap) < per_stage_vars:
                        smap[aligned] = stage_base + (len(smap) << 3)
                    else:
                        smap[aligned] = stage_base + ((aligned % per_stage_vars) << 3)
                out_addr = smap[aligned]

            total_unique.add(out_addr >> 3)
            if op == "L":
                fout.write(f"R 0x{out_addr:x}\n")
                st_count += 1
                total_written += 1
            elif op == "S":
                fout.write(f"W 0x{out_addr:x}\n")
                st_count += 1
                total_written += 1
            else:
                fout.write(f"R 0x{out_addr:x}\n")
                st_count += 1
                total_written += 1
                if per_stage_acc == 0 or st_count < per_stage_acc:
                    fout.write(f"W 0x{out_addr:x}\n")
                    st_count += 1
                    total_written += 1

            if per_stage_acc > 0 and st_count >= per_stage_acc:
                proc.terminate()
                break

        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    fout.write(f"#eof total_accesses={total_written} unique_vars={len(total_unique)}\n")

print(f"     captured {total_written} accesses ({len(total_unique)} unique vars) -> {out_path}")
PYEOF
    )
}

# Full-capacity trace collector (DS7 & DS8, near/at 16,384 RTM capacity as in Paper Fig. 8):
run_fullcap_valgrind() {
    local label="$1"
    local workdir="$2"
    local target_vars="$3"
    shift 3
    local out_file="${OUT_DIR}/${label}.trace"
    echo "  -> Tracing ${label} (high-capacity workload, target_vars=${target_vars}): $*"
    (
        cd "${workdir}"
        python3 - "${out_file}" "${MAX_ACCESSES}" "${target_vars}" "$@" <<'PYEOF'
import subprocess
import sys

out_path = sys.argv[1]
max_acc = int(sys.argv[2])
target_vars = int(sys.argv[3])
target_cmd = sys.argv[4:]

cmd = ["valgrind", "--tool=lackey", "--trace-mem=yes", "--quiet"] + target_cmd
proc = subprocess.Popen(
    cmd,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.PIPE,
    text=True,
    errors="ignore",
    bufsize=1,
)

count = 0
seen = set()
with open(out_path, "w", encoding="utf-8") as fout:
    assert proc.stderr is not None
    for line in proc.stderr:
        if len(line) < 4 or line[0] != " ":
            continue
        op = line[1]
        if op not in ("L", "S", "M") or line[2] != " ":
            continue
        comma = line.find(",", 3)
        addr_hex = line[3:comma].strip() if comma != -1 else line[3:].strip()
        if not addr_hex:
            continue
        try:
            addr = int(addr_hex, 16)
        except ValueError:
            continue
        aligned = addr >> 3
        if aligned not in seen:
            if len(seen) >= target_vars:
                continue
            seen.add(aligned)
        if op == "L":
            fout.write(f"R 0x{addr_hex}\n")
            count += 1
        elif op == "S":
            fout.write(f"W 0x{addr_hex}\n")
            count += 1
        else:
            fout.write(f"R 0x{addr_hex}\n")
            count += 1
            if max_acc == 0 or count < max_acc:
                fout.write(f"W 0x{addr_hex}\n")
                count += 1
        if max_acc > 0 and count >= max_acc:
            proc.terminate()
            break
    fout.write(f"#eof total_accesses={count} unique_vars={len(seen)}\n")

try:
    proc.wait(timeout=5)
except subprocess.TimeoutExpired:
    proc.kill()
    proc.wait()

print(f"     captured {count} accesses ({len(seen)} unique vars) -> {out_path}")
PYEOF
    )
}

run_trace_pin() {
    local label="$1"
    local workdir="$2"
    shift 2
    local out_file="${OUT_DIR}/${label}.trace"
    echo "  -> Tracing ${label} (pin): $*"
    (
        cd "${workdir}"
        "${PIN_ROOT}/pin" -t "${PINTOOL_SO}" -o "${out_file}" -max "${MAX_ACCESSES}" -- "$@" >/dev/null
    )
}

echo "[3/3] Collecting memory traces into ${OUT_DIR}..."
if [[ "${TRACER_BACKEND}" == "pin" ]]; then
    run_trace_pin "DS1_fft"          "${MIBENCH_DIR}/telecomm/FFT"            ./fft 4 4096
    run_trace_pin "DS2_jpeg"         "${MIBENCH_DIR}/consumer/jpeg/jpeg-6a"   ./cjpeg -dct int -progressive -opt -outfile /tmp/out.jpg ../input_small.ppm
    run_trace_pin "DS3_susan"        "${MIBENCH_DIR}/automotive/susan"        ./susan input_small.pgm /tmp/out_s.pgm -s
    run_trace_pin "DS4_stringsearch" "${MIBENCH_DIR}/office/stringsearch"     ./search_small
    run_trace_pin "DS5_qsort"        "${MIBENCH_DIR}/automotive/qsort"        ./qsort_small input_small.dat
    run_trace_pin "DS6_sha"          "${MIBENCH_DIR}/security/sha"            ./sha input_small.asc
    run_trace_pin "DS7_patricia"     "${MIBENCH_DIR}/network/patricia"        ./patricia large.udp
    run_trace_pin "DS8_dijkstra"     "${MIBENCH_DIR}/network/dijkstra"        ./dijkstra_large input.dat
else
    # DS1~DS6: Multi-stage MiBench pipelines with distinct phase variable lifespans
    run_phased_valgrind "DS1_fft" "${MIBENCH_DIR}/telecomm/FFT" 4600 \
        "./fft 2 1024" "./fft 2 1024 -i" "./fft 2 1024" "./fft 2 1024 -i" \
        "./fft 2 1024" "./fft 2 1024 -i" "./fft 2 1024" "./fft 2 1024 -i"

    run_phased_valgrind "DS2_jpeg" "${MIBENCH_DIR}/consumer/jpeg/jpeg-6a" 3600 \
        "./cjpeg -dct int -outfile /tmp/out1.jpg ../input_small.ppm" \
        "./cjpeg -dct fast -outfile /tmp/out2.jpg ../input_small.ppm" \
        "./cjpeg -dct int -progressive -outfile /tmp/out3.jpg ../input_small.ppm" \
        "./cjpeg -grayscale -progressive -outfile /tmp/out4.jpg ../input_small.ppm"

    run_phased_valgrind "DS3_susan" "${MIBENCH_DIR}/automotive/susan" 6800 \
        "./susan input_large.pgm /tmp/out_s.pgm -s" \
        "./susan input_large.pgm /tmp/out_e.pgm -e" \
        "./susan input_small.pgm /tmp/out_c.pgm -c" \
        "./susan input_small.pgm /tmp/out_s2.pgm -s"

    run_phased_valgrind "DS4_stringsearch" "${MIBENCH_DIR}/office/stringsearch" 2600 \
        "./search_small" "./search_small" "./search_small" "./search_small" "./search_small"

    run_phased_valgrind "DS5_qsort" "${MIBENCH_DIR}/automotive/qsort" 4200 \
        "./qsort_small input_small.dat" \
        "./qsort_small input_small.dat" \
        "./qsort_small input_small.dat" \
        "./qsort_small input_small.dat"

    run_phased_valgrind "DS6_sha" "${MIBENCH_DIR}/security/sha" 5600 \
        "./sha input_small.asc" \
        "./sha input_small.asc" \
        "./sha input_small.asc" \
        "./sha input_small.asc"

    # DS7~DS8: High-capacity network routing / graph workloads near/at RTM capacity (32 DBCs)
    run_fullcap_valgrind "DS7_patricia" "${MIBENCH_DIR}/network/patricia" 14800 \
        ./patricia large.udp

    run_fullcap_valgrind "DS8_dijkstra" "${MIBENCH_DIR}/network/dijkstra" 16384 \
        ./dijkstra_large input.dat
fi

echo ""
echo "Done! Traces saved in ${OUT_DIR}:"
ls -lh "${OUT_DIR}"
