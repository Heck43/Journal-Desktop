"""Centralized Journal Mint Light palette tokens and QSS builder."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPushButton, QWidget


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    window_bg: str = "#91BCB4"
    rail_bg: str = "#1F2D3A"
    rail_hover_bg: str = "#2B3E4F"
    rail_text: str = "#D8E4EB"
    rail_muted: str = "#9FB3C3"
    topbar_bg: str = "#FFFFFF"
    surface_bg: str = "#FFFFFF"
    surface_alt_bg: str = "#F2F6F5"
    border: str = "#DCE6E4"
    border_strong: str = "#B6CAC6"
    text_primary: str = "#1E293B"
    text_secondary: str = "#475569"
    text_muted: str = "#57667A"
    accent: str = "#00838F"
    accent_hover: str = "#006974"
    accent_soft: str = "#E0F2F3"
    accent_text: str = "#FFFFFF"
    calendar_header_bg: str = "#007A8C"
    calendar_active_bg: str = "#007A8C"
    calendar_empty_bg: str = "#9BBDB7"
    neutral_footer_bg: str = "#5C6B7A"
    success_bg: str = "#E0F2F1"
    success_fg: str = "#006974"
    warning_bg: str = "#FEF3C7"
    warning_fg: str = "#B45309"
    error_bg: str = "#FEE2E2"
    error_fg: str = "#B91C1C"
    demo_bg: str = "#E0F2FE"
    demo_fg: str = "#0369A1"
    font_family: str = "Segoe UI"
    mono_font_family: str = "Cascadia Code, Consolas, monospace"
    font_size_pt: int = 10


JOURNAL_LIGHT_THEME = ThemeTokens()
DEFAULT_THEME = JOURNAL_LIGHT_THEME


def build_stylesheet(tokens: ThemeTokens = DEFAULT_THEME) -> str:
    """Build the application-wide QSS from Journal Mint Light tokens."""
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

/* Shell: Left Navigation Rail */

QWidget#navRail {{
    background-color: {tokens.rail_bg};
    border-right: 1px solid #16212B;
}}

QLabel#brandTitle {{
    font-size: 13pt;
    font-weight: 700;
    font-style: italic;
    color: #FFFFFF;
    letter-spacing: 0.4px;
}}

QLabel#brandDot {{
    background-color: {tokens.calendar_active_bg};
    border-radius: 4px;
    min-width: 8px;
    max-width: 8px;
    min-height: 8px;
    max-height: 8px;
}}

QPushButton#railToggleBtn {{
    background-color: transparent;
    border: none;
    border-radius: 5px;
    color: {tokens.rail_muted};
    font-size: 10pt;
    font-weight: 700;
    padding: 4px 6px;
}}

QPushButton#railToggleBtn:hover {{
    background-color: {tokens.rail_hover_bg};
    color: #FFFFFF;
}}

QPushButton#cmdTrigger {{
    background-color: {tokens.rail_hover_bg};
    border: 1px solid #35495C;
    border-radius: 6px;
    color: {tokens.rail_muted};
    padding: 6px 10px;
    text-align: left;
    font-size: 9pt;
}}

QPushButton#cmdTrigger:hover {{
    background-color: #32475B;
    border-color: #49637A;
    color: #FFFFFF;
}}

QPushButton#navItem {{
    background-color: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 6px;
    color: {tokens.rail_text};
    padding: 9px 10px;
    text-align: left;
    font-weight: 500;
}}

QPushButton#navItem:hover {{
    background-color: {tokens.rail_hover_bg};
    color: #FFFFFF;
}}

QPushButton#navItem[active="true"] {{
    background-color: {tokens.rail_hover_bg};
    border-bottom: 2px solid #FFFFFF;
    color: #FFFFFF;
    font-weight: 600;
}}

QLabel#navBadge {{
    background-color: {tokens.error_fg};
    color: #FFFFFF;
    border-radius: 8px;
    padding: 1px 6px;
    font-size: 8pt;
    font-weight: 700;
    min-width: 16px;
}}

QFrame#accountDock {{
    background-color: #17232E;
    border: 1px solid #2A3B4C;
    border-radius: 8px;
}}

QLabel#avatarBadge {{
    background-color: {tokens.accent};
    border: 2px solid #FFFFFF;
    border-radius: 16px;
    color: #FFFFFF;
    font-size: 9pt;
    font-weight: 700;
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
}}

QLabel#profileTitle {{
    font-size: 9.5pt;
    font-weight: 600;
    color: {tokens.text_primary};
}}

QLabel#railProfileTitle {{
    font-size: 9pt;
    font-weight: 600;
    color: #FFFFFF;
}}

QLabel#railMutedText {{
    font-size: 8.5pt;
    color: {tokens.rail_muted};
}}

/* Shell: Unified Top Bar & Status Bar */

QFrame#topBar {{
    background-color: {tokens.topbar_bg};
    border-bottom: 1px solid {tokens.border};
}}

QLabel#breadcrumbLabel {{
    color: {tokens.text_secondary};
    font-size: 9.5pt;
    font-weight: 600;
    letter-spacing: 0.2px;
}}

QStatusBar, QStatusBar#statusBar {{
    background-color: {tokens.topbar_bg};
    border-top: 1px solid {tokens.border};
    color: {tokens.text_muted};
    font-size: 9pt;
    padding: 3px 12px;
}}

QStatusBar::item {{
    border: none;
}}

/* Command Palette Modal */

QDialog#cmdPalette {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border_strong};
    border-radius: 10px;
}}

QListWidget#cmdPaletteList {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    outline: 0;
}}

QListWidget#cmdPaletteList:focus {{
    border: 1px solid {tokens.accent};
}}

QListWidget#cmdPaletteList::item {{
    padding: 8px 10px;
    border-radius: 6px;
    color: {tokens.text_secondary};
    margin-bottom: 2px;
}}

QListWidget#cmdPaletteList::item:selected {{
    background-color: {tokens.accent_soft};
    color: {tokens.accent};
    font-weight: 600;
}}

QListWidget#cmdPaletteList::item:hover:!selected {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_primary};
}}

/* Typography & Shared Feedback */

QLabel#pageTitle {{
    font-size: 13pt;
    font-weight: 700;
    color: {tokens.text_primary};
    letter-spacing: 0.4px;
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

QLabel#headerMetaText {{
    color: {tokens.text_primary};
    font-size: 9pt;
    font-weight: 500;
}}

QLabel#errorLabel {{
    background-color: {tokens.error_bg};
    color: {tokens.error_fg};
    border: 1px solid {tokens.error_fg};
    border-radius: 6px;
    padding: 8px 12px;
}}

QLabel#sourceBadge, QLabel#pillBadge, QLabel#hwStatusBadge {{
    border-radius: 10px;
    padding: 3px 10px;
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

QLabel#hwStatusBadge[hwStatus="overdue"] {{
    background-color: {tokens.error_bg};
    color: {tokens.error_fg};
}}

/* Shared Surfaces & Panels */

QFrame#statePanel,
QFrame#dashCard,
QFrame#weekToolbar,
QFrame#timelineSurface,
QFrame#daySummaryPanel,
QFrame#metricTile,
QFrame#subjectMasteryPanel,
QFrame#hwInspectorCard,
QFrame#hwFeedbackCard,
QFrame#composerPanel,
QFrame#scheduleContainer,
QFrame#loginCard {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 10px;
}}

QFrame#dashSubCard {{
    background-color: {tokens.surface_alt_bg};
    border: none;
    border-radius: 8px;
}}

QPushButton#dashBannerBtn {{
    background-color: {tokens.accent};
    border: none;
    border-radius: 10px;
    color: #FFFFFF;
    font-size: 10pt;
    font-weight: 600;
    padding: 14px 16px;
    text-align: left;
}}

QPushButton#dashBannerBtn:hover {{
    background-color: {tokens.accent_hover};
}}

QFrame#loginCard {{
    border-color: {tokens.border_strong};
    border-radius: 12px;
}}

QFrame#hwFeedbackCard {{
    background-color: {tokens.surface_alt_bg};
}}

QFrame#metricTile {{
    padding: 10px 14px;
}}

QLabel#statValue {{
    font-size: 18pt;
    font-weight: 700;
    color: {tokens.text_primary};
}}

QLabel#statLabel {{
    font-size: 8.5pt;
    color: {tokens.text_muted};
}}

/* Schedule View */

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
    border-color: {tokens.accent};
    color: {tokens.accent};
}}

QPushButton#weekDayBtn[active="true"] {{
    background-color: {tokens.accent};
    border-color: {tokens.accent};
    color: #FFFFFF;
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

QPushButton#scheduleModeBtn {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 14px;
    color: {tokens.text_secondary};
    padding: 5px 16px;
    font-size: 9pt;
    font-weight: 600;
}}

QPushButton#scheduleModeBtn:hover {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.border_strong};
    color: {tokens.text_primary};
}}

QPushButton#scheduleModeBtn[active="true"] {{
    background-color: {tokens.accent};
    border-color: {tokens.accent};
    color: #FFFFFF;
}}

QLabel#periodLabel {{
    font-size: 10.5pt;
    font-weight: 700;
    color: {tokens.text_primary};
    letter-spacing: 0.4px;
}}

QLabel#calendarWeekday {{
    background-color: {tokens.calendar_header_bg};
    border-radius: 4px;
    color: #FFFFFF;
    padding: 6px 0;
    font-size: 9pt;
    font-weight: 700;
}}

QPushButton#calendarDay {{
    background-color: {tokens.calendar_empty_bg};
    border: none;
    border-radius: 4px;
    color: {tokens.text_primary};
    text-align: left;
    padding: 8px 10px;
    min-height: 54px;
    font-weight: 600;
}}

QPushButton#calendarDay:hover {{
    border: 2px solid {tokens.accent};
}}

QPushButton#calendarDay[otherMonth="true"] {{
    background-color: #FFFFFF;
    border: 1px solid {tokens.border};
    color: {tokens.text_muted};
}}

QPushButton#calendarDay[lessons="true"] {{
    background-color: {tokens.calendar_active_bg};
    border: none;
    color: #FFFFFF;
    font-weight: 700;
}}

QPushButton#calendarDay[today="true"] {{
    border: 2px solid {tokens.accent};
}}

QPushButton#calendarDay[active="true"] {{
    border: 2px solid {tokens.text_primary};
}}

QFrame#weekColumn {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
}}

QLabel#weekLessonCard {{
    background-color: {tokens.accent_soft};
    border: 1px solid #B7E1E4;
    border-radius: 6px;
    padding: 6px 8px;
    color: {tokens.text_primary};
}}

/* Homework Card Grid & Modal */

QFrame#hwCard {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
}}

QFrame#hwCard:hover, QFrame#hwCard:focus {{
    border: 2px solid {tokens.accent};
}}

QLabel#hwCardSubject {{
    font-size: 9pt;
    font-weight: 600;
    color: {tokens.text_secondary};
}}

QPushButton#hwInfoBtn {{
    background-color: {tokens.neutral_footer_bg};
    border: none;
    border-radius: 9px;
    color: #FFFFFF;
    font-size: 8.5pt;
    font-weight: 700;
    min-width: 18px;
    max-width: 18px;
    min-height: 18px;
    max-height: 18px;
    padding: 0px;
}}

QPushButton#hwInfoBtn:hover {{
    background-color: {tokens.accent};
}}

QPushButton#hwInfoBtn:focus {{
    border: 2px solid {tokens.accent};
    outline: none;
}}

QLabel#hwGradeCircle {{
    border-radius: 26px;
    min-width: 52px;
    max-width: 52px;
    min-height: 52px;
    max-height: 52px;
    font-size: 16pt;
    font-weight: 700;
    color: #FFFFFF;
}}

QLabel#hwGradeCircle[gradeTone="good"] {{
    background-color: {tokens.accent};
}}

QLabel#hwGradeCircle[gradeTone="bad"] {{
    background-color: {tokens.error_fg};
}}

QLabel#hwGradeCircle[gradeTone="neutral"] {{
    background-color: {tokens.neutral_footer_bg};
}}

QLabel#hwDocBadge {{
    background-color: #E2E8F0;
    border-radius: 10px;
    color: #64748B;
    font-size: 16pt;
    min-width: 52px;
    max-width: 52px;
    min-height: 52px;
    max-height: 52px;
}}

QFrame#hwCardFooter {{
    border: none;
    border-bottom-left-radius: 7px;
    border-bottom-right-radius: 7px;
    background-color: {tokens.neutral_footer_bg};
}}

QFrame#hwCardFooter[hwBucket="overdue"] {{
    background-color: {tokens.error_fg};
}}

QFrame#hwCardFooter[hwBucket="checked"] {{
    background-color: {tokens.accent};
}}

QFrame#hwCardFooter[hwBucket="submitted"] {{
    background-color: {tokens.demo_fg};
}}

QFrame#hwCardFooter[hwBucket="active"] {{
    background-color: {tokens.neutral_footer_bg};
}}

QLabel#hwFooterText {{
    color: #FFFFFF;
    font-size: 8pt;
    font-weight: 600;
}}

QFrame#hwHoverOverlay {{
    background-color: rgba(15, 23, 42, 230);
    border-radius: 0px;
}}

QPushButton#hwOverlayBtn {{
    background-color: #FFFFFF;
    border: none;
    border-radius: 14px;
    color: {tokens.text_primary};
    font-size: 9pt;
    font-weight: 600;
    padding: 6px 12px;
    min-height: 28px;
}}

QPushButton#hwOverlayBtn:hover {{
    background-color: {tokens.accent};
    color: #FFFFFF;
}}

QDialog#hwModal {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border_strong};
    border-radius: 10px;
}}

QFrame#hwDropZone {{
    background-color: {tokens.surface_alt_bg};
    border: 2px dashed {tokens.border_strong};
    border-radius: 8px;
}}

QFrame#hwDropZone[dragActive="true"], QFrame#hwDropZone:focus {{
    background-color: {tokens.accent_soft};
    border-color: {tokens.accent};
}}

/* Progress & Filter Controls */

QPushButton#filterPill {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 14px;
    color: {tokens.text_secondary};
    padding: 5px 14px;
    font-size: 9pt;
    font-weight: 500;
}}

QPushButton#filterPill:hover {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.border_strong};
    color: {tokens.text_primary};
}}

QPushButton#filterPill[active="true"] {{
    background-color: {tokens.accent};
    border-color: {tokens.accent};
    color: #FFFFFF;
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

QListWidget#hwList:focus, QListWidget#subjectList:focus {{
    border: 2px solid {tokens.accent};
}}

QListWidget#hwList::item {{
    padding: 8px 10px;
    border-radius: 6px;
    border-bottom: 1px solid {tokens.border};
    margin-bottom: 2px;
}}

QListWidget#subjectList::item {{
    padding: 0px;
    border-radius: 6px;
    border-bottom: 1px solid {tokens.border};
    margin-bottom: 2px;
}}

QListWidget#hwList::item:selected, QListWidget#subjectList::item:selected {{
    background-color: {tokens.accent_soft};
    color: {tokens.accent};
}}

QListWidget#hwList::item:hover:!selected, QListWidget#subjectList::item:hover:!selected {{
    background-color: {tokens.surface_alt_bg};
}}

/* Progress Bars */

QProgressBar {{
    background-color: {tokens.surface_alt_bg};
    border: none;
    border-radius: 3px;
    height: 6px;
    text-align: center;
}}

QProgressBar::chunk {{
    background-color: {tokens.accent};
    border-radius: 3px;
}}

QProgressBar#masteryBar {{
    background-color: #E2ECEA;
    border-radius: 3px;
    height: 6px;
}}

QProgressBar#masteryBar::chunk {{
    background-color: {tokens.accent};
    border-radius: 3px;
}}

/* Inputs & Controls */

QLineEdit, QComboBox, QPlainTextEdit {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
    padding: 6px 12px;
    color: {tokens.text_primary};
    selection-background-color: {tokens.accent_soft};
    selection-color: {tokens.text_primary};
}}

QPlainTextEdit {{
    border-radius: 8px;
}}

QDateEdit {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
    padding: 5px 10px;
    min-width: 116px;
    color: {tokens.text_primary};
}}

QLineEdit:focus, QDateEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {tokens.accent};
}}

QLineEdit:disabled, QDateEdit:disabled, QComboBox:disabled, QPlainTextEdit:disabled {{
    background-color: {tokens.surface_alt_bg};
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
    border-radius: 8px;
    color: {tokens.text_primary};
    selection-background-color: {tokens.accent_soft};
    selection-color: {tokens.accent};
    outline: 0;
    padding: 4px;
}}

QComboBox QAbstractItemView:focus, QListView#subjectCompleterPopup:focus {{
    border: 2px solid {tokens.accent};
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

/* Buttons */

QPushButton {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
    color: {tokens.text_primary};
    padding: 6px 14px;
}}

QPushButton:focus {{
    border: 2px solid {tokens.accent};
    outline: none;
}}

QPushButton#navItem:focus {{
    border: 1px solid #FFFFFF;
    outline: none;
}}

QPushButton#iconNavBtn {{
    padding: 4px 0px;
    font-size: 12pt;
    font-weight: 700;
    min-width: 30px;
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
    background-color: #E2E8F0;
    border-color: #CBD5E1;
    color: #64748B;
}}

QPushButton#secondaryMutedButton {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border_strong};
    color: {tokens.text_primary};
    font-weight: 600;
}}

QPushButton#secondaryMutedButton:hover:!disabled {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.text_secondary};
}}

QPushButton#linkButton {{
    background-color: transparent;
    border: none;
    color: {tokens.accent};
    padding: 2px 4px;
    text-align: left;
}}

QPushButton#linkButton:hover {{
    color: {tokens.accent_hover};
    text-decoration: underline;
}}

/* Clean Table */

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

QTableWidget:focus {{
    border: 2px solid {tokens.accent};
}}

QTableWidget::item {{
    padding: 0px 12px;
    border-bottom: 1px solid {tokens.border};
}}

QTableWidget::item:selected {{
    background-color: {tokens.accent_soft};
}}

QHeaderView::section {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_secondary};
    border: none;
    border-bottom: 1px solid {tokens.border};
    padding: 8px 12px;
    font-size: 8.5pt;
    font-weight: 600;
    text-align: left;
}}

QTableCornerButton::section {{
    background-color: {tokens.surface_alt_bg};
    border: none;
    border-bottom: 1px solid {tokens.border};
}}

/* Scrollbars (Vertical & Horizontal) */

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
    """Apply the centralized Journal Mint Light stylesheet to a QApplication."""
    app.setStyleSheet(build_stylesheet(tokens))


def apply_pointing_cursors(root: QWidget) -> None:
    """Ensure all push buttons under root show a pointing-hand cursor."""
    for button in root.findChildren(QPushButton):
        button.setCursor(Qt.CursorShape.PointingHandCursor)
