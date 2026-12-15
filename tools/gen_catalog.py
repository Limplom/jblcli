#!/usr/bin/env python3
"""Erzeugt src/jblcli/catalog.json aus den Modelllisten der beiden offiziellen JBL-Apps.

Eingaben (aus den APKs entpackt, nicht im Repo):
  JBL Headphones: assets/product_list.json
  JBL Portable:   assets/product_list_config.json  (+ SupportDevices.json fuer Serien)

Aufruf:
  python3 tools/gen_catalog.py --headphones <.../apk-x/x/assets> --portable <.../portable-y/x/assets>

Nur Fakten aus den App-Dateien; ob ein Modell mit jblcli funktioniert, steht NICHT hier,
sondern in src/jblcli/verified.json (von Hand, nur nach Test am echten Geraet).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def family_headphones(p: dict) -> str:
    ctl = " ".join(p.get("cmdCtrlList", []))
    if ".protocol4." in ctl:
        return "hp-protocol4"
    if ".protocol3." in ctl:
        return "hp-protocol3"
    if ".bes." in ctl:
        return "hp-bes"
    if ".airoha." in ctl:
        return "hp-airoha"
    if ".lea." in ctl:
        return "hp-lea"
    plat = (p.get("platform") or "?").lower()
    return f"hp-{plat}"


def family_portable(p: dict) -> str:
    if "PROTOCOL_4" in p.get("features", []):
        return "spk-protocol4"
    return "spk-legacy"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--headphones", required=True, type=Path)
    ap.add_argument("--portable", required=True, type=Path)
    ap.add_argument("--hp-version", default="?")
    ap.add_argument("--portable-version", default="?")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "src/jblcli/catalog.json")
    a = ap.parse_args()

    models: dict[str, dict] = {}

    hp = json.loads((a.headphones / "product_list.json").read_text())["defaults"]
    for p in hp:
        for i, pid in enumerate(p.get("pidS", [])):
            pid = pid.upper()
            models[pid] = {
                "name": p["name"],
                "kind": "headphones",
                "app": "JBL Headphones",
                "family": family_headphones(p),
                "chip": p.get("platform"),
                "transport": p.get("connectType"),
                "region": (p.get("pidSType") or [None] * (i + 1))[i] if i < len(p.get("pidSType", [])) else None,
                "eq_gain_range": p.get("eqGainRange"),
                "features": sorted({f[0] if isinstance(f, list) else str(f) for f in p.get("isSupportConfig", [])}),
                "control_class": (p.get("cmdCtrlList") or [None])[0],
            }

    series = {}
    sd = a.portable / "SupportDevices.json"
    if sd.exists():
        for s in json.loads(sd.read_text())["seriesList"]:
            for prod in s["products"]:
                series[prod["pid"].upper()] = s["seriesName"]

    pl = json.loads((a.portable / "product_list_config.json").read_text())["productList"]
    for p in pl:
        pid = p["pid"].upper()
        if pid in models:  # gleiche PID in beiden Apps -> Kopfhoerer-Eintrag behalten, Hinweis setzen
            models[pid]["also_in_portable"] = True
            continue
        models[pid] = {
            "name": p.get("modelName") or p["deviceName"],
            "kind": "speaker",
            "app": "JBL Portable",
            "family": family_portable(p),
            "chip": p.get("platform"),
            "transport": p.get("protocol"),
            "series": series.get(pid),
            "features": sorted(p.get("features", [])),
        }
    for pid, s in series.items():  # Modelle nur in SupportDevices.json
        models.setdefault(pid, {"name": None, "kind": "speaker", "app": "JBL Portable",
                                "family": "spk-legacy", "series": s, "features": []})

    out = {
        "_source": {"JBL Headphones": a.hp_version, "JBL Portable": a.portable_version,
                    "note": "generiert von tools/gen_catalog.py - nicht von Hand bearbeiten"},
        "models": dict(sorted(models.items())),
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    fam: dict[str, int] = {}
    for m in models.values():
        fam[m["family"]] = fam.get(m["family"], 0) + 1
    print(f"{len(models)} PIDs -> {a.out}")
    for k, v in sorted(fam.items(), key=lambda x: -x[1]):
        print(f"  {v:3}  {k}")


if __name__ == "__main__":
    main()
