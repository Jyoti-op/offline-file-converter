"""The window. Drag files in, pick formats, press Convert."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from string import Template

from PySide6.QtCore import QSettings, Qt, QThreadPool, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QKeySequence, QPalette, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QRadioButton, QStackedWidget, QTableWidget,
    QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from . import APP_NAME, __version__, engines, tools
from .batch import ConvertJob, DocBatchJob, MergeJob

# ----------------------------------------------------------------------------- look & feel

THEMES = {
    "light": dict(bg="#f4f5f9", card="#ffffff", border="#e5e7ee", text="#111827", muted="#6b7280",
                  accent="#4f46e5", accent_hover="#4338ca", accent_soft="#eef2ff", input="#ffffff",
                  hover="#f3f4f8", success="#16a34a", danger="#dc2626", warn="#d97706",
                  track="#eceef4", sel="#e0e7ff", success_soft="#ecfdf3", danger_soft="#fef2f2"),
    "dark": dict(bg="#0e1016", card="#161922", border="#262b38", text="#e6e8ef", muted="#9aa3b2",
                 accent="#818cf8", accent_hover="#6366f1", accent_soft="#1f2340", input="#10131a",
                 hover="#1d212c", success="#4ade80", danger="#f87171", warn="#fbbf24",
                 track="#232836", sel="#262c4a", success_soft="#10291b", danger_soft="#2e1616"),
}

QSS = Template("""
* { font-family: "Segoe UI", "Segoe UI Emoji", sans-serif; font-size: 13px; color: $text; }
QMainWindow, #root { background: $bg; }
#title { font-size: 21px; font-weight: 700; }
#subtitle, .muted, QLabel[muted="true"] { color: $muted; }
#pill { background: $success_soft; color: $success; border-radius: 11px; padding: 3px 12px;
        font-weight: 600; font-size: 12px; }
#card, #emptyCard { background: $card; border: 1px solid $border; border-radius: 12px; }
#emptyCard { border: 2px dashed $border; }
#emptyCard[dragging="true"], QTableWidget[dragging="true"] { border: 2px dashed $accent; background: $accent_soft; }
#emptyTitle { font-size: 18px; font-weight: 700; }
#section { font-weight: 700; color: $muted; font-size: 11px; letter-spacing: 1px; }
QPushButton, QToolButton { background: $card; border: 1px solid $border; border-radius: 8px;
                           padding: 7px 14px; }
QPushButton:hover, QToolButton:hover { background: $hover; }
QPushButton:disabled { color: $muted; }
QPushButton#primary { background: $accent; color: white; border: none; font-weight: 700;
                      padding: 10px 26px; font-size: 14px; }
QPushButton#primary:hover { background: $accent_hover; }
QPushButton#primary:disabled { background: $border; color: $muted; }
QPushButton#danger { color: $danger; }
QPushButton#seg { border-radius: 0; padding: 6px 16px; margin: 0; }
QPushButton#seg[pos="first"] { border-top-left-radius: 8px; border-bottom-left-radius: 8px; }
QPushButton#seg[pos="last"] { border-top-right-radius: 8px; border-bottom-right-radius: 8px; }
QPushButton#seg:checked { background: $accent; color: white; border-color: $accent; font-weight: 600; }
QToolButton#rowx { border: none; background: transparent; color: $muted; padding: 2px 6px; font-size: 14px; }
QToolButton#rowx:hover { color: $danger; background: $danger_soft; border-radius: 6px; }
QToolButton#theme { border-radius: 16px; padding: 4px 8px; font-size: 15px; }
QComboBox, QLineEdit, QSpinBox { background: $input; border: 1px solid $border; border-radius: 7px;
                                 padding: 4px 8px; min-height: 20px; }
QComboBox:hover, QLineEdit:hover, QSpinBox:hover { border-color: $accent; }
QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled { color: $muted; }
QComboBox QAbstractItemView { background: $card; border: 1px solid $border; selection-background-color: $sel;
                              selection-color: $text; outline: 0; }
QTableWidget { background: $card; border: 1px solid $border; border-radius: 12px; gridline-color: transparent;
               selection-background-color: $sel; selection-color: $text; outline: 0; }
QTableWidget::item { border-bottom: 1px solid $border; padding-left: 6px; }
QHeaderView::section { background: $card; color: $muted; border: none; border-bottom: 1px solid $border;
                       padding: 8px 6px; font-weight: 600; font-size: 12px; }
QTableCornerButton::section { background: $card; border: none; }
QProgressBar { background: $track; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }
QProgressBar::chunk { background: $accent; border-radius: 4px; }
QProgressBar[state="done"]::chunk { background: $success; }
QProgressBar[state="failed"]::chunk { background: $danger; }
QProgressBar#overall { max-height: 10px; min-height: 10px; border-radius: 5px; }
QProgressBar#overall::chunk { border-radius: 5px; }
#banner { border-radius: 10px; padding: 4px; }
#banner[kind="ok"] { background: $success_soft; border: 1px solid $success; }
#banner[kind="bad"] { background: $danger_soft; border: 1px solid $danger; }
QPlainTextEdit { background: $card; border: 1px solid $border; border-radius: 10px;
                 font-family: Consolas, monospace; font-size: 12px; }
QRadioButton { spacing: 7px; }
QRadioButton::indicator { width: 12px; height: 12px; border-radius: 8px; border: 2px solid $muted; background: $input; }
QRadioButton::indicator:hover { border-color: $accent; }
QRadioButton::indicator:checked { border: 4px solid $accent; width: 8px; height: 8px; background: #ffffff; }
QStatusBar { background: $bg; color: $muted; }
QStatusBar QLabel { color: $muted; font-size: 12px; }
QMenu { background: $card; border: 1px solid $border; padding: 4px; }
QMenu::item { padding: 6px 18px; border-radius: 6px; }
QMenu::item:selected { background: $sel; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: $border; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QToolTip { background: $card; color: $text; border: 1px solid $border; padding: 6px; }
""")

KIND_LABEL = {"image": "Image", "pdf": "PDF", "doc": "Word", "sheet": "Excel",
              "slide": "Slides", "audio": "Audio", "video": "Video"}
KIND_COLOR = {"image": "#db2777", "pdf": "#dc2626", "doc": "#2563eb", "sheet": "#059669",
              "slide": "#ea580c", "audio": "#7c3aed", "video": "#0891b2"}
CATEGORY_ICON = {"Images": "🖼️", "PDF": "📄", "Documents": "📝", "Audio": "🎵", "Video": "🎬"}

COL_TYPE, COL_FILE, COL_TARGET, COL_STATUS, COL_SIZE, COL_PROGRESS, COL_X = range(7)


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def duration(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}" if sec >= 60 else f"{sec}s"


def path_size(p: Path) -> int:
    try:
        if p.is_dir():
            return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        return p.stat().st_size
    except OSError:
        return 0


def resource(name: str) -> Path | None:
    for d in (tools.app_dir(), Path(getattr(sys, "_MEIPASS", tools.app_dir()))):
        p = d / "assets" / name
        if p.exists():
            return p
    return None


def reveal(path: str | Path) -> None:
    """Open Explorer with the file selected (or open the folder)."""
    p = Path(path)
    if os.name == "nt":
        if p.is_dir():
            os.startfile(p)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(f'explorer /select,"{p}"')
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p if p.is_dir() else p.parent)])


def open_file(path: str | Path) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


class Row:
    def __init__(self, path: Path, kind: str):
        self.path, self.kind = path, kind
        self.size = path_size(path)
        self.state = "ready"       # ready | running | done | failed | cancelled
        self.msg = "Ready"
        self.warn = False
        self.frac = 0.0
        self.outputs: list[str] = []
        self.combo: QComboBox | None = None
        self.bar: QProgressBar | None = None
        self.status: QTableWidgetItem | None = None
        self.size_item: QTableWidgetItem | None = None


# ----------------------------------------------------------------------------- window

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  v{__version__}")
        self.resize(1180, 800)
        self.setMinimumSize(940, 640)
        self.setAcceptDrops(True)
        icon = resource("icon.ico")
        if icon:
            self.setWindowIcon(QIcon(str(icon)))

        self.settings = QSettings("OfflineFileConverter", "OfflineFileConverter")
        self.rows: list[Row] = []
        self.jobs: dict[int, Row] = {}
        self.live_jobs: list = []      # keep Python refs alive while running
        self.pool = QThreadPool()
        self.cancel_event = threading.Event()
        self.running = False
        self.merging = False
        self.remaining = self.total = 0
        self.started_at = 0.0
        self.has_lo = tools.find_soffice() is not None
        self.has_ff = tools.find_ffmpeg() is not None
        self.theme = self.settings.value("theme", "") or self._system_theme()

        self._build_ui()
        self._load_settings()
        self.apply_theme(self.theme)
        self._refresh()

        self.ticker = QTimer(self, interval=400)
        self.ticker.timeout.connect(self._tick)

    # ------------------------------------------------------------------ theme
    @staticmethod
    def _system_theme() -> str:
        try:
            return "dark" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
        except Exception:
            return "light"

    def apply_theme(self, name: str) -> None:
        self.theme = name
        c = THEMES[name]
        app = QApplication.instance()
        pal = QPalette()
        for role, key in ((QPalette.Window, "bg"), (QPalette.Base, "input"), (QPalette.AlternateBase, "hover"),
                          (QPalette.Button, "card"), (QPalette.Text, "text"), (QPalette.WindowText, "text"),
                          (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                          (QPalette.ToolTipBase, "card"), (QPalette.ToolTipText, "text"),
                          (QPalette.PlaceholderText, "muted")):
            pal.setColor(role, QColor(c[key]))
        pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
        app.setPalette(pal)
        app.setStyleSheet(QSS.substitute(c))
        self.btn_theme.setText("☀️" if name == "dark" else "🌙")
        self.btn_theme.setToolTip("Switch to light mode" if name == "dark" else "Switch to dark mode")
        for row in self.rows:
            self._paint(row)

    def toggle_theme(self) -> None:
        self.apply_theme("light" if self.theme == "dark" else "dark")
        self.settings.setValue("theme", self.theme)

    # ------------------------------------------------------------------ build UI
    def _build_ui(self) -> None:
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(20, 16, 20, 10)
        lay.setSpacing(12)

        # header -------------------------------------------------------
        head = QHBoxLayout()
        logo = QLabel()
        png = resource("icon.png")
        if png:
            logo.setPixmap(QPixmap(str(png)).scaled(44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        head.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(QLabel(APP_NAME, objectName="title"))
        titles.addWidget(QLabel("Convert documents, images, audio and video — right on this computer.",
                                objectName="subtitle"))
        head.addLayout(titles)
        head.addStretch()
        pill = QLabel("🔒  Offline · nothing is uploaded", objectName="pill")
        pill.setToolTip("All conversion happens on this PC. The app never connects to the internet.")
        head.addWidget(pill)
        self.btn_theme = QToolButton(objectName="theme")
        self.btn_theme.clicked.connect(self.toggle_theme)
        head.addWidget(self.btn_theme)
        lay.addLayout(head)

        # toolbar ------------------------------------------------------
        bar = QHBoxLayout()
        self.btn_add = QPushButton("＋  Add files")
        self.btn_add_dir = QPushButton("📁  Add folder")
        self.btn_remove = QPushButton("Remove selected")
        self.btn_clear = QPushButton("Clear all", objectName="danger")
        self.btn_add.setToolTip("Ctrl+O")
        self.btn_add_dir.setToolTip("Ctrl+Shift+O — includes subfolders")
        self.btn_remove.setToolTip("Delete key")
        self.btn_add.clicked.connect(self.pick_files)
        self.btn_add_dir.clicked.connect(self.pick_folder)
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear_all)
        for b in (self.btn_add, self.btn_add_dir, self.btn_remove, self.btn_clear):
            bar.addWidget(b)
        bar.addStretch()
        self.summary = QLabel(objectName="subtitle")
        bar.addWidget(self.summary)
        lay.addLayout(bar)

        # file list / empty state ---------------------------------------
        self.stack = QStackedWidget()
        self.empty = QFrame(objectName="emptyCard")
        ev = QVBoxLayout(self.empty)
        ev.setAlignment(Qt.AlignCenter)
        ev.setSpacing(10)
        big = QLabel("📂", alignment=Qt.AlignCenter)
        big.setStyleSheet("font-size: 54px;")
        ev.addWidget(big)
        ev.addWidget(QLabel("Drop files or folders here", objectName="emptyTitle", alignment=Qt.AlignCenter))
        hint = QLabel("Add as many as you like — they're converted together in one go.", alignment=Qt.AlignCenter)
        hint.setProperty("muted", True)
        ev.addWidget(hint)
        eb = QHBoxLayout()
        eb.setAlignment(Qt.AlignCenter)
        b1 = QPushButton("＋  Add files", objectName="primary")
        b1.clicked.connect(self.pick_files)
        b2 = QPushButton("📁  Add folder")
        b2.clicked.connect(self.pick_folder)
        eb.addWidget(b1)
        eb.addWidget(b2)
        ev.addSpacing(6)
        ev.addLayout(eb)
        ev.addSpacing(6)
        chips = QHBoxLayout()
        chips.setAlignment(Qt.AlignCenter)
        for kind in ("pdf", "doc", "sheet", "slide", "image", "audio", "video"):
            chips.addWidget(self._badge(kind))
        ev.addLayout(chips)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Type", "File", "Convert to", "Status", "Size", "Progress", ""])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(COL_FILE, QHeaderView.Stretch)
        hh.setHighlightSections(False)
        for c, w in ((COL_TYPE, 84), (COL_TARGET, 104), (COL_STATUS, 230), (COL_SIZE, 190),
                     (COL_PROGRESS, 120), (COL_X, 40)):
            hh.setSectionResizeMode(c, QHeaderView.Fixed if c in (COL_TYPE, COL_X) else QHeaderView.Interactive)
            self.table.setColumnWidth(c, w)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.StrongFocus)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.cellDoubleClicked.connect(self._row_double_clicked)
        self.table.setWordWrap(False)
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.table)
        lay.addWidget(self.stack, stretch=1)

        # settings card -------------------------------------------------
        card = QFrame(objectName="card")
        g = QGridLayout(card)
        g.setContentsMargins(18, 14, 18, 14)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(12)

        g.addWidget(QLabel("OUTPUT FORMAT", objectName="section"), 0, 0)
        fmt = QHBoxLayout()
        fmt.setSpacing(6)
        self.defaults: dict[str, QComboBox] = {}
        for cat, outs in engines.CATEGORY_OUTPUTS.items():
            fmt.addWidget(QLabel(f"{CATEGORY_ICON[cat]} {cat}"))
            cb = QComboBox()
            cb.addItems([o.upper() for o in outs])
            cb.setCurrentText(engines.CATEGORY_DEFAULT[cat].upper())
            cb.setToolTip(f"Convert all {cat.lower()} to this format (you can still change single files)")
            cb.currentTextChanged.connect(lambda txt, c=cat: self._apply_default(c, txt.lower()))
            self.defaults[cat] = cb
            fmt.addWidget(cb)
            fmt.addSpacing(12)
        fmt.addStretch()
        g.addLayout(fmt, 0, 1)

        g.addWidget(QLabel("QUALITY", objectName="section"), 1, 0)
        ql = QHBoxLayout()
        ql.setSpacing(0)
        self.quality_group = QButtonGroup(self)
        tips = ("Best quality, bigger files", "Good quality, sensible size (recommended)",
                "Smallest files — good for email and sharing")
        for i, (label, pos) in enumerate((("High", "first"), ("Balanced", "mid"), ("Small file", "last"))):
            b = QPushButton(label, objectName="seg", checkable=True)
            b.setProperty("pos", pos)
            b.setToolTip(tips[i])
            self.quality_group.addButton(b, i)
            ql.addWidget(b)
        self.quality_group.button(1).setChecked(True)
        ql.addSpacing(28)
        ql.addWidget(QLabel("Files at once"))
        ql.addSpacing(8)
        self.workers = QComboBox()
        self.workers.addItems([str(n) for n in range(1, max(2, os.cpu_count() or 4) + 1)])
        self.workers.setCurrentText(str(min(4, os.cpu_count() or 2)))
        self.workers.setToolTip("How many files to convert at the same time.\n"
                                "Higher is faster on strong PCs but uses more memory.")
        ql.addWidget(self.workers)
        ql.addStretch()
        g.addLayout(ql, 1, 1)

        g.addWidget(QLabel("SAVE TO", objectName="section"), 2, 0)
        sl = QHBoxLayout()
        self.rb_same = QRadioButton("Next to each original")
        self.rb_custom = QRadioButton("This folder:")
        grp = QButtonGroup(self)
        grp.addButton(self.rb_same)
        grp.addButton(self.rb_custom)
        self.rb_same.setChecked(True)
        self.out_edit = QLineEdit(placeholderText="Choose a folder…")
        self.out_edit.textEdited.connect(lambda _: self.rb_custom.setChecked(True))
        self.btn_browse = QPushButton("Browse…")
        self.btn_browse.clicked.connect(self.pick_out_dir)
        sl.addWidget(self.rb_same)
        sl.addSpacing(16)
        sl.addWidget(self.rb_custom)
        sl.addWidget(self.out_edit, stretch=1)
        sl.addWidget(self.btn_browse)
        g.addLayout(sl, 2, 1)
        g.setColumnStretch(1, 1)
        lay.addWidget(card)

        # result banner -------------------------------------------------
        self.banner = QFrame(objectName="banner")
        bl = QHBoxLayout(self.banner)
        bl.setContentsMargins(14, 6, 8, 6)
        self.banner_text = QLabel()
        self.banner_text.setStyleSheet("font-weight: 600; background: transparent;")
        bl.addWidget(self.banner_text, stretch=1)
        self.banner_open = QPushButton("📂  Open folder")
        self.banner_open.clicked.connect(self.open_output)
        bl.addWidget(self.banner_open)
        bx = QToolButton(objectName="rowx", text="✕")
        bx.clicked.connect(lambda: self.banner.setVisible(False))
        bl.addWidget(bx)
        self.banner.setVisible(False)
        lay.addWidget(self.banner)

        # action bar ----------------------------------------------------
        act = QHBoxLayout()
        self.btn_merge = QPushButton("📄  Merge into one PDF")
        self.btn_merge.setToolTip("Combine images, PDFs and documents into a single PDF.\n"
                                  "Select rows first to merge only those (in list order).")
        self.btn_merge.clicked.connect(self.merge_pdf)
        self.btn_open = QPushButton("📂  Open output folder")
        self.btn_open.clicked.connect(self.open_output)
        self.btn_log = QPushButton("Details ▾", checkable=True)
        self.btn_log.toggled.connect(self._toggle_log)
        act.addWidget(self.btn_merge)
        act.addWidget(self.btn_open)
        act.addWidget(self.btn_log)
        act.addStretch()
        prog = QVBoxLayout()
        prog.setSpacing(3)
        self.overall_label = QLabel()
        self.overall_label.setProperty("muted", True)
        self.overall_label.setAlignment(Qt.AlignRight)
        self.overall = QProgressBar(objectName="overall", maximum=1000, textVisible=False)
        self.overall.setFixedWidth(280)
        prog.addWidget(self.overall_label)
        prog.addWidget(self.overall)
        self.prog_box = QWidget()
        self.prog_box.setLayout(prog)
        self.prog_box.setVisible(False)
        act.addWidget(self.prog_box)
        act.addSpacing(10)
        self.btn_cancel = QPushButton("Cancel", objectName="danger")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self.cancel)
        self.btn_go = QPushButton("Convert", objectName="primary")
        self.btn_go.setToolTip("Ctrl+Enter")
        self.btn_go.clicked.connect(self.start)
        act.addWidget(self.btn_cancel)
        act.addWidget(self.btn_go)
        lay.addLayout(act)

        self.log_box = QPlainTextEdit(readOnly=True)
        self.log_box.setMaximumHeight(130)
        self.log_box.setPlaceholderText("Activity log")
        self.log_box.setVisible(False)
        lay.addWidget(self.log_box)

        # status bar ----------------------------------------------------
        ff = "✓ FFmpeg" if self.has_ff else "✗ FFmpeg missing (audio/video off)"
        lo = ("✓ LibreOffice" if self.has_lo else
              "✗ LibreOffice not found — Word/Excel/PowerPoint need it (free at libreoffice.org)")
        self.statusBar().addWidget(QLabel(f"  Engines:  {ff}   ·   {lo}   ·   ✓ Pillow   ·   ✓ PDFium"))
        self.statusBar().addPermanentWidget(QLabel(f"v{__version__}  "))
        self.statusBar().setSizeGripEnabled(False)

        # shortcuts -----------------------------------------------------
        QShortcut(QKeySequence.Open, self, activated=self.pick_files)
        QShortcut(QKeySequence("Ctrl+Shift+O"), self, activated=self.pick_folder)
        QShortcut(QKeySequence.Delete, self.table, activated=self.remove_selected)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.start)
        QShortcut(QKeySequence("Escape"), self, activated=lambda: self.running and self.cancel())

    def _badge(self, kind: str) -> QLabel:
        col = QColor(KIND_COLOR[kind])
        lab = QLabel(KIND_LABEL[kind], alignment=Qt.AlignCenter)
        lab.setStyleSheet(f"background: rgba({col.red()},{col.green()},{col.blue()},38); color: {col.name()};"
                          "border-radius: 9px; padding: 2px 10px; font-weight: 700; font-size: 11px;")
        return lab

    def _toggle_log(self, on: bool) -> None:
        self.log_box.setVisible(on)
        self.btn_log.setText("Details ▴" if on else "Details ▾")

    # ------------------------------------------------------------------ settings persistence
    def _load_settings(self) -> None:
        s = self.settings
        for cat, cb in self.defaults.items():
            v = s.value(f"default/{cat}")
            if v and cb.findText(v) >= 0:
                cb.setCurrentText(v)
        q = int(s.value("quality", 1))
        if self.quality_group.button(q):
            self.quality_group.button(q).setChecked(True)
        w = str(s.value("workers", self.workers.currentText()))
        if self.workers.findText(w) >= 0:
            self.workers.setCurrentText(w)
        self.out_edit.setText(s.value("out_dir", ""))
        if s.value("custom_out", "false") == "true" and self.out_edit.text():
            self.rb_custom.setChecked(True)

    def _save_settings(self) -> None:
        s = self.settings
        for cat, cb in self.defaults.items():
            s.setValue(f"default/{cat}", cb.currentText())
        s.setValue("quality", self.quality_group.checkedId())
        s.setValue("workers", self.workers.currentText())
        s.setValue("out_dir", self.out_edit.text())
        s.setValue("custom_out", "true" if self.rb_custom.isChecked() else "false")

    # ------------------------------------------------------------------ drag & drop
    def _set_dragging(self, on: bool) -> None:
        for w in (self.empty, self.table):
            w.setProperty("dragging", on)
            repolish(w)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and not self.running:
            e.acceptProposedAction()
            self._set_dragging(True)

    def dragLeaveEvent(self, e):
        self._set_dragging(False)

    def dropEvent(self, e):
        self._set_dragging(False)
        self.add_paths([Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()])

    # ------------------------------------------------------------------ adding / removing files
    def pick_files(self):
        if self.running:
            return
        exts = " ".join(f"*.{x}" for x in sorted(engines.supported_extensions()))
        files, _ = QFileDialog.getOpenFileNames(self, "Add files", self.settings.value("last_dir", ""),
                                                f"Supported files ({exts});;All files (*)")
        if files:
            self.settings.setValue("last_dir", str(Path(files[0]).parent))
            self.add_paths([Path(f) for f in files])

    def pick_folder(self):
        if self.running:
            return
        d = QFileDialog.getExistingDirectory(self, "Add a folder (includes subfolders)",
                                             self.settings.value("last_dir", ""))
        if d:
            self.settings.setValue("last_dir", d)
            self.add_paths([Path(d)])

    def pick_out_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Save converted files to", self.out_edit.text())
        if d:
            self.out_edit.setText(d)
            self.rb_custom.setChecked(True)

    def add_paths(self, paths: list[Path]) -> None:
        if self.running:
            return
        existing = {str(r.path).lower() for r in self.rows}
        added = skipped = 0
        files: list[Path] = []
        for p in paths:
            if p.is_dir():
                files += sorted(f for f in p.rglob("*") if f.is_file())
            elif p.is_file():
                files.append(p)
        self.table.setUpdatesEnabled(False)
        for f in files:
            kind = engines.kind_of(f)
            if kind is None or ".converting." in f.name:
                skipped += 1
                continue
            if str(f).lower() in existing:
                continue
            existing.add(str(f).lower())
            self._add_row(f, kind)
            added += 1
        self.table.setUpdatesEnabled(True)
        if added:
            self.log(f"Added {added} file(s)")
            self.banner.setVisible(False)
        if skipped:
            self.log(f"Skipped {skipped} unsupported file(s)")
            self.statusBar().showMessage(f"Skipped {skipped} file(s) that can't be converted", 5000)
        self._refresh()

    def _add_row(self, path: Path, kind: str) -> None:
        row = Row(path, kind)
        r = self.table.rowCount()
        self.table.insertRow(r)

        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(8, 0, 4, 0)
        badge = self._badge(kind)
        badge.setFixedHeight(22)
        hl.addWidget(badge, alignment=Qt.AlignVCenter)
        self.table.setCellWidget(r, COL_TYPE, holder)

        name = QTableWidgetItem(path.name)
        name.setToolTip(str(path))
        self.table.setItem(r, COL_FILE, name)

        combo = QComboBox()
        outs = engines.outputs_for(kind)
        combo.addItems([o.upper() for o in outs])
        want = self.defaults[engines.CATEGORY_OF_KIND[kind]].currentText().lower()
        combo.setCurrentText((want if want in outs else outs[0]).upper())
        cw = QWidget()
        cl = QHBoxLayout(cw)
        cl.setContentsMargins(4, 6, 8, 6)
        cl.addWidget(combo)
        self.table.setCellWidget(r, COL_TARGET, cw)
        row.combo = combo

        row.status = QTableWidgetItem()
        self.table.setItem(r, COL_STATUS, row.status)
        row.size_item = QTableWidgetItem(human(row.size))
        self.table.setItem(r, COL_SIZE, row.size_item)

        bar = QProgressBar(maximum=100, value=0, textVisible=False)
        bw = QWidget()
        bl = QHBoxLayout(bw)
        bl.setContentsMargins(6, 0, 10, 0)
        bl.addWidget(bar)
        self.table.setCellWidget(r, COL_PROGRESS, bw)
        row.bar = bar

        x = QToolButton(objectName="rowx", text="✕")
        x.setToolTip("Remove from list")
        x.clicked.connect(lambda _=False, rw=row: self._remove_rows([rw]))
        self.table.setCellWidget(r, COL_X, x)
        self.rows.append(row)

        if kind in engines.NEEDS_LIBREOFFICE and not self.has_lo:
            self._set_state(row, "ready", "Needs LibreOffice (not installed)", warn=True)
        elif kind in ("audio", "video") and not self.has_ff:
            self._set_state(row, "ready", "FFmpeg missing", warn=True)
        else:
            self._set_state(row, "ready", "Ready")

    def _apply_default(self, cat: str, target: str) -> None:
        for row in self.rows:
            if engines.CATEGORY_OF_KIND[row.kind] == cat and row.state != "running" and row.combo:
                if row.combo.findText(target.upper()) >= 0:
                    row.combo.setCurrentText(target.upper())

    def _remove_rows(self, rows: list[Row]) -> None:
        if self.running:
            return
        for row in rows:
            if row in self.rows:
                r = self.rows.index(row)
                self.table.removeRow(r)
                del self.rows[r]
        self._refresh()

    def remove_selected(self):
        sel = sorted({i.row() for i in self.table.selectedIndexes()})
        self._remove_rows([self.rows[i] for i in sel])

    def clear_all(self):
        if self.running or not self.rows:
            return
        self.table.setRowCount(0)
        self.rows.clear()
        self.banner.setVisible(False)
        self._refresh()

    def _context_menu(self, pos) -> None:
        r = self.table.rowAt(pos.y())
        if r < 0:
            return
        row = self.rows[r]
        m = QMenu(self)
        if row.outputs:
            m.addAction("Open converted file", lambda: open_file(row.outputs[0]))
            m.addAction("Show converted file in folder", lambda: reveal(row.outputs[0]))
            m.addSeparator()
        m.addAction("Open original", lambda: open_file(row.path))
        m.addAction("Show original in folder", lambda: reveal(row.path))
        if not self.running:
            m.addSeparator()
            if row.state in ("done", "failed", "cancelled"):
                m.addAction("Mark to convert again", lambda: (self._reset(row), self._refresh()))
            m.addAction("Remove from list", lambda: self._remove_rows([row]))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _reset(self, row: Row) -> None:
        row.outputs, row.frac = [], 0.0
        row.size_item.setText(human(row.size))
        self._set_bar(row, 0, "")
        self._set_state(row, "ready", "Ready")

    # ------------------------------------------------------------------ painting helpers
    def log(self, msg: str) -> None:
        self.log_box.appendPlainText(f"{time.strftime('%H:%M:%S')}  {msg}")

    def _set_state(self, row: Row, state: str, msg: str, warn: bool = False) -> None:
        row.state, row.msg, row.warn = state, msg, warn
        self._paint(row)

    def _paint(self, row: Row) -> None:
        c = THEMES[self.theme]
        color = {"ready": c["muted"], "running": c["accent"], "done": c["success"],
                 "failed": c["danger"], "cancelled": c["warn"]}[row.state]
        if row.warn:
            color = c["warn"]
        icon = {"done": "✓  ", "failed": "✕  ", "cancelled": "■  ", "running": "●  "}.get(row.state, "")
        if row.status:
            row.status.setText(icon + row.msg)
            row.status.setForeground(QColor(color))
            if row.state != "done":
                row.status.setToolTip(row.msg)
        if row.size_item and row.outputs:
            new = sum(path_size(Path(o)) for o in row.outputs)
            pct = (new - row.size) / row.size * 100 if row.size else 0
            row.size_item.setText(f"{human(row.size)}  →  {human(new)}" + (f"  (−{-pct:.0f}%)" if pct <= -1 else ""))
            row.size_item.setForeground(QColor(c["success"] if new <= row.size else c["text"]))

    def _set_bar(self, row: Row, value: int, state: str) -> None:
        row.bar.setValue(value)
        if row.bar.property("state") != state:
            row.bar.setProperty("state", state)
            repolish(row.bar)

    def _pending(self) -> list[Row]:
        return [r for r in self.rows if r.state in ("ready", "failed", "cancelled")]

    def _refresh(self) -> None:
        self.stack.setCurrentIndex(1 if self.rows else 0)
        counts: dict[str, int] = {}
        for r in self.rows:
            counts[KIND_LABEL[r.kind]] = counts.get(KIND_LABEL[r.kind], 0) + 1
        total = sum(r.size for r in self.rows)
        parts = [f"{n} {k.lower()}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1])]
        self.summary.setText(f"{len(self.rows)} files · {human(total)}   ({', '.join(parts)})" if self.rows else "")
        n = len(self._pending())
        if not self.running:
            if not self.rows:
                self.btn_go.setText("Convert")
            elif n:
                self.btn_go.setText(f"Convert {n} file{'s' if n != 1 else ''}  ➜")
            else:
                self.btn_go.setText("Convert again  ↻")
        for b in (self.btn_remove, self.btn_clear, self.btn_merge, self.btn_open):
            b.setEnabled(bool(self.rows) and not self.running)

    def _quality_key(self) -> str:
        return engines.QUALITIES[max(0, self.quality_group.checkedId())]

    def _out_dir_for(self, src: Path) -> Path:
        return Path(self.out_edit.text()) if self.rb_custom.isChecked() else src.parent

    def _check_out_dir(self) -> bool:
        if self.rb_custom.isChecked():
            txt = self.out_edit.text().strip()
            if not txt:
                QMessageBox.warning(self, APP_NAME, "Please choose an output folder "
                                    "(or pick “Next to each original”).")
                return False
            if not Path(txt).is_absolute():
                QMessageBox.warning(self, APP_NAME, f"“{txt}” isn't a full folder path.\n"
                                    "Click Browse… to pick the folder (for example your Downloads folder).")
                return False
            try:
                Path(txt).mkdir(parents=True, exist_ok=True)
            except OSError as e:
                QMessageBox.warning(self, APP_NAME, f"Can't use that folder:\n{e}")
                return False
        return True

    def _set_running(self, on: bool) -> None:
        self.running = on
        for w in (self.btn_add, self.btn_add_dir, self.btn_go, self.btn_theme, self.workers,
                  self.rb_same, self.rb_custom, self.out_edit, self.btn_browse,
                  *self.quality_group.buttons(), *self.defaults.values()):
            w.setEnabled(not on)
        for row in self.rows:
            if row.combo:
                row.combo.setEnabled(not on)
        for c in range(self.table.rowCount()):
            w = self.table.cellWidget(c, COL_X)
            if w:
                w.setEnabled(not on)
        self.btn_cancel.setVisible(on)
        self.btn_cancel.setEnabled(on)
        self.prog_box.setVisible(on)
        self.btn_go.setText("Converting…" if on else self.btn_go.text())
        self._refresh()

    # ------------------------------------------------------------------ batch convert
    def start(self) -> None:
        if self.running:
            return
        if not self.rows:
            self.pick_files()
            return
        if not self._check_out_dir():
            return
        todo = self._pending()
        if not todo:
            for r in self.rows:
                self._reset(r)
            todo = list(self.rows)
        self._save_settings()
        self.banner.setVisible(False)
        self.cancel_event = threading.Event()
        workers = int(self.workers.currentText())
        self.pool.setMaxThreadCount(workers)
        self.jobs.clear()
        self.live_jobs.clear()
        self.total = self.remaining = len(todo)
        self.started_at = time.monotonic()
        q = self._quality_key()

        doc_entries: list[tuple[int, engines.DocItem]] = []
        singles: list[ConvertJob] = []
        for job_id, row in enumerate(todo):
            target = row.combo.currentText().lower()
            row.outputs, row.frac = [], 0.0
            row.size_item.setText(human(row.size))
            self._set_bar(row, 0, "")
            self._set_state(row, "running", f"Waiting… → {target.upper()}")
            self.jobs[job_id] = row
            out_dir = self._out_dir_for(row.path)
            if self.has_lo and engines.is_libreoffice_job(row.kind, target):
                doc_entries.append((job_id, engines.DocItem(row.path, row.kind, target, out_dir)))
            else:
                singles.append(ConvertJob(job_id, row.path, target, out_dir, q, self.cancel_event))

        jobs: list = []
        if doc_entries:  # documents go through LibreOffice in batches (one launch for many files)
            k = 1 if len(doc_entries) < 6 else min(engines.LO_INSTANCES, workers)
            for part in range(k):
                jobs.append(DocBatchJob(doc_entries[part::k], self.cancel_event))
        jobs += singles
        self._set_running(True)
        self.log(f"Converting {self.total} file(s), {workers} at a time"
                 + (f" ({len(doc_entries)} documents batched through LibreOffice)" if doc_entries else ""))
        for job in jobs:
            job.setAutoDelete(False)
            job.signals.progress.connect(self._on_progress)
            job.signals.finished.connect(self._on_finished)
            self.live_jobs.append(job)
            self.pool.start(job)
        self.ticker.start()
        self._tick()

    def _on_progress(self, job_id: int, frac: float) -> None:
        if job_id == -1:   # merge job
            self.overall.setValue(int(frac * 1000))
            return
        row = self.jobs.get(job_id)
        if row and row.state == "running":
            row.frac = frac
            self._set_bar(row, int(frac * 100), "")
            if row.msg.startswith("Waiting"):
                self._set_state(row, "running", f"Converting → {row.combo.currentText()}")

    def _on_finished(self, job_id: int, state: str, msg: str, outs: list) -> None:
        row = self.jobs.get(job_id)
        if row is None or row.state != "running":
            return
        row.outputs, row.frac = outs, 1.0
        if state == "done":
            self._set_bar(row, 100, "done")
            names = ", ".join(Path(o).name for o in outs)
            self._set_state(row, "done", names)
            row.status.setToolTip("Double-click to show in folder\n" + "\n".join(outs))
            self.log(f"✓ {row.path.name} → {names}")
        else:
            self._set_bar(row, 100 if state == "failed" else 0, "failed" if state == "failed" else "")
            self._set_state(row, state, msg)
            if state == "failed":
                self.log(f"✕ {row.path.name}: {msg}")
        self.remaining -= 1
        self._tick()
        if self.remaining <= 0:
            self._finish_run()

    def _tick(self) -> None:
        if not self.running or self.merging:
            return
        rows = list(self.jobs.values())
        frac = sum(r.frac for r in rows) / max(len(rows), 1)
        self.overall.setValue(int(frac * 1000))
        done = self.total - self.remaining
        elapsed = time.monotonic() - self.started_at
        eta = ""
        if frac > 0.03 and elapsed > 2:
            eta = f" · about {duration(elapsed / frac * (1 - frac))} left"
        self.overall_label.setText(f"{done} of {self.total} done · {frac * 100:.0f}%{eta}")

    def _finish_run(self) -> None:
        self.ticker.stop()
        self._set_running(False)
        self.live_jobs.clear()
        rows = list(self.jobs.values())
        ok = [r for r in rows if r.state == "done"]
        bad = sum(r.state == "failed" for r in rows)
        cancelled = sum(r.state == "cancelled" for r in rows)
        took = duration(time.monotonic() - self.started_at)
        before = sum(r.size for r in ok)
        after = sum(path_size(Path(o)) for r in ok for o in r.outputs)
        text = f"✓  {len(ok)} file{'s' if len(ok) != 1 else ''} converted in {took}"
        if ok and after < before * 0.9:
            text += f"  ·  {human(before - after)} smaller in total"
        if bad:
            text += f"  ·  {bad} failed (hover the red status to see why)"
        if cancelled:
            text += f"  ·  {cancelled} cancelled"
        self.banner_text.setText(text if ok else text.replace("✓", "✕", 1))
        self.banner.setProperty("kind", "bad" if bad or not ok else "ok")
        repolish(self.banner)
        self.banner_open.setVisible(bool(ok))
        self.banner.setVisible(True)
        self.log(text.replace("✓  ", "Finished: "))
        self._refresh()
        QApplication.alert(self)  # flash the taskbar if the window is in the background

    def cancel(self) -> None:
        self.cancel_event.set()
        self.btn_cancel.setEnabled(False)
        self.overall_label.setText("Cancelling…")
        self.log("Cancelling…")

    # ------------------------------------------------------------------ extra tools
    def merge_pdf(self) -> None:
        if self.running:
            return
        sel = sorted({i.row() for i in self.table.selectedIndexes()})
        pool_rows = [self.rows[i] for i in sel] if len(sel) > 1 else self.rows
        mergeable = {"image", "pdf"} | (engines.NEEDS_LIBREOFFICE if self.has_lo else set())
        files = [r.path for r in pool_rows if r.kind in mergeable]
        if len(files) < 2:
            QMessageBox.information(self, APP_NAME, "Add at least 2 images, PDFs or documents to merge.\n"
                                    "Tip: select rows first to merge only those (in list order).")
            return
        start = self._out_dir_for(files[0]) / "Merged.pdf"
        dest, _ = QFileDialog.getSaveFileName(self, "Save merged PDF", str(start), "PDF (*.pdf)")
        if not dest:
            return
        self.cancel_event = threading.Event()
        self.banner.setVisible(False)
        self.merging = True
        self._set_running(True)
        self.overall.setValue(0)
        self.overall_label.setText(f"Merging {len(files)} files…")
        self.log(f"Merging {len(files)} file(s) into {Path(dest).name}…")
        job = MergeJob(files, Path(dest), self.cancel_event)
        job.setAutoDelete(False)
        job.signals.progress.connect(self._on_progress)
        job.signals.finished.connect(self._on_merge_done)
        self.live_jobs = [job]
        self.pool.start(job)

    def _on_merge_done(self, _id: int, state: str, msg: str, outs: list) -> None:
        self.merging = False
        self._set_running(False)
        self.live_jobs.clear()
        if state == "done":
            self.log(f"✓ Merged → {outs[0]}")
            self.banner_text.setText(f"✓  Merged into {Path(outs[0]).name}")
            self.banner.setProperty("kind", "ok")
            self.last_merge = outs[0]
            self.banner_open.setVisible(True)
            reveal(outs[0])
        else:
            self.log(f"Merge {state}: {msg}")
            self.banner_text.setText(f"✕  Merge {state}: {msg}")
            self.banner.setProperty("kind", "bad")
            self.banner_open.setVisible(False)
        repolish(self.banner)
        self.banner.setVisible(True)

    def open_output(self) -> None:
        if self.rb_custom.isChecked() and self.out_edit.text():
            target: Path | None = Path(self.out_edit.text())
        else:
            done = [r for r in self.rows if r.outputs]
            target = Path(done[-1].outputs[0]) if done else (self.rows[0].path.parent if self.rows else None)
        if target and target.exists():
            reveal(target)

    def _row_double_clicked(self, r: int, _c: int) -> None:
        row = self.rows[r]
        reveal(row.outputs[0] if row.outputs else row.path)

    def closeEvent(self, e):
        if self.running:
            if QMessageBox.question(self, APP_NAME, "Conversion is running. Stop and quit?") != QMessageBox.Yes:
                e.ignore()
                return
            self.cancel_event.set()
            self.pool.waitForDone(5000)
        self._save_settings()
        e.accept()


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    w = MainWindow()
    if len(sys.argv) > 1:  # files dropped onto the .exe / "Open with"
        w.add_paths([Path(a) for a in sys.argv[1:]])
    w.show()
    sys.exit(app.exec())
