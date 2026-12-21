# 跨平台開發與打包指南（Windows & macOS）

本專案採用純跨平台技術棧（Electron + React + Python FastAPI），**完全不依賴 Windows Excel/Word COM**，可同時建置 Windows（`.exe`）與 macOS（`.dmg` / `.zip`）獨立安裝檔。

---

## 一、最省事的發版方式：GitHub Actions 雲端自動打包

即使本機沒有 Mac，只要推送版本標籤（Tag），[release.yml](../.github/workflows/release.yml) 就會自動在雲端的 `windows-latest` 與 `macos-latest` 上：
1. 跑完 Python 單元測試
2. 用 PyInstaller 將 Python 計算引擎打成獨立可執行檔（目標電腦**不需安裝 Python**）
3. 打包成 Windows `.exe`（x64）與 macOS Apple Silicon `.dmg` / `.zip`（arm64）
4. 自動掛載到 GitHub Private Repo 的 **Releases** 供下載

觸發指令：
```bash
git tag v0.1.0
git push origin v0.1.0
```
（也可至 GitHub 網頁 → **Actions** → **Release — Windows & macOS Installers** → 點 **Run workflow** 手動試包下載 Artifact。）

---

## 二、在 Mac 本機開發與打包

環境需求：Node.js 22、Python 3.12（請確認 Node 與 Python 同為 `arm64` 或同為 `x64`，勿混用 Rosetta）。

```bash
# 1. 安裝 Python 引擎與 PyInstaller
cd packages/engine
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]" pyinstaller

# 2. 開發模式啟動（自動呼叫本機 python3 啟動引擎）
cd ../../apps/desktop
npm ci
export EEWH_PYTHON="$(cd ../../packages/engine && pwd)/.venv/bin/python"
npm run build && npm run electron

# 3. 本機打包獨立 .dmg（不依賴使用者 Mac 上的 Python）
npm run pack:mac
```

---

## 三、macOS 簽章與公證說明

- **自己或團隊內部使用（免付費）**：目前 `release.yml` 預設未簽章（`CSC_IDENTITY_AUTO_DISCOVERY: false`）；首次開啟 App 若遇 macOS 安全提示，對 App 按右鍵選「打開」（或至「系統設定 → 隱私權與安全性」允許）即可正常執行。
- **未來對外公開分發給外部客戶**：建議申請 Apple Developer 帳號，將 `CSC_LINK`、`CSC_KEY_PASSWORD`、`APPLE_ID`、`APPLE_APP_SPECIFIC_PASSWORD`、`APPLE_TEAM_ID` 設定於 GitHub Repository Secrets（絕不可提交至 Git），即可啟用正式簽章與 Apple Notarization 公證。

---

## 四、跨平台中文字型對照（PDF 輸出）

`packages/engine/eewh_bers/report/pdf_export.py` 已內建自動偵測：
- Windows：`C:\Windows\Fonts\msjh.ttc`（微軟正黑體）
- macOS：`/System/Library/Fonts/PingFang.ttc`（蘋方-繁）→ `STHeiti Medium.ttc`
- Linux / CI：Noto Sans CJK → ReportLab 內建 `MSung-Light` CID 字型
