#!/usr/bin/env python3
"""Claude Code Session Manager — browse and resume sessions."""

import colorsys
import glob
import hashlib
import json
import math
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import uuid
from collections import OrderedDict
from datetime import datetime

def _has_vte():
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Vte", "2.91")
        from gi.repository import Gtk, Vte
        return True
    except (ImportError, ValueError):
        return False

HAS_VTE = _has_vte()

from PyQt6.QtCore import Qt, QSortFilterProxyModel, QTimer, QProcess, QPoint, QEvent
from PyQt6.QtGui import (
    QColor, QFont, QPainter, QPalette, QPen,
    QStandardItem, QStandardItemModel,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

CLAUDE_DIR = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
HISTORY_PATH = os.path.join(CLAUDE_DIR, "history.jsonl")
SESSIONS_DIR = os.path.join(CLAUDE_DIR, "sessions")
PROJECTS_DIR = os.path.join(CLAUDE_DIR, "projects")
# Saved "chrome" setting -> checkbox state; anything else (older true/false saves) is the default: no flag.
CHROME_STATES = {"on": Qt.CheckState.Checked, "off": Qt.CheckState.Unchecked, "default": Qt.CheckState.PartiallyChecked}
TRANSCRIPT_CACHE = os.path.expanduser("~/.cache/claude-code-sessions/transcripts.json")

TERMINAL_CANDIDATES = [
    "cosmic-term", "kitty", "alacritty", "wezterm",
    "gnome-terminal", "konsole", "xfce4-terminal",
    "tilix", "terminator", "mate-terminal",
    "x-terminal-emulator",
]


def detect_terminal():
    for term in TERMINAL_CANDIDATES:
        if shutil.which(term):
            return term
    return "xterm"


TERMINAL = detect_terminal()
def _find_claude():
    found = shutil.which("claude")
    if found:
        return found
    for p in [
        os.path.expanduser("~/.npm-global/bin/claude"),
        os.path.expanduser("~/.local/bin/claude"),
        "/usr/local/bin/claude",
        "/usr/bin/claude",
    ]:
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return "claude"

CLAUDE_BIN = _find_claude()

TERMINAL_EXEC_FLAG = {
    "cosmic-term": "--",
    "kitty": "--",
    "alacritty": "-e",
    "wezterm": "start --",
    "gnome-terminal": "--",
    "konsole": "-e",
    "xfce4-terminal": "-e",
    "tilix": "-e",
    "terminator": "-e",
    "mate-terminal": "-e",
    "x-terminal-emulator": "-e",
    "xterm": "-e",
}

COLUMNS = ["Name", "Date", "Last Active", "Msgs", "Project", "First Message", "Session ID", "Status"]
COL_NAME, COL_DATE, COL_LAST, COL_MSGS, COL_PROJECT, COL_FIRST_MSG, COL_SID, COL_STATUS = range(8)
SEARCHABLE_COLS = [COL_NAME, COL_PROJECT, COL_FIRST_MSG, COL_SID]

THEMES = {
    "github": {
        "BG_DARK": "#0d1117",
        "BG_CARD": "#161b22",
        "BG_CARD_ALT": "#1c2333",
        "BG_INPUT": "#0d1117",
        "BORDER": "#30363d",
        "BORDER_FOCUS": "#58a6ff",
        "TEXT": "#e6edf3",
        "TEXT_DIM": "#8b949e",
        "TEXT_MUTED": "#484f58",
        "ACCENT": "#58a6ff",
        "ACCENT_HOVER": "#79c0ff",
        "ACCENT_ACTIVE": "#3fb950",
        "HEADER_BG": "#21262d",
        "SELECTION": "#1f3a5f",
        "FONT": "Inter",
        "MONO": "monospace",
        "GLOW": False,
        "MATRIX": False,
    },
    "cyberpunk": {
        "BG_DARK": "#0a0a0f",
        "BG_CARD": "#12101c",
        "BG_CARD_ALT": "#1a1528",
        "BG_INPUT": "#0a0a0f",
        "BORDER": "#2a1f4e",
        "BORDER_FOCUS": "#ff2a6d",
        "TEXT": "#e0d4ff",
        "TEXT_DIM": "#8a7cb8",
        "TEXT_MUTED": "#4a3f6b",
        "ACCENT": "#ff2a6d",
        "ACCENT_HOVER": "#ff5a8a",
        "ACCENT_ACTIVE": "#05d9e8",
        "HEADER_BG": "#1a1230",
        "SELECTION": "#3d1a4e",
        "FONT": "Inter",
        "MONO": "monospace",
        "GLOW": True,
        "GLOW_PRIMARY": "#ff2a6d",
        "GLOW_SECONDARY": "#05d9e8",
        "MATRIX": False,
    },
    "matrix": {
        "BG_DARK": "#000000",
        "BG_CARD": "#0a0f0a",
        "BG_CARD_ALT": "#0d140d",
        "BG_INPUT": "#000000",
        "BORDER": "#0a3a0a",
        "BORDER_FOCUS": "#00ff41",
        "TEXT": "#00ff41",
        "TEXT_DIM": "#00aa2a",
        "TEXT_MUTED": "#005a15",
        "ACCENT": "#00ff41",
        "ACCENT_HOVER": "#33ff66",
        "ACCENT_ACTIVE": "#00ffcc",
        "HEADER_BG": "#0a140a",
        "SELECTION": "#003a10",
        "FONT": "monospace",
        "MONO": "monospace",
        "GLOW": True,
        "GLOW_PRIMARY": "#00ff41",
        "GLOW_SECONDARY": "#00ff41",
        "MATRIX": True,
    },
    "solarized": {
        "BG_DARK": "#002b36",
        "BG_CARD": "#073642",
        "BG_CARD_ALT": "#003847",
        "BG_INPUT": "#002b36",
        "BORDER": "#2a5460",
        "BORDER_FOCUS": "#268bd2",
        "TEXT": "#93a1a1",
        "TEXT_DIM": "#657b83",
        "TEXT_MUTED": "#586e75",
        "ACCENT": "#268bd2",
        "ACCENT_HOVER": "#4aa3e0",
        "ACCENT_ACTIVE": "#2aa198",
        "HEADER_BG": "#06313c",
        "SELECTION": "#0d4a5e",
        "FONT": "Inter",
        "MONO": "monospace",
        "GLOW": False,
        "MATRIX": False,
    },
    "monokai": {
        "BG_DARK": "#1e1f1c",
        "BG_CARD": "#272822",
        "BG_CARD_ALT": "#2d2e27",
        "BG_INPUT": "#1e1f1c",
        "BORDER": "#3e3f38",
        "BORDER_FOCUS": "#f92672",
        "TEXT": "#f8f8f2",
        "TEXT_DIM": "#a6a69a",
        "TEXT_MUTED": "#75715e",
        "ACCENT": "#a6e22e",
        "ACCENT_HOVER": "#b8f040",
        "ACCENT_ACTIVE": "#66d9ef",
        "HEADER_BG": "#2d2e27",
        "SELECTION": "#49483e",
        "FONT": "Inter",
        "MONO": "monospace",
        "GLOW": False,
        "MATRIX": False,
    },
}


# ── Matrix rain overlay ──

MATRIX_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789@#$%&*+=-~<>{}[]|/\\"


class MatrixColumn:
    def __init__(self, x, height, font_size):
        self.x = x
        self.font_size = font_size
        self.chars = [random.choice(MATRIX_CHARS) for _ in range(height // font_size + 2)]
        self.y = random.uniform(-height, 0)
        self.speed = random.uniform(1.5, 5.0)
        self.height = height
        self.length = random.randint(8, 25)

    def advance(self):
        self.y += self.speed
        if self.y - self.length * self.font_size > self.height:
            self.y = random.uniform(-self.height * 0.5, -self.font_size * 4)
            self.speed = random.uniform(1.5, 5.0)
            self.length = random.randint(8, 25)
        if random.random() < 0.03:
            idx = random.randint(0, len(self.chars) - 1)
            self.chars[idx] = random.choice(MATRIX_CHARS)


class MatrixOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.columns = []
        self.font_size = 14
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._active = False

    def start(self):
        if not self._active:
            self._active = True
            self._rebuild_columns()
            self.timer.start(50)
            self.show()

    def stop(self):
        self._active = False
        self.timer.stop()
        self.hide()

    def _rebuild_columns(self):
        w = self.width() or 800
        h = self.height() or 600
        spacing = self.font_size + 2
        self.columns = [
            MatrixColumn(x, h, self.font_size)
            for x in range(0, w, spacing)
        ]

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._active:
            self._rebuild_columns()

    def _tick(self):
        for col in self.columns:
            col.advance()
        self.update()

    def paintEvent(self, event):
        if not self._active:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("monospace", self.font_size)
        font.setBold(True)
        painter.setFont(font)

        for col in self.columns:
            for i in range(col.length):
                char_y = col.y - i * col.font_size
                if char_y < -col.font_size or char_y > self.height():
                    continue
                char_idx = int(char_y / col.font_size) % len(col.chars)

                if i == 0:
                    painter.setPen(QPen(QColor(180, 255, 180, 220)))
                else:
                    fade = max(0, 180 - i * (180 // col.length))
                    painter.setPen(QPen(QColor(0, 255, 65, fade)))

                painter.drawText(
                    QPoint(col.x, int(char_y)),
                    col.chars[char_idx],
                )
        painter.end()


# ── Glow pulse widget for header ──

class GlowBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedHeight(2)
        self._phase = 0.0
        self._color1 = QColor("#ff2a6d")
        self._color2 = QColor("#05d9e8")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self._active = False

    def set_colors(self, c1, c2):
        self._color1 = QColor(c1)
        self._color2 = QColor(c2)

    def start(self):
        if not self._active:
            self._active = True
            self.timer.start(30)
            self.show()

    def stop(self):
        self._active = False
        self.timer.stop()
        self.hide()

    def _tick(self):
        self._phase += 0.03
        if self._phase > 2 * math.pi:
            self._phase -= 2 * math.pi
        self.update()

    def paintEvent(self, event):
        if not self._active:
            return
        painter = QPainter(self)
        w = self.width()

        t = (math.sin(self._phase) + 1) / 2
        r = int(self._color1.red() + (self._color2.red() - self._color1.red()) * t)
        g = int(self._color1.green() + (self._color2.green() - self._color1.green()) * t)
        b = int(self._color1.blue() + (self._color2.blue() - self._color1.blue()) * t)
        color = QColor(r, g, b)

        pen = QPen(color, 2)
        painter.setPen(pen)
        painter.drawLine(0, 0, w, 0)

        glow_pen = QPen(QColor(r, g, b, 60), 6)
        painter.setPen(glow_pen)
        painter.drawLine(0, 0, w, 0)

        painter.end()


# ── Data loading ──

QUEUE_KEEP = 200


def _scan_transcript(path, entry):
    """Parse only what was appended since the last scan; transcripts are append-only and can be hundreds of MB."""
    st = os.stat(path)
    if not entry or entry["ino"] != st.st_ino or st.st_size < entry["offset"]:
        entry = {"ino": st.st_ino, "offset": 0, "titles": {}, "custom": {}, "agents": {},
                 "cwd": "", "first": None, "last": None, "msgs": 0, "queue": []}
    if st.st_size == entry["offset"]:
        return entry, False
    with open(path, "rb") as fh:
        fh.seek(entry["offset"])
        data = fh.read()
    end = data.rfind(b"\n") + 1
    entry["offset"] += end
    sid = os.path.basename(path)[:-len(".jsonl")]
    for line in data[:end].splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        t = d.get("type", "")
        entry_sid = d.get("sessionId", sid)
        if t == "ai-title":
            entry["titles"][entry_sid] = d.get("aiTitle", "")
        elif t == "custom-title":
            entry["custom"][entry_sid] = d.get("customTitle", "")
        elif t == "agent-name":
            entry["agents"][entry_sid] = d.get("agentName", "")
        elif t == "queue-operation":
            entry["queue"] = (entry["queue"] + [[_iso_ms(d.get("timestamp")), d.get("operation")]])[-QUEUE_KEEP:]
        elif t == "user" and not d.get("isSidechain"):
            if not entry["cwd"] and d.get("cwd"):
                entry["cwd"] = d["cwd"]
            ts = _iso_ms(d.get("timestamp"))
            if ts:
                entry["first"] = entry["first"] or ts
                entry["last"] = ts
            content = d.get("message", {}).get("content")
            if isinstance(content, str) or any(c.get("type") == "text" for c in content or [] if isinstance(c, dict)):
                entry["msgs"] += 1
    return entry, True


def load_transcripts():
    """path -> parsed summary of every readable transcript, cached in TRANSCRIPT_CACHE."""
    try:
        with open(TRANSCRIPT_CACHE) as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    out, changed = {}, False
    for f in glob.glob(os.path.join(PROJECTS_DIR, "*", "*.jsonl")):
        # Files of other users aren't readable; skip them instead of crashing.
        if not os.access(f, os.R_OK):
            continue
        try:
            out[f], scanned = _scan_transcript(f, cache.get(f))
        except OSError:
            continue
        changed |= scanned
    if changed or out.keys() != cache.keys():
        os.makedirs(os.path.dirname(TRANSCRIPT_CACHE), exist_ok=True)
        tmp = TRANSCRIPT_CACHE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(out, f)
        os.replace(tmp, TRANSCRIPT_CACHE)
    return out


def queued_messages(entry, since_ms):
    """Messages Claude Code queued for the session and hasn't handled yet, counting only the process started at since_ms."""
    n = 0
    for ts, op in entry["queue"]:
        if ts and ts >= since_ms:
            n = n + 1 if op == "enqueue" else max(n - 1, 0)
    return n


def load_sessions():
    titles = {}
    custom_titles = {}
    agent_names = {}
    sid_to_project = {}
    sid_to_path = {}
    # From the transcript itself, for sessions that history.jsonl doesn't know (e.g. driven by channels, not typing).
    transcript_info = {}

    for f in glob.glob(os.path.join(PROJECTS_DIR, "*", "*.jsonl")):
        dirname = os.path.basename(os.path.dirname(f))
        project_path = "/" + dirname.lstrip("-").replace("--", "/.").replace("-", "/")
        if project_path.startswith("/home/"):
            sid_to_project[os.path.basename(f).replace(".jsonl", "")] = project_path

    for f, entry in load_transcripts().items():
        sid = os.path.basename(f).replace(".jsonl", "")
        sid_to_path[sid] = f
        transcript_info[sid] = entry
        titles.update(entry["titles"])
        custom_titles.update(entry["custom"])
        agent_names.update(entry["agents"])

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

    for f in glob.glob(os.path.join(PROJECTS_DIR, "*", "*.jsonl")):
        sid = os.path.basename(f).replace(".jsonl", "")
        info = transcript_info.get(sid, {})
        if sid not in sessions:
            sessions[sid] = {
                "sessionId": sid,
                "project": info.get("cwd") or sid_to_project.get(sid, ""),
                "firstMessage": "",
                "firstTimestamp": info.get("first"),
                "lastTimestamp": info.get("last"),
                "messageCount": info.get("msgs", 0),
            }
        elif info.get("last") and info["last"] > (sessions[sid]["lastTimestamp"] or 0):
            sessions[sid]["lastTimestamp"] = info["last"]

    active = {}
    if os.path.isdir(SESSIONS_DIR):
        for fname in os.listdir(SESSIONS_DIR):
            try:
                with open(os.path.join(SESSIONS_DIR, fname)) as fh:
                    data = json.load(fh)
                    active[data.get("sessionId", "")] = data
            except Exception:
                continue

    project_sids = {os.path.basename(f).replace(".jsonl", "")
                     for f in glob.glob(os.path.join(PROJECTS_DIR, "*", "*.jsonl"))}

    for sid, fresh in fresh_sessions().items():
        if sid not in sessions:
            sessions[sid] = {"sessionId": sid, "project": fresh["cwd"], "firstMessage": "", "fresh": True,
                             "firstTimestamp": fresh["started"], "lastTimestamp": fresh["started"], "messageCount": 0}
            custom_titles.setdefault(sid, fresh["name"])
            active.setdefault(sid, {"name": fresh["name"], "pid": fresh["pid"]})
            project_sids.add(sid)

    result = []
    for sid, info in sessions.items():
        info["aiTitle"] = titles.get(sid, "")
        info["customTitle"] = custom_titles.get(sid, "")
        info["agentName"] = agent_names.get(sid, "")
        info["active"] = sid in active
        info["activeInfo"] = active.get(sid)
        info["resumable"] = sid in project_sids
        info["path"] = sid_to_path.get(sid)
        if not info["project"] and sid in sid_to_project:
            info["project"] = sid_to_project[sid]
        result.append(info)
    return result


def fresh_sessions():
    """Running `claude --session-id` processes. Claude Code writes nothing to disk before the first message,
    so a session started a moment ago is only visible here."""
    found = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = f.read().decode(errors="replace").split("\0")
            cwd = os.readlink(f"/proc/{pid}/cwd")
            started = int(os.stat(f"/proc/{pid}").st_ctime * 1000)
        except OSError:
            continue
        if os.path.basename(args[0]) != "claude" and "/claude/versions/" not in args[0]:
            continue
        if "--session-id" in args[:-1]:
            sid = args[args.index("--session-id") + 1]
            name = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-n", "--name")), "")
            found[sid] = {"cwd": cwd, "name": name, "started": started, "pid": int(pid)}
    return found


def _iso_ms(ts):
    try:
        return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000)
    except (AttributeError, ValueError):
        return None


def display_name(s):
    return s.get("customTitle") or s.get("agentName") or s.get("aiTitle") or ""


def ts_to_str(ts):
    if not ts:
        return ""
    return datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d %H:%M")


def relative_time(ts):
    if not ts:
        return ""
    now = datetime.now()
    dt = datetime.fromtimestamp(ts / 1000)
    delta = now - dt
    if delta.days > 30:
        return dt.strftime("%b %d")
    if delta.days > 0:
        return f"{delta.days}d ago"
    hours = delta.seconds // 3600
    if hours > 0:
        return f"{hours}h ago"
    minutes = delta.seconds // 60
    if minutes > 0:
        return f"{minutes}m ago"
    return "just now"


CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "claude-code-sessions")
CUSTOM_COLORS_PATH = os.path.join(CONFIG_DIR, "session_colors.json")
ARCHIVE_PATH = os.path.join(CONFIG_DIR, "archived.json")
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.json")


def _write_json(path, data, **kw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, **kw)


def load_settings():
    if os.path.isfile(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_settings(s):
    _write_json(SETTINGS_PATH, s, indent=2)


# Parent folder for sessions started with "New Session"; set "sessions_root" in settings.json to change it.
SESSIONS_ROOT = os.path.expanduser(load_settings().get("sessions_root", "~/claude-sessions"))


def load_custom_colors():
    if os.path.isfile(CUSTOM_COLORS_PATH):
        try:
            with open(CUSTOM_COLORS_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_custom_colors(colors):
    _write_json(CUSTOM_COLORS_PATH, colors, indent=2)


def repeated_sessions(sessions, preferred=frozenset()):
    """Session IDs hidden as repeats: all but one of each (name, project) group, the preferred one if the group has it,
    else the newest. Running ones always show."""
    groups = {}
    for s in sessions:
        name = display_name(s)
        if name:
            groups.setdefault((name, s["project"]), []).append(s)
    repeats = set()
    for group in groups.values():
        group.sort(key=lambda s: (s["sessionId"] in preferred, s["lastTimestamp"] or s["firstTimestamp"] or 0), reverse=True)
        repeats.update(s["sessionId"] for s in group[1:] if not s["active"])
    return repeats


def load_archived():
    try:
        with open(ARCHIVE_PATH) as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def save_archived(archived):
    _write_json(ARCHIVE_PATH, sorted(archived))


def session_color(sid, custom_colors=None):
    if custom_colors and sid in custom_colors:
        return custom_colors[sid]
    h = int(hashlib.md5(sid.encode()).hexdigest()[:8], 16)
    hue = (h % 360) / 360.0
    r, g, b = colorsys.hls_to_rgb(hue, 0.5, 0.9)
    return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"


def _process_tree():
    """pid -> (ppid, cmdline) for all readable processes."""
    procs = {}
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            with open(f"/proc/{p}/stat") as f:
                ppid = int(f.read().rsplit(")", 1)[1].split()[1])
            with open(f"/proc/{p}/cmdline", "rb") as f:
                procs[int(p)] = (ppid, f.read().replace(b"\0", b" ").decode(errors="replace"))
        except (OSError, ValueError, IndexError):
            continue
    return procs


def framed_terminals(needle=None, pid=None):
    """Framed terminal pids running a process whose command line contains `needle`, or that is an ancestor of `pid`."""
    procs = _process_tree()
    found = []
    for p, (ppid, cmd) in procs.items():
        # The terminal's own script contains the command it started, even after that command has exited.
        if (needle and needle in cmd and "class FramedTerminal" not in cmd) or p == pid:
            while p > 1 and p in procs:
                if "class FramedTerminal" in procs[p][1]:
                    found.append(p)
                    break
                p = procs[p][0]
    return list(dict.fromkeys(found))


def raise_terminal(term_pid):
    """Bring a framed terminal to the front. Only X11 windows can be activated from outside on COSMIC, so framed
    terminals run under XWayland; ones opened before that (native Wayland) return False."""
    if not shutil.which("xdotool"):
        return False
    out = subprocess.run(["xdotool", "search", "--pid", str(term_pid)], capture_output=True, text=True).stdout.split()
    return bool(out) and subprocess.run(["xdotool", "windowactivate", out[-1]], capture_output=True).returncode == 0


def terminal_env(**extra):
    """Our environment minus a parent Claude Code session's variables. If this app was started from inside a Claude
    session, sessions launched from it would otherwise count as that session's children and save no transcript."""
    env = {k: v for k, v in os.environ.items()
           if not (k == "CLAUDECODE" or k.startswith("CLAUDE_CODE_") or k in ("CLAUDE_PID", "CLAUDE_EFFORT"))}
    return {**env, **extra}


def launch_framed_terminal(cmd, border_color, title):
    """Launch a VTE terminal inside a GTK window with a colored border."""
    script = f'''
import gi, os, signal, colorsys
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gtk, Vte, GLib, Gdk, Gio, Pango

class FramedTerminal(Gtk.Window):
    def __init__(self):
        super().__init__(title={repr(title)})
        self.set_default_size(1000, 700)

        css = Gtk.CssProvider()
        css.load_from_data(b"""
            .color-frame {{
                background-color: {border_color};
                padding: 14px;
                border-radius: 10px;
            }}
        """)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), css,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

        frame = Gtk.Frame()
        frame.get_style_context().add_class("color-frame")
        frame.set_shadow_type(Gtk.ShadowType.NONE)
        self.add(frame)

        self.terminal = Vte.Terminal()
        self.terminal.set_cursor_blink_mode(Vte.CursorBlinkMode.ON)
        self.terminal.set_scrollback_lines(10000)
        self.terminal.set_font_scale(1.0)
        # Under XWayland GTK doesn't see the desktop's font settings and falls back to 10pt; use the configured size.
        size = 11
        # Gio.Settings.new() aborts the process if the schema isn't installed.
        schemas = Gio.SettingsSchemaSource.get_default()
        if schemas and schemas.lookup("org.gnome.desktop.interface", True):
            mono = Pango.FontDescription.from_string(Gio.Settings.new("org.gnome.desktop.interface").get_string("monospace-font-name"))
            size = mono.get_size() // Pango.SCALE or size
        self.terminal.set_font(Pango.FontDescription.from_string(f"monospace {{size}}"))

        bc = "{border_color}".lstrip("#")
        r0, g0, b0 = int(bc[:2],16)/255, int(bc[2:4],16)/255, int(bc[4:6],16)/255
        h, l, s = colorsys.rgb_to_hls(r0, g0, b0)
        dr, dg, db = colorsys.hls_to_rgb(h, 0.15, max(s * 0.6, 0.3) if s > 0.1 else s)
        dark_bg = f"#{{int(dr*255):02x}}{{int(dg*255):02x}}{{int(db*255):02x}}"
        bg = Gdk.RGBA()
        bg.parse(dark_bg)
        fg = Gdk.RGBA()
        fg.parse("#e6edf3")
        self.terminal.set_color_background(bg)
        self.terminal.set_color_foreground(fg)

        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        hbox.pack_start(self.terminal, True, True, 0)
        scrollbar = Gtk.Scrollbar.new(Gtk.Orientation.VERTICAL, self.terminal.get_vadjustment())
        hbox.pack_start(scrollbar, False, False, 0)
        frame.add(hbox)

        self.terminal.connect("child-exited", self.on_exit)
        self.connect("destroy", Gtk.main_quit)
        self.connect("key-press-event", self.on_key)

        self.terminal.connect("button-press-event", self.on_button)

        shell_cmd = ["bash", "-l", "-c", {repr(cmd)} + "; exec bash -l"]
        self.terminal.spawn_async(
            Vte.PtyFlags.DEFAULT,
            os.environ.get("HOME"),
            shell_cmd,
            None,
            GLib.SpawnFlags.DEFAULT,
            None, None, -1, None, None,
        )

    def on_key(self, widget, event):
        mods = event.state & Gdk.ModifierType.CONTROL_MASK and event.state & Gdk.ModifierType.SHIFT_MASK
        if mods:
            if event.keyval == Gdk.keyval_from_name("C"):
                self.terminal.copy_clipboard_format(Vte.Format.TEXT)
                return True
            if event.keyval == Gdk.keyval_from_name("V"):
                self.terminal.paste_clipboard()
                return True
        return False

    def on_button(self, widget, event):
        if event.button == 3:
            menu = Gtk.Menu()
            copy_item = Gtk.MenuItem(label="Copy")
            copy_item.connect("activate", lambda _: self.terminal.copy_clipboard_format(Vte.Format.TEXT))
            paste_item = Gtk.MenuItem(label="Paste")
            paste_item.connect("activate", lambda _: self.terminal.paste_clipboard())
            menu.append(copy_item)
            menu.append(paste_item)
            menu.show_all()
            menu.popup_at_pointer(event)
            return True
        return False

    def on_exit(self, terminal, status):
        Gtk.main_quit()

win = FramedTerminal()
win.show_all()
Gtk.main()
'''
    python = shutil.which("python3") or shutil.which("python") or sys.executable
    subprocess.Popen(
        [python, "-c", script],
        start_new_session=True,
        env=terminal_env(GDK_BACKEND="x11"),
    )


def folder_slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-")


class NewSessionDialog(QDialog):
    """Optional name and a folder in the sessions root for a fresh session. `checks` return an error text or None."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("New Session")
        self.setMinimumWidth(480)
        self.checks = [self.check_folder]
        self.form = QFormLayout(self)
        self.name = QLineEdit()
        self.name.setPlaceholderText("optional")
        self.folder = QLineEdit()
        self.folder.setPlaceholderText(datetime.now().strftime("session-%Y%m%d-%H%M"))
        self.folder_edited = False
        self.name.textChanged.connect(self.follow_name)
        self.folder.textEdited.connect(lambda: setattr(self, "folder_edited", True))
        self.form.addRow("Name", self.name)
        self.form.addRow(f"Folder in {shorten_project(SESSIONS_ROOT)}/", self.folder)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Start")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)

    def follow_name(self, text):
        if not self.folder_edited:
            self.folder.setText(folder_slug(text))

    def project(self):
        return os.path.join(SESSIONS_ROOT, self.folder.text().strip() or self.folder.placeholderText())

    def check_folder(self):
        folder = self.folder.text().strip()
        if folder and not re.fullmatch(r"[A-Za-z0-9._-]+", folder) or folder in (".", ".."):
            return "Folder: one name, letters, digits, dot, dash and underscore only."
        if os.path.isdir(self.project()) and os.listdir(self.project()):
            if QMessageBox.question(self, "New Session", f"{self.project()} already exists and isn't empty. Start the session there anyway?") \
                    != QMessageBox.StandardButton.Yes:
                return ""
        return None

    def accept(self):
        for check in self.checks:
            error = check()
            if error is not None:
                if error:
                    QMessageBox.warning(self, "New Session", error)
                return
        super().accept()


def shorten_project(path):
    home = os.path.expanduser("~")
    if path and path.startswith(home):
        return "~" + path[len(home):]
    return path or ""


class SessionFilterProxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.project_filter = ""
        self.archived = set()
        self.show_archived = False
        self.repeats = set()  # older sessions sharing name and project with a newer one (timer agents that /clear)
        self.show_repeats = False
        self.deep_sids = None  # session IDs whose transcript contains the search text

    def set_show_archived(self, show):
        self.show_archived = show
        self.invalidateFilter()

    def set_show_repeats(self, show):
        self.show_repeats = show
        self.invalidateFilter()

    def set_deep_sids(self, sids):
        self.deep_sids = sids
        self.invalidateFilter()

    def set_project_filter(self, project):
        self.project_filter = project
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        model = self.sourceModel()
        sid_item = model.item(row, COL_SID)
        sid = sid_item.text() if sid_item else ""
        if (sid in self.archived) != self.show_archived:
            return False
        if sid in self.repeats and not self.show_repeats:
            return False
        text = self.filterRegularExpression().pattern().lower()
        if text and not (self.deep_sids is not None and sid in self.deep_sids):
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
        self.setWindowTitle("Claude Code Sessions")
        self.resize(1500, 850)
        self.sessions = []
        self.current_theme = "github"
        self._glow_effects = []
        self.custom_colors = load_custom_colors()

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Header ──
        header = QFrame()
        header.setFixedHeight(72)
        header.setObjectName("header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 0, 24, 0)

        self.title_label = QLabel("Claude Code Sessions")
        self.title_label.setObjectName("headerTitle")
        header_layout.addWidget(self.title_label)

        header_layout.addStretch()

        self.session_count_label = QLabel("")
        self.session_count_label.setObjectName("sessionCount")
        header_layout.addWidget(self.session_count_label)

        self.chk_screensaver = QCheckBox("Screensaver")
        self.chk_screensaver.setToolTip("Matrix screensaver after 1 minute of inactivity")
        self.chk_screensaver.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_screensaver.setChecked(True)
        header_layout.addWidget(self.chk_screensaver)

        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("themeCombo")
        self.theme_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        for name in THEMES:
            self.theme_combo.addItem(name.upper(), name)
        self.theme_combo.currentIndexChanged.connect(self.on_theme_changed)
        header_layout.addWidget(self.theme_combo)

        layout.addWidget(header)

        # ── Glow bar under header ──
        self.glow_bar = GlowBar()
        layout.addWidget(self.glow_bar)

        # ── Content area ──
        content = QWidget()
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 20, 24, 20)
        content_layout.setSpacing(16)

        # ── Search / Filter bar ──
        self.filter_bar = QFrame()
        self.filter_bar.setObjectName("filterBar")
        bar_layout = QHBoxLayout(self.filter_bar)
        bar_layout.setContentsMargins(16, 12, 16, 12)
        bar_layout.setSpacing(16)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search sessions...")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(36)
        self.search.setObjectName("searchInput")
        bar_layout.addWidget(self.search, stretch=3)

        self.chk_deep = QCheckBox("In conversations")
        self.chk_deep.setToolTip("Also search the full text of every conversation")
        self.chk_deep.setCursor(Qt.CursorShape.PointingHandCursor)
        bar_layout.addWidget(self.chk_deep)

        self.chk_archived = QCheckBox("Archived")
        self.chk_archived.setToolTip("Show archived sessions instead of the others")
        self.chk_archived.setCursor(Qt.CursorShape.PointingHandCursor)
        bar_layout.addWidget(self.chk_archived)

        self.chk_repeats = QCheckBox("Repeats")
        self.chk_repeats.setToolTip("Also show older sessions that share name and project with a newer one")
        self.chk_repeats.setCursor(Qt.CursorShape.PointingHandCursor)
        bar_layout.addWidget(self.chk_repeats)

        proj_label = QLabel("Project")
        proj_label.setObjectName("filterLabel")
        bar_layout.addWidget(proj_label)

        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(260)
        self.project_combo.setMinimumHeight(36)
        bar_layout.addWidget(self.project_combo, stretch=2)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setObjectName("secondaryBtn")
        refresh_btn.setMinimumHeight(36)
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(self.reload)
        bar_layout.addWidget(refresh_btn)

        content_layout.addWidget(self.filter_bar)

        # ── Table ──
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
        self.table.setShowGrid(False)
        self.table.doubleClicked.connect(self.on_double_click)
        self.table.clicked.connect(self.on_click)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.on_context_menu)
        self.table.setObjectName("sessionTable")
        content_layout.addWidget(self.table)

        # ── Flags row ──
        self.flags_frame = QFrame()
        self.flags_frame.setObjectName("flagsFrame")
        flags_layout = QHBoxLayout(self.flags_frame)
        flags_layout.setContentsMargins(16, 10, 16, 10)
        flags_layout.setSpacing(20)

        flags_label = QLabel("Launch flags")
        flags_label.setObjectName("filterLabel")
        flags_layout.addWidget(flags_label)

        self.chk_skip_perms = QCheckBox("--dangerously-skip-permissions")
        self.chk_skip_perms.setToolTip("Bypass all permission checks")
        self.chk_skip_perms.setCursor(Qt.CursorShape.PointingHandCursor)
        flags_layout.addWidget(self.chk_skip_perms)

        self.chk_verbose = QCheckBox("--verbose")
        self.chk_verbose.setToolTip("Override verbose mode setting from config")
        self.chk_verbose.setCursor(Qt.CursorShape.PointingHandCursor)
        flags_layout.addWidget(self.chk_verbose)

        self.chk_bare = QCheckBox("--bare")
        self.chk_bare.setToolTip("Minimal mode: skip hooks, LSP, plugins, auto-memory")
        self.chk_bare.setCursor(Qt.CursorShape.PointingHandCursor)
        flags_layout.addWidget(self.chk_bare)

        # Three states: Claude Code's default (no flag), --chrome, --no-chrome.
        self.chk_chrome = QCheckBox()
        self.chk_chrome.setTristate(True)
        self.chk_chrome.setToolTip("Claude in Chrome: default (no flag) / --chrome / --no-chrome")
        self.chk_chrome.stateChanged.connect(self._chrome_label)
        self.chk_chrome.setCursor(Qt.CursorShape.PointingHandCursor)
        flags_layout.addWidget(self.chk_chrome)

        flags_layout.addStretch()

        self.chk_framed = QCheckBox("Framed terminals")
        if HAS_VTE:
            self.chk_framed.setToolTip("Launch in a color-framed terminal wrapper (unique color per session)")
            self.chk_framed.setCursor(Qt.CursorShape.PointingHandCursor)
            self.chk_framed.setChecked(True)
        else:
            self.chk_framed.setToolTip("Requires python3-gi and libvte-2.91-dev")
            self.chk_framed.setEnabled(False)
            self.chk_framed.setChecked(False)
        flags_layout.addWidget(self.chk_framed)

        content_layout.addWidget(self.flags_frame)

        # ── Action bar ──
        action_bar = QHBoxLayout()
        action_bar.setSpacing(12)

        self.resume_btn = QPushButton("Resume Session")
        self.resume_btn.setObjectName("primaryBtn")
        self.resume_btn.setMinimumHeight(44)
        self.resume_btn.setMinimumWidth(200)
        self.resume_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.resume_btn.clicked.connect(self.resume_selected)
        action_bar.addWidget(self.resume_btn)

        self.fork_btn = QPushButton("Fork Session")
        self.fork_btn.setObjectName("secondaryBtn")
        self.fork_btn.setMinimumHeight(44)
        self.fork_btn.setToolTip("Resume with a new session ID (--fork-session)")
        self.fork_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fork_btn.clicked.connect(lambda: self.resume_selected(fork=True))
        action_bar.addWidget(self.fork_btn)

        self.new_btn = QPushButton("New Session")
        self.new_btn.setObjectName("secondaryBtn")
        self.new_btn.setMinimumHeight(44)
        self.new_btn.setToolTip(f"Start a fresh session in a new folder in {SESSIONS_ROOT}")
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.clicked.connect(self.new_session)
        action_bar.addWidget(self.new_btn)

        action_bar.addStretch()

        self.cmd_preview = QLabel("")
        self.cmd_preview.setObjectName("cmdPreview")
        action_bar.addWidget(self.cmd_preview)

        content_layout.addLayout(action_bar)

        layout.addWidget(content)

        # ── Matrix overlay (covers entire window) ──
        self.matrix_overlay = MatrixOverlay(central)
        self.matrix_overlay.hide()

        # ── Status bar ──
        self.statusbar = QStatusBar()
        self.statusbar.setObjectName("statusBar")
        self.setStatusBar(self.statusbar)

        # ── Signals ──
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self._deep_timer = QTimer(self)
        self._deep_timer.setSingleShot(True)
        self._deep_timer.timeout.connect(self.deep_search)
        self._deep_proc = None
        self.search.textChanged.connect(lambda: self._deep_timer.start(400))
        self.chk_deep.toggled.connect(self.deep_search)
        self.chk_archived.toggled.connect(self.proxy.set_show_archived)
        self.chk_repeats.toggled.connect(self.proxy.set_show_repeats)
        self.project_combo.currentTextChanged.connect(self.on_project_filter)
        self.table.selectionModel().selectionChanged.connect(self.on_selection_changed)
        self.chk_skip_perms.toggled.connect(self.update_cmd_preview)
        self.chk_verbose.toggled.connect(self.update_cmd_preview)
        self.chk_bare.toggled.connect(self.update_cmd_preview)
        self.chk_chrome.stateChanged.connect(self.update_cmd_preview)

        # ── Load saved settings ──
        self._loading_settings = True
        s = load_settings()
        theme_idx = self.theme_combo.findData(s.get("theme", "github"))
        if theme_idx >= 0:
            self.theme_combo.setCurrentIndex(theme_idx)
        self.chk_skip_perms.setChecked(s.get("skip_perms", False))
        self.chk_verbose.setChecked(s.get("verbose", False))
        self.chk_bare.setChecked(s.get("bare", False))
        self.chk_chrome.setCheckState(CHROME_STATES.get(s.get("chrome"), Qt.CheckState.PartiallyChecked))
        self._chrome_label()
        if HAS_VTE:
            self.chk_framed.setChecked(s.get("framed", True))
        self.chk_screensaver.setChecked(s.get("screensaver", True))
        self._loading_settings = False

        self.apply_style()
        self.reload()
        # New sessions (and a first message turning them into transcripts) show up without pressing Refresh.
        self._session_timer = QTimer(self)
        self._session_timer.timeout.connect(self.auto_reload)
        self._session_timer.start(5_000)

        # ── Persist settings on change ──
        self.theme_combo.currentIndexChanged.connect(self._save_settings)
        self.chk_skip_perms.toggled.connect(self._save_settings)
        self.chk_verbose.toggled.connect(self._save_settings)
        self.chk_bare.toggled.connect(self._save_settings)
        self.chk_chrome.stateChanged.connect(self._save_settings)
        self.chk_framed.toggled.connect(self._save_settings)
        self.chk_screensaver.toggled.connect(self._on_screensaver_toggled)
        self.chk_screensaver.toggled.connect(self._save_settings)

        # ── Screensaver (Matrix after 1 min idle) ──
        self._screensaver_active = False
        self._saved_theme_index = None
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._start_screensaver)
        self._idle_timer.start(60_000)
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        t = event.type()
        if t in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress,
                 QEvent.Type.KeyPress, QEvent.Type.Wheel):
            self._reset_idle()
        return False

    def _reset_idle(self):
        self._idle_timer.start(60_000)
        if self._screensaver_active:
            self._stop_screensaver()

    def _start_screensaver(self):
        if self.current_theme == "matrix":
            return
        self._screensaver_active = True
        self._saved_theme_index = self.theme_combo.currentIndex()
        matrix_idx = self.theme_combo.findData("matrix")
        if matrix_idx >= 0:
            self._in_screensaver_switch = True
            self.theme_combo.setCurrentIndex(matrix_idx)
            self._in_screensaver_switch = False

    def _stop_screensaver(self):
        self._screensaver_active = False
        if self._saved_theme_index is not None:
            self._in_screensaver_switch = True
            self.theme_combo.setCurrentIndex(self._saved_theme_index)
            self._in_screensaver_switch = False
            self._saved_theme_index = None

    def _save_settings(self):
        if getattr(self, "_loading_settings", False):
            return
        if getattr(self, "_in_screensaver_switch", False):
            return
        save_settings({
            **load_settings(),
            "theme": self.theme_combo.currentData(),
            "skip_perms": self.chk_skip_perms.isChecked(),
            "verbose": self.chk_verbose.isChecked(),
            "bare": self.chk_bare.isChecked(),
            "chrome": next(k for k, v in CHROME_STATES.items() if v == self.chk_chrome.checkState()),
            "framed": self.chk_framed.isChecked(),
            "screensaver": self.chk_screensaver.isChecked(),
        })

    def _on_screensaver_toggled(self, enabled):
        if enabled:
            self._idle_timer.start(60_000)
        else:
            self._idle_timer.stop()
            if self._screensaver_active:
                self._stop_screensaver()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "matrix_overlay"):
            self.matrix_overlay.setGeometry(self.centralWidget().rect())

    def on_theme_changed(self, index):
        self.current_theme = self.theme_combo.itemData(index)
        self.apply_style()
        self.reload()

    def _clear_glow_effects(self):
        for widget in self._glow_effects:
            widget.setGraphicsEffect(None)
        self._glow_effects = []

    def _apply_glow(self, widget, color, radius=20, offset=0):
        effect = QGraphicsDropShadowEffect()
        effect.setBlurRadius(radius)
        effect.setColor(QColor(color))
        effect.setOffset(offset, offset)
        widget.setGraphicsEffect(effect)
        self._glow_effects.append(widget)

    def apply_style(self):
        t = THEMES[self.current_theme]

        # Handle glow effects
        self._clear_glow_effects()
        if t.get("GLOW"):
            self._apply_glow(self.resume_btn, t["ACCENT"], 30)
            self._apply_glow(self.filter_bar, t["GLOW_PRIMARY"], 15)
            self._apply_glow(self.flags_frame, t["GLOW_PRIMARY"], 10)
            self._apply_glow(self.title_label, t["GLOW_PRIMARY"], 25)
            self.glow_bar.set_colors(t["GLOW_PRIMARY"], t["GLOW_SECONDARY"])
            self.glow_bar.start()
        else:
            self.glow_bar.stop()

        # Handle matrix overlay
        if t.get("MATRIX"):
            self.matrix_overlay.setGeometry(self.centralWidget().rect())
            self.matrix_overlay.start()
            self.matrix_overlay.raise_()
        else:
            self.matrix_overlay.stop()

        self.setStyleSheet(f"""
            QMainWindow {{
                background: {t["BG_DARK"]};
            }}

            /* ── Header ── */
            #header {{
                background: {t["BG_CARD"]};
                border-bottom: 1px solid {t["BORDER"]};
            }}
            #headerTitle {{
                color: {t["TEXT"]};
                font-size: 20px;
                font-weight: 700;
                letter-spacing: -0.3px;
                font-family: {t["FONT"]};
            }}
            #sessionCount {{
                color: {t["TEXT_DIM"]};
                font-size: 13px;
            }}
            #themeCombo {{
                background: {t["BG_INPUT"]};
                color: {t["ACCENT"]};
                border: 1px solid {t["ACCENT"]};
                border-radius: 6px;
                padding: 6px 14px;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 1px;
                min-width: 120px;
            }}
            #themeCombo:hover {{
                background: {t["SELECTION"]};
            }}
            #themeCombo QAbstractItemView {{
                background: {t["BG_CARD"]};
                color: {t["ACCENT"]};
                border: 1px solid {t["ACCENT"]};
                selection-background-color: {t["SELECTION"]};
                outline: none;
                font-weight: 700;
                letter-spacing: 1px;
            }}

            /* ── Content ── */
            #content {{
                background: {t["BG_DARK"]};
            }}

            /* ── Filter bar ── */
            #filterBar {{
                background: {t["BG_CARD"]};
                border: 1px solid {t["BORDER"]};
                border-radius: 8px;
            }}
            #filterLabel {{
                color: {t["TEXT_DIM"]};
                font-size: 13px;
                font-weight: 600;
            }}
            #searchInput {{
                background: {t["BG_INPUT"]};
                color: {t["TEXT"]};
                border: 1px solid {t["BORDER"]};
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 14px;
                selection-background-color: {t["SELECTION"]};
            }}
            #searchInput:focus {{
                border-color: {t["BORDER_FOCUS"]};
            }}

            /* ── Combo box ── */
            QComboBox {{
                background: {t["BG_INPUT"]};
                color: {t["TEXT"]};
                border: 1px solid {t["BORDER"]};
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 13px;
            }}
            QComboBox:focus {{
                border-color: {t["BORDER_FOCUS"]};
            }}
            QComboBox::drop-down {{
                border: none;
                width: 24px;
            }}
            QMenu {{
                background: {t["BG_CARD"]};
                color: {t["TEXT"]};
                border: 1px solid {t["BORDER"]};
                padding: 4px;
            }}
            QMenu::item {{
                padding: 6px 20px;
                border-radius: 4px;
            }}
            QMenu::item:selected {{
                background: {t["SELECTION"]};
            }}
            QMenu::item:disabled {{
                color: {t["TEXT_MUTED"]};
            }}
            QMenu::separator {{
                height: 1px;
                background: {t["BORDER"]};
                margin: 4px 8px;
            }}
            QComboBox QAbstractItemView {{
                background: {t["BG_CARD"]};
                color: {t["TEXT"]};
                border: 1px solid {t["BORDER"]};
                selection-background-color: {t["SELECTION"]};
                outline: none;
            }}

            /* ── Table ── */
            #sessionTable {{
                background: {t["BG_CARD"]};
                alternate-background-color: {t["BG_CARD_ALT"]};
                color: {t["TEXT"]};
                border: 1px solid {t["BORDER"]};
                border-radius: 8px;
                selection-background-color: {t["SELECTION"]};
                selection-color: {t["TEXT"]};
                font-size: 13px;
                outline: none;
            }}
            #sessionTable::item {{
                padding: 6px 10px;
                border-bottom: 1px solid {t["BORDER"]};
            }}
            #sessionTable::item:selected {{
                background: {t["SELECTION"]};
            }}
            QHeaderView::section {{
                background: {t["HEADER_BG"]};
                color: {t["TEXT_DIM"]};
                padding: 10px 10px;
                border: none;
                border-bottom: 2px solid {t["BORDER"]};
                border-right: 1px solid {t["BORDER"]};
                font-weight: 600;
                font-size: 12px;
                text-transform: uppercase;
            }}
            QHeaderView::section:last {{
                border-right: none;
            }}
            QScrollBar:vertical {{
                background: {t["BG_CARD"]};
                width: 10px;
                border: none;
                border-radius: 5px;
            }}
            QScrollBar::handle:vertical {{
                background: {t["TEXT_MUTED"]};
                border-radius: 5px;
                min-height: 30px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {t["TEXT_DIM"]};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
            QScrollBar:horizontal {{
                background: {t["BG_CARD"]};
                height: 10px;
                border: none;
                border-radius: 5px;
            }}
            QScrollBar::handle:horizontal {{
                background: {t["TEXT_MUTED"]};
                border-radius: 5px;
                min-width: 30px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background: {t["TEXT_DIM"]};
            }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
                width: 0;
            }}

            /* ── Flags ── */
            #flagsFrame {{
                background: {t["BG_CARD"]};
                border: 1px solid {t["BORDER"]};
                border-radius: 8px;
            }}
            QCheckBox {{
                color: {t["TEXT"]};
                font-size: 13px;
                spacing: 8px;
                font-family: {t["MONO"]};
            }}
            QCheckBox::indicator {{
                width: 18px;
                height: 18px;
                border: 2px solid {t["BORDER"]};
                border-radius: 4px;
                background: {t["BG_INPUT"]};
            }}
            QCheckBox::indicator:checked {{
                background: {t["ACCENT"]};
                border-color: {t["ACCENT"]};
            }}
            QCheckBox::indicator:hover {{
                border-color: {t["ACCENT"]};
            }}

            /* ── Buttons ── */
            #primaryBtn {{
                background: {t["ACCENT"]};
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 10px 24px;
                font-size: 14px;
                font-weight: 700;
            }}
            #primaryBtn:hover {{
                background: {t["ACCENT_HOVER"]};
            }}
            #secondaryBtn {{
                background: {t["HEADER_BG"]};
                color: {t["TEXT"]};
                border: 1px solid {t["BORDER"]};
                border-radius: 8px;
                padding: 10px 20px;
                font-size: 13px;
                font-weight: 600;
            }}
            #secondaryBtn:hover {{
                background: {t["BG_CARD_ALT"]};
                border-color: {t["TEXT_DIM"]};
            }}

            /* ── Command preview ── */
            #cmdPreview {{
                color: {t["TEXT_MUTED"]};
                font-size: 12px;
                font-family: {t["MONO"]};
            }}

            /* ── Status bar ── */
            #statusBar {{
                background: {t["BG_CARD"]};
                color: {t["TEXT_DIM"]};
                font-size: 12px;
                border-top: 1px solid {t["BORDER"]};
                padding: 4px 16px;
            }}
        """)

    def session_snapshot(self):
        return frozenset(glob.glob(os.path.join(PROJECTS_DIR, "*", "*.jsonl"))), frozenset(fresh_sessions())

    def auto_reload(self):
        if self._screensaver_active or self.session_snapshot() == self._snapshot:
            return
        sid = self.get_selected_session_id()
        self.reload()
        for row in range(self.proxy.rowCount()):
            if self.proxy.index(row, COL_SID).data() == sid:
                self.table.selectRow(row)

    def reload(self):
        self._snapshot = self.session_snapshot()
        self.sessions = load_sessions()
        self.proxy.archived = load_archived()
        self.proxy.repeats = repeated_sessions(self.sessions, self.preferred_sessions())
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

            name_item = self._item(name, name.lower())
            bg = session_color(s["sessionId"], self.custom_colors)
            name_item.setData(QColor(bg), Qt.ItemDataRole.DecorationRole)

            row = [
                name_item,
                self._item(ts_to_str(s["firstTimestamp"]), s["firstTimestamp"] or 0),
                self._item(relative_time(s["lastTimestamp"]), s["lastTimestamp"] or 0),
                self._item(str(s["messageCount"]), s["messageCount"]),
                self._item(proj, proj.lower()),
                self._item((s["firstMessage"] or "")[:200], (s["firstMessage"] or "").lower()),
                self._item(s["sessionId"], s["sessionId"]),
                self._item(status, 1 if is_active else 0),
            ]

            if not s.get("resumable", True):
                dim = QColor(THEMES[self.current_theme]["TEXT_MUTED"])
                for item in row:
                    item.setForeground(dim)
                    item.setToolTip("Session data missing — not resumable")
            elif is_active:
                active_color = QColor(THEMES[self.current_theme]["ACCENT_ACTIVE"])
                row[COL_STATUS].setForeground(active_color)
                row[COL_NAME].setForeground(active_color)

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
        self.table.setColumnWidth(COL_NAME, 340)
        self.table.setColumnWidth(COL_PROJECT, 260)
        self.table.setColumnWidth(COL_SID, 130)

        self.table.sortByColumn(COL_LAST, Qt.SortOrder.DescendingOrder)

        self.project_combo.blockSignals(True)
        current = self.project_combo.currentText()
        self.project_combo.clear()
        self.project_combo.addItem("All projects")
        for p in sorted(projects):
            if p:
                self.project_combo.addItem(p)
        idx = self.project_combo.findText(current)
        if idx >= 0:
            self.project_combo.setCurrentIndex(idx)
        self.project_combo.blockSignals(False)

        titled = sum(1 for s in self.sessions if display_name(s))
        active_count = sum(1 for s in self.sessions if s["active"])
        archived = sum(1 for s in self.sessions if s["sessionId"] in self.proxy.archived)
        self.session_count_label.setText(
            f"{len(self.sessions)} sessions  |  {titled} named  |  {active_count} active  |  {archived} archived"
            f"  |  {len(self.proxy.repeats)} repeats"
        )
        self.proxy.invalidateFilter()
        self.statusbar.showMessage("Ready")

    def _item(self, text, sort_value=None):
        item = QStandardItem(text)
        item.setEditable(False)
        if sort_value is not None:
            item.setData(sort_value, Qt.ItemDataRole.UserRole)
        return item

    def on_project_filter(self, text):
        self.proxy.set_project_filter("" if text == "All projects" else text)

    def on_selection_changed(self):
        self.update_cmd_preview()

    def update_cmd_preview(self):
        sid = self.get_selected_session_id()
        if not sid:
            self.cmd_preview.setText("")
            return
        cmd = f"claude -r {sid[:8]}..."
        cmd += self.launch_flags()
        self.cmd_preview.setText(cmd)

    def get_selected_session_id(self):
        indexes = self.table.selectionModel().selectedRows(COL_SID)
        if not indexes:
            return None
        return indexes[0].data()

    def on_click(self, index):
        source_index = self.proxy.mapToSource(index)
        if source_index.column() == COL_NAME:
            col_rect = self.table.visualRect(index)
            click_x = self.table.viewport().mapFromGlobal(
                self.table.cursor().pos()
            ).x() - col_rect.x()
            if click_x <= 24:
                sid_item = self.model.item(source_index.row(), COL_SID)
                if sid_item:
                    self.pick_color(sid_item.text())

    def on_context_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        sid = self.get_selected_session_id()
        session = next((s for s in self.sessions if s["sessionId"] == sid), None)
        if not session:
            return
        menu = QMenu(self)
        menu.addAction("Resume", self.resume_selected)
        menu.addAction("Fork", lambda: self.resume_selected(fork=True))
        menu.addSeparator()
        menu.addAction("Copy session ID", lambda: QApplication.clipboard().setText(sid))
        if session["project"]:
            menu.addAction("Copy project path", lambda: QApplication.clipboard().setText(session["project"]))
        menu.addAction("Frame color...", lambda: self.pick_color(sid))
        rename = menu.addAction("Rename...", lambda: self.rename(session))
        rename.setEnabled(bool(session.get("path")))
        if session["active"]:
            menu.addAction("Show terminal", lambda: self.show_terminal(session))
        archived = sid in self.proxy.archived
        menu.addAction("Unarchive" if archived else "Archive", lambda: self.set_archived(sid, not archived))
        self.extend_context_menu(menu, session)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def extend_context_menu(self, menu, session):
        """Hook for variants to add entries."""

    def preferred_sessions(self):
        """Hook for variants: sessions that stay the visible row of their group of repeats."""
        return frozenset()

    def rename(self, session):
        name, ok = QInputDialog.getText(self, "Rename session", "Name:", text=display_name(session))
        if not ok or not name.strip():
            return
        # Same record Claude Code's /rename appends, so `claude -r` shows the name too.
        with open(session["path"], "a") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": name.strip(), "sessionId": session["sessionId"]}, separators=(",", ":")) + "\n")
        self.reload()

    def set_archived(self, sid, archived):
        if archived:
            self.proxy.archived.add(sid)
        else:
            self.proxy.archived.discard(sid)
        save_archived(self.proxy.archived)
        self.reload()

    def show_terminal(self, session):
        pid = (session.get("activeInfo") or {}).get("pid")
        terms = framed_terminals(needle=session["sessionId"], pid=pid)
        if any(raise_terminal(t) for t in terms):
            self.statusbar.showMessage("Brought its terminal to the front")
        elif terms:
            self.statusbar.showMessage("Its terminal was opened before raising was supported; find it on your desktop")
        else:
            self.statusbar.showMessage("It runs in a terminal this launcher didn't open; find it on your desktop")

    def deep_search(self):
        text = self.search.text().strip()
        if self._deep_proc:
            self._deep_proc.kill()
            self._deep_proc = None
        if not self.chk_deep.isChecked() or len(text) < 3 or not shutil.which("rg"):
            self.proxy.set_deep_sids(None)
            return
        proc = QProcess(self)
        self._deep_proc = proc

        def finished(_code, _status):
            if self._deep_proc is not proc:
                return
            self._deep_proc = None
            out = bytes(proc.readAllStandardOutput()).decode(errors="replace").split("\n")
            self.proxy.set_deep_sids({os.path.basename(p)[:-len(".jsonl")] for p in out if p.endswith(".jsonl")})
            self.statusbar.showMessage(f"Found in {self.proxy.rowCount()} sessions")

        proc.finished.connect(finished)
        self.statusbar.showMessage("Searching conversations...")
        proc.start("rg", ["-l", "-i", "-F", "--no-messages", "-g", "*.jsonl", "--", text, PROJECTS_DIR])

    def pick_color(self, sid):
        current = QColor(session_color(sid, self.custom_colors))
        color = QColorDialog.getColor(current, self, f"Frame color: {sid[:8]}...")
        if not color.isValid():
            return
        self.custom_colors[sid] = color.name()
        save_custom_colors(self.custom_colors)
        for row in range(self.model.rowCount()):
            if self.model.item(row, COL_SID).text() == sid:
                self.model.item(row, COL_NAME).setData(color, Qt.ItemDataRole.DecorationRole)

    def on_double_click(self, index):
        self.resume_selected()

    def resume_selected(self, fork=False):
        sid = self.get_selected_session_id()
        if not sid:
            self.statusbar.showMessage("Select a session first")
            return
        session = next((s for s in self.sessions if s["sessionId"] == sid), None)
        if session and not session.get("resumable", True):
            self.statusbar.showMessage("Session data missing — not resumable")
            return
        if session and session["active"] and not fork:
            self.show_terminal(session)
            return

        proj_idx = self.table.selectionModel().selectedRows(COL_PROJECT)
        project = proj_idx[0].data() if proj_idx else ""
        if project.startswith("~"):
            project = os.path.expanduser(project)

        cmd = f"{CLAUDE_BIN} -r {sid}"
        if fork:
            cmd += " --fork-session"
        cmd += self.launch_flags()

        full_cmd = f"cd {shlex.quote(project)} && {cmd}" if project and os.path.isdir(project) else cmd
        name_idx = self.table.selectionModel().selectedRows(COL_NAME)
        title = name_idx[0].data() if name_idx and name_idx[0].data() else sid[:12]
        self.launch_terminal(sid, full_cmd, cmd, title)

    def launch_flags(self):
        flags = ""
        if self.chk_skip_perms.isChecked():
            flags += " --dangerously-skip-permissions"
        if self.chk_verbose.isChecked():
            flags += " --verbose"
        if self.chk_bare.isChecked():
            flags += " --bare"
        state = self.chk_chrome.checkState()
        if state == Qt.CheckState.Checked:
            flags += " --chrome"
        elif state == Qt.CheckState.Unchecked:
            flags += " --no-chrome"
        return flags

    def _chrome_label(self):
        self.chk_chrome.setText({Qt.CheckState.Checked: "--chrome", Qt.CheckState.Unchecked: "--no-chrome"}
                                .get(self.chk_chrome.checkState(), "chrome: default"))

    def new_session(self):
        dialog = NewSessionDialog(self)
        self.extend_new_session_dialog(dialog)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.start_new_session(dialog)

    def extend_new_session_dialog(self, dialog):
        """Hook for forks to add options to the New Session dialog."""

    def start_new_session(self, dialog):
        name, project = dialog.name.text().strip(), dialog.project()
        os.makedirs(project, exist_ok=True)
        sid = str(uuid.uuid4())
        cmd = f"{CLAUDE_BIN} --session-id {sid}"
        if name:
            cmd += f" -n {shlex.quote(name)}"
        cmd += self.launch_flags()
        self.launch_terminal(sid, f"cd {shlex.quote(project)} && {cmd}", cmd, name or os.path.basename(project))

    def launch_terminal(self, sid, full_cmd, cmd, title):
        if self.chk_framed.isChecked():
            bg = session_color(sid, self.custom_colors)
            launch_framed_terminal(full_cmd, bg, title)
            self.statusbar.showMessage(f"Launched (framed): {cmd}")
        else:
            flag = TERMINAL_EXEC_FLAG.get(TERMINAL, "-e")
            args = [TERMINAL] + flag.split() + ["bash", "-c", f'{full_cmd}; exec bash']
            try:
                subprocess.Popen(args, start_new_session=True, env=terminal_env())
                self.statusbar.showMessage(f"Launched: {cmd}")
            except FileNotFoundError:
                subprocess.Popen(
                    ["x-terminal-emulator", "-e", "bash", "-c", f'{full_cmd}; exec bash'],
                    start_new_session=True, env=terminal_env(),
                )
                self.statusbar.showMessage(f"Launched (fallback): {cmd}")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Claude Code Sessions")
    app.setStyle("Fusion")

    t = THEMES["github"]
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(t["BG_DARK"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(t["TEXT"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(t["BG_CARD"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(t["BG_CARD_ALT"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(t["TEXT"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(t["SELECTION"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(t["TEXT"]))
    app.setPalette(palette)

    font = QFont("Inter", 11)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)

    window = SessionManager()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
