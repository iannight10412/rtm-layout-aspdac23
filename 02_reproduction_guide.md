# 論文實驗復現指南：環境架設、實驗方法與預期結果

本文件針對 Peng Hui 等人發表於 ASPDAC '23 之論文 *Optimizing Data Layout for Racetrack Memory in Embedded Systems*（[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)），提供從零開始的實驗環境架設、記憶體追蹤（Memory Trace）擷取、模擬器執行方法與預期結果驗收標準。

---

## 1. 檔案結構與復現專案總覽

本資料夾已為您建立完整的可執行復現程式碼與腳本：

```text
/Users/sun92122/Documents/SS/final/
├── 3566097.3567854.pdf               # 原始論文 PDF
├── 01_paper_report.md                # 論文深度解析報告
├── 02_reproduction_guide.md          # 本文件：環境架設、實驗方法與預期結果
└── repro/
    ├── rtm_sim.py                    # 核心模擬器與全部演算法（Pure Python 零相依）
    ├── verify_paper_examples.py      # 論文 Figure 2~5 數值精確驗證腳本
    ├── run_experiments.py            # Figure 6~8 完整實驗批次執行與 CSV/SVG 產出腳本
    ├── hw_params.json                # RTM / SRAM 硬體容量、延遲與能耗設定檔
    ├── pintool/
    │   └── rtm_memtrace.cpp          # 客製化 Intel PinTool（輸出 8B 對齊變數 R/W 追蹤）
    ├── docker/
    │   └── Dockerfile                # x86-64 Ubuntu + MiBench + Intel Pin 建置環境
    └── scripts/
        └── collect_mibench_traces.sh # 在容器內編譯 MiBench 並以 Intel Pin 擷取 Trace
```

---

## 2. 模擬環境架設

### 2.1 本機架構分析（重要：Apple Silicon macOS 注意事項）
您的本機為 **Apple Silicon (`arm64`) macOS**（內建 Python 3.9.6）。復現本論文分為兩個階段，環境需求如下：

| 階段 | 任務內容 | 執行平台建議 | 說明 |
| :--- | :--- | :--- | :--- |
| **階段 A：演算法模擬與驗證** | 執行 `rtm_sim.py`、`verify_paper_examples.py`、`run_experiments.py` | **本機 macOS 直接執行** | 全程使用 Python 3 標準函式庫撰寫，不需安裝任何第三方套件即可執行並產出 CSV 與 SVG 圖表。 |
| **階段 B：真實 MiBench Trace 擷取** | 使用 [Intel Pin](https://en.wikipedia.org/wiki/Pin_(computer_program)) 對 [MiBench](https://github.com/embecosm/mibench) 進行動態二進位插樁 | **Docker (`--platform linux/amd64`) 或 x86-64 Linux 主機** | Intel Pin 僅支援 IA-32 / x86-64 架構（[參考比較](https://blog.talosintelligence.com/dynamic-binary-instrumentation-dbi-with-dynamorio/)），無法原生在 `arm64` macOS 執行；可透過 Docker Desktop 搭配 Rosetta/x86-64 模擬或遠端 Linux x86-64 伺服器完成。 |

### 2.2 階段 A：本機快速驗證（零安裝）
直接在終端機切換至本目錄即可執行：

```bash
cd /Users/sun92122/Documents/SS/final

# 1. 驗證論文 Figure 2, 3, 4, 5 的每一個數值範例
python3 repro/verify_paper_examples.py

# 2. 使用內建合成基準測試（模擬 DS1~DS8 規模與局部性特徵）執行 Figure 6~8 實驗
python3 repro/run_experiments.py --synthetic --output-dir repro/results_synthetic
```

### 2.3 階段 B：完整重現論文 Trace 擷取環境（Docker + Intel Pin + MiBench）

1. **安裝 Docker Desktop for Mac**（並於設定中啟用 *Use Rosetta for x86_64/amd64 emulation on Apple Silicon* 以大幅加速）。
2. **下載 Intel Pin（Linux x86-64 版本）**：
   - 前往 [Intel Pin 官方開發者頁面](https://www.intel.com/content/www/us/en/developer/articles/tool/pin-a-dynamic-binary-instrumentation-tool.html) 下載最新 Linux `tar.gz` 套件（例如 `pin-external-3.31-...-gcc-linux.tar.gz`），放置於 `repro/docker/` 目錄下並命名為 `pin-linux.tar.gz`。
3. **建置並啟動 x86-64 容器**：
   ```bash
   cd /Users/sun92122/Documents/SS/final/repro
   docker build --platform linux/amd64 -t rtm-asdac23-env -f docker/Dockerfile .
   docker run --platform linux/amd64 -it --rm \
     -v "$(pwd)/traces:/workspace/traces" \
     -v "$(pwd)/pintool:/workspace/pintool" \
     -v "$(pwd)/scripts:/workspace/scripts" \
     rtm-asdac23-env bash
   ```
4. **在容器內擷取 8 個 MiBench 程式的記憶體存取 Trace**：
   ```bash
   bash /workspace/scripts/collect_mibench_traces.sh
   ```
   完成後，`repro/traces/` 會產出 `DS1_fft.trace` ~ `DS8_dijkstra.trace`。
5. **將真實 Trace 餵入本機模擬器**：
   ```bash
   cd /Users/sun92122/Documents/SS/final
   python3 repro/run_experiments.py --trace-dir repro/traces --output-dir repro/results_mibench
   ```

> **替代方案（若不使用 Intel Pin）**：在 Linux ARM64 或本機上，亦可使用開源的 [DynamoRIO](https://blog.talosintelligence.com/dynamic-binary-instrumentation-dbi-with-dynamorio/)（`drcachesim` / `memtrace` client）或 Valgrind (`--tool=lackey --trace-mem=yes`) 輸出記憶體讀寫位址，只要轉換為 `R <hex_addr>` / `W <hex_addr>` 格式，即可直接被 `repro/rtm_sim.py` 讀取。

---

## 3. 實驗方法與模擬器實作細節

### 3.1 資料前處理：從 Memory Trace 到變數存取序列
論文假設每個變數大小為 **8 bytes（64 bits）**。從 Intel Pin 擷取到的原始記憶體存取紀錄（如 `pinatrace` 格式 `<ip>: R 0x7fff...` 或 `<ip>: W 0x7fff...`）經由以下步驟轉換：
1. **8-byte 對齊映射**：將實體/虛擬位址右移 3 bits（`var_id = addr >> 3`），映射為離散變數編號 $v \in V$。
2. **存取序列建構**：保留每次存取的 `(var_id, op)`，其中 `op` 為 `'R'`（讀）或 `'W'`（寫）。
3. **容量對齊**：針對單一實驗，過濾或擷取變數集合大小介於 2,000 ~ 16,384（不超過 32 DBCs × 512 vars = 16,384）之區段。

### 3.2 模擬器硬體參數配置（`repro/hw_params.json`）
- **架構參數（完全對應論文 Section 5.1）**：
  - `num_dbcs = 32`
  - `tapes_per_dbc = 64`（8 bytes / variable）
  - `domains_per_tape = 512`（512 variables / DBC，總容量 16,384 variables = 128 KB）
  - `sram_capacity_vars = 256`（2,048 bytes = 2 KB）
- **延遲與能耗參數（可自訂校準）**：
  - 由於原論文未列出 $T_r, T_w, T_s, E_r, E_w, E_s$ 數值表，`hw_params.json` 內建一組符合嵌入式 RTM/SRAM 典型比例的預設參數（RTM 讀/寫/移位延遲與能耗、SRAM 讀/寫延遲與能耗），您可依據 NVSim / DESTINY 模擬結果或參考文獻 [7][12] 隨時修改該 JSON 檔而不必改動程式碼。

### 3.3 四組對照實驗設計

| 實驗編號 | 對應論文圖表 | 測試架構 | 比較演算法 | 核心評估指標 |
| :--- | :---: | :--- | :--- | :--- |
| **Exp 0** | Figure 2, 3, 4, 5 | 玩具範例 | FCFS / SR / BGP / Fill / AVG / SG / LWSR / SSM | 精確 Shift 數、#DBCs、$N1_v, N2_v$（100% 一致性驗收） |
| **Exp 1** | Figure 6 | Pure RTM（多 DBC 預設 AVG 分組或單 DBC） | `FCFS`, `SOA`, `SR`, `BGP` | Shifts per instruction（越低越好） |
| **Exp 2** | Figure 7 | Hybrid SPM（SRAM 256 vars + RTM） | `FCFS`（無 SRAM）, `WA`, `LMR`, `LWSR`, `SSM` | Shifts/inst、Latency/inst (ns)、Energy/inst (nJ) |
| **Exp 3** | Figure 8 | Multi-DBC + Hybrid SPM 漸進組合 | `AVG+BGP`, `SG+BGP`, `SG+BGP+SSM` | Shifts/inst 與實際使用之 **#DBCs** |

### 3.4 演算法效能加速實作（針對百萬級 Trace）
論文的存取序列最長達 **2,718,666** 筆，若直接以暴力法實作 SSM（Algorithm 3），256 次迭代會花費數小時。`repro/rtm_sim.py` 採用了與論文數學式 **100% 等價** 的快速演算法：
- **BGP / SR**：增量維護每個未擺放變數對已擺放集合的權重和 `w(v, R)`，並僅在加入新變數 $v^*$ 時更新其鄰居權重，將複雜度降至 $O(|V|^2)$。
- **SSM（Eq. 7–10）**：
  - 每次迭代只需對當前序列 `AS` 做 **1 次線性掃描 $O(|AS|)$**：
    - 針對每個位置 $i$ 的變數 $v = AS_i$，直接計算並累加其三元組貢獻 $t_{AS_i} + [t_{AS_i} = 0]$ 至 `N1[v]`（並精確計入序列首尾端點貢獻）。
    - 針對每對相鄰存取 $(u, w)$（設位置 $p_1 = \min(\text{Pos}_u, \text{Pos}_w)$、$p_2 = \max(\text{Pos}_u, \text{Pos}_w)$），凡是位置嚴格介於 $(p_1, p_2)$ 之間的變數 $v$ 其 $N2_v$ 皆加 1。我們利用**差分陣列（Difference Array）** `diff[p1 + 1] += 1; diff[p2] -= 1`，掃描結束後做一次前綴和即可在 $O(|AS| + |V|)$ 時間內精確得到所有變數的 $N2_v$！

---

## 4. 預期結果與驗收標準

### 4.1 階段一：論文範例精確驗收（`verify_paper_examples.py`）
執行後所有斷言（assertions）必須全部 `PASS`：
- **Figure 2**：FCFS = **53** shifts、SR = **53** shifts、BGP = **46** shifts（起始埠位於 `0x0`）。
- **Figure 3**：Fill = **64** shifts / **2** DBCs、Average = **37** shifts / **4** DBCs、SG = **31** shifts / **3** DBCs。
- **Figure 4**：Original = **25** shifts、LWSR（移出 `g`）= **22** shifts、SSM（移出 `j`）= **19** shifts。
- **Figure 5**：Original = **11** shifts、移除 `c` 後 = **6** shifts，公式計算 $N1_c = 3, N2_c = 2, Cs_c = 5 = 11 - 6$。

### 4.2 階段二：基準測試預期趨勢與參考區間（Figure 6 ~ 8）
復現 MiBench 8 個程式（`fft, jpeg, susan, stringsearch, qsort, sha, patricia, dijkstra`）時，預期應觀察到以下定性排序與定量改善幅度：

1. **Pure RTM 資料擺放（Figure 6）**：
   - 嚴格排序趨勢：`BGP < SR < SOA < FCFS`（極少數低變數程式如 DS1 差距較小，DS4~DS8 差距顯著放大）。
   - 預期平均改善幅度：BGP 較 FCFS 降低約 **55%~65%**（論文 60.47%）、較 SOA 降低約 **45%~55%**（論文 51.48%）、較 SR 降低約 **12%~22%**（論文 17.64%）。
2. **Hybrid SPM 縮減策略（Figure 7）**：
   - 嚴格排序趨勢：`SSM < LWSR < LMR < WA < FCFS`。
   - 預期平均改善幅度（Shifts）：SSM 較 FCFS 降低約 **85%~95%**（論文 91.10%）、較 WA 降低約 **70%~85%**（論文 78.61%）、較 LMR 降低約 **25%~35%**（論文 30.26%）、較 LWSR 降低約 **15%~25%**（論文 22.12%）。
   - 延遲與能耗將隨 Shift 大幅下降而呈現同步縮減（較 LWSR 約降 8%~10%）。
3. **多 DBC 分組與漸進組合（Figure 8）**：
   - 嚴格排序趨勢：`SG+BGP+SSM < SG+BGP <= AVG+BGP`。
   - **#DBCs 節省**：變數數顯著小於 16,384 的程式（如 DS1~DS6）應可將 DBC 使用數壓低至 **23~30** 個；變數數接近或達滿載的程式（如 DS7、DS8）則會退化為 **32** 個 DBC，且 `SG+BGP` 的 shifts 會趨近於 `AVG+BGP`。
   - 單一程式 `SG+BGP` 較 `AVG+BGP` 的最高 Shift 降幅預期可達 **25%~37%**（論文最高 36.87%）。

### 4.3 復現差異排查建議
若您的實測數字與論文百分比有 5%~10% 差異，通常源自以下三個可控因素：
1. **編譯器版本與最佳化等級**：編譯 MiBench 時使用 `-O0` vs `-O2` 會改變暫存器分配，進而大幅改變記憶體存取序列長度與變數數。建議優先使用 `-O0` 或 `-O2` 固定對照並記錄實際變數數是否落在論文所述 `2,000 ~ 16,384` 範圍內。
2. **過濾棧區（Stack）與共享函式庫存取**：Intel Pin 預設會記錄 `libc` 內部呼叫與動態連結器存取；在 `repro/pintool/rtm_memtrace.cpp` 中可透過限制僅記錄主程式映像（main executable image）來消除啟動雜訊。
3. **硬體延遲/能耗參數**：若 Figure 7(b)(c) 的絕對值（ns 與 nJ）偏高或偏低，直接調整 `repro/hw_params.json` 中的 RTM/SRAM 參數即可對齊。
