"""Hasła, kody odzyskiwania, uprawnienia i dziennik zdarzeń."""
import base64
import hashlib
import hmac
import json
import math
import re
import secrets
import time

import bcrypt

from . import config, db

RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bez 0/O, 1/I


PREHASH = "$nz1$"  # od 1.2.0: bcrypt(base64(sha256(hasło))) – działa dla haseł dłuższych niż 72 bajty


def _prehash(password: str) -> bytes:
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str) -> str:
    return PREHASH + bcrypt.hashpw(_prehash(password), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Sprawdza nowe hasła ($nz1$…) i stare hashe bcrypt sprzed 1.2.0 (hasła do 72 bajtów)."""
    try:
        if password_hash.startswith(PREHASH):
            return bcrypt.checkpw(_prehash(password), password_hash[len(PREHASH):].encode())
        raw = password.encode("utf-8")
        if len(raw) > 72:
            return False
        return bcrypt.checkpw(raw, password_hash.encode())
    except (ValueError, TypeError, AttributeError):
        return False


_DUMMY_HASH = None


def burn_password_check(password: str):
    """Liczy bcrypt „na próżno”, żeby nieznany login odpowiadał tak samo długo jak znany."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_urlsafe(16))
    verify_password(password or "", _DUMMY_HASH)


# ---------- OGRANICZANIE PRÓB (wg adresu IP) ----------
# Konto nigdy się nie blokuje. Po LOGIN_FREE_FAILS nieudanych próbach z jednego adresu każda kolejna
# czeka coraz dłużej: 1, 2, 4, 8… sekund, maksymalnie LOGIN_MAX_DELAY sekund. Licznik zeruje się po
# udanym logowaniu z tego adresu albo po dobie bez błędów.

def throttle_wait(ip) -> int:
    """Ile sekund trzeba jeszcze odczekać (0 = można próbować)."""
    r = db.one("SELECT fails, last_fail, next_allowed FROM login_throttle WHERE ip=?", (ip or "?",))
    if not r:
        return 0
    now = time.time()
    if now - (r["last_fail"] or 0) > 86400:
        db.execute("DELETE FROM login_throttle WHERE ip=?", (ip or "?",))
        return 0
    return max(0, int(math.ceil((r["next_allowed"] or 0) - now)))


def throttle_fail(ip, max_delay=None):
    """ip – adres albo klucz konta „u:login” (od 1.2.0)."""
    ip = ip or "?"
    now = time.time()
    r = db.one("SELECT fails, last_fail FROM login_throttle WHERE ip=?", (ip,))
    fails = 1 if not r or now - (r["last_fail"] or 0) > 86400 else r["fails"] + 1
    delay = 0
    if fails >= config.LOGIN_FREE_FAILS:
        delay = min(2 ** (fails - config.LOGIN_FREE_FAILS), max_delay or config.LOGIN_MAX_DELAY)
    db.execute("""INSERT INTO login_throttle(ip, fails, last_fail, next_allowed) VALUES(?,?,?,?)
                  ON CONFLICT(ip) DO UPDATE SET fails=excluded.fails, last_fail=excluded.last_fail,
                  next_allowed=excluded.next_allowed""", (ip, fails, now, now + delay))
    return delay


def throttle_reset(ip):
    db.execute("DELETE FROM login_throttle WHERE ip=?", (ip or "?",))


def wait_message(seconds: int) -> str:
    if seconds < 60:
        t = f"{seconds} s"
    else:
        t = f"{(seconds + 59) // 60} min"
    return f"Zbyt wiele nieudanych prób. Spróbuj ponownie za {t}."


def password_problems(password: str, username: str = "") -> list:
    """Zwraca listę niespełnionych wymagań silnego hasła."""
    problems = []
    if len(password) < 12:
        problems.append("co najmniej 12 znaków")
    if len(password) > 256:
        problems.append("najwyżej 256 znaków")
    if not re.search(r"[a-ząćęłńóśźż]", password):
        problems.append("mała litera")
    if not re.search(r"[A-ZĄĆĘŁŃÓŚŹŻ]", password):
        problems.append("wielka litera")
    if not re.search(r"\d", password):
        problems.append("cyfra")
    if not re.search(r"[^\w\s]|_", password):
        problems.append("znak specjalny, np. ! ? # %")
    if username and username.lower() in password.lower():
        problems.append("hasło nie może zawierać loginu")
    if len(set(password)) < 6:
        problems.append("zbyt mało różnych znaków")
    return problems


def generate_recovery_code() -> str:
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(20))
    return "-".join(raw[i:i + 5] for i in range(0, 20, 5))


def normalize_recovery_code(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def hash_recovery_code(code: str) -> str:
    return hash_password(normalize_recovery_code(code))


def verify_recovery_code(code: str, code_hash: str) -> bool:
    if not code_hash:
        return False
    return verify_password(normalize_recovery_code(code), code_hash)


def generate_temp_password() -> str:
    """Hasło tymczasowe nadawane przez właściciela – spełnia zasady siły."""
    while True:
        pw = (
            secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ")
            + secrets.choice("abcdefghijkmnopqrstuvwxyz")
            + secrets.choice("23456789")
            + secrets.choice("!#%+=?")
            + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789")
                      for _ in range(10))
        )
        pw = "".join(secrets.SystemRandom().sample(pw, len(pw)))
        if not password_problems(pw):
            return pw


# ---------- CSRF ----------

def csrf_token(session) -> str:
    token = session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf"] = token
    return token


def csrf_valid(session, token) -> bool:
    expected = session.get("csrf")
    return bool(expected and token and hmac.compare_digest(expected, str(token)))


# ---------- UPRAWNIENIA ----------

def load_permissions(user) -> dict:
    """Słownik {moduł: {akcja: bool}}."""
    perms = {m: {a: False for a in config.ACTIONS} for m in config.MODULES}
    if not user:
        return perms
    if user["role"] == "owner":
        return {m: {a: True for a in config.ACTIONS} for m in config.MODULES}
    for r in db.query("SELECT * FROM user_permissions WHERE user_id=?", (user["id"],)):
        if r["module"] in perms:
            for a in config.ACTIONS:
                perms[r["module"]][a] = bool(r["can_" + a])
    # Brak podglądu = brak pozostałych uprawnień.
    for m in perms:
        if not perms[m]["view"]:
            perms[m] = {a: False for a in config.ACTIONS}
    return perms


def save_permissions(user_id, perms: dict):
    with db.tx() as c:
        c.execute("DELETE FROM user_permissions WHERE user_id=?", (user_id,))
        for m, acts in perms.items():
            if not any(acts.values()):
                continue
            c.execute(
                """INSERT INTO user_permissions(user_id,module,can_view,can_add,can_edit,can_delete,can_notify)
                   VALUES(?,?,?,?,?,?,?)""",
                (user_id, m, *(int(bool(acts.get(a))) for a in config.ACTIONS)),
            )


# ---------- DZIENNIK ZDARZEŃ ----------

def _clean(d):
    if d is None:
        return None
    out = {}
    for k, v in dict(d).items():
        if k in ("password_hash", "recovery_hash", "session_version", "failed_attempts", "locked_until",
                 "totp_last"):
            continue
        if k in config.SECRET_SETTINGS or k in ("totp_secret", "calendar_token", "calendar_token_hash"):
            v = "•••" if v else ""
        if isinstance(v, bytes):
            v = "<plik>"
        out[k] = v
    return out


def audit(user, action, module=None, record_type=None, record_id=None,
          description="", before=None, after=None, ip=None, object_id=None):
    if object_id is None:
        if record_type in ("pracownik", "pojazd", "maszyna"):
            object_id = record_id
        else:
            for d in (after, before):
                if d is not None and object_id is None:
                    object_id = dict(d).get("object_id") or dict(d).get("employee_id")
    db.execute(
        """INSERT INTO audit_log(ts,user_id,username,action,module,record_type,record_id,
                                 description,before_json,after_json,ip,object_id)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            db.now_str(),
            user["id"] if user else None,
            user["username"] if user else None,
            action, module, record_type, record_id, description,
            json.dumps(_clean(before), ensure_ascii=False, default=str) if before is not None else None,
            json.dumps(_clean(after), ensure_ascii=False, default=str) if after is not None else None,
            ip, object_id if module else None,
        ),
    )


def diff(before_json, after_json):
    """Lista (pole, przed, po) dla zmienionych pól."""
    b = json.loads(before_json) if before_json else {}
    a = json.loads(after_json) if after_json else {}
    keys = [k for k in dict.fromkeys(list(b) + list(a)) if k not in ("updated_at", "created_at")]
    return [(k, b.get(k), a.get(k)) for k in keys if b.get(k) != a.get(k)]


# ---------- ALERTY BEZPIECZEŃSTWA (Z5, od 1.2.0) ----------
ALERT_KINDS = {"device": "Nowe urządzenie", "password": "Seria błędnych haseł", "permissions": "Zmiana uprawnień",
               "backup": "Kopia zapasowa", "backup_old": "Brak świeżej kopii", "remote": "Dostęp zdalny", "2fa": "Logowanie dwuetapowe",
               "https": "HTTPS w sieci lokalnej"}


def alert(kind, text, user_id=None, mail=True):
    """Zapisuje alert dla właścicieli (pulpit + panel) i – gdy skonfigurowano e-mail – wysyła go właścicielom w tle."""
    db.execute("INSERT INTO security_alerts(ts,kind,user_id,text) VALUES(?,?,?,?)", (db.now_str(), kind, user_id, text[:500]))
    if mail:
        import threading
        threading.Thread(target=_mail_alert, args=(kind, text), daemon=True).start()


def _mail_alert(kind, text):
    from . import notify
    try:
        s = db.get_settings()
        if s.get("security_alert_mail", "1") != "1" or not notify.email_configured(s):
            return
        subject = f"{config.APP_NAME}: {ALERT_KINDS.get(kind, 'alert bezpieczeństwa')}"
        for u in db.query("SELECT * FROM users WHERE role='owner' AND active=1 AND email<>''"):
            try:
                notify.send_email(s, u["email"], subject, f"{text}\n\nSzczegóły: {notify.base_url(s)}/panel/bezpieczenstwo\n")
                notify.log("alert", "email", u["full_name"] or u["username"], u["email"], None, subject, True)
            except notify.SendError as exc:
                notify.log("alert", "email", u["full_name"] or u["username"], u["email"], None, subject, False, str(exc))
    except Exception:  # alert nie może zatrzymać działania programu  # nosec B110
        pass


def unseen_alerts():
    return db.query("SELECT * FROM security_alerts WHERE seen=0 ORDER BY id DESC LIMIT 20")
