# jblcli

JBL-Kopfhörer ohne JBL-App steuern – Kommandozeile und kleine Oberfläche mit Leisten-Symbol für **Linux**,
**macOS** und **Windows**, über Bluetooth LE. 🇬🇧 [English](README.md)

> ⚠️ **Inoffiziell.** Nicht mit JBL oder Harman International verbunden, nicht von ihnen unterstützt.
> „JBL“ ist eine Marke von Harman International Industries. Nutzung auf eigene Gefahr.

> Status **0.6.0**: JBL Live 770NC am echten Gerät geprüft (Ubuntu + macOS), Windows 11 in Arbeit, GUI mit Leisten-Symbol,
> 12 Sprachen. Andere Modelle: siehe Prüfstatus.

**Lizenz:** gemeinfrei ([Unlicense](LICENSE)) – forken, ändern, verkaufen, ohne Namensnennung. Mit starker
KI-Unterstützung entstanden.

## Wie es funktioniert
JBL steuert seine Geräte über einen eigenen BLE-Dienst `65786365-6c70-6f69-6e74-2e636f6d0000`
(„excelpoint.com“). Rahmen: `AA <cmd> <len> <payload>`, ohne Prüfsumme. Die Befehlstabellen unterscheiden
sich je Gerätefamilie → ein Treiber pro Familie (`src/jblcli/drivers/`).

Quellen: dekompilierte offizielle Apps (JBL Headphones 5.38.2, JBL Portable 6.9.33), Details in
`docs/PROTOCOL.md`. Kein Code aus den Apps oder aus GPL-Projekten übernommen.

## Prüfstatus pro Modell
| Status | Bedeutung | Schreiben |
|---|---|---|
| geprüft | am echten Gerät getestet (`src/jblcli/verified.json`) | ja |
| gleiche Familie, ungeprüft | Treiber vorhanden, Modell nie getestet | nur mit `--force` |
| kein Treiber | Familie noch nicht umgesetzt | nein (nur Info) |

Gesperrt, auch mit `--force`: Werksreset (`0x95`), Ausschalten (`0x97`). Firmware-Updates: nicht vorgesehen.

## Familien (Katalog aus beiden Apps, 195 Produkt-IDs)
| Familie | PIDs | Treiber |
|---|---|---|
| hp-bes (z. B. Live 770NC) | 80 | ja (Live 770NC geprüft) |
| hp-protocol4 (Live/Tune x80, …) | 36 | – |
| spk-legacy (Flip, Charge, …) | 31 | – |
| hp-airoha | 21 | – |
| hp-protocol3 | 8 | – |
| spk-protocol4 | 8 | – |
| hp-avnera | 6 | – |
| hp-lea | 5 | – |

## Benutzung
```bash
uv sync                                     # mit "--extra gui" auch die Oberfläche
uv run jblcli status                        # sucht den Kopfhörer selbst
uv run jblcli models --search live          # Katalog (offline)
uv run jblcli frame anc ambient             # Bytes anzeigen, nichts senden
uv run jblcli scan                          # JBL-Geräte in der Nähe
uv run jblcli -a <ADRESSE> info             # Name, PID, Firmware, Akku
uv run jblcli -a <ADRESSE> anc              # Geräuschmodus lesen
uv run jblcli -a <ADRESSE> status           # Akku, Geräuschmodus, EQ, Raumsound, Low-Volume-EQ
uv run jblcli -a <ADRESSE> anc talkthru     # off|anc|ambient|talkthru (ungeprüft: --force)
uv run jblcli -a <ADRESSE> eq vocal         # studio|bass|club|extreme-bass|vocal|jazz
uv run jblcli -a <ADRESSE> spatial film     # off|musik|film|gaming
uv run jblcli -a <ADRESSE> lowvol on
uv run jblcli --debug -a <ADRESSE> info     # alle Rahmen hex
```
Nur **ein** Steuer-Client gleichzeitig: JBL-App am Handy vorher schließen.
macOS: Terminal braucht die Bluetooth-Freigabe (Systemeinstellungen → Datenschutz → Bluetooth).

## Katalog neu erzeugen (nach App-Update)
```bash
python3 tools/gen_catalog.py --headphones <apk>/x/assets --portable <portable>/x/assets \
  --hp-version 5.38.2 --portable-version 6.9.33
```

## Tests
`uv run pytest` – prüft nur, dass jblcli dieselben Bytes baut wie die App, nicht das Gerät.

## GUI (Fenster + Symbol in der Leiste)

```bash
uv sync --extra gui          # einmalig, lädt Qt (PySide6, ~200 MB)
uv run jblcli-gui            # oder: uv run jblcli gui
uv run jblcli-gui --install-menu   # Linux: Eintrag „JBL Steuerung“ im Startmenü
```

- Verbindet sich von selbst (merkt sich das Gerät in `~/.config/jblcli/gui.json`), hält die Verbindung offen
  → Umschalten ohne Wartezeit. Bei Abbruch neuer Versuch alle 10 s.
- Fenster: Geräuschmodus, EQ-Preset oder eigene 10-Band-Kurve (Regler, ±6 dB), Raumsound, Low-Volume-EQ, Akku.
- Leisten-Symbol: Schnellmenü (Geräuschmodus, EQ, Raumsound). Buchstabe im Symbol = aktueller Modus
  (A = ANC, U = Umgebung/Ambient, T = TalkThru). Fenster schließen = in die Leiste.
- Mehrere Geräte: Auswahlliste oben im Fenster bzw. Leisten-Menü „Gerät wechseln“, „Suchen“ aktualisiert.
- Akku-Warnung als Systembenachrichtigung bei 20 % und 10 % (abschaltbar), wieder scharf nach dem Laden.
- Logdatei für die Fehlersuche: `~/.config/jblcli/jblcli-gui.log` (macOS: `~/Library/Application Support/jblcli/`).
- Sprache: Auswahl im Fenster (Standard: Systemsprache), wechselt sofort. 12 Sprachen: en, de, es, fr, it,
  ja, ko, nl, pt, ru, tr, zh.
- Autostart: Haken im Fenster (Linux: `~/.config/autostart/jblcli-gui.desktop`, macOS: LaunchAgent).
- **Ubuntu/GNOME:** Leisten-Symbole brauchen die Erweiterung „AppIndicator“ (bei Ubuntu vorinstalliert).
- Die JBL-App am Handy darf nicht gleichzeitig verbunden sein.

## Bekannte Stolpersteine (Linux)

- **Billige USB-Bluetooth-Sticks** (`lsusb`: `0a12:0001 Cambridge Silicon Radio`, meist Nachbauten) verpassen
  gelegentlich den BLE-Verbindungsaufbau, besonders wenn parallel gesucht wird. jblcli versucht es daher
  3× und sucht nie gleichzeitig zum Verbindungsaufbau. Hilft das nicht: Bluetooth-Einstellungen schließen
  (sie suchen dauerhaft, `bluetoothctl show` → `Discovering: yes`), `sudo systemctl restart bluetooth`.
  Dauerhaft zuverlässiger: Stick mit Intel-/Realtek-Chip (BT 5.x).
- Der Kopfhörer wechselt seine BLE-Adresse – ohne `-a` sucht jblcli selbst (`uv run jblcli status`).

## Sprachen / Übersetzungen

- `src/jblcli/locales/app.json`: Bedienbegriffe aus der offiziellen App (Raumsound, TalkThru, …), damit die
  Funktionen genauso heißen wie dort. Neu erzeugen: `python tools/gen_i18n.py <jadx-Ausgabe>/resources/res`.
- `src/jblcli/i18n.py` (`OWN`): Texte, die es in der JBL-App nicht gibt. en/de geprüft, übrige Sprachen
  von Hand übersetzt und nicht muttersprachlich gegengelesen – Korrekturen willkommen.
- Neue Sprache: Code in `LANGUAGES` + Spalte in jeder `OWN`-Zeile; `tests/test_i18n.py` prüft Vollständigkeit
  und Platzhalter.

## Windows 10/11

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # einmalig, danach PowerShell neu öffnen
cd jblcli
uv sync --extra gui
uv run jblcli-gui
uv run jblcli-gui --install-menu   # Eintrag „JBL Control“ im Startmenü (startet ohne Konsolenfenster)
```
Autostart-Haken = Eintrag in `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, Einstellungen und Log in
`%APPDATA%\jblcli\`. Windows 11 versteckt neue Tray-Symbole hinter dem **^** neben der Uhr.
