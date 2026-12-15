"""jblcli-gui - kleines Fenster + Symbol in der Leiste (Linux + macOS, Qt/PySide6).

Start:  uv sync --extra gui && uv run jblcli-gui      (oder: uv run jblcli gui)
Fenster schliessen = in die Leiste minimieren; Beenden ueber das Leisten-Menue.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import platform
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QSlider,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from . import i18n, osplatform
from .backend import Backend, battery_alert
from .i18n import cap, t
from .drivers import hp_bes as B

APP = "jblcli"
ANC_MODES = ("off", "anc", "ambient", "talkthru")
# EQ-Preset-Namen sind in der JBL-App in allen Sprachen gleich (englisch) -> nicht uebersetzt
EQ_LABELS = {"studio": "Studio", "bass": "Bass", "club": "Club", "extreme-bass": "Extreme Bass",
             "vocal": "Vocal", "jazz": "Jazz"}
SPATIAL_MODES = ("off", "musik", "film", "gaming")


def anc_label(mode: str) -> str:
    return {"off": t("off"), "anc": "ANC", "ambient": t("ambient_aware"), "talkthru": t("talkthru")}[mode]


def anc_tip(mode: str) -> str:
    return {"off": t("tip_off"), "anc": t("noise_cancelling"), "ambient": t("tip_ambient"),
            "talkthru": t("tip_talkthru")}[mode]


def spatial_label(key: str) -> str:
    return {"off": t("off"), "musik": t("music"), "film": t("movie"), "gaming": t("game")}[key]


# ---- Einstellungen / Autostart (Betriebssystem-Teil in osplatform.py) ---------------------------------
CONFIG = osplatform.config_dir() / "gui.json"
LOGFILE = osplatform.config_dir() / "jblcli-gui.log"
autostart_enabled = osplatform.autostart_enabled
set_autostart = osplatform.set_autostart
install_menu_entry = osplatform.install_menu_entry


def setup_logging() -> None:
    LOGFILE.parent.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(LOGFILE, maxBytes=512_000, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)
    logging.getLogger("bleak").setLevel(logging.INFO)


# ---- Systembenachrichtigung ---------------------------------------------------------------------------
def notify(title: str, text: str, tray: "QSystemTrayIcon | None" = None, urgent: bool = False) -> None:
    """Linux notify-send, macOS Mitteilungszentrale, Windows (und sonst) ueber das Tray-Symbol."""
    if osplatform.notify_native(t("app_title"), title, text, urgent):
        return
    if tray is not None:
        tray.showMessage(title, text, QSystemTrayIcon.Warning if urgent else QSystemTrayIcon.Information, 8000)


def load_config() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_config(cfg: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, indent=1), encoding="utf-8")


# ---- Symbol (gezeichnet, keine Bilddateien noetig) ---------------------------------------------------
def icon_pixmap(size: int = 64, connected: bool = True, mode: str | None = None) -> QPixmap:
    """Kopfhoerer-Symbol in beliebiger Groesse (auf 64x64 entworfen und skaliert). Dieselbe Zeichnung ist
    als Datei in jblcli/icons/ (Startmenue/App-Menue) - neu erzeugen mit tools/gen_icons.py."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    col = QColor("#ff6a00") if connected else QColor("#8a8a8a")
    pen = p.pen()
    pen.setColor(col)
    pen.setWidth(7)
    p.setPen(pen)
    p.drawArc(12, 8, 40, 44, 0, 180 * 16)              # Buegel
    p.setPen(Qt.NoPen)
    p.setBrush(col)
    p.drawRoundedRect(6, 30, 14, 24, 5, 5)             # Muscheln
    p.drawRoundedRect(44, 30, 14, 24, 5, 5)
    if connected and mode:
        letter = {"anc": "A", "ambient": "U", "talkthru": "T", "off": "–"}.get(mode, "")
        p.setPen(QColor("white") if mode != "off" else QColor("#dddddd"))
        f = QFont()
        f.setBold(True)
        f.setPixelSize(22)
        p.setFont(f)
        p.drawText(QRect(0, 18, 64, 46), Qt.AlignHCenter | Qt.AlignVCenter, letter)
    p.end()
    return pm


def make_icon(connected: bool, mode: str | None = None) -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):        # scharf in Taskleiste, Alt+Tab und Fenstertitel
        icon.addPixmap(icon_pixmap(size, connected, mode))
    return icon


# ---- Bruecke Backend-Thread -> Qt-Thread --------------------------------------------------------------
class Bridge(QObject):
    event = Signal(str, object)


class Window(QWidget):
    def __init__(self, backend: Backend, cfg: dict):
        super().__init__()
        self.backend, self.cfg = backend, cfg
        self.state: dict = {}
        self.connected = False
        self.current_address: str | None = None
        self.tray_icon: QSystemTrayIcon | None = None
        self._bat_last: int | None = None
        self._quitting = False
        self._model: str | None = None
        self._verified = True
        self.setWindowIcon(make_icon(True))
        self.setMinimumWidth(380)
        self._build()
        self._set_enabled(False)

    # -- Aufbau --
    def _build(self) -> None:
        root = QVBoxLayout(self)

        head = QHBoxLayout()
        self.lbl_dev = QLabel()
        self.lbl_bat = QLabel("")
        head.addWidget(self.lbl_dev, 1)
        head.addWidget(self.lbl_bat)
        root.addLayout(head)

        devrow = QHBoxLayout()
        self.dev_combo = QComboBox()
        self.dev_combo.activated.connect(self._device_chosen)
        self.btn_scan = QPushButton()
        self.btn_scan.clicked.connect(lambda: self.backend.scan())
        devrow.addWidget(self.dev_combo, 1)
        devrow.addWidget(self.btn_scan)
        root.addLayout(devrow)

        self.sec_anc = self._section()
        root.addWidget(self.sec_anc)
        anc_row = QHBoxLayout()
        self.anc_group = QButtonGroup(self)
        self.anc_group.setExclusive(True)
        self.anc_btns: dict[str, QPushButton] = {}
        for mode in ANC_MODES:
            b = QPushButton()
            b.setCheckable(True)
            b.setMinimumHeight(38)
            b.setStyleSheet("QPushButton { padding: 0 6px; } QPushButton:checked { background-color: #ff6a00;"
                            " color: white; font-weight: bold; border-radius: 6px; }")
            b.clicked.connect(lambda _=False, m=mode: self.set_anc(m))
            self.anc_group.addButton(b)
            self.anc_btns[mode] = b
            anc_row.addWidget(b)
        root.addLayout(anc_row)

        self.sec_eq = self._section()
        root.addWidget(self.sec_eq)
        self.eq_combo = QComboBox()
        for key, label in EQ_LABELS.items():
            self.eq_combo.addItem(label, key)
        self.eq_combo.addItem("", "custom")
        self.eq_combo.activated.connect(self._eq_chosen)
        root.addWidget(self.eq_combo)

        self.eq_frame = QFrame()
        grid = QGridLayout(self.eq_frame)
        grid.setContentsMargins(0, 0, 0, 0)
        self.sliders: list[QSlider] = []
        self.slider_lbls: list[QLabel] = []
        for i, fc in enumerate(B.EQ_FREQS):
            sl = QSlider(Qt.Vertical)
            sl.setRange(-12, 12)                       # halbe dB-Schritte: -6.0 … +6.0
            sl.setMinimumHeight(110)
            sl.valueChanged.connect(lambda v, i=i: self.slider_lbls[i].setText(f"{v / 2:+g}"))
            sl.sliderReleased.connect(self._custom_changed)
            val = QLabel("0")
            val.setAlignment(Qt.AlignCenter)
            f = QLabel(f"{int(fc)}" if fc < 1000 else f"{int(fc / 1000)}k")
            f.setAlignment(Qt.AlignCenter)
            grid.addWidget(val, 0, i)
            grid.addWidget(sl, 1, i, Qt.AlignHCenter)
            grid.addWidget(f, 2, i)
            self.sliders.append(sl)
            self.slider_lbls.append(val)
        root.addWidget(self.eq_frame)
        unit = QLabel("dB")
        unit.setStyleSheet("color: gray")
        unit.setAlignment(Qt.AlignRight)
        root.addWidget(unit)

        self.sec_spatial = self._section()
        root.addWidget(self.sec_spatial)
        self.spatial_combo = QComboBox()
        for key in SPATIAL_MODES:
            self.spatial_combo.addItem("", key)
        self.spatial_combo.activated.connect(self._spatial_chosen)
        root.addWidget(self.spatial_combo)

        self.chk_lowvol = QCheckBox()
        self.chk_lowvol.clicked.connect(lambda on: self.backend.send(B.set_lowvol_eq(on)))
        root.addWidget(self.chk_lowvol)

        self.sec_prog = self._section()
        root.addWidget(self.sec_prog)
        langrow = QHBoxLayout()
        self.lbl_lang = QLabel()
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("", "system")
        for code, name in i18n.LANGUAGES.items():
            self.lang_combo.addItem(name, code)
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(self.cfg.get("language", "system"))))
        self.lang_combo.activated.connect(self._language_chosen)
        langrow.addWidget(self.lbl_lang)
        langrow.addWidget(self.lang_combo, 1)
        root.addLayout(langrow)
        self.chk_notify = QCheckBox()
        self.chk_notify.setChecked(self.cfg.get("notify_battery", True))
        self.chk_notify.clicked.connect(self._toggle_notify)
        root.addWidget(self.chk_notify)
        self.chk_auto = QCheckBox()
        self.chk_auto.setChecked(autostart_enabled())
        self.chk_auto.clicked.connect(self._toggle_autostart)
        root.addWidget(self.chk_auto)

        bottom = QHBoxLayout()
        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet("color: gray")
        self.lbl_status.setWordWrap(True)
        self.btn_conn = QPushButton()
        self.btn_conn.clicked.connect(self._toggle_connection)
        bottom.addWidget(self.lbl_status, 1)
        bottom.addWidget(self.btn_conn)
        root.addLayout(bottom)
        self.retranslate()

    def retranslate(self) -> None:
        """Alle Beschriftungen in der aktiven Sprache setzen (auch beim Umschalten zur Laufzeit)."""
        self.setWindowTitle(t("app_title"))
        self._show_device_label()
        self.dev_combo.setPlaceholderText(t("choose_device"))
        self.dev_combo.setToolTip(t("devices_tooltip"))
        self.btn_scan.setText(cap(t("scan")))
        self.btn_scan.setToolTip(t("scan_tooltip"))
        self.sec_anc.setText(f"<b>{t('sound_modes')}</b>")
        for mode, b in self.anc_btns.items():
            b.setText(anc_label(mode))
            b.setToolTip(anc_tip(mode))
            # Platz fuer den Text + Rand; fett (ausgewaehlt) ist breiter als normal
            bold = b.font()
            bold.setBold(True)
            b.setMinimumWidth(QFontMetrics(bold).horizontalAdvance(b.text()) + 22)
        self.sec_eq.setText(f"<b>{t('equalizer')}</b>")
        self.eq_combo.setItemText(self.eq_combo.findData("custom"), t("custom_eq"))
        self.sec_spatial.setText(f"<b>{t('spatial')}</b>")
        for i in range(self.spatial_combo.count()):
            self.spatial_combo.setItemText(i, spatial_label(self.spatial_combo.itemData(i)))
        self.chk_lowvol.setText(t("lowvol_eq"))
        self.sec_prog.setText(f"<b>{t('settings')}</b>")
        self.lbl_lang.setText(t("language") + ":")
        self.lang_combo.setItemText(0, t("lang_system"))
        self.chk_notify.setText(t("notify_battery"))
        self.chk_auto.setText(t("autostart"))
        self._show_conn_button()
        if self.state:
            self._show_state(notify_ok=False)

    def _show_device_label(self) -> None:
        if self.connected and self._model:
            tag = "" if self._verified else f" ({t('unverified')})"
            self.lbl_dev.setText(f"<b>{self._model}</b>{tag}")
        else:
            self.lbl_dev.setText(f"<b>{t('not_connected')}</b>")

    def _show_conn_button(self) -> None:
        if self.connected:
            self.btn_conn.setText(t("disconnect"))
        elif self.backend.want_connected:
            self.btn_conn.setText(t("cancel"))
        else:
            self.btn_conn.setText(cap(t("connect")))

    def _language_chosen(self, _idx: int) -> None:
        code = self.lang_combo.currentData()
        self.cfg["language"] = code
        save_config(self.cfg)
        i18n.set_language(code)
        self.retranslate()
        self.language_changed()

    def language_changed(self) -> None:
        """Wird in main() mit der Leiste verbunden."""

    @staticmethod
    def _section() -> QLabel:
        lbl = QLabel()
        lbl.setContentsMargins(0, 8, 0, 0)
        return lbl

    def _set_enabled(self, on: bool) -> None:
        for w in (*self.anc_btns.values(), self.eq_combo, self.eq_frame, self.spatial_combo, self.chk_lowvol):
            w.setEnabled(on)

    # -- Aktionen --
    def set_anc(self, mode: str) -> None:
        self.backend.send(B.set_anc(mode))

    def set_eq(self, preset: str) -> None:
        self.backend.send(B.set_eq_preset(preset))

    def set_spatial(self, key: str) -> None:
        self.backend.send(B.set_spatial(False) if key == "off" else B.set_spatial(True, key))

    def _eq_chosen(self, _idx: int) -> None:
        key = self.eq_combo.currentData()
        if key != "custom":
            self.set_eq(key)
        # "Eigene Kurve": erst beim Loslassen eines Reglers senden

    def _custom_changed(self) -> None:
        gains = [s.value() / 2 for s in self.sliders]
        self.eq_combo.setCurrentIndex(self.eq_combo.findData("custom"))
        self.backend.send(B.set_eq_curve(0, gains))

    def _spatial_chosen(self, _idx: int) -> None:
        self.set_spatial(self.spatial_combo.currentData())

    def _toggle_notify(self, on: bool) -> None:
        self.cfg["notify_battery"] = bool(on)
        save_config(self.cfg)

    def _device_chosen(self, _idx: int) -> None:
        self.switch_device(self.dev_combo.currentData())

    def switch_device(self, addr: str | None) -> None:
        if not addr or (addr == self.current_address and self.connected):
            return
        self.lbl_status.setText(t("switching"))
        i = self.dev_combo.findData(addr)
        if i >= 0:
            self.dev_combo.blockSignals(True)
            self.dev_combo.setCurrentIndex(i)
            self.dev_combo.blockSignals(False)
        self.backend.connect(addr)
        self.btn_conn.setText(t("cancel"))

    def _toggle_autostart(self, on: bool) -> None:
        try:
            set_autostart(on)
        except OSError as e:
            QMessageBox.warning(self, t("app_title"), t("autostart_error", err=e))
        self.chk_auto.setChecked(autostart_enabled())

    def _toggle_connection(self) -> None:
        if self.backend.want_connected:
            self.backend.disconnect()
        else:
            self.backend.connect()
        self._show_conn_button()

    # -- Ereignisse vom Backend --
    def on_event(self, kind: str, data: object) -> None:
        if kind == "status":
            self.lbl_status.setText(str(data))
        elif kind == "error":
            self.lbl_status.setText(f"⚠ {data}")
        elif kind == "connected":
            d = data  # type: ignore[assignment]
            self.connected = True
            self._model, self._verified = d["model"], d["verified"]
            self._show_device_label()
            self.lbl_status.setText(t("connected"))
            self._show_conn_button()
            self.cfg["address"], self.cfg["name"] = d["address"], d["name"]
            save_config(self.cfg)
            self.current_address = d["address"]
            self._bat_last = None
            self._set_enabled(True)
            self._select_device(d["address"], d.get("name"))
        elif kind == "devices":
            self._fill_devices(data)  # type: ignore[arg-type]
        elif kind == "disconnected":
            self.connected = False
            self.current_address = None
            self._show_device_label()
            self.lbl_bat.setText("")
            self._set_enabled(False)
            self._show_conn_button()
        elif kind == "state":
            self.state = dict(data)  # type: ignore[arg-type]
            self._show_state()

    def _fill_devices(self, devs: list[dict]) -> None:
        self.dev_combo.blockSignals(True)
        self.dev_combo.clear()
        for d in devs:
            extra = f" ({t('connected')})" if d["address"] == self.current_address else ""
            sig = f"  {d['rssi']} dBm" if d.get("rssi") is not None else ""
            self.dev_combo.addItem(f"{d['name'] or '?'}{extra}{sig}", d["address"])
        if self.current_address:
            i = self.dev_combo.findData(self.current_address)
            self.dev_combo.setCurrentIndex(i)
        self.dev_combo.blockSignals(False)

    def _select_device(self, addr: str, name: str | None) -> None:
        if self.dev_combo.findData(addr) < 0:
            self.dev_combo.addItem(f"{name or addr} ({t('connected')})", addr)
        self.dev_combo.blockSignals(True)
        self.dev_combo.setCurrentIndex(self.dev_combo.findData(addr))
        self.dev_combo.blockSignals(False)

    def _show_state(self, notify_ok: bool = True) -> None:
        s = self.state
        if bat := s.get("battery"):
            lvl = min(bat["left"], bat["right"])
            charging = bat["left_charging"] or bat["right_charging"]
            charge = " ⚡" if charging else ""
            self.lbl_bat.setText(f"🔋 {lvl} %{charge}")
            if notify_ok:
                msg, self._bat_last = battery_alert(lvl, charging, self._bat_last)
                if msg and self.cfg.get("notify_battery", True):
                    notify(self._model or "JBL", msg, self.tray_icon, urgent=lvl <= 10)
        if (mode := s.get("anc")) in self.anc_btns:
            self.anc_btns[mode].setChecked(True)
        if eq := s.get("eq"):
            gains = [b["gain_db"] for b in eq["bands"]]
            preset = eq.get("preset")
            idx = self.eq_combo.findData(preset if preset in EQ_LABELS else "custom")
            self.eq_combo.setCurrentIndex(idx)
            for sl, g in zip(self.sliders, gains):
                sl.blockSignals(True)
                sl.setValue(round(g * 2))
                sl.blockSignals(False)
            for lbl, g in zip(self.slider_lbls, gains):
                lbl.setText(f"{g:+g}")
        if (sp := s.get("spatial")) is not None:
            self.spatial_combo.setCurrentIndex(self.spatial_combo.findData(sp["mode"] if sp["on"] else "off"))
        if (lv := s.get("lowvol")) is not None:
            self.chk_lowvol.setChecked(bool(lv))

    # Fenster schliessen = in die Leiste
    def closeEvent(self, ev) -> None:  # noqa: N802 (Qt-Name)
        if not self._quitting and QSystemTrayIcon.isSystemTrayAvailable():
            ev.ignore()
            self.hide()
        else:
            ev.accept()


class Tray:
    def __init__(self, app: QApplication, win: Window):
        self.win = win
        self.icon = QSystemTrayIcon(make_icon(False), app)
        m = QMenu()
        self.lbl = QAction("", m)
        self.lbl.setEnabled(False)
        m.addAction(self.lbl)
        # Untermenue wird bei jeder Aenderung der Geraeteliste neu gefuellt - NICHT erst beim Oeffnen
        # (aboutToShow kommt unter Ubuntu/AppIndicator ueber DBusMenu nicht zuverlaessig an).
        self.dev_menu = m.addMenu("")
        m.addSeparator()

        self.anc_actions: dict[str, QAction] = {}
        g = QActionGroup(m)
        for mode in ("anc", "ambient", "talkthru", "off"):
            a = QAction("", m, checkable=True)
            a.triggered.connect(lambda _=False, md=mode: win.set_anc(md))
            g.addAction(a)
            m.addAction(a)
            self.anc_actions[mode] = a
        m.addSeparator()

        self.eq_menu = m.addMenu("")
        self.eq_actions: dict[str, QAction] = {}
        g2 = QActionGroup(self.eq_menu)
        for key, label in EQ_LABELS.items():
            a = QAction(label, self.eq_menu, checkable=True)
            a.triggered.connect(lambda _=False, k=key: win.set_eq(k))
            g2.addAction(a)
            self.eq_menu.addAction(a)
            self.eq_actions[key] = a
        self.sp_menu = m.addMenu("")
        self.sp_actions: dict[str, QAction] = {}
        g3 = QActionGroup(self.sp_menu)
        for key in SPATIAL_MODES:
            a = QAction("", self.sp_menu, checkable=True)
            a.triggered.connect(lambda _=False, k=key: win.set_spatial(k))
            g3.addAction(a)
            self.sp_menu.addAction(a)
            self.sp_actions[key] = a
        self.control_actions = [*self.anc_actions.values(), self.eq_menu.menuAction(), self.sp_menu.menuAction()]
        m.addSeparator()
        self.act_show = QAction("", m)
        self.act_show.triggered.connect(self.show_window)
        m.addAction(self.act_show)
        self.act_quit = QAction("", m)
        self.act_quit.triggered.connect(self.quit)
        m.addAction(self.act_quit)
        self.menu = m
        self.icon.setContextMenu(m)
        self.icon.activated.connect(self._activated)
        self._enable(False)
        self._last_state: dict = {}
        self.retranslate()
        self.icon.show()

    def retranslate(self) -> None:
        self.lbl.setText(self.win._model if self.win.connected and self.win._model else t("not_connected"))
        self.dev_menu.setTitle(t("switch_device"))
        for mode, a in self.anc_actions.items():
            a.setText(anc_label(mode))
        self.eq_menu.setTitle(t("equalizer"))
        self.sp_menu.setTitle(t("spatial"))
        for key, a in self.sp_actions.items():
            a.setText(spatial_label(key))
        self.act_show.setText(t("open_window"))
        self.act_quit.setText(t("exit"))
        self.refresh_dev_menu()
        self._update_tooltip()

    def _update_tooltip(self) -> None:
        if not self.win.connected:
            self.icon.setToolTip(f"{t('app_title')} – {t('not_connected')}")
            return
        st = self._last_state
        mode = st.get("anc")
        tip = f"{self.win._model or 'JBL'} – {anc_label(mode) if mode in ANC_MODES else '?'}"
        if bat := st.get("battery"):
            tip += f", {t('battery')} {min(bat['left'], bat['right'])} %"
        self.icon.setToolTip(tip)

    def refresh_dev_menu(self) -> None:
        m = self.dev_menu
        for a in m.actions():
            m.removeAction(a)
            a.deleteLater()
        combo = self.win.dev_combo
        for i in range(combo.count()):
            addr = combo.itemData(i)
            a = QAction(combo.itemText(i), m, checkable=True)
            a.setChecked(addr == self.win.current_address)
            a.triggered.connect(lambda _=False, ad=addr: self.win.switch_device(ad))
            m.addAction(a)
        if combo.count():
            m.addSeparator()
        else:
            hint = QAction(t("no_devices_found"), m)
            hint.setEnabled(False)
            m.addAction(hint)
        sa = QAction(t("search_devices"), m)
        sa.triggered.connect(lambda: self.win.backend.scan())
        m.addAction(sa)

    def _enable(self, on: bool) -> None:
        for a in self.control_actions:
            a.setEnabled(on)

    def _activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:  # Linksklick (GNOME zeigt oft direkt das Menue)
            if self.win.isVisible():
                self.win.hide()
            else:
                self.show_window()

    def show_window(self) -> None:
        self.win.show()
        self.win.raise_()
        self.win.activateWindow()

    def quit(self) -> None:
        self.win._quitting = True
        QApplication.instance().quit()

    def on_event(self, kind: str, data: object) -> None:
        if kind in ("devices", "connected", "disconnected"):
            self.refresh_dev_menu()
        if kind == "connected":
            self.lbl.setText(f"{data['model']}")  # type: ignore[index]
            self._enable(True)
            self._update_tooltip()
        elif kind == "disconnected":
            self.lbl.setText(t("not_connected"))
            self._enable(False)
            self._last_state = {}
            self.icon.setIcon(make_icon(False))
            self._update_tooltip()
        elif kind == "state":
            st = data  # type: ignore[assignment]
            self._last_state = dict(st)
            mode = st.get("anc")
            if mode in self.anc_actions:
                self.anc_actions[mode].setChecked(True)
            if (eq := st.get("eq")) and eq.get("preset") in self.eq_actions:
                self.eq_actions[eq["preset"]].setChecked(True)
            if (sp := st.get("spatial")) is not None:
                self.sp_actions[sp["mode"] if sp["on"] else "off"].setChecked(True)
            self.icon.setIcon(make_icon(self.win.connected, mode))
            self._update_tooltip()
        elif kind == "error":
            self.icon.setToolTip(f"{t('app_title')} – {data}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--install-menu" in argv:
        p = install_menu_entry()
        print(f"Startmenue-Eintrag: {p}" if p else "macOS: nicht noetig (Start per Terminal oder Autostart)")
        return 0
    minimized = "--minimized" in argv
    setup_logging()
    logging.getLogger("jblcli.gui").info("Start (%s, Python %s)", platform.platform(), platform.python_version())

    cfg = load_config()
    i18n.set_language(cfg.get("language", "system"))
    osplatform.set_windows_app_id()
    app = QApplication(sys.argv[:1])
    app.setApplicationName(t("app_title"))
    app.setWindowIcon(make_icon(True))
    app.setDesktopFileName("jblcli-gui")
    app.setQuitOnLastWindowClosed(False)

    bridge = Bridge()
    backend = Backend(bridge.event.emit, address=cfg.get("address"), name_hint=cfg.get("name"))
    win = Window(backend, cfg)
    tray = Tray(app, win) if QSystemTrayIcon.isSystemTrayAvailable() else None
    if tray:
        win.tray_icon = tray.icon
        win.language_changed = tray.retranslate  # type: ignore[method-assign]
    bridge.event.connect(win.on_event)          # Qt stellt die Signale im GUI-Thread zu
    if tray:
        bridge.event.connect(tray.on_event)
    else:
        app.setQuitOnLastWindowClosed(True)
        if platform.system() == "Linux":
            win.lbl_status.setText(t("no_tray_hint"))

    if not minimized or tray is None:
        win.show()
    backend.start()
    QTimer.singleShot(0, win._toggle_connection)   # gleich verbinden
    app.aboutToQuit.connect(backend.shutdown)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
