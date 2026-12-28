"""Niezapominajka – kopie zapasowe zaszyfrowane hasłem i ich przywracanie (od 1.2.0).

Plik kopii „.nzk”:
  nagłówek: NZKOPIA + bajt wersji, sól (16 B), parametry scrypt (n, r, p), początek nonce (8 B)
  dalej porcje AES-256-GCM po 1 MiB; nonce = początek + numer porcji, dane uwierzytelniane = nagłówek + numer
  + znacznik ostatniej porcji (obcięcie pliku albo zamiana porcji są wykrywane).
  Wewnątrz: ZIP z manifest.json, bazą, załącznikami i kluczem szyfrującym sekrety (klucz tylko w części
  zaszyfrowanej). Klucz kopii wyprowadza scrypt z hasła kopii; do kopii automatycznych program przechowuje
  go w bazie zaszyfrowany kluczem sekretów, więc samo hasło nigdzie nie jest zapisane.

Kopia bez hasła („.zip”) nadal powstaje, gdy hasła nie ustawiono – zawiera dane jawnie, ale bez klucza sekretów
(hasła i tokeny w bazie pozostają zaszyfrowane). Panel ostrzega o takich kopiach.
"""
import base64
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import struct
import threading
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from . import config, db, sekrety

MAGIC = b"NZKOPIA\x01"
CHUNK = 1024 * 1024
SCRYPT = (2 ** 15, 8, 1)
HEADER_LEN = len(MAGIC) + 16 + 12 + 8
MAX_ENTRIES = 100_000
MAX_TOTAL = 20 * 1024 ** 3      # 20 GB po rozpakowaniu
MAX_RATIO = 200                 # rozpakowany / spakowany (ochrona przed „bombą”)
KEY_IN_ZIP = "klucz/" + sekrety.KEY_FILE

HTTPS_IN_ZIP = tuple(f"https/{n}" for n in ("urzad.crt", "urzad.key", "serwer.crt", "serwer.key"))

maintenance = threading.Event()  # trwa przywracanie – inne żądania czekają (503)
_lock = threading.Lock()


class BackupError(Exception):
    pass


# ---------------------------------------------------------------- klucz kopii
def derive(password: str, salt: bytes, n=SCRYPT[0], r=SCRYPT[1], p=SCRYPT[2]) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=128 * 1024 * 1024, dklen=32)


def set_password(password: str):
    """Zapamiętuje klucz kopii (z hasła) zaszyfrowany kluczem sekretów. Hasła nie zapisujemy."""
    salt = secrets.token_bytes(16)
    key = derive(password, salt)
    db.set_setting("backup_salt", base64.b64encode(salt).decode())
    db.set_setting("backup_key", sekrety.encrypt("backup_key", base64.b64encode(key).decode()))
    db.set_setting("backup_password_set", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


def clear_password():
    for k in ("backup_salt", "backup_key", "backup_password_set"):
        db.set_setting(k, "")


def _stored_key(s=None):
    s = s or db.get_settings()
    if not s.get("backup_key") or not s.get("backup_salt"):
        return None, None
    raw = sekrety.decrypt("backup_key", s["backup_key"])
    if not raw:
        return None, None
    return base64.b64decode(raw), base64.b64decode(s["backup_salt"])


def has_password():
    return _stored_key()[0] is not None


# ---------------------------------------------------------------- szyfrowanie strumienia
def _header(salt, nonce0):
    return MAGIC + salt + struct.pack(">III", *SCRYPT) + nonce0


def encrypt_file(src: Path, dst: Path, key: bytes, salt: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    aes = AESGCM(key)
    nonce0 = secrets.token_bytes(8)
    head = _header(salt, nonce0)
    size = src.stat().st_size
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        fout.write(head)
        i, done = 0, 0
        while True:
            block = fin.read(CHUNK)
            done += len(block)
            last = done >= size
            aad = head + struct.pack(">IB", i, 1 if last else 0)
            ct = aes.encrypt(nonce0 + struct.pack(">I", i), block, aad)
            fout.write(struct.pack(">I", len(ct)) + ct)
            i += 1
            if last:
                break


def read_header(path: Path):
    with open(path, "rb") as f:
        head = f.read(HEADER_LEN)
    if len(head) < HEADER_LEN or not head.startswith(MAGIC):
        raise BackupError("To nie jest kopia Niezapominajki (.nzk) albo jest uszkodzona.")
    salt = head[len(MAGIC):len(MAGIC) + 16]
    n, r, p = struct.unpack(">III", head[len(MAGIC) + 16:len(MAGIC) + 28])
    if not (2 ** 10 <= n <= 2 ** 20 and 1 <= r <= 32 and 1 <= p <= 4):
        raise BackupError("Kopia jest uszkodzona (nieprawidłowy nagłówek).")
    return head, salt, (n, r, p)


def decrypt_file(src: Path, dst: Path, password: str = None, key: bytes = None):
    """Odszyfrowuje do pliku ZIP. Złe hasło i uszkodzenie dają ten sam komunikat (nie zdradza, co jest nie tak)."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    head, salt, params = read_header(src)
    key = key or derive(password or "", salt, *params)
    aes = AESGCM(key)
    nonce0 = head[-8:]
    bad = BackupError("Kopia jest uszkodzona albo hasło kopii jest nieprawidłowe.")
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        fin.seek(HEADER_LEN)
        i, finished = 0, False
        while True:
            lb = fin.read(4)
            if not lb:
                break
            if finished or len(lb) < 4:
                raise bad
            (ln,) = struct.unpack(">I", lb)
            if ln > CHUNK + 16:
                raise bad
            ct = fin.read(ln)
            if len(ct) != ln:
                raise bad
            for last in (0, 1):
                try:
                    block = aes.decrypt(nonce0 + struct.pack(">I", i), ct, head + struct.pack(">IB", i, last))
                    finished = bool(last)
                    break
                except InvalidTag:
                    block = None
            if block is None:
                raise bad
            fout.write(block)
            i += 1
        if not finished:
            raise bad


# ---------------------------------------------------------------- tworzenie
def _snapshot_db(dst_db: Path):
    with closing(sqlite3.connect(config.DB_PATH)) as src, closing(sqlite3.connect(dst_db)) as dst:
        src.backup(dst)
        dst.execute("PRAGMA journal_mode = DELETE")
        if dst.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'").fetchone():
            dst.execute("DELETE FROM sessions")
            dst.commit()
            dst.execute("VACUUM")


def _manifest(db_path: Path, label, with_key):
    with closing(sqlite3.connect(db_path)) as c:
        ver = c.execute("PRAGMA user_version").fetchone()[0]
    return {"program": config.APP_NAME, "program_version": config.APP_VERSION, "schema": ver, "label": label,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "key_included": with_key,
            "db_sha256": hashlib.sha256(db_path.read_bytes()).hexdigest()}


def create(label="auto", *, password=None):
    """Tworzy kopię. Z hasłem (albo zapamiętanym kluczem kopii) – „.nzk”, bez – „.zip” (ostrzeżenie w panelu).
    Kopia zaszyfrowana jest sprawdzana zaraz po utworzeniu (odszyfrowanie + sumy kontrolne)."""
    with _lock:
        config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        tmp = config.TMP_DIR / f".kopia-{stamp}-{secrets.token_hex(4)}"
        tmp.mkdir(parents=True)
        try:
            tmp_db = tmp / config.DB_NAME
            _snapshot_db(tmp_db)
            if password:
                salt = secrets.token_bytes(16)
                key = derive(password, salt)
            else:
                key, salt = _stored_key()
            encrypted = key is not None
            man = _manifest(tmp_db, label, encrypted)
            inner = tmp / "kopia.zip"
            with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("manifest.json", json.dumps(man, ensure_ascii=False, indent=1))
                z.write(tmp_db, config.DB_NAME)
                for f in sorted(config.UPLOAD_DIR.glob("*")):
                    if f.is_file():
                        z.write(f, f"zalaczniki/{f.name}")
                if encrypted:
                    z.writestr(KEY_IN_ZIP, base64.b64encode(sekrety.current_key()).decode() + "\n")
                    # Urząd HTTPS tylko w części zaszyfrowanej – po przeniesieniu telefony nie wymagają zmian.
                    from . import https_lan
                    for f in https_lan.backup_files():
                        z.write(f, f"https/{f.name}")
            if encrypted:
                out = config.BACKUP_DIR / f"kopia-{stamp}-{label}.nzk"
                part = tmp / "kopia.nzk"
                encrypt_file(inner, part, key, salt)
                verify(part, key=key, expect_sha=man["db_sha256"])
            else:
                out = config.BACKUP_DIR / f"kopia-{stamp}-{label}.zip"
                part = inner
            os.replace(part, out)
            if os.name == "posix":
                os.chmod(out, 0o600)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        db.set_setting("backup_last_ok", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        _second_copy(out)
        prune()
        return out


def verify(path: Path, *, key=None, password=None, expect_sha=None):
    """Sprawdza kopię .nzk: odszyfrowanie, spójność ZIP, suma bazy z manifestu."""
    tmp = config.TMP_DIR / f".spr-{secrets.token_hex(4)}.zip"
    try:
        decrypt_file(path, tmp, password=password, key=key)
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise BackupError("Kopia jest uszkodzona (błędna suma pliku w środku).")
            man = json.loads(z.read("manifest.json"))
            sha = hashlib.sha256(z.read(config.DB_NAME)).hexdigest()
        if sha != (expect_sha or man.get("db_sha256")):
            raise BackupError("Kopia jest uszkodzona (suma bazy się nie zgadza).")
        return man
    finally:
        tmp.unlink(missing_ok=True)


def _second_copy(path: Path):
    """Z9: druga kopia w innym folderze (np. dysk USB, udział sieciowy). Tylko kopie zaszyfrowane."""
    s = db.get_settings()
    target = (s.get("backup_dir2") or "").strip()
    if not target or path.suffix != ".nzk":
        return
    try:
        d = Path(target)
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / (path.name + ".tmp")
        shutil.copyfile(path, tmp)
        os.replace(tmp, d / path.name)
        autos = sorted(d.glob("kopia-*-auto.nzk"))
        for f in autos[:-config.BACKUP_KEEP]:
            f.unlink(missing_ok=True)
        db.set_setting("backup2_last_ok", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        db.set_setting("backup2_error", "")
    except OSError as exc:
        db.set_setting("backup2_error", f"{datetime.now():%Y-%m-%d %H:%M} {exc}"[:300])


def prune():
    for pattern in ("kopia-*-auto.zip", "kopia-*-auto.nzk"):
        autos = sorted(config.BACKUP_DIR.glob(pattern))
        for f in autos[:-config.BACKUP_KEEP]:
            f.unlink(missing_ok=True)


# ---------------------------------------------------------------- lista
_legacy_cache = {}


def _zip_plain_secrets(path: Path):
    """Czy kopia .zip zawiera bazę z jawnymi sekretami (sprzed 1.2.0)."""
    key = (path.name, path.stat().st_mtime)
    if key in _legacy_cache:
        return _legacy_cache[key]
    result = False
    tmp = config.TMP_DIR / f".zip-{secrets.token_hex(4)}.db"
    try:
        with zipfile.ZipFile(path) as z:
            info = z.getinfo(config.DB_NAME)
            if info.file_size < 2 * 1024 ** 3:
                with z.open(info) as src, open(tmp, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                with closing(sqlite3.connect(tmp)) as c:
                    rows = c.execute("SELECT key, value FROM settings").fetchall()
                    vals = {k: v for k, v in rows}
                    plain = any(vals.get(k) and not sekrety.is_encrypted(vals.get(k)) for k in config.SECRET_SETTINGS)
                    try:
                        plain = plain or bool(c.execute("SELECT 1 FROM users WHERE (totp_secret<>'' AND totp_secret NOT LIKE 'enc:v1:%') "
                                                        "OR (calendar_token<>'' AND calendar_token NOT LIKE 'enc:v1:%') LIMIT 1").fetchone())
                    except sqlite3.Error:
                        pass
                    result = plain
    except (zipfile.BadZipFile, KeyError, sqlite3.Error, OSError):
        result = False
    finally:
        tmp.unlink(missing_ok=True)
    _legacy_cache[key] = result
    return result


def list_backups():
    out = []
    for f in sorted(list(config.BACKUP_DIR.glob("kopia-*.zip")) + list(config.BACKUP_DIR.glob("kopia-*.nzk")),
                    key=lambda p: p.stat().st_mtime, reverse=True):
        enc = f.suffix == ".nzk"
        out.append({"name": f.name, "size": f.stat().st_size, "encrypted": enc,
                    "plain_secrets": (not enc) and _zip_plain_secrets(f),
                    "time": datetime.fromtimestamp(f.stat().st_mtime).strftime("%d.%m.%Y %H:%M")})
    return out


def last_auto_age_hours():
    autos = sorted(list(config.BACKUP_DIR.glob("kopia-*-auto.zip")) + list(config.BACKUP_DIR.glob("kopia-*-auto.nzk")),
                   key=lambda p: p.stat().st_mtime)
    if not autos:
        return None
    return (datetime.now().timestamp() - autos[-1].stat().st_mtime) / 3600


def encrypt_existing(name):
    """Zamienia starą kopię .zip na zaszyfrowaną .nzk (zapamiętanym kluczem kopii) i usuwa jawny plik."""
    src = config.BACKUP_DIR / Path(name).name
    key, salt = _stored_key()
    if key is None:
        raise BackupError("Najpierw ustaw hasło kopii.")
    if not src.exists() or src.suffix != ".zip":
        raise BackupError("Nie ma takiej kopii.")
    dst = src.with_suffix(".nzk")
    tmp = config.TMP_DIR / f".zaszyfr-{secrets.token_hex(4)}"
    encrypt_file(src, tmp, key, salt)
    verify(tmp, key=key, expect_sha=_zip_db_sha(src))
    os.replace(tmp, dst)
    src.unlink()
    return dst


def _zip_db_sha(path):
    with zipfile.ZipFile(path) as z:
        return hashlib.sha256(z.read(config.DB_NAME)).hexdigest()


# ---------------------------------------------------------------- odczyt i sprawdzenie kopii do przywrócenia
def _safe_names(z: zipfile.ZipFile):
    infos = z.infolist()
    if len(infos) > MAX_ENTRIES:
        raise BackupError("Kopia ma za dużo plików – odrzucona.")
    total = 0
    for i in infos:
        n = i.filename
        if n.endswith("/"):
            continue
        parts = n.split("/")
        ok = (n in (config.DB_NAME, "manifest.json", KEY_IN_ZIP) or n in HTTPS_IN_ZIP
              or (len(parts) == 2 and parts[0] == "zalaczniki" and parts[1] and parts[1] not in (".", "..")
                  and "\\" not in parts[1] and ":" not in parts[1] and not parts[1].startswith(".")))
        if not ok or n.startswith("/") or ".." in parts:
            raise BackupError(f"Kopia zawiera niedozwoloną ścieżkę ({n[:80]}) – odrzucona.")
        if i.flag_bits & 0x1:
            raise BackupError("Kopia zawiera zaszyfrowane pliki ZIP – odrzucona.")
        total += i.file_size
        if i.file_size > MAX_RATIO * max(i.compress_size, 1024) or total > MAX_TOTAL:
            raise BackupError("Kopia rozpakowuje się do podejrzanie dużych plików – odrzucona.")
    if config.DB_NAME not in z.namelist():
        raise BackupError("Kopia nie zawiera bazy danych.")


def open_for_restore(path: Path, password: str = None):
    """Odszyfrowuje (gdy .nzk) i sprawdza kopię. Zwraca (folder z rozpakowaną kopią, podgląd)."""
    work = config.TMP_DIR / f".przywr-{secrets.token_hex(6)}"
    work.mkdir(parents=True)
    try:
        with open(path, "rb") as f:
            start = f.read(len(MAGIC))
        if start == MAGIC:
            zpath = work / "kopia.zip"
            decrypt_file(path, zpath, password=password)
        elif start[:2] == b"PK":
            zpath = path
        else:
            raise BackupError("To nie jest kopia Niezapominajki albo jest uszkodzona.")
        try:
            z = zipfile.ZipFile(zpath)
        except zipfile.BadZipFile:
            raise BackupError("Kopia jest uszkodzona (to nie jest poprawny plik ZIP).")
        with z:
            _safe_names(z)
            if z.testzip() is not None:
                raise BackupError("Kopia jest uszkodzona (błędna suma pliku w środku).")
            out = work / "rozpakowane"
            (out / "zalaczniki").mkdir(parents=True)
            for i in z.infolist():
                if i.filename.endswith("/"):
                    continue
                target = out / i.filename
                if not str(target.resolve()).startswith(str(out.resolve()) + os.sep):
                    raise BackupError("Kopia zawiera niedozwoloną ścieżkę – odrzucona.")
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(i) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        if zpath != path:
            zpath.unlink(missing_ok=True)
        preview = _inspect(out)
        return work, preview
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def _inspect(out: Path):
    dbp = out / config.DB_NAME
    man = {}
    if (out / "manifest.json").exists():
        try:
            man = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        except ValueError:
            raise BackupError("Kopia jest uszkodzona (manifest).")
        if man.get("db_sha256") and hashlib.sha256(dbp.read_bytes()).hexdigest() != man["db_sha256"]:
            raise BackupError("Kopia jest uszkodzona (suma bazy się nie zgadza).")
    try:
        with closing(sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("Baza w kopii jest uszkodzona.")
            ver = c.execute("PRAGMA user_version").fetchone()[0]
            if ver > db.SCHEMA_VERSION:
                raise BackupError("Kopia pochodzi z nowszej wersji programu. Zainstaluj tę wersję, zanim ją przywrócisz.")
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
                raise BackupError("To nie jest baza Niezapominajki.")
            count = lambda t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] if c.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone() else 0
            settings = dict(c.execute("SELECT key, value FROM settings").fetchall())
            prev = {"schema": ver, "company": settings.get("company_name", ""), "employees": count("employees"),
                    "vehicles": count("vehicles"), "machines": count("machines"), "terms": count("terms"),
                    "users": count("users"), "files": len(list((out / "zalaczniki").glob("*"))),
                    "created": man.get("created", ""), "program_version": man.get("program_version", ""),
                    "fingerprint": settings.get(sekrety.FINGERPRINT_SETTING), "key_included": (out / KEY_IN_ZIP).exists()}
    except sqlite3.DatabaseError:
        raise BackupError("Baza w kopii jest uszkodzona.")
    # Kopia 1.2.0+ z zaszyfrowanymi sekretami: potrzebny jej klucz (w kopii .nzk) albo ten sam klucz co teraz.
    if prev["fingerprint"]:
        key_ok = prev["key_included"] or prev["fingerprint"] == sekrety.fingerprint(sekrety.current_key())
        if not key_ok:
            raise BackupError("Ta kopia bez hasła pochodzi z innej instalacji i nie zawiera klucza szyfrującego. "
                              "Użyj kopii zaszyfrowanej hasłem (.nzk).")
        if prev["key_included"]:
            k = base64.b64decode((out / KEY_IN_ZIP).read_text().strip())
            if sekrety.fingerprint(k) != prev["fingerprint"]:
                raise BackupError("Kopia jest uszkodzona (klucz nie pasuje do bazy).")
    return prev


def read_key(path, password):
    """Klucz sekretów z kopii .nzk (dla --odzyskaj-klucz)."""
    tmp = Path(str(path) + f".{secrets.token_hex(4)}.tmp")
    try:
        decrypt_file(Path(path), tmp, password=password)
        with zipfile.ZipFile(tmp) as z:
            if KEY_IN_ZIP not in z.namelist():
                raise BackupError("Kopia nie zawiera klucza.")
            return base64.b64decode(z.read(KEY_IN_ZIP).strip())
    finally:
        tmp.unlink(missing_ok=True)


def restore(work: Path):
    """Podmienia bazę i załączniki na te z kopii. Najpierw kopia obecnego stanu; przy błędzie – powrót."""
    out = work / "rozpakowane"
    maintenance.set()
    moved = []
    try:
        safety = create("przed-przywroceniem")
        old_key = sekrety.current_key()
        aside = config.DATA_DIR / f".przed-przywroceniem-{secrets.token_hex(4)}"
        aside.mkdir()
        try:
            for name in (config.DB_NAME, config.DB_NAME + "-wal", config.DB_NAME + "-shm"):
                p = config.DATA_DIR / name
                if p.exists():
                    os.replace(p, aside / name)
                    moved.append(name)
            if config.UPLOAD_DIR.exists():
                os.replace(config.UPLOAD_DIR, aside / "zalaczniki")
                moved.append("zalaczniki")
            from . import https_lan
            https_dir = https_lan.folder()
            if (out / "https").is_dir() and https_dir.exists():
                os.replace(https_dir, aside / "https")
                moved.append("https")
            shutil.copyfile(out / config.DB_NAME, config.DB_PATH)
            shutil.copytree(out / "zalaczniki", config.UPLOAD_DIR)
            if (out / "https").is_dir():
                shutil.copytree(out / "https", https_dir, dirs_exist_ok=True)
                if os.name == "posix":
                    os.chmod(https_dir, 0o700)
                    for f in https_dir.iterdir():
                        os.chmod(f, 0o600)
            if (out / KEY_IN_ZIP).exists():
                sekrety.install_key(base64.b64decode((out / KEY_IN_ZIP).read_text().strip()))
                if not (out / "https").is_dir():
                    https_lan.reencrypt(old_key, sekrety.current_key())
            db._ready = None
            db.init()
            db.execute("DELETE FROM sessions")  # po przywróceniu wszyscy logują się od nowa
        except BaseException:
            # Powrót do stanu sprzed przywracania
            for p in (config.DB_PATH, Path(str(config.DB_PATH) + "-wal"), Path(str(config.DB_PATH) + "-shm")):
                p.unlink(missing_ok=True)
            shutil.rmtree(config.UPLOAD_DIR, ignore_errors=True)
            from . import https_lan
            if "https" in moved:
                shutil.rmtree(https_lan.folder(), ignore_errors=True)
            for name in moved:
                os.replace(aside / name, config.DATA_DIR / name if name != "zalaczniki" else config.UPLOAD_DIR)
            if "https" not in moved and sekrety.current_key() != old_key:
                https_lan.reencrypt(sekrety.current_key(), old_key)
            sekrety.install_key(old_key)
            db._ready = None
            db.init()
            raise
        shutil.rmtree(aside, ignore_errors=True)
        return safety
    finally:
        shutil.rmtree(work, ignore_errors=True)
        maintenance.clear()
