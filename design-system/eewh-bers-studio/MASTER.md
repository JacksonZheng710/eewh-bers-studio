# Design System Master File — EEWH-BERS Studio

> **LOGIC:** 實作任何頁面或元件前，先檢查 `design-system/eewh-bers-studio/pages/[page-name].md`。  
> 若存在頁面覆寫檔，以該檔為準；否則嚴格遵循本 Master 檔案規範。

---

- **Project:** EEWH-BERS Studio（台灣綠建築空調 EAC 與建築能效評估系統）
- **Updated:** 2026-12-21
- **Category:** Architectural Energy Workbench（Data-Dense Engineering Desktop App）
- **Design Dials:** Variance `4/10`（Balanced / Structured）｜ Motion `3/10`（Subtle, 150–200ms）｜ Density `8/10`（Dense / Engineering Dashboard）
- **Token Files:** [`tokens.json`](./tokens.json)（W3C DTCG）、[`tokens.css`](./tokens.css)（亮／暗雙主題 CSS Custom Properties）
- **Full UX & Screen Spec:** [`docs/ui-ux-spec.md`](../../docs/ui-ux-spec.md)

---

## 1. Visual Direction & Brand Differentiation

- **風格定位**：**Architectural Energy Workbench（高密度工程工作台）**——採 `Data-Dense Dashboard + App Shell` 模式，強調數字掃視速度、鍵盤效率與公式可信度；不採用行銷型大圓角、大面積毛玻璃或浮誇動效。
- **與 `PASC-TW` 品牌區隔**：`PASC-TW` 為松下科技藍（`#0057B8`）；`EEWH-BERS Studio` 以**建築冷灰白畫布（`#F8FAFC` / `#FFFFFF`）**承載長時間算表閱讀，以**永續翡翠綠（`#047857` / `#059669`）**作為主操作與合規語意色，搭配**深石板灰（`#0F172A` / `#334155`）**強化專業結構感。

---

## 2. Color Palette（Light Default + Dark OLED Slate）

> **WCAG AA 硬性規則**：正文與次要文字對背景對比至少 **4.5:1**；主按鈕文字對背景對比至少 **4.5:1**；不可僅以顏色傳達合格／超標／錯誤，必須搭配 Lucide SVG 圖示與文字標籤。

| Semantic Role | Light Mode（預設） | Dark Mode（`[data-theme="dark"]`） | CSS Variable | 用途 |
| :--- | :--- | :--- | :--- | :--- |
| **App Background** | `#F8FAFC` | `#0F172A` | `--color-background` | 應用程式底層畫布 |
| **Surface / Card** | `#FFFFFF` | `#1B2336` | `--color-card` | 表格、卡片、Detail Drawer 表面 |
| **Muted Surface** | `#F1F5F9` | `#272F42` | `--color-muted` | 表頭、側欄、次級工具帶 |
| **Primary / Brand** | `#047857` | `#22C55E` | `--color-primary` | 唯一實心主按鈕（如「計算」）、作用中導覽 |
| **On Primary** | `#FFFFFF`（5.48:1） | `#0F172A`（8.92:1） | `--color-on-primary` | 主按鈕與強調徽章文字 |
| **Primary Hover** | `#065F46` | `#4ADE80` | `--color-primary-hover` | 主操作 hover 態 |
| **Accent Soft Wash** | `rgba(5, 150, 105, 0.10)` | `rgba(34, 197, 94, 0.16)` | `--color-accent-soft` | 選中列、作用中分頁底色 |
| **Foreground** | `#0F172A` | `#F8FAFC` | `--color-foreground` | 主正文與表格數值 |
| **Muted Foreground** | `#475569` | `#94A3B8` | `--color-muted-foreground` | 單位、欄位說明、副標 |
| **Border** | `#E2E8F0` | `#334155` | `--color-border` | 表格格線、卡片與側欄分隔線 |
| **Border Strong** | `#CBD5E1` | `#475569` | `--color-border-strong` | 輸入框邊框、Hover 邊框 |
| **Focus Ring** | `#059669` | `#4ADE80` | `--color-ring` | 鍵盤焦點外框（2px solid + offset） |
| **Status: Pass / Done** | `#047857` / `#ECFDF5` | `#4ADE80` / `rgba(34,197,94,0.16)` | `--status-ok-fg` / `--status-ok-bg` | 已計算最新、達標（✓） |
| **Status: Stale / Warn** | `#B45309` / `#FEF3C7` | `#FBBF24` / `rgba(251,191,36,0.16)` | `--status-warn-fg` / `--status-warn-bg` | 結果過期、待覆核、接近門檻（! / ?） |
| **Status: Error / Fail** | `#DC2626` / `#FEE2E2` | `#F87171` / `rgba(239,68,68,0.18)` | `--status-danger-fg` / `--status-danger-bg` | 必填缺漏、低於法定基準（✗） |
| **Status: Info / Scenario** | `#0369A1` / `#E0F2FE` | `#38BDF8` / `rgba(56,189,248,0.16)` | `--status-info-fg` / `--status-info-bg` | 方案差異標籤、公式來源提示 |

### BERS 能效等級語意色階（1+ ～ 7 級）

> 等級顯示一律採 **「色票＋文字等級（如 `1+ 級`）＋數值區間」**，確保色覺障礙者與黑白列印皆可正確判讀。

| 等級 | 意義 | Light 標籤色（底 / 字） |
| :--- | :--- | :--- |
| `1+` | 近零碳建築 | `#065F46` / `#FFFFFF` |
| `1` | 優良能效 | `#047857` / `#FFFFFF` |
| `2` | 良好能效 | `#15803D` / `#FFFFFF` |
| `3` | 尚佳能效 | `#4D7C0F` / `#FFFFFF` |
| `4` | 基準能效 | `#A16207` / `#FFFFFF` |
| `5` | 偏低能效 | `#C2410C` / `#FFFFFF` |
| `6` | 較差能效 | `#B91C1C` / `#FFFFFF` |
| `7` | 待改善 | `#7F1D1D` / `#FFFFFF` |

---

## 3. Typography & Numeric Discipline

- **UI 無襯線字體**：`"IBM Plex Sans", "Noto Sans TC", "Microsoft JhengHei UI", system-ui, sans-serif`
- **數值／型號／公式等寬字體**：`"JetBrains Mono", "Fira Code", ui-monospace, monospace`
- **全域數值規則**：所有表格數值、KPI 數字、百分比與計算公式強制套用：
  ```css
  font-variant-numeric: tabular-nums;
  ```
- **字級比例（Density 8/10）**：
  - 頁面標題：`18px` / `600` / line-height `1.35`
  - 區塊標題：`14px` / `600` / line-height `1.4`
  - 表格與表單正文：`13px`～`14px` / `400` / line-height `1.45`
  - KPI 數字：`20px`～`24px` / `600` / mono + `tabular-nums`
  - 單位與輔助提示：`12px` / `400`（不小於 12px）

---

## 4. Spacing, Density & Surface Specs

*Density: `8/10` — Dense / Engineering Dashboard*

| Token | Value | 用途 |
| :--- | :--- | :--- |
| `--space-xs` | `2px` | 緊密數值與單位間距 |
| `--space-sm` | `4px` | 圖示與文字間距、徽章內距 |
| `--space-md` | `8px` | 元件間距、格線 gap、緊湊按鈕內距 |
| `--space-lg` | `12px` | 卡片內距、表單群組間距 |
| `--space-xl` | `16px` | 頁面主邊距、Detail Drawer 內距 |
| `--space-2xl` | `24px` | 區塊分隔 |
| `--radius-sm` | `4px` | 表格儲存格選取框、徽章 |
| `--radius-md` | `6px` | 按鈕、輸入框、分頁膠囊 |
| `--radius-lg` | `8px` | 卡片、面板、彈窗 |
| `--row-height` | `36px` | 高密度工程資料表標準行高 |
| `--rail-width` | `248px` | 左側流程大綱寬度（可收合至 56px） |
| `--drawer-width` | `380px` | 右側滑出 Detail Drawer 寬度 |

---

## 5. Motion & Interaction Rules

- **原則**：工程軟體以「零輸入延遲」為最高優先；不使用頁面捲動展示型動畫。
- **轉場時長**：Hover / Focus / 分頁切換 `150ms ease-out`；右側 Detail Drawer 滑出／收合 `200ms cubic-bezier(0.2, 0, 0, 1)`。
- **無障礙降動效**：嚴格遵守 `@media (prefers-reduced-motion: reduce)`，關閉所有非必要位移動畫。
- **禁止抖動**：Hover 不可改變元件寬高或使用會擠壓版面的 `scale` 變形；所有按鈕固定預留 loading 寬度避免版面位移（CLS = 0）。

---

## 6. Anti-Patterns & Pre-Delivery Checklist

### 禁止事項（Do NOT Use）
- ❌ 使用 Emoji 作為 UI 圖示（統一使用 Lucide SVG 並附 `aria-hidden="true"` 或無障礙標籤）
- ❌ 單純靠顏色區分合格／超標／錯誤
- ❌ 讓使用者填 50 台設備時開 50 次 Modal 彈窗（必須使用可貼上的高密度表格＋右側 Drawer）
- ❌ 驗證失敗時清空使用者已輸入的表單內容
- ❌ 隱藏鍵盤焦點外框（`outline: none` 且無替代 focus ring）
- ❌ 結果已過期（stale）卻沒有明顯提示就允許輸出正式報表

### 上線前檢查清單
- [ ] 全介面亮／暗雙主題通過 `tokenContrast` 自動測試（正文與按鈕 ≥ 4.5:1）
- [ ] 所有圖示統一來自 Lucide SVG，無 Emoji 混用
- [ ] 表格所有數字欄位均啟用 `tabular-nums` 並右對齊
- [ ] 支援鍵盤方向鍵／`Tab`／`Enter` 填表，以及從 Excel `Ctrl+C / Ctrl+V` 多格貼上
- [ ] 所有錯誤皆提供底部「檢核訊息列」可點擊直達並聚焦至出錯儲存格
- [ ] 任何可點擊元素均具 `cursor: pointer` 與清楚的 `:focus-visible` 樣式
- [ ] 視窗寬度於 `1024px`、`1280px`、`1440px`、`1920px` 下皆無破版或意外水平捲軸
