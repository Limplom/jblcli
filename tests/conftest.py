import pytest

from jblcli import i18n


@pytest.fixture(autouse=True)
def _german():
    """Bestehende Tests pruefen deutsche Texte - Sprache fest setzen, unabhaengig von der Systemsprache."""
    i18n.set_language("de")
    yield
    i18n.set_language("de")
