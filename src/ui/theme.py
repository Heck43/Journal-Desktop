"""Centralized Linear Precision Dark palette tokens and QSS builder."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QApplication


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    window_bg: str = "#0A0B0F"
    rail_bg: str = "#0E1016"
    surface_bg: str = "#12141C"
    surface_alt_bg: str = "#171A24"
    border: str = "#1F2330"
    border_strong: str = "#2B3144"
    text_primary: str = "#EDEFF5"
    text_secondary: str = "#9BA3B5"
    text_muted: str = "#646C80"
    accent: str = "#6366F1"
    accent_hover: str = "#4F46E5"
    accent_soft: str = "#1B1F3A"
    accent_text: str = "#FFFFFF"
    success_bg: str = "#0E2920"
    success_fg: str = "#34D399"
    warning_bg: str = "#2B210E"
    warning_fg: str = "#FBBF24"
    error_bg: str = "#2E1318"
    error_fg: str = "#F87171"
    demo_bg: str = "#16223D"
    demo_fg: str = "#93C5FD"
    font_family: str = "Segoe UI"
    mono_font_family: str = "Cascadia Code, Consolas, monospace"
    font_size_pt: int = 10


LINEAR_DARK_THEME = ThemeTokens()
DARK_THEME = LINEAR_DARK_THEME
DEFAULT_THEME = LINEAR_DARK_THEME


def build_stylesheet(tokens: ThemeTokens = DEFAULT_THEME) -> str:
    """Build the application-wide QSS from Linear Precision Dark tokens."""
    return f"""
QWidget {{
    font-family: "{tokens.font_family}";
    font-size: {tokens.font_size_pt}pt;
    color: {tokens.text_primary};
}}

QMainWindow, QDialog {{
    background-color: {tokens.window_bg};
}}

QScrollArea {{
    background-color: transparent;
    border: none;
}}

QScrollArea > QWidget > QWidget {{
    background-color: transparent;
}}

/* ---- Shell: Left Navigation Rail ---- */

QWidget#navRail {{
    background-color: {tokens.rail_bg};
    border-right: 1px solid {tokens.border};
}}

QLabel#brandTitle {{
    font-size: 11pt;
    font-weight: 700;
    color: {tokens.text_primary};
    letter-spacing: 0.3px;
}}

QLabel#brandDot {{
    background-color: {tokens.accent};
    border-radius: 4px;
    min-width: 8px;
    max-width: 8px;
    min-height: 8px;
    max-height: 8px;
}}

QPushButton#cmdTrigger {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    color: {tokens.text_muted};
    padding: 6px 10px;
    text-align: left;
    font-size: 9pt;
}}

QPushButton#cmdTrigger:hover {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.border_strong};
    color: {tokens.text_secondary};
}}

QPushButton#navItem {{
    background-color: transparent;
    border: none;
    border-left: 2px solid transparent;
    border-radius: 5px;
    color: {tokens.text_secondary};
    padding: 8px 10px;
    text-align: left;
    font-weight: 500;
}}

QPushButton#navItem:hover {{
    background-color: {tokens.surface_bg};
    color: {tokens.text_primary};
}}

QPushButton#navItem[active="true"] {{
    background-color: {tokens.surface_alt_bg};
    border-left: 2px solid {tokens.accent};
    color: {tokens.text_primary};
    font-weight: 600;
}}

QFrame#accountDock {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
}}

QLabel#avatarBadge {{
    background-color: {tokens.accent_soft};
    border: 1px solid {tokens.border_strong};
    border-radius: 15px;
    color: {tokens.text_primary};
    font-size: 9pt;
    font-weight: 700;
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
}}

QLabel#profileTitle {{
    font-size: 9.5pt;
    font-weight: 600;
    color: {tokens.text_primary};
}}

/* ---- Shell: Unified Top Bar & Status Bar ---- */

QFrame#topBar {{
    background-color: {tokens.rail_bg};
    border-bottom: 1px solid {tokens.border};
}}

QLabel#breadcrumbLabel {{
    color: {tokens.text_secondary};
    font-size: 9.5pt;
    font-weight: 600;
    letter-spacing: 0.2px;
}}

QStatusBar, QStatusBar#statusBar {{
    background-color: {tokens.rail_bg};
    border-top: 1px solid {tokens.border};
    color: {tokens.text_muted};
    font-size: 9pt;
    padding: 3px 12px;
}}

QStatusBar::item {{
    border: none;
}}

/* ---- Command Palette Modal ---- */

QDialog#cmdPalette {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border_strong};
    border-radius: 10px;
}}

QListWidget#cmdPaletteList {{
    background-color: transparent;
    border: none;
    outline: 0;
}}

QListWidget#cmdPaletteList::item {{
    padding: 8px 10px;
    border-radius: 6px;
    color: {tokens.text_secondary};
    margin-bottom: 2px;
}}

QListWidget#cmdPaletteList::item:selected {{
    background-color: {tokens.accent_soft};
    color: {tokens.text_primary};
    font-weight: 600;
}}

QListWidget#cmdPaletteList::item:hover:!selected {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_primary};
}}

/* ---- Typography & Shared Feedback ---- */

QLabel#pageTitle {{
    font-size: 14pt;
    font-weight: 700;
    color: {tokens.text_primary};
    letter-spacing: -0.2px;
}}

QLabel#sectionTitle {{
    font-size: 10.5pt;
    font-weight: 600;
    color: {tokens.text_primary};
}}

QLabel#mutedText {{
    color: {tokens.text_muted};
    font-size: 9pt;
}}

QLabel#errorLabel {{
    background-color: {tokens.error_bg};
    color: {tokens.error_fg};
    border: 1px solid {tokens.error_fg};
    border-radius: 6px;
    padding: 8px 12px;
}}

QLabel#sourceBadge, QLabel#pillBadge, QLabel#hwStatusBadge {{
    border-radius: 5px;
    padding: 3px 9px;
    font-size: 8.5pt;
    font-weight: 600;
}}

QLabel#pillBadge {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_secondary};
    border: 1px solid {tokens.border};
}}

QLabel#sourceBadge[sourceState="online"] {{
    background-color: {tokens.success_bg};
    color: {tokens.success_fg};
}}

QLabel#sourceBadge[sourceState="cache"] {{
    background-color: {tokens.warning_bg};
    color: {tokens.warning_fg};
}}

QLabel#sourceBadge[sourceState="offline"] {{
    background-color: {tokens.error_bg};
    color: {tokens.error_fg};
}}

QLabel#sourceBadge[sourceState="demo"] {{
    background-color: {tokens.demo_bg};
    color: {tokens.demo_fg};
}}

QLabel#hwStatusBadge[hwStatus="active"] {{
    background-color: {tokens.warning_bg};
    color: {tokens.warning_fg};
}}

QLabel#hwStatusBadge[hwStatus="submitted"] {{
    background-color: {tokens.demo_bg};
    color: {tokens.demo_fg};
}}

QLabel#hwStatusBadge[hwStatus="checked"] {{
    background-color: {tokens.success_bg};
    color: {tokens.success_fg};
}}

/* ---- Shared Surfaces & Panels ---- */

QFrame#statePanel,
QFrame#weekToolbar,
QFrame#timelineSurface,
QFrame#daySummaryPanel,
QFrame#metricTile,
QFrame#subjectMasteryPanel,
QFrame#hwInspectorCard,
QFrame#hwFeedbackCard,
QFrame#composerPanel,
QFrame#loginCard {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
}}

QFrame#loginCard {{
    border-color: {tokens.border_strong};
    border-radius: 10px;
}}

QFrame#hwFeedbackCard {{
    background-color: {tokens.surface_alt_bg};
}}

QFrame#metricTile {{
    padding: 10px 14px;
}}

QLabel#statValue {{
    font-size: 16pt;
    font-weight: 700;
    color: {tokens.text_primary};
}}

QLabel#statLabel {{
    font-size: 8.5pt;
    color: {tokens.text_muted};
}}

/* ---- Schedule View ---- */

QPushButton#weekDayBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    color: {tokens.text_secondary};
    padding: 6px 10px;
    font-weight: 500;
}}

QPushButton#weekDayBtn:hover {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_primary};
}}

QPushButton#weekDayBtn[today="true"] {{
    border-color: {tokens.border_strong};
    color: {tokens.text_primary};
}}

QPushButton#weekDayBtn[active="true"] {{
    background-color: {tokens.accent_soft};
    border-color: {tokens.accent};
    color: {tokens.text_primary};
    font-weight: 600;
}}

QFrame#lessonRow {{
    background-color: transparent;
    border: none;
    border-bottom: 1px solid {tokens.border};
    border-radius: 0px;
}}

QFrame#lessonRow[last="true"] {{
    border-bottom: none;
}}

QFrame#lessonRow:hover {{
    background-color: {tokens.surface_alt_bg};
}}

QLabel#pairIndex {{
    font-family: {tokens.mono_font_family};
    font-size: 9pt;
    font-weight: 700;
    color: {tokens.accent};
    background-color: {tokens.accent_soft};
    border-radius: 4px;
    padding: 2px 6px;
}}

QLabel#lessonTime {{
    font-family: {tokens.mono_font_family};
    font-size: 9.5pt;
    font-weight: 600;
    color: {tokens.text_primary};
}}

QLabel#lessonSubject {{
    font-size: 10.5pt;
    font-weight: 600;
    color: {tokens.text_primary};
}}

QLabel#lessonMeta {{
    font-size: 9pt;
    color: {tokens.text_secondary};
}}

/* ---- Progress & Homework Views ---- */

QPushButton#filterPill {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 13px;
    color: {tokens.text_secondary};
    padding: 4px 12px;
    font-size: 9pt;
    font-weight: 500;
}}

QPushButton#filterPill:hover {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.border_strong};
    color: {tokens.text_primary};
}}

QPushButton#filterPill[active="true"] {{
    background-color: {tokens.accent_soft};
    border-color: {tokens.accent};
    color: {tokens.text_primary};
    font-weight: 600;
}}

QListWidget#hwList, QListWidget#subjectList {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
    color: {tokens.text_primary};
    outline: 0;
    padding: 4px;
}}

QListWidget#hwList::item {{
    padding: 10px 12px;
    border-radius: 6px;
    border-bottom: 1px solid {tokens.border};
    margin-bottom: 2px;
}}

QListWidget#subjectList::item {{
    border-radius: 6px;
    border-bottom: 1px solid {tokens.border};
    margin-bottom: 2px;
}}

QListWidget#hwList::item:selected, QListWidget#subjectList::item:selected {{
    background-color: {tokens.accent_soft};
}}

QListWidget#subjectList::item:hover:!selected {{
    background-color: {tokens.surface_alt_bg};
}}

QListWidget#hwList::item:hover:!selected {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_primary};
}}

/* ---- Progress Bars ---- */

QProgressBar {{
    background-color: {tokens.surface_alt_bg};
    border: none;
    border-radius: 2px;
    height: 4px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {tokens.accent};
    border-radius: 2px;
}}

QProgressBar#masteryBar {{
    background-color: {tokens.surface_alt_bg};
    border-radius: 3px;
    height: 6px;
}}

QProgressBar#masteryBar::chunk {{
    background-color: {tokens.accent};
    border-radius: 3px;
}}

QPushButton#scheduleModeBtn {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 13px;
    color: {tokens.text_secondary};
    padding: 4px 14px;
    font-size: 9pt;
    font-weight: 500;
}}

QPushButton#scheduleModeBtn:hover {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.border_strong};
    color: {tokens.text_primary};
}}

QPushButton#scheduleModeBtn[active="true"] {{
    background-color: {tokens.accent_soft};
    border-color: {tokens.accent};
    color: {tokens.text_primary};
    font-weight: 600;
}}

QLabel#periodLabel {{
    font-size: 10pt;
    font-weight: 600;
    color: {tokens.text_primary};
}}

QLabel#calendarWeekday {{
    background-color: {tokens.accent_soft};
    border-radius: 4px;
    color: {tokens.text_secondary};
    padding: 5px 0;
    font-size: 9pt;
    font-weight: 600;
}}

QPushButton#calendarDay {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    color: {tokens.text_muted};
    text-align: left;
    padding: 8px 10px;
    min-height: 54px;
}}

QPushButton#calendarDay:hover {{
    border-color: {tokens.border_strong};
}}

QPushButton#calendarDay[lessons="true"] {{
    background-color: {tokens.accent_soft};
    border-color: {tokens.accent};
    color: {tokens.text_primary};
}}

QPushButton#calendarDay[today="true"] {{
    border: 2px solid {tokens.success_fg};
}}

QPushButton#calendarDay[active="true"] {{
    border: 2px solid {tokens.accent};
}}

QFrame#weekColumn {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
}}

QLabel#weekLessonCard {{
    background-color: {tokens.surface_alt_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    padding: 6px 8px;
    color: {tokens.text_primary};
}}

/* ---- Inputs & Controls ---- */

QLineEdit, QComboBox, QPlainTextEdit {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    padding: 6px 10px;
    color: {tokens.text_primary};
    selection-background-color: {tokens.accent_soft};
    selection-color: {tokens.text_primary};
}}

QDateEdit {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    padding: 5px 10px;
    min-width: 116px;
    color: {tokens.text_primary};
}}

QLineEdit:focus, QDateEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {tokens.accent};
}}

QLineEdit:disabled, QDateEdit:disabled, QComboBox:disabled, QPlainTextEdit:disabled {{
    background-color: {tokens.window_bg};
    color: {tokens.text_muted};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border: none;
}}

QComboBox QAbstractItemView, QListView#subjectCompleterPopup {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border_strong};
    border-radius: 6px;
    color: {tokens.text_primary};
    selection-background-color: {tokens.accent_soft};
    selection-color: {tokens.text_primary};
    outline: 0;
    padding: 4px;
}}

QListView#subjectCompleterPopup::item {{
    padding: 6px 10px;
    border-radius: 4px;
}}

QPushButton#subjectsToggleBtn {{
    padding: 6px 0px;
}}

QSplitter::handle {{
    background-color: transparent;
}}

QSplitter::handle:horizontal {{
    width: 8px;
}}

QSplitter::handle:vertical {{
    height: 8px;
}}

/* ---- Buttons ---- */

QPushButton {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    color: {tokens.text_primary};
    padding: 6px 12px;
}}

QPushButton:hover:!disabled {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.border_strong};
}}

QPushButton:pressed:!disabled {{
    background-color: {tokens.accent_soft};
    border-color: {tokens.accent};
}}

QPushButton:disabled {{
    color: {tokens.text_muted};
    border-color: {tokens.border};
}}

QPushButton#primaryButton {{
    background-color: {tokens.accent};
    border-color: {tokens.accent};
    color: {tokens.accent_text};
    font-weight: 600;
}}

QPushButton#primaryButton:hover:!disabled {{
    background-color: {tokens.accent_hover};
    border-color: {tokens.accent_hover};
}}

QPushButton#primaryButton:disabled {{
    background-color: {tokens.accent_soft};
    border-color: {tokens.border};
    color: {tokens.text_muted};
}}

QPushButton#linkButton {{
    background-color: transparent;
    border: none;
    color: {tokens.accent};
    padding: 2px 4px;
    text-align: left;
}}

QPushButton#linkButton:hover {{
    color: {tokens.text_primary};
    text-decoration: underline;
}}

/* ---- Borderless Precision Table ---- */

QTableWidget {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
    color: {tokens.text_primary};
    gridline-color: transparent;
    outline: 0;
    selection-background-color: {tokens.accent_soft};
    selection-color: {tokens.text_primary};
}}

QTableWidget::item {{
    padding: 0px 12px;
    border-bottom: 1px solid {tokens.border};
}}

QTableWidget::item:selected {{
    background-color: {tokens.accent_soft};
}}

QHeaderView::section {{
    background-color: {tokens.rail_bg};
    color: {tokens.text_muted};
    border: none;
    border-bottom: 1px solid {tokens.border};
    padding: 8px 12px;
    font-size: 8.5pt;
    font-weight: 600;
    text-align: left;
}}

QTableCornerButton::section {{
    background-color: {tokens.rail_bg};
    border: none;
    border-bottom: 1px solid {tokens.border};
}}

/* ---- Scrollbars (Vertical & Horizontal) ---- */

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {tokens.border_strong};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {tokens.text_muted};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: {tokens.border_strong};
    border-radius: 4px;
    min-width: 24px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {tokens.text_muted};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}
"""


def apply_theme(app: QApplication, tokens: ThemeTokens = DEFAULT_THEME) -> None:
    """Apply the centralized Linear Precision Dark stylesheet to a QApplication."""
    app.setStyleSheet(build_stylesheet(tokens))
