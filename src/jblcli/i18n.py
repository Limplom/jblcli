"""Sprachen der GUI.

Zwei Quellen:
  locales/app.json  Begriffe aus der offiziellen App "JBL Headphones" (tools/gen_i18n.py) - dadurch heissen
                    Funktionen genau wie in der JBL-App.
  OWN (unten)       Texte, die es in der JBL-App nicht gibt (Autostart, Geraetewechsel, Statusmeldungen …).
                    en/de geprueft, uebrige Sprachen von Hand uebersetzt, aber nicht muttersprachlich
                    gegengelesen - Korrekturen willkommen.
Fehlt ein Text in einer Sprache, wird Englisch genommen.
"""
from __future__ import annotations

import json
import locale
import os
import sys
from importlib import resources

LANGUAGES = {  # Code -> Name in der eigenen Sprache
    "en": "English", "de": "Deutsch", "es": "Español", "fr": "Français", "it": "Italiano",
    "ja": "日本語", "ko": "한국어", "nl": "Nederlands", "pt": "Português", "ru": "Русский",
    "tr": "Türkçe", "zh": "简体中文",
}
DEFAULT = "en"

_L = ("en", "de", "es", "fr", "it", "ja", "ko", "nl", "pt", "ru", "tr", "zh")


def _row(*texts: str) -> dict[str, str]:
    assert len(texts) == len(_L)
    return dict(zip(_L, texts))


OWN: dict[str, dict[str, str]] = {
    "app_title": _row("JBL Control", "JBL Steuerung", "Control JBL", "Contrôle JBL", "Controllo JBL",
                      "JBL コントロール", "JBL 컨트롤", "JBL-bediening", "Controlo JBL", "Управление JBL",
                      "JBL Kontrol", "JBL 控制"),
    "choose_device": _row("Choose device …", "Gerät wählen …", "Elegir dispositivo …", "Choisir un appareil …",
                          "Scegli dispositivo …", "デバイスを選択…", "장치 선택…", "Apparaat kiezen …",
                          "Escolher dispositivo …", "Выберите устройство…", "Cihaz seç…", "选择设备…"),
    "devices_tooltip": _row("JBL devices found – selecting one connects to it",
                            "Gefundene JBL-Geräte – Auswahl verbindet",
                            "Dispositivos JBL encontrados: al elegir uno se conecta",
                            "Appareils JBL trouvés – la sélection connecte",
                            "Dispositivi JBL trovati – la selezione connette",
                            "見つかったJBLデバイス – 選択すると接続します", "찾은 JBL 장치 – 선택하면 연결됩니다",
                            "Gevonden JBL-apparaten – selecteren maakt verbinding",
                            "Dispositivos JBL encontrados – selecionar liga",
                            "Найденные устройства JBL – выбор подключает",
                            "Bulunan JBL cihazları – seçince bağlanır", "找到的 JBL 设备 – 选择即连接"),
    "scan_tooltip": _row("Search for JBL devices nearby", "Nach JBL-Geräten in der Nähe suchen",
                         "Buscar dispositivos JBL cercanos", "Rechercher des appareils JBL à proximité",
                         "Cerca dispositivi JBL nelle vicinanze", "近くのJBLデバイスを検索", "주변 JBL 장치 검색",
                         "Zoeken naar JBL-apparaten in de buurt", "Procurar dispositivos JBL próximos",
                         "Искать устройства JBL поблизости", "Yakındaki JBL cihazlarını ara", "搜索附近的 JBL 设备"),
    "unverified": _row("untested", "ungeprüft", "sin probar", "non testé", "non testato", "未検証", "미검증",
                       "niet getest", "não testado", "не проверено", "test edilmedi", "未验证"),
    "switching": _row("Switching device …", "Wechsle Gerät …", "Cambiando de dispositivo …",
                      "Changement d'appareil …", "Cambio dispositivo …", "デバイスを切り替え中…", "장치 전환 중…",
                      "Apparaat wisselen …", "A mudar de dispositivo …", "Переключение устройства…",
                      "Cihaz değiştiriliyor…", "正在切换设备…"),
    "notify_battery": _row("Notify on low battery (20 % and 10 %)",
                           "Benachrichtigen bei niedrigem Akku (20 % und 10 %)",
                           "Avisar con batería baja (20 % y 10 %)",
                           "Avertir si la batterie est faible (20 % et 10 %)",
                           "Avvisa con batteria scarica (20 % e 10 %)", "バッテリー残量低下を通知（20 %・10 %）",
                           "배터리 부족 시 알림 (20 % 및 10 %)", "Melding bij lage batterij (20 % en 10 %)",
                           "Notificar com bateria fraca (20 % e 10 %)", "Уведомлять о низком заряде (20 % и 10 %)",
                           "Düşük pilde bildir (%20 ve %10)", "电量低时通知（20% 和 10%）"),
    "autostart": _row("Start automatically at login (in the tray)",
                      "Beim Anmelden automatisch starten (in der Leiste)",
                      "Iniciar automáticamente al iniciar sesión (en la bandeja)",
                      "Démarrer automatiquement à l'ouverture de session (dans la barre)",
                      "Avvia automaticamente all'accesso (nella barra)", "ログイン時に自動起動（トレイ）",
                      "로그인 시 자동 시작 (트레이)", "Automatisch starten bij aanmelden (in het systeemvak)",
                      "Iniciar automaticamente ao iniciar sessão (na barra)", "Запускать при входе в систему (в трее)",
                      "Oturum açılınca otomatik başlat (tepside)", "登录时自动启动（托盘）"),
    "autostart_error": _row("Could not change autostart: {err}", "Autostart konnte nicht geändert werden: {err}",
                            "No se pudo cambiar el inicio automático: {err}",
                            "Impossible de modifier le démarrage automatique : {err}",
                            "Impossibile modificare l'avvio automatico: {err}", "自動起動を変更できませんでした: {err}",
                            "자동 시작을 변경할 수 없습니다: {err}", "Autostart kon niet worden gewijzigd: {err}",
                            "Não foi possível alterar o arranque automático: {err}",
                            "Не удалось изменить автозапуск: {err}", "Otomatik başlatma değiştirilemedi: {err}",
                            "无法更改自动启动：{err}"),
    "lang_system": _row("System default", "Systemsprache", "Idioma del sistema", "Langue du système",
                        "Lingua di sistema", "システムの言語", "시스템 언어", "Systeemtaal", "Idioma do sistema",
                        "Язык системы", "Sistem dili", "跟随系统"),
    "switch_device": _row("Switch device", "Gerät wechseln", "Cambiar dispositivo", "Changer d'appareil",
                          "Cambia dispositivo", "デバイスを切り替え", "장치 전환", "Apparaat wisselen",
                          "Mudar de dispositivo", "Сменить устройство", "Cihaz değiştir", "切换设备"),
    "no_devices_found": _row("(no devices found yet)", "(noch keine Geräte gefunden)",
                             "(aún no se han encontrado dispositivos)", "(aucun appareil trouvé pour l'instant)",
                             "(nessun dispositivo ancora trovato)", "（デバイスはまだ見つかっていません）",
                             "(아직 찾은 장치 없음)", "(nog geen apparaten gevonden)",
                             "(ainda sem dispositivos encontrados)", "(устройства пока не найдены)",
                             "(henüz cihaz bulunamadı)", "（尚未找到设备）"),
    "search_devices": _row("Search for devices", "Nach Geräten suchen", "Buscar dispositivos",
                           "Rechercher des appareils", "Cerca dispositivi", "デバイスを検索", "장치 검색",
                           "Apparaten zoeken", "Procurar dispositivos", "Искать устройства", "Cihaz ara", "搜索设备"),
    "open_window": _row("Open window", "Fenster öffnen", "Abrir ventana", "Ouvrir la fenêtre", "Apri finestra",
                        "ウィンドウを開く", "창 열기", "Venster openen", "Abrir janela", "Открыть окно",
                        "Pencereyi aç", "打开窗口"),
    "busy": _row("Bluetooth is busy – search will follow shortly …",
                 "Bluetooth ist gerade beschäftigt – Suche folgt gleich …",
                 "Bluetooth está ocupado; la búsqueda empezará en breve …",
                 "Bluetooth est occupé – la recherche suivra …", "Bluetooth occupato – la ricerca seguirà a breve …",
                 "Bluetoothが使用中です – まもなく検索します…", "블루투스 사용 중 – 곧 검색합니다…",
                 "Bluetooth is bezig – zoeken volgt zo …", "Bluetooth ocupado – a pesquisa segue em breve …",
                 "Bluetooth занят – поиск начнётся чуть позже…", "Bluetooth meşgul – arama birazdan başlayacak…",
                 "蓝牙繁忙 – 稍后开始搜索…"),
    "found_n": _row("{n} device(s) found", "{n} Gerät(e) gefunden", "{n} dispositivo(s) encontrado(s)",
                    "{n} appareil(s) trouvé(s)", "{n} dispositivo/i trovato/i", "{n} 台のデバイスが見つかりました",
                    "장치 {n}개 찾음", "{n} apparaat/apparaten gevonden", "{n} dispositivo(s) encontrado(s)",
                    "Найдено устройств: {n}", "{n} cihaz bulundu", "找到 {n} 个设备"),
    "none_found": _row("No supported JBL device found (switched on? JBL app on the phone closed?)",
                       "Kein unterstütztes JBL-Gerät gefunden (eingeschaltet? JBL-App am Handy geschlossen?)",
                       "No se encontró ningún dispositivo JBL compatible (¿encendido? ¿app JBL cerrada en el móvil?)",
                       "Aucun appareil JBL compatible trouvé (allumé ? appli JBL fermée sur le téléphone ?)",
                       "Nessun dispositivo JBL supportato trovato (acceso? app JBL chiusa sul telefono?)",
                       "対応するJBLデバイスが見つかりません（電源オン？スマホのJBLアプリは閉じていますか？）",
                       "지원되는 JBL 장치를 찾을 수 없음 (전원 켜짐? 휴대폰의 JBL 앱 종료?)",
                       "Geen ondersteund JBL-apparaat gevonden (aan? JBL-app op de telefoon gesloten?)",
                       "Nenhum dispositivo JBL compatível encontrado (ligado? app JBL fechada no telemóvel?)",
                       "Поддерживаемое устройство JBL не найдено (включено? приложение JBL на телефоне закрыто?)",
                       "Desteklenen JBL cihazı bulunamadı (açık mı? telefondaki JBL uygulaması kapalı mı?)",
                       "未找到支持的 JBL 设备（已开机？手机上的 JBL 应用已关闭？）"),
    "retry_in": _row("Retrying in {s} s …", "Neuer Versuch in {s} s …", "Reintentando en {s} s …",
                     "Nouvel essai dans {s} s …", "Nuovo tentativo tra {s} s …", "{s} 秒後に再試行…",
                     "{s}초 후 다시 시도…", "Nieuwe poging over {s} s …", "Nova tentativa em {s} s …",
                     "Повтор через {s} с…", "{s} sn sonra yeniden denenecek…", "{s} 秒后重试…"),
    "disconnected": _row("Disconnected", "Getrennt", "Desconectado", "Déconnecté", "Disconnesso", "切断されました",
                         "연결 끊김", "Verbinding verbroken", "Desligado", "Отключено", "Bağlantı kesildi", "已断开"),
    "connection_lost": _row("Connection lost", "Verbindung verloren", "Conexión perdida", "Connexion perdue",
                            "Connessione persa", "接続が切れました", "연결이 끊어졌습니다", "Verbinding verloren",
                            "Ligação perdida", "Соединение потеряно", "Bağlantı koptu", "连接已断开"),
    "scan_failed": _row("Search failed: {err}", "Suche fehlgeschlagen: {err}", "Error en la búsqueda: {err}",
                        "Échec de la recherche : {err}", "Ricerca non riuscita: {err}", "検索に失敗しました: {err}",
                        "검색 실패: {err}", "Zoeken mislukt: {err}", "A pesquisa falhou: {err}",
                        "Ошибка поиска: {err}", "Arama başarısız: {err}", "搜索失败：{err}"),
    "no_driver": _row("{name}: no driver for this model yet", "{name}: für dieses Modell gibt es noch keinen Treiber",
                      "{name}: aún no hay controlador para este modelo", "{name} : pas encore de pilote pour ce modèle",
                      "{name}: nessun driver per questo modello", "{name}: このモデルにはまだ対応していません",
                      "{name}: 이 모델용 드라이버가 아직 없습니다", "{name}: nog geen driver voor dit model",
                      "{name}: ainda não há controlador para este modelo", "{name}: для этой модели пока нет драйвера",
                      "{name}: bu model için henüz sürücü yok", "{name}：暂不支持此型号"),
    "send_failed": _row("Sending failed: {err}", "Senden fehlgeschlagen: {err}", "Error al enviar: {err}",
                        "Échec de l'envoi : {err}", "Invio non riuscito: {err}", "送信に失敗しました: {err}",
                        "전송 실패: {err}", "Verzenden mislukt: {err}", "O envio falhou: {err}",
                        "Ошибка отправки: {err}", "Gönderme başarısız: {err}", "发送失败：{err}"),
    "no_tray_hint": _row("Note: no system tray found (GNOME: extension “AppIndicator”).",
                         "Hinweis: keine Leiste gefunden (GNOME: Erweiterung „AppIndicator“).",
                         "Nota: no se encontró la bandeja del sistema (GNOME: extensión «AppIndicator»).",
                         "Remarque : aucune zone de notification (GNOME : extension « AppIndicator »).",
                         "Nota: area di notifica non trovata (GNOME: estensione «AppIndicator»).",
                         "注意: システムトレイが見つかりません（GNOME: 拡張機能「AppIndicator」）。",
                         "참고: 시스템 트레이를 찾을 수 없음 (GNOME: 확장 “AppIndicator”).",
                         "Let op: geen systeemvak gevonden (GNOME: extensie ‘AppIndicator’).",
                         "Nota: área de notificação não encontrada (GNOME: extensão «AppIndicator»).",
                         "Примечание: системный трей не найден (GNOME: расширение «AppIndicator»).",
                         "Not: sistem tepsisi bulunamadı (GNOME: “AppIndicator” uzantısı).",
                         "提示：未找到系统托盘（GNOME：需“AppIndicator”扩展）。"),
    "battery_warn": _row("Battery at {n} % – charge soon.", "Akku bei {n} % – bald laden.",
                         "Batería al {n} %: cárgala pronto.", "Batterie à {n} % – rechargez bientôt.",
                         "Batteria al {n} % – ricarica presto.", "バッテリー残量 {n} % – まもなく充電してください。",
                         "배터리 {n}% – 곧 충전하세요.", "Batterij op {n} % – binnenkort opladen.",
                         "Bateria a {n} % – carregue em breve.", "Заряд {n} % – скоро зарядите.",
                         "Pil %{n} – yakında şarj edin.", "电量 {n}% – 请尽快充电。"),
    "battery_crit": _row("Battery almost empty: {n} %!", "Akku fast leer: {n} %!", "¡Batería casi agotada: {n} %!",
                         "Batterie presque vide : {n} % !", "Batteria quasi scarica: {n} %!",
                         "バッテリーがほぼ空です: {n} %！", "배터리 거의 방전: {n}%!", "Batterij bijna leeg: {n} %!",
                         "Bateria quase vazia: {n} %!", "Аккумулятор почти разряжен: {n} %!",
                         "Pil neredeyse bitti: %{n}!", "电量即将耗尽：{n}%！"),
    "battery": _row("Battery", "Akku", "Batería", "Batterie", "Batteria", "バッテリー", "배터리", "Batterij",
                    "Bateria", "Аккумулятор", "Pil", "电量"),
    "program": _row("Program", "Programm", "Programa", "Programme", "Programma", "プログラム", "프로그램",
                    "Programma", "Programa", "Программа", "Program", "程序"),

}

# Luecken der JBL-App (Tuerkisch hat diese vier Begriffe nicht)
APP_GAPS = {"tr": {"scan": "Tara", "connect": "bağlan", "exit": "Çıkış", "off": "Kapalı"}}

_app: dict[str, dict[str, str]] | None = None
_lang = DEFAULT


def _app_strings() -> dict[str, dict[str, str]]:
    global _app
    if _app is None:
        raw = resources.files("jblcli").joinpath("locales/app.json").read_text(encoding="utf-8")
        _app = json.loads(raw)["strings"]
    return _app


def system_language() -> str:
    """Sprache des Systems (LANGUAGE/LC_ALL/LC_MESSAGES/LANG bzw. locale), auf unterstuetzte reduziert."""
    cands = [os.environ.get(v, "") for v in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")]
    if sys.platform.startswith("win"):   # Windows setzt kein LANG; locale liefert dort "German_Germany"
        from .osplatform import windows_ui_language
        cands.append(windows_ui_language())
    try:
        cands.append(locale.getlocale()[0] or "")
    except ValueError:
        pass
    for c in cands:
        for part in c.split(":"):
            code = part.split("_")[0].split(".")[0].split("-")[0].lower()
            if code in LANGUAGES:
                return code
    return DEFAULT


def set_language(code: str | None) -> str:
    """code: Sprachcode, 'system' oder None (= system). Gibt die tatsaechlich aktive Sprache zurueck."""
    global _lang
    _lang = system_language() if code in (None, "", "system") else (code if code in LANGUAGES else DEFAULT)
    return _lang


def language() -> str:
    return _lang


def t(key: str, **kw) -> str:
    """Text in der aktiven Sprache (Fallback Englisch, dann der Schluessel selbst)."""
    app = _app_strings()
    for lang in (_lang, DEFAULT):
        if lang in OWN.get(key, {}):
            text = OWN[key][lang]
            break
        if key in APP_GAPS.get(lang, {}):
            text = APP_GAPS[lang][key]
            break
        if key in app.get(lang, {}):
            text = app[lang][key]
            break
    else:
        text = key
    return text.format(**kw) if kw else text


def cap(text: str) -> str:
    """Erster Buchstabe gross (die JBL-App hat 'connect' klein, als Knopf soll es 'Connect' sein)."""
    return text[:1].upper() + text[1:]
