# EEWH-BERS Studio（台灣綠建築空調 EAC 與建築能效評估系統）

> **目前階段**：MVP v0.1.0 已完成可運作核心引擎、桌面工作台 UI、Excel／PASC 匯入與三格式報表輸出（`.xlsx`／`.docx`／`.pdf`）。
> - 架構藍圖：[docs/architecture-blueprint.md](./docs/architecture-blueprint.md)
> - 架構決策紀錄：[docs/decision-log.md](./docs/decision-log.md)
> - UI/UX 介面與互動規格：[docs/ui-ux-spec.md](./docs/ui-ux-spec.md)
> - 設計系統主檔：[design-system/eewh-bers-studio/MASTER.md](./design-system/eewh-bers-studio/MASTER.md)

## 核心功能（v0.1.0 MVP）

- **模組化雙模式**：支援「僅算綠建築空調 EAC」精簡模式與「完整建築能效評估 BERS（BERSn 2024／E-BERSe 2024）」模式自由切換。
- **混合空調 EAC 引擎**：支援冰水主機（2.1 主機 COP/COPci、2.2 風機 PFi/PFci、2.3 水泵 PPi/PPci、冷卻水塔、表 2-4.8 節能技術 Rm）＋ VRF（等效配管損耗與連結率檢核）＋ 個別／箱型空調（表 2-4.14a／2-4.16 面積加權）混搭計算。
- **照明 EL ＋ 雙軌外殼 EEV ＋ BERS 總評**：支援空間與燈具清單計算、外殼「外部值直入／內建簡易自算」雙軌保留切換，並完整算至 `SI*`、`SCORE`、`EUIn/EUIg/EUImax`、`EUI*`、`CEI*`、`TEUI` 與 `1+～7` 級。
- **原生多方案對照**：同一棟建物共用空間面積，可建立「改善前／改善後／設計方案 A·B」並排比較節能率、年節電量與減碳量。
- **Excel 直接匯入精靈 ＋ 剪貼簿貼上 ＋ PASC-TW 匯入**：支援直接上傳 `.xlsx` 自動辨識工作表與欄位對應，亦支援在表格中直接 `Ctrl+V` 多列貼上或匯入 `PASC-TW` 專案資料夾。
- **三格式報表輸出**：官方對應 7 工作表 `.xlsx`（保留動態合計／效率比／BERS 公式）、可編輯 `.docx` 評定申請書草稿（附照片／平面圖佔位區）、以及支援繁體中文的離線 `.pdf` 報告。

## 快速啟動

### 1. 啟動 Python 計算引擎

```powershell
cd packages\engine
pip install -e ".[dev]"
python -m eewh_bers
```

預設監聽 `http://127.0.0.1:8788`。執行單元測試：

```powershell
cd packages\engine
python -m unittest discover -s tests -v
```

### 2. 啟動桌面工作台 UI

```powershell
cd apps\desktop
npm install
npm run dev:ui
```

開啟 `http://127.0.0.1:5188` 即可操作；或以 Electron 桌面版啟動（會自動拉起 Python 引擎）：

```powershell
cd apps\desktop
npm run build
npm run electron
```

## 機密資料守則

本倉庫**僅存放程式碼、法規公開係數表、空白報表範本與去識別化測試案例**。嚴禁將任何真實客戶／公部門標案的評定書、圖說（`.dwg`/`.dxf`）、現況照片或未去識別化的 Excel／Word 檔案提交至 Git。
