# 跨平台使用說明（macOS / Linux / Windows）

本目錄包含 ASPDAC '23 論文 _Optimizing Data Layout for Racetrack Memory in Embedded Systems_（[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）的完整實驗復現程式。

所有模擬器、驗證腳本與統一啟動器（`run_repro.py`）皆以 **純 Python 3 標準函式庫** 撰寫（零第三方套件相依），並已針對 **macOS、Linux、Windows** 處理路徑分隔符號、終端機編碼與容器換行符號（CRLF/LF）差異。

## 1. 系統需求

| 功能模組                                                           | 必要條件                                                 | 支援平台                                                               |
| :----------------------------------------------------------------- | :------------------------------------------------------- | :--------------------------------------------------------------------- |
| **論文範例驗證 & 模擬器實驗**（`verify` / `synthetic` / `traces`） | Python 3.8 以上（不需 `pip install` 任何套件）           | macOS（Apple Silicon / Intel）、Linux（x86-64 / ARM64）、Windows 10/11 |
| **真實 MiBench Trace 擷取**（`docker-build` / `docker-collect`）   | Docker Desktop（Mac / Windows）或 Docker Engine（Linux） | macOS（含 Apple Silicon 原生 ARM64）、Linux、Windows（WSL2 後端）      |

## 2. 各作業系統快速開始

請先開啟終端機並切換至 `repro` 所在目錄（或上層目錄皆可）。

### macOS（Terminal）與 Linux（Bash / Zsh）

```bash
# 1. 檢查本機環境與 Docker 狀態
python3 repro/run_repro.py check-env

# 2. 驗證論文 Figure 2 ~ Figure 5（應全部顯示 PASS）
python3 repro/run_repro.py verify

# 3. 執行合成基準測試並產出 CSV 與 SVG 圖表
python3 repro/run_repro.py synthetic --scale 0.25
```

### Windows 10 / 11（PowerShell 或命令提示字元 CMD）

Windows 建議使用 `py -3` 或 `python`（若尚未安裝，請從 [Python 官網](https://www.python.org/downloads/windows/) 安裝並勾選 _Add Python to PATH_）：

```powershell
# 1. 檢查本機環境與 Docker 狀態
py -3 repro\run_repro.py check-env

# 2. 驗證論文 Figure 2 ~ Figure 5（應全部顯示 PASS）
py -3 repro\run_repro.py verify

# 3. 執行合成基準測試並產出 CSV 與 SVG 圖表
py -3 repro\run_repro.py synthetic --scale 0.25
```

## 3. 擷取真實 MiBench Memory Trace（跨平台統一流程）

本專案預設採用開源且支援 **ARM64 與 x86-64 原生執行** 的 **Valgrind Lackey（`--tool=lackey --trace-mem=yes`）** 來擷取指令級記憶體讀寫 Trace（`R 0x...` / `W 0x...`），不需額外下載 Intel Pin，也不會遇到 Apple Silicon Rosetta 2 執行 Intel Pin 時的 `IsApp64Bit()` 斷言失敗問題。

### 一鍵建置、擷取與執行模擬

**macOS / Linux：**

```bash
# 1. 建置原生架構容器（自動安裝 Valgrind 與下載 MiBench）
python3 repro/run_repro.py docker-build
## 使用 Intel Pin 後端：
# python3 repro/run_repro.py docker-build --backend pin

# 2. 在容器內編譯 8 個 MiBench 程式並擷取記憶體存取 Trace 至 repro/traces/
python3 repro/run_repro.py docker-collect --max-accesses 200000
## 使用 Intel Pin 後端：
# python3 repro/run_repro.py docker-collect --backend pin --max-accesses 200000

# 3. 在本機將真實 Trace 餵入模擬器，產出 CSV 與 SVG 圖表至 repro/results_mibench/
python3 repro/run_repro.py traces
```

**Windows（PowerShell / CMD）：**

```powershell
py -3 repro\run_repro.py docker-build
py -3 repro\run_repro.py docker-collect --max-accesses 200000
py -3 repro\run_repro.py traces
```

> **調整 Trace 長度**：預設 `--max-accesses 200000` 可在數十秒內完成全部 8 個基準測試擷取；若要接近論文百萬級規模，可加上 `--max-accesses 2000000`。
>
> **選用 Intel Pin 後端（僅建議於原生 x86-64 Linux / Windows 主機使用）**：若你希望完全使用 Intel Pin，請將 Linux x86-64 版 Pin 存為 `repro/docker/pin-linux.tar.gz`，並於指令後加上 `--backend pin`（`docker-build --backend pin` 與 `docker-collect --backend pin`）。Apple Silicon Mac 因 Rosetta 2 與 Intel Pin 4.x 存在低階相容性限制，請直接使用預設的 `valgrind` 後端。

## 4. `run_repro.py` 指令一覽

| 子指令           | 常用參數                                                       | 說明                                                                |
| :--------------- | :------------------------------------------------------------- | :------------------------------------------------------------------ |
| `check-env`      | （無）                                                         | 檢查作業系統、CPU 架構、Python 與 Docker 狀態                       |
| `verify`         | （無）                                                         | 驗證論文 Figure 2、3、4、5 之精確 Shift 數、DBC 數與 Eq. 7–10 公式  |
| `synthetic`      | `--scale 0.25`、`--output-dir`、`--hw-params`                  | 執行內建 8 組合成基準測試（DS1~DS8），產出 Figure 6~8 的 CSV 與 SVG |
| `docker-build`   | `--backend valgrind\|pin`                                      | 建置 MiBench Trace 擷取映像檔（預設原生 `valgrind`）                |
| `docker-collect` | `--backend valgrind\|pin`、`--max-accesses 200000`             | 啟動容器編譯 MiBench 並擷取 8 份 `.trace` 檔至 `repro/traces/`      |
| `traces`         | `--trace-dir`、`--max-accesses`、`--output-dir`、`--hw-params` | 讀取指定目錄中的 `*.trace` 執行完整實驗                             |

## 5. 自訂硬體參數與輸出結果

- **硬體參數設定檔**：編輯 `repro/hw_params.json` 即可調整 DBC 數量（預設 32）、單 DBC 容量（預設 512 變數）、SRAM 容量（預設 256 變數），以及 RTM / SRAM 的讀寫移位延遲（ns）與能耗（nJ）。
- **輸出檔案**（預設位於 `repro/results_synthetic/` 或 `repro/results_mibench/`）：
  - `exp1_fig6_placement.csv` 與 `fig6_placement.svg`：Pure RTM 四種擺放演算法（FCFS / SOA / SR / BGP）比較
  - `exp2_fig7_shrinking.csv` 與 `fig7a_shrinking_shifts.svg`：Hybrid SPM 五種縮減演算法（FCFS / WA / LMR / LWSR / SSM）之 shifts、latency 與 energy 比較
  - `exp3_fig8_combined.csv` 與 `fig8_combined.svg`：AVG+BGP、SG+BGP、SG+BGP+SSM 之 shifts 與實際使用 DBC 數比較
