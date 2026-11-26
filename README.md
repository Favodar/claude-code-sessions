# Claude Code Sessions

A desktop launcher for [Claude Code](https://docs.claude.com/en/docs/claude-code/overview) sessions on Linux.
It lists every session on your machine, shows which ones are running, and resumes, forks or starts sessions in
a terminal with one click. Each session gets its own color, and can open in a terminal framed in that color, so
you can tell a dozen open sessions apart at a glance.

![Session list](docs/screenshots/main.png)

A normal afternoon: five sessions in their framed terminals, each in its own color.

![Five framed sessions on a desktop](docs/screenshots/sessions-desktop.png)

## Features

- **All sessions in one table:** name (your `/rename` title, the agent name or Claude's auto title), start date,
  last activity, message count, project folder, first message, session ID, and whether it is running right now.
- **Resume, fork, start:** double-click a row to resume it (`claude -r <id>`), **Fork Session** continues it under a
  new ID (`--fork-session`), **New Session** creates a folder and starts a fresh, optionally named session in it.
  Resuming a session that is already running brings its framed terminal to the front instead of starting it
  twice.
- **Launch flags** as checkboxes: `--dangerously-skip-permissions`, `--verbose`, `--bare`, and `--chrome` /
  `--no-chrome` (third state: no flag). The command is previewed bottom right.
- **Framed terminals:** sessions open in a small GTK/VTE terminal with a colored frame matching the session's color.
  Click the color square in the Name column (or right-click > Frame color...) to choose your own. Turn this off to
  use your regular terminal instead (kitty, alacritty, wezterm, GNOME Terminal, Konsole, ... are detected).
- **Search:** filters names, projects, first messages and IDs as you type. With **In conversations** it also
  searches the full text of every transcript (needs [ripgrep](https://github.com/BurntSushi/ripgrep)).
- **Project filter**, **Archive** (hide sessions you are done with; the **Archived** checkbox shows them),
  **Repeats** (older sessions with the same name and project as a newer one are hidden, e.g. scheduled agents that
  `/clear`; the checkbox shows them).
- **Right-click menu:** resume, fork, copy session ID or project path, frame color, rename, archive, show terminal.
- **Live:** new sessions appear within 5 seconds, including ones that have not sent their first message yet.
- **Fast with large histories:** transcripts are parsed incrementally and cached, so only new lines are read.
- **Themes:** GitHub, Cyberpunk, Matrix, Solarized, Monokai, and an optional Matrix-rain screensaver after one minute
  of inactivity.

| Cyberpunk | Matrix |
|---|---|
| ![Cyberpunk theme](docs/screenshots/theme-cyberpunk.png) | ![Matrix theme](docs/screenshots/theme-matrix.png) |

## Requirements

- Linux (running sessions are detected through `/proc`)
- Python 3 with PyQt6 (tested with Python 3.12 and PyQt6 6.11)
- [Claude Code](https://docs.claude.com/en/docs/claude-code/setup) (`claude` on your `PATH`, or in `~/.local/bin`,
  `~/.npm-global/bin`, `/usr/local/bin`)
- Optional:
  - framed terminals: PyGObject and VTE 2.91 for GTK 3
  - in-conversation search: ripgrep (`rg`)
  - **Show terminal** (raising an open framed terminal): `xdotool` and an X11 session or XWayland

| Distribution | Optional packages |
|---|---|
| Debian / Ubuntu | `sudo apt install python3-gi gir1.2-vte-2.91 ripgrep xdotool` |
| Fedora | `sudo dnf install python3-gobject vte291 ripgrep xdotool` |
| Arch | `sudo pacman -S python-gobject vte3 ripgrep xdotool` |

## Installation

```bash
git clone https://github.com/Favodar/claude-code-sessions.git
cd claude-code-sessions
python3 -m venv --system-site-packages .venv   # system site packages: lets the venv see PyGObject
.venv/bin/pip install -r requirements.txt
.venv/bin/python session_manager.py
```

Without the optional packages the app still works; the **Framed terminals** checkbox is then disabled and sessions
open in your regular terminal.

### Desktop entry (optional)

To start it from your app launcher, save this as `~/.local/share/applications/claude-code-sessions.desktop` and
adjust the path:

```ini
[Desktop Entry]
Type=Application
Name=Claude Code Sessions
Exec=/path/to/claude-code-sessions/.venv/bin/python /path/to/claude-code-sessions/session_manager.py
Terminal=false
Categories=Development;
```

### Standalone build (optional)

`claude-sessions.spec` builds a self-contained folder with [PyInstaller](https://pyinstaller.org):

```bash
.venv/bin/pip install pyinstaller
.venv/bin/pyinstaller claude-sessions.spec   # result: dist/claude-sessions/claude-sessions
```

## Usage

| Action | How |
|---|---|
| Resume a session | Double-click the row, or select it and press **Resume Session** |
| Continue a session under a new ID | **Fork Session** |
| Start a new session | **New Session**: optional name and a folder name (created under `~/claude-sessions`) |
| Bring a running session's terminal to the front | Resume it, or right-click > **Show terminal** |
| Rename | Right-click > **Rename...** (same as `/rename` inside Claude Code) |
| Change a session's color | Click the color square in the Name column |
| Hide finished sessions | Right-click > **Archive** |

## Configuration and data

The app reads Claude Code's own files in `~/.claude` (or `$CLAUDE_CONFIG_DIR`): `history.jsonl`,
`projects/*/*.jsonl` (transcripts) and `sessions/*.json` (running sessions). The only thing it ever writes there is
the title record when you rename a session, the same record `/rename` appends.

Its own files:

| Path | Contents |
|---|---|
| `~/.config/claude-code-sessions/settings.json` | theme, launch flags, framed terminals, screensaver |
| `~/.config/claude-code-sessions/session_colors.json` | colors you picked for sessions |
| `~/.config/claude-code-sessions/archived.json` | archived session IDs |
| `~/.cache/claude-code-sessions/transcripts.json` | transcript cache (safe to delete) |

To start new sessions somewhere other than `~/claude-sessions`, add `"sessions_root"` to `settings.json`:

```json
{
  "sessions_root": "~/projects/claude"
}
```

## Notes

- Terminals launched from the app do not inherit the environment variables of a Claude Code session the app itself
  may have been started from, so new sessions are not treated as that session's children.
- On Wayland, other programs cannot raise a window. Framed terminals therefore run under XWayland, where
  `xdotool` can bring them to the front. Developed and tested on the COSMIC desktop.

This is an unofficial tool, not affiliated with or endorsed by Anthropic.

## License

[MIT](LICENSE)
