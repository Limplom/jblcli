"""jblcli - JBL-Kopfhoerer und -Lautsprecher ohne JBL-App steuern (Linux, Windows, macOS).

Beispiele:
  jblcli models --search live            Katalog durchsuchen (offline)
  jblcli frame anc talkthru              Bytes zeigen, nichts senden (offline)
  jblcli frame eq club
  jblcli scan                            JBL-Geraete in der Naehe
  jblcli -a <ADRESSE> status             Modell, Akku, Geraeuschmodus, EQ, Raumsound
  jblcli -a <ADRESSE> anc ambient        Geraeuschmodus setzen (off|anc|ambient|talkthru)
  jblcli -a <ADRESSE> eq vocal           EQ-Preset setzen
  jblcli -a <ADRESSE> eq --custom 3,2,1,0,0,0,0,1,2,3   eigene 10-Band-Kurve (dB, -6..6)
  jblcli -a <ADRESSE> spatial film       Raumsound (off|musik|film|gaming)
  jblcli -a <ADRESSE> lowvol on          Dynamischer EQ fuer geringe Lautstaerke
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from . import catalog
from .drivers import hp_bes as B
from .frames import Frame

__version__ = "0.6.1"

STATUS_TXT = {catalog.VERIFIED: "geprueft", catalog.SAME_FAMILY: "gleiche Familie, ungeprueft",
              catalog.UNSUPPORTED: "kein Treiber"}


def _print_models(a) -> int:
    ms = catalog.all_models()
    if a.family:
        ms = [m for m in ms if m.family == a.family]
    if a.search:
        ms = [m for m in ms if a.search.lower() in (m.name or "").lower()]
    for m in ms:
        print(f"{m.pid}  {m.kind:10} {m.family:14} {STATUS_TXT[m.status]:28} {m.name}")
    print(f"-- {len(ms)} Eintraege", file=sys.stderr)
    return 0


def _parse_custom(s: str) -> list[float]:
    try:
        vals = [float(x) for x in s.split(",")]
    except ValueError:
        raise SystemExit("--custom erwartet 10 Zahlen, z. B. 3,2,1,0,0,0,0,1,2,3")
    return vals


def _write_frame(a) -> Frame:
    """Baut den Schreibbefehl fuer anc/eq/spatial/lowvol aus den CLI-Argumenten."""
    if a.cmd == "anc":
        return B.set_anc(a.value)
    if a.cmd == "eq":
        if a.custom:
            return B.set_eq_curve(0, _parse_custom(a.custom))  # Index 0 = eigene Kurve (OFFEN: App-Index pruefen)
        return B.set_eq_preset(a.value)
    if a.cmd == "spatial":
        return B.set_spatial(False) if a.value == "off" else B.set_spatial(True, a.value)
    if a.cmd == "lowvol":
        return B.set_lowvol_eq(a.value == "on")
    raise SystemExit(f"unbekannt: {a.cmd}")


def _frame_cmd(a) -> int:
    if a.what == "anc":
        f = B.set_anc(a.value) if a.value else B.req_anc()
    elif a.what == "eq":
        f = B.set_eq_preset(a.value) if a.value else B.req_eq()
    elif a.what == "spatial":
        f = B.req_spatial() if not a.value else (B.set_spatial(False) if a.value == "off" else B.set_spatial(True, a.value))
    elif a.what == "lowvol":
        f = B.req_lowvol_eq() if not a.value else B.set_lowvol_eq(a.value == "on")
    elif a.what == "battery":
        f = B.req_battery()
    else:
        raise SystemExit(f"unbekannt: {a.what}")
    print(f)
    return 0


async def _scan(a) -> int:
    from .transport import scan

    for d in await scan(a.timeout):
        hit = "JBL-Dienst" if d["has_jbl_service"] else "nur Name"
        print(f"{d['address']}  {d['rssi']:>4} dBm  {hit:10}  {d['name']}")
    return 0


async def _device(a) -> int:
    from .transport import connect, find_supported

    if not a.address:   # suchen - in DERSELBEN Event-Loop wie die Verbindung (BLEDevice ist daran gebunden)
        found = await find_supported()
        if not found:
            print("FEHLER: kein unterstuetztes JBL-Geraet gefunden (eingeschaltet? JBL-App am Handy zu?)",
                  file=sys.stderr)
            return 2
        a.address = found[0].get("device") or found[0]["address"]
        print(f"Gefunden: {found[0]['name']} ({found[0]['address']})", file=sys.stderr)
    async with connect(a.address, debug=a.debug) as link:
        info = await B.identify(link)
        model = catalog.lookup(info.pid) if info.pid else None
        status = model.status if model else catalog.UNSUPPORTED
        fam = model.family if model else "?"
        print(f"Geraet:   {info.name}  (PID {info.pid}, {model.name if model else 'unbekannt'}; {fam}, {STATUS_TXT[status]})")
        if fam != B.FAMILY:
            print("Fuer diese Familie gibt es noch keinen Treiber - nur Info gelesen.", file=sys.stderr)
            return 0 if a.cmd in ("info", "status") else 3

        if a.cmd == "info":
            return 0

        async def ask(frame: Frame, cmd: int):
            f, _ = await link.request(frame, {cmd})
            return f

        if a.cmd == "status":
            bat = B.parse_battery(await ask(B.req_battery(), B.CMD_BATTERY))
            anc = B.parse_anc(await ask(B.req_anc(), B.CMD_ANC))
            eq = B.parse_eq(await ask(B.req_eq(), B.CMD_EQ))
            sp = B.parse_spatial(await ask(B.req_spatial(), B.CMD_SPATIAL))
            lv = B.parse_lowvol_eq(await ask(B.req_lowvol_eq(), B.CMD_LOWVOL_EQ))
            print(f"Akku:     {bat['left']} %" if bat else "Akku:     ?")
            print(f"Geraeuschmodus: {anc}")
            if eq:
                gains = " ".join(f"{b['gain_db']:+g}" for b in eq["bands"])
                print(f"EQ:       {eq['preset']} (Index {eq['index']})  [{gains}] dB")
            print(f"Raumsound: {'an, ' + sp['mode'] if sp and sp['on'] else 'aus'}")
            print(f"Low-Volume-EQ: {'an' if lv else 'aus'}")
            return 0

        # --- schreibende Befehle ---
        if status != catalog.VERIFIED and not a.force:
            print(f"{info.name} ist mit jblcli noch nicht geprueft - Schreiben nur mit --force.", file=sys.stderr)
            return 4
        frame = B.guard(_write_frame(a))
        f, _ = await link.request(frame, {frame.cmd, B.CMD_ACK})
        print(f"gesendet: {frame}")
        print(f"Antwort:  {f}")
        return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="jblcli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-a", "--address", help="BLE-Adresse aus 'jblcli scan' (ohne -a: erstes gefundenes JBL-Geraet)")
    p.add_argument("--force", action="store_true", help="Schreiben auch bei ungeprueften Modellen")
    p.add_argument("--debug", action="store_true", help="alle Rahmen hex anzeigen")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("models", help="Modellkatalog (offline)")
    m.add_argument("--family")
    m.add_argument("--search")

    fr = sub.add_parser("frame", help="Bytes eines Befehls zeigen, nichts senden (offline)")
    fr.add_argument("what", choices=["anc", "eq", "spatial", "lowvol", "battery"])
    fr.add_argument("value", nargs="?")

    s = sub.add_parser("scan", help="JBL-Geraete in der Naehe")
    s.add_argument("--timeout", type=float, default=6.0)

    sub.add_parser("gui", help="Fenster + Leisten-Symbol starten (braucht: uv sync --extra gui)")
    sub.add_parser("info", help="Modell erkennen")
    sub.add_parser("status", help="Akku, Geraeuschmodus, EQ, Raumsound, Low-Volume-EQ")
    an = sub.add_parser("anc", help="Geraeuschmodus setzen")
    an.add_argument("value", choices=B.ANC_MODES)
    eq = sub.add_parser("eq", help="EQ-Preset oder eigene Kurve setzen")
    eq.add_argument("value", nargs="?", choices=list(B.EQ_CURVES))
    eq.add_argument("--custom", help="10 Werte in dB, kommagetrennt (32 Hz … 16 kHz)")
    sp = sub.add_parser("spatial", help="Raumsound setzen")
    sp.add_argument("value", choices=["off", *B.SPATIAL_MODES])
    lv = sub.add_parser("lowvol", help="Dynamischer EQ fuer geringe Lautstaerke")
    lv.add_argument("value", choices=["on", "off"])

    a = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):   # Windows-Konsole/Umleitung: nie an Umlauten/Sonderzeichen abbrechen
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if a.cmd == "models":
        return _print_models(a)
    if a.cmd == "frame":
        return _frame_cmd(a)
    if a.cmd == "scan":
        return asyncio.run(_scan(a))
    if a.cmd == "gui":
        from .gui_launcher import main as gui_main
        return gui_main([])
    if a.cmd == "eq" and not (a.value or a.custom):
        p.error("eq: Preset-Name oder --custom angeben")

    try:
        return asyncio.run(_device(a))
    except (TimeoutError, RuntimeError, PermissionError, ValueError, ConnectionError) as e:
        print(f"FEHLER: {type(e).__name__}: {e}" if str(e) else f"FEHLER: {type(e).__name__} (Zeitueberschreitung)",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
