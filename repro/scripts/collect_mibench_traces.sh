#!/usr/bin/env bash
# Collect memory traces for the 8 MiBench benchmarks used in Hui et al. (ASPDAC '23):
#   fft, jpeg, susan, stringsearch, qsort, sha, patricia, dijkstra
# Run inside the rtm-asdac23-env x86-64 Linux container.
set -euo pipefail

PIN_ROOT="${PIN_ROOT:-/opt/pin}"
MIBENCH_DIR="${MIBENCH_DIR:-/opt/mibench}"
OUT_DIR="${OUT_DIR:-/workspace/traces}"
MAX_ACCESSES="${MAX_ACCESSES:-2800000}"

mkdir -p "${OUT_DIR}"

echo "[1/3] Building Intel PinTool (pinatrace fallback or custom rtm_memtrace)..."
PINTOOL_SO=""
if [[ -f "/workspace/pintool/rtm_memtrace.cpp" ]]; then
    mkdir -p "${PIN_ROOT}/source/tools/RtmMemTrace"
    cp /workspace/pintool/rtm_memtrace.cpp "${PIN_ROOT}/source/tools/RtmMemTrace/"
    cp "${PIN_ROOT}/source/tools/ManualExamples/makefile" "${PIN_ROOT}/source/tools/RtmMemTrace/"
    cp "${PIN_ROOT}/source/tools/ManualExamples/makefile.rules" "${PIN_ROOT}/source/tools/RtmMemTrace/"
    sed -i 's/TEST_TOOL_ROOTS := .*/TEST_TOOL_ROOTS := rtm_memtrace/' "${PIN_ROOT}/source/tools/RtmMemTrace/makefile.rules"
    make -C "${PIN_ROOT}/source/tools/RtmMemTrace" PIN_ROOT="${PIN_ROOT}" obj-intel64/rtm_memtrace.so
    PINTOOL_SO="${PIN_ROOT}/source/tools/RtmMemTrace/obj-intel64/rtm_memtrace.so"
else
    make -C "${PIN_ROOT}/source/tools/ManualExamples" PIN_ROOT="${PIN_ROOT}" obj-intel64/pinatrace.so
    PINTOOL_SO="${PIN_ROOT}/source/tools/ManualExamples/obj-intel64/pinatrace.so"
fi

echo "[2/3] Compiling the 8 MiBench applications..."
make -C "${MIBENCH_DIR}/telecomm/FFT" || true
make -C "${MIBENCH_DIR}/consumer/jpeg/jpeg-6a" || true
make -C "${MIBENCH_DIR}/automotive/susan" || true
make -C "${MIBENCH_DIR}/office/stringsearch" || true
make -C "${MIBENCH_DIR}/automotive/qsort" || true
make -C "${MIBENCH_DIR}/security/sha" || true
make -C "${MIBENCH_DIR}/network/patricia" || true
make -C "${MIBENCH_DIR}/network/dijkstra" || true

run_trace() {
    local label="$1"
    local workdir="$2"
    shift 2
    echo "  -> Tracing ${label}: $*"
    (
        cd "${workdir}"
        "${PIN_ROOT}/pin" -t "${PINTOOL_SO}" -o "${OUT_DIR}/${label}.trace" -max "${MAX_ACCESSES}" -- "$@"
    )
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

echo "Done! Traces saved in ${OUT_DIR}"
ls -lh "${OUT_DIR}"
