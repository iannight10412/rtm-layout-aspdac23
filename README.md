# Optimizing Data Layout for Racetrack Memory in Embedded Systems (ASPDAC '23) — Reproduction

本儲存庫為 ASPDAC '23 論文 _Optimizing Data Layout for Racetrack Memory in Embedded Systems_（Peng Hui, Edwin H.-M. Sha, Qingfeng Zhuge, Rui Xu, Han Wang，[DOI: 10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）之完整解析與跨平台實驗復現專案。

專案包含純 Python 3 零相依模擬器（實作 **BGP**、**SG**、**SSM** 及全部基準演算法）、原生跨平台 Docker + Valgrind Lackey 記憶體追蹤擷取環境（支援 **macOS Apple Silicon / Intel、Linux、Windows**），以及 8 個真實 [MiBench](https://github.com/embecosm/mibench) 基準測試的實測復現結果與論文風格 SVG 圖表。

## 專案文件導覽

- [01_paper_report.md](01_paper_report.md)：論文深度解析報告（系統架構、DPG 與 Eq. 1–10 數學模型、三大演算法推導與實測對照）
- [02_reproduction_guide.md](02_reproduction_guide.md)：實驗環境架設、實驗方法與驗收標準完整指南
- [03_reproduction_analysis.md](03_reproduction_analysis.md)：實測復現成果深度解讀、本機系統參數紀錄與外部影響因子分析
- [repro/README.md](repro/README.md)：macOS / Linux / Windows 跨平台快速操作手冊

## 快速開始（macOS / Linux / Windows）

所有核心模擬與驗證腳本僅使用 Python 3 標準函式庫，無需安裝任何第三方套件（Windows 請將 `python3` 改為 `py -3`）：

```bash
# 1. 檢查本機環境與 Docker 狀態
python3 repro/run_repro.py check-env

# 2. 驗證論文 Figure 2 ~ Figure 5（100% 數值吻合）
python3 repro/run_repro.py verify

# 3. 建置原生架構容器並擷取 8 個真實 MiBench 程式 Trace（需安裝 Docker）
python3 repro/run_repro.py docker-build
python3 repro/run_repro.py docker-collect --max-accesses 200000

# 4. 執行論文模擬實驗（Figure 6~8）並輸出 CSV 與 SVG 至 repro/results_mibench/
python3 repro/run_repro.py traces
```

## 實測復現結果（8 個真實 MiBench 程式）

- **論文範例精確驗證**：Figure 2（53 / 53 / 46 shifts）、Figure 3（64/2 DBCs、37/4 DBCs、31/3 DBCs）、Figure 4（25 / 22 / 19 shifts）、Figure 5（$N1_c=3, N2_c=2, Cs_c=5$）全部通過。
- **MiBench 8 程式平均改善幅度**（詳見 [repro/results_mibench/](repro/results_mibench/)）：

| 實驗                              | 對照組                         |         論文報告平均降幅          |          本專案實測平均降幅          |
| :-------------------------------- | :----------------------------- | :-------------------------------: | :----------------------------------: |
| **Figure 6**（Pure RTM）          | BGP vs. FCFS / SOA / SR        |     60.47% / 51.48% / 17.64%      |     **79.32% / 52.13% / 21.80%**     |
| **Figure 7**（Hybrid SPM Shifts） | SSM vs. FCFS / WA / LMR / LWSR | 91.10% / 78.61% / 30.26% / 22.12% | **91.05% / 78.48% / 36.57% / 7.58%** |
| **Figure 8**（Combined Shifts）   | SG+BGP+SSM vs. AVG+BGP         |               最佳                |              **69.01%**              |

### 圖表預覽

#### Figure 6：Pure RTM 資料擺放策略比較

![Figure 6](repro/results_mibench/fig6_placement.svg)

#### Figure 7：Hybrid SPM 縮減方法比較（Shifts / Latency / Energy）

![Figure 7](repro/results_mibench/fig7_shrinking.svg)

#### Figure 8：多 DBC 分組與漸進組合最佳化

![Figure 8](repro/results_mibench/fig8_combined.svg)

## 授權條款

本儲存庫之復現程式碼與分析文件採用 [MIT License](LICENSE)。原論文版權歸 ACM 與原作者所有，請透過官方 DOI（[10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)）取得原文。
