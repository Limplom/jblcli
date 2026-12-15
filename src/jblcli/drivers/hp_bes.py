"""Treiber hp-bes: JBL-Kopfhoerer der Familie BES (z. B. Live 770NC, PID 20CE).

Quellen:
  App-Code  JBL Headphones 5.38.2 (CommandHeader, CmdGen, HandleParse, BesDeviceStatusControl, EQCmd)
  Mitschnitt JBL Live 770NC, Android-HCI-Snoop 2026-12-14 (Testdaten in tests/fixtures/, Geraete-MAC genullt)

Bestaetigt = die JBL-App hat genau diese Bytes an den Live 770NC geschickt und die genannte Antwort bekommen.
Das heisst noch NICHT, dass jblcli selbst schon mit dem Geraet gesprochen hat (siehe verified.json).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass

from ..frames import Frame

FAMILY = "hp-bes"

# ---- Befehlsnummern -------------------------------------------------------------------------------
CMD_ACK = 0x00          # Geraet -> App: AA 00 02 <cmd> <status>
CMD_DEV_INFO_REQ = 0x11  # App-Code; im Mitschnitt nicht gesehen (Geraet schickt 0x12 beim Verbinden selbst)
CMD_DEV_INFO = 0x12      # Geraet -> App, bestaetigt
CMD_BATTERY = 0x25       # bestaetigt (Anfrage + Antwort)
CMD_ANC = 0x91           # bestaetigt
CMD_SPATIAL = 0x9D       # Raumsound, bestaetigt
CMD_LOWVOL_EQ = 0x9E     # Dynamischer EQ fuer geringe Lautstaerke, bestaetigt
CMD_EQ = 0xA2            # EQ (Preset = komplette 10-Band-Kurve), bestaetigt
# 0x40 SET_EQ_PRESET aus CommandHeader wird vom Live 770NC-Pfad NICHT benutzt (Mitschnitt: nur 0xA2).

# Nie senden - im Tool gesperrt, auch mit --force
BLOCKED = {0x95: "Werksreset", 0x97: "Ausschalten"}

# Unterbefehle (SubId: SET 0x10, REQ 0x11, RET 0x12, OFF 0x13) fuer 0x91
_ANC_SET, _ANC_REQ, _ANC_RET, _ANC_OFF = 0x10, 0x11, 0x12, 0x13
# Unterbefehle fuer 0x9D/0x9E/0xA2 (am Geraet gesehen): 00 setzen, 01 abfragen, 02 Antwort; EQ: 03 setzen, 04 Antwort
_SET, _REQ, _RET = 0x00, 0x01, 0x02
_EQ_SET, _EQ_RET = 0x03, 0x04

ANC_MODES = ("off", "anc", "ambient", "talkthru")
_ANC_PAIRS = {  # (typ, wert): 1 = ANC, 2 = Ambient Aware, 3 = TalkThru
    "anc": ((1, 1), (2, 0), (3, 0)),
    "ambient": ((1, 0), (2, 1), (3, 0)),
    "talkthru": ((1, 0), (2, 0), (3, 1)),
}

SPATIAL_MODES = {"musik": 1, "film": 2, "gaming": 3}

# EQ-Presets des Live 770NC: Index -> Name (Reihenfolge der App: STUDIO BASS CLUB EXTREME-BASS VOCAL JAZZ)
EQ_PRESETS = {7: "studio", 3: "bass", 6: "club", 9: "extreme-bass", 2: "vocal", 1: "jazz"}
EQ_FREQS = (32.0, 64.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)
# Kurven exakt wie im Mitschnitt (dB je Band) - die App schickt beim Preset-Wechsel die ganze Kurve
EQ_CURVES = {
    "studio": (-2.0, -1.0, -1.0, -0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    "bass": (4.0, 4.0, 3.0, 2.5, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0),
    "club": (2.0, 1.5, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 2.0),
    "extreme-bass": (4.0, 4.5, 4.5, 3.5, -1.0, 0.0, 0.0, 2.0, 2.0, 0.0),
    "vocal": (-1.5, -3.0, -3.0, 1.0, 3.5, 3.5, 3.0, 1.5, 0.0, -1.5),
    "jazz": (4.0, 3.0, 1.0, 2.5, -1.5, -1.5, 0.0, 1.0, 3.0, 4.0),
}
EQ_GAIN_RANGE = (-6.0, 6.0)  # product_list.json eqGainRange
_BAND_TYPE = 1               # alle Baender im Mitschnitt: Typ 1 (vermutlich Peaking)
_Q_RAW = 10                  # Q-Byte im Mitschnitt immer 10 (Bedeutung OFFEN, vermutlich Q*10 = 1.0)
_SAMPLE_RATE = 0x30          # 48 (kHz)


def guard(frame: Frame) -> Frame:
    if frame.cmd in BLOCKED:
        raise PermissionError(f"Befehl 0x{frame.cmd:02X} ({BLOCKED[frame.cmd]}) ist in jblcli gesperrt")
    return frame


# ---- Anfragen / Befehle ------------------------------------------------------------------------------

def req_device_info() -> Frame:
    return Frame(CMD_DEV_INFO_REQ)                      # AA 11 00 (App-Code, unbestaetigt)


def req_battery() -> Frame:
    return Frame(CMD_BATTERY, b"\x00")                  # AA 25 01 00            bestaetigt


def req_anc() -> Frame:
    return Frame(CMD_ANC, bytes([_ANC_REQ]))            # AA 91 01 11            bestaetigt


def set_anc(mode: str) -> Frame:
    if mode == "off":
        return Frame(CMD_ANC, bytes([_ANC_OFF]))        # AA 91 01 13            bestaetigt (Hauptschalter aus)
    if mode not in _ANC_PAIRS:
        raise ValueError(f"Modus {mode!r} unbekannt, erlaubt: {', '.join(ANC_MODES)}")
    body = bytes([_ANC_SET]) + bytes(b for pair in _ANC_PAIRS[mode] for b in pair)
    return Frame(CMD_ANC, body)                         # AA 91 07 10 …          bestaetigt (alle 3)


def req_spatial() -> Frame:
    return Frame(CMD_SPATIAL, bytes([_REQ]))            # AA 9D 01 01            bestaetigt


def set_spatial(on: bool, mode: str = "musik") -> Frame:
    if mode not in SPATIAL_MODES:
        raise ValueError(f"Raumsound-Modus {mode!r} unbekannt, erlaubt: {', '.join(SPATIAL_MODES)}")
    return Frame(CMD_SPATIAL, bytes([_SET, int(on), SPATIAL_MODES[mode]]))  # AA 9D 03 00 <an> <modus>


def req_lowvol_eq() -> Frame:
    return Frame(CMD_LOWVOL_EQ, bytes([_REQ]))          # AA 9E 01 01            bestaetigt


def set_lowvol_eq(on: bool) -> Frame:
    return Frame(CMD_LOWVOL_EQ, bytes([_SET, int(on)]))  # AA 9E 02 00 <an>      bestaetigt


def req_eq(index: int = 0xFF) -> Frame:
    """0xFF = aktuelle Kurve; einzelner Index = Kurve dieses Presets (beides im Mitschnitt)."""
    return Frame(CMD_EQ, bytes([_REQ, index]))          # AA A2 02 01 FF


def set_eq_curve(index: int, gains_db: tuple[float, ...] | list[float]) -> Frame:
    """Komplette 10-Band-Kurve setzen (so macht es die App auch beim Preset-Wechsel)."""
    if len(gains_db) != len(EQ_FREQS):
        raise ValueError(f"genau {len(EQ_FREQS)} Baender noetig")
    lo, hi = EQ_GAIN_RANGE
    for g in gains_db:
        if not lo <= g <= hi:
            raise ValueError(f"Verstaerkung {g} dB ausserhalb {lo}..{hi}")
    body = bytearray([_EQ_SET, index])
    body += struct.pack("<f", 0.0)          # calib
    body += bytes([_SAMPLE_RATE])
    body += struct.pack("<ff", 0.0, 0.0)    # gain links/rechts
    body += bytes([len(EQ_FREQS)])
    for g, fc in zip(gains_db, EQ_FREQS):
        body += bytes([_BAND_TYPE]) + struct.pack("<ff", float(g), fc) + bytes([_Q_RAW])
    return Frame(CMD_EQ, bytes(body))


def set_eq_preset(name: str) -> Frame:
    name = name.lower()
    idx = {v: k for k, v in EQ_PRESETS.items()}.get(name)
    if idx is None:
        raise ValueError(f"Preset {name!r} unbekannt, erlaubt: {', '.join(EQ_CURVES)}")
    return set_eq_curve(idx, EQ_CURVES[name])


# ---- Antworten ---------------------------------------------------------------------------------------

@dataclass
class DeviceInfo:
    name: str | None = None
    pid: str | None = None
    mid: str | None = None
    battery: int | None = None
    charging: bool | None = None
    firmware: str | None = None


def parse_device_info(raw: bytes) -> DeviceInfo:
    """Rahmen AA 12 …; Offsets ab AA (HandleParse.parseDeviceInfo). Am Live 770NC: Name 'JBL Live 770NC-',
    PID 20CE, Akku-Byte 0xFF (= nicht geliefert, Akku kommt ueber 0x25)."""
    d = DeviceInfo()
    if len(raw) >= 19:
        d.name = raw[3:19].split(b"\x00", 1)[0].decode("utf-8", "replace").rstrip("-").strip() or None
    if len(raw) >= 21:
        d.pid = f"{raw[20]:02X}{raw[19]:02X}"
    if len(raw) >= 22:
        d.mid = str(raw[21])
    if len(raw) >= 23:
        lvl = raw[22] & 0x7F
        if lvl <= 100:
            d.battery, d.charging = lvl, bool(raw[22] & 0x80)
    if len(raw) >= 32:
        d.firmware = f"{raw[29]}.{raw[30]}.{raw[31]}"   # Bedeutung am Geraet noch nicht gegengeprueft
    # Bytes 23..28 = Geraete-MAC: absichtlich nicht ausgewertet/ausgegeben
    return d


def parse_anc(frame: Frame) -> str | None:
    """AA 91 07 12 (typ wert)*3 -> Modus; alles 0 = aus."""
    p = frame.payload
    if frame.cmd != CMD_ANC or not p or p[0] != _ANC_RET:
        return None
    mode = "off"
    for i in range(1, len(p) - 1, 2):
        typ, val = p[i], p[i + 1]
        if val:
            mode = {1: "anc", 2: "ambient", 3: "talkthru"}.get(typ, mode)
    return mode


def parse_battery(frame: Frame) -> dict | None:
    """AA 25 0D 01 <lchg> <rchg> <llvl> <rlvl> …  (Live 770NC: links = rechts = 90 bei App-Anzeige 90 %)."""
    p = frame.payload
    if frame.cmd != CMD_BATTERY or len(p) < 5 or p[0] != 1:
        return None
    return {"left": p[3], "right": p[4], "left_charging": bool(p[1]), "right_charging": bool(p[2])}


def parse_spatial(frame: Frame) -> dict | None:
    """AA 9D 03 02 <an> <modus>."""
    p = frame.payload
    if frame.cmd != CMD_SPATIAL or len(p) < 3 or p[0] != _RET:
        return None
    names = {v: k for k, v in SPATIAL_MODES.items()}
    return {"on": bool(p[1]), "mode": names.get(p[2], f"?{p[2]}")}


def parse_lowvol_eq(frame: Frame) -> bool | None:
    """AA 9E 02 02 <an>."""
    p = frame.payload
    if frame.cmd != CMD_LOWVOL_EQ or len(p) < 2 or p[0] != _RET:
        return None
    return bool(p[1])


def parse_eq(frame: Frame) -> dict | None:
    """AA A2 <len16> 04 <idx> calib(f32) sr gainL(f32) gainR(f32) n {typ f32gain f32fc q}*n."""
    p = frame.payload
    if frame.cmd != CMD_EQ or len(p) < 16 or p[0] not in (_EQ_RET, _EQ_SET):
        return None
    idx, n = p[1], p[15]
    bands, o = [], 16
    for _ in range(n):
        if o + 10 > len(p):
            return None
        gain, fc = struct.unpack("<ff", p[o + 1:o + 9])
        bands.append({"type": p[o], "gain_db": round(gain, 2), "freq_hz": round(fc), "q_raw": p[o + 9]})
        o += 10
    return {"index": idx, "preset": EQ_PRESETS.get(idx, "eigene" if idx not in (0xFF,) else "aktuell"),
            "sample_rate": p[6], "bands": bands}


def parse_ack(frame: Frame) -> tuple[int, int] | None:
    """AA 00 02 <cmd> <status>; status 0 = ok (am Geraet: AA 00 02 15 00)."""
    if frame.cmd != CMD_ACK or len(frame.payload) < 2:
        return None
    return frame.payload[0], frame.payload[1]


async def identify(link) -> DeviceInfo:
    """Der Live 770NC schickt AA 12 … beim Verbinden von sich aus; sonst einmal AA 11 00 anfragen."""
    f = await link.wait_for({CMD_DEV_INFO}, timeout=2.5)
    if f is None:
        f, _ = await link.request(req_device_info(), {CMD_DEV_INFO}, timeout=3.0)
    return parse_device_info(f.encode())


def apply_frame(state: dict, f: Frame) -> bool:
    """Empfangenen Rahmen in einen Zustands-Dict einarbeiten. True = etwas hat sich geaendert."""
    upd: dict = {}
    if (v := parse_anc(f)) is not None:
        upd["anc"] = v
    elif (v := parse_battery(f)) is not None:
        upd["battery"] = v
    elif (v := parse_eq(f)) is not None:
        upd["eq"] = v
    elif (v := parse_spatial(f)) is not None:
        upd["spatial"] = v
    elif (v := parse_lowvol_eq(f)) is not None:
        upd["lowvol"] = v
    changed = any(state.get(k) != v for k, v in upd.items())
    state.update(upd)
    return changed


STATUS_READS = (  # (Anfrage, erwartete Antwort) fuer einen kompletten Statusabgleich
    (req_battery, CMD_BATTERY), (req_anc, CMD_ANC), (req_eq, CMD_EQ),
    (req_spatial, CMD_SPATIAL), (req_lowvol_eq, CMD_LOWVOL_EQ),
)
