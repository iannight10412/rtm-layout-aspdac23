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
    "rm -f dijkstra_small *.o && gcc -O2 -fcommon -w dijkstra_small.c -o dijkstra_small -lm"

run_trace_valgrind() {
    local label="$1"
    local workdir="$2"
    shift 2
    local out_file="${OUT_DIR}/${label}.trace"
    echo "  -> Tracing ${label} (valgrind): $*"
    if [[ ! -x "${workdir}/$1" ]]; then
        echo "     [WARN] Binary not found or not executable: ${workdir}/$1" >&2
        return 1
    fi
    (
        cd "${workdir}"
        python3 - "${out_file}" "${MAX_ACCESSES}" "$@" <<'PYEOF'
import os
import subprocess
import sys

out_path = sys.argv[1]
max_acc = int(sys.argv[2])
target_cmd = sys.argv[3:]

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
with open(out_path, "w", encoding="utf-8") as fout:
    assert proc.stderr is not None
    for line in proc.stderr:
        # Lackey format: " L 1fff000120,8" / " S ..." / " M ..." (skip "I " instruction fetches)
        if len(line) < 4 or line[0] != " ":
            continue
        op = line[1]
        if op not in ("L", "S", "M") or line[2] != " ":
            continue
        comma = line.find(",", 3)
        addr_hex = line[3:comma].strip() if comma != -1 else line[3:].strip()
        if not addr_hex:
            continue
        if op == "L":
            fout.write(f"R 0x{addr_hex}\n")
            count += 1
        elif op == "S":
            fout.write(f"W 0x{addr_hex}\n")
            count += 1
        else:  # Modify = Read + Write
            fout.write(f"R 0x{addr_hex}\n")
            count += 1
            if max_acc == 0 or count < max_acc:
                fout.write(f"W 0x{addr_hex}\n")
                count += 1
        if max_acc > 0 and count >= max_acc:
            proc.terminate()
            break
    fout.write(f"#eof total_accesses={count}\n")

try:
    proc.wait(timeout=5)
except subprocess.TimeoutExpired:
    proc.kill()
    proc.wait()

print(f"     captured {count} memory accesses -> {out_path}")
PYEOF
    )
}

run_trace_pin() {
    local label="$1"
    local workdir="$2"
    shift 2
    local out_file="${OUT_DIR}/${label}.trace"
    echo "  -> Tracing ${label} (pin): $*"
    if [[ ! -x "${workdir}/$1" ]]; then
        echo "     [WARN] Binary not found or not executable: ${workdir}/$1" >&2
        return 1
    fi
    (
        cd "${workdir}"
        "${PIN_ROOT}/pin" -t "${PINTOOL_SO}" -o "${out_file}" -max "${MAX_ACCESSES}" -- "$@" >/dev/null
    )
}

run_trace() {
    if [[ "${TRACER_BACKEND}" == "pin" ]]; then
        run_trace_pin "$@"
    else
        run_trace_valgrind "$@"
    fi
}

echo "[3/3] Collecting memory traces into ${OUT_DIR}..."
run_trace "DS1_fft"          "${MIBENCH_DIR}/telecomm/FFT"            ./fft 4 4096
run_trace "DS2_jpeg"         "${MIBENCH_DIR}/consumer/jpeg/jpeg-6a"   ./cjpeg -dct int -progressive -opt -outfile /tmp/out.jpg ../input_small.ppm
run_trace "DS3_susan"        "${MIBENCH_DIR}/automotive/susan"        ./susan input_small.pgm /tmp/out_s.pgm -s
run_trace "DS4_stringsearch" "${MIBENCH_DIR}/office/stringsearch"     ./search_small
run_trace "DS5_qsort"        "${MIBENCH_DIR}/automotive/qsort"        ./qsort_small input_small.dat
run_trace "DS6_sha"          "${MIBENCH_DIR}/security/sha"            ./sha input_small.asc
run_trace "DS7_patricia"     "${MIBENCH_DIR}/network/patricia"        ./patricia small.udp
run_trace "DS8_dijkstra"     "${MIBENCH_DIR}/network/dijkstra"        ./dijkstra_small input.dat

echo ""
echo "Done! Traces saved in ${OUT_DIR}:"
ls -lh "${OUT_DIR}"
