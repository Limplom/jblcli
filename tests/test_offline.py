"""Tests gegen die Byte-Folgen, die direkt aus dem dekompilierten App-Code abgeleitet sind.
Sie belegen nur, dass jblcli dieselben Bytes baut wie die App - NICHT, dass das Geraet sie annimmt."""
import pytest

from jblcli import catalog
from jblcli.drivers import hp_bes
from jblcli.frames import Frame, FrameError, split_frames


def hx(f: Frame) -> str:
    return f.encode().hex(" ").upper()


def test_frame_roundtrip():
    f = Frame(0x91, bytes([0x10, 1, 1, 2, 0, 3, 0]))
    assert Frame.decode(f.encode()) == f


def test_frame_rejects_garbage():
    with pytest.raises(FrameError):
        Frame.decode(bytes.fromhex("BB0100"))
    with pytest.raises(FrameError):
        Frame.decode(bytes.fromhex("AA9105 10"))


def test_split_multiple():
    fs = split_frames(bytes.fromhex("AA000231 00 AA91011 3".replace(" ", "")))
    assert [f.cmd for f in fs] == [0x00, 0x91]


@pytest.mark.parametrize("mode,expected", [
    ("off", "AA 91 01 13"),
    ("anc", "AA 91 07 10 01 01 02 00 03 00"),
    ("ambient", "AA 91 07 10 01 00 02 01 03 00"),
    ("talkthru", "AA 91 07 10 01 00 02 00 03 01"),
])
def test_anc_bytes_match_app(mode, expected):
    assert hx(hp_bes.set_anc(mode)) == expected


def test_requests():
    assert hx(hp_bes.req_device_info()) == "AA 11 00"
    assert hx(hp_bes.req_battery()) == "AA 25 01 00"
    assert hx(hp_bes.req_anc()) == "AA 91 01 11"
    # EQ-Preset laeuft beim Live 770NC ueber 0xA2 (ganze Kurve), nicht ueber 0x40 - siehe test_capture_*
    assert hx(hp_bes.set_eq_preset("club")).startswith("AA A2 74 00 03 06")


def test_blocked_commands():
    for cmd in (0x95, 0x97):
        with pytest.raises(PermissionError):
            hp_bes.guard(Frame(cmd))


def test_parse_anc_roundtrip():
    # Antwortformat wie HandleParse case 23: AA 91 <len> 12 (typ wert)*
    for mode in ("anc", "ambient", "talkthru"):
        pairs = hp_bes.set_anc(mode).payload[1:]
        resp = Frame(0x91, bytes([0x12]) + pairs)
        assert hp_bes.parse_anc(resp) == mode
    assert hp_bes.parse_anc(Frame(0x91, bytes([0x12, 1, 0, 2, 0, 3, 0]))) == "off"


def test_parse_device_info_synthetic():
    name = b"JBL LIVE770NC".ljust(16, b"\x00")
    body = name + bytes([0xCE, 0x20, 0x00, 0x80 | 87]) + bytes(6) + bytes([1, 2, 3])
    raw = bytes([0xAA, 0x12, len(body)]) + body
    d = hp_bes.parse_device_info(raw)
    assert (d.name, d.pid, d.battery, d.charging, d.firmware) == ("JBL LIVE770NC", "20CE", 87, True, "1.2.3")


def test_catalog_live770():
    m = catalog.lookup("20ce")
    assert m and m.name == "JBL Live 770NC" and m.family == "hp-bes"
    assert m.status == catalog.VERIFIED  # 2026-12-14 am Ubuntu-PC geprueft
    assert catalog.lookup("2124").status == catalog.SAME_FAMILY  # 775NC: gleiche Familie, ungeprueft
    assert catalog.lookup("2124").name == "JBL Live 775NC"


def test_catalog_has_speakers():
    spk = [m for m in catalog.all_models() if m.kind == "speaker"]
    assert len(spk) >= 30
    assert all(m.status == catalog.UNSUPPORTED for m in spk)  # Lautsprecher-Treiber fehlt noch


def test_cli_autodiscovery_uses_one_event_loop(monkeypatch):
    """Ohne -a: Suche und Verbindung muessen in DERSELBEN asyncio-Schleife laufen (BLEDevice ist daran
    gebunden; vorher: 'Future attached to a different loop')."""
    import asyncio
    from contextlib import asynccontextmanager
    from jblcli import cli, transport

    loops = []

    async def fake_find(timeout=6.0):
        loops.append(asyncio.get_running_loop())
        return [{"address": "X", "name": "JBL Live 770NC-LE", "device": "DEV"}]

    @asynccontextmanager
    async def fake_connect(target, debug=False):
        loops.append(asyncio.get_running_loop())
        assert target == "DEV"
        raise TimeoutError("ende")
        yield

    monkeypatch.setattr(transport, "find_supported", fake_find)
    monkeypatch.setattr(transport, "connect", fake_connect)
    assert cli.main(["status"]) == 2
    assert len(loops) == 2 and loops[0] is loops[1]
