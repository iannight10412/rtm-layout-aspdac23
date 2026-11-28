# 論文深度解析報告：Optimizing Data Layout for Racetrack Memory in Embedded Systems

- **論文標題**：Optimizing Data Layout for Racetrack Memory in Embedded Systems
- **作者與機構**：Peng Hui, Edwin H.-M. Sha, Qingfeng Zhuge, Rui Xu, Han Wang（華東師範大學計算機科學與技術學院 / School of Computer Science and Technology, East China Normal University）
- **發表會議**：28th Asia and South Pacific Design Automation Conference (ASPDAC '23), January 16–19, 2023, Tokyo, Japan, pp. 110–115
- **DOI**：[https://doi.org/10.1145/3566097.3567854](https://doi.org/10.1145/3566097.3567854)

---

## 1. 研究背景與問題定義

### 1.1 賽道記憶體（Racetrack Memory, RTM）與嵌入式 SPM

隨著 AI 與物聯網（IoT）裝置普及，嵌入式系統在有限晶片面積下對片上記憶體（on-chip memory）容量的需求日益增加。由 IBM 於 2008 年提出的賽道記憶體（RTM）屬於新興非揮發性記憶體（NVM），具備**高儲存密度、高耐久度、低存取延遲與低漏電能耗**等優勢，極具潛力作為軟體可管理的片上便箋式記憶體（Scratchpad Memory, SPM）。

然而，RTM 的物理結構決定了其核心瓶頸：

- **結構階層**：一塊 RTM 包含多個 **Domain Block Cluster（DBC）**；每個 DBC 包含多條並聯的磁性奈米線（**tape**），每條 tape 由磁疇壁（domain wall）隔開成多個磁疇（domain），每個 domain 儲存 1 bit。
- **平行位元存取**：一個變數 $V_i$ 的 $n$ 個位元（$b_0 \sim b_{n-1}$）橫跨同一個 DBC 的 $n$ 條 tape 相同位置，讀寫時可平行完成。
- **移位瓶頸（Shift Overhead）**：每條 tape 配備一個讀寫存取埠（Access Port，即 MTJ）。欲存取的資料必須先與存取埠對齊；若未對齊，整條 tape 的所有位元必須同步向左或向右移動（**shift**），直到目標資料對齊為止。應用程式頻繁的隨機記憶體存取會引發大量 shift 操作，導致高延遲、高能耗與不可預測的效能。

### 1.2 論文解決的三大核心問題

本文針對純 RTM 與 Hybrid SPM（SRAM + RTM 共用平坦位址空間，flat address space）架構，從三個層次分別提出最佳化方案：

1. **Intra-DBC（單一 DBC 內部資料擺放）**：如何決定變數在單一 DBC 內的相對線性位置，使相鄰存取的變數彼此靠近，最小化 shift 總數？
2. **Inter-DBC（多 DBC 資料分組）**：當系統有多個 DBC 時，如何在降低 shift 的同時，**減少實際使用的 DBC 數量**（節省嵌入式裝置的晶片面積與電路複雜度）？
3. **Hybrid SPM（SRAM + RTM 資料縮減與分配）**：如何精確評估「將某變數從 RTM 移至 SRAM」所帶來的真實效能與 shift 收益，避免傳統啟發式方法估算失準？

---

## 2. 系統架構與數學模型

### 2.1 硬體架構（對應論文 Figure 1）

- **Pure RTM**：由 $n$ 個 DBC 組成，每個 DBC 含 $W$ 條 tape（決定變數寬度），每條 tape 有 $N$ 個 domain（決定單一 DBC 可容納的變數數）。
- **Hybrid SPM**：由小容量高速 **SRAM** 與大容量 **RTM** 共同組成片上 SPM，兩者位於同一個平坦位址空間，由 SPM Controller 統一管理存取。

### 2.2 資料對圖（Data-Pair Graph, DPG）與 Shift 計算

- **Definition 3.1（DPG）**：無向加權圖 $G = \langle V, E, w \rangle$：
  - $V$：存取序列（Access Sequence, AS）中的所有變數集合。
  - $E$：若變數 $v_i$ 與 $v_j$ 在存取序列中連續出現，則存在邊 $(v_i, v_j)$。
  - $w(v_i, v_j)$：$v_i$ 與 $v_j$ 連續存取的總次數；$w(v_i, \beta) = \sum_{u \in \beta} w(v_i, u)$ 代表 $v_i$ 與變數群組 $\beta$ 的總權重和。
- **Shift 總數（Equation 1）**：令 Port Track（$PT$）為存取序列中各變數在 DBC 內的線性位置序列：
  $$N_{\text{shift}} = \sum_{pt_i \in PT} |pt_i - pt_{i-1}|$$

---

## 3. 三大核心演算法詳解

### 3.1 BGP：Balanced Group-based Placement Strategy（Algorithm 1）

#### 動機與對比（對應 Figure 2）

- **FCFS**：依變數首次出現順序依序擺放，忽略存取關聯性。
- **ShiftReduce (SR)**：在已擺放序列 $R$ 中，以「權重最大的變數」作為分界點切成左群組與右群組，再比較待擺放變數 $v^*$ 與兩群組的權重和。缺點是當最大權重變數偏於一側時，左右群組嚴重失衡（例如 `R = [a,b,c,d,e]` 以 `b` 切分為 `{a,b}` 與 `{b,c,d,e}`），導致新變數 `f` 雖與左側關聯更強卻被誤放至最右側（53 shifts）。
- **BGP 改進**：每次改由**已擺放序列 $R$ 的正中央**切分為左半群組 $g_l$ 與右半群組 $g_r$，消除群組失衡問題（Figure 2 中將 `f` 放至最左側，降至 46 shifts）。

#### 演算法流程

1. **初始化**：從 DPG 中選擇總邊權最大的變數 $v^*$ 放入 $R = [v^*]$，並從 $V$ 移除。
2. **迴圈挑選與擺放**（當 $|V| > 0$）：
   - 找出與已擺放集合 $R$ 權重總和最大的候選變數集合：$\text{candidates} = \arg\max_{v \in V} w(v, R)$。
   - **平手決策（Tie-breaking）**：若 $|\text{candidates}| > 1$，先預判每個候選變數應放左側（$\text{candidates}_l$）或右側（$\text{candidates}_r$），計算其與端點變數 $R_l$、$R_r$ 的權重集合 $W_l = \{w(v_i, R_l)\}$ 與 $W_r = \{w(v_i, R_r)\}$，選取 $\max(\max(W_l), \max(W_r))$ 對應之變數作為 $v^*$。
   - **平衡切分**：將 $R$ 從中間位置平分為左群組 $g_l$ 與右群組 $g_r$。
   - **放置方向**：
     - 若 $w(v^*, g_l) > w(v^*, g_r)$：將 $v^*$ 放入 $R$ 最左側（`prepend`）。
     - 若 $w(v^*, g_l) < w(v^*, g_r)$：將 $v^*$ 放入 $R$ 最右側（`append`）。
     - 若相等：比較端點權重，若 $w(v^*, R_l) > w(v^*, R_r)$ 放最左側，否則放最右側。
3. **時間複雜度**：每回合計算候選權重與切分，搭配增量維護 $w(v, R)$ 可達 $O(|V|^2 + |E|)$。

---

### 3.2 SG：Segment-based Grouping Method（Algorithm 2）

#### 動機與對比（對應 Figure 3）

- **Fill each DBC**：依序填滿每個 DBC，雖僅用 2 個 DBC，但高頻交替變數全擠在同一 DBC，造成 64 shifts。
- **Average Grouping (AVG)**：將變數平均分散到所有可用 DBC（4 個 DBC，各放 4 個變數），shifts 降至 37，但用滿 4 個 DBC 且每個 DBC 有一半空間閒置。
- **SG 核心思想**：**「將 1 個 DBC 當作多個 DBC 來用」**。利用變數的生命週期（life span：首次存取時間 `First[v]` 至最後一次存取時間 `Last[v]`），將生命週期**不重疊**的多組變數劃分為不同段（segment），放進同一個 DBC 的不同區段中。因為前後段不會交錯存取，段與段之間僅會在切換時產生一次過渡 shift，既能壓低 shift（31 shifts），又能顯著減少實際使用的 DBC 數量（3 個 DBC）。

#### 演算法流程

1. 統計每個變數在序列 $S$ 中的 `First[v]` 與 `Last[v]`，並將 $V$ 依 `First[v]` 由小到大排序。
2. 計算尾段停止門檻：$b_1 = |S| / n$，$b_2 = |V| / n$（$n$ 為可用 DBC 總數，$N$ 為單一 DBC 容量）。
3. 針對目前 DBC（編號 $i = 0 \dots n-1$）：
   - 動態計算每段容量：$\text{segment\_cap} = \lceil |V| / (n - i) \rceil$，以及此 DBC 可容納段數 $\text{segment\_num} = \lfloor N / \text{segment\_cap} \rfloor$。
   - 設前一段的最大結束時間 $\text{max\_l} = 0$。
   - 針對每個 segment：
     - 從排序後的 $V$ 中，找到首個滿足 $\text{First}[v] \ge \text{max\_l}$ 的變數，往後連續選取最多 $\text{segment\_cap}$ 個變數組成集合 $r$。
     - 更新 $\text{max\_l} = \max_{v_j \in r} \text{Last}[v_j]$。
     - 從 $S$ 抽出屬於 $r$ 的子序列 `sub_seq`，呼叫單 DBC 擺放演算法（如 BGP）得到段內排列 $p$，附加至 `R[i]`。
     - 從 $V$ 與 $S$ 移除已分配之變數與存取。
     - **尾段保護機制**：若剩餘 $|S| \le b_1$ 且 $|V| \le b_2$，直接將剩餘變數呼叫 `Placement(S)` 放入下一個 DBC `R[i+1]` 並結束，避免尾端產生過多零碎低使用率 DBC。
     - 若本段選取數小於 $\text{segment\_cap}$（找不到更多不重疊變數），跳出本 DBC 換下一個 DBC。
4. **退化特性**：當變數總數接近或等於 RTM 總容量（例如論文中的 DS7、DS8）時，$\text{segment\_cap} \approx N$，每 DBC 僅能容納 1 段，SG 會自然退化為與 AVG 等效。

---

### 3.3 SSM：Smooth Shrinking Method（Algorithm 3）

#### 動機與對比（對應 Figure 4 與 Figure 5）

在 Hybrid SPM 中，SRAM 容量有限（論文中為 256 個變數），因此必須挑出「移至 SRAM 後收益最大」的變數：

- **WA**：僅移動寫入次數最多的變數，忽略 shift 成本。
- **LMR**：僅移動當下關聯 shift 最多的變數，未考慮移除後其他變數相對位移與重新緊縮後的變化。
- **LWSR**：選取「shift 數 + 寫入次數」總和最大的變數。但如 Figure 4 所示，若移除 `g`（表面上佔 5 shifts），因為 `b -> g -> j` 原本是單調遞增路徑（位置 1 → 6 → 9），移除 `g` 後 `b -> j` 仍需跨過相同距離，真實減少的 shift 只有因右側變數前移 1 格所省下的 3 shifts；反之移除端點突刺 `j`（1 → 6 → 9 → 5 變為 1 → 6 → 5）可真實減少 6 shifts（25 → 19）。

#### 精確成本評估模型（Equations 2–10）

令 $T_w, T_r, T_s$ 分別為 RTM 的寫入、讀取與單次移位延遲；$N_{w_v}, N_{r_v}$ 為變數 $v$ 的讀寫次數。將變數 $v$ 移出 RTM 放入 SRAM 所節省的延遲成本定義為：

$$\text{cost}_v = \text{latency}_{v\_\text{on\_RTM}} - \text{latency}_{v\_\text{not\_on\_RTM}} = T_w \cdot N_{w_v} + T_r \cdot N_{r_v} + T_s \cdot Cs_v \quad \text{(Eq. 5)}$$

其中 $Cs_v$ 為移除 $v$（並將其右側變數左移 1 格填補空位）後，RTM 總 shift 次數的**精確減少量**：

$$Cs_v = N1_v + N2_v \quad \text{(Eq. 7)}$$

1. **第一部分 $N1_v$（包含 $v$ 的三變數子序列 $(AS_{i-1}, v, AS_{i+1})$）**：
   $$t_{AS_i} = |\text{Pos}_{AS_{i-1}} - \text{Pos}_{AS_i}| + |\text{Pos}_{AS_i} - \text{Pos}_{AS_{i+1}}| - |\text{Pos}_{AS_{i-1}} - \text{Pos}_{AS_{i+1}}| \quad \text{(Eq. 9)}$$
   $$N1_v = \sum_{i=1}^{|AS|-1} [AS_i = v] \times \left(t_{AS_i} + [t_{AS_i} = 0]\right) \quad \text{(Eq. 8)}$$
   - **物理解釋**：
     - 當 $v$ 位於 $AS_{i-1}$ 與 $AS_{i+1}$ 之外側（形成折返尖峰，例如 `(a, c, b)` 位置 `0 -> 2 -> 1`）時，$t_{AS_i} > 0$ 直接等於省下的來回折返距離（2 shifts）。
     - 當 $(AS_{i-1}, v, AS_{i+1})$ 位置單調遞增或遞減（例如 `(d, c, a)` 位置 `3 -> 2 -> 0`）時，三角不等式算出 $t_{AS_i} = 0$；但因為移除 $v$ 後右側變數（`d`）會往左緊縮 1 格，兩者距離縮短 1，故加上指示項 $[t_{AS_i} = 0] = 1$。
2. **第二部分 $N2_v$（跨越 $v$ 位置的兩變數子序列 $(AS_i, AS_{i+1})$）**：
   $$N2_v = \sum_{i=0}^{|AS|-2} \Big[ (\text{Pos}_{AS_i} > \text{Pos}_v \land \text{Pos}_{AS_{i+1}} < \text{Pos}_v) \lor (\text{Pos}_{AS_i} < \text{Pos}_v \land \text{Pos}_{AS_{i+1}} > \text{Pos}_v) \Big] \quad \text{(Eq. 10)}$$
   - **物理解釋**：凡是原本存取軌跡必須「跨過」$v$ 所在位置的相鄰存取對，在 $v$ 被移除且右側變數左移 1 格後，該次存取的移位距離必然精確減少 1。

#### 演算法流程（Algorithm 3）

給定初始 RTM 擺放 $P_{\text{RTM}}$ 與 SRAM 容量 $N$（可存變數數），重複以下步驟 $N$ 次：

1. **合併連續重複存取**：將存取序列 `AS` 中連續相同的變數（如 `a, a, a`）合併為單次 `a`，因連續存取同一變數不會產生任何 shift。
2. 依 Eq. 5–10 計算所有仍在 RTM 中的變數之 $\text{cost}_v$，選出 $\text{cost}_{v^*}$ 最大的變數 $v^*$。
3. 將 $v^*$ 移入 $P_{\text{SRAM}}$，從 $V$、$P_{\text{RTM}}$（右側變數左移緊縮）與 `AS` 中移除 $v^*$。

---

## 4. 實驗設定與核心結果總覽

### 4.1 實驗配置（Section 5.1）

| 項目               | 論文設定                                                                                                                                                |
| :----------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **模擬器**         | 兩套自研模擬器（Pure RTM 模擬器用於 BGP/SG；Hybrid SPM 模擬器用於 SSM）                                                                                 |
| **變數大小**       | 8 bytes（64 bits）                                                                                                                                      |
| **RTM 規格**       | 32 個 DBC；每 DBC 64 條 tape；每條 tape 512 bits → **每 DBC 存 512 變數，總計 16,384 變數（128 KB）**                                                   |
| **SRAM 規格**      | 2,048 bytes → **256 變數（2 KB）**                                                                                                                      |
| **基準測試程式**   | [MiBench](https://github.com/embecosm/mibench) 8 個應用（記為 DS1~DS8）：`fft`, `jpeg`, `susan`, `stringsearch`, `qsort`, `sha`, `patricia`, `dijkstra` |
| **Trace 規模**     | 變數數 2,000 ~ 16,384；存取序列長度 7,131 ~ 2,718,666                                                                                                   |
| **Trace 擷取工具** | [Intel Pin](<https://en.wikipedia.org/wiki/Pin_(computer_program)>) 動態二進位插樁工具                                                                  |

### 4.2 論文三大實驗主要量化結果（Section 5.2）

#### 實驗一：Pure RTM 資料擺放策略比較（Figure 6）

以平均每指令移位次數（shifts per instruction）評估 `FCFS`、`SOA`、`SR`、`BGP`：

- **BGP 較 FCFS**：平均減少 **60.47%** shifts
- **BGP 較 SOA**：平均減少 **51.48%** shifts
- **BGP 較 SR**：平均減少 **17.64%** shifts

#### 實驗二：Hybrid SPM 縮減方法比較（Figure 7）

以 shifts/inst、latency/inst (ns)、energy/inst (nJ) 評估 `FCFS`（不移至 SRAM）、`WA`、`LMR`、`LWSR`、`SSM`：

| SSM 相較於基準方法 | Shifts 減少（平均） | Latency 減少（平均） | Energy 減少（平均） |
| :----------------- | :-----------------: | :------------------: | :-----------------: |
| **vs. FCFS**       |     **91.10%**      |      **84.62%**      |     **99.99%**      |
| **vs. WA**         |     **78.61%**      |      **65.68%**      |     **64.95%**      |
| **vs. LMR**        |     **30.26%**      |      **15.05%**      |     **14.82%**      |
| **vs. LWSR**       |     **22.12%**      |      **9.43%**       |      **8.92%**      |

#### 實驗三：多 DBC 分組與逐步組合效能（Figure 8）

比較 `AVG+BGP`、`SG+BGP`、`SG+BGP+SSM` 之 shifts 與 DBC 使用數：

- **Shift 減少**：`SG+BGP` 較 `AVG+BGP` 最高減少 **36.87%** shifts（出現在 DS4）。
- **DBC 使用數節省**（預設 32 DBCs）：
  - `AVG`：全部 DS1~DS8 皆使用 **32** 個 DBC。
  - `SG`：DS1~DS8 分別僅使用 **27, 24, 30, 23, 24, 27, 32, 32** 個 DBC（最低僅需 **23** 個 DBC，節省 28.1% 硬體資源；DS7 與 DS8 因變數數逼近或填滿 16,384 容量而退化回 32 個 DBC）。
- **整體最佳**：`SG+BGP+SSM` 在全部 8 個基準測試中均取得最低 shift 數。

---

## 5. 論文潛在細節缺口與復現關鍵洞察

在設計復現實驗時，有五個論文內文未完全展開的技術細節需特別留意：

1. **硬體延遲與能耗常數未列出**：6 頁會議論文中未附上 $T_r, T_w, T_s$（ns）與 $E_r, E_w, E_s$（pJ/nJ）的數值表（包含 SRAM 與 RTM）。因此復現時應將這些參數外置於設定檔，並優先以**無參數依賴的指標（Shifts 與 #DBCs）**作為核心驗證基準。
2. **多 DBC 下的初始存取埠位置**：驗證 Figure 2 時可發現，若每個 DBC 的 access port 初始對齊於 `0x0`，PT2（`[f,a,b,c,d,e]`）首次存取 `a`（位置 `0x1`）計入 1 次 shift，總計正好為 46 shifts（與論文 Figure 2(e) 完全吻合）。
3. **Eq. 8 的邊界存取項**：論文 Eq. 8 的求和索引寫為 $i=1 \dots |AS|-1$（中間三元組），但若目標變數 $v$ 恰好出現在序列最開頭（$i=0$）或最結尾（$i=|AS|-1$），移除 $v$ 亦會消除端點相鄰移位距離 $|Pos_v - Pos_{AS_1}|$ 或 $|Pos_{AS_{-2}} - Pos_v|$，程式實作時需一併計入以確保 $Cs_v$ 精確等於 Eq. 6。
4. **SSM 的運算複雜度**：若存取序列長度達 $2.7 \times 10^6$ 且需迭代 256 次，單純每輪掃描 $O(|V| \cdot |AS|)$ 會極為耗時。實作上可於每輪僅做**單次線性掃描 $O(|AS|)$** 同時累計所有變數的 $N1_v$，並利用前綴和／差分陣列（Fenwick Tree / Prefix Sum）在 $O(|AS| + |V|)$ 內一次算出所有變數的 $N2_v$，速度可提升數百倍！
5. **MiBench 與 DS1~DS8 的對應順序與變數密度**：論文列舉了 8 個 MiBench 程式（`fft, jpeg, susan, stringsearch, qsort, sha, patricia, dijkstra`）並記為 DS1~DS8，但未明確說明各程式使用的輸入規模（small/large）與確切編譯選項，實測變數數與存取序列長度會隨架構（ARM64 vs x86-64）及追蹤工具（Valgrind vs Intel Pin）而略有差異。

## 6. 本專案實測復現結果摘要（MiBench 8 程式）

本專案已透過 [repro/run_repro.py](repro/run_repro.py) 完成所有論文範例（Figure 2–5）100% 數值驗證，並使用原生 Valgrind Lackey 擷取 8 個真實 MiBench 程式（各 94,041–200,000 筆記憶體存取，8,540–15,166 個變數）完成模擬，結果存於 [repro/results_mibench/](repro/results_mibench/)：

| 實驗項目                        | 對照組                 | 論文平均降幅 | 本專案實測平均降幅 | 趨勢一致性                                       |
| :------------------------------ | :--------------------- | :----------: | :----------------: | :----------------------------------------------- |
| **Exp 1 (Fig 6)** Pure RTM 擺放 | BGP vs. FCFS           |    60.47%    |     **79.32%**     | 完全一致（8/8 程式皆為 `BGP < SR < SOA < FCFS`） |
| **Exp 1 (Fig 6)** Pure RTM 擺放 | BGP vs. SOA            |    51.48%    |     **52.13%**     | 高度吻合（差距僅 0.65%）                         |
| **Exp 1 (Fig 6)** Pure RTM 擺放 | BGP vs. SR             |    17.64%    |     **21.80%**     | 高度吻合                                         |
| **Exp 2 (Fig 7)** Hybrid SPM    | SSM vs. FCFS (Shifts)  |    91.10%    |     **91.05%**     | 幾乎一致（差距 0.05%）                           |
| **Exp 2 (Fig 7)** Hybrid SPM    | SSM vs. WA (Shifts)    |    78.61%    |     **78.48%**     | 幾乎一致（差距 0.13%）                           |
| **Exp 2 (Fig 7)** Hybrid SPM    | SSM vs. LMR (Shifts)   |    30.26%    |     **36.57%**     | 一致（Latency -30.58%、Energy -33.06%）          |
| **Exp 2 (Fig 7)** Hybrid SPM    | SSM vs. LWSR (Shifts)  |    22.12%    |     **7.58%**      | 方向一致（Latency -6.69%、Energy -6.95%）        |
| **Exp 3 (Fig 8)** 組合最佳化    | SG+BGP+SSM vs. AVG+BGP |     最佳     |     **69.01%**     | 8/8 程式皆大幅降低 Shift                         |

- **SG 的 DBC 節省退化現象實證**：在本次 200k 存取擷取中，8 個 MiBench 程式的相異變數數皆介於 8,540–15,166（超過總容量 16,384 的一半），使得每個 DBC 的平均分配數 $\lceil |V|/32 \rceil > 256$、$\lfloor 512 / \text{segment\_cap} \rfloor = 1$，因此 SG 依演算法設計自然退化為每 DBC 1 段（32 個 DBC），與論文第 5.2 節所述 DS7/DS8 退化行為完全相符；若使用變數數較少（如 2,000–6,000）的 Trace 區段，SG 即可顯著節省 DBC 數量。
