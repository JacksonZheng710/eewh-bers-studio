# 建築熱負荷、綠建築空調（EAC）與建築能效評估（BERS）系統架構藍圖

- **建立日期**：2026-12-21
- **決策狀態**：已確認架構共識（本階段僅定案文件，暫不動手改寫 `ui-outline` 或撰寫新系統程式碼）
- **關聯專案**：
  - 松下專用熱負荷與選機軟體：`PASC-TW Next`（`ui-outline`，獨立 Repo）
  - 自有跨品牌綠建築與能效系統：`eewh-bers-studio`（本 Repo，GitHub Private）

---

## 一、核心產品邊界與「1 拆 2、後 2 合 1」建議

針對「松下熱負荷軟體（`ui-outline`）」、「綠建築空調計算（EEWH-EAC）」與「建築能效評估系統（BERS：空調＋照明＋外殼→報表）」三項開發需求，定案採用 **「PASC-TW 獨立，EEWH-EAC 與 BERS 合併為單一模組化系統」** 的架構。

### 為什麼這樣切分最穩健

| 維度 | PASC-TW Next（松下專用） | EEWH-BERS Studio（綠建＋能效整合） |
| :--- | :--- | :--- |
| **商業歸屬與智財** | 松下品牌、授權條款與經銷商發佈；未來若須交付松下原始碼，獨立 Repo 無切割風險 | 自有／顧問團隊跨品牌工具，GitHub Private Repo 自主掌握版本與發佈 |
| **設備生態** | 松下原廠 2026 型錄（家用／店鋪／VRF），DX 為主 | 跨品牌全設備（冰水主機、冷卻水塔、風機、水泵、VRF、箱型、分離式、各式燈具與既有老舊銘牌） |
| **領域耦合度** | 核心是逐時熱負荷（ASHRAE RTS）與松下選機；內部保留小幅維護的 `VITE_FEATURE_EAC` 作為松下 DX／VRF 簡易估算賣點 | **EAC 本身就是 BERS 的空調子系統**；兩者共用建築基本資料、樓層／空間面積、空調設備清單，合併成單一系統可消除重複輸入與同步落差 |
| **報表目標** | PASC 熱負荷計算書（XLSX／PDF）與松下選機表 | EEWH-EAC 官方計算表（XLSX／PDF）、BERSn／E-BERSe 建築能效計算表與評定申請書（DOCX／PDF） |

```mermaid
flowchart LR
  subgraph PASC["PASC-TW Next（獨立 Repo／松下品牌）"]
    P1["ASHRAE RTS 熱負荷"]
    P2["DXF 空間圈選"]
    P3["松下選機（家用／店鋪／VRF）"]
    P4["輕量 DX-EAC（保留小幅維護）"]
    P1 --> P3
    P2 --> P1
    P3 --> P4
  end

  subgraph Bridge["標準資料交換（單向匯入）"]
    B1["PASC 專案 JSON / 通用 Excel"]
  end

  subgraph BERS["EEWH-BERS Studio（本 Repo／自有跨品牌）"]
    E1["建築基本資料 & 空間分區面積"]
    E2["多方案管理（改善前 / 改善後 / 方案 A·B）"]
    E3["空調 EAC 引擎（冰機＋風機＋水泵＋VRF＋個別）"]
    E4["照明 EL 引擎（燈具清單＋LPD＋控制係數）"]
    E5["外殼 EEV 雙軌（外部輸入 or 簡易自算）"]
    E6["BERS 總評引擎（EUI / SCORE / 1+~7級）"]
    R1["獨立輸出：EEWH-EAC 計算書（.xlsx/.pdf）"]
    R2["完整輸出：BERSn / E-BERSe 計算表＋評定書（.xlsx/.docx/.pdf）"]

    E1 --> E2
    E2 --> E3
    E2 --> E4
    E2 --> E5
    E3 --> R1
    E3 --> E6
    E4 --> E6
    E5 --> E6
    E6 --> R2
  end

  PASC --> Bridge --> E1
```

---

## 二、與 PASC-TW 的資料銜接契約（Bridge Spec）

`EEWH-BERS Studio` 不直接依賴 `ui-outline` 程式碼，但內建 **PASC-TW 專案匯入器**（對應 `ui-outline` 既有 `project.json` + `spaces/{spaceId}.json` 磁碟格式）與通用 Excel 匯入器：

| PASC-TW 來源欄位 | 對應 EEWH-BERS Studio 欄位 | 匯入說明 |
| :--- | :--- | :--- |
| `project.json`: `name`, `address`, `city` | `Building.meta`（案名、地址、氣候分區） | 依縣市自動對應台灣北／中／南氣候區，可覆寫 |
| `spaces/*.json`: `name`, `floor`, `count`, `floorAreaM2`, `floorHeightM`, `spaceType` | `Building.spaces[]`（樓層、名稱、數量、面積、用途初判） | 自動彙整樓地板面積並提示補填「耗能分區類別／免評估分區」 |
| `spaces/*.json`: `results`（設計冷房尖峰 `kW`） | `Space.designCoolingLoadKw`（供 EAC 負荷參考） | 保留來源標記與匯入時間戳，不覆蓋使用者手動修正值 |
| `spaces/*.json`: `lighting`（燈具瓦數／密度） | `Scenario.lighting.entries[]`（初稿） | 作為照明清單起點，供補齊燈具型號、盞數與控制係數 |
| `machineGroups`（若有松下選機） | `Scenario.hvac.systems[]`（VRF／個別空調初稿） | 匯入為一般跨品牌機組列，可繼續混搭他牌冰機或設備 |
| `spaces/*.json`: DXF 輪廓頂點（若有） | `Space.geometryPolygon`（保留待 Phase 2 顯示） | MVP 不繪圖，先無損保留於專案 JSON 中 |

---

## 三、目標技術架構與發佈模式

沿用已在 `ui-outline` 驗證過的離線桌面架構，確保在沒有網路或沒有安裝 Microsoft Excel／Word 的環境也能穩定計算與出表：

- **前端介面**：Electron + React + TypeScript（Vite 建置）
- **計算與報表後端**：Python 3.12 + FastAPI（本機 loopback 啟動，API-first 設計以保留未來轉內網 Web 彈性）
  - 資料驗證：`Pydantic v2`
  - Excel 報表：`openpyxl`（以官方版型為底版填值，**保留關鍵合計與驗算公式**）
  - Word 評定書：`python-docx` / `docxtpl`（依官方評定申請書範本自動套填表格、數據與文字段落）
  - PDF 輸出：離線 PDF 產生／轉換管線（支援一鍵定稿輸出與輸出前預覽）
- **專案存檔格式**：可攜式專案資料夾（`project.json` + `scenarios/*.json` + `assets/` + `exports/`），方便 NAS 備份、跨機傳遞與版次保存。
- **GitHub 與 CI/CD**：
  - 託管於 **GitHub Private Repo**（`JacksonZheng710/eewh-bers-studio`）。
  - 透過 **GitHub Actions** 執行 Python 單元／黃金案例回歸測試、TypeScript 型別檢查，並於推送版本標籤（如 `v0.1.0`）時自動打包 Windows 安裝檔發佈至 **GitHub Releases**。

### 建議倉庫目錄結構（未來實作時套用）

```text
eewh-bers-studio/
├── docs/                         # 架構藍圖、ADR 決策紀錄、法規公式規格、Golden 驗算紀錄
├── packages/
│   ├── engine/                   # Python FastAPI 引擎
│   │   ├── rulesets/             # 法規版本化參數庫（eewh_2023_bc, bers_2024, eberse_2024）
│   │   ├── models/               # Pydantic 專案、空間、多方案與設備 Schema
│   │   ├── calc/
│   │   │   ├── eac/              # 空調 EAC（冰機、風機、水泵、VRF、個別、表2-4.8、混合彙總）
│   │   │   ├── lighting/         # 照明 EL（燈具清單、空間 LPD、控制與節能係數）
│   │   │   ├── envelope/         # 外殼 EEV（外部數值直入 + 簡易外殼自算）
│   │   │   └── bers/             # EUI / EUI* / SCORE / 能效等級（1+~7級）與方案差異比較
│   │   ├── importers/            # Excel 匯入、PASC-TW JSON 匯入
│   │   ├── catalogs/             # 使用者可編輯之跨品牌設備庫／燈具庫管理
│   │   ├── report/               # Excel 公式套版、Word 評定申請書套印、PDF 輸出
│   │   └── tests/                # 單元測試與去識別化 Golden 驗算測試
│   └── templates/                # 空白乾淨版官方 Excel / Word 報表範本（無客戶資料）
├── apps/
│   └── desktop/                  # Electron + React + TypeScript UI
└── .github/
    └── workflows/                # CI 測試與 Windows 安裝檔自動打包 Release
```

---

## 四、核心資料模型（Domain Model）設計重點

為了同時涵蓋 **單純 EAC**、**BERSn 新建**、**E-BERSe 既有改善前後**與**設計階段多方案試算**，資料模型採「**建物幾何共享 × 評估方案分離**」設計：

```text
Project
├── schemaVersion & rulesetProfile（評估制度：EEWH-EAC / BERSn / E-BERSe + 法規年份）
├── building（全方案共用）
│   ├── meta（案名、地址、縣市／氣候區、申請人、技師／評估人員、申請階段：候選／標章／補正版次）
│   ├── floors[]（樓層定義）
│   └── spaces[]（空間清單：面積、數量、空調區／非空調區、耗能分區類別、免評估分區標記、選填設計冷負荷與幾何輪廓）
├── catalogs（專案內快照＋連結使用者本機跨品牌設備／燈具庫）
└── scenarios[]（原生多方案：如「改善前現況」、「改善後完工」、「設計方案 A 冰機」、「設計方案 B VRF」）
    ├── id, name, role（baseline | improved | option）
    ├── hvac（EAC 模組，支援單棟混合系統）
    │   ├── chillerPlants[]（2.1 主機 COP/IPLV、2.2 風機 PFi/PFci [含詳細/無空氣側雙模式]、2.3 水泵 PPi/PPci、2.4 P/PR 系統、表 2-4.8 節能技術）
    │   ├── vrfSystems[]（內外機容量、連結率、配管長度與高低差損耗修正、CSPF/EER）
    │   ├── packagedAndSplit[]（50 USRT 以下表 5／個別空調表 6、CSPF 與基準比）
    │   └── systemZoneMapping（各系統對應服務空間與空調面積）
    ├── lighting（EL 模組）
    │   ├── fixtures[]（各空間燈具型號、單盞瓦數、數量、總瓦數）
    │   └── controls（自動調光／感應／分區控制係數與空間基準 LPD 計算）
    ├── envelope（EEV 雙軌模組）
    │   ├── mode: "direct_input" | "simplified_calc"
    │   ├── directValues（直接填入建築師或外部軟體算出的 EEV / ENVLOAD / REQ）
    │   └── simplifiedInputs（屋頂 U 值、各方位窗牆比、遮陽係數等簡易自算參數）
    ├── extras（再生能源太陽光電、電梯、熱水或其他加扣分項）
    └── results（不可變計算快照：含引擎版本、法規版本、輸入 hash、EAC / EL / EEV / EUI / SCORE / 等級與檢核警示）
```

### 關鍵工程原則

1. **法規係數資料驅動（Versioned Rulesets）**：將 2023 EEWH、2024 BERSn、2024 E-BERSe 的基準表（主機 COP/IPLV 基準、CSPF 基準、各耗能分區 EUI 基準與照明 LPD 基準）抽成獨立 JSON／YAML 參數檔並附版本號，未來修法時不需硬改程式邏輯，舊案也能重現當時法規結果。
2. **計算來源可追溯（Provenance & Stale Detection）**：沿用 `ui-outline` 的優良設計——每次計算記錄 `rulesetVersion`、`engineVersion` 與 `inputHash`，修改任一空間面積或設備效率時自動將結果標為過期，防止匯出新舊不一致的送審報表。
3. **跨品牌設備庫**：專案內隨時支援自由手填與像 Excel 一樣批次貼上（應付既有建築老舊銘牌），同時提供使用者可累積、可匯入 Excel 的「我的常用空調／燈具庫」，並自動比對內建台灣法定基準值表。

---

## 五、報表輸出管線設計（「直接出到報表」）

送審實務包含「候選 → 委員初評意見 → 補正 V2 → 標章」反覆修訂，因此報表引擎採 **雙格式可編輯＋一鍵 PDF** 策略：

| 輸出標的 | 檔案格式 | 核心設計要求 |
| :--- | :--- | :--- |
| **1. 官方對齊計算書** | `.xlsx` | 對應審查常用工作表架構（EAC 評估表與簽證表、個別空調表 6、50 USRT 以下表 5、2.1 主機／2.2 風機／2.3 水泵／2.4 系統、表 2-4.8、照明 EL 清單、BERS 建築能效計算表）。**保留關鍵小計、加權與比值公式**，而非全寫死純值，方便評定委員點開儲存格核對。 |
| **2. 評定申請書草稿** | `.docx` | 依 BERSn（基本型 BC）與 E-BERSe（既有專家版）申請書格式，自動填入基本資料、分區面積總表、改善前後對照表（E-BERSe）、空調／照明設備彙總表與最終等級；保留乾淨章節與圖片佔位框，讓工程師直接在 Word 內補插現場照片、銘牌、設備型錄與平面圖說。 |
| **3. 送審／歸檔定稿** | `.pdf` | 一鍵輸出 PDF（附頁序與匯出前檢核警示，如未確認欄位、超標提醒、基準值超界）。 |

---

## 六、驗算基準（Golden Cases）規劃

本機 `e:\Data\14_建築能效評估系統` 已有完整通過評定／審查的實務案，實作計算引擎時將以這些案子作為**離線驗算黃金案例**（注意：提交進 Git 測試集時必須**去識別化**，只留數值輸入與預期輸出 JSON）：

1. **冰水主機＋VRF 混合 EAC 基準**：對照台體大長啓樓 `EEWH-BCRSGF 2023版 v3.13 For 冰機系統及VRF`（驗證 2.1 主機、2.2 風機、2.3 水泵、VRF、表 2-4.8、系統得分與簽證總表）。
2. **既有建築 EAC 基準**：對照廣電彰化分臺 `EEWH-BCRS 2023版 v3.13 For 既有建築物`（驗證表 2／表 4／表 5／表 6、無空氣側資料風機簡算法 `2.2.2`）。
3. **E-BERSe 完整能效（改善前後＋評定書）基準**：對照鹿谷鄉公所（候選／標章／評定申請書 E-BERSe 2024 版）與蔦松高中，驗證空調 EAC ＋ 照明 EL ＋ 面積分區 ＋ EUI／SCORE 等級與 Word 套表一致。
4. **BERSn 新建建築基準**：對照田尾鄉公所（2023 基本型 BC ＋ BERSn）驗證新建建築評定表單與公式。

---

## 七、分期開發路線圖（Roadmap）

### 階段 0：架構定案與環境就緒（已完成）
- 確立 `PASC-TW` 與 `EEWH-BERS Studio` 產品邊界與資料交換格式。
- 建立 GitHub Private Repo（`eewh-bers-studio`）與架構設計文件（本檔與 ADR）。
- 兩個專案的程式碼暫不異動。

### 階段 0.5：收尾 `ui-outline`（PASC-TW Next）既有確認項目（建議優先）
- 依 `ui-outline/修改建議/修改方案_1123.md` 收尾已確認功能：家用／店鋪分頁（E6）、VRF 多型式內機與自訂型號標示（E7）、負荷率彈窗、牆窗改版，並維持 `VITE_FEATURE_EAC` 輕量估算正常運作。
- 視需要補齊 PASC-TW 匯出標準 JSON 摘要欄位（方便新系統讀取）。

### 階段 1（MVP）：EEWH-EAC ＋ BERS 核心引擎與報表管線
- 建立 `packages/engine` 與 `apps/desktop` 專案骨架 + GitHub Actions CI。
- 實作建物／空間分區／多方案資料模型、Excel 貼上匯入與 PASC-TW JSON 匯入。
- 實作 **EAC 完整計算引擎**（冰機＋風機＋水泵＋VRF＋個別／箱型＋表 2-4.8）並通過 Golden Cases 驗算。
- 實作 **照明 EL 引擎**、**雙軌外殼 EEV** 與 **BERSn／E-BERSe 總評引擎**（EUI／SCORE／1+～7 級＋多方案並排比較）。
- 實作官方版型 **Excel（保留關鍵公式）＋ Word 評定申請書草稿 ＋ 一鍵 PDF** 輸出。
- 實作可編輯的本機跨品牌常用設備／燈具庫與法定基準值表。

### 階段 2：圖面整合與進階作業流
- 從 `ui-outline` 移殖並改造 **DXF 平面圖圈選元件**，擴充支援在平面圖上標示空調分區、照明分區與免評估區，並可匯出分區標示圖嵌入報表。
- 支援審查「初評意見回覆／補正版次（V1 → V2）」差異比對表匯出。
- 擴充 EEWH 住宿型（RS）、廠房型（GF）等延伸版型與報表範本。

---

## 八、資安與客戶案場資料隔離規範

1. **嚴禁把客戶原始案場資料放進本 Repo**：所有真實評定書、圖說（`.dwg`／`.dxf`）、現況照片、公文與含業主資訊的 Excel／Word，一律只保存在本機案件資料夾，不得提交至 Git。
2. **Golden Test 必須去識別化**：進入 `packages/engine/tests/` 的測試資料只保留匿名案名（如 `case_chiller_vrf_01`）與工程數值。
3. **報表範本淨空**：放進 `packages/templates/` 的 `.xlsx`／`.docx` 必須先清除既有案件文字、圖片與檔案中繼資料（Author／Company）。
