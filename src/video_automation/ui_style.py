import re

INK = "#eff4f5"
MUTED = "#acb8bf"
LINE = "#333b40"
SURFACE = "#191e21"
SOFT = "#1e2428"
ACCENT = "#59efc6"
ACCENT_SOFT = "#163c36"
SELECTED_LINE = "#387c70"

DARK_STYLE = """
QWidget {color:#eff4f5;font: 13px "Segoe UI";selection-background-color:#23594f;}
QMainWindow,QWidget#workspace,QDialog,QMenu,QAbstractItemView {background:#101416}
QFrame#panel,QFrame#topBar,QFrame#outputBar {background:#191e21;border:1px solid #40494d;border-radius:8px}
QLabel#sectionTitle,QLabel#workspaceTitle,QLabel#brand {font-size:17px;font-weight:700}
QLabel#brandMark {background:#59efc6;color:#10221d;border-radius:7px;font-size:17px;font-weight:bold}
QLabel#muted,QLabel#fieldLabel,QToolButton {color:#b8c5cc;font-size:12px}
QLabel#duration {color:#59efc6;font-weight:bold}
QPushButton,QComboBox,QLineEdit,QSpinBox,QToolButton {background:#22292d;border:1px solid #4c575c;border-radius:5px;padding:4px 8px;min-height:18px}
QPushButton:hover,QToolButton:hover,QComboBox:hover,QLineEdit:focus {border-color:#59efc6}
QPushButton#primary,QPushButton:checked {background:#59efc6;color:#081b17;font-weight:bold;border-color:#59efc6}
QPushButton#primary:disabled,QPushButton:disabled {background:#293532;color:#8ba19b;border-color:#394641}
QPushButton#stop:enabled {color:#ff9085;border-color:#ff9085}
QListWidget,QTableWidget,QPlainTextEdit {border:0;background:#191e21;alternate-background-color:#20262a}
QHeaderView::section {background:#252c30;color:#cfdadd;border:none;padding:5px}
QTableWidget::item {padding:3px;border-bottom:1px solid #31393d}
QScrollBar:vertical {background:#242a2e;width:8px}
QScrollBar::handle:vertical {background:#637077;min-height:20px;border-radius:4px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none}
QProgressBar {background:#30393e;border:0;border-radius:5px;text-align:center;color:white}
QProgressBar::chunk {background:#197c68;border-radius:5px}
QToolTip {background:#22292d;color:#eff4f5;border:1px solid #526068}
QCheckBox {spacing:8px;padding:5px}
QCheckBox::indicator {width:17px;height:17px;border:1px solid #637077;border-radius:4px;background:#191e21}
QCheckBox::indicator:checked {background:#59efc6;border:3px solid #191e21;width:13px;height:13px}
QLineEdit {placeholder-text-color:#acb8bf}
QWidget {selection-color:white}
"""

LIGHT_COLORS = {
    INK: "#182c34", MUTED: "#526871", LINE: "#e1e9ed", SURFACE: "#ffffff",
    SOFT: "#f7fafb", ACCENT: "#007660", ACCENT_SOFT: "#dcf6ed", SELECTED_LINE: "#67bda7",
    "#101416": "#f1f5f7", "#40494d": "#d5e0e5", "#10221d": "#ffffff",
    "#b8c5cc": "#526570", "#22292d": "#ffffff", "#4c575c": "#becdd4",
    "#081b17": "#ffffff", "#293532": "#e8eff0", "#8ba19b": "#64757c",
    "#394641": "#d3dfe2", "#ff9085": "#b52e27", "#ff9687": "#b52e27",
    "#20262a": "#f6f9fa", "#252c30": "#eaf1f4", "#cfdadd": "#354c58",
    "#31393d": "#e4ecef", "#242a2e": "#eef3f5", "#637077": "#80949d",
    "#23594f": "#007660", "#a8b8ce": "#798e98",
}


def theme_color(color, dark):
    return color if dark else LIGHT_COLORS.get(color, color)


LIGHT_STYLE = re.sub(r"#[0-9a-f]{6}", lambda m: theme_color(m.group(), False), DARK_STYLE)


def workspace_style(dark):
    return DARK_STYLE if dark else LIGHT_STYLE
