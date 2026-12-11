"""Colors and Qt styles for the media-selection workspace."""

INK = "#17263d"
MUTED = "#53647b"
LINE = "#dce4ef"
SURFACE = "#ffffff"
SOFT = "#f6f8fc"
ACCENT = "#2652d9"
ACCENT_SOFT = "#ecf2ff"
SELECTED_LINE = "#9eb8ff"


WORKSPACE_STYLE = f"""
QMainWindow, QWidget#workspace, QWidget#workspaceBody {{
    background: #edf2f8;
    color: {INK};
    font-family: "Segoe UI";
    font-size: 13px;
}}
QScrollArea#workScroll {{ border: 0; background: #edf2f8; }}
QFrame#panel, QFrame#topBar, QFrame#outputBar, QDialog#settingsDialog {{
    background: {SURFACE};
    border: 1px solid {LINE};
    border-radius: 11px;
}}
QFrame#topBar, QFrame#outputBar {{ border-radius: 0; }}
QLabel {{ color: {INK}; background: transparent; }}
QLabel#workspaceTitle {{ font-size: 26px; font-weight: 700; }}
QLabel#brand {{ font-size: 17px; font-weight: 700; }}
QLabel#brandMark {{
    background: {ACCENT}; color: white; border-radius: 8px;
    font-size: 12px; font-weight: 700;
}}
QLabel#sectionTitle {{ font-size: 15px; font-weight: 650; }}
QLabel#muted, QLabel#fieldLabel {{ color: {MUTED}; font-size: 12px; }}
QLabel#duration {{
    background: {ACCENT_SOFT}; color: #25448c;
    border: 1px solid #d3e0ff; border-radius: 7px; padding: 8px 10px;
}}
QLabel#previewImage {{
    background: {SOFT}; border: 1px solid {LINE}; border-radius: 7px;
    color: {MUTED};
}}
QPushButton, QToolButton {{
    background: {SURFACE}; color: {INK}; border: 1px solid {LINE};
    border-radius: 7px; padding: 5px 10px;
}}
QPushButton:hover, QToolButton:hover {{ background: {ACCENT_SOFT}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled, QToolButton:disabled {{ color: #7d8ba0; background: {SOFT}; }}
QPushButton#primary {{
    background: {ACCENT}; color: white; font-weight: 650; min-height: 25px;
    border-color: {ACCENT};
}}
QPushButton#primary:hover {{ background: #1b42bb; }}
QPushButton#primary:focus {{ border: 1px solid #0d276e; }}
QPushButton#primary:disabled {{ background: #dfe7f6; color: #5a6d8b; border-color: #dfe7f6; }}
QPushButton#secondaryAction {{ background: {ACCENT_SOFT}; color: #294999; border-color: #ccdbff; }}
QToolButton#disclosure {{
    text-align: left; border: 0; border-bottom: 1px solid {LINE};
    border-radius: 0; font-weight: 600; padding: 7px 3px;
}}
QLineEdit, QComboBox, QSpinBox {{
    border: 1px solid {LINE}; border-radius: 6px; padding: 4px 7px;
    background: {SURFACE}; color: {INK}; selection-background-color: {ACCENT};
}}
QLineEdit#sourcePath {{ background: {SOFT}; color: {MUTED}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{
    background: {SURFACE}; color: {INK}; selection-background-color: {ACCENT_SOFT};
    selection-color: {INK}; border: 1px solid {LINE};
}}
QListWidget#mediaList {{
    border: 0; background: {SURFACE}; outline: 0;
}}
QTableWidget#renderQueue {{
    border: 0; gridline-color: {LINE}; background: {SURFACE}; color: {INK};
    alternate-background-color: {SOFT}; selection-background-color: {ACCENT_SOFT};
    selection-color: {INK};
}}
QHeaderView::section {{
    background: {SURFACE}; color: {MUTED}; padding: 4px 6px;
    border: 0; border-bottom: 1px solid {LINE};
}}
QPlainTextEdit#renderLog {{
    background: {SOFT}; color: {INK}; border: 1px solid {LINE};
    border-radius: 7px; padding: 4px;
}}
QProgressBar {{
    background: {SOFT}; border: 1px solid {LINE};
    border-radius: 5px; color: {INK}; text-align: center;
}}
QProgressBar::chunk {{ background: #acc0fc; border-radius: 4px; }}
"""
