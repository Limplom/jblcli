"""Uebersetzungen fuer die GUI aus der offiziellen App "JBL Headphones" ziehen.

Aufruf:  python tools/gen_i18n.py <jadx-Ausgabe>/resources/res
Ergebnis: src/jblcli/locales/app.json  {sprache: {jblcli-schluessel: text}}

Es werden nur kurze Bedienbegriffe uebernommen (Liste MAP unten), damit die Begriffe exakt wie in der
offiziellen App heissen. Alles, was die App nicht hat, steht in src/jblcli/i18n.py (OWN).
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# Sprachen, die JBL selbst uebersetzt hat (values-xx-rYY); Rest der APK stammt aus Google-Bibliotheken
LANG_DIRS = {
    "en": "values", "de": "values-de-rDE", "es": "values-es-rES", "fr": "values-fr-rFR",
    "it": "values-it-rIT", "ja": "values-ja-rJP", "ko": "values-ko-rKR", "nl": "values-nl-rNL",
    "pt": "values-pt-rPT", "ru": "values-ru-rRU", "tr": "values-tr-rTR", "zh": "values-zh-rCN",
}

# jblcli-Schluessel -> Schluessel in der JBL-App
MAP = {
    "not_connected": "no_dev_connectd",
    "connected": "connected",
    "connecting": "connecting",
    "connect": "connect",
    "disconnect": "disconnect_f_up",
    "cancel": "cancel",
    "scan": "scan",
    "scanning": "scanning",
    "sound_modes": "sound_modes",
    "off": "off_trans",
    "noise_cancelling": "noise_cancelling",
    "ambient_aware": "ambientAware",
    "talkthru": "talkthru",
    "tip_off": "tutorial_tips_zero",
    "tip_anc": "anc_explain",
    "tip_ambient": "aa_explain",
    "tip_talkthru": "tt_explain",
    "equalizer": "equalizer",
    "custom_eq": "custom_eq",
    "spatial": "spatial_3d",
    "music": "musi",
    "movie": "movi",
    "game": "gam",
    "lowvol_eq": "low_eq_compensation",
    "settings": "text_settings",
    "language": "language",
    "notification": "notification",
    "battery_low": "voice_prompts_battery_low_title",
    "connection_error": "connection_error",
    "exit": "exit",
}


def _norm(text: str) -> str:
    text = text.replace("\\'", "'").replace('\\"', '"')
    text = re.split(r"\\n|\n", text)[0].strip()            # nur erste Zeile
    text = re.split(r"(?<=[.。])\s+", text)[0]               # nur erster Satz
    if text.endswith((".", "。")) and not text.endswith("..."):
        text = text[:-1]
    cased = [c for c in text if c.upper() != c.lower()]          # nur Buchstaben mit Gross-/Kleinform
    if len(cased) > 3 and all(c.isupper() for c in cased):
        # ganz in Grossbuchstaben ("SCANNEN", "СКАНИРОВАНИЕ") -> normal; Abkuerzungen (EQ) bleiben
        text = " ".join(w if len(w) <= 3 else w[:1] + w[1:].lower() for w in text.split(" "))
    return text


def _load(path: Path) -> dict[str, str]:
    return {str(e.get("name")): "".join(e.itertext()) for e in ET.parse(path).getroot().iter("string")}


def main(res: str) -> int:
    resdir = Path(res)
    out: dict[str, dict[str, str]] = {}
    for lang, d in LANG_DIRS.items():
        src = _load(resdir / d / "strings.xml")
        out[lang] = {k: _norm(src[app]) for k, app in MAP.items() if app in src}
    target = Path(__file__).resolve().parents[1] / "src/jblcli/locales/app.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"_source": "JBL Headphones 5.38.2 (jbl.stc.com), res/values*/strings.xml",
                                  "strings": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for lang, s in out.items():
        miss = sorted(set(MAP) - set(s))
        print(f"{lang}: {len(s)}/{len(MAP)}" + (f"  fehlt: {', '.join(miss)}" if miss else ""))
    print(f"-> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
