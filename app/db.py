"""Niezapominajka – baza danych SQLite: schemat i proste funkcje pomocnicze."""
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime

from . import config, sekrety

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    position TEXT,
    phone TEXT,
    email TEXT,
    contract_type TEXT,
    hired_on DATE,
    notes TEXT,
    photo_path TEXT,
    notify_channel TEXT NOT NULL DEFAULT 'none',
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    registration TEXT NOT NULL UNIQUE,
    brand_model TEXT,
    vin TEXT,
    production_year INTEGER,
    responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    notes TEXT,
    photo_path TEXT,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS machines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    inventory_number TEXT UNIQUE,
    serial_number TEXT,
    manufacturer TEXT,
    location TEXT,
    responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    notes TEXT,
    photo_path TEXT,
    created_at TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    full_name TEXT,
    email TEXT,
    phone TEXT,
    role TEXT NOT NULL CHECK(role IN ('owner','user')),
    is_primary INTEGER NOT NULL DEFAULT 0,
    employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    active INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    session_version INTEGER NOT NULL DEFAULT 1,
    recovery_hash TEXT,
    recovery_created_at TEXT,
    last_login TEXT,
    totp_secret TEXT,
    totp_enabled INTEGER NOT NULL DEFAULT 0,
    totp_last INTEGER,
    calendar_token TEXT,
    notify_channel TEXT NOT NULL DEFAULT 'none',
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS user_permissions (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    module TEXT NOT NULL,
    can_view INTEGER NOT NULL DEFAULT 0,
    can_add INTEGER NOT NULL DEFAULT 0,
    can_edit INTEGER NOT NULL DEFAULT 0,
    can_delete INTEGER NOT NULL DEFAULT 0,
    can_notify INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(user_id, module)
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    name TEXT NOT NULL,
    interval_value INTEGER,
    interval_unit TEXT,
    sort INTEGER NOT NULL DEFAULT 0,
    UNIQUE(module, name)
);

CREATE TABLE IF NOT EXISTS terms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    object_id INTEGER,
    category TEXT NOT NULL,
    title TEXT,
    due_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','done')),
    done_date DATE,
    done_note TEXT,
    done_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    interval_value INTEGER,
    interval_unit TEXT,
    remind_days INTEGER,
    responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    counterparty TEXT,
    amount REAL,
    document_number TEXT,
    notes TEXT,
    previous_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_terms_due ON terms(status, due_date);
CREATE INDEX IF NOT EXISTS idx_terms_obj ON terms(module, object_id);

CREATE TABLE IF NOT EXISTS custom_fields (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    name TEXT NOT NULL,
    field_type TEXT NOT NULL CHECK(field_type IN ('text','number','date')),
    required INTEGER NOT NULL DEFAULT 0,
    sort INTEGER NOT NULL DEFAULT 0,
    UNIQUE(module, name)
);

CREATE TABLE IF NOT EXISTS custom_values (
    module TEXT NOT NULL,
    object_id INTEGER NOT NULL,
    field_id INTEGER NOT NULL REFERENCES custom_fields(id) ON DELETE CASCADE,
    value TEXT,
    PRIMARY KEY(module, object_id, field_id)
);

CREATE TABLE IF NOT EXISTS attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    object_id INTEGER,
    term_id INTEGER REFERENCES terms(id) ON DELETE CASCADE,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL,
    mime TEXT,
    size INTEGER,
    uploaded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    uploaded_at TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    user_id INTEGER,
    username TEXT,
    action TEXT NOT NULL,
    module TEXT,
    record_type TEXT,
    record_id INTEGER,
    description TEXT,
    before_json TEXT,
    after_json TEXT,
    ip TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);

-- Automatyczne powiadomienia: co, komu i kiedy wysłano (żeby nie wysyłać dwa razy).
CREATE TABLE IF NOT EXISTS notification_sent (
    term_id INTEGER NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
    recipient TEXT NOT NULL,
    channel TEXT NOT NULL,
    stage TEXT NOT NULL,
    ts TEXT NOT NULL,
    PRIMARY KEY(term_id, recipient, channel, stage)
);

-- Zestawienia dzienne już wysłane na dany adres (od 1.1.2).
CREATE TABLE IF NOT EXISTS digest_sent (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    day TEXT NOT NULL,
    address TEXT NOT NULL,
    PRIMARY KEY(user_id, channel, day, address)
);

CREATE TABLE IF NOT EXISTS notification_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    channel TEXT NOT NULL,
    recipient TEXT,
    address TEXT,
    term_id INTEGER,
    subject TEXT,
    ok INTEGER NOT NULL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS idx_notif_ts ON notification_log(ts);

-- Sesje po stronie serwera (od 1.0.2). id = skrót SHA-256 identyfikatora z ciasteczka.
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id INTEGER,
    data TEXT,
    created_at TEXT,
    last_seen TEXT,
    expires_at REAL NOT NULL,
    ip TEXT,
    user_agent TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

-- Urlopy (od 1.1.0). Limit roczny pracownika; carry_over puste = zaległe dni liczone automatycznie.
CREATE TABLE IF NOT EXISTS leave_limits (
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    days INTEGER NOT NULL DEFAULT 0,
    on_demand INTEGER NOT NULL DEFAULT 4,
    carry_over INTEGER,
    PRIMARY KEY(employee_id, year)
);
CREATE TABLE IF NOT EXISTS leaves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    note TEXT,
    term_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_leaves_emp ON leaves(employee_id);
-- Tylko dni zaznaczone w kalendarzu; pracownik ma w danym dniu najwyżej jeden wpis.
CREATE TABLE IF NOT EXISTS leave_days (
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    day DATE NOT NULL,
    leave_id INTEGER NOT NULL REFERENCES leaves(id) ON DELETE CASCADE,
    PRIMARY KEY(employee_id, day)
);
CREATE INDEX IF NOT EXISTS idx_leave_days_day ON leave_days(day);
CREATE INDEX IF NOT EXISTS idx_leave_days_leave ON leave_days(leave_id);

-- Wydany sprzęt oraz uprawnienia pracownika (od 1.1.0).
CREATE TABLE IF NOT EXISTS employee_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    number TEXT,
    issued_on DATE,
    returned_on DATE,
    notes TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_items_emp ON employee_items(employee_id);
CREATE TABLE IF NOT EXISTS employee_licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    number TEXT,
    categories TEXT,
    valid_until DATE,
    notes TEXT,
    term_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_licenses_emp ON employee_licenses(employee_id);

-- Historia serwisowa pojazdów i maszyn (od 1.1.0).
CREATE TABLE IF NOT EXISTS service_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    object_id INTEGER NOT NULL,
    term_id INTEGER UNIQUE REFERENCES terms(id) ON DELETE SET NULL,
    done_on DATE NOT NULL,
    kind TEXT NOT NULL,
    meter INTEGER,
    description TEXT,
    contractor TEXT,
    cost REAL,
    invoice TEXT,
    result TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_history_obj ON service_history(module, object_id, done_on);
-- Rodzaje wpisów w historii, osobno dla pojazdów i maszyn (od 1.1.1). Wpis przechowuje „key”.
CREATE TABLE IF NOT EXISTS history_kinds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    key TEXT NOT NULL,
    name TEXT NOT NULL,
    sort INTEGER NOT NULL DEFAULT 0,
    UNIQUE(module, key)
);

-- Uprawnienia do rodzajów terminów (od 1.2.0): 0 brak, 1 podgląd, 2 edycja. Brak wiersza = brak dostępu.
CREATE TABLE IF NOT EXISTS category_permissions (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    level INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(user_id, category_id)
);
-- Dane wrażliwe i eksport (od 1.2.0): klucze z access.SENSITIVE.
CREATE TABLE IF NOT EXISTS user_access (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    level INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(user_id, key)
);

-- Zgłoszenia usterek pojazdów i maszyn (od 1.2.0).
CREATE TABLE IF NOT EXISTS defect_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    object_id INTEGER NOT NULL,
    reporter_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reporter_name TEXT,
    description TEXT NOT NULL,
    meter INTEGER,
    status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','accepted','done','rejected')),
    answer TEXT,
    handled_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    history_id INTEGER REFERENCES service_history(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_defects_obj ON defect_reports(module, object_id);
CREATE TABLE IF NOT EXISTS defect_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL REFERENCES defect_reports(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    username TEXT,
    kind TEXT NOT NULL DEFAULT 'comment',
    text TEXT,
    created_at TEXT
);

-- Alerty bezpieczeństwa dla właścicieli i znane urządzenia (od 1.2.0).
CREATE TABLE IF NOT EXISTS security_alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    user_id INTEGER,
    text TEXT NOT NULL,
    seen INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS known_devices (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    device TEXT NOT NULL,
    first_seen TEXT,
    last_seen TEXT,
    ip TEXT,
    user_agent TEXT,
    PRIMARY KEY(user_id, device)
);

-- Nieudane logowania wg adresu IP (od 1.0.2) – zamiast blokowania kont.
-- Od 1.2.0 także wg konta (klucz „u:login”): spowolnienie bez trwałej blokady.
CREATE TABLE IF NOT EXISTS login_throttle (
    ip TEXT PRIMARY KEY,
    fails INTEGER NOT NULL DEFAULT 0,
    last_fail REAL,
    next_allowed REAL
);
"""


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Usunięte dane są nadpisywane zerami – nie zostają w wolnych stronach pliku (od 1.2.0).
    conn.execute("PRAGMA secure_delete = ON")
    return conn


@contextmanager
def tx():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def query(sql, params=()):
    with tx() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def one(sql, params=()):
    with tx() as c:
        r = c.execute(sql, params).fetchone()
        return dict(r) if r else None


def execute(sql, params=()):
    with tx() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def execute_rowcount(sql, params=()):
    with tx() as c:
        return c.execute(sql, params).rowcount


def _restrict_data_dir():
    """Linux/AppImage: folder danych niedostępny dla innych kont systemu (bez praw dla „others”)."""
    if os.name != "posix":
        return
    try:
        mode = config.DATA_DIR.stat().st_mode & 0o777
        if mode & 0o007:
            os.chmod(config.DATA_DIR, mode & ~0o007)
    except OSError:
        pass


# Numer wersji schematu bazy (PRAGMA user_version). Podnosimy przy każdej zmianie danych.
SCHEMA_VERSION = 120

NEW_COLUMNS = {
    "employees": [
        ("department", "TEXT"), ("supervisor_id", "INTEGER REFERENCES employees(id) ON DELETE SET NULL"),
        ("emergency_name", "TEXT"), ("emergency_relation", "TEXT"), ("emergency_phone", "TEXT"),
        ("private_notes", "TEXT"),
    ],
    "attachments": [("category", "TEXT"), ("history_id", "INTEGER REFERENCES service_history(id) ON DELETE CASCADE")],
    "audit_log": [("object_id", "INTEGER")],
    "terms": [("category_id", "INTEGER REFERENCES categories(id) ON DELETE SET NULL")],
    "categories": [("responsible_employee_id", "INTEGER REFERENCES employees(id) ON DELETE SET NULL")],
    "users": [("calendar_token_hash", "TEXT")],
    # od 1.2.0: którą drogą powstała sesja (https / lokalny / http) – sesje z sieci przez HTTP kończą się po „Wymagaj HTTPS”
    "sessions": [("kanal", "TEXT")],
}
# Kolumny dodawane po tabelach, do których się odwołują (zgłoszenia usterek).
NEW_COLUMNS_LATE = {"attachments": [("defect_id", "INTEGER REFERENCES defect_reports(id) ON DELETE CASCADE")]}


class NewerDatabase(Exception):
    """Baza pochodzi z nowszej wersji programu – tej wersji nie wolno jej zmieniać."""

    def __init__(self):
        super().__init__(f"Baza danych pochodzi z nowszej wersji programu niż {config.APP_VERSION}. Program jej nie zmienił. "
                         "Zainstaluj nowszą wersję Niezapominajki albo przywróć kopię zapasową z tej wersji.")


def _refuse_newer():
    if config.DB_PATH.exists():
        conn = sqlite3.connect(config.DB_PATH, timeout=15)
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        finally:
            conn.close()
        if version > SCHEMA_VERSION:
            raise NewerDatabase()


def _needs_upgrade():
    """Istniejąca baza ze starszej wersji programu (nowa, pusta baza nie wymaga kopii)."""
    if not config.DB_PATH.exists():
        return False
    with tx() as c:
        has_tables = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
        return bool(has_tables) and c.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION


def _upgrade_110(c):
    """Dane z 1.0.x: historia zmian w kartach i historia serwisowa z wykonanych terminów."""
    # Dziennik: do którego pracownika / pojazdu / maszyny należy wpis.
    c.execute("UPDATE audit_log SET object_id=record_id WHERE object_id IS NULL "
              "AND record_type IN ('pracownik','pojazd','maszyna')")
    c.execute("""UPDATE audit_log SET object_id=COALESCE(
                     CASE WHEN json_valid(after_json) THEN json_extract(after_json,'$.object_id') END,
                     CASE WHEN json_valid(before_json) THEN json_extract(before_json,'$.object_id') END,
                     (SELECT t.object_id FROM terms t WHERE t.id=audit_log.record_id))
                 WHERE object_id IS NULL AND record_type='termin'""")
    c.execute("""UPDATE audit_log SET object_id=(SELECT a.object_id FROM attachments a WHERE a.id=audit_log.record_id)
                 WHERE object_id IS NULL AND record_type='załącznik'""")
    from . import history
    kinds = {m: {r["key"] for r in c.execute("SELECT key FROM history_kinds WHERE module=?", (m,))}
             for m in config.HISTORY_MODULES}
    rows = c.execute("SELECT * FROM terms WHERE status='done' AND done_date IS NOT NULL AND object_id IS NOT NULL "
                     "AND module IN ('vehicles','machines') AND id NOT IN "
                     "(SELECT term_id FROM service_history WHERE term_id IS NOT NULL)").fetchall()
    for t in rows:
        kind, wanted = history.suggest(t["category"], kinds[t["module"]])
        if not wanted:
            continue
        desc = " – ".join(x for x in (t["title"] or (t["category"] if kind == "inne" else ""), t["done_note"]) if x)
        c.execute("""INSERT INTO service_history(module,object_id,term_id,done_on,kind,description,contractor,cost,
                         invoice,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (t["module"], t["object_id"], t["id"], t["done_date"], kind, desc or None, t["counterparty"],
                   t["amount"], t["document_number"], t["done_by"], now_str(), now_str()))


def _upgrade_111(c):
    """Rodzaje wpisów historii na start; „Opony” tylko w pojazdach."""
    for module in config.HISTORY_MODULES:
        for i, (key, name) in enumerate(config.HISTORY_KINDS.items()):
            if key != "opony" or module == "vehicles":
                c.execute("INSERT OR IGNORE INTO history_kinds(module,key,name,sort) VALUES(?,?,?,?)", (module, key, name, i))


def _upgrade_120(c):
    """1.2.0: numer rodzaju w terminach i uprawnienia do rodzajów. Istniejące konta zachowują dotychczasowy dostęp."""
    leave_cat = config.LEAVE_TERM_CATEGORY
    # Terminy z rodzajem spoza listy dostają rodzaj na liście – inaczej zniknęłyby osobom, które je dziś widzą.
    for r in c.execute("SELECT DISTINCT module, category FROM terms WHERE category NOT IN "
                       "(SELECT name FROM categories WHERE categories.module=terms.module)").fetchall():
        if r["module"] == "employees" and r["category"] == leave_cat:
            continue
        c.execute("INSERT OR IGNORE INTO categories(module,name,sort) VALUES(?,?,90)", (r["module"], r["category"]))
    c.execute("UPDATE terms SET category_id=(SELECT id FROM categories k WHERE k.module=terms.module AND k.name=terms.category) "
              "WHERE category_id IS NULL")
    cats = c.execute("SELECT id, module FROM categories").fetchall()
    for u in c.execute("SELECT id FROM users WHERE role='user'").fetchall():
        p = {r["module"]: r for r in c.execute("SELECT * FROM user_permissions WHERE user_id=?", (u["id"],))}
        view = {m: bool(r["can_view"]) for m, r in p.items()}
        edit = {m: bool(r["can_view"] and r["can_edit"]) for m, r in p.items()}
        for k in cats:
            if view.get(k["module"]):
                c.execute("INSERT OR IGNORE INTO category_permissions(user_id,category_id,level) VALUES(?,?,?)",
                          (u["id"], k["id"], 2 if edit.get(k["module"]) else 1))
        ev, ee = view.get("employees"), edit.get("employees")
        levels = {"costs_vehicles": 2 if edit.get("vehicles") else 0, "costs_machines": 2 if edit.get("machines") else 0,
                  "private_notes": 2 if ee else 0, "leaves": 2 if ee else (1 if ev else 0), "sick": 2 if ee else 0,
                  "limits": 2 if ee else (1 if ev else 0), "export": 2 if any(view.values()) else 0}
        for key, lvl in levels.items():
            if lvl:
                c.execute("INSERT OR IGNORE INTO user_access(user_id,key,level) VALUES(?,?,?)", (u["id"], key, lvl))


def _upgrade_https(c):
    """1.2.0: własny certyfikat z wcześniejszych wersji działał na porcie programu i wyłączał HTTP dla sieci.
    Teraz działa na osobnym porcie HTTPS; żeby nie otworzyć sieci na zwykłe HTTP, wymóg HTTPS zostaje włączony.
    Aktualizacja sama nie włącza HTTPS, gdy własnego certyfikatu nie było."""
    if c.execute("SELECT 1 FROM settings WHERE key='https_mode'").fetchone():
        return
    row = c.execute("SELECT value FROM settings WHERE key='https_cert'").fetchone()
    key = c.execute("SELECT value FROM settings WHERE key='https_key'").fetchone()
    if row and row[0] and key and key[0]:
        for k, v in (("https_mode", "manual"), ("https_require", "1"), ("https_owner_tested", "aktualizacja")):
            c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (k, v))


_ready = None  # plik bazy przygotowany w tym procesie


def init():
    global _ready
    if _ready == config.DB_PATH:
        return
    _refuse_newer()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _restrict_data_dir()
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    config.TMP_DIR.mkdir(parents=True, exist_ok=True)
    fp, stored = _load_key()
    if _needs_upgrade():
        # Najpierw kopia. Gdy się nie uda (np. brak miejsca), program nie zmienia bazy i zgłasza błąd.
        from . import services
        path = services.create_backup(f"przed-{config.APP_VERSION}")
        print("Kopia zapasowa przed aktualizacją bazy:", path)
    conn = connect()
    try:
        conn.execute("PRAGMA journal_mode = WAL")  # ustawienie zostaje w pliku bazy
    finally:
        conn.close()
    with tx() as c:
        c.executescript(SCHEMA)
        for table, cols in NEW_COLUMNS.items():
            have = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            for name, decl in cols:
                if name not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        for table, cols in NEW_COLUMNS_LATE.items():
            have = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            for name, decl in cols:
                if name not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
        c.execute("CREATE INDEX IF NOT EXISTS idx_audit_obj ON audit_log(module, object_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_terms_cat ON terms(category_id)")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_cal ON users(calendar_token_hash)")
        version = c.execute("PRAGMA user_version").fetchone()[0]
        if version < SCHEMA_VERSION:
            if version < 111:
                _upgrade_111(c)
            if version < 110:  # po rodzajach, bo historia z terminów z nich korzysta
                _upgrade_110(c)
            if version < 120:
                _upgrade_120(c)
            if os.environ.get("NIEZAPOMINAJKA_TEST_PRZERWIJ_MIGRACJE") == "1":
                # Tylko testy: symulacja awarii w trakcie aktualizacji bazy (np. zanik prądu).
                raise RuntimeError("Przerwana aktualizacja bazy (test).")
            c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        _upgrade_https(c)
        for k, v in config.DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        if not c.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
            for i, (m, n, iv, iu) in enumerate(config.DEFAULT_CATEGORIES):
                c.execute(
                    "INSERT INTO categories(module,name,interval_value,interval_unit,sort) VALUES(?,?,?,?,?)",
                    (m, n, iv, iu, i),
                )
        # Po zainstalowaniu innej wersji programu wszyscy logują się ponownie.
        row = c.execute("SELECT value FROM settings WHERE key='program_version'").fetchone()
        if not row or row[0] != config.APP_VERSION:
            c.execute("DELETE FROM sessions")
            c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('program_version',?)", (config.APP_VERSION,))
        # 1.0.2: konta nie są już blokowane po błędnych hasłach – zdejmujemy stare blokady.
        c.execute("UPDATE users SET locked_until=NULL, failed_attempts=0 WHERE locked_until IS NOT NULL OR failed_attempts<>0")
    _init_secrets(fp, stored)
    # 1.0.2: klucz podpisu ciasteczek nie jest już potrzebny (sesje są na serwerze).
    try:
        (config.DATA_DIR / "klucz_sesji.txt").unlink(missing_ok=True)
    except OSError:
        pass
    # 1.0.2: typ załączników ustalany po zawartości – poprawiamy rekordy zapisane wcześniej.
    from . import files
    files.fix_stored_types(sys.modules[__name__], config.UPLOAD_DIR)
    _ready = config.DB_PATH


def get_settings():
    """Ustawienia; sekrety (hasło SMTP, tokeny) są w bazie zaszyfrowane i tu odszyfrowywane."""
    out = {r["key"]: r["value"] for r in query("SELECT key, value FROM settings")}
    for k in config.SECRET_SETTINGS:
        if out.get(k):
            out[k] = sekrety.decrypt(k, out[k])
    return out


def set_setting(key, value):
    if key in config.SECRET_SETTINGS:
        value = sekrety.encrypt(key, value)
    execute(
        "INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def reveal(field, value):
    """Odczyt pola, które może być zaszyfrowane (szyfrowanie sekretów – app/sekrety.py)."""
    return sekrety.decrypt(field, value)


def _has_encrypted(c):
    return bool(c.execute("SELECT 1 FROM settings WHERE value LIKE 'enc:v1:%' UNION ALL "
                          "SELECT 1 FROM users WHERE totp_secret LIKE 'enc:v1:%' OR calendar_token LIKE 'enc:v1:%' LIMIT 1").fetchone())


def _load_key():
    """Wczytuje klucz szyfrujący przed jakąkolwiek zmianą bazy (także przed kopią „przed-aktualizacją”)."""
    stored, has_enc = None, False
    if config.DB_PATH.exists():
        conn = connect()
        try:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'").fetchone():
                row = conn.execute("SELECT value FROM settings WHERE key=?", (sekrety.FINGERPRINT_SETTING,)).fetchone()
                stored = row[0] if row else None
                try:
                    has_enc = _has_encrypted(conn)
                except sqlite3.OperationalError:
                    has_enc = False
        finally:
            conn.close()
    return sekrety.load(stored, allow_create=not stored and not has_enc)[0], stored


def _init_secrets(fp, stored):
    """Zaszyfrowanie sekretów zapisanych jawnie przez starsze wersje (od 1.2.0)."""
    with tx() as c:
        if not stored:
            c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (sekrety.FINGERPRINT_SETTING, fp))
        changed = 0
        for k in config.SECRET_SETTINGS:
            r = c.execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
            if r and r[0] and not sekrety.is_encrypted(r[0]):
                c.execute("UPDATE settings SET value=? WHERE key=?", (sekrety.encrypt(k, r[0]), k))
                changed += 1
        for u in c.execute("SELECT id, totp_secret, calendar_token FROM users").fetchall():
            if u["totp_secret"] and not sekrety.is_encrypted(u["totp_secret"]):
                c.execute("UPDATE users SET totp_secret=? WHERE id=?", (sekrety.encrypt("totp_secret", u["totp_secret"]), u["id"]))
                changed += 1
            if u["calendar_token"] and not sekrety.is_encrypted(u["calendar_token"]):
                tok = u["calendar_token"]
                c.execute("UPDATE users SET calendar_token=?, calendar_token_hash=? WHERE id=?",
                          (sekrety.encrypt("calendar_token", tok), sekrety.token_hash(tok), u["id"]))
                changed += 1
        if changed:
            # Sesje z poprzedniej wersji mogły mieć jawne dane (konfiguracja 2FA, kod odzyskiwania).
            c.execute("DELETE FROM sessions")
        scrubbed = c.execute("SELECT value FROM settings WHERE key='secrets_scrubbed'").fetchone()
        need_scrub = changed or not scrubbed
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('secrets_scrubbed','1')")
    if need_scrub:
        # Stare jawne wartości mogły zostać w wolnych stronach pliku i w dzienniku WAL – przepisujemy bazę.
        conn = connect()
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.execute("VACUUM")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()
