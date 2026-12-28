"""Niezapominajka – kod instalacyjny kreatora (od 1.2.0, Z3).

Dopóki nie ma właściciela, kreator wymaga kodu z pliku „kod-instalacyjny.txt” w folderze danych (oraz z okna
konsoli). Dzięki temu nikt w sieci firmowej nie przejmie świeżej instalacji, zanim zrobi to właściciel.
Program w wersji okienkowej sam otwiera kreator z kodem w adresie (#kod=…, część po # nie trafia do serwera).
Po utworzeniu właściciela plik jest usuwany.
"""
import hmac
import os
import re
import secrets

from . import config

FILE = "kod-instalacyjny.txt"
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def path():
    return config.DATA_DIR / FILE


def _read():
    p = path()
    if not p.exists():
        return None
    m = re.search(r"([A-Z0-9]{4}(?:-[A-Z0-9]{4}){2,})", p.read_text(encoding="utf-8", errors="replace"))
    return m[1] if m else None


def ensure():
    """Zwraca kod (tworzy plik, gdy go brak)."""
    code = _read()
    if code:
        return code
    code = "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(4))
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    p = path()
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"{config.APP_NAME} – kod instalacyjny do kreatora (pierwsze uruchomienie)\n\n{code}\n\n"
                "Wpisz go w kreatorze w przeglądarce. Plik zniknie po utworzeniu konta właściciela.\n")
    if os.name == "posix":
        os.chmod(p, 0o600)
    return code


def check(given: str) -> bool:
    code = _read()
    norm = re.sub(r"[^A-Z0-9]", "", (given or "").upper())
    return bool(code) and hmac.compare_digest(norm.encode(), code.replace("-", "").encode())


def remove():
    try:
        path().unlink(missing_ok=True)
    except OSError:
        pass
