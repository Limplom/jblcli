"""BLE-Verbindung (bleak) - laeuft gleich auf Linux (BlueZ) und macOS (CoreBluetooth).

Hinweise:
- Nur EIN Steuer-Client gleichzeitig: Ist die JBL-App am Handy verbunden, antwortet das Geraet
  hier evtl. nicht. App am Handy schliessen (auch im Hintergrund!).
- macOS liefert statt MAC-Adressen zufaellige UUIDs pro Mac; Linux echte (oft rotierende) Adressen.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

log = logging.getLogger("jblcli.transport")
RETRY_PAUSE_S = 1.5   # Pause zwischen Verbindungsversuchen

from .frames import NOTIFY_UUID, SERVICE_UUID, WRITE_UUID, Frame, FrameError, split_frames


async def scan(timeout: float = 6.0) -> list[dict]:
    found = await _discover(timeout)
    out = []
    for addr, (dev, adv) in found.items():
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = adv.local_name or dev.name or ""
        if SERVICE_UUID in uuids or "jbl" in name.lower():
            out.append({"address": addr, "name": name, "rssi": adv.rssi,
                        "has_jbl_service": SERVICE_UUID in uuids})
    return sorted(out, key=lambda d: -(d["rssi"] or -999))


class Link:
    def __init__(self, client, debug: bool = False):
        self._c = client
        self._q: asyncio.Queue[tuple[Frame, bytes]] = asyncio.Queue()
        self.debug = debug
        self.listeners: list = []  # werden fuer JEDEN empfangenen Rahmen aufgerufen (auch unaufgefordert)

    def _deliver(self, f: Frame, raw: bytes) -> None:
        self._q.put_nowait((f, raw))
        for cb in list(self.listeners):
            try:
                cb(f)
            except Exception:  # ein kaputter Listener darf die Verbindung nicht stoeren
                pass

    def _on_notify(self, _h, data: bytearray) -> None:
        raw = bytes(data)
        if self.debug:
            print(f"<< {raw.hex(' ').upper()}")
        try:
            for f in split_frames(raw):
                self._deliver(f, f.encode())
        except FrameError:
            self._deliver(Frame(0xFF, raw), raw)  # Rohdaten trotzdem weiterreichen

    async def send(self, frame: Frame) -> None:
        if self.debug:
            print(f">> {frame}")
        await self._c.write_gatt_char(WRITE_UUID, frame.encode(), response=True)

    async def request(self, frame: Frame, expect: set[int], timeout: float = 3.0) -> tuple[Frame, bytes]:
        while not self._q.empty():
            self._q.get_nowait()
        await self.send(frame)
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        try:
            while (left := end - loop.time()) > 0:
                f, raw = await asyncio.wait_for(self._q.get(), left)
                if f.cmd in expect:
                    return f, raw
        except asyncio.TimeoutError:
            pass
        raise TimeoutError(f"keine Antwort {sorted(hex(e) for e in expect)} auf {frame}")

    async def wait_for(self, expect: set[int], timeout: float) -> Frame | None:
        """Auf eine unaufgeforderte Nachricht warten (z. B. Geraeteinfo direkt nach dem Verbinden)."""
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        try:
            while (left := end - loop.time()) > 0:
                f, _ = await asyncio.wait_for(self._q.get(), left)
                if f.cmd in expect:
                    return f
        except asyncio.TimeoutError:
            pass
        return None


@asynccontextmanager
async def connect(address, debug: bool = False, on_disconnect=None, attempts: int = 3,
                  timeout: float = 15.0) -> AsyncIterator[Link]:
    """address: Adresse (str) oder BLEDevice aus find_supported().

    Mehrere Versuche: billige USB-Sticks (z. B. CSR-Nachbauten 0a12:0001) verpassen gelegentlich den
    BLE-Verbindungsaufbau, vor allem wenn parallel gesucht wird. Ein zweiter Versuch klappt dann meist."""
    from bleak import BleakClient
    from bleak.exc import BleakError

    cb = (lambda _c: on_disconnect()) if on_disconnect else None
    last: BaseException | None = None
    c = None
    for i in range(attempts):
        c = BleakClient(address, timeout=timeout, disconnected_callback=cb)
        try:
            await c.connect()
            break
        except (TimeoutError, asyncio.TimeoutError, BleakError, OSError) as e:
            last = e
            log.warning("Verbindungsversuch %d/%d fehlgeschlagen: %r", i + 1, attempts, e)
            try:
                await c.disconnect()   # halb aufgebaute Verbindung in BlueZ abraeumen
            except Exception:  # noqa: BLE001
                pass
            if "not found" in str(e).lower():
                break                  # Adresse existiert nicht (mehr) - Wiederholen bringt nichts
            await asyncio.sleep(RETRY_PAUSE_S)
    else:
        c = None
    if c is None or not c.is_connected:
        what = f"{type(last).__name__}: {last}" if last and str(last) else type(last).__name__ if last else "?"
        raise ConnectionError(f"keine Verbindung nach {attempts} Versuch(en) ({what}). "
                              "Tipp: Bluetooth-Einstellungen schliessen, JBL-App am Handy schliessen.")
    try:
        svc = c.services.get_service(SERVICE_UUID)
        if svc is None:
            raise RuntimeError("Geraet hat keinen JBL-Steuerdienst (excelpoint.com) - falsche Adresse?")
        link = Link(c, debug)
        await c.start_notify(NOTIFY_UUID, link._on_notify)
        try:
            yield link
        finally:
            if c.is_connected:
                try:
                    await c.stop_notify(NOTIFY_UUID)
                except Exception:  # noqa: BLE001
                    pass
    finally:
        try:
            await c.disconnect()
        except Exception:  # noqa: BLE001
            pass


async def find_supported(timeout: float = 6.0) -> list[dict]:
    """Unterstuetzte JBL-Geraete: zuerst schon verbundene (die senden keine Werbung mehr und waeren per
    Scan unsichtbar - typisch nach haengengebliebener Verbindung unter BlueZ), dann per Scan.
    Jeder Eintrag enthaelt 'device' (BLEDevice) - damit verbinden statt mit der Adresse, weil
    Kopfhoerer rotierende Zufallsadressen nutzen und BlueZ sonst erneut 10 s suchen muss."""
    from . import catalog

    def supported(name: str) -> bool:
        return bool({m.family for m in catalog.find_by_name(name or "")} & catalog.DRIVER_FAMILIES)

    out: dict[str, dict] = {}
    for d in await connected_devices():
        if supported(d["name"]):
            out[d["address"]] = d

    found = await _discover(timeout)
    if not out and not any(supported(a.local_name or d.name or "") for d, a in found.values()):
        found = await _discover(timeout)   # erste Suche nach Start findet oft nichts (Adapter wacht erst auf)
    for addr, (dev, adv) in found.items():
        name = adv.local_name or dev.name or ""
        if addr not in out and supported(name):
            out[addr] = {"address": addr, "name": name, "rssi": adv.rssi, "device": dev, "connected": False}
    return sorted(out.values(), key=lambda d: (not d["connected"], -(d["rssi"] or -999)))


async def _discover(timeout: float, tries: int = 3) -> dict:
    """BleakScanner.discover mit Wiederholung: BlueZ meldet 'InProgress', wenn ein vorheriger Suchlauf
    (z. B. eines abgebrochenen Verbindungsversuchs) noch nicht beendet ist."""
    from bleak import BleakScanner
    from bleak.exc import BleakError

    for i in range(tries):
        try:
            return await BleakScanner.discover(timeout=timeout, return_adv=True)
        except BleakError as e:
            if i == tries - 1 or "progress" not in str(e).lower():
                raise
            await asyncio.sleep(2.0)
    return {}


async def connected_devices() -> list[dict]:
    """Geraete mit JBL-Dienst, die das Betriebssystem schon per BLE verbunden hat (bleak >= 3.1)."""
    try:
        from bleak import BleakAdapter
    except ImportError:
        return []
    try:
        adapter = await BleakAdapter.get()
        devs = await adapter.get_connected_devices([SERVICE_UUID])
    except (NotImplementedError, Exception):  # noqa: BLE001 - nur ein Zusatzweg
        return []
    return [{"address": d.address, "name": d.name or "", "rssi": None, "device": d, "connected": True}
            for d in devs]
