# JBL Live 770NC – Steuerprotokoll (statische Analyse)

Quelle: JBL Headphones **5.38.2** (`jbl.stc.com`, versionCode 260928180), APK aus dem Play Store
(2026-12-14), dekompiliert mit jadx 1.5.7.

**Status:** Der erste Teil ist die statische Analyse aus dem App-Code. Der Abschnitt „Mitschnitt … BESTÄTIGT“
weiter unten gibt den am echten Gerät bestätigten Stand wieder und hat bei Widersprüchen Vorrang.
Ungeklärte Stellen sind als OFFEN markiert.

## Gerät laut App-Konfiguration (`assets/product_list.json`)
- Name „JBL Live 770NC“, PIDs `20CE` (GLOBAL) / `20CF` (CN); 775NC = PID `2124`, gleiche Klasse
- `platform: Bes` (BES-Chip, nicht Airoha!), `connectType: BLE`, `earphoneType: 0` (Bügelkopfhörer)
- Steuerklasse `com.harman.cmdctrl.imp.control.u3.bes.Live770NCControl` → `BesBasicControl`
  → `com.harman.bluetooth.imp.control.BesDeviceStatusControl` → Befehlsbau in `reqimp/CmdGen`
- EQ-Verstärkungsbereich −6 … +6 dB; OTA über `BesOtaService`
- UI-Funktionen: `assets/config/dash4/jbl_live_770nc.json`

## Transport (`com/harman/bluetooth/constantsimp/Constants.java`)
- GATT-Dienst `65786365-6c70-6f69-6e74-2e636f6d0000` („excelpoint.com“)
- `…0001` Gerät → App (Notify), `…0002` App → Gerät (Write), `…0003` „raw rxtx“ (OFFEN)
- `UNIT_DATA_LENGTH = 79` (Stückelung langer Nutzdaten)

## Rahmenformat (`com/harman/commands/CmdBase.java`)
```
AA <cmd> <len> <payload…>                       combine(hdr, payload)
AA <cmd> 00                                     combine(hdr)        (ohne Nutzdaten)
AA <cmd> <len> <anzahl_pakete> <payload…>       combine(hdr, payload, 79)  (z. B. Custom-EQ)
AA <cmd> 01 00                                  combineSub(hdr)     (z. B. Akku)
```
Keine Prüfsumme. Zahlen: int32 little-endian; float32 IEEE in **little-endian** (Bytes nach big-endian-Bau
umgedreht, `ArrayUtil.float2bytes`).

## Befehle (`reqimp/CommandHeader.java`, Auszug)
| Byte | Name | Hinweis |
|---|---|---|
| 0x01 | SET_APP_ACK | Bestätigung an das Gerät |
| 0x11 | REQ_DEV_INFO | |
| 0x25 | REQ_GET_BATTERY_INFO | `AA 25 01 00` |
| 0x31 | SET_ANC (altes Protokoll) | |
| 0x32 | SET_AA_MODE (altes Protokoll) | |
| 0x33 | SET_AUTO_OFF | V2: `[an/aus, short Minuten]` |
| 0x35 | SET_AUTO_PLAY_PAUSE | |
| 0x40 | SET_EQ_PRESET | `AA 40 01 <index>` |
| 0x41 | SET_CUSTOME_EQ | siehe unten |
| 0x42 | REQ_CUSTOM_EQ | |
| 0x21 | REQ_DEV_STATUS | |
| 0x71/0x72 | Gesten setzen/lesen | |
| 0x91 | ANC_MODES (neues Protokoll) | siehe unten |
| 0x93 | Sprachansagen-Sprache | |
| 0x94 | Seriennummer | |
| 0x95 | **FACTORY_RESET** | nie senden |
| 0x96 | Standby-Modus | |
| 0x97 | **Ausschalten** | |
| 0x98 | VoiceAware setzen/lesen | |

### Geräuschmodus (`BesDeviceStatusControl.setAncSetting`)
Neues Protokoll (alles außer `VERSION_OLD`/Club 950):
- Aus: `AA 91 01 13`
- ANC: `AA 91 07 10 01 01 02 00 03 00`
- TalkThru (filter 2): `AA 91 07 10 01 00 02 00 03 01`
- Ambient Aware (filter 3): `AA 91 07 10 01 00 02 01 03 00`
- Abfragen: `AA 91 01 11`; Untermodi: `AA 91 01 01`
OFFEN: welche Protokollversion der Live 770NC meldet (alt = 0x31/0x32, neu = 0x91).

### Eigener EQ (`CmdGen.generateSetCustomEqCmd`, Befehl 0x41)
Nutzdaten = 19 + 16 × Bänder Bytes:
```
[0] preset index   [1] eq category   [2..5] calib f32   [6] sampleRate
[7..10] gain0 f32  [11..14] gain1 f32  [15..18] band count i32
pro Band (16 B): type i32, gain f32, fc f32, q f32
```
Dazu `combine(…, 79)` → Byte 3 = Anzahl 79-Byte-Pakete. OFFEN: Werte für calib/sampleRate/gain0/gain1/type
(aus `CustomEQ`-Aufbau bzw. Mitschnitt holen).

## Nächster Schritt
Mitschnitt (HCI-Snoop) mit dem echten Kopfhörer: jeden Schalter einmal, dann Bytes mit dieser Tabelle
abgleichen und OFFEN-Punkte schließen. Ergebnis: siehe unten.

---
# JBL Portable 6.9.33 (Lautsprecher) – erster Blick

APK `com.harman.ble.jbllink` 6.9.33 (versionCode 260724202),
dekompiliert mit jadx (85 Dekompilierfehler, Kern lesbar).

- **Gleicher GATT-Dienst** `65786365-…0000`, RX `…0001`, TX `…0002` (`com/harman/sdk/setting/AppConfig.java`).
- **Gleicher Rahmenkopf `AA`** (`BaseCommand`: identifier = -86 = 0xAA, `AA <cmd> <len> <payload>`),
  aber **eigener Befehlssatz**: z. B. Akku = `0x13`, Antwort `0x12` (Kopfhörer-App: `0x25`).
  → Rahmen gemeinsam, Befehlstabellen pro App/Familie getrennt.
- Daneben **Protokoll 4** (`com/harman/sdk/protocol4/…`, `BaseP4Command`) – OFFEN.
- Transportarten laut `DeviceProtocol`: BLE, SPP, GATT_BR_EDR, LE_AUDIO, WIFI, USB, CABLE.
- Modelllisten: `assets/SupportDevices.json` (25 Modelle, 9 Serien: Boombox, Charge, Clip, Flip, Go, Grip,
  Pulse, Tuner, Xtreme) + `assets/product_list_config.json` (39 Einträge; Plattform Vimicro 25, CSR 6,
  QCC 4, MTK 2, TWS 2; Transport BLE 33, GATT_BR_EDR 4, SPP 2). EQ-Voreinstellungen je Modell in `assets/*_preset_eq.json`.
- Externe Referenzen (nur Doku lesen; Code-Lizenz beachten): openjbl (MIT), JBLControl (MIT),
  SoundCtrl (GPL-3.0 → kein Code übernehmen).

---
# Mitschnitt JBL App → Live 770NC (2026-12-14) – BESTÄTIGT

HCI-Snoop (Modus `full`) auf einem Android-Testgerät, App „JBL Headphones“ 5.38.2, Kopfhörer Akku 90 %.
Testdaten daraus: `tests/fixtures/live770nc_capture.json` (Geräte-MAC genullt). Der Rohmitschnitt wird
nicht veröffentlicht (enthält Geräteadressen).

**Transport bestätigt:** App schreibt per ATT Write Request auf `…0002` (Handle 0x39), Gerät antwortet per
Notify auf `…0001` (Handle 0x35). Jede Antwort spiegelt den Befehl mit Unterbefehl „Antwort“.

| Funktion | App → Gerät | Gerät → App |
|---|---|---|
| ANC | `AA 91 07 10 01 01 02 00 03 00` | `AA 91 07 12 01 01 02 00 03 00` |
| Ambient Aware | `AA 91 07 10 01 00 02 01 03 00` | `AA 91 07 12 …` gleich |
| TalkThru | `AA 91 07 10 01 00 02 00 03 01` | `AA 91 07 12 …` gleich |
| Umgebungskontrolle aus (Hauptschalter) | `AA 91 01 13` | `AA 91 07 12 01 00 02 00 03 00` |
| Modus abfragen | `AA 91 01 11` | `AA 91 07 12 …` |
| Akku | `AA 25 01 00` | `AA 25 0D 01 00 00 5A 5A …` (links/rechts 90 %) |
| Raumsound an + Musik/Film/Gaming | `AA 9D 03 00 01 01/02/03` | `AA 9D 03 02 01 0x` |
| Raumsound aus | `AA 9D 03 00 00 01` | `AA 9D 03 02 00 01` |
| Low-Volume-EQ an/aus | `AA 9E 02 00 01/00` | `AA 9E 02 02 01/00` |
| EQ-Preset (ganze Kurve) | `AA A2 74 00 03 <idx> …` | `AA A2 74 00 04 <idx> …` |
| EQ abfragen (aktuell/Index) | `AA A2 02 01 FF` / `… 01 <idx>` | `AA A2 <len16> 04 …` |
| Geräteinfo (beim Verbinden unaufgefordert) | – | `AA 12 25 'JBL Live 770NC-' CE 20 …` |

**Korrekturen gegenüber der rein statischen Analyse:**
1. **EQ-Preset läuft NICHT über `0x40`**, sondern über `0xA2` mit der kompletten 10-Band-Kurve
   (Klasse `EQCmd`, nicht `CmdGen`). `0x40` kam im Mitschnitt nie vor.
2. **2-Byte-Längenfeld (LE)** bei `0x13` und bei `0xA2`-Kurven (`AA A2 74 00 …`), 1 Byte bei der
   `0xA2`-Anfrage (`AA A2 02 01 FF`). Vorher ging die Spezifikation von 1 Byte überall aus.
3. **EQ-Kurvenformat korrekt:** `03|04 idx calib(f32) sr(u8=0x30) gainL(f32) gainR(f32) n(u8)` + n × 10 Byte
   `typ(u8) gain(f32 LE) fc(f32 LE) q(u8)` — **10 Byte pro Band**, nicht 16 wie in `CmdGen.generateSetCustomEqCmd`
   (das ist ein anderer, hier unbenutzter Pfad). Typ immer 1, q-Byte immer 10.
4. Raumsound (`0x9D`) und Low-Volume-EQ (`0x9E`) waren vorher gar nicht beschrieben.

**EQ-Presets Live 770NC** (Index → Kurve dB @ 32/64/125/250/500/1k/2k/4k/8k/16k Hz):
STUDIO 7 `-2 -1 -1 -0.5 0 0 0 0 0 0` · BASS 3 `4 4 3 2.5 0.5 0 0 0 0 0` · CLUB 6 `2 1.5 1 0 0 0 0 1 1 2` ·
EXTREME BASS 9 `4 4.5 4.5 3.5 -1 0 0 2 2 0` · VOCAL 2 `-1.5 -3 -3 1 3.5 3.5 3 1.5 0 -1.5` ·
JAZZ 1 `4 3 1 2.5 -1.5 -1.5 0 1 3 4`. App-Reihenfolge: STUDIO BASS CLUB EXTREME-BASS VOCAL JAZZ.

**Weiter OFFEN:**
- Eigene EQ-Kurve: welchen Index nutzt die App dafür (Kandidaten 0x00, 0xC9/0xCA aus den Abfragen)?
- Bedeutung q-Byte (10 = Q 1.0?) und Band-Typ 1.
- `0x13`-Antwort (67 Byte, Feature-/Statusliste), `0x9B`, `0xA0`, `0xA5`, `0xA8`, `0x61`/`0xEE` (Uhrzeit-Sync?),
  `0x83` Smart Switch, `0x77` Gesten, `0x98` VoiceAware, `0x93` Sprachansagen, `0x94` Seriennummer.
- Firmware-Version aus `0x12` (Bytes 29–31) gegen App-Anzeige prüfen.
- Inzwischen erledigt: jblcli steuert den Live 770NC direkt (Ubuntu + macOS, 2026-12-14).
