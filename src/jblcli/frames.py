"""Gemeinsamer Rahmen der JBL-Apps auf dem GATT-Dienst "excelpoint.com".

Rahmen (beide Apps, Kopfhoerer- und Lautsprecher-Altprotokoll):
    AA <cmd> <len> <payload[len]>              (1-Byte-Laenge, Normalfall)
    AA <cmd> <len_lo> <len_hi> <payload[len]>  (2-Byte-Laenge LE, lange Befehle: EQ 0xA2, Info 0x13)
Keine Pruefsumme. Quelle: com/harman/commands/CmdBase.combine / combineLen2 (JBL Headphones 5.38.2),
com/harman/sdk/command/BaseCommand (JBL Portable 6.9.33). Am JBL Live 770NC per HCI-Mitschnitt
bestaetigt (2026-12-14): Schreiben auf ...0002 (Write Request), Antworten als Notify auf ...0001.
"""
from __future__ import annotations

from dataclasses import dataclass

SERVICE_UUID = "65786365-6c70-6f69-6e74-2e636f6d0000"
NOTIFY_UUID = "65786365-6c70-6f69-6e74-2e636f6d0001"  # Geraet -> App
WRITE_UUID = "65786365-6c70-6f69-6e74-2e636f6d0002"   # App -> Geraet

HEADER = 0xAA

# Laengenfeld (am Live 770NC mitgeschnitten, deckt sich mit CmdGen.combine vs. EQCmd/combineLen2):
#   0x13         immer 2 Byte LE                       (aa 13 01 00 01, aa 13 43 00 …)
#   0xA2         Anfrage (Unterbefehl 01) mit 1 Byte    (aa a2 02 01 ff)
#                Kurve setzen/Antwort mit 2 Byte LE     (aa a2 74 00 03|04 …)
#   alle anderen 1 Byte
LONG_LEN_CMDS = {0x13, 0xA2}


def _uses_long_len(cmd: int, payload: bytes) -> bool:
    if cmd == 0x13:
        return True
    if cmd == 0xA2:
        return not (payload[:1] == b"\x01")
    return False


class FrameError(ValueError):
    pass


@dataclass(frozen=True)
class Frame:
    cmd: int
    payload: bytes = b""

    def encode(self) -> bytes:
        if not 0 <= self.cmd <= 0xFF:
            raise FrameError(f"cmd ausserhalb 0..255: {self.cmd}")
        n = len(self.payload)
        if _uses_long_len(self.cmd, self.payload):
            if n > 0xFFFF:
                raise FrameError("payload > 65535 Bytes")
            return bytes([HEADER, self.cmd, n & 0xFF, n >> 8]) + self.payload
        if n > 0xFF:
            raise FrameError(f"payload > 255 Bytes fuer cmd 0x{self.cmd:02X} (1-Byte-Laenge)")
        return bytes([HEADER, self.cmd, n]) + self.payload

    @classmethod
    def decode(cls, data: bytes) -> "Frame":
        f, used = _decode_one(data)
        if used != len(data):
            raise FrameError(f"Rest nach Rahmen: {data[used:].hex()}")
        return f

    def __str__(self) -> str:
        return self.encode().hex(" ").upper()


def _decode_one(data: bytes) -> tuple[Frame, int]:
    if len(data) < 3 or data[0] != HEADER:
        raise FrameError(f"kein AA-Rahmen: {data.hex()}")
    cmd = data[1]
    # 0xA2: 2-Byte-Laenge erkennbar am High-Byte 00 (Kurven < 256 Byte); Anfrage hat dort den Unterbefehl 01
    long_len = cmd == 0x13 or (cmd == 0xA2 and len(data) >= 4 and data[3] == 0x00)
    if long_len:
        if len(data) < 4:
            raise FrameError(f"Rahmen zu kurz: {data.hex()}")
        n, start = data[2] | data[3] << 8, 4
    else:
        n, start = data[2], 3
    if len(data) < start + n:
        raise FrameError(f"Rahmen zu kurz: erwartet {start + n}, da {len(data)}: {data.hex()}")
    return Frame(cmd, bytes(data[start:start + n])), start + n


def split_frames(data: bytes) -> list[Frame]:
    """Eine Notification kann mehrere Rahmen enthalten."""
    out, i = [], 0
    while i < len(data):
        f, used = _decode_one(data[i:])
        out.append(f)
        i += used
    return out
