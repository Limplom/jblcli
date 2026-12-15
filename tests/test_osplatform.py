"""Betriebssystem-Teil fuer Linux, macOS UND Windows - laeuft auf jedem System (Windows-Registry simuliert)."""
import sys
import types
from pathlib import Path

import pytest

from jblcli import i18n, osplatform as osp


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(osp.Path, "home", staticmethod(lambda: tmp_path))
    for v in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "APPDATA"):
        monkeypatch.delenv(v, raising=False)
    return tmp_path


class FakeWinreg(types.SimpleNamespace):
    """Minimaler Ersatz fuer das winreg-Modul (nur HKCU\\...\\Run)."""
    HKEY_CURRENT_USER = "HKCU"
    REG_SZ = 1

    def __init__(self):
        super().__init__(store={})

    class _Key:
        def __init__(self, reg, path):
            self.reg, self.path = reg, path
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def OpenKey(self, root, path):
        return self._Key(self, path)

    CreateKey = OpenKey

    def QueryValueEx(self, key, name):
        if name not in self.store:
            raise FileNotFoundError(name)
        return self.store[name], self.REG_SZ

    def SetValueEx(self, key, name, _res, typ, value):
        assert key.path == r"Software\Microsoft\Windows\CurrentVersion\Run" and typ == self.REG_SZ
        self.store[name] = value

    def DeleteValue(self, key, name):
        if name not in self.store:
            raise FileNotFoundError(name)
        del self.store[name]


def test_platform_names():
    assert osp.current("win32") == osp.WIN and osp.current("darwin") == osp.MAC
    assert osp.current("linux") == osp.LINUX and osp.current("freebsd14") == osp.LINUX


def test_config_dirs(home, monkeypatch):
    assert osp.config_dir("linux") == home / ".config/jblcli"
    assert osp.config_dir("darwin") == home / "Library/Application Support/jblcli"
    assert osp.config_dir("win32") == home / "AppData/Roaming/jblcli"
    monkeypatch.setenv("APPDATA", str(home / "Roam"))
    assert osp.config_dir("win32") == home / "Roam/jblcli"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "xdg"))
    assert osp.config_dir("linux") == home / "xdg/jblcli"


def test_windows_uses_pythonw():
    cmd = osp.launch_cmd(True, "win32", r"C:\Users\Max Mustermann\jblcli\.venv\Scripts\python.exe")
    assert cmd[0].endswith("pythonw.exe") and cmd[1:] == ["-m", "jblcli.gui_launcher", "--minimized"]
    assert osp.launch_cmd(False, "linux", "/usr/bin/python3") == ["/usr/bin/python3", "-m", "jblcli.gui_launcher"]


def test_autostart_windows_registry(home, monkeypatch):
    reg = FakeWinreg()
    monkeypatch.setattr(osp, "_winreg", lambda: reg)
    exe = r"C:\Users\Max Mustermann\jblcli\.venv\Scripts\python.exe"
    assert not osp.autostart_enabled("win32")
    osp.set_autostart(True, "win32", exe)
    assert osp.autostart_enabled("win32")
    val = reg.store["jblcli-gui"]
    # Pfad mit Leerzeichen muss in Anfuehrungszeichen stehen, sonst startet Windows "C:\Users\Max"
    assert val.startswith('"C:\\Users\\Max Mustermann\\') and "pythonw.exe\" -m jblcli.gui_launcher --minimized" in val
    osp.set_autostart(False, "win32", exe)
    assert not osp.autostart_enabled("win32")
    osp.set_autostart(False, "win32", exe)          # zweimal aus: kein Fehler
    assert not list(home.rglob("*.desktop"))         # keine Linux-Datei unter Windows


def test_autostart_linux_and_mac(home):
    osp.set_autostart(True, "linux", "/opt/py/bin/python")
    f = home / ".config/autostart/jblcli-gui.desktop"
    assert "Exec=/opt/py/bin/python -m jblcli.gui_launcher --minimized" in f.read_text(encoding="utf-8")
    assert osp.autostart_enabled("linux")
    osp.set_autostart(True, "darwin", "/Users/a b/py")
    pl = (home / "Library/LaunchAgents/io.github.jblcli.gui.plist").read_text(encoding="utf-8")
    assert "<string>/Users/a b/py</string><string>-m</string>" in pl and "RunAtLoad" in pl
    osp.set_autostart(False, "linux")
    osp.set_autostart(False, "darwin")
    assert not osp.autostart_enabled("linux") and not osp.autostart_enabled("darwin")


def test_start_menu_windows(home):
    calls = []
    lnk = osp.install_menu_entry("win32", r"C:\Py 3\python.exe", run=lambda cmd, **kw: calls.append(cmd))
    assert lnk == home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs/JBL Control.lnk"
    ps = calls[0]
    assert ps[0] == "powershell" and "-Command" in ps
    script = ps[-1]
    assert "TargetPath = 'C:\\Py 3\\pythonw.exe'" in script and "Arguments = '-m jblcli.gui_launcher'" in script


def test_shortcut_script_escapes_quotes():
    s = osp.win_shortcut_script(Path("C:/x/JBL Control.lnk"), [r"C:\O'Brien\pythonw.exe", "-m", "jblcli.gui"])
    assert "TargetPath = 'C:\\O''Brien\\pythonw.exe'" in s


def test_start_menu_linux_and_mac(home):
    f = osp.install_menu_entry("linux", "/usr/bin/python3")
    assert f.name == "jblcli-gui.desktop" and "Exec=/usr/bin/python3 -m jblcli.gui_launcher" in f.read_text(encoding="utf-8")
    assert osp.install_menu_entry("darwin", "/usr/bin/python3") is None


def test_windows_system_language(monkeypatch):
    for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(osp, "windows_ui_language", lambda: "ja_JP")
    monkeypatch.setattr(i18n.locale, "getlocale", lambda: ("English_United States", "1252"))
    assert i18n.system_language() == "ja"
    monkeypatch.setattr(osp, "windows_ui_language", lambda: "")
    assert i18n.system_language() == "en"        # "English_United States" -> en


def test_notify_windows_falls_back_to_tray():
    assert osp.notify_native("JBL", "t", "x", plat="win32") is False


def test_windows_helpers_harmless_elsewhere():
    if sys.platform.startswith("win"):
        pytest.skip()
    assert osp.windows_ui_language() == ""
    osp.set_windows_app_id()          # tut ausserhalb von Windows nichts


def test_icons_shipped_and_used(home):
    ico, png = osp.icon_file("ico"), osp.icon_file("png")
    assert ico.read_bytes()[:4] == b"\x00\x00\x01\x00"          # ICO-Kopf
    assert int.from_bytes(ico.read_bytes()[4:6], "little") >= 5   # mehrere Groessen (16 … 256)
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    s = osp.win_shortcut_script(home / "JBL Control.lnk", ["C:/py/pythonw.exe", "-m", "jblcli.gui"])
    assert f"IconLocation = '{ico},0'" in s
    f = osp.install_menu_entry("linux", "/usr/bin/python3")
    assert f"Icon={png}" in f.read_text(encoding="utf-8")


def test_gui_launcher_without_pyside(monkeypatch, capsys):
    import builtins
    from jblcli import gui_launcher

    real = builtins.__import__

    def fake(name, *a, **kw):
        if name == "PySide6":
            raise ImportError("no PySide6")
        return real(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", fake)
    monkeypatch.setattr(sys, "platform", "linux")
    assert gui_launcher.main([]) == 1
    assert "uv sync --extra gui" in capsys.readouterr().err
