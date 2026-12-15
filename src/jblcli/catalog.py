"""Modellkatalog (aus den Apps generiert) + Pruefstatus (von Hand gepflegt)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources

VERIFIED = "verified"      # am echten Geraet getestet
SAME_FAMILY = "family"     # Treiber vorhanden, Modell nicht getestet -> nur lesen ohne --force
UNSUPPORTED = "none"       # kein Treiber fuer diese Familie

DRIVER_FAMILIES = {"hp-bes"}  # Familien, fuer die es einen Treiber gibt


@dataclass(frozen=True)
class Model:
    pid: str
    name: str | None
    kind: str
    family: str
    raw: dict

    @property
    def status(self) -> str:
        if self.pid in _verified():
            return VERIFIED
        if self.family in DRIVER_FAMILIES:
            return SAME_FAMILY
        return UNSUPPORTED


def _load(name: str) -> dict:
    return json.loads(resources.files("jblcli").joinpath(name).read_text(encoding="utf-8"))


_cache: dict[str, dict] = {}


def _catalog() -> dict:
    if "c" not in _cache:
        _cache["c"] = _load("catalog.json")["models"]
    return _cache["c"]


def _verified() -> dict:
    if "v" not in _cache:
        _cache["v"] = _load("verified.json")["models"]
    return _cache["v"]


def lookup(pid: str) -> Model | None:
    pid = pid.upper()
    m = _catalog().get(pid)
    if not m:
        return None
    return Model(pid=pid, name=m.get("name"), kind=m["kind"], family=m["family"], raw=m)


def all_models() -> list[Model]:
    return [m for p in _catalog() if (m := lookup(p)) is not None]


def find_by_name(name: str) -> list[Model]:
    """Fuer die Geraetesuche: BLE-Name -> Kandidaten (Name ist nicht eindeutig, PID entscheidet)."""
    n = name.lower().replace("jbl", "").replace(" ", "").replace("-le", "")
    out = []
    for m in all_models():
        mn = (m.name or "").lower().replace("jbl", "").replace(" ", "")
        if mn and (mn == n or n.startswith(mn)):
            out.append(m)
    return out
