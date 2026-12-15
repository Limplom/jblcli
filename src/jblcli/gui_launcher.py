"""Startpunkt der GUI mit klarer Meldung, falls die Oberflaeche (PySide6) nicht installiert ist."""
from __future__ import annotations

import sys

HINT = ("The GUI needs PySide6, which is not installed. Run in the jblcli folder:\n"
        "    uv sync --extra gui\n"
        "Die Oberflaeche braucht PySide6 (nicht installiert). Im Ordner jblcli ausfuehren:\n"
        "    uv sync --extra gui")


def _show(msg: str) -> None:
    print(msg, file=sys.stderr)
    if sys.platform.startswith("win") and (sys.stderr is None or not sys.stderr.isatty()):
        try:  # ohne Konsole (Startmenue) sieht man stderr nicht -> Windows-Meldungsfenster
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "jblcli", 0x30)  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    try:
        import PySide6  # noqa: F401
    except ImportError:
        if sys.stderr is None:          # pythonw: kein stderr
            sys.stderr = open("nul" if sys.platform.startswith("win") else "/dev/null", "w")
        _show(HINT)
        return 1
    from .gui import main as gui_main
    return gui_main(argv)


if __name__ == "__main__":
    sys.exit(main())
