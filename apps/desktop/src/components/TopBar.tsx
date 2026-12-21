import React from 'react';
import {
  ArrowLeftRight,
  Calculator,
  FileSpreadsheet,
  FileUp,
  Moon,
  Plus,
  Sun,
  Download,
} from 'lucide-react';
import type { Project } from '../types';

interface TopBarProps {
  project: Project;
  theme: 'light' | 'dark';
  calculating: boolean;
  onToggleTheme: () => void;
  onSelectScenario: (id: string) => void;
  onAddScenario: () => void;
  onOpenCompare: () => void;
  onOpenExcelImport: () => void;
  onImportPasc: () => void;
  onCalculate: () => void;
  onOpenExport: () => void;
}

const RULESET_SHORT: Record<string, string> = {
  eewh_2023_bc: 'EEWH 2023 BC',
  bersn_2024: 'BERSn 2024',
  eberse_2024: 'E-BERSe 2024',
};

export const TopBar: React.FC<TopBarProps> = ({
  project,
  theme,
  calculating,
  onToggleTheme,
  onSelectScenario,
  onAddScenario,
  onOpenCompare,
  onOpenExcelImport,
  onImportPasc,
  onCalculate,
  onOpenExport,
}) => {
  return (
    <header className="top-bar">
      <div className="top-brand">
        <span className="brand-chip">EEWH-BERS</span>
        <span className="project-title" title={project.meta.projectName}>
          {project.meta.projectName}
        </span>
        <span className="ruleset-pill">
          {project.assessmentMode === 'eac_only' ? '僅算 EAC' : RULESET_SHORT[project.rulesetId] || project.rulesetId}
        </span>
      </div>

      <nav className="scenario-bar" aria-label="評估方案切換">
        {project.scenarios.map((scn) => (
          <button
            key={scn.id}
            type="button"
            className={`scenario-pill ${scn.id === project.activeScenarioId ? 'active' : ''}`}
            onClick={() => onSelectScenario(scn.id)}
          >
            {scn.name}
            {scn.result && !scn.stale ? ` (${scn.result.grade})` : ''}
          </button>
        ))}
        <button type="button" className="scenario-pill" onClick={onAddScenario} title="複製目前方案建立新比較方案">
          <Plus size={14} aria-hidden="true" />
          方案
        </button>
        {project.scenarios.length >= 2 && (
          <button type="button" className="scenario-pill" onClick={onOpenCompare} title="並排比較各方案能效差異">
            <ArrowLeftRight size={14} aria-hidden="true" />
            並排比較
          </button>
        )}
      </nav>

      <div className="top-actions">
        <button type="button" onClick={onOpenExcelImport} title="直接讀取 .xlsx 空間／空調／照明表">
          <FileSpreadsheet size={15} aria-hidden="true" />
          匯入 Excel
        </button>
        <button type="button" onClick={onImportPasc} title="匯入 PASC-TW 熱負荷專案資料夾">
          <FileUp size={15} aria-hidden="true" />
          PASC
        </button>
        <button
          type="button"
          className="btn-primary"
          onClick={onCalculate}
          disabled={calculating}
          title="重新計算所有方案（Ctrl+Enter）"
        >
          <Calculator size={15} aria-hidden="true" />
          {calculating ? '計算中…' : '計算'}
        </button>
        <button type="button" onClick={onOpenExport} title="前往報表預覽與輸出">
          <Download size={15} aria-hidden="true" />
          輸出報表
        </button>
        <button
          type="button"
          className="btn-ghost"
          onClick={onToggleTheme}
          aria-label={theme === 'light' ? '切換暗色模式' : '切換亮色模式'}
          title={theme === 'light' ? '切換暗色模式' : '切換亮色模式'}
        >
          {theme === 'light' ? <Moon size={16} aria-hidden="true" /> : <Sun size={16} aria-hidden="true" />}
        </button>
      </div>
    </header>
  );
};
