"""介面配色與樣式。"""

PRIMARY = "#1f6f5c"      # 綠建築綠
PRIMARY_DARK = "#155244"
ACCENT = "#e8f3ef"
BG = "#f4f6f8"
BORDER = "#dde3e8"
TEXT = "#1f2933"
MUTED = "#6b7785"

GRADE_COLOR = {"1+": "#0b6e4f", "1": "#2e8b57", "2": "#5aa469", "3": "#9bbf4a", "4": "#e0b034",
               "5": "#e8892e", "6": "#d9622b", "7": "#c0392b"}

QSS = f"""
* {{ font-family: "Times New Roman", "標楷體", "DFKai-SB"; font-size: 10pt; color: {TEXT}; }}
QMainWindow, #body {{ background: {BG}; }}

#header {{ background: {PRIMARY}; }}
#header QLabel {{ color: white; }}
#appTitle {{ font-size: 15pt; font-weight: bold; color: white; }}
#appVersion {{ font-size: 10pt; color: rgba(255,255,255,0.65); padding-top: 4px; }}
#caseName {{ font-size: 10pt; color: #d6efe7; }}
#header QPushButton {{ background: transparent; color: white; border: 1px solid rgba(255,255,255,0.35);
    border-radius: 6px; padding: 5px 12px; }}
#header QPushButton:hover {{ background: rgba(255,255,255,0.15); }}
#header QPushButton#modeBtn {{ border-radius: 12px; padding: 3px 12px; }}
#header QPushButton#modeBtn:checked {{ background: white; color: {TEXT}; font-weight: bold; }}

#selectBar {{ background: white; border-bottom: 1px solid {BORDER}; }}
#selectBar QComboBox {{ font-size: 10.5pt; padding: 5px 10px; }}
#selLabel {{ color: {MUTED}; font-weight: bold; }}

#methodDesc {{ color: {PRIMARY_DARK}; background: {ACCENT}; border-radius: 6px; padding: 6px 10px;
    font-family: "Cambria Math", "Times New Roman", "標楷體"; }}

#card {{ background: white; border: 1px solid {BORDER}; border-radius: 10px; }}
#cardTitle {{ font-size: 11pt; font-weight: bold; color: {PRIMARY}; }}
#foldTitle {{ font-size: 11pt; font-weight: bold; color: {PRIMARY}; border: none; background: transparent;
    padding: 0; }}
#steps::pane {{ border: none; }}
#steps QTabBar::tab {{ background: transparent; border: none; border-bottom: 3px solid transparent;
    padding: 8px 18px; color: {MUTED}; font-size: 10.5pt; }}
#steps QTabBar::tab:selected {{ color: {PRIMARY}; border-bottom: 3px solid {PRIMARY}; font-weight: bold; }}
#steps QTabBar::tab:hover {{ color: {PRIMARY}; }}
#cardHint {{ color: {MUTED}; font-size: 9pt; }}
#fieldLabel {{ color: #3e4c59; }}
#unit {{ color: {MUTED}; font-size: 9pt; min-width: 70px; }}

QLineEdit, QComboBox, QSpinBox {{ background: white; border: 1px solid #cbd2d9; border-radius: 6px;
    padding: 4px 8px; min-height: 22px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {PRIMARY}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ border: 1px solid {BORDER}; selection-background-color: {ACCENT};
    selection-color: {TEXT}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}

QPushButton {{ background: white; border: 1px solid #cbd2d9; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {PRIMARY}; color: {PRIMARY}; }}
QPushButton#primary {{ background: {PRIMARY}; color: white; border: none; }}
QPushButton#primary:hover {{ background: {PRIMARY_DARK}; color: white; }}
QPushButton#small {{ padding: 3px 10px; font-size: 9pt; }}
QLabel#muted {{ color: {MUTED}; font-size: 9pt; }}

QTableWidget {{ background: white; border: 1px solid {BORDER}; border-radius: 6px; gridline-color: #edf0f2;
    alternate-background-color: #f8fafb; }}
QHeaderView::section {{ background: #f1f4f6; border: none; border-bottom: 1px solid {BORDER};
    padding: 5px; color: #3e4c59; font-weight: bold; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #c5ccd3; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #c5ccd3; border-radius: 4px; min-width: 30px; }}

#resultPane {{ background: white; border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; }}
QSplitter::handle {{ background: {BG}; }}
QStatusBar {{ background: white; border-top: 1px solid {BORDER}; color: {MUTED}; }}
QToolTip {{ background: #1f2933; color: white; border: none; padding: 6px; }}
"""
