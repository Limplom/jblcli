"""Backend der GUI gegen einen simulierten Live 770NC (antwortet mit Bytes aus dem echten Mitschnitt)."""
import json
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from jblcli.backend import Backend
from jblcli.drivers import hp_bes as B
from jblcli.frames import Frame
from jblcli.transport import Link

FX = json.loads((Path(__file__).parent / "fixtures/live770nc_capture.json").read_text())


class FakeClient:
    """Spielt den Kopfhoerer: beantwortet Anfragen wie das echte Geraet, merkt sich gesetzte Werte."""

    def __init__(self):
        self.link: Link | None = None
        self.sent: list[bytes] = []
        self.anc = "anc"
        self.spatial = (1, 1)
        self.lowvol = 0
        self.eq = bytes.fromhex(FX["eq_ret"]["6"])

    def reply(self, hexstr: str | bytes) -> None:
        raw = bytes.fromhex(hexstr) if isinstance(hexstr, str) else hexstr
        self.link._on_notify(None, bytearray(raw))

    def handle(self, raw: bytes) -> None:
        self.sent.append(raw)
        f = Frame.decode(raw)
        if f.cmd == B.CMD_BATTERY:
            self.reply(FX["battery_ret"])
        elif f.cmd == B.CMD_ANC:
            if f.payload[0] == 0x10:
                self.anc = {(1, 1): "anc", (2, 1): "ambient", (3, 1): "talkthru"}[
                    next((f.payload[i], 1) for i in (1, 3, 5) if f.payload[i + 1])]
            elif f.payload[0] == 0x13:
                self.anc = "off"
            vals = {"anc": "01010200 0300", "ambient": "01000201 0300", "talkthru": "01000200 0301",
                    "off": "01000200 0300"}[self.anc].replace(" ", "")
            self.reply("aa910712" + vals)
        elif f.cmd == B.CMD_EQ:
            if f.payload[0] == 0x03:
                self.eq = raw[:4] + bytes([0x04]) + raw[5:]
            self.reply(self.eq)
        elif f.cmd == B.CMD_SPATIAL:
            if f.payload[0] == 0:
                self.spatial = (f.payload[1], f.payload[2])
            self.reply(bytes([0xAA, 0x9D, 3, 2, *self.spatial]))
        elif f.cmd == B.CMD_LOWVOL_EQ:
            if f.payload[0] == 0:
                self.lowvol = f.payload[1]
            self.reply(bytes([0xAA, 0x9E, 2, 2, self.lowvol]))


def make_connect(fake: FakeClient, fail_first: int = 0):
    calls = {"n": 0}

    @asynccontextmanager
    async def connect(address, debug=False, on_disconnect=None):
        calls["n"] += 1
        if calls["n"] <= fail_first:
            raise ConnectionError("simuliert: nicht erreichbar")

        class C:
            async def write_gatt_char(self, _uuid, data, response=True):
                fake.handle(bytes(data))

        link = Link(C())
        fake.link = link
        fake.on_disconnect = on_disconnect
        fake.reply(FX["devinfo_ret_mac_zeroed"])   # Geraet meldet sich beim Verbinden selbst
        yield link

    return connect, calls


class Recorder:
    def __init__(self):
        self.events: list[tuple[str, object]] = []
        self.cv = threading.Condition()

    def __call__(self, kind, data):
        with self.cv:
            self.events.append((kind, data))
            self.cv.notify_all()

    def wait(self, pred, timeout=5.0):
        end = time.time() + timeout
        with self.cv:
            while not pred(self.events):
                left = end - time.time()
                if left <= 0:
                    raise AssertionError(f"Timeout; Ereignisse: {self.events}")
                self.cv.wait(left)

    def last_state(self):
        return next(d for k, d in reversed(self.events) if k == "state")


def _start(fake, **kw):
    rec = Recorder()
    connect, calls = make_connect(fake, kw.pop("fail_first", 0))
    async def scan(_t):
        return [{"address": "AA:BB", "name": "JBL Live 770NC-LE", "rssi": -40, "has_jbl_service": False}]
    be = Backend(rec, address=kw.pop("address", None), connect_fn=connect, scan_fn=scan)
    be.RETRY_S = 0.05
    be.start()
    be.connect()
    return be, rec, calls


def test_connect_reads_full_state():
    fake = FakeClient()
    be, rec, _ = _start(fake)
    try:
        rec.wait(lambda ev: any(k == "connected" for k, _ in ev))
        rec.wait(lambda ev: any(k == "state" and "lowvol" in d for k, d in ev))
        conn = next(d for k, d in rec.events if k == "connected")
        assert conn["model"] == "JBL Live 770NC" and conn["verified"] is True and conn["address"] == "AA:BB"
        s = rec.last_state()
        assert s["anc"] == "anc" and s["battery"]["left"] == 90
        assert s["eq"]["preset"] == "club" and s["spatial"] == {"on": True, "mode": "musik"}
        assert s["lowvol"] is False
    finally:
        be.shutdown()


def test_commands_go_out_and_state_follows():
    fake = FakeClient()
    be, rec, _ = _start(fake)
    try:
        rec.wait(lambda ev: any(k == "state" and "lowvol" in d for k, d in ev))
        assert be.send(B.set_anc("ambient")).result(5) is True
        assert be.send(B.set_eq_preset("vocal")).result(5) is True
        assert be.send(B.set_spatial(True, "film")).result(5) is True
        assert be.send(B.set_lowvol_eq(True)).result(5) is True
        rec.wait(lambda ev: rec.last_state().get("lowvol") is True)
        s = rec.last_state()
        assert s["anc"] == "ambient" and s["eq"]["preset"] == "vocal"
        assert s["spatial"] == {"on": True, "mode": "film"}
        # gesendete Bytes = exakt die vom App-Mitschnitt
        assert bytes.fromhex("aa910710010002010300") in fake.sent
        assert bytes.fromhex(FX["eq_set"]["2"]) in fake.sent
    finally:
        be.shutdown()


def test_blocked_command_never_sent():
    fake = FakeClient()
    be, rec, _ = _start(fake)
    try:
        rec.wait(lambda ev: any(k == "connected" for k, _ in ev))
        assert be.send(Frame(0x95, b"")).result(5) is False
        assert not any(r[1] == 0x95 for r in fake.sent)
        assert any(k == "error" and "gesperrt" in str(d) for k, d in rec.events)
    finally:
        be.shutdown()


def test_unsolicited_frame_updates_state():
    """Taste am Kopfhoerer -> Geraet meldet neuen Modus von sich aus -> GUI bekommt 'state'."""
    fake = FakeClient()
    be, rec, _ = _start(fake)
    try:
        rec.wait(lambda ev: any(k == "state" and "lowvol" in d for k, d in ev))
        be.loop.call_soon_threadsafe(fake.reply, "aa910712010002000301")
        rec.wait(lambda ev: rec.last_state().get("anc") == "talkthru")
    finally:
        be.shutdown()


def test_retry_after_failure_and_saved_address_fallback():
    fake = FakeClient()
    be, rec, calls = _start(fake, fail_first=1, address="ALTE:ADRESSE")
    try:
        rec.wait(lambda ev: any(k == "connected" for k, _ in ev), timeout=8)
        assert calls["n"] == 2
        assert any(k == "error" for k, _ in rec.events)
        assert next(d for k, d in rec.events if k == "connected")["address"] == "AA:BB"
    finally:
        be.shutdown()


def test_send_while_disconnected_is_harmless():
    rec = Recorder()
    be = Backend(rec, connect_fn=None, scan_fn=None)
    be.start()
    try:
        assert be.send(B.set_anc("anc")).result(5) is False
    finally:
        be.shutdown()


# ---------- Bugfix: nach "Trennen" wieder verbinden ----------------------------------------------------
def _start_tracking(fake, devices=None):
    """Wie _start, aber zaehlt offene Verbindungen (simuliert BlueZ: max. 1 gleichzeitig pro Geraet)."""
    rec = Recorder()
    open_ = {"n": 0, "max": 0, "targets": []}

    @asynccontextmanager
    async def connect(target, debug=False, on_disconnect=None):
        import asyncio as aio
        if open_["n"] > 0:
            raise ConnectionError("BlueZ: Operation already in progress")
        open_["n"] += 1
        open_["max"] = max(open_["max"], open_["n"])
        open_["targets"].append(target)

        class C:
            async def write_gatt_char(self, _uuid, data, response=True):
                fake.handle(bytes(data))

        link = Link(C())
        fake.link = link
        fake.reply(FX["devinfo_ret_mac_zeroed"])
        try:
            yield link
        finally:
            await aio.sleep(0.2)          # Abbau dauert - darf nicht abgewuergt werden
            open_["n"] -= 1

    devs = devices or [{"address": "AA:BB", "name": "JBL Live 770NC-LE", "rssi": -40, "connected": False,
                        "device": "BLEDEV-AA:BB"}]

    async def scan(_t):
        return [dict(d) for d in devs]

    be = Backend(rec, connect_fn=connect, scan_fn=scan)
    be.RETRY_S = 0.05
    be.start()
    return be, rec, open_


def _count(rec, kind):
    return sum(1 for k, _ in rec.events if k == kind)


def test_disconnect_then_reconnect_works():
    fake = FakeClient()
    be, rec, open_ = _start_tracking(fake)
    try:
        be.connect()
        rec.wait(lambda ev: _count(rec, "connected") == 1)
        be.disconnect()
        rec.wait(lambda ev: _count(rec, "disconnected") == 1 and any(k == "status" and d == "Getrennt" for k, d in ev))
        assert open_["n"] == 0, "Verbindung muss nach Trennen wirklich abgebaut sein"
        be.connect()
        rec.wait(lambda ev: _count(rec, "connected") == 2, timeout=8)
        be.disconnect(); be.connect()                       # schnelles Trennen+Verbinden
        rec.wait(lambda ev: _count(rec, "connected") == 3, timeout=8)
        assert open_["max"] == 1, "nie zwei Verbindungen gleichzeitig"
        assert open_["targets"][0] == "BLEDEV-AA:BB", "mit BLEDevice aus der Suche verbinden, nicht mit Adresse"
    finally:
        be.shutdown()


def test_switch_between_two_devices():
    fake = FakeClient()
    devs = [{"address": "AA:BB", "name": "JBL Live 770NC-LE", "rssi": -40, "connected": False, "device": "DEV1"},
            {"address": "CC:DD", "name": "JBL Live 770NC-LE", "rssi": -60, "connected": False, "device": "DEV2"}]
    be, rec, open_ = _start_tracking(fake, devs)
    try:
        lst = be.scan().result(5)
        assert [d["address"] for d in lst] == ["AA:BB", "CC:DD"]
        ev_devs = next(d for k, d in rec.events if k == "devices")
        assert all("device" not in d for d in ev_devs), "BLEDevice-Objekte nicht in die GUI reichen"
        be.connect("CC:DD")
        rec.wait(lambda ev: _count(rec, "connected") == 1)
        assert next(d for k, d in rec.events if k == "connected")["address"] == "CC:DD"
        assert open_["targets"][-1] == "DEV2"
        be.connect("AA:BB")
        rec.wait(lambda ev: _count(rec, "connected") == 2, timeout=8)
        assert [d for k, d in rec.events if k == "connected"][-1]["address"] == "AA:BB"
        assert open_["max"] == 1
    finally:
        be.shutdown()


def test_battery_alert_logic():
    from jblcli.backend import battery_alert as f
    seq = [(50, False), (21, False), (20, False), (19, False), (10, False), (9, False), (9, True), (25, False), (18, False)]
    out, last = [], None
    for lvl, ch in seq:
        m, last = f(lvl, ch, last)
        out.append(bool(m))
    assert out == [False, False, True, False, True, False, False, False, True]
    m, _ = f(5, False, None)
    assert "fast leer" in m                       # direkt unter 10 % -> dringende Meldung, nur eine


def test_scan_never_overlaps_connect():
    """'Suchen' waehrend des Verbindungsaufbaus darf nicht parallel laufen (BlueZ: InProgress)."""
    import asyncio as aio
    fake = FakeClient()
    busy = {"scan": 0, "conn": 0, "overlap": 0}

    @asynccontextmanager
    async def connect(target, debug=False, on_disconnect=None):
        busy["conn"] += 1
        busy["overlap"] += busy["scan"] > 0
        await aio.sleep(0.3)                      # langsamer Aufbau
        busy["conn"] -= 1

        class C:
            async def write_gatt_char(self, _uuid, data, response=True):
                fake.handle(bytes(data))

        link = Link(C())
        fake.link = link
        fake.reply(FX["devinfo_ret_mac_zeroed"])
        yield link

    async def scan(_t):
        busy["scan"] += 1
        busy["overlap"] += busy["conn"] > 0
        await aio.sleep(0.2)
        busy["scan"] -= 1
        return [{"address": "AA:BB", "name": "JBL Live 770NC-LE", "rssi": -40, "connected": False, "device": "D"}]

    rec = Recorder()
    be = Backend(rec, connect_fn=connect, scan_fn=scan)
    be.start()
    try:
        be.connect()
        f1 = be.scan(); f2 = be.scan()            # Nutzer klickt waehrend des Aufbaus zweimal "Suchen"
        rec.wait(lambda ev: any(k == "connected" for k, _ in ev))
        f1.result(5); f2.result(5)
        assert busy["overlap"] == 0
        be.scan().result(5)                       # nach dem Aufbau: Suche trotz bestehender Verbindung moeglich
    finally:
        be.shutdown()


def test_transport_connect_retries(monkeypatch):
    """Erster Aufbau scheitert (Timeout wie beim CSR-Stick), zweiter klappt."""
    import asyncio as aio
    import bleak
    from jblcli import transport

    tries = {"n": 0, "disc": 0}

    class FakeBleak:
        def __init__(self, addr, timeout=15.0, disconnected_callback=None):
            self.is_connected = False

            class S:
                def get_service(self, u):
                    return object()
            self.services = S()

        async def connect(self):
            tries["n"] += 1
            if tries["n"] == 1 or tries.get("always_fail"):
                raise aio.TimeoutError()
            self.is_connected = True

        async def disconnect(self):
            tries["disc"] += 1
            self.is_connected = False

        async def start_notify(self, *_):
            pass

        async def stop_notify(self, *_):
            pass

    monkeypatch.setattr(bleak, "BleakClient", FakeBleak)
    monkeypatch.setattr(transport, "RETRY_PAUSE_S", 0)

    async def run():
        async with transport.connect("X") as link:
            return link

    assert aio.run(run()) is not None
    assert tries["n"] == 2 and tries["disc"] >= 2          # halber Versuch + Ende sauber getrennt

    tries.update(n=0, disc=0, always_fail=True)              # scheitert immer -> klare Fehlermeldung

    async def run_fail():
        async with transport.connect("X", attempts=2):
            pass
    try:
        aio.run(run_fail())
        raise AssertionError("haette scheitern muessen")
    except ConnectionError as e:
        assert "2 Versuch" in str(e) and "TimeoutError" in str(e)
    assert tries["n"] == 2
