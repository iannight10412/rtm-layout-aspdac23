/*
 * Lightweight Intel PinTool for ASPDAC '23 RTM Data Layout Reproduction.
 * Records main-executable memory read/write accesses in compact format:
 *   R 0x<hex_address>
 *   W 0x<hex_address>
 *
 * Build inside Intel Pin (x86-64 Linux):
 *   make PIN_ROOT=/opt/pin obj-intel64/rtm_memtrace.so
 * Run:
 *   /opt/pin/pin -t obj-intel64/rtm_memtrace.so -o DS1_fft.trace -max 3000000 -- ./fft 4 4096
 */

#include <cstdio>
#include <cstdlib>
#include "pin.H"

static FILE* trace_fp = nullptr;
static UINT64 access_count = 0;
static UINT64 max_accesses = 3000000;

KNOB<std::string> KnobOutputFile(KNOB_MODE_WRITEONCE, "pintool", "o", "rtm_mem.trace",
                                 "Output memory trace file path");
KNOB<UINT64> KnobMaxAccesses(KNOB_MODE_WRITEONCE, "pintool", "max", "3000000",
                             "Maximum number of memory accesses to record (0 = unlimited)");
KNOB<BOOL> KnobMainImgOnly(KNOB_MODE_WRITEONCE, "pintool", "main-only", "1",
                           "Instrument only the main executable image (skip shared libs)");

static VOID RecordMemRead(VOID* addr) {
    if (max_accesses > 0 && access_count >= max_accesses) {
        PIN_ExitApplication(0);
    }
    fprintf(trace_fp, "R %p\n", addr);
    access_count++;
}

static VOID RecordMemWrite(VOID* addr) {
    if (max_accesses > 0 && access_count >= max_accesses) {
        PIN_ExitApplication(0);
    }
    fprintf(trace_fp, "W %p\n", addr);
    access_count++;
}

static VOID Instruction(INS ins, VOID* v) {
    if (KnobMainImgOnly.Value()) {
        RTN rtn = INS_Rtn(ins);
        if (RTN_Valid(rtn)) {
            SEC sec = RTN_Sec(rtn);
            if (SEC_Valid(sec)) {
                IMG img = SEC_Img(sec);
                if (IMG_Valid(img) && !IMG_IsMainExecutable(img)) {
                    return;
                }
            }
        }
    }

    UINT32 memOperands = INS_MemoryOperandCount(ins);
    for (UINT32 memOp = 0; memOp < memOperands; memOp++) {
        if (INS_MemoryOperandIsRead(ins, memOp)) {
            INS_InsertPredicatedCall(ins, IPOINT_BEFORE, (AFUNPTR)RecordMemRead,
                                     IARG_MEMORYOP_EA, memOp, IARG_END);
        }
        if (INS_MemoryOperandIsWritten(ins, memOp)) {
            INS_InsertPredicatedCall(ins, IPOINT_BEFORE, (AFUNPTR)RecordMemWrite,
                                     IARG_MEMORYOP_EA, memOp, IARG_END);
        }
    }
}

static VOID Fini(INT32 code, VOID* v) {
    if (trace_fp) {
        fprintf(trace_fp, "#eof total_accesses=%llu\n", (unsigned long long)access_count);
        fclose(trace_fp);
    }
}

int main(int argc, char* argv[]) {
    PIN_InitSymbols();
    if (PIN_Init(argc, argv)) {
        fprintf(stderr, "PIN_Init failed.\n");
        return 1;
    }
    max_accesses = KnobMaxAccesses.Value();
    trace_fp = fopen(KnobOutputFile.Value().c_str(), "w");
    if (!trace_fp) {
        fprintf(stderr, "Failed to open output file: %s\n", KnobOutputFile.Value().c_str());
        return 1;
    }

    INS_AddInstrumentFunction(Instruction, 0);
    PIN_AddFiniFunction(Fini, 0);
    PIN_StartProgram();
    return 0;
}
