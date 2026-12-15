"""Sprachen: Vollstaendigkeit, Begriffe aus der JBL-App, Umschalten zur Laufzeit."""
import os
import string

import pytest

from jblcli import i18n
from jblcli.i18n import t

# alle Schluessel, die der Code benutzt
APP_KEYS = ["not_connected", "connected", "connecting", "connect", "disconnect", "cancel", "scan", "scanning",
            "sound_modes", "off", "noise_cancelling", "ambient_aware", "talkthru", "tip_off", "tip_anc",
            "tip_ambient", "tip_talkthru", "equalizer", "custom_eq", "spatial", "music", "movie", "game",
            "lowvol_eq", "settings", "language", "exit"]


@pytest.mark.parametrize("lang", list(i18n.LANGUAGES))
def test_every_language_complete(lang):
    i18n.set_language(lang)
    app = i18n._app_strings()
    for k in APP_KEYS:
        assert k in app.get(lang, {}) or k in i18n.APP_GAPS.get(lang, {}), f"{lang}: {k} fehlt"
    for k, row in i18n.OWN.items():
        assert lang in row and row[lang].strip(), f"{lang}: {k} leer"
        # Platzhalter muessen in allen Sprachen gleich sein
        ph = {f for _, f, _, _ in string.Formatter().parse(row["en"]) if f}
        assert {f for _, f, _, _ in string.Formatter().parse(row[lang]) if f} == ph, f"{lang}: {k} Platzhalter"


def test_terms_come_from_jbl_app():
    i18n.set_language("de")
    assert t("spatial") == "Raumsound" and t("noise_cancelling") == "Geräuschunterdrückung"
    assert t("sound_modes") == "Umgebungsgeräusch-Kontrolle" and t("not_connected") == "Kein Gerät verbunden"
    assert t("lowvol_eq") == "Dynamischer EQ für geringe Lautstärke"
    i18n.set_language("fr")
    assert t("spatial") == "Son Spatial" and t("cancel") == "Annuler"
    i18n.set_language("ja")
    assert t("talkthru") == "トークスルー"


def test_fallback_and_format():
    i18n.set_language("tr")
    assert t("scan") == "Tara"                      # Luecke der JBL-App selbst gefuellt
    i18n.set_language("de")
    assert t("found_n", n=3) == "3 Gerät(e) gefunden"
    assert t("gibts_nicht") == "gibts_nicht"
    i18n.set_language("xx")
    assert i18n.language() == "en"


def test_system_language(monkeypatch):
    for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("LANG", "fr_FR.UTF-8")
    assert i18n.set_language("system") == "fr"
    monkeypatch.setenv("LANGUAGE", "ko:en")
    assert i18n.set_language(None) == "ko"


def test_gui_switches_language_live(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from jblcli import gui

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(gui, "CONFIG", tmp_path / "gui.json")

    class BE:
        want_connected = False
        def send(self, f): pass
        def scan(self): pass
        def connect(self, a=None): pass
        def disconnect(self): pass

    w = gui.Window(BE(), {})
    tray = gui.Tray(QApplication.instance(), w)
    w.language_changed = tray.retranslate
    assert w.sec_spatial.text() == "<b>Raumsound</b>" and tray.dev_menu.title() == "Gerät wechseln"
    w.lang_combo.setCurrentIndex(w.lang_combo.findData("en"))
    w._language_chosen(0)
    assert w.sec_spatial.text() == "<b>Spatial Sound</b>" and w.btn_conn.text() == "Connect"
    assert tray.dev_menu.title() == "Switch device" and tray.act_quit.text() == "Exit"
    assert w.anc_btns["ambient"].text() == "Ambient Aware"
    assert '"language": "en"' in (tmp_path / "gui.json").read_text()
    w.lang_combo.setCurrentIndex(w.lang_combo.findData("ja"))
    w._language_chosen(0)
    assert tray.anc_actions["talkthru"].text() == "トークスルー"
