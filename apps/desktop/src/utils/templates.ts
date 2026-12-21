import type { AssessmentMode, CatalogItem, Project, RulesetId } from '../types';

export const SAVING_TECH_SPEC_TEMPLATES: Record<string, string> = {
  A1: '本案空氣側送風系統（AHU／FCU／VRF 室內機）均設置獨立空間溫度感測器並搭配變頻或風量自動調節控制，依室內冷房負荷自動降低風量運轉，詳空調控制系統圖。',
  A2_1: '本案冰水系統採一次定頻／二次變頻冰水泵（VWV）設計，依最遠端壓差感測器回饋進行二次泵 PID 變頻轉速控制，詳冰水系統流程圖。',
  A2_2: '本案冰水系統採一次變頻／二次變頻冰水泵（VWV）設計，依壓差與流量回饋進行一、二次泵變頻調節，詳冰水系統流程圖。',
  A2_3: '本案冰水系統採一次變頻冰水泵（VWV）設計，依最遠端壓差感測器（DP）回饋訊號進行 PID 變頻轉速控制，並設置最小流量旁通保護，詳冰水系統流程圖。',
  A3_NO_BYPASS: '本案外氣引入系統設置全熱交換器（ERV），具備外氣及室內焓質感測控制且排氣孔位於空調區內，可回收排氣冷能降低外氣顯熱及潛熱負荷。',
  A3_BYPASS: '本案外氣引入系統設置全熱交換器（ERV），具備外氣及室內焓質感測與外氣旁通自動控制功能，且排氣孔位於空調區內，詳設備表與平面配置圖。',
  A4: '本案人員密集區及排氣處設置 CO2 濃度感測器連動外氣空調箱（PAU／MAU）變頻風機與電動風門，依室內 CO2 濃度自動調節外氣引入量，詳監控點表。',
  A5_DAY_FCU: '本案日間空調區外氣處理器設置外氣與室內焓質感測控制，於過渡季外氣焓值較低時自動啟用外氣冷房模式。',
  A5_DAY_AHU: '本案日間空調箱（AHU）附回風機及排氣電動風門控制功能，搭配外氣與室內焓質感測，於過渡季自動切換外氣冷房模式，減少主機運轉時數。',
  A5_24H_FCU: '本案 24 小時空調區外氣處理器設置焓質感測控制，於夜間及過渡季自動引入低焓值外氣進行免費冷房。',
  A5_24H_AHU: '本案 24 小時空調箱（AHU）附回風機及排氣電動風門控制功能，搭配外氣與室內焓質感測，自動切換外氣冷房模式。',
  A6: '本案冷卻水泵採一次變頻控制（冷卻水 VWV），依冷卻水進出水溫差自動調節冷卻水循環流量，降低部分負載時之冷卻水泵耗電。',
  A7_1: '本案冷卻水塔風機設置冷卻水出水溫度控制，依出水溫度自動調節風機啟停或轉速。',
  A7_2: '本案冷卻水塔風機設置變頻器並搭配外氣濕球溫度及水溫感測器進行變頻控制，動態追蹤散熱負荷。',
  A7_3: '本案冷卻水塔風機設置變頻器並搭配外氣濕球溫度及出水溫度感測器進行最佳趨近溫度 PID 變頻控制，以達最佳散熱節能。',
  A8_C: '本案設置 C 級 BEMS 建築能源管理系統，具備所有空調熱源設備逐台電力計量、監視、警報、運轉控制、啟停時程管理與運轉資料紀錄存檔功能。',
  A8_B: '本案設置 B 級 BEMS，具備 C 級功能外另含所有空調設備用電監視、製冷量與耗電計算（kW/RT）、月／季／年報表比較功能，並檢附 Cx 報告確認。',
  A8_A: '本案設置 A 級 BEMS，具備 B 級功能外另具最佳化運轉控制（含熱源與送水送風系統空氣側 kW/RT），針對內外環境動態調整降低尖峰負載，並檢附 Cx 報告確認。',
  A9_TAB: '本案空調系統完工後將委託具備資格之專業團隊執行測試、調整與平衡（TAB），並出具完整風量／水量平衡報告書，詳 TAB 承諾書與規範。',
  A10_CX: '本案依綠建築評估手冊規範執行空調系統效能驗證（Cx），由獨立驗證團隊執行設計審查、現場功能性能測試（FPT）並出具驗證報告。',
  A11_ICE: '本案設置空調儲冰系統，於離峰時段製冰儲冷並於尖峰時段融冰釋冷，降低尖峰用電契約容量與主機運轉耗能，詳儲冰槽容量計算書。',
  A12_CUSTOM: '本案採用經技師簽證並送審認可之專案自薦空調節能技術，其節能效益與控制邏輯詳附錄說明與圖說。',
  T01: '本案空氣側送風系統均設置獨立空間溫度感測器並搭配變頻控制。',
  T02: '本案冰水系統採一次變頻冰水泵（VWV）設計。',
  T08: '本案設置建築能源管理系統（BEMS）。',
};

const uid = (p: string) => `${p}_${Math.random().toString(36).slice(2, 10)}`;

export type StarterTemplateKind = 'blank' | 'office_chiller' | 'vrf_residential';

export function buildStarterProject(
  kind: StarterTemplateKind,
  mode: AssessmentMode,
  rulesetId: RulesetId,
  defaultCatalog: CatalogItem[],
): Project {
  const scnId = uid('scn');
  const baseEnvelope = {
    mode: 'direct_input' as const,
    direct: { eevValue: 0.2, sourceNote: '專家診斷預設 0.20' },
    simplified: { roofAreaM2: 0, roofUValue: 0.72, wallAreaM2: 0, windowAreaM2: 0, windowShgc: 0.45, shadingFactorKi: 0.8 },
  };
  const baseExtras = { pvAnnualKwh: 0, renewableBonusFactor: 0, renewableBonusScore: 0, notes: '' };

  if (kind === 'office_chiller') {
    return {
      schemaVersion: 1,
      id: uid('prj'),
      assessmentMode: mode,
      rulesetId,
      meta: {
        projectName: '中央冰水辦公大樓範本案',
        applicationNo: '',
        applicant: '',
        assessor: '',
        address: '',
        city: '台北市',
        buildingType: 'non_residential',
        eewhCategory: 'BC',
        hscBuildingClass: 'general',
        stage: 'candidate',
        buildingSummary: '地下1層、地上6層，鋼筋混凝土造',
        ur: 1.0,
        beta1: 0.494,
        cfe: 0.8,
        elevatorEf: 0.05,
        es: 0.06,
        weightA: 0.5,
        weightB: 0.5,
        weightC: 0,
        ehwe: 0,
        hotWaterHpcKw: 0,
        designCoolingLoadKw: 380,
        revisionLabel: 'V1 初評',
      },
      spaces: [
        { id: uid('sp'), floor: '1F', name: '大廳與接待區', count: 1, areaM2: 320, ceilingHeightM: 4.2, zoneCode: 'B1_LOBBY', isAirConditioned: true, isExempt: false, designCoolingLoadKw: 48, sourceTag: 'template' },
        { id: uid('sp'), floor: '2F-6F', name: '標準辦公樓層', count: 5, areaM2: 480, ceilingHeightM: 3.2, zoneCode: 'B2_OFFICE', isAirConditioned: true, isExempt: false, designCoolingLoadKw: 65, sourceTag: 'template' },
        { id: uid('sp'), floor: 'B1', name: '地下停車場與機房', count: 1, areaM2: 650, ceilingHeightM: 3.0, zoneCode: 'X1_PARKING', isAirConditioned: false, isExempt: true, sourceTag: 'template' },
      ],
      catalog: defaultCatalog,
      appendixPhotos: [],
      scenarios: [
        {
          id: scnId,
          name: '中央冰水基準設計案',
          role: 'baseline',
          description: '',
          stale: true,
          hvac: {
            centralServedAreaM2: 2720,
            inacFactor: 1.0,
            chillers: [
              { id: uid('ch'), tag: 'CH-1', brandModel: '高效率變頻離心冰水主機', chillerType: '水冷離心', capacityUsrt: 120, cop: 6.1, htFactor: 1.1, inputPowerKw: 69.2, towerPowerKw: 3.7, units: 1, servedAreaM2: 2720, servedSpaceIds: [], notes: '' },
            ],
            fans: [
              { id: uid('fan'), tag: 'AHU-1~5', systemType: 'AHU', fanSubType: 'ahu', mode: 'detailed', airflowCmm: 240, staticPressurePa: 420, motorPowerKw: 3.7, fmeEfficiency: 0.865, pdItems: ['PD_RET', 'PD_MERV9'], pdCustomPa: 0, units: 5, notes: '' },
            ],
            pumps: [
              { id: uid('pmp'), tag: 'CHP-1', pumpRole: 'chilled', flowLpm: 1100, headM: 22, motorPowerKw: 7.5, units: 1, notes: '' },
              { id: uid('pmp'), tag: 'CWP-1', pumpRole: 'condenser', flowLpm: 1350, headM: 18, motorPowerKw: 7.5, units: 1, notes: '' },
            ],
            vrfSystems: [],
            individualUnits: [],
            savingTechs: [
              { code: 'A1', enabled: true, areaRatio: 1.0, systemKind: 'ahu', controlSpecNote: SAVING_TECH_SPEC_TEMPLATES.A1, evidenceImages: [] },
              { code: 'A2_3', enabled: true, areaRatio: 1.0, systemKind: 'ahu', controlSpecNote: SAVING_TECH_SPEC_TEMPLATES.A2_3, evidenceImages: [] },
              { code: 'A8_C', enabled: true, areaRatio: 1.0, systemKind: 'ahu', controlSpecNote: SAVING_TECH_SPEC_TEMPLATES.A8_C, evidenceImages: [] },
            ],
          },
          lighting: [
            { id: uid('lgt'), spaceId: '', spaceName: '標準辦公樓層', fixtureModel: 'LED 平板燈 22W', wattsPerUnit: 22, quantity: 360, controlFactor: 1.0, notes: '' },
          ],
          envelope: baseEnvelope,
          extras: baseExtras,
        },
      ],
      activeScenarioId: scnId,
    };
  }

  if (kind === 'vrf_residential') {
    return {
      schemaVersion: 1,
      id: uid('prj'),
      assessmentMode: mode,
      rulesetId,
      meta: {
        projectName: 'VRF 多聯式住宅／教學樓範本案',
        applicationNo: '',
        applicant: '',
        assessor: '',
        address: '',
        city: '台中市',
        buildingType: 'non_residential',
        eewhCategory: 'BC',
        hscBuildingClass: 'general',
        stage: 'candidate',
        buildingSummary: '地上5層，鋼筋混凝土造',
        ur: 1.0,
        beta1: 0.494,
        cfe: 0.8,
        elevatorEf: 0,
        es: 0.06,
        weightA: 0.5,
        weightB: 0.5,
        weightC: 0,
        ehwe: 0,
        hotWaterHpcKw: 0,
        designCoolingLoadKw: 180,
        revisionLabel: 'V1 初評',
      },
      spaces: [
        { id: uid('sp'), floor: '1F-4F', name: '教室／居室空間', count: 4, areaM2: 320, ceilingHeightM: 3.2, zoneCode: 'D2_CLASSROOM', isAirConditioned: true, isExempt: false, sourceTag: 'template' },
        { id: uid('sp'), floor: '5F', name: '管理室與附屬空間', count: 1, areaM2: 180, ceilingHeightM: 3.2, zoneCode: 'B2_OFFICE', isAirConditioned: true, isExempt: false, sourceTag: 'template' },
      ],
      catalog: defaultCatalog,
      appendixPhotos: [],
      scenarios: [
        {
          id: scnId,
          name: 'VRF＋一級分離式案',
          role: 'baseline',
          description: '',
          stale: true,
          hvac: {
            centralServedAreaM2: 0,
            inacFactor: 1.0,
            chillers: [],
            fans: [],
            pumps: [],
            vrfSystems: [
              { id: uid('vrf'), tag: 'OU-1', brandModel: '變頻多聯式室外機 45kW', outdoorCapacityKw: 45, indoorTotalCapacityKw: 48, cspf: 5.85, cspfBaseOverride: 4.22, inputPowerKw: 12.2, horizontalPipeM: 28, verticalPipeM: 6, bendCount: 6, branchCount: 4, pipeLossOverride: 0.96, indoorLocation: '1F-2F', outdoorLocation: 'RF 屋頂', servedAreaM2: 640, servedSpaceIds: [], notes: '' },
              { id: uid('vrf'), tag: 'OU-2', brandModel: '變頻多聯式室外機 45kW', outdoorCapacityKw: 45, indoorTotalCapacityKw: 48, cspf: 5.85, cspfBaseOverride: 4.22, inputPowerKw: 12.2, horizontalPipeM: 22, verticalPipeM: 3, bendCount: 4, branchCount: 4, pipeLossOverride: 0.97, indoorLocation: '3F-4F', outdoorLocation: 'RF 屋頂', servedAreaM2: 640, servedSpaceIds: [], notes: '' },
            ],
            individualUnits: [
              { id: uid('ind'), tag: 'AC-5F', brandModel: '一級能效變頻分離式', acCategory: 'split', capacityKw: 7.2, cspf: 6.1, inputPowerKw: 1.6, efficiencyTier: 1, units: 3, servedAreaM2: 180, servedSpaceIds: [], notes: '' },
            ],
            savingTechs: [
              { code: 'T01', enabled: true, areaRatio: 1.0, controlSpecNote: SAVING_TECH_SPEC_TEMPLATES.T01, evidenceImages: [] },
            ],
          },
          lighting: [
            { id: uid('lgt'), spaceId: '', spaceName: '教室／居室空間', fixtureModel: 'LED 平板燈 20W', wattsPerUnit: 20, quantity: 220, controlFactor: 1.0, notes: '' },
          ],
          envelope: baseEnvelope,
          extras: baseExtras,
        },
      ],
      activeScenarioId: scnId,
    };
  }

  return {
    schemaVersion: 1,
    id: uid('prj'),
    assessmentMode: mode,
    rulesetId,
    meta: {
      projectName: '未命名新建／改善案件',
      applicationNo: '',
      applicant: '',
      assessor: '',
      address: '',
      city: '台北市',
      buildingType: 'non_residential',
      eewhCategory: 'BC',
      hscBuildingClass: 'general',
      stage: 'candidate',
      buildingSummary: '',
      ur: 1.0,
      beta1: 0.494,
      cfe: 0.8,
      elevatorEf: 0,
      es: 0.06,
      weightA: 0.5,
      weightB: 0.5,
      weightC: 0,
      ehwe: 0,
      hotWaterHpcKw: 0,
      designCoolingLoadKw: 0,
      revisionLabel: 'V1 初評',
    },
    spaces: [
      { id: uid('sp'), floor: '1F', name: '主要辦公空間', count: 1, areaM2: 500, ceilingHeightM: 3.2, zoneCode: 'B2_OFFICE', isAirConditioned: true, isExempt: false, sourceTag: 'manual' },
    ],
    catalog: defaultCatalog,
    appendixPhotos: [],
    scenarios: [
      {
        id: scnId,
        name: '基準方案',
        role: 'baseline',
        description: '',
        stale: true,
        hvac: { chillers: [], fans: [], pumps: [], vrfSystems: [], individualUnits: [], savingTechs: [], inacFactor: 1.0, centralServedAreaM2: 0 },
        lighting: [],
        envelope: baseEnvelope,
        extras: baseExtras,
      },
    ],
    activeScenarioId: scnId,
  };
}
