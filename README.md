# EEWH-BERS Studio

**台灣綠建築空調（EEWH EAC / RS42）與建築能效評估系統（BERSn / E-BERSe 2024）桌面工作台**

[![Release](https://img.shields.io/github/v/release/JacksonZheng710/eewh-bers-studio?label=最新版本&color=0d9488)](https://github.com/JacksonZheng710/eewh-bers-studio/releases/latest)
[![Platform](https://img.shields.io/badge/平台-Windows%20%7C%20macOS-1e293b)](https://github.com/JacksonZheng710/eewh-bers-studio/releases/latest)
[![Offline](https://img.shields.io/badge/運作模式-100%25%20本機離線-0284c7)](#)

由 **國立高雄師範大學（NKNU）｜國立勤益科技大學（NCUT）｜A.C.E Lab** 共同研發，專為建築師、冷凍空調技師、綠建築／能效評定機構與審查委員設計的單機離線評估與報表自動產製工具。

---

## 立即下載安裝（一般使用者）

前往 **[Releases 最新版本頁面](https://github.com/JacksonZheng710/eewh-bers-studio/releases/latest)** 下載對應作業系統的檔案（免安裝 Python、免裝 Node.js，下載即用）：

| 作業系統 | 推薦下載檔案 | 說明 |
| :--- | :--- | :--- |
| **Windows 10 / 11（64-bit）** | `EEWH-BERS Studio Setup *.exe` | 標準安裝檔，會建立桌面與開始功能表捷徑 |
| **Windows 10 / 11（免安裝版）** | `EEWH-BERS Studio-*-win.zip` | 解壓縮後直接執行 `EEWH-BERS Studio.exe`，適合公司電腦或隨身碟攜帶 |
| **macOS（Apple Silicon / Intel）** | `EEWH-BERS Studio-*.dmg` | 掛載後拖進「應用程式（Applications）」資料夾即可使用 |

### 首次開啟安全性提示（未簽章應用程式）

本軟體為學術研究與工程實務開源發布，尚未購買商業程式碼簽章憑證，首次執行時系統會跳出安全提示，依下列步驟放行一次即可：

- **Windows（Microsoft Defender SmartScreen）**：跳出「Windows 已保護您的電腦」視窗時，點選左側 **「其他資訊」** → 再按 **「仍要執行」**。
- **macOS（Gatekeeper）**：若顯示「無法驗證開發者」，請開啟 **系統設定 → 隱私權與安全性**，拉到最下方點選 **「仍要打開」**（或於終端機執行 `xattr -cr "/Applications/EEWH-BERS Studio.app"`）。

---

## 核心功能亮點

### 1. 雙分頁融合架構・全年代 9 大制度／47 種評估方法
- **綠建築 EEWH 分頁**：整合「多方案空調工作台（EEWH 2023 v3.13 / 2019 第三版二刷，涵蓋 `BC` / `RS` / `GF` 之 `EAC`、`RS42`、`Ren2`、備載機 `backupUnits`、`BW` 立面折減、`SA11`、`FMe`、熱回收）」與 **2026 / 2023 / 2019 / 2015 / 2012 綠建築手冊＆建築技術規則** 全年代評估方法。
- **建築能效 BERS 分頁**：整合「多方案 BERS 工作台（外殼 `EEV` / 空調 `EAC` / 照明 `EL` / 再生能源 `EF`·`γ` / 並排比較）」與 **2024 BERS 全法（新建 BERSn、既有 BERSe 電費單、住宅 R-BERSn、更新 RU、老屋延壽 ERP）** 及 **2022 BERS／EB 既有制度**，完整輸出 `SI*`、`SCORE`、`EUI*`、`CEI*`、`TEUI` 與 `1+～7` 級能效標示。

### 2. 混合空調引擎與精細參數
- 支援 **中央冰水主機**（2.1 主機 `COP/COPci`、2.2 風機 `PFi/PFci`、2.3 水泵 `PPi/PPci`、冷卻水塔、表 2-4.8 節能技術 `Rm`）＋ **VRF 多聯式系統**（含等效配管長 `Leq` 與各廠牌自訂管損表、連結率檢核）＋ **個別／箱型空調**（表 2-4.14a / 2-4.16 面積加權）混搭計算。
- 內建 **逐時負荷貼上 → 自動萃取尖峰負荷（HSC）** 與綠建築第六章檢核表（表 1、表 2、表 3、表 5）自動填入。

### 3. 官方原版母版原位填入（多方案 7 表單＋全年代 30 份官方 Word）
直接保留官方原始排版、全文件標楷體／Times New Roman 與自動上下標字型、以及 Excel 動態公式，一鍵批次匯出並可直接開啟輸出資料夾：
- EEWH 官方原版 Excel（2023 v3.13 14 工作表 / 2019 v3 13 工作表）與全年代 47 法官方版面 Excel／審查比對 Excel
- **30 份內政部官方 Word 評定書原版母版**（涵蓋 EEWH 2012–2026、BERS 2022–2024、BERSe、R-BERSn、RU、ERP）
- 空調系統節能計畫與檢核表（Word，含第六章 HSC 檢核表）與 TABC E-BERSe 2024 建築能效評定申請書
- **表 2-4.8 佐證照片與控制說明自動入表**：支援圖片上傳自動壓縮、一鍵套用台灣常見控制規格範本，以及附錄照片（每頁 2 張含圖說）自動嵌入 Word。

### 4. 審查模式、評定書自動解析、條文勘誤與離線圖說讀取
- **審查模式（Review Mode）**：一鍵匯入 **申請人 PDF／Word 評定書** 自動萃取主張值並逐項複算比對誤差，開啟法規自動化稽核並一鍵匯出 **審查意見表 Excel**。
- **條文出處查詢、內建手冊 PDF 跳頁 & 18 處官方格式勘誤表**：每套方法皆附完整手冊公式條文頁碼對照與全部手冊檢索，指定本機官方手冊資料夾後點擊頁碼即可於軟體內直接開啟並跳至該頁（`#page=N`）。
- **47 法命名方案並排 Diff 比較 & 雙工作台一鍵互通**：47 法任一方法皆可存多組方案並排比較（結果差異自動標紅、表格逐列 Diff），並可一鍵將多方案工作台（含 VRF 管損／表 2-4.8）或計算工具算出的 `EEV / EAC / EL` 直接灌入 47 法主表單。
- **舊版 `.eewh` 專案檔無痛直開 & 當機自動復原**：直接開啟或拖曳舊版《日常節能綠建築軟體》專案檔即可自動轉入全部方法、方案與審查主張值；匯出前自動檢核空白專案欄位與未改預設值，點擊錯誤提示一鍵跳轉欄位。
- **100% 純離線 PDF / DXF 圖說讀取（＋選配校內 AI 視覺補讀）**：預設純本機解析不外洩圖檔；遇複雜無文字層 PDF 時可由使用者主動啟用校內 AI 視覺補讀（含內建自簽憑證 `ai_root.crt` 驗證）。

### 5. 工程級工作流體驗
- **多方案並排比較**：同一建物共用空間面積，右鍵支援複製／刪除／切換改善前、改善後與設計方案。
- **專案存檔與防呆**：支援 `.eewh.json` 存檔、直接拖曳檔案進視窗開啟、最近開啟紀錄、本機自動備份、匯出前空白欄位檢查與快速補填視窗。
- **操作快捷鍵**：`Ctrl+S` 存檔、`Ctrl+Shift+S` 另存、`Ctrl+O` 開啟、`Ctrl+Z` 復原、`Ctrl+Y` 重做、表格直接 `Ctrl+V` 從 Excel 多列貼上。
- **自動更新檢查與除錯日誌**：內建 GitHub Releases 版本檢查與本機 `crash.log` 檢視工具，完全不主動回傳任何專案資料。

---

## 5 分鐘快速上手

1. **建立或開啟專案**：點選左上角 **「新案」** 選擇範本（空白專案 / 中央冰水辦公樓 / VRF 住宅教學樓），或直接將 `.eewh.json` 拖進視窗。
2. **切換評估模式**：於頂部選單選擇 **「綠建築空調（EEWH 2023 / 2019）」** 或 **「建築能效（BERSn / E-BERSe）」**。
3. **輸入或匯入資料**：
   - 支援 **Excel 匯入精靈**（自動辨識工作表與欄位）與 **離線 PDF / DXF 圖說讀取**。
   - 也可直接在各表格中按 `Ctrl+V` 從現有 Excel 貼上多列資料。
4. **上傳佐證照片與節能控制說明**：在空調頁籤「表 2-4.8 節能技術」中套用標準控制範本並上傳系統圖／現場照片。
5. **審查檢核並匯出報表**：點選頂部 **「審查」** 確認無紅燈錯誤 → 前往 **「報表匯出」** 勾選所需官方表單 → 補齊空白欄位提醒 → 一鍵批次產出並點擊 **「開啟輸出資料夾」**。

---

## 開發者本機編譯與執行

### 環境需求
- Python 3.11+（建議 3.12）
- Node.js 20+

### 1. 啟動 Python 計算引擎與測試

```powershell
cd packages\engine
pip install -e ".[dev]"
python -m unittest tests.test_engine tests.test_suite_integration tests.test_zero_gap_parity -v
python -m eewh_bers
```

預設監聽 `http://127.0.0.1:8788`。

### 2. 啟動桌面工作台 UI

```powershell
cd apps\desktop
npm install
npm run dev:ui
```

開啟 `http://127.0.0.1:5188` 進行開發；或以 Electron 桌面版啟動：

```powershell
cd apps\desktop
npm run build
npm run electron
```

### 3. 打包獨立執行檔

```powershell
cd apps\desktop
npm run pack:win   # Windows .exe + 免安裝 .zip
npm run pack:mac   # macOS .dmg + .zip（需於 macOS 執行）
```

> 本專案已設定 GitHub Actions（[.github/workflows/release.yml](./.github/workflows/release.yml)），推送 `v*` 標籤（如 `v1.0.2`）即自動於雲端建置 Windows 與 macOS 安裝檔並發布至 Releases。

---

## 延伸閱讀與技術文件

- 架構藍圖：[docs/architecture-blueprint.md](./docs/architecture-blueprint.md)
- 架構決策紀錄：[docs/decision-log.md](./docs/decision-log.md)
- UI/UX 介面與互動規格：[docs/ui-ux-spec.md](./docs/ui-ux-spec.md)
- 設計系統主檔：[design-system/eewh-bers-studio/MASTER.md](./design-system/eewh-bers-studio/MASTER.md)

---

## 機密資料守則與免責聲明

- **機密與隱私保護**：本系統所有計算、圖說解析與報表產製均於使用者本機離線完成，不會上傳任何專案數據、圖檔或照片。本倉庫僅存放程式碼、法規公開係數表、零個資空白官方母版與去識別化回歸測試。
- **法規免責聲明**：本工具依內政部建築研究所公告之綠建築評估手冊（EEWH 2019 / 2023）與建築能效評估手冊（BERS 2024）公式建置，惟正式送審案件之數值認定、表單版本與法規解釋，仍應以主管機關（內政部建研所／財團法人台灣建築中心）最新公告與審查委員意見為準。

---

**開發團隊**：國立高雄師範大學（NKNU）｜國立勤益科技大學（NCUT）｜A.C.E Lab
