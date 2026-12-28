"""Niezapominajka – szyfrowanie sekretów w bazie (od 1.2.0).

Szyfrowane są: hasło SMTP, token SMSAPI, hasło bramki Android, klucze logowania dwuetapowego, adresy
kalendarza oraz kod odzyskiwania i klucz 2FA w trakcie konfiguracji (w danych sesji).

- Algorytm: AES-256-GCM (biblioteka cryptography), losowy 96-bitowy nonce, nazwa pola jako dane uwierzytelniane
  (zaszyfrowanej wartości nie da się przenieść do innego pola). Zapis: „enc:v1:<base64(nonce + szyfrogram)>”.
- Klucz leży POZA folderem danych i poza kopiami bez hasła: domyślnie w folderze „<folder danych>-klucz”
  obok folderu danych (np. /var/lib/niezapominajka-klucz, %ProgramData%\\Niezapominajka-klucz,
  w wersji przenośnej „dane-klucz” obok „dane”). Można go wskazać zmienną NIEZAPOMINAJKA_KLUCZ.
- W bazie jest tylko odcisk klucza. Gdy klucza brak albo jest inny – program nie startuje i mówi, jak odzyskać
  klucz z kopii zaszyfrowanej hasłem. Nigdy nie tworzy po cichu nowego klucza dla bazy z zaszyfrowanymi danymi.
"""
import base64
import hashlib
import os
import secrets
from pathlib import Path

from . import config

PREFIX = "enc:v1:"
KEY_FILE = "niezapominajka.klucz"
FINGERPRINT_SETTING = "secrets_key_id"
EXIT_KEY_PROBLEM = 4  # ten sam kod w niezapominajka.service (bez ponawiania startu)

_key = None


class KeyProblem(Exception):
    """Brak klucza albo klucz nie pasuje do bazy."""


def key_dir() -> Path:
    env = os.environ.get("NIEZAPOMINAJKA_KLUCZ")
    if env:
        return Path(env).expanduser().resolve()
    return config.DATA_DIR.parent / (config.DATA_DIR.name + "-klucz")


def key_path() -> Path:
    return key_dir() / KEY_FILE


def fingerprint(key: bytes) -> str:
    return hashlib.sha256(b"niezapominajka-klucz:" + key).hexdigest()[:24]


def _read(path: Path) -> bytes:
    raw = path.read_text(encoding="utf-8").strip().splitlines()
    data = next((ln for ln in raw if ln and not ln.startswith("#")), "")
    key = base64.b64decode(data)
    if len(key) != 32:
        raise KeyProblem(f"Plik klucza {path} jest uszkodzony.")
    return key


def _write(path: Path, key: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("# Niezapominajka – klucz szyfrujący sekrety w bazie. Nie usuwaj i nie wysyłaj nikomu.\n"
                "# Bez tego pliku hasło SMTP, tokeny i klucze 2FA z bazy nie dadzą się odczytać.\n")
        f.write(base64.b64encode(key).decode() + "\n")
    if os.name == "posix":
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def missing_message(problem):
    where = key_path()
    portable = " (wersja przenośna: folder z kluczem leży obok folderu „dane” – kopiuj oba razem)" if config.PORTABLE else ""
    return (f"{problem}\n\nKlucz szyfrujący sekrety powinien być w pliku: {where}{portable}.\n"
            "Co zrobić:\n"
            "  1) Przywróć plik klucza z kopii (np. z dysku zewnętrznego), albo\n"
            "  2) Odzyskaj klucz z kopii zaszyfrowanej hasłem:  niezapominajka --odzyskaj-klucz ŚCIEŻKA_DO_KOPII.nzk\n"
            "  3) Ostateczność: niezapominajka --nowy-klucz  – tworzy nowy klucz i USUWA zaszyfrowane sekrety\n"
            "     (hasło SMTP, tokeny SMS, klucze 2FA, adresy kalendarza) – trzeba je potem wpisać od nowa.\n")


def load(stored_fingerprint, allow_create):
    """Wczytuje klucz przy starcie. allow_create – baza nie ma jeszcze żadnych zaszyfrowanych danych."""
    global _key
    p = key_path()
    if p.exists():
        key = _read(p)
        if stored_fingerprint and fingerprint(key) != stored_fingerprint:
            raise KeyProblem(missing_message(f"Klucz w pliku {p} nie pasuje do tej bazy danych."))
        _key = key
        return fingerprint(key), False
    if stored_fingerprint or not allow_create:
        raise KeyProblem(missing_message("Brak pliku z kluczem szyfrującym."))
    key = secrets.token_bytes(32)
    _write(p, key)
    _key = key
    return fingerprint(key), True


def install_key(key: bytes):
    """Zapis klucza odzyskanego z kopii (--odzyskaj-klucz, przywracanie kopii)."""
    global _key
    _write(key_path(), key)
    _key = key


def new_key():
    global _key
    _key = secrets.token_bytes(32)
    _write(key_path(), _key)
    return fingerprint(_key)


def current_key() -> bytes:
    if _key is None:
        raise KeyProblem("Klucz szyfrujący nie został wczytany.")
    return _key


def is_encrypted(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def encrypt(field: str, value):
    if value is None or value == "" or is_encrypted(value):
        return value
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = secrets.token_bytes(12)
    ct = AESGCM(current_key()).encrypt(nonce, str(value).encode("utf-8"), field.encode())
    return PREFIX + base64.b64encode(nonce + ct).decode()


def decrypt(field: str, value):
    """Wartość jawna (sprzed 1.2.0) wraca bez zmian. Uszkodzona albo z innym kluczem – pusty napis."""
    if not is_encrypted(value):
        return value
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try:
        raw = base64.b64decode(value[len(PREFIX):])
        return AESGCM(current_key()).decrypt(raw[:12], raw[12:], field.encode()).decode("utf-8")
    except (InvalidTag, ValueError):
        return ""


def token_hash(token: str) -> str:
    """Skrót tokenu kalendarza do wyszukiwania (sam token jest zaszyfrowany)."""
    return hashlib.sha256(("kalendarz:" + token).encode()).hexdigest()
