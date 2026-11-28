# 跨平台使用說明（macOS / Linux / Windows）

本目錄包含 ASPDAC '23 論文 *Optimizing Data Layout for Racetrack Memory in Embedded Systems*（[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）的完整實驗復現程式。

所有模擬器、驗證腳本與統一啟動器（`run_repro.py`）皆以 **純 Python 3 標準函式庫** 撰寫（零第三方套件相依），並已針對 **macOS、Linux、Windows** 處理路徑分隔符號、終端機編碼與容器換行符號（CRLF/LF）差異。

## 1. 系統需求

| 功能模組 | 必要條件 | 支援平台 |
| :--- | :--- | :--- |
| **論文範例驗證 & 模擬器實驗**（`verify` / `synthetic` / `traces`） | Python 3.8 以上（不需 `pip install` 任何套件） | macOS（Apple Silicon / Intel）、Linux（x86-64 / ARM64）、Windows 10/11 |
| **真實 MiBench Trace 擷取**（`docker-build` / `docker-collect`） | Docker Desktop（Mac / Windows）或 Docker Engine（Linux）+ Linux x86-64 版 [Intel Pin](https://www.intel.com/content/www/us/en/developer/articles/tool/pin-a-dynamic-binary-instrumentation-tool.html) | macOS（含 Apple Silicon）、Linux、Windows（WSL2 後端） |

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

Windows 建議使用 `py -3` 或 `python`（若尚未安裝，請從 [Python 官網](https://www.python.org/downloads/windows/) 安裝並勾選 *Add Python to PATH*）：

```powershell
# 1. 檢查本機環境與 Docker 狀態
py -3 repro\run_repro.py check-env

# 2. 驗證論文 Figure 2 ~ Figure 5（應全部顯示 PASS）
py -3 repro\run_repro.py verify

# 3. 執行合成基準測試並產出 CSV 與 SVG 圖表
py -3 repro\run_repro.py synthetic --scale 0.25
```

> 若執行 `synthetic --scale 1.0`，將會以論文完整規模（最高 16,384 變數、32 DBCs × 512 變數、SRAM 256 變數）進行模擬。

## 3. 擷取真實 MiBench Memory Trace（跨平台統一流程）

由於 [Intel Pin](https://en.wikipedia.org/wiki/Pin_(computer_program)) 僅支援 x86/x86-64 架構，本專案提供預先配置好的 `linux/amd64` Docker 容器，讓三種作業系統皆可用相同指令完成 Trace 擷取。

### 前置準備（各平台共通）
1. 安裝並啟動 Docker：
   - **macOS**：安裝 Docker Desktop，若為 Apple Silicon 請於 *Settings → General* 勾選 **Use Rosetta for x86_64/amd64 emulation on Apple Silicon**。
   - **Windows**：安裝 Docker Desktop 並啟用 **WSL 2 based engine**。
   - **Linux**：安裝 Docker Engine（若為 ARM64 Linux，請確認已啟用 `qemu-user-static` / `binfmt`）。
2. 前往 [Intel Pin 官方開發者頁面](https://www.intel.com/content/www/us/en/developer/articles/tool/pin-a-dynamic-binary-instrumentation-tool.html) 下載 **Linux x86-64** 版本壓縮檔（`.tar.gz`），重新命名並放置於：
   - macOS / Linux：`repro/docker/pin-linux.tar.gz`
   - Windows：`repro\docker\pin-linux.tar.gz`

### 一鍵建置、擷取與執行模擬

**macOS / Linux：**
```bash
# 建置 x86-64 容器（自動下載 MiBench 並安裝 Intel Pin）
python3 repro/run_repro.py docker-build

# 在容器內編譯 8 個 MiBench 程式並擷取記憶體存取 Trace 至 repro/traces/
python3 repro/run_repro.py docker-collect

# 在本機將真實 Trace 餵入模擬器，產出 CSV 與 SVG 圖表至 repro/results_mibench/
python3 repro/run_repro.py traces
```

**Windows（PowerShell / CMD）：**
```powershell
py -3 repro\run_repro.py docker-build
py -3 repro\run_repro.py docker-collect
py -3 repro\run_repro.py traces
```

> **也支援 Docker Compose**：若偏好手動操作，可在 `repro/docker/` 下執行 `docker compose run --rm pin-env` 直接進入容器互動式終端機。容器內已自動透過 `dos2unix` 處理 Windows 換行符號，不會出現 `\r` 語法錯誤。

### Linux x86-64 原生免 Docker 選項
若你的機器本身是 **x86-64 Linux**，也可直接在本機解壓縮 Intel Pin 與 clone [MiBench](https://github.com/embecosm/mibench)，並指定環境變數直接執行腳本：

```bash
PIN_ROOT=/path/to/pin MIBENCH_DIR=/path/to/mibench OUT_DIR="$(pwd)/repro/traces" \
  bash repro/scripts/collect_mibench_traces.sh
python3 repro/run_repro.py traces
```

## 4. `run_repro.py` 指令一覽

| 子指令 | 常用參數 | 說明 |
| :--- | :--- | :--- |
| `check-env` | （無） | 檢查作業系統、CPU 架構、Python、Docker 與 `pin-linux.tar.gz` 狀態 |
| `verify` | （無） | 驗證論文 Figure 2、3、4、5 之精確 Shift 數、DBC 數與 Eq. 7–10 公式 |
| `synthetic` | `--scale 0.25`、`--output-dir`、`--hw-params` | 執行內建 8 組合成基準測試（DS1~DS8），產出 Figure 6~8 的 CSV 與 SVG |
| `docker-build` | （無） | 建置 `rtm-asdac23-env`（`linux/amd64`）映像檔 |
| `docker-collect` | `--max-accesses 2800000` | 啟動容器編譯 MiBench 並擷取 8 份 `.trace` 檔至 `repro/traces/` |
| `traces` | `--trace-dir`、`--max-accesses`、`--output-dir`、`--hw-params` | 讀取指定目錄中的 `*.trace`（相容 `pinatrace` 與 `rtm_memtrace`）執行完整實驗 |

## 5. 自訂硬體參數與輸出結果

- **硬體參數設定檔**：編輯 `repro/hw_params.json` 即可調整 DBC 數量（預設 32）、單 DBC 容量（預設 512 變數）、SRAM 容量（預設 256 變數），以及 RTM / SRAM 的讀寫移位延遲（ns）與能耗（nJ）。
- **輸出檔案**（預設位於 `repro/results_synthetic/` 或 `repro/results_mibench/`）：
  - `exp1_fig6_placement.csv` 與 `fig6_placement.svg`：Pure RTM 四種擺放演算法（FCFS / SOA / SR / BGP）比較
  - `exp2_fig7_shrinking.csv` 與 `fig7a_shrinking_shifts.svg`：Hybrid SPM 五種縮減演算法（FCFS / WA / LMR / LWSR / SSM）之 shifts、latency 與 energy 比較
  - `exp3_fig8_combined.csv` 與 `fig8_combined.svg`：AVG+BGP、SG+BGP、SG+BGP+SSM 之 shifts 與實際使用 DBC 數比較

> SVG 圖表可直接在任何瀏覽器（Chrome、Safari、Edge、Firefox）或 VS Code 中開啟檢視，無須安裝 matplotlib。
