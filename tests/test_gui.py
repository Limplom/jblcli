"""GUI-Rauchtest ohne Bildschirm (QT_QPA_PLATFORM=offscreen). Wird uebersprungen, wenn PySide6 fehlt."""
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from jblcli import gui  # noqa: E402
from jblcli.drivers import hp_bes as B  # noqa: E402


class FakeBackend:
    want_connected = False

    def __init__(self):
        self.sent = []

    def send(self, frame):
        self.sent.append(frame.encode())

    def connect(self):
        self.want_connected = True

    def disconnect(self):
        self.want_connected = False


@pytest.fixture(scope="module")
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


STATE = {"anc": "ambient", "battery": {"left": 80, "right": 80, "left_charging": False, "right_charging": True},
         "eq": {"index": 2, "preset": "vocal", "sample_rate": 48,
                "bands": [{"gain_db": g, "freq_hz": int(f), "type": 1, "q_raw": 10}
                          for g, f in zip(B.EQ_CURVES["vocal"], B.EQ_FREQS)]},
         "spatial": {"on": True, "mode": "film"}, "lowvol": True}


def test_window_shows_state_and_sends(app, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "CONFIG", tmp_path / "gui.json")
    be = FakeBackend()
    w = gui.Window(be, {})
    assert not w.anc_btns["anc"].isEnabled()                   # vor Verbindung gesperrt
    w.on_event("connected", {"address": "X", "name": "JBL Live 770NC", "pid": "20CE",
                             "model": "JBL Live 770NC", "verified": True})
    assert w.anc_btns["anc"].isEnabled()
    assert '"address": "X"' in (tmp_path / "gui.json").read_text()   # Adresse gemerkt
    w.on_event("state", STATE)
    assert w.anc_btns["ambient"].isChecked()
    assert w.eq_combo.currentData() == "vocal"
    assert w.sliders[1].value() == -6                          # -3.0 dB = -6 halbe Schritte
    assert w.spatial_combo.currentData() == "film"
    assert w.chk_lowvol.isChecked()
    assert "80 %" in w.lbl_bat.text() and "⚡" in w.lbl_bat.text()

    w.anc_btns["talkthru"].click()
    assert be.sent[-1] == B.set_anc("talkthru").encode()
    w.eq_combo.setCurrentIndex(w.eq_combo.findData("jazz"))
    w._eq_chosen(0)
    assert be.sent[-1] == B.set_eq_preset("jazz").encode()
    w.spatial_combo.setCurrentIndex(w.spatial_combo.findData("off"))
    w._spatial_chosen(0)
    assert be.sent[-1] == B.set_spatial(False).encode()
    w.sliders[0].setValue(12)                                   # +6 dB
    w._custom_changed()
    assert be.sent[-1][:6] == bytes.fromhex("aaa274000300")
    assert w.eq_combo.currentData() == "custom"

    w.on_event("disconnected", None)
    assert not w.anc_btns["anc"].isEnabled()


def test_tray_menu(app):
    be = FakeBackend()
    w = gui.Window(be, {})
    t = gui.Tray(app, w)
    t.on_event("connected", {"model": "JBL Live 770NC"})
    w.connected = True
    t.on_event("state", STATE)
    assert t.anc_actions["ambient"].isChecked() and t.eq_actions["vocal"].isChecked()
    assert "Akku 80 %" in t.icon.toolTip()
    t.anc_actions["anc"].trigger()
    assert be.sent[-1] == B.set_anc("anc").encode()
    t.eq_actions["bass"].trigger()
    assert be.sent[-1] == B.set_eq_preset("bass").encode()


def test_autostart_files(tmp_path, monkeypatch):
    """GUI-Haken -> Autostart des aktuellen Systems (alle drei Systeme einzeln: test_osplatform.py)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(gui.osplatform.Path, "home", staticmethod(lambda: tmp_path))
    if sys.platform.startswith("win"):
        pytest.skip("echte Registry nicht anfassen - Windows-Pfad simuliert in test_osplatform.py")
    gui.set_autostart(True)
    assert gui.autostart_enabled()
    files = [f for f in tmp_path.rglob("*") if f.is_file()]
    assert len(files) == 1 and "jblcli.gui" in files[0].read_text(encoding="utf-8")
    gui.set_autostart(False)
    assert not gui.autostart_enabled()


def test_icons_render(app):
    for c, m in ((False, None), (True, "anc"), (True, "ambient"), (True, "off")):
        assert not gui.make_icon(c, m).isNull()


def test_device_list_and_switch(app, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "CONFIG", tmp_path / "gui.json")
    calls = []

    class BE(FakeBackend):
        def connect(self, address=None):
            calls.append(address)
            self.want_connected = True

        def scan(self):
            calls.append("scan")

    be = BE()
    w = gui.Window(be, {})
    w.on_event("connected", {"address": "AA", "name": "JBL Live 770NC", "pid": "20CE", "model": "JBL Live 770NC",
                             "verified": True})
    w.on_event("devices", [{"address": "AA", "name": "JBL Live 770NC-LE", "rssi": -40},
                           {"address": "BB", "name": "JBL Tour One M2-LE", "rssi": -70}])
    assert w.dev_combo.count() == 2 and "(Verbunden)" in w.dev_combo.itemText(0)
    w.dev_combo.setCurrentIndex(1)
    w._device_chosen(1)
    assert calls[-1] == "BB"
    w.btn_scan.click()
    assert calls[-1] == "scan"
    t = gui.Tray(app, w)
    t.on_event("devices", [])                                  # Liste wird OHNE Oeffnen aktualisiert
    acts = [a for a in t.dev_menu.actions() if a.text()]
    assert [a.text().split(" ")[0] for a in acts] == ["JBL", "JBL", "Nach"]
    assert acts[0].isChecked()
    w.current_address = "AA"; w.connected = True
    acts[1].trigger()
    assert calls[-1] == "BB" and w.dev_combo.currentData() == "BB"
    acts[2].trigger()
    assert calls[-1] == "scan"
    # Position: direkt unter dem Geraetenamen
    top = [a for a in t.menu.actions() if not a.isSeparator()]
    assert top[1].menu() is t.dev_menu and top[1].text() == "Gerät wechseln"
    # ohne Geraete: Hinweis statt leerem Menue
    w.dev_combo.clear(); t.refresh_dev_menu()
    texts = [a.text() for a in t.dev_menu.actions() if a.text()]
    assert texts == ["(noch keine Geräte gefunden)", "Nach Geräten suchen"]


def test_battery_notification(app, tmp_path, monkeypatch):
    monkeypatch.setattr(gui, "CONFIG", tmp_path / "gui.json")
    sent = []
    monkeypatch.setattr(gui, "notify", lambda title, text, tray=None, urgent=False: sent.append((title, text, urgent)))
    w = gui.Window(FakeBackend(), {})
    w.on_event("connected", {"address": "AA", "name": "x", "pid": "20CE", "model": "JBL Live 770NC", "verified": True})

    def bat(lvl, ch=False):
        w.on_event("state", {"battery": {"left": lvl, "right": lvl, "left_charging": ch, "right_charging": ch}})

    for lvl in (30, 20, 19, 18):
        bat(lvl)
    assert len(sent) == 1 and "20 %" in sent[0][1] and sent[0][0] == "JBL Live 770NC" and not sent[0][2]
    bat(10)
    assert len(sent) == 2 and sent[1][2] is True
    bat(9, ch=True)
    bat(19)
    assert len(sent) == 3                                   # nach dem Laden wieder scharf
    w.chk_notify.click()                                     # abschalten
    assert w.cfg["notify_battery"] is False
    bat(40); bat(15)
    assert len(sent) == 3
