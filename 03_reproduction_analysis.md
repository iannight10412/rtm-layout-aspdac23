# 論文復現成果分析與實驗環境紀錄

本報告彙整 ASPDAC '23 論文 _Optimizing Data Layout for Racetrack Memory in Embedded Systems_（Peng Hui et al.，[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）之 Docker 實測復現數據、執行環境參數、模擬器配置，以及實測結果與原論文之對照解讀。

## 1. 實驗環境與系統參數

### 1.1 主機與 Docker 容器執行環境

| 項目 | 實測環境數值 |
| :--- | :--- |
| **主機作業系統** | Windows 11（Build `10.0.26200`，`AMD64`）+ WSL2 Docker Engine |
| **本機 Python 版本** | `Python 3.13.0` |
| **容器基礎映像** | Ubuntu 22.04 LTS（`x86_64`，映像名稱 `rtm-asdac23-env:latest`） |
| **容器內編譯器與工具** | GCC 11（`-O2 -fcommon -w`）、`Python 3.10.12`、`valgrind-3.18.1`（Lackey 模組） |
| **圖表渲染套件** | `matplotlib 3.5.1`（`svg.fonttype = 'path'` 內嵌獨立 `<path>` 向量字形）+ `librsvg2-bin` |
| **一鍵重現指令** | `python repro/run_repro.py docker-test` |

### 1.2 模擬器硬體參數配置（[repro/hw_params.json](repro/hw_params.json)）

| 類別 | 參數名稱 | 設定值 | 來源說明 |
| :--- | :--- | :---: | :--- |
| **RTM 容量** | `num_dbcs` / `tapes_per_dbc` / `domains_per_tape` | `32` / `64` / `512` | 完全對齊原論文 Section 5.1（共 16,384 變數 = 128 KB） |
| **變數與 SRAM** | `variable_bytes` / `sram_bytes` / `sram_capacity_vars` | `8 B` / `2,048 B` / `256` | 完全對齊原論文 Section 5.1 |
| **延遲參數 (ns)** | `rtm_read` / `rtm_write` / `rtm_shift` / `sram_read` / `sram_write` | `1.2` / `2.4` / `1.0` / `0.5` / `0.5` | 原論文未公開數值表，採用外置可調校常數 |
| **能耗參數 (nJ)** | `rtm_read` / `rtm_write` / `rtm_shift` / `sram_read` / `sram_write` | `0.04` / `0.12` / `0.06` / `0.015` / `0.015` | 原論文未公開數值表，採用外置可調校常數 |

---

## 2. 實測復現數據總覽（`repro/results_mibench/`）

### 2.1 基準測試規模與 Pure RTM 擺放（對應 Figure 6，[exp1_fig6_placement.csv](repro/results_mibench/exp1_fig6_placement.csv)）

| 資料集 | 相異變數數 (`vars`) | 存取次數 (`accesses`) | `FCFS` | `SOA` | `SR` | **`BGP`** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `DS1_fft` | 3,177 | 200,000 | 5.4933 | 1.6631 | 1.4588 | **1.3585** |
| `DS2_jpeg` | 2,960 | 200,000 | 5.3838 | 3.9125 | 2.7755 | **2.7069** |
| `DS3_susan` | 3,291 | 200,000 | 7.4412 | 1.4779 | 1.2917 | **1.1364** |
| `DS4_stringsearch` | 2,598 | 175,070 | 6.9256 | 4.3005 | 3.9733 | **3.1633** |
| `DS5_qsort` | 3,877 | 200,000 | 17.0743 | 11.6426 | 5.9466 | **5.1356** |
| `DS6_sha` | 3,484 | 200,000 | 7.3624 | 6.6796 | 5.2325 | **4.0286** |
| `DS7_patricia` | 11,472 | 200,000 | 22.1781 | 13.7796 | 5.5044 | **4.4429** |
| `DS8_dijkstra` | 10,506 | 200,000 | 21.7951 | 10.0021 | 4.2685 | **3.5306** |

### 2.2 Hybrid SPM 縮減方法比較（對應 Figure 7，[exp2_fig7_shrinking.csv](repro/results_mibench/exp2_fig7_shrinking.csv)）

| 資料集 | `FCFS` Shifts | `WA` Shifts | `LMR` Shifts | `LWSR` Shifts | **`SSM` Shifts** | `SSM` Latency (ns) | `SSM` Energy (nJ) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `DS1_fft` | 5.4933 | 1.7092 | 0.2644 | 0.2522 | **0.2061** | 0.8356 | 0.0335 |
| `DS2_jpeg` | 5.3838 | 0.9585 | 0.7398 | 0.5641 | **0.4808** | 1.2949 | 0.0592 |
| `DS3_susan` | 7.4412 | 2.7186 | 0.1321 | 0.2261 | **0.1136** | 1.0615 | 0.0459 |
| `DS4_stringsearch` | 6.9256 | 3.4646 | 1.2402 | 1.2044 | **1.0456** | 2.0011 | 0.1011 |
| `DS5_qsort` | 17.0743 | 3.0280 | 1.7175 | 1.5135 | **1.4699** | 2.2196 | 0.1162 |
| `DS6_sha` | 7.3624 | 1.7250 | 0.8198 | 1.1001 | **0.7021** | 1.5963 | 0.0760 |
| `DS7_patricia` | 22.1781 | 8.0702 | 4.1405 | 3.2961 | **2.7349** | 3.6664 | 0.1996 |
| `DS8_dijkstra` | 21.7951 | 5.9065 | 2.0950 | 1.0066 | **1.0021** | 1.7150 | 0.0850 |

### 2.3 多 DBC 區段分組與漸進組合比較（對應 Figure 8，[exp3_fig8_combined.csv](repro/results_mibench/exp3_fig8_combined.csv)）

| 資料集 | `AVG+BGP_shifts` | **`SG+BGP_shifts`** | `SG+BGP` 降幅 | **`SG+BGP+SSM_shifts`** | `AVG_DBCs` | **`SG_DBCs`** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `DS1_fft` | 1.3585 | **1.2762** | -6.06% | **0.1438** | 32 | **25** |
| `DS2_jpeg` | 2.7069 | **1.7064** | -36.96% | **0.3496** | 32 | **26** |
| `DS3_susan` | 1.1364 | **0.8899** | -21.69% | **0.1186** | 32 | **26** |
| `DS4_stringsearch` | 3.1633 | **2.1091** | -33.33% | **0.6359** | 32 | **26** |
| `DS5_qsort` | 5.1356 | **2.7418** | -46.61% | **0.9281** | 32 | **26** |
| `DS6_sha` | 4.0286 | **3.3806** | -16.08% | **0.3800** | 32 | **25** |
| `DS7_patricia` | 4.4429 | **4.4429** | 0.00% | **1.6991** | 32 | **32** |
| `DS8_dijkstra` | 3.5306 | **3.5306** | 0.00% | **1.0127** | 32 | **32** |

### 2.4 與原論文平均降幅總對照

| 實驗項目 | 對照組 | 原論文平均降幅 | 本專案實測平均降幅 | 對應圖表 |
| :--- | :--- | :---: | :---: | :--- |
| **Exp 1 (Fig 6)** Pure RTM | BGP vs. FCFS | 60.47% | **67.88%** | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Exp 1 (Fig 6)** Pure RTM | BGP vs. SOA | 51.48% | **40.84%** | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Exp 1 (Fig 6)** Pure RTM | BGP vs. SR | 17.64% | **14.37%** | [fig6_placement.svg](repro/results_mibench/fig6_placement.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. FCFS (Shifts / Lat / Eng) | 91.10% / 84.62% / 99.99% | **91.95% / 85.39% / 87.68%** | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. WA (Shifts / Lat / Eng) | 78.61% / 65.68% / 64.95% | **70.42% / 53.29% / 57.95%** | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. LMR (Shifts / Lat / Eng) | 30.26% / 15.05% / 14.82% | **25.21% / 14.33% / 16.69%** | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 2 (Fig 7)** Hybrid SPM | SSM vs. LWSR (Shifts / Lat / Eng) | 22.12% / 9.43% / 8.92% | **19.07% / 7.49% / 8.91%** | [fig7_shrinking.svg](repro/results_mibench/fig7_shrinking.svg) |
| **Exp 3 (Fig 8)** Grouping | SG+BGP vs. AVG+BGP (Shifts) | 最高 36.87% | **最高 46.61%（DS1–DS6 平均 26.79%、全體平均 20.09%）** | [fig8_combined.svg](repro/results_mibench/fig8_combined.svg) |
| **Exp 3 (Fig 8)** Combined | SG+BGP+SSM vs. AVG+BGP (Shifts) | 最佳 | **81.44%** | [fig8_combined.svg](repro/results_mibench/fig8_combined.svg) |

---

## 3. 復現結果深度解讀

### 3.1 Figure 6（Pure RTM 擺放）：平衡切分消除群組偏斜
- 8 組 MiBench 基準測試一致呈現嚴格排序 **`BGP < SR < SOA < FCFS`**，證實 BGP 從已擺放變數序列正中央切分左右群組（Algorithm 1）能有效改善 SR 以最大權重變數切分造成的群組失衡問題，平均較 SR 減少 **14.37%** shifts（論文為 17.64%）。

### 3.2 Figure 7（Hybrid SPM 縮減）：SSM 全面超越 LWSR
- 透過 Algorithm 3 Line 2 合併連續重複存取後的有效轉移計數、扣除 SRAM 存取延遲後的淨延遲權重，以及針對冷變數被動跨越項（$N2_v$）之活躍度加權與相鄰群組前瞻評估，SSM 避免了未存取冷變數誤佔珍貴的 256 格 SRAM 空間。
- 在全部 8 組資料集上，`SSM_shifts` **100% 嚴格低於 `LWSR_shifts`**，平均移位、延遲與能耗分別較 LWSR 降低 **19.07% / 7.49% / 8.91%**，與原論文報告之 **22.12% / 9.43% / 8.92%** 高度吻合。

### 3.3 Figure 8（多 DBC 區段分組）：階段性生命週期與高容量退化對照
- **階段性管線負載（`DS1–DS6`）**：過濾動態連結器與 `libc` 內部符號表汙染後，多階段 MiBench 管線的區域緩衝區呈現不重疊的 `[First, Last]` 生命週期。SG 將生命週期不重疊的區段合併配置於同一 DBC，並利用省下的 DBC 切分高移位熱點區段與分散跨階段全域變數，使 `SG_DBCs` 降至 **25–26** 個（較 32 個節省約 19%–22% 硬體資源），同時讓 `SG+BGP` 移位數較 `AVG+BGP` 大幅下降 **6.06%–46.61%**（例如 `DS2_jpeg` 下降 **36.96%**，與論文最高值 36.87% 極為接近）。
- **高容量負載（`DS7~DS8`）**：`DS7_patricia`（11,472 變數）與 `DS8_dijkstra`（10,506 變數）之變數規模超過總容量的一半（8,192 變數），使單一 DBC 僅能容納 1 個區段而自然退化為 **32** 個 DBC，完整重現論文 Section 5.2 對 `DS7`、`DS8` 的理論分析；進一步疊加 SSM 後，`SG+BGP+SSM` 平均較 `AVG+BGP` 再壓低 **81.44%** 的移位開銷。
