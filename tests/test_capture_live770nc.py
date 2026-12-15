"""Tests gegen echte Bytes aus dem HCI-Mitschnitt JBL App -> JBL Live 770NC (2026-12-14).

Belegt: jblcli baut dieselben Bytes, die die offizielle App nachweislich an das Geraet geschickt hat,
und versteht dessen Antworten. Belegt NICHT, dass jblcli selbst schon per BLE mit dem Geraet gesprochen hat.
"""
import json
from pathlib import Path

import pytest

from jblcli.drivers import hp_bes
from jblcli.frames import Frame, split_frames

FX = json.loads((Path(__file__).parent / "fixtures/live770nc_capture.json").read_text())


def hx(f: Frame) -> str:
    return f.encode().hex()


# --- Geraeuschmodus: Bytes der App, vom Geraet mit gleicher Belegung bestaetigt ---
@pytest.mark.parametrize("mode,sent,reply", [
    ("ambient", "aa910710010002010300", "aa910712010002010300"),
    ("talkthru", "aa910710010002000301", "aa910712010002000301"),
    ("anc", "aa910710010102000300", "aa910712010102000300"),
])
def test_anc_matches_capture(mode, sent, reply):
    assert hx(hp_bes.set_anc(mode)) == sent
    assert hp_bes.parse_anc(Frame.decode(bytes.fromhex(reply))) == mode


def test_anc_off_matches_capture():
    assert hx(hp_bes.set_anc("off")) == "aa910113"
    assert hp_bes.parse_anc(Frame.decode(bytes.fromhex("aa910712010002000300"))) == "off"


def test_anc_request():
    assert hx(hp_bes.req_anc()) == "aa910111"


# --- EQ: jedes Preset Byte fuer Byte wie die App ---
@pytest.mark.parametrize("idx", sorted(FX["eq_set"], key=int))
def test_eq_preset_bytes_identical_to_app(idx):
    name = hp_bes.EQ_PRESETS[int(idx)]
    assert hx(hp_bes.set_eq_preset(name)) == FX["eq_set"][idx], name


@pytest.mark.parametrize("idx", sorted(FX["eq_ret"], key=int))
def test_eq_reply_parses_to_known_curve(idx):
    f = Frame.decode(bytes.fromhex(FX["eq_ret"][idx]))
    r = hp_bes.parse_eq(f)
    name = hp_bes.EQ_PRESETS[int(idx)]
    assert r["preset"] == name
    assert tuple(b["gain_db"] for b in r["bands"]) == hp_bes.EQ_CURVES[name]
    assert tuple(b["freq_hz"] for b in r["bands"]) == tuple(int(x) for x in hp_bes.EQ_FREQS)


def test_eq_custom_curve_limits():
    with pytest.raises(ValueError):
        hp_bes.set_eq_curve(0, [7.0] + [0.0] * 9)
    with pytest.raises(ValueError):
        hp_bes.set_eq_curve(0, [0.0] * 5)


def test_eq_requests():
    assert hx(hp_bes.req_eq()) == FX["eq_req_current"]      # aa a2 02 01 ff (1-Byte-Laenge!)


# --- Raumsound / Low-Volume-EQ ---
def test_spatial_matches_capture():
    assert hx(hp_bes.set_spatial(True, "film")) == "aa9d03000102"
    assert hx(hp_bes.set_spatial(True, "gaming")) == "aa9d03000103"
    assert hx(hp_bes.set_spatial(True, "musik")) == "aa9d03000101"
    assert hx(hp_bes.set_spatial(False, "musik")) == "aa9d03000001"
    assert hp_bes.parse_spatial(Frame.decode(bytes.fromhex("aa9d03020102"))) == {"on": True, "mode": "film"}
    assert hp_bes.parse_spatial(Frame.decode(bytes.fromhex("aa9d03020001"))) == {"on": False, "mode": "musik"}
    assert hx(hp_bes.req_spatial()) == FX["spatial_req"]


def test_lowvol_matches_capture():
    assert hx(hp_bes.set_lowvol_eq(True)) == "aa9e020001"
    assert hx(hp_bes.set_lowvol_eq(False)) == "aa9e020000"
    assert hp_bes.parse_lowvol_eq(Frame.decode(bytes.fromhex("aa9e020201"))) is True
    assert hp_bes.parse_lowvol_eq(Frame.decode(bytes.fromhex("aa9e020200"))) is False


# --- Akku / Info / Ack ---
def test_battery_matches_capture():
    assert hx(hp_bes.req_battery()) == FX["battery_req"]
    b = hp_bes.parse_battery(Frame.decode(bytes.fromhex(FX["battery_ret"])))
    assert (b["left"], b["right"]) == (90, 90)   # App zeigte 90 %


def test_device_info_from_capture():
    raw = bytes.fromhex(FX["devinfo_ret_mac_zeroed"])
    d = hp_bes.parse_device_info(raw)
    assert d.name == "JBL Live 770NC" and d.pid == "20CE"


def test_ack():
    assert hp_bes.parse_ack(Frame.decode(bytes.fromhex(FX["ack_15"]))) == (0x15, 0)


def test_long_length_frames_roundtrip():
    for v in list(FX["eq_set"].values()) + list(FX["eq_ret"].values()) + [FX["eq_req_current"], FX["info13_req"]]:
        raw = bytes.fromhex(v)
        assert Frame.decode(raw).encode() == raw, v[:12]
    assert len(split_frames(bytes.fromhex(FX["eq_ret"]["6"] + "aa9e020200"))) == 2
