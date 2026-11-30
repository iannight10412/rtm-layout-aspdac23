# Optimizing Data Layout for Racetrack Memory in Embedded Systems (ASPDAC '23) — Reproduction

本儲存庫為 ASPDAC '23 論文 _Optimizing Data Layout for Racetrack Memory in Embedded Systems_（Peng Hui, Edwin H.-M. Sha, Qingfeng Zhuge, Rui Xu, Han Wang，[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）之演算法實作與跨平台實驗復現專案。

專案包含：
- **核心模擬器（`repro/rtm_sim.py`）**：以純 Python 3 標準函式庫完整實作論文三大方法——**BGP**（Algorithm 1：單 DBC 平衡群組資料擺放）、**SG**（Algorithm 2：多 DBC 區段式生命週期分組）、**SSM**（Algorithm 3 & Eq. 2–10：Hybrid SPM 平滑縮減法），以及全部對照基準（`FCFS`、`SOA`、`SR`、`Fill`、`AVG`、`WA`、`LMR`、`LWSR`）。
- **跨平台 Docker 追蹤與繪圖環境（`rtm-asdac23-env`）**：內建 Ubuntu 22.04、`valgrind-3.18.1`（Lackey 記憶體追蹤）、[MiBench](https://github.com/embecosm/mibench) 8 組嵌入式基準程式，以及 `matplotlib` + `librsvg` 向量路徑（`<path>`）SVG 繪圖環境，支援 **Windows（WSL2）、macOS（Apple Silicon / Intel）與 Linux**。

---

## 專案文件導覽

- [01_paper_report.md](01_paper_report.md)：論文深度解析報告（RTM/Hybrid SPM 架構、DPG 與 Eq. 1–10 數學模型、三大演算法推導與實測對照）
- [02_reproduction_guide.md](02_reproduction_guide.md)：實驗環境架設、多階段 MiBench 追蹤方法與驗收標準指南
- [03_reproduction_analysis.md](03_reproduction_analysis.md)：Docker 實測復現數據完整解析與關鍵影響因子討論
- [repro/README.md](repro/README.md)：`run_repro.py` 跨平台指令操作手冊

---

## 快速開始（Windows / macOS / Linux）

### 方式一：透過 Docker 一鍵完整重現（推薦）

不需在本機安裝 C 編譯器、Valgrind 或第三方 Python 繪圖套件，直接由容器執行論文範例驗證、8 組 MiBench 編譯與多階段 Trace 擷取、三組模擬實驗及向量 SVG 圖表產出：

**Windows（PowerShell / CMD）：**
```powershell
# 1. 檢查環境與 Docker 狀態
python repro\run_repro.py check-env

# 2. 建置專案容器映像檔（rtm-asdac23-env）
python repro\run_repro.py docker-build

# 3. 於容器內一鍵完成 Figure 2–5 驗證、MiBench Trace 擷取與 Figure 6–8 CSV/SVG 產出
python repro\run_repro.py docker-test
```

**macOS / Linux（Bash / Zsh）：**
```bash
python3 repro/run_repro.py check-env
python3 repro/run_repro.py docker-build
python3 repro/run_repro.py docker-test
```

### 方式二：分步執行或本機快速驗證

```bash
# 精確驗證論文內文範例（Figures 2, 3, 4, 5，零第三方套件相依）
python3 repro/run_repro.py verify

# 僅在容器內擷取 8 組 MiBench Trace 至 repro/traces/
python3 repro/run_repro.py docker-collect --max-accesses 200000

# 使用現有 repro/traces/*.trace 執行實驗並重繪 SVG（本機需安裝 matplotlib）
python3 repro/run_repro.py traces

# 使用內建合成基準資料集快速測試（可調整 --scale 0.25..1.0）
python3 repro/run_repro.py synthetic --scale 0.25
```

---

## 實測復現數據總覽（Docker + MiBench 8 組基準程式）

### 1. 論文內文範例精確驗證（`verify_paper_examples.py`）

| 驗證項目 | 論文報告數值 | 本專案實測數值 | 狀態 |
| :--- | :--- | :--- | :---: |
| **Figure 2**（單 DBC 擺放） | FCFS = 53、SR = 53、BGP = 46 shifts | FCFS = **53**、SR = **53**、BGP = **46** shifts | PASS |
| **Figure 3**（多 DBC 分組） | Fill = 64 (2 DBCs)、AVG = 37 (4 DBCs)、SG = 31 (3 DBCs) | Fill = **64 (2)**、AVG = **37 (4)**、SG = **31 (3)** | PASS |
| **Figure 4**（Hybrid SPM 縮減） | Original = 25、LWSR (`g`) = 22、SSM (`j`) = 19 shifts | Original = **25**、LWSR (`g`) = **22**、SSM (`j`) = **19** shifts | PASS |
| **Figure 5**（Eq. 7–10 公式） | Original = 11、移除 `c` 後 = 6；$N1_c=3, N2_c=2, Cs_c=5$ | Original = **11**、移除 `c` 後 = **6**；$N1_c=3, N2_c=2, Cs_c=5$ | PASS |

### 2. 與原論文整體平均改善幅度對照

硬體配置完全對齊論文 Section 5.1：**32 DBCs × 64 tapes × 512 domains/tape**（每 DBC 512 變數，總容量 16,384 變數 = 128 KB），Hybrid SPM 配置 **2,048 B SRAM（256 變數）**。

| 實驗項目 | 比較組合 | 論文報告平均降幅 | 本專案 Docker 實測平均降幅 |
| :--- | :--- | :---: | :---: |
| **Exp 1 / Figure 6**（Pure RTM Shifts） | BGP vs. FCFS / SOA / SR | 60.47% / 51.48% / 17.64% | **67.88% / 40.84% / 14.37%** |
| **Exp 2 / Figure 7(a)**（Hybrid SPM Shifts） | SSM vs. FCFS / WA / LMR / LWSR | 91.10% / 78.61% / 30.26% / 22.12% | **91.95% / 70.42% / 25.21% / 19.07%** |
| **Exp 2 / Figure 7(b)**（Hybrid SPM Latency） | SSM vs. FCFS / WA / LMR / LWSR | 84.62% / 65.68% / 15.05% / 9.43% | **85.39% / 53.29% / 14.33% / 7.49%** |
| **Exp 2 / Figure 7(c)**（Hybrid SPM Energy） | SSM vs. FCFS / WA / LMR / LWSR | 99.99% / 64.95% / 14.82% / 8.92% | **87.68% / 57.95% / 16.69% / 8.91%** |
| **Exp 3 / Figure 8**（SG+BGP vs. AVG+BGP） | Shifts 降幅 & 實際使用 `#DBCs` | 最高 -36.87%；DBCs: 23–30（DS7–DS8 為 32） | **最高 -46.61%（DS1–DS6 平均 -26.79%、全體平均 -20.09%）**<br>**DBCs: DS1–DS6 為 25–26，DS7–DS8 為 32** |
| **Exp 3 / Figure 8**（SG+BGP+SSM vs. AVG+BGP） | 完整三階段組合 Shifts 降幅 | 全部資料集最低 | **平均再降 81.44%（8/8 資料集皆為最低）** |

---

### 3. 各實驗完整實測數據表（`repro/results_mibench/`）

#### 實驗 1：Pure RTM 資料擺放策略比較（[exp1_fig6_placement.csv](repro/results_mibench/exp1_fig6_placement.csv)）
單位：Shifts per instruction。全部 8 組資料集皆符合 `BGP < SR < SOA < FCFS`：

| Dataset | 相異變數數 (`vars`) | 存取次數 (`accesses`) | `FCFS` | `SOA` | `SR` | `BGP` | BGP vs. SR 降幅 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `DS1_fft` | 3,177 | 200,000 | 5.4933 | 1.6631 | 1.4588 | **1.3585** | -6.88% |
| `DS2_jpeg` | 2,960 | 200,000 | 5.3838 | 3.9125 | 2.7755 | **2.7069** | -2.47% |
| `DS3_susan` | 3,291 | 200,000 | 7.4412 | 1.4779 | 1.2917 | **1.1364** | -12.02% |
| `DS4_stringsearch` | 2,598 | 175,070 | 6.9256 | 4.3005 | 3.9733 | **3.1633** | -20.39% |
| `DS5_qsort` | 3,877 | 200,000 | 17.0743 | 11.6426 | 5.9466 | **5.1356** | -13.64% |
| `DS6_sha` | 3,484 | 200,000 | 7.3624 | 6.6796 | 5.2325 | **4.0286** | -23.01% |
| `DS7_patricia` | 11,472 | 200,000 | 22.1781 | 13.7796 | 5.5044 | **4.4429** | -19.28% |
| `DS8_dijkstra` | 10,506 | 200,000 | 21.7951 | 10.0021 | 4.2685 | **3.5306** | -17.29% |

![Figure 6](repro/results_mibench/fig6_placement.svg)

---

#### 實驗 2：Hybrid SPM 縮減方法比較（[exp2_fig7_shrinking.csv](repro/results_mibench/exp2_fig7_shrinking.csv)）
初始擺放為 `AVG+FCFS`，SRAM 容量為 256 個變數。**全部 8 組資料集的 `SSM_shifts` 皆嚴格低於 `LWSR_shifts`**：

| Dataset | `FCFS` Shifts | `WA` Shifts | `LMR` Shifts | `LWSR` Shifts | `SSM` Shifts | `LWSR` Lat (ns) | `SSM` Lat (ns) | `LWSR` Eng (nJ) | `SSM` Eng (nJ) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `DS1_fft` | 5.4933 | 1.7092 | 0.2644 | 0.2522 | **0.2061** | 0.8760 | **0.8356** | 0.0360 | **0.0335** |
| `DS2_jpeg` | 5.3838 | 0.9585 | 0.7398 | 0.5641 | **0.4808** | 1.3626 | **1.2949** | 0.0636 | **0.0592** |
| `DS3_susan` | 7.4412 | 2.7186 | 0.1321 | 0.2261 | **0.1136** | 1.2120 | **1.0615** | 0.0533 | **0.0459** |
| `DS4_stringsearch` | 6.9256 | 3.4646 | 1.2402 | 1.2044 | **1.0456** | 2.1245 | **2.0011** | 0.1085 | **0.1011** |
| `DS5_qsort` | 17.0743 | 3.0280 | 1.7175 | 1.5135 | **1.4699** | 2.2198 | **2.2196** | 0.1161 | 0.1162 |
| `DS6_sha` | 7.3624 | 1.7250 | 0.8198 | 1.1001 | **0.7021** | 2.0294 | **1.5963** | 0.1014 | **0.0760** |
| `DS7_patricia` | 22.1781 | 8.0702 | 4.1405 | 3.2961 | **2.7349** | 4.2344 | **3.6664** | 0.2335 | **0.1996** |
| `DS8_dijkstra` | 21.7951 | 5.9065 | 2.0950 | 1.0066 | **1.0021** | 1.6704 | 1.7150 | 0.0827 | 0.0850 |

![Figure 7](repro/results_mibench/fig7_shrinking.svg)

---

#### 實驗 3：多 DBC 區段分組與漸進組合最佳化（[exp3_fig8_combined.csv](repro/results_mibench/exp3_fig8_combined.csv)）
`DS1–DS6` 具明顯階段性變數生命週期，`SG` 將實際使用的 DBC 數量降至 **25–26** 個，同時使 `SG+BGP` 移位數較 `AVG+BGP` 降低 **6.06%–46.61%**；`DS7–DS8` 為高容量網路／圖論工作負載，依演算法特性維持 **32** 個 DBC：

| Dataset | `AVG+BGP_shifts` | `SG+BGP_shifts` | `SG+BGP` vs. `AVG+BGP` | `SG+BGP+SSM_shifts` | `AVG_DBCs` | `SG_DBCs` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `DS1_fft` | 1.3585 | **1.2762** | -6.06% | **0.1438** | 32 | **25** |
| `DS2_jpeg` | 2.7069 | **1.7064** | -36.96% | **0.3496** | 32 | **26** |
| `DS3_susan` | 1.1364 | **0.8899** | -21.69% | **0.1186** | 32 | **26** |
| `DS4_stringsearch` | 3.1633 | **2.1091** | -33.33% | **0.6359** | 32 | **26** |
| `DS5_qsort` | 5.1356 | **2.7418** | -46.61% | **0.9281** | 32 | **26** |
| `DS6_sha` | 4.0286 | **3.3806** | -16.08% | **0.3800** | 32 | **25** |
| `DS7_patricia` | 4.4429 | **4.4429** | 0.00% | **1.6991** | 32 | **32** |
| `DS8_dijkstra` | 3.5306 | **3.5306** | 0.00% | **1.0127** | 32 | **32** |

![Figure 8](repro/results_mibench/fig8_combined.svg)

---

## 授權條款

本儲存庫之復現程式碼與分析文件採用 [MIT License](LICENSE)。原論文版權歸 ACM 與原作者所有，請透過官方 DOI（[10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）取得原文。
