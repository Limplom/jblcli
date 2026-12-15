"""Dauerverbindung zum Kopfhoerer fuer die GUI (ohne Qt, damit testbar).

Laeuft in einem eigenen Thread mit eigener asyncio-Schleife. Ereignisse gehen ueber on_event(kind, data)
an die Oberflaeche - Aufruf erfolgt im Backend-Thread, die GUI muss sie selbst in ihren Thread holen.

kind: "status" (Text), "connected" (dict), "disconnected" (None), "state" (dict), "error" (Text)
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
from collections.abc import Callable

from . import catalog, transport
from .drivers import hp_bes as B
from .frames import Frame
from .i18n import t

log = logging.getLogger("jblcli.backend")


class Backend:
    POLL_S = 10.0    # Akku + Geraeuschmodus nachlesen (Tasten am Kopfhoerer)
    RETRY_S = 10.0   # Wartezeit vor neuem Verbindungsversuch

    def __init__(self, on_event: Callable[[str, object], None], *, address: str | None = None,
                 name_hint: str | None = None, connect_fn=None, scan_fn=None):
        self.on_event = on_event
        self.address = address          # zuletzt erfolgreiche Adresse (aus der Konfiguration)
        self.name_hint = name_hint      # bevorzugter Geraetename bei der Suche
        self._connect = connect_fn or transport.connect
        self._scan = scan_fn or transport.find_supported
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self.loop.run_forever, name="jblcli-ble", daemon=True)
        self.state: dict = {}
        self.link = None
        self.want_connected = False
        self._task: asyncio.Task | None = None
        self._lock = asyncio.Lock()  # ab Py3.10 nicht an eine Schleife gebunden
        self._ble = asyncio.Lock()   # Suche und Verbindungsaufbau nie gleichzeitig (BlueZ: InProgress)
        self._lost: asyncio.Event | None = None
        self._device: dict | None = None   # zuletzt gefundener Eintrag inkl. BLEDevice
        self._found: dict[str, dict] = {}

    # ---- aus dem GUI-Thread aufrufbar -----------------------------------------------------------------
    def start(self) -> None:
        self._thread.start()

    def connect(self, address: str | None = None) -> None:
        """Verbinden; address = Eintrag aus der Geraeteliste (sonst gemerktes/erstes gefundenes Geraet)."""
        self.want_connected = True
        asyncio.run_coroutine_threadsafe(self._restart(address), self.loop)

    def scan(self):
        """Geraeteliste neu suchen -> Ereignis 'devices'."""
        return asyncio.run_coroutine_threadsafe(self._scan_devices(), self.loop)

    def disconnect(self) -> None:
        self.want_connected = False
        asyncio.run_coroutine_threadsafe(self._stop_current(), self.loop)

    def send(self, frame: Frame):
        return asyncio.run_coroutine_threadsafe(self._send(frame), self.loop)

    def refresh(self):
        return asyncio.run_coroutine_threadsafe(self._refresh_safe(), self.loop)

    def shutdown(self, timeout: float = 5.0) -> None:
        self.want_connected = False
        fut = asyncio.run_coroutine_threadsafe(self._shutdown(), self.loop)
        try:
            fut.result(timeout)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout)

    # ---- Backend-Thread -------------------------------------------------------------------------------
    def _emit(self, kind: str, data: object = None) -> None:
        try:
            self.on_event(kind, data)
        except Exception:
            pass

    async def _stop_current(self) -> None:
        """Laufende Verbindung SAUBER beenden: bei bestehender Verbindung nicht abbrechen (cancel), sondern
        die Schleife verlassen lassen - sonst wird der BLE-Abbau mittendrin abgewuergt und BlueZ haelt die
        Verbindung bzw. einen Suchlauf fest (Ursache von 'nach Trennen keine Verbindung mehr')."""
        task = self._task
        if task is None or task.done():
            return
        if self.link is not None and self._lost is not None:
            self._lost.set()
        else:
            task.cancel()           # nur waehrend Suche/Warten
        try:
            await asyncio.wait_for(asyncio.shield(task), 20)
        except BaseException:  # noqa: BLE001
            pass

    async def _restart(self, address: str | None) -> None:
        want = self.want_connected
        self.want_connected = False
        await self._stop_current()
        self.want_connected = want
        if address is not None:
            d = self._found.get(address) or {"address": address, "name": None}
            self.address, self._device = address, d
            if d.get("name"):
                self.name_hint = d["name"]
        if self.want_connected:
            self._task = self.loop.create_task(self._run())

    async def _scan_devices(self) -> list[dict]:
        if self._ble.locked():
            self._emit("status", t("busy"))
        async with self._ble:
            return await self._scan_devices_locked()

    async def _scan_devices_locked(self) -> list[dict]:
        self._emit("status", t("scanning") + " …")
        try:
            found = await self._scan(6.0)
        except Exception as e:  # noqa: BLE001
            log.exception("Suche fehlgeschlagen")
            self._emit("error", t("scan_failed", err=e))
            found = []
        cur = self.address if self.link is not None else None
        devs = [{k: v for k, v in d.items()} for d in found]
        if cur and not any(d["address"] == cur for d in devs):
            devs.insert(0, {"address": cur, "name": self.name_hint or cur, "rssi": None, "connected": True})
        self._found = {d["address"]: d for d in devs}
        self._emit("devices", [{k: v for k, v in d.items() if k != "device"} for d in devs])
        self._emit("status", t("found_n", n=len(devs)) if devs else t("none_found"))
        return devs

    async def _shutdown(self) -> None:
        await self._stop_current()

    async def _pick_target(self, use_saved: bool):
        """Liefert (Adresse, Ziel) - Ziel ist BLEDevice wenn vorhanden (kein zweiter Scan in bleak noetig)."""
        if use_saved and self._device is not None and self._device.get("device") is not None:
            return self._device["address"], self._device["device"]
        if use_saved and self.address:
            return self.address, self.address
        self._emit("status", t("scanning") + " …")
        found = await self._scan(6.0)
        self._found = {d["address"]: d for d in found}
        self._emit("devices", [{k: v for k, v in d.items() if k != "device"} for d in found])
        if not found:
            raise ConnectionError(t("none_found"))
        pick = next((d for d in found if self.name_hint and d["name"] == self.name_hint), found[0])
        if self.name_hint and pick["name"] != self.name_hint:
            log.info("Wunschgeraet %s nicht gefunden, nehme %s", self.name_hint, pick["name"])
        self._device = pick
        return pick["address"], pick.get("device") or pick["address"]

    async def _run(self) -> None:
        use_saved = True
        while self.want_connected:
            addr = None
            try:
                self._lost = asyncio.Event()
                lost = self._lost
                loop = self.loop
                stack = contextlib.AsyncExitStack()
                async with stack:
                    async with self._ble:     # Suche + Aufbau exklusiv, danach darf wieder gesucht werden
                        addr, target = await self._pick_target(use_saved)
                        self._emit("status", f"{t('connecting')}: {addr} …")
                        log.info("verbinde %s (gemerkt=%s)", addr, use_saved)
                        link = await stack.enter_async_context(
                            self._connect(target, on_disconnect=lambda: loop.call_soon_threadsafe(lost.set)))
                    info = await B.identify(link)
                    model = catalog.lookup(info.pid) if info.pid else None
                    if model is None or model.family != B.FAMILY:
                        raise ConnectionError(t("no_driver", name=info.name or addr))
                    self.link, self.address, self.state = link, addr, {}
                    self.name_hint = info.name or self.name_hint
                    log.info("verbunden: %s %s PID %s", addr, info.name, info.pid)
                    use_saved = True
                    link.listeners.append(self._on_frame)
                    self._emit("connected", {"address": addr, "name": info.name, "pid": info.pid,
                                             "model": model.name, "verified": model.status == catalog.VERIFIED})
                    await self._refresh(link, full=True)
                    while self.want_connected and not lost.is_set():
                        try:
                            await asyncio.wait_for(lost.wait(), self.POLL_S)
                        except asyncio.TimeoutError:
                            await self._refresh(link, full=False)
                if self.want_connected:
                    log.warning("Verbindung verloren")
                    self._emit("error", t("connection_lost"))
                    use_saved = False   # Adresse kann sich geaendert haben -> neu suchen
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 - jede Stoerung -> neuer Versuch
                log.warning("Verbindungsversuch %s fehlgeschlagen: %r", addr, e)
                self._emit("error", f"{type(e).__name__}: {e}" if str(e) else type(e).__name__)
                use_saved = False          # gemerkte Adresse/Geraet tot -> ab jetzt immer frisch suchen
                self._device = None
            finally:
                if self.link is not None:
                    self.link = None
                    self._emit("disconnected")
            if self.want_connected:
                self._emit("status", t("retry_in", s=int(self.RETRY_S)))
                await asyncio.sleep(self.RETRY_S)
        log.info("Verbindungsschleife beendet")
        self._emit("status", t("disconnected"))

    def _on_frame(self, f: Frame) -> None:
        if B.apply_frame(self.state, f):
            self._emit("state", dict(self.state))

    async def _refresh(self, link, full: bool) -> None:
        reads = B.STATUS_READS if full else ((B.req_battery, B.CMD_BATTERY), (B.req_anc, B.CMD_ANC))
        for req, cmd in reads:
            async with self._lock:
                try:
                    await link.request(req(), {cmd}, timeout=3.0)
                except TimeoutError:
                    pass  # einzelne fehlende Antwort ist kein Abbruchgrund
        if full:
            self._emit("state", dict(self.state))

    async def _refresh_safe(self) -> None:
        if self.link is not None:
            await self._refresh(self.link, full=True)

    async def _send(self, frame: Frame) -> bool:
        link = self.link
        if link is None:
            self._emit("error", t("not_connected"))
            return False
        try:
            B.guard(frame)
            async with self._lock:
                await link.request(frame, {frame.cmd, B.CMD_ACK}, timeout=3.0)
            return True
        except Exception as e:  # noqa: BLE001
            self._emit("error", t("send_failed", err=e))
            self._emit("state", dict(self.state))  # Oberflaeche auf echten Stand zuruecksetzen
            return False


from .i18n import t as _t  # noqa: E402


def battery_alert(level: int | None, charging: bool, last: int | None, thresholds=(20, 10)) -> tuple[str | None, int | None]:
    """Entscheidet ueber Akku-Warnungen. last = zuletzt gewarnte Schwelle (None = noch keine).
    Warnt einmal pro Schwelle beim Unterschreiten; zuruecksetzen beim Laden oder wenn der Akku wieder
    deutlich (5 %) ueber der hoechsten Schwelle liegt. Rueckgabe (Meldung oder None, neues last)."""
    if level is None:
        return None, last
    if charging or level >= max(thresholds) + 5:
        return None, None
    hit = [t for t in sorted(thresholds) if level <= t]
    if not hit:
        return None, last
    th = hit[0]                     # niedrigste unterschrittene Schwelle
    if last is not None and th >= last:
        return None, last           # fuer diese (oder eine niedrigere) Schwelle schon gewarnt
    msg = _t("battery_warn", n=level) if th > min(thresholds) else _t("battery_crit", n=level)
    return msg, th
