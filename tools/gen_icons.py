"""Erzeugt src/jblcli/icons/jblcli.{png,ico} aus derselben Zeichnung wie das Fenster-/Leisten-Symbol.

    uv run --with pillow python tools/gen_icons.py
"""
import io
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from jblcli.gui import icon_pixmap  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "src/jblcli/icons"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)     # Windows waehlt je nach Ansicht/Skalierung selbst


def png_bytes(size: int) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    icon_pixmap(size, True).save(buf, "PNG")
    return bytes(buf.data())


def main() -> None:
    QApplication.instance() or QApplication([])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "jblcli.png").write_bytes(png_bytes(256))
    # jede Groesse einzeln gezeichnet (statt eines herunterskalierten 256er-Bilds) -> scharf auch bei 16 px
    imgs = [Image.open(io.BytesIO(png_bytes(s))).convert("RGBA") for s in SIZES]
    imgs[-1].save(OUT / "jblcli.ico", format="ICO", sizes=[(s, s) for s in SIZES], append_images=imgs[:-1])
    print("geschrieben:", *sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
