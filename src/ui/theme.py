"""Centralized palette tokens and QSS builder for Journal Desktop."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QApplication


@dataclass(frozen=True, slots=True)
class ThemeTokens:
    window_bg: str = "#111318"
    surface_bg: str = "#181B22"
    surface_alt_bg: str = "#1F232C"
    sidebar_bg: str = "#14161C"
    border: str = "#282D38"
    text_primary: str = "#ECEEF2"
    text_muted: str = "#8C95A6"
    accent: str = "#4F7DF3"
    accent_hover: str = "#3B6AE0"
    accent_text: str = "#FFFFFF"
    selection_bg: str = "#222E4A"
    status_online_bg: str = "#113327"
    status_online_fg: str = "#6EE7B7"
    status_cache_bg: str = "#332611"
    status_cache_fg: str = "#FCD34D"
    status_error_bg: str = "#38161A"
    status_error_fg: str = "#FCA5A5"
    demo_badge_bg: str = "#1D2C4D"
    demo_badge_fg: str = "#93C5FD"
    font_family: str = "Segoe UI"
    font_size_pt: int = 10


DARK_THEME = ThemeTokens()

LIGHT_THEME = ThemeTokens(
    window_bg="#F6F7F9",
    surface_bg="#FFFFFF",
    surface_alt_bg="#F0F2F5",
    sidebar_bg="#EFF1F5",
    border="#E1E4EA",
    text_primary="#16181D",
    text_muted="#656D7B",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_text="#FFFFFF",
    selection_bg="#E5EDFF",
    status_online_bg="#DCFCE7",
    status_online_fg="#166534",
    status_cache_bg="#FEF3C7",
    status_cache_fg="#92400E",
    status_error_bg="#FEE2E2",
    status_error_fg="#991B1B",
    demo_badge_bg="#DBEAFE",
    demo_badge_fg="#1E40AF",
)

DEFAULT_THEME = DARK_THEME


def build_stylesheet(tokens: ThemeTokens = DEFAULT_THEME) -> str:
    """Build the application-wide QSS from design tokens."""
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

QWidget#sidebar {{
    background-color: {tokens.sidebar_bg};
    border-right: 1px solid {tokens.border};
}}

QLabel#appTitle {{
    font-size: 12pt;
    font-weight: 700;
    padding: 4px 2px;
    letter-spacing: 0.2px;
}}

QLabel#pageTitle {{
    font-size: 14pt;
    font-weight: 700;
}}

QLabel#sectionTitle {{
    font-size: 11pt;
    font-weight: 600;
}}

QLabel#mutedText {{
    color: {tokens.text_muted};
}}

QLabel#statValue {{
    font-size: 16pt;
    font-weight: 700;
    color: {tokens.text_primary};
}}

QLabel#statLabel {{
    font-size: 9pt;
    color: {tokens.text_muted};
}}

QLabel#errorLabel {{
    background-color: {tokens.status_error_bg};
    color: {tokens.status_error_fg};
    border: 1px solid {tokens.status_error_fg};
    border-radius: 6px;
    padding: 8px 12px;
}}

QLabel#sourceBadge, QLabel#pillBadge {{
    border-radius: 6px;
    padding: 3px 10px;
    font-size: 9pt;
    font-weight: 600;
}}

QLabel#pillBadge {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_muted};
    border: 1px solid {tokens.border};
}}

QLabel#sourceBadge[sourceState="online"] {{
    background-color: {tokens.status_online_bg};
    color: {tokens.status_online_fg};
}}

QLabel#sourceBadge[sourceState="cache"] {{
    background-color: {tokens.status_cache_bg};
    color: {tokens.status_cache_fg};
}}

QLabel#sourceBadge[sourceState="offline"] {{
    background-color: {tokens.status_error_bg};
    color: {tokens.status_error_fg};
}}

QLabel#sourceBadge[sourceState="demo"] {{
    background-color: {tokens.demo_badge_bg};
    color: {tokens.demo_badge_fg};
}}

QFrame#profileCard, QFrame#statCard, QFrame#lessonRow, QFrame#statePanel {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
}}

QFrame#profileCard {{
    padding: 10px;
}}

QFrame#statCard {{
    padding: 10px 14px;
}}

QFrame#lessonRow {{
    padding: 12px 16px;
}}

QFrame#lessonRow:hover {{
    border-color: {tokens.accent};
}}

QLabel#profileTitle {{
    font-weight: 600;
    color: {tokens.text_primary};
}}

QLabel#lessonTime {{
    font-size: 10pt;
    font-weight: 700;
    color: {tokens.text_primary};
}}

QFrame#summaryBar {{
    background-color: transparent;
    border: none;
}}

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

QStatusBar, QStatusBar#statusBar {{
    background-color: {tokens.sidebar_bg};
    border-top: 1px solid {tokens.border};
    color: {tokens.text_muted};
    padding: 4px 10px;
}}

QStatusBar::item {{
    border: none;
}}

QListWidget#navList {{
    background-color: transparent;
    border: none;
    outline: 0;
}}

QListWidget#navList::item {{
    padding: 9px 12px;
    border-radius: 6px;
    border-left: 3px solid transparent;
    margin-bottom: 3px;
}}

QListWidget#navList::item:selected {{
    background-color: {tokens.selection_bg};
    border-left: 3px solid {tokens.accent};
    color: {tokens.text_primary};
    font-weight: 600;
}}

QListWidget#navList::item:hover:!selected {{
    background-color: {tokens.surface_alt_bg};
}}

QListWidget#hwList {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
    outline: 0;
    padding: 4px;
}}

QListWidget#hwList::item {{
    padding: 10px 12px;
    border-radius: 6px;
    border-bottom: 1px solid {tokens.border};
    margin-bottom: 2px;
}}

QListWidget#hwList::item:selected {{
    background-color: {tokens.selection_bg};
    color: {tokens.text_primary};
}}

QListWidget#hwList::item:hover:!selected {{
    background-color: {tokens.surface_alt_bg};
}}

QLineEdit, QComboBox, QPlainTextEdit {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    padding: 7px 10px;
}}

QDateEdit {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    padding: 6px 10px;
    min-width: 118px;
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

QComboBox QAbstractItemView {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    selection-background-color: {tokens.selection_bg};
    selection-color: {tokens.text_primary};
}}

QSplitter::handle {{
    background-color: transparent;
}}

QSplitter::handle:horizontal {{
    width: 8px;
}}

QPushButton {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 6px;
    padding: 7px 14px;
}}

QPushButton:hover:!disabled {{
    background-color: {tokens.surface_alt_bg};
    border-color: {tokens.text_muted};
}}

QPushButton:disabled {{
    color: {tokens.text_muted};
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

QPushButton#linkButton {{
    background-color: transparent;
    border: none;
    color: {tokens.accent};
    padding: 2px 4px;
    text-align: left;
}}

QPushButton#linkButton:hover {{
    text-decoration: underline;
}}

QTableWidget {{
    background-color: {tokens.surface_bg};
    border: 1px solid {tokens.border};
    border-radius: 8px;
    outline: 0;
    selection-background-color: {tokens.selection_bg};
    selection-color: {tokens.text_primary};
}}

QTableWidget::item {{
    padding: 8px 12px;
    border-bottom: 1px solid {tokens.border};
}}

QTableWidget::item:selected {{
    background-color: {tokens.selection_bg};
    color: {tokens.text_primary};
}}

QHeaderView::section {{
    background-color: {tokens.surface_alt_bg};
    color: {tokens.text_muted};
    border: none;
    border-bottom: 1px solid {tokens.border};
    padding: 9px 12px;
    font-weight: 600;
    text-align: left;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {tokens.border};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""


def apply_theme(app: QApplication, tokens: ThemeTokens = DEFAULT_THEME) -> None:
    """Apply the centralized stylesheet to a QApplication instance."""
    app.setStyleSheet(build_stylesheet(tokens))
