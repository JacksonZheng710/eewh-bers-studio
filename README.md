# EEWH-BERS Studio（台灣綠建築空調 EAC 與建築能效評估系統）

> **目前階段**：架構與 UI/UX 設計規劃定案（尚未實作應用程式碼）。完整規劃請見：
> - 架構藍圖：[docs/architecture-blueprint.md](./docs/architecture-blueprint.md)
> - 架構決策紀錄：[docs/decision-log.md](./docs/decision-log.md)
> - UI/UX 介面與互動規格：[docs/ui-ux-spec.md](./docs/ui-ux-spec.md)
> - 設計系統主檔：[design-system/eewh-bers-studio/MASTER.md](./design-system/eewh-bers-studio/MASTER.md)

## 專案定位

本系統為自有／顧問團隊使用的**跨品牌**桌面計算與報表軟體，將台灣 **EEWH 綠建築日常節能空調指標（EAC）** 與 **建築能效評估系統（BERSn 新建／E-BERSe 既有專家評估）** 整合為同一套模組化系統：

- **單獨計算綠建築空調**：建立空間與空調系統即可獨立產出官方格式 EAC 計算書（`.xlsx`／`.pdf`）。
- **完整建築能效評估**：在同一個專案接續補填照明（EL）、外殼（EEV 雙軌自算或輸入）與分區面積，直接計算 EUI／SCORE／能效等級（1+～7 級）並產出評定申請書草稿（`.docx`）與計算表（`.xlsx`／`.pdf`）。
- **原生多方案比較**：同一建物支援「改善前（現況）／改善後（候選／標章）／設計方案 A、B」並排比較。

## 與 PASC-TW（松下熱負荷選機軟體）的邊界

- **PASC-TW (`ui-outline`)** 維持為松下品牌／經銷商專用的獨立專案與 Repo（熱負荷、DXF 圈選、松下選機，以及保留小幅維護的松下 DX／VRF 簡易 EAC）。
- **本專案 (`eewh-bers-studio`)** 為完全獨立的 Private Repo，涵蓋跨品牌冰水主機＋風機＋水泵＋VRF＋個別空調＋照明＋外殼與完整評定報表，並支援匯入 PASC-TW 專案檔（空間面積、熱負荷、輪廓）與通用 Excel 表格。

## 規劃技術棧

- **桌面端**：Electron + React + TypeScript（沿用已驗證的離線桌面架構）
- **計算與報表引擎**：Python + FastAPI（`pydantic`、`openpyxl`、`python-docx`、離線 PDF 輸出）
- **版控與發佈**：GitHub Private Repo + GitHub Actions 自動測試與打包 Windows 安裝檔（Releases）

## 機密資料守則

本倉庫**僅存放程式碼、法規公開係數表、空白報表範本與去識別化測試案例**。嚴禁將任何真實客戶／公部門標案的評定書、圖說（`.dwg`/`.dxf`）、現況照片或未去識別化的 Excel／Word 檔案提交至 Git。
