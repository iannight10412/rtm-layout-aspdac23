# 論文復現成果分析與實驗環境紀錄

本報告彙整 ASPDAC '23 論文 _Optimizing Data Layout for Racetrack Memory in Embedded Systems_（Peng Hui et al.，[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）之實測復現數據、本機軟硬體環境參數、模擬器配置，以及實測結果與原論文之對照解讀與影響因子分析。

## 1. 本機實驗環境與可查詢系統參數

### 1.1 主機硬體與作業系統（實機查詢結果）

| 項目                   | 實機查詢值                                                                     |
| :--------------------- | :----------------------------------------------------------------------------- |
| **裝置機型**           | `Mac17,8`                                                                      |
| **處理器（CPU）**      | **Apple M5 Pro**（`arm64` 架構，18 實體核心 / 18 邏輯核心）                    |
| **系統記憶體（RAM）**  | **48 GB**（`51,539,607,552` bytes）                                            |
| **作業系統**           | **macOS 27.0.1**（Build `26A434`）                                             |
| **核心版本（Kernel）** | Darwin `27.0.0`（`RELEASE_ARM64_T6050 arm64`）                                 |
| **Python 執行環境**    | `Python 3.14.7`（純標準函式庫執行模擬器與繪圖）                                |
| **Git 版本**           | `git version 2.55.0 (Apple Git-157)`                                           |
| **本機編譯器**         | `Apple clang version 21.0.0 (clang-2100.3.34.2)`（`arm64-apple-darwin27.0.0`） |
| **Docker 版本**        | `Docker version 29.9.3, build 5457199`                                         |
| **Valgrind 版本**      | `valgrind-3.18.1`（Lackey 模組）                                               |
| **Intel Pin 版本**     | `pin-external-4.4-99977-g54fbb8814-gcc-linux`（x86-64 Linux / Windows 專用）   |

### 1.2 容器追蹤環境與執行指令紀錄

- **容器映像基礎**：Ubuntu 22.04 LTS（原生 `aarch64` 搭配 `valgrind-3.18.1` Lackey 與 GCC 11 `-O2 -fcommon -w`；另有選用 `Dockerfile.pin` 內含 `pin-external-4.4-99977-g54fbb8814-gcc-linux`）。
- **擷取指令**：
  ```bash
  python3 repro/run_repro.py docker-collect --max-accesses 2000000 --backend pin
  ```
- **本機檔案狀態核對說明（重要）**：
  經核對目前本機 `repro/traces/` 與 `repro/results_mibench/exp1_fig6_placement.csv`，目前資料夾中實際保存的 8 份 Trace（建檔時間為 `2026-11-28 21:43–21:44`，單檔約 `1.2–2.8 MB`）與對應 CSV 數據之存取上限為 **`200,000` 筆**（`DS4_stringsearch` 完整結束為 `94,041` 筆），屬於先前的原生 ARM64 **Valgrind Lackey** 擷取成果；在 Apple Silicon（`arm64`）上執行 `--backend pin` 時，Intel Pin 4.4 於 Rosetta 2 模擬環境會觸發 `IsApp64Bit()` 斷言失敗而不會產出新 Trace。若後續於原生 x86-64 Linux/Windows 主機以 `--max-accesses 2000000 --backend pin` 成功擷取並重跑 `run_repro.py traces`，可再將新數據更新至本表對照。

### 1.3 模擬器硬體參數配置（[repro/hw_params.json](repro/hw_params.json)）

| 類別              | 參數名稱                                                            |                    設定值                    | 來源說明                                              |
| :---------------- | :------------------------------------------------------------------ | :------------------------------------------: | :---------------------------------------------------- |
| **RTM 容量**      | `num_dbcs` / `tapes_per_dbc` / `domains_per_tape`                   |             `32` / `64` / `512`              | 完全對齊原論文 Section 5.1（共 16,384 變數 = 128 KB） |
| **變數與 SRAM**   | `variable_bytes` / `sram_bytes` / `sram_capacity_vars`              |          `8 B` / `2,048 B` / `256`           | 完全對齊原論文 Section 5.1                            |
| **延遲參數 (ns)** | `rtm_read` / `rtm_write` / `rtm_shift` / `sram_read` / `sram_write` |    `1.2` / `2.4` / `1.0` / `0.5` / `0.5`     | 原論文未公開數值表，採用預設可調校常數                |
| **能耗參數 (nJ)** | `rtm_read` / `rtm_write` / `rtm_shift` / `sram_read` / `sram_write` | `0.04` / `0.12` / `0.06` / `0.015` / `0.015` | 原論文未公開數值表，採用預設可調校常數                |

---

## 2. 實測復現數據總覽（`repro/results_mibench/`）

### 2.1 基準測試規模與 Pure RTM 擺放（對應 Figure 6）

| 資料集             | 實際檔案大小 | 相異變數數 (`vars`) | 存取次數 (`accesses`) |  FCFS   |   SOA   |   SR   |  **BGP**   |
| :----------------- | :----------: | :-----------------: | :-------------------: | :-----: | :-----: | :----: | :--------: |
| `DS1_fft`          |    2.6 MB    |        9,798        |        200,000        | 22.2127 | 5.2108  | 4.6832 | **3.7461** |
| `DS2_jpeg`         |    2.6 MB    |       15,166        |        200,000        | 37.6043 | 9.5205  | 6.0658 | **5.0731** |
| `DS3_susan`        |    2.5 MB    |       12,078        |        200,000        | 50.6736 | 40.8139 | 9.6063 | **6.4885** |
| `DS4_stringsearch` |    1.2 MB    |        9,657        |        94,041         | 13.2199 | 6.7782  | 5.4451 | **4.6995** |
| `DS5_qsort`        |    2.7 MB    |        9,675        |        200,000        | 26.1628 | 11.6065 | 6.6574 | **4.8037** |
| `DS6_sha`          |    2.8 MB    |        8,540        |        200,000        | 19.6268 | 10.8232 | 7.2452 | **5.0141** |
| `DS7_patricia`     |    2.7 MB    |        9,884        |        200,000        | 16.7359 | 9.9230  | 5.0200 | **4.5163** |
| `DS8_dijkstra`     |    2.7 MB    |        8,808        |        200,000        | 22.7587 | 9.1611  | 4.6963 | **3.6056** |

### 2.2 與原論文平均降幅對照

| 實驗項目                     | 對照組                            |      原論文平均降幅      |      本專案實測平均降幅      | 對應圖表                                                       |
| :--------------------------- | :-------------------------------- | :----------------------: | :--------------------------: | :------------------------------------------------------------- |
| **Exp 1 (Fig 6)** Pure RTM   | BGP vs. FCFS                      |          60.47%          |          **79.32%**          | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Exp 1 (Fig 6)** Pure RTM   | BGP vs. SOA                       |          51.48%          |          **52.13%**          | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Exp 1 (Fig 6)** Pure RTM   | BGP vs. SR                        |          17.64%          |          **21.80%**          | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. FCFS (Shifts / Lat / Eng) | 91.10% / 84.62% / 99.99% | **91.05% / 88.29% / 89.37%** | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. WA (Shifts / Lat / Eng)   | 78.61% / 65.68% / 64.95% | **78.48% / 72.32% / 74.51%** | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. LMR (Shifts / Lat / Eng)  | 30.26% / 15.05% / 14.82% | **36.57% / 30.58% / 33.06%** | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. LWSR (Shifts / Lat / Eng) |  22.12% / 9.43% / 8.92%  |  **7.58% / 6.69% / 6.95%**   | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 3 (Fig 8)** Combined   | SG+BGP+SSM vs. AVG+BGP (Shifts)   |           最佳           |          **69.01%**          | [fig8_combined.svg](repro/results_mibench/fig8_combined.svg)   |

---

## 3. 復現結果深度解讀

### 3.1 Figure 6（Pure RTM 擺放）：核心優勢完全重現

- 8 個 MiBench 程式無一例外皆呈現嚴格排序 **`BGP < SR < SOA < FCFS`**，證實 BGP 以「已擺放序列中點對半切分」消除群組失衡的設計在不同平台與編譯條件下皆具備穩定優勢。
- `BGP vs. SOA`（52.13% vs. 論文 51.48%）與 `BGP vs. SR`（21.80% vs. 論文 17.64%）高度一致；`BGP vs. FCFS` 實測更高（79.32%），主要是 `DS3_susan`（50.67 → 6.49）與 `DS2_jpeg`（37.60 → 5.07）影像處理陣列在 FCFS 下初始跨度較大，重排收益特別明顯。

### 3.2 Figure 7（Hybrid SPM 縮減）：為何整體吻合但 `DS1`/`DS3` 出現微幅反轉

- `SSM vs. FCFS`（91.05% vs. 91.10%）與 `SSM vs. WA`（78.48% vs. 78.61%）幾乎分毫不差，驗證了將最關鍵的 256 個熱點變數移入 SRAM 即可消除逾九成移位開銷。
- `SSM vs. LWSR` 平均降幅較論文收斂（7.58% vs. 22.12%），且在 `DS1_fft`（SSM 2.1341 vs. LWSR 1.9585）與 `DS3_susan`（2.8884 vs. 2.7042）出現 LWSR 略低於 SSM，原因有二：
  1. **延遲權重取捨**：SSM 依 Eq. 5 最大化總延遲節省 $\text{cost}_v = T_w N_{w_v} + T_r N_{r_v} + T_s Cs_v$；在預設 `hw_params.json`（$T_r=1.2, T_w=2.4, T_s=1.0$）下，讀寫延遲權重相對高於單次移位，導致部分回合 SSM 優先移走高讀寫變數，而 LWSR（`shifts + writes`）較偏向純移位。
  2. **貪婪路徑分歧**：兩者皆屬一步前瞻貪婪法（重複 256 輪），無全域最佳保證，在 `fft` 蝶形運算與 `susan` 滑動視窗等對稱結構中，早期一步分歧可能收斂至不同局部解。

### 3.3 Figure 8（多 DBC 分組）：為何實測中 `SG` 全數使用 32 個 DBC

- 依 Algorithm 2，每個 DBC 可切出的段數為 $\text{segment\_num} = \lfloor 512 / \lceil |V| / 32 \rceil \rfloor$。只有當程式相異變數數 $|V| \le 8,192$（總容量 16,384 的一半）時，單一 DBC 才能容納 2 段以上不重疊生命週期變數並省下 DBC。
- 本次實測 8 份 Trace 的相異變數數全數落在 **8,540–15,166**（均超過 8,192 門檻），使 `segment_num = 1`，SG 依演算法設計自然退化為與 `AVG` 相同的 32 個 DBC。這與原論文 Section 5.2 解釋 `DS7`、`DS8` 因變數逼近容量而退化回 32 DBCs 的理論行為完全一致；而在套用 SSM 後，`SG+BGP+SSM` 仍較 `AVG+BGP` 平均再壓低 **69.01%** 的 shifts。

---

## 4. 影響復現數值的五大關鍵因子

1. **插樁工具與追蹤範圍（Valgrind Lackey vs. Intel Pin）**：Valgrind Lackey 預設涵蓋整個行程（含動態連結器與 `libc` 呼叫的堆疊／堆積存取），因此在 200k 筆內即累積 8,540–15,166 個相異 8-byte 位址；若於原生 x86-64 Linux 上改以 Intel Pin 搭配 `KnobMainImgOnly=1`（僅記錄主程式映像）擷取，相異變數數會顯著下降，更容易在 DS1–DS6 重現 SG 節省 DBC 至 23–30 個的曲線。
2. **指令集架構與暫存器數量（ARM64 vs. x86-64）**：Apple M5 Pro（`arm64`）擁有 31 個通用暫存器，遠多於 x86-64 的 16 個，暫存器溢位（register spilling）造成的堆疊存取密度與 x86-64 不同。
3. **編譯器版本與最佳化等級**：本專案以 GCC 11 `-O2 -fcommon` 編譯 MiBench；原論文未註明 GCC 版本與 `-O0`/`-O2` 等級，不同最佳化會直接改變變數數量與存取順序。
4. **Trace 截斷上限與輸入規模**：200k 筆上限偏向程式啟動與前段執行期；若提高至 2,000,000 筆（如 `--max-accesses 2000000`），主迴圈重複存取比例會上升，使熱點集中度與 SSM 優勢進一步放大。
5. **未公開的硬體延遲與能耗參數**：原論文省略 $T_r, T_w, T_s, E_r, E_w, E_s$ 數值表，不僅影響 Figure 7(b)(c) 的絕對值（ns / nJ），也直接透過 Eq. 5 影響 SSM 的變數挑選順序。
