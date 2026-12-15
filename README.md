# jblcli

**Control JBL headphones without the JBL app** – command line and a small desktop GUI with a tray icon,
for **Linux, Windows and macOS**, over Bluetooth Low Energy.

🇩🇪 [Deutsche Fassung](README.de.md)

> ⚠️ **Unofficial.** Not affiliated with, endorsed or supported by JBL or Harman International.
> "JBL" is a trademark of Harman International Industries. Use at your own risk.

## Status

| Model | Status |
|---|---|
| **JBL Live 770NC** | ✅ tested on real hardware (Ubuntu + macOS; Windows 11: see below) |
| other models of the same family (`hp-bes`, ~80 IDs incl. Live 775NC) | 🟡 should work, untested – writing needs `--force` |
| other families (Tune, Tour, Flip, Charge, …) | ⚪ recognised, no driver yet |

Have a different JBL device? See [Contributing](#contributing) – a Bluetooth capture is enough to add it.

## Features

- Noise control: **ANC / Ambient Aware / TalkThru / off**
- **Equalizer**: all six presets (Studio, Bass, Club, Extreme Bass, Vocal, Jazz) or your own 10-band curve (±6 dB)
- **Spatial Sound** (music / movie / gaming / off) and **Low Volume Dynamic EQ**
- Battery level, **low-battery desktop notification** (20 % and 10 %)
- GUI: small window + **tray menu**, keeps the connection open → instant switching, follows button presses on
  the headphones, multiple devices, optional autostart
- **12 languages** (en, de, es, fr, it, ja, ko, nl, pt, ru, tr, zh) – feature names taken from the official app
- Safety: factory reset and power-off commands are blocked, firmware updates are not supported

## Install

Needs [uv](https://docs.astral.sh/uv/) (it fetches a suitable Python by itself).

**Linux / macOS**
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh          # once
git clone https://github.com/<you>/jblcli && cd jblcli
uv sync --extra gui            # without "--extra gui" for the command line only
uv run jblcli-gui              # GUI
uv run jblcli-gui --install-menu   # Linux: add "JBL Control" to the app menu
```

**Windows 10/11** (PowerShell)
```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"   # once, then reopen PowerShell
git clone https://github.com/<you>/jblcli; cd jblcli     # or: "Code → Download ZIP" and unpack
uv sync --extra gui
uv run jblcli-gui
uv run jblcli-gui --install-menu   # adds "JBL Control" to the Start menu (starts without a console window)
```
Windows 11 hides new tray icons: click **^** next to the clock, or pin it via Settings → Personalization →
Taskbar → Other system tray icons.

**Close the JBL app on your phone first** – the headphones accept only one control connection at a time.
macOS: the terminal needs Bluetooth permission (System Settings → Privacy & Security → Bluetooth).
Ubuntu/GNOME: the tray icon needs the "AppIndicator" extension (preinstalled on Ubuntu).
Windows: Bluetooth must be on; no pairing in the Windows settings is needed for the control connection
(audio pairing as usual is fine).

## Command line

```bash
uv run jblcli scan                   # JBL devices nearby
uv run jblcli status                 # battery, noise control, EQ, spatial sound (finds the device itself)
uv run jblcli anc ambient            # off | anc | ambient | talkthru
uv run jblcli eq vocal               # studio | bass | club | extreme-bass | vocal | jazz
uv run jblcli eq --custom 3,2,1,0,0,0,0,1,2,3
uv run jblcli spatial film           # off | musik | film | gaming
uv run jblcli lowvol on
uv run jblcli -a <ADDRESS> --debug status   # specific device, show all bytes
uv run jblcli models --search tour   # offline: which models are known
uv run jblcli frame anc talkthru     # offline: show the bytes, send nothing
```

## How it works

JBL devices expose a vendor GATT service `65786365-6c70-6f69-6e74-2e636f6d0000` ("excelpoint.com").
Commands are frames `AA <cmd> <len> <payload>` (some with a 16-bit length), no checksum. The command set differs
per chip family, so there is one driver per family in `src/jblcli/drivers/`.

The protocol was worked out from the publicly available Android apps (JBL Headphones 5.38.2, JBL Portable
6.9.33) and **verified byte by byte against a Bluetooth capture** of the official app talking to a Live 770NC.
Details: [docs/PROTOCOL.md](docs/PROTOCOL.md) (German). No code from the apps or from GPL projects is included.

## Troubleshooting

- **Connects sometimes, then times out (Linux):** cheap USB dongles (`lsusb`: `0a12:0001 Cambridge Silicon
  Radio`, mostly clones) often fail to set up a BLE connection while a scan is running. jblcli retries 3× and
  never scans while connecting. If it still fails: close the Bluetooth settings window (it scans continuously,
  `bluetoothctl show` → `Discovering: yes`) and `sudo systemctl restart bluetooth`. A dongle with an Intel or
  Realtek chip (BT 5.x) fixes it for good.
- The headphones change their BLE address regularly – that is normal; jblcli searches by name.
- GUI log and settings: Linux `~/.config/jblcli/`, macOS `~/Library/Application Support/jblcli/`,
  Windows `%APPDATA%\jblcli\`.
- **Windows: not found / no connection:** make sure Bluetooth is on and the JBL app on your phone is closed;
  `uv run jblcli --debug scan` shows what Windows sees. Some older USB dongles on Windows don't do BLE at all.

## Contributing

- **New device:** run `uv run jblcli --debug -a <ADDRESS> info` and open an issue with the output. For full
  support, an Android HCI snoop log of the official app (developer options → "Bluetooth HCI snoop log") while
  switching each setting once is ideal – **remove your device's MAC address before posting**.
- **Translations:** feature names come from the JBL app (`tools/gen_i18n.py`), the remaining texts are in
  `src/jblcli/i18n.py`. Only English and German were reviewed by a native speaker – corrections welcome.
- Tests: `uv run pytest` (no hardware needed; they check that jblcli produces exactly the bytes the app sends).
  CI runs them on Linux, macOS and Windows.

## About this project

Written with heavy use of AI assistance – reverse engineering, code, tests and docs. It is released into the
**public domain** ([Unlicense](LICENSE)): fork it, change it, sell it, no attribution required.

Data derived from the official apps (`src/jblcli/catalog.json`: model IDs/names; `src/jblcli/locales/app.json`:
~30 short UI terms) is included for interoperability. If you are a rights holder and object, please open an
issue.
