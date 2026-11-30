# 跨平台使用說明（Windows / macOS / Linux）

本目錄包含 ASPDAC '23 論文 _Optimizing Data Layout for Racetrack Memory in Embedded Systems_（[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3567854)）的完整實驗復現程式與 Docker 測試環境。

核心模擬器（`rtm_sim.py`）、論文範例驗證（`verify_paper_examples.py`）與統一啟動器（`run_repro.py`）僅使用 **Python 3 標準函式庫**；論文圖表繪製模組（`plot_paper_figures.py`）則使用 `matplotlib` 將所有標題、座標刻度、資料集標籤（`DS1~DS8`）與圖例轉為獨立向量 `<path>` 輸出，確保在無系統字型或嚴格檢視器中皆能完整清晰顯示（Docker 映像檔已內建完整繪圖套件）。

## 1. 系統需求

| 功能模組 | 必要條件 | 支援平台 |
| :--- | :--- | :--- |
| **論文範例驗證**（`verify`） | Python 3.8 以上（零第三方套件） | Windows 10/11、macOS（Apple Silicon / Intel）、Linux |
| **合成或現有 Trace 實驗與繪圖**（`synthetic` / `traces`） | Python 3.8 以上 + `matplotlib` | Windows 10/11、macOS、Linux |
| **容器一鍵擷取、模擬與繪圖**（`docker-build` / `docker-test`） | Docker Desktop 或 Docker Engine | Windows（WSL2）、macOS（ARM64 / x86-64）、Linux |

## 2. 各作業系統快速開始

### Windows 10 / 11（PowerShell 或 CMD）

```powershell
# 1. 檢查本機環境與 Docker 狀態
python repro\run_repro.py check-env

# 2. 驗證論文 Figure 2 ~ Figure 5（應全部顯示 PASS）
python repro\run_repro.py verify

# 3. 建置 Docker 映像檔並一鍵完成 Trace 擷取、實驗模擬與 SVG 產出
python repro\run_repro.py docker-build
python repro\run_repro.py docker-test
```

### macOS（Terminal）與 Linux（Bash / Zsh）

```bash
# 1. 檢查本機環境與 Docker 狀態
python3 repro/run_repro.py check-env

# 2. 驗證論文 Figure 2 ~ Figure 5（應全部顯示 PASS）
python3 repro/run_repro.py verify

# 3. 建置 Docker 映像檔並一鍵完成 Trace 擷取、實驗模擬與 SVG 產出
python3 repro/run_repro.py docker-build
python3 repro/run_repro.py docker-test
```

## 3. 追蹤後端與多階段 SPM Trace 設計

本專案預設使用支援 **x86-64 與 ARM64 原生執行** 的 **Valgrind Lackey（`--tool=lackey --trace-mem=yes`）**：

- **`DS1_fft` ~ `DS6_sha`（多階段管線工作負載）**：過濾動態連結器與共享函式庫重定位表（`0x04000000..0x049fffff`，對齊 `KnobMainImgOnly=1`），保留跨階段全域靜態變數，並將各執行階段之區域堆積／堆疊映射至獨立的 SPM 區段視窗（相異變數數 `2,598 ~ 3,877`），呈現真實的階段性非重疊生命週期。
- **`DS7_patricia` 與 `DS8_dijkstra`（高容量工作負載）**：執行 `patricia large.udp` 與 `dijkstra_large input.dat`（相異變數數 `11,472` 與 `10,506`），重現論文中變數規模超過半數容量時 `SG` 自然使用滿額 `32` 個 DBC 的特性。

> **選用 Intel Pin 後端（僅限原生 x86-64 Linux / Windows 主機）**：若欲改用 Intel Pin，請將 Linux x86-64 版 Pin 存為 `repro/docker/pin-linux.tar.gz`，並加上 `--backend pin`。

## 4. `run_repro.py` 指令一覽

| 子指令 | 常用參數 | 說明 |
| :--- | :--- | :--- |
| `check-env` | （無） | 檢查作業系統、CPU 架構、Python 與 Docker 狀態 |
| `verify` | （無） | 驗證論文 Figure 2、3、4、5 之精確 Shift 數、DBC 數與 Eq. 7–10 公式 |
| `synthetic` | `--scale 0.25`、`--output-dir`、`--hw-params` | 執行內建 8 組合成基準測試（DS1~DS8），產出 Figure 6~8 的 CSV 與 SVG |
| `docker-build` | `--backend valgrind\|pin` | 建置 MiBench Trace 擷取與 Matplotlib 繪圖映像檔（`rtm-asdac23-env`） |
| `docker-collect` | `--backend valgrind\|pin`、`--max-accesses 200000` | 啟動容器編譯 MiBench 並擷取 8 份 `.trace` 檔至 `repro/traces/` |
| `docker-test` | `--backend valgrind\|pin`、`--max-accesses 200000` | 於容器內一鍵執行 `verify`、Trace 擷取、三組實驗模擬與 SVG 輸出 |
| `traces` | `--trace-dir`、`--max-accesses`、`--output-dir`、`--hw-params` | 讀取指定目錄中的 `*.trace` 執行完整實驗並產出 CSV 與 SVG |

## 5. 硬體參數設定與輸出檔案（`repro/results_mibench/`）

- **硬體參數設定檔**：`repro/hw_params.json`（預設 `32` DBCs × `512` 變數/DBC = `16,384` 變數、SRAM `256` 變數；讀寫與移位延遲／能耗參數皆可自行校準）。
- **實測輸出檔案**：
  - `exp1_fig6_placement.csv` 與 `fig6_placement.svg`：Pure RTM 四種擺放演算法（`FCFS` / `SOA` / `SR` / `BGP`）比較（BGP 平均較 FCFS、SOA、SR 減少 **67.88% / 40.84% / 14.37%** shifts）。
  - `exp2_fig7_shrinking.csv` 與 `fig7_shrinking.svg`：Hybrid SPM 五種縮減演算法（`FCFS` / `WA` / `LMR` / `LWSR` / `SSM`）之 shifts、latency 與 energy 三子圖比較（SSM 在 8/8 資料集皆優於 LWSR，平均減少 **19.07%** shifts）。
  - `exp3_fig8_combined.csv` 與 `fig8_combined.svg`：`AVG+BGP`、`SG+BGP`、`SG+BGP+SSM` 之 shifts 與實際使用 `#DBCs` 雙軸比較（`DS1~DS6` 使用 **25~26** 個 DBC，`SG+BGP` 最高減少 **46.61%** shifts）。
