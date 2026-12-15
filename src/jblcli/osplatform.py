"""Betriebssystem-Anbindung: Einstellungsordner, Autostart, Startmenue, Systemsprache, Benachrichtigungen.

Bewusst ohne Qt, damit es fuer alle drei Systeme (Linux, macOS, Windows) ohne Bildschirm testbar ist.
Jede Funktion nimmt optional `plat` (wie sys.platform) – nur fuer Tests.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP = "jblcli"
LINUX, MAC, WIN = "linux", "darwin", "win32"
_WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_WIN_RUN_VALUE = "jblcli-gui"


def current(plat: str | None = None) -> str:
    p = plat or sys.platform
    if p.startswith("win"):
        return WIN
    if p == MAC:
        return MAC
    return LINUX                      # Linux und andere Unixe (BSD …) wie Linux behandeln


# ---- Ordner -------------------------------------------------------------------------------------------
def config_dir(plat: str | None = None) -> Path:
    p = current(plat)
    if p == MAC:
        return Path.home() / "Library/Application Support" / APP
    if p == WIN:
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / APP
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP


# ---- Startbefehl --------------------------------------------------------------------------------------
def gui_python(plat: str | None = None, exe: str | None = None) -> str:
    """Windows: pythonw.exe (startet ohne schwarzes Konsolenfenster), sonst der laufende Python."""
    exe = exe or sys.executable
    if current(plat) == WIN:
        from pathlib import PureWindowsPath
        w = str(PureWindowsPath(exe).with_name("pythonw.exe"))
        if plat or Path(w).exists():                # plat gesetzt = Test
            return w
    return exe


def launch_cmd(minimized: bool = True, plat: str | None = None, exe: str | None = None) -> list[str]:
    cmd = [gui_python(plat, exe), "-m", "jblcli.gui_launcher"]
    return cmd + ["--minimized"] if minimized else cmd


def icon_file(ext: str) -> Path:
    """Mitgeliefertes App-Symbol: 'ico' (Windows) oder 'png' (Linux, 256x256)."""
    return Path(__file__).resolve().parent / "icons" / f"jblcli.{ext}"


def _quote_win(cmd: list[str]) -> str:
    return subprocess.list2cmdline(cmd)


def _desktop_exec(cmd: list[str]) -> str:
    return " ".join(f'"{c}"' if " " in c else c for c in cmd)


# ---- Autostart ----------------------------------------------------------------------------------------
def _autostart_file(plat: str | None = None) -> Path:
    if current(plat) == MAC:
        return Path.home() / "Library/LaunchAgents/io.github.jblcli.gui.plist"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart/jblcli-gui.desktop"


def _winreg():
    import winreg  # noqa: PLC0415 - gibt es nur unter Windows
    return winreg


def autostart_enabled(plat: str | None = None) -> bool:
    if current(plat) == WIN:
        reg = _winreg()
        try:
            with reg.OpenKey(reg.HKEY_CURRENT_USER, _WIN_RUN_KEY) as k:
                reg.QueryValueEx(k, _WIN_RUN_VALUE)
            return True
        except OSError:
            return False
    return _autostart_file(plat).exists()


def set_autostart(on: bool, plat: str | None = None, exe: str | None = None) -> None:
    cmd = launch_cmd(True, plat, exe)
    p = current(plat)
    if p == WIN:
        reg = _winreg()
        with reg.CreateKey(reg.HKEY_CURRENT_USER, _WIN_RUN_KEY) as k:
            if on:
                reg.SetValueEx(k, _WIN_RUN_VALUE, 0, reg.REG_SZ, _quote_win(cmd))
            else:
                try:
                    reg.DeleteValue(k, _WIN_RUN_VALUE)
                except FileNotFoundError:
                    pass
        return
    f = _autostart_file(plat)
    if not on:
        f.unlink(missing_ok=True)
        return
    f.parent.mkdir(parents=True, exist_ok=True)
    if p == MAC:
        from xml.sax.saxutils import escape
        args = "".join(f"<string>{escape(c)}</string>" for c in cmd)
        f.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>io.github.jblcli.gui</string>
<key>ProgramArguments</key><array>{args}</array>
<key>RunAtLoad</key><true/>
</dict></plist>
""", encoding="utf-8")
    else:
        f.write_text(f"""[Desktop Entry]
Type=Application
Name=JBL Control (jblcli)
Name[de]=JBL Steuerung (jblcli)
Comment=Control JBL headphones without the JBL app
Comment[de]=JBL-Kopfhoerer ohne JBL-App steuern
Exec={_desktop_exec(cmd)}
Icon={icon_file("png")}
Terminal=false
X-GNOME-Autostart-enabled=true
""", encoding="utf-8")


# ---- Startmenue ---------------------------------------------------------------------------------------
def _win_start_menu() -> Path:
    return (Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
            / "Microsoft/Windows/Start Menu/Programs/JBL Control.lnk")


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def win_shortcut_script(lnk: Path, cmd: list[str]) -> str:
    """PowerShell-Skript, das eine .lnk-Verknuepfung anlegt (WScript.Shell, ab Werk in jedem Windows)."""
    return ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _ps_quote(str(lnk)) + ");"
            "$s.TargetPath = " + _ps_quote(cmd[0]) + ";"
            "$s.Arguments = " + _ps_quote(_quote_win(cmd[1:])) + ";"
            "$s.WorkingDirectory = " + _ps_quote(str(Path.home())) + ";"
            "$s.Description = 'Control JBL headphones without the JBL app';"
            "$s.IconLocation = " + _ps_quote(str(icon_file("ico")) + ",0") + ";"
            "$s.Save()")


def install_menu_entry(plat: str | None = None, exe: str | None = None, run=subprocess.run) -> Path | None:
    """Linux: .desktop in ~/.local/share/applications, Windows: Verknuepfung im Startmenue,
    macOS: nichts (dort startet man per Terminal oder Autostart)."""
    cmd = launch_cmd(False, plat, exe)
    p = current(plat)
    if p == MAC:
        return None
    if p == WIN:
        lnk = _win_start_menu()
        lnk.parent.mkdir(parents=True, exist_ok=True)
        run(["powershell", "-NoProfile", "-NonInteractive", "-Command", win_shortcut_script(lnk, cmd)],
            check=True, capture_output=True)
        return lnk
    f = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "applications/jblcli-gui.desktop"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f"""[Desktop Entry]
Type=Application
Name=JBL Control
Name[de]=JBL Steuerung
Comment=Control JBL headphones without the JBL app (jblcli)
Comment[de]=JBL-Kopfhoerer ohne JBL-App steuern (jblcli)
Exec={_desktop_exec(cmd)}
Icon={icon_file("png")}
Terminal=false
Categories=AudioVideo;Audio;Settings;
""", encoding="utf-8")
    return f


# ---- Sprache ------------------------------------------------------------------------------------------
def windows_ui_language() -> str:
    """Anzeigesprache von Windows als 'de_DE' (leer, wenn nicht ermittelbar)."""
    try:
        import ctypes
        import locale
        lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()  # type: ignore[attr-defined]
        return locale.windows_locale.get(lcid, "")
    except (AttributeError, OSError):
        return ""


# ---- Benachrichtigung ---------------------------------------------------------------------------------
def notify_native(app_title: str, title: str, text: str, urgent: bool = False, plat: str | None = None) -> bool:
    """True, wenn das System selbst benachrichtigt hat. Windows: False -> Aufrufer nutzt die Tray-Meldung
    (Qt zeigt sie dort als normale Windows-Benachrichtigung)."""
    p = current(plat)
    try:
        if p == LINUX and shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "-a", app_title, "-i", "audio-headphones",
                              "-u", "critical" if urgent else "normal", title, text])
            return True
        if p == MAC:
            esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')  # noqa: E731
            subprocess.Popen(["osascript", "-e", f'display notification "{esc(text)}" with title "{esc(title)}"'])
            return True
    except OSError:
        pass
    return False


def set_windows_app_id() -> None:
    """Eigenes Taskleisten-Symbol/eigene Gruppe statt 'Python' (nur Windows, sonst nichts)."""
    if current() != WIN:
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("jblcli.gui")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass
