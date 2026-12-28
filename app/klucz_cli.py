"""Niezapominajka – odzyskiwanie klucza szyfrującego z wiersza poleceń (od 1.2.0).

    niezapominajka --odzyskaj-klucz KOPIA.nzk   klucz z kopii zaszyfrowanej hasłem (pyta o hasło kopii)
    niezapominajka --nowy-klucz                 ostateczność: nowy klucz, zaszyfrowane sekrety są usuwane
"""
import getpass
import sqlite3
import sys

from . import config, sekrety


def _stored_fingerprint():
    if not config.DB_PATH.exists():
        return None
    conn = sqlite3.connect(config.DB_PATH)
    try:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (sekrety.FINGERPRINT_SETTING,)).fetchone()
        return row[0] if row else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def recover(path):
    from . import kopie
    pw = getpass.getpass("Hasło kopii: ")
    try:
        key = kopie.read_key(path, pw)
    except kopie.BackupError as exc:
        print(f"Nie udało się odczytać klucza: {exc}", file=sys.stderr)
        return 1
    fp = _stored_fingerprint()
    if fp and sekrety.fingerprint(key) != fp:
        print("Klucz z tej kopii nie pasuje do obecnej bazy danych. Użyj kopii z tej samej instalacji "
              "albo przywróć całą kopię w panelu.", file=sys.stderr)
        return 1
    sekrety.install_key(key)
    print(f"Zapisano klucz: {sekrety.key_path()}. Uruchom program ponownie.")
    return 0


def reset():
    if not config.DB_PATH.exists():
        print("Brak bazy danych – nic do zrobienia.")
        return 0
    if sekrety.key_path().exists():
        print(f"Plik klucza istnieje ({sekrety.key_path()}). Usuń go ręcznie tylko wtedy, gdy na pewno jest zły.",
              file=sys.stderr)
        return 1
    ans = input("Zaszyfrowane hasło SMTP, tokeny SMS, klucze 2FA i adresy kalendarza zostaną usunięte. Wpisz TAK: ")
    if ans.strip().upper() != "TAK":
        print("Przerwano.")
        return 1
    fp = sekrety.new_key()
    conn = sqlite3.connect(config.DB_PATH)
    try:
        with conn:
            conn.execute("UPDATE settings SET value='' WHERE value LIKE 'enc:v1:%'")
            conn.execute("UPDATE users SET totp_secret=NULL, totp_enabled=0, totp_last=NULL WHERE totp_secret LIKE 'enc:v1:%'")
            conn.execute("UPDATE users SET calendar_token=NULL, calendar_token_hash=NULL WHERE calendar_token LIKE 'enc:v1:%'")
            conn.execute("DELETE FROM sessions")
            conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (sekrety.FINGERPRINT_SETTING, fp))
    finally:
        conn.close()
    print(f"Utworzono nowy klucz: {sekrety.key_path()}. Wpisz ponownie hasła powiadomień; właściciele skonfigurują 2FA od nowa.")
    return 0
