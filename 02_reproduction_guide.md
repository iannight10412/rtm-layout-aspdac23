# 論文實驗復現指南：環境架設、實驗方法與預期結果

本文件針對 Peng Hui 等人發表於 ASPDAC '23 之論文 _Optimizing Data Layout for Racetrack Memory in Embedded Systems_（[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)），提供跨平台（macOS、Linux、Windows）的實驗環境架設、記憶體追蹤擷取、模擬器執行流程與實測結果對照。

## 1. 專案檔案結構總覽

```text
rtm-layout-aspdac23/
├── .gitignore                        # 忽略大型 .trace、Intel Pin 壓縮檔、論文 PDF、合成暫存與快取
├── .gitattributes                    # 統一跨平台 LF 換行符號（避免 Windows 執行容器腳本報錯）
├── 3566097.3567854.pdf               # 原始論文 PDF
├── 01_paper_report.md                # 論文深度解析報告（含實測復現數據對照）
├── 02_reproduction_guide.md          # 本文件：環境架設、實驗方法與預期/實測結果
└── repro/
    ├── README.md                     # macOS / Linux / Windows 跨平台快速操作手冊
    ├── run_repro.py                  # 跨平台統一命令列啟動器（推薦入口）
    ├── rtm_sim.py                    # 核心模擬器與全部演算法（Pure Python 零相依）
    ├── verify_paper_examples.py      # 論文 Figure 2~5 數值精確驗證腳本
    ├── run_experiments.py            # Figure 6~8 批次實驗執行腳本
    ├── plot_paper_figures.py         # 論文風格 SVG 繪圖模組（Figure 6, 7(a)(b)(c), 8）
    ├── hw_params.json                # RTM / SRAM 硬體容量、延遲與能耗設定檔
    ├── pintool/
    │   └── rtm_memtrace.cpp          # 選用：客製化 Intel PinTool（x86-64 Linux 專用）
    ├── docker/
    │   ├── Dockerfile                # 預設：原生跨平台 Ubuntu 22.04 + Valgrind + MiBench
    │   ├── Dockerfile.pin            # 選用：x86-64 Intel Pin + MiBench 容器
    │   └── docker-compose.yml        # Docker Compose 跨平台設定
    ├── scripts/
    │   └── collect_mibench_traces.sh # 編譯 8 個 MiBench 並擷取記憶體存取 Trace
    ├── traces/                       # 真實 MiBench .trace 檔（已加入 .gitignore 不上傳）
    └── results_mibench/              # 已產出之真實 MiBench CSV 數據與論文樣式 SVG 圖表
```

## 2. 模擬環境架設（macOS / Linux / Windows 跨平台）

### 2.1 雙階段架構與追蹤後端設計

| 階段                                   | 任務內容                                                                                                                  | 執行環境                                 | 說明                                                                                                                                                                      |
| :------------------------------------- | :------------------------------------------------------------------------------------------------------------------------ | :--------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **階段 A：演算法模擬與繪圖**           | `verify`、`synthetic`、`traces`、`plot_paper_figures.py`                                                                  | **macOS / Linux / Windows 本機原生執行** | 全程使用 Python 3 標準函式庫撰寫（零第三方套件），直接產出 CSV 與論文風格 SVG 圖表。                                                                                      |
| **階段 B：MiBench Trace 擷取（預設）** | 使用 **Valgrind Lackey**（`--tool=lackey --trace-mem=yes`）擷取 [MiBench](https://github.com/embecosm/mibench) 記憶體讀寫 | **Docker（原生架構）**                   | 原生支援 Apple Silicon (`arm64`)、Intel Mac、Linux 與 Windows，不需額外下載專有軟體，且避開 Apple Silicon Rosetta 2 執行 Intel Pin 4.x 時 `IsApp64Bit()` 斷言失敗的問題。 |
| **階段 B（選用）：Intel Pin 後端**     | 使用 [Intel Pin](<https://en.wikipedia.org/wiki/Pin_(computer_program)>) + `rtm_memtrace.cpp`                             | **原生 x86-64 Linux / Windows Docker**   | 需自行下載 Linux x86-64 版 Pin 存為 `repro/docker/pin-linux.tar.gz`，並加上 `--backend pin`。                                                                             |

### 2.2 一鍵操作步驟

以下指令在 macOS / Linux 使用 `python3`，Windows（PowerShell / CMD）改用 `py -3`：

```bash
# 1. 檢查作業系統、Python 與 Docker 狀態
python3 repro/run_repro.py check-env

# 2. 驗證論文 Figure 2 ~ Figure 5（全部應輸出 PASS）
python3 repro/run_repro.py verify

# 3. 建置原生架構容器（自動安裝 Valgrind 與下載 MiBench）
python3 repro/run_repro.py docker-build

# 4. 在容器內編譯 8 個 MiBench 程式並擷取真實 Trace 至 repro/traces/
python3 repro/run_repro.py docker-collect --max-accesses 200000

# 5. 執行論文實驗（Figure 6~8），輸出 CSV 與論文樣式 SVG 至 repro/results_mibench/
python3 repro/run_repro.py traces
```

> 若只想在尚未建置容器前快速測試流程，可執行 `python3 repro/run_repro.py synthetic --scale 0.25` 使用合成測試資料驗證；若已調整過 CSV 或繪圖樣式，可單獨執行 `python3 repro/plot_paper_figures.py repro/results_mibench` 瞬間重繪圖表。

### 2.3 實作過程已解決的環境相容問題

- **MiBench 預編譯舊執行檔**：`embecosm/mibench` 內含早期非 64-bit 預編譯執行檔，`collect_mibench_traces.sh` 會在編譯前強制清除舊執行檔與 `.o` 檔並以原生 `gcc -O2 -fcommon -w` 重編。
- **Ubuntu 22.04 缺少 `<rpc/rpc.h>`**：`DS7_patricia` 的 `patricia_test.c` 引用了已從 glibc 移除的舊標頭檔，腳本已在編譯前自動移除該行，8 個 MiBench 程式皆可正常編譯。
- **Docker Desktop Valgrind 啟動卡頓**：腳本自動設定 `ulimit -n 1024` 避免預設高檔案描述符上限造成 Valgrind 啟動緩慢，並以 `dos2unix` 處理 Windows CRLF 換行符號。

## 3. 實驗方法與模擬器實作細節

### 3.1 Trace 前處理與硬體參數（`repro/hw_params.json`）

- **8-byte 變數映射**：將 `R 0x<addr>` / `W 0x<addr>` 位址右移 3 bits（`addr >> 3`）對應為離散變數編號 $v \in V$（對應論文 Section 5.1 每變數 8 bytes）。
- **硬體容量設定（完全對齊論文）**：32 個 DBC × 64 條 tape × 512 bits/tape（每 DBC 512 變數、總計 16,384 變數 = 128 KB）；Hybrid SPM 含 2,048 bytes SRAM（256 變數）。
- **延遲與能耗設定**：原論文未公開 $T_r, T_w, T_s, E_r, E_w, E_s$ 數值表，因此全數外置於 [repro/hw_params.json](repro/hw_params.json)，可依 NVSim / DESTINY 數據隨時校準。

### 3.2 四組實驗設計與加速實作

- **Exp 0（`verify_paper_examples.py`）**：精確核對論文 Figure 2、3、4、5。
- **Exp 1（Figure 6）**：Pure RTM 比較 `FCFS`、`SOA`、`SR`、`BGP`。
- **Exp 2（Figure 7）**：Hybrid SPM 比較 `FCFS`（無 SRAM）、`WA`、`LMR`、`LWSR`、`SSM` 之 shifts、latency (ns) 與 energy (nJ)。
- **Exp 3（Figure 8）**：比較 `AVG+BGP`、`SG+BGP`、`SG+BGP+SSM` 之 shifts 與實際使用之 `#DBCs`。
- **演算法效能優化**：BGP/SR 採用增量權重維護 $O(|V|^2)$；SSM 每輪僅對受影響的單一 DBC 做單次線性掃描 $O(|AS|)$ 累計 $N1_v$，並以**差分陣列（Difference Array）**於 $O(|AS| + |V|)$ 精確求得所有變數之 $N2_v$（Eq. 7–10）。

## 4. 驗收標準與本專案實測結果（`repro/results_mibench/`）

### 4.1 論文範例精確驗收（全部 PASS）

- **Figure 2**：FCFS = 53、SR = 53、BGP = 46 shifts（起始存取埠於 `0x0`）。
- **Figure 3**：Fill = 64 shifts / 2 DBCs、Average = 37 shifts / 4 DBCs、SG = 31 shifts / 3 DBCs（分組與論文完全相同）。
- **Figure 4**：Original = 25、LWSR（移出 `g`）= 22、SSM（移出 `j`）= 19 shifts。
- **Figure 5**：Original = 11、移除 `c` 後 = 6 shifts；$N1_c = 3, N2_c = 2, Cs_c = 5$，與暴力法 Eq. 6 逐變數核對 100% 一致。

### 4.2 真實 MiBench 8 程式實測結果對照（Docker `rtm-asdac23-env`，200k 存取上限）

| 指標                  | 對照組                 | 論文報告數值 | 本專案實測結果 | 產出圖表                                                       |
| :-------------------- | :--------------------- | :----------: | :------------: | :------------------------------------------------------------- |
| **Pure RTM Shifts**   | BGP vs. FCFS           |    60.47%    |   **67.88%**   | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Pure RTM Shifts**   | BGP vs. SOA            |    51.48%    |   **40.84%**   | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Pure RTM Shifts**   | BGP vs. SR             |    17.64%    |   **14.37%**   | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Hybrid SPM Shifts** | SSM vs. FCFS           |    91.10%    |   **91.95%**   | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Hybrid SPM Shifts** | SSM vs. WA             |    78.61%    |   **70.42%**   | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Hybrid SPM Shifts** | SSM vs. LMR            |    30.26%    |   **25.21%**   | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Hybrid SPM Shifts** | SSM vs. LWSR           |    22.12%    |   **19.07%**   | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **SG Grouping**       | SG+BGP vs. AVG+BGP     | 最高 36.87%  | **最高 46.61%（平均 20.09%）** | [fig8_combined.svg](repro/results_mibench/fig8_combined.svg)   |
| **Combined Shifts**   | SG+BGP+SSM vs. AVG+BGP |     最佳     |   **81.44%**   | [fig8_combined.svg](repro/results_mibench/fig8_combined.svg)   |

- **關於 Figure 8 的 `#DBCs`**：`DS1–DS6` 透過多階段非重疊生命週期分組，將實際使用的 DBC 數量由預設 32 個降至 **25–26** 個（`[25, 26, 26, 26, 26, 25]`），且 `SG+BGP` 移位數顯著低於 `AVG+BGP`；`DS7_patricia`（11,472 變數）與 `DS8_dijkstra`（10,506 變數）因變數規模超過總容量 16,384 的一半，依演算法設計自然退化為 **32** 個 DBC，與原論文 Figure 8 完全一致。
