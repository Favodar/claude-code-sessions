#!/usr/bin/env python3
"""Claude Code Session Manager — browse and resume sessions."""

import glob
import json
import os
import subprocess
import sys
from collections import OrderedDict
from datetime import datetime

from PyQt6.QtCore import Qt, QSortFilterProxyModel
from PyQt6.QtGui import QColor, QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStatusBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

CLAUDE_DIR = os.path.expanduser("~/.claude")
HISTORY_PATH = os.path.join(CLAUDE_DIR, "history.jsonl")
SESSIONS_DIR = os.path.join(CLAUDE_DIR, "sessions")
PROJECTS_DIR = os.path.join(CLAUDE_DIR, "projects")
TERMINAL = "cosmic-term"

COLUMNS = ["Name", "Date", "Last Active", "Msgs", "Project", "First Message", "Session ID", "Status"]
COL_NAME, COL_DATE, COL_LAST, COL_MSGS, COL_PROJECT, COL_FIRST_MSG, COL_SID, COL_STATUS = range(8)
SEARCHABLE_COLS = [COL_NAME, COL_PROJECT, COL_FIRST_MSG, COL_SID]


def load_sessions():
    # 1) Scan project jsonl files for ai-title, custom-title, agent-name
    titles = {}
    custom_titles = {}
    agent_names = {}
    sid_to_project = {}

    for f in glob.glob(os.path.join(PROJECTS_DIR, "*", "*.jsonl")):
        sid = os.path.basename(f).replace(".jsonl", "")
        dirname = os.path.basename(os.path.dirname(f))
        project_path = "/" + dirname.lstrip("-").replace("--", "/.").replace("-", "/")
        if project_path.startswith("/home/"):
            sid_to_project[sid] = project_path

        with open(f) as fh:
            for line in fh:
                try:
                    d = json.loads(line)
                except (json.JSONDecodeError, ValueError):
                    continue
                t = d.get("type", "")
                entry_sid = d.get("sessionId", sid)
                if t == "ai-title":
                    titles[entry_sid] = d.get("aiTitle", "")
                elif t == "custom-title":
                    custom_titles[entry_sid] = d.get("customTitle", "")
                elif t == "agent-name":
                    agent_names[entry_sid] = d.get("agentName", "")

    # 2) Parse history.jsonl for message counts and timestamps
    sessions = OrderedDict()
    if os.path.isfile(HISTORY_PATH):
        with open(HISTORY_PATH) as f:
            for line in f:
                try:
                    entry = json.loads(line.strip())
                except (json.JSONDecodeError, ValueError):
                    continue
                sid = entry.get("sessionId", "")
                ts = entry.get("timestamp", 0)
                project = entry.get("project", "")
                display = entry.get("display", "")
                if sid not in sessions:
                    sessions[sid] = {
                        "sessionId": sid,
                        "project": project,
                        "firstMessage": display,
                        "firstTimestamp": ts,
                        "lastTimestamp": ts,
                        "messageCount": 1,
                    }
                else:
                    sessions[sid]["lastTimestamp"] = ts
                    sessions[sid]["messageCount"] += 1

    # 3) Add sessions only present in project dirs
    for f in glob.glob(os.path.join(PROJECTS_DIR, "*", "*.jsonl")):
        sid = os.path.basename(f).replace(".jsonl", "")
        if sid not in sessions:
            sessions[sid] = {
                "sessionId": sid,
                "project": sid_to_project.get(sid, ""),
                "firstMessage": "",
                "firstTimestamp": None,
                "lastTimestamp": None,
                "messageCount": 0,
            }

    # 4) Active sessions
    active = {}
    if os.path.isdir(SESSIONS_DIR):
        for fname in os.listdir(SESSIONS_DIR):
            try:
                with open(os.path.join(SESSIONS_DIR, fname)) as fh:
                    data = json.load(fh)
                    active[data.get("sessionId", "")] = data
            except Exception:
                continue

    # 5) Merge everything
    result = []
    for sid, info in sessions.items():
        info["aiTitle"] = titles.get(sid, "")
        info["customTitle"] = custom_titles.get(sid, "")
        info["agentName"] = agent_names.get(sid, "")
        info["active"] = sid in active
        info["activeInfo"] = active.get(sid)
        if not info["project"] and sid in sid_to_project:
            info["project"] = sid_to_project[sid]
        result.append(info)
    return result


def display_name(s):
    return s.get("customTitle") or s.get("agentName") or s.get("aiTitle") or ""


def ts_to_str(ts):
    if not ts:
        return ""
    return datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d %H:%M")


def shorten_project(path):
    home = os.path.expanduser("~")
    if path and path.startswith(home):
        return "~" + path[len(home):]
    return path or ""


class SessionFilterProxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.project_filter = ""

    def set_project_filter(self, project):
        self.project_filter = project
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        model = self.sourceModel()
        text = self.filterRegularExpression().pattern().lower()
        if text:
            match = False
            for col in SEARCHABLE_COLS:
                item = model.item(row, col)
                if item and text in item.text().lower():
                    match = True
                    break
            if not match:
                return False
        if self.project_filter:
            item = model.item(row, COL_PROJECT)
            if item and item.text() != self.project_filter:
                return False
        return True


class SessionManager(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Claude Code Session Manager")
        self.resize(1400, 750)
        self.sessions = []

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(12, 12, 12, 12)

        # Top bar
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name, project, message, or ID...")
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search, stretch=3)

        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(250)
        top.addWidget(QLabel("Project:"))
        top.addWidget(self.project_combo, stretch=2)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.reload)
        top.addWidget(refresh_btn)

        layout.addLayout(top)

        # Table
        self.model = QStandardItemModel()
        self.model.setHorizontalHeaderLabels(COLUMNS)

        self.proxy = SessionFilterProxy()
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.doubleClicked.connect(self.on_double_click)
        layout.addWidget(self.table)

        # Flags row
        flags_row = QHBoxLayout()
        flags_row.addWidget(QLabel("Flags:"))

        self.chk_skip_perms = QCheckBox("--dangerously-skip-permissions")
        self.chk_skip_perms.setToolTip("Bypass all permission checks")
        flags_row.addWidget(self.chk_skip_perms)

        self.chk_verbose = QCheckBox("--verbose")
        self.chk_verbose.setToolTip("Override verbose mode setting from config")
        flags_row.addWidget(self.chk_verbose)

        self.chk_bare = QCheckBox("--bare")
        self.chk_bare.setToolTip("Minimal mode: skip hooks, LSP, plugins, auto-memory")
        flags_row.addWidget(self.chk_bare)

        flags_row.addStretch()
        layout.addLayout(flags_row)

        # Bottom bar
        bottom = QHBoxLayout()
        self.resume_btn = QPushButton("Resume Selected Session")
        self.resume_btn.setMinimumHeight(36)
        font = self.resume_btn.font()
        font.setPointSize(11)
        font.setBold(True)
        self.resume_btn.setFont(font)
        self.resume_btn.clicked.connect(self.resume_selected)
        bottom.addWidget(self.resume_btn)

        self.fork_btn = QPushButton("Fork (New ID)")
        self.fork_btn.setMinimumHeight(36)
        self.fork_btn.setToolTip("Resume with a new session ID (--fork-session)")
        self.fork_btn.clicked.connect(lambda: self.resume_selected(fork=True))
        bottom.addWidget(self.fork_btn)

        bottom.addStretch()
        layout.addLayout(bottom)

        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)

        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.project_combo.currentTextChanged.connect(self.on_project_filter)

        self.apply_style()
        self.reload()

    def apply_style(self):
        self.setStyleSheet("""
            QMainWindow { background: #1a1a2e; }
            QTableView {
                background: #16213e;
                alternate-background-color: #1a1a2e;
                color: #e0e0e0;
                gridline-color: #2a2a4a;
                selection-background-color: #0f3460;
                selection-color: #ffffff;
                border: 1px solid #2a2a4a;
                font-size: 13px;
            }
            QHeaderView::section {
                background: #0f3460;
                color: #e0e0e0;
                padding: 6px;
                border: 1px solid #2a2a4a;
                font-weight: bold;
                font-size: 13px;
            }
            QLineEdit {
                background: #16213e;
                color: #e0e0e0;
                border: 1px solid #2a2a4a;
                border-radius: 4px;
                padding: 6px;
                font-size: 13px;
            }
            QComboBox {
                background: #16213e;
                color: #e0e0e0;
                border: 1px solid #2a2a4a;
                border-radius: 4px;
                padding: 6px;
                font-size: 13px;
            }
            QComboBox QAbstractItemView {
                background: #16213e;
                color: #e0e0e0;
                selection-background-color: #0f3460;
            }
            QPushButton {
                background: #0f3460;
                color: #e0e0e0;
                border: 1px solid #2a2a4a;
                border-radius: 4px;
                padding: 8px 16px;
                font-size: 13px;
            }
            QPushButton:hover { background: #1a5276; }
            QPushButton:pressed { background: #0a2a4a; }
            QCheckBox { color: #e0a040; font-size: 13px; spacing: 6px; }
            QCheckBox::indicator { width: 16px; height: 16px; }
            QLabel { color: #a0a0c0; font-size: 13px; }
            QStatusBar { color: #a0a0c0; font-size: 12px; }
        """)

    def reload(self):
        self.sessions = load_sessions()
        self.model.removeRows(0, self.model.rowCount())

        projects = set()
        for s in self.sessions:
            proj = shorten_project(s["project"])
            projects.add(proj)
            is_active = s["active"]
            status = "ACTIVE" if is_active else ""
            if is_active and s.get("activeInfo", {}).get("name"):
                status += f" ({s['activeInfo']['name']})"

            name = display_name(s)

            row = [
                self._item(name, name.lower()),
                self._item(ts_to_str(s["firstTimestamp"]), s["firstTimestamp"] or 0),
                self._item(ts_to_str(s["lastTimestamp"]), s["lastTimestamp"] or 0),
                self._item(str(s["messageCount"]), s["messageCount"]),
                self._item(proj, proj.lower()),
                self._item((s["firstMessage"] or "")[:200], (s["firstMessage"] or "").lower()),
                self._item(s["sessionId"], s["sessionId"]),
                self._item(status, status),
            ]

            if is_active:
                for item in row:
                    item.setForeground(QColor("#4fc3f7"))

            self.model.appendRow(row)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_DATE, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_LAST, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_MSGS, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_PROJECT, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_FIRST_MSG, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_SID, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(COL_NAME, 320)
        self.table.setColumnWidth(COL_PROJECT, 250)
        self.table.setColumnWidth(COL_SID, 120)

        self.table.sortByColumn(COL_LAST, Qt.SortOrder.DescendingOrder)

        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        self.project_combo.addItem("All")
        for p in sorted(projects):
            if p:
                self.project_combo.addItem(p)
        self.project_combo.blockSignals(False)

        titled = sum(1 for s in self.sessions if display_name(s))
        self.statusbar.showMessage(f"{len(self.sessions)} sessions ({titled} named)")

    def _item(self, text, sort_value=None):
        item = QStandardItem(text)
        item.setEditable(False)
        if sort_value is not None:
            item.setData(sort_value, Qt.ItemDataRole.UserRole)
        return item

    def on_project_filter(self, text):
        self.proxy.set_project_filter("" if text == "All" else text)

    def get_selected_session_id(self):
        indexes = self.table.selectionModel().selectedRows(COL_SID)
        if not indexes:
            self.statusbar.showMessage("No session selected")
            return None
        return indexes[0].data()

    def on_double_click(self, index):
        self.resume_selected()

    def resume_selected(self, fork=False):
        sid = self.get_selected_session_id()
        if not sid:
            return

        proj_idx = self.table.selectionModel().selectedRows(COL_PROJECT)
        project = proj_idx[0].data() if proj_idx else ""
        if project.startswith("~"):
            project = os.path.expanduser(project)

        cmd = f"claude -r {sid}"
        if fork:
            cmd += " --fork-session"
        if self.chk_skip_perms.isChecked():
            cmd += " --dangerously-skip-permissions"
        if self.chk_verbose.isChecked():
            cmd += " --verbose"
        if self.chk_bare.isChecked():
            cmd += " --bare"

        full_cmd = f"cd {project} && {cmd}" if project and os.path.isdir(project) else cmd

        try:
            subprocess.Popen(
                [TERMINAL, "--", "bash", "-c", f'{full_cmd}; exec bash'],
                start_new_session=True,
            )
            self.statusbar.showMessage(f"Launched: {cmd}")
        except FileNotFoundError:
            subprocess.Popen(
                ["x-terminal-emulator", "-e", "bash", "-c", f'{full_cmd}; exec bash'],
                start_new_session=True,
            )
            self.statusbar.showMessage(f"Launched (fallback terminal): {cmd}")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Claude Code Session Manager")
    window = SessionManager()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
