"""Niezapominajka – przypominajka ważnych terminów w firmie.

Aplikacja webowa (FastAPI + Jinja2 + SQLite) działająca na serwerze w sieci firmowej.
Copyright (C) 2026 Maksymilian Staszewski <maksymilianstaszewski@gmail.com>
Licencja: GNU AGPL-3.0 – https://github.com/maksiu0284/niezapominajka
"""
import hashlib
import json
import math
import re
import secrets
import shutil
import threading
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse,
                               RedirectResponse, Response)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import access, config, db, files, history as hist, hosty, https_lan, kod_instalacyjny, kopie, leave, notify, security, sekrety, services as svc, sessions, totp

# ======================================================================
#  START APLIKACJI
# ======================================================================


def _backup_age_alert(s):
    """Z9: alert dla właścicieli, gdy ostatnia udana kopia jest starsza niż ustawiona liczba dni (raz na dobę)."""
    last = s.get("backup_last_ok") or ""
    days = int(s.get("backup_alert_days") or 3)
    today = date.today().isoformat()
    if s.get("backup_alert_sent") == today:
        return
    try:
        old = not last or (datetime.now() - datetime.strptime(last, "%Y-%m-%d %H:%M:%S")).days >= days
    except ValueError:
        old = True
    if old and s.get("setup_done") == "1":
        db.set_setting("backup_alert_sent", today)
        security.alert("backup_old", f"Ostatnia udana kopia zapasowa: {last or 'brak'}. Sprawdź miejsce na dysku i panel kopii.")


def _worker():
    """Zadania w tle: kopia zapasowa raz na dobę, powiadomienia automatyczne, sprawdzanie aktualizacji."""
    tick = 0
    while True:
        try:
            s = db.get_settings()
            if tick % 30 == 0:
                sessions.purge_expired()
                leave.close_past_terms()
            if s.get("setup_done") == "1":
                if tick % 60 == 0:
                    age = svc.last_auto_backup_age_hours()
                    if age is None or age >= 24:
                        try:
                            svc.create_backup("auto")
                        except Exception as exc:
                            print("Błąd kopii automatycznej:", exc)
                    _backup_age_alert(db.get_settings())
                notify.worker_tick()
                if s.get("update_check") == "1" and tick % 60 == 5:
                    checked = s.get("update_checked_at") or ""
                    if not checked or (datetime.now() - datetime.strptime(checked, "%Y-%m-%d %H:%M:%S")).total_seconds() > 86400:
                        try:
                            svc.check_updates()
                        except Exception:
                            pass
        except Exception as exc:  # zadania w tle nie mogą zatrzymać programu
            print("Błąd zadania w tle:", exc)
        try:
            https_lan.worker_tick(tick)  # odnawianie certyfikatu i przypomnienia o ważności (od 1.2.0)
        except Exception as exc:
            print("Błąd zadania HTTPS:", exc)
        tick += 1
        time.sleep(60)


@asynccontextmanager
async def lifespan(app):
    security.burn_password_check("")  # przygotowuje hash porównawczy – pierwsze logowanie nie zdradza czasu
    threading.Thread(target=_worker, daemon=True).start()
    yield


db.init()
app = FastAPI(title=config.APP_NAME, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

# Polityka treści stron programu: skrypty i style tylko z programu, bez osadzania w obcych ramkach.
PAGE_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'; manifest-src 'self'; worker-src 'self'")


def _host_ok(scope):
    for k, v in scope.get("headers") or []:
        if k == b"host":
            return hosty.allowed(v.decode("latin-1"))
    return False


GATE_HEADERS = [(b"content-type", b"text/html; charset=utf-8"), (b"cache-control", b"no-store"),
                (b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                (b"referrer-policy", b"no-referrer")]


def _https_target(scope, path="/"):
    """Adres HTTPS dla przekierowania: ta sama nazwa (sprawdzona listą dozwolonych), port HTTPS."""
    host = ""
    for k, v in scope.get("headers") or []:
        if k == b"host":
            host = hosty.host_name(v.decode("latin-1"))
    host = host or svc.lan_address()
    if ":" in host:
        host = f"[{host}]"
    return f"https://{host}:{https_lan.port()}{path}"


async def _https_gate(scope, send):
    method = scope.get("method") or "GET"
    path = scope.get("path") or "/"
    if method in ("GET", "HEAD") and path == "/https/ca.crt" and https_lan.mode() == "local":
        pem = https_lan.ca_cert_pem()
        if pem:
            await send({"type": "http.response.start", "status": 200, "headers": [
                (b"content-type", b"application/x-x509-ca-cert"), (b"cache-control", b"no-store"),
                (b"x-content-type-options", b"nosniff"),
                (b"content-disposition", b'attachment; filename="niezapominajka-urzad.crt"')]})
            await send({"type": "http.response.body", "body": b"" if method == "HEAD" else pem})
            return
    if method not in ("GET", "HEAD"):
        body = ("<!doctype html><meta charset=utf-8><title>Tylko HTTPS</title><p>Ten adres przyjmuje tylko "
                "połączenia HTTPS. Nic nie zostało zapisane. Otwórz adres HTTPS programu.</p>").encode()
        await send({"type": "http.response.start", "status": 403, "headers": GATE_HEADERS})
        await send({"type": "http.response.body", "body": body})
        return
    target = _https_target(scope, "/" if path.startswith(("/kalendarz/", "/https")) else path)
    body = templates.get_template("https_info.html").render(
        gate=True, target=target, calendar=path.startswith("/kalendarz/"), info=_public_https_info(),
        port=config.PORT, APP_NAME=config.APP_NAME, ASSET_V=ASSET_V, csrf="", settings={}, user=None).encode()
    await send({"type": "http.response.start", "status": 200, "headers": GATE_HEADERS + [
        (b"content-security-policy", PAGE_CSP.encode())]})
    await send({"type": "http.response.body", "body": b"" if method == "HEAD" else body})


def _public_https_info():
    """Tylko dane publiczne: odcisk urzędu, ważność, port. Bez nazw firmy i kluczy."""
    i = https_lan.info()
    return {"mode": i["mode"], "port": i["port"], "ca": i["ca"], "active": i["active"],
            "broken": i["mode"] != "off" and not i["active"]}


class SecurityHeadersMiddleware:
    """Nagłówki bezpieczeństwa dla każdej odpowiedzi; strony po zalogowaniu nie trafiają do pamięci podręcznej."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        static = path.startswith("/static/") or path in ("/sw.js", "/manifest.webmanifest", "/offline")
        if not _host_ok(scope):
            body = ("<!doctype html><meta charset=utf-8><title>Nieznany adres</title><p>Ten adres serwera nie jest na liście "
                    "dozwolonych. Właściciel może go dodać w Panel → Ustawienia → Bezpieczeństwo (na komputerze z programem "
                    "zawsze działa http://localhost; serwer bez ekranu: tunel ssh -L 8001:localhost:8000 UZYTKOWNIK@ADRES "
                    "i adres http://localhost:8001).</p>").encode()
            await send({"type": "http.response.start", "status": 400,
                        "headers": [(b"content-type", b"text/html; charset=utf-8"), (b"cache-control", b"no-store")]})
            await send({"type": "http.response.body", "body": body})
            return
        if https_lan.from_network_http(scope) and https_lan.required():
            # Wymagany HTTPS: zwykłe HTTP z sieci dostaje tylko instrukcję i publiczny certyfikat urzędu.
            # Bez sesji, bez formularzy, bez tokenu kalendarza i bez nazwy firmy.
            if scope.get("method") in ("GET", "HEAD") and path.startswith("/static/"):
                await self.app(scope, receive, send)
                return
            await _https_gate(scope, send)
            return
        hsts = scope.get("scheme") == "https" and db.get_settings().get("hsts") == "1"
        if kopie.maintenance.is_set() and not static:
            body = "<!doctype html><meta charset=utf-8><title>Przerwa</title><p>Trwa przywracanie kopii zapasowej. Spróbuj za minutę.</p>".encode()
            await send({"type": "http.response.start", "status": 503,
                        "headers": [(b"content-type", b"text/html; charset=utf-8"), (b"retry-after", b"30"),
                                    (b"cache-control", b"no-store")]})
            await send({"type": "http.response.body", "body": body})
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                hdrs = list(message.get("headers") or [])
                present = {k.lower() for k, _ in hdrs}
                add = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"same-origin",
                    b"content-security-policy": PAGE_CSP.encode(),
                    b"permissions-policy": b"camera=(), microphone=(), geolocation=()",
                }
                if not static:
                    add[b"cache-control"] = b"no-store"
                if hsts:
                    add[b"strict-transport-security"] = b"max-age=31536000"
                for k, v in add.items():
                    if k not in present:
                        hdrs.append((k, v))
                message["headers"] = hdrs
            await send(message)

        await self.app(scope, receive, send_wrapper)


app.add_middleware(sessions.ServerSessionMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.mount("/static", StaticFiles(directory=config.BASE_DIR / "static"), name="static")
def znacznik_statycznych(katalog, wersja):
    """Skrót do adresów plików statycznych (?v=…) i nazwy pamięci PWA: zmienia się z wersją i z każdą zmianą
    plików (także między paczkami testowymi tej samej wersji), ale wersji nie zdradza."""
    h = hashlib.sha256(f"niezapominajka-statyczne:{wersja}".encode())
    for p in sorted(x for x in Path(katalog).rglob("*") if x.is_file() and "__pycache__" not in x.parts):
        h.update(p.relative_to(katalog).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:10]


ASSET_V = znacznik_statycznych(config.BASE_DIR / "static", config.APP_VERSION)
templates = Jinja2Templates(directory=config.BASE_DIR / "templates")
templates.env.filters["d"] = svc.fmt_date
templates.env.filters["dt"] = svc.fmt_datetime
templates.env.filters["wartosc"] = svc.fmt_value
templates.env.filters["size"] = svc.human_size
templates.env.globals.update(
    MODULES=config.MODULES, ACTIONS=config.ACTIONS, UNITS=config.INTERVAL_UNITS,
    APP_NAME=config.APP_NAME, APP_VERSION=config.APP_VERSION, ASSET_V=ASSET_V, STATUS_LABELS=svc.STATUS_LABELS,
    APP_TAGLINE=config.APP_TAGLINE, HOMEPAGE=config.HOMEPAGE, SPONSOR_URL=config.SPONSOR_URL,
    AUTHOR=config.AUTHOR, AUTHOR_EMAIL=config.AUTHOR_EMAIL, USER_CHANNELS=config.USER_CHANNELS,
    update_available=svc.update_available, REMOTE_MODES=config.REMOTE_MODES,
    lan_url=svc.lan_url, https_problem=svc.https_problem, https_active=svc.https_active,
    https_mode=https_lan.mode, lan_help_url=svc.lan_help_url,
    LEAVE_KINDS=config.LEAVE_KINDS, FILE_CATEGORIES=config.FILE_CATEGORIES, history_kinds=hist.kinds, SECTIONS={**config.MODULES, **config.HISTORY_SECTIONS},
    reveal=lambda field, value: db.reveal(field, value),
    sessions_of=lambda uid, current=None: sessions.list_user_sessions(uid, current),
    history_custom=lambda module: svc.custom_fields(hist.section(module)), HISTORY_RESULTS=config.HISTORY_RESULTS, METER=config.METER, HISTORY_MODULES=config.HISTORY_MODULES,
)


# ======================================================================
#  NARZĘDZIA ŻĄDAŃ
# ======================================================================

class Redirect(Exception):
    def __init__(self, url):
        self.url = url


@app.exception_handler(Redirect)
async def _redirect_handler(request, exc):
    return RedirectResponse(exc.url, status_code=303)


@app.exception_handler(HTTPException)
@app.exception_handler(StarletteHTTPException)  # także nieznany adres (404) i zła metoda (405) – strona po polsku
async def _http_error(request, exc):
    msgs = {403: "Brak uprawnień do tej operacji.", 404: "Nie znaleziono strony lub rekordu.",
            405: "Ten adres nie obsługuje takiego żądania.",
            400: "Nieprawidłowe żądanie. Odśwież stronę i spróbuj ponownie."}
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": exc.detail or msgs.get(exc.status_code, "Błąd")}, status_code=exc.status_code)
    return templates.TemplateResponse(
        request, "error.html",
        {"code": exc.status_code, "message": exc.detail if isinstance(exc.detail, str) and exc.detail not in ("Not Found", "Forbidden", "Bad Request", "Method Not Allowed") else msgs.get(exc.status_code, "Wystąpił błąd."),
         "user": None, "perms": None, "settings": {}, "flashes": [], "csrf": ""},
        status_code=exc.status_code,
    )


def client_ip(request):
    return request.client.host if request.client else None


def safe_back(value, default="/"):
    """Adres powrotu tylko w obrębie programu (ścieżka od „/”, bez „//” i bez znaków sterujących)."""
    v = str(value or "").strip()
    if (not v.startswith("/") or v.startswith("//") or v.startswith("/\\")
            or any(ch in v for ch in ("\\", "\r", "\n", "\t")) or len(v) > 500):
        return default
    return v


def insecure_connection(request):
    """Połączenie bez szyfrowania z innego urządzenia niż ten komputer."""
    host = client_ip(request) or ""
    return not sessions.is_https(request.scope) and host not in ("127.0.0.1", "::1", "localhost")


def flash(request, message, kind="ok"):
    request.session.setdefault("flash", [])
    request.session["flash"] = request.session["flash"] + [[kind, message]]


def owner_exists():
    return bool(db.one("SELECT id FROM users WHERE role='owner' LIMIT 1"))


class Ctx:
    def __init__(self, request, user, perms, settings):
        self.request = request
        self.user = user
        self.perms = perms
        self.settings = settings
        self.acc = access.Access(user, perms)  # jedna funkcja decydująca o dostępie

    @property
    def is_owner(self):
        return self.user and self.user["role"] == "owner"

    def can(self, module, action):
        return bool(self.perms.get(module, {}).get(action))

    def require(self, module, action):
        if not self.can(module, action):
            raise HTTPException(403)

    def require_owner(self):
        if not self.is_owner:
            raise HTTPException(403)

    def audit(self, action, module=None, record_type=None, record_id=None,
              description="", before=None, after=None):
        security.audit(self.user, action, module, record_type, record_id, description,
                       before, after, client_ip(self.request))


def load_user(request):
    uid = request.session.get("uid")
    if not uid:
        return None
    user = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not user or not user["active"] or user["session_version"] != request.session.get("sv"):
        request.session.pop("uid", None)
        return None
    now = time.time()
    login_ts = request.session.get("login_ts", 0)
    if now - login_ts > config.SESSION_HOURS * 3600:
        request.session.pop("uid", None)
        return None
    # Z6: właściciel jest wylogowywany po krótszej bezczynności (domyślnie 30 minut).
    seen = float(request.session.get("seen") or login_ts or now)
    if user["role"] == "owner" and now - seen > config.OWNER_IDLE_MINUTES * 60:
        request.session.pop("uid", None)
        request.session["idle_logout"] = True
        return None
    if now - seen > 60:
        request.session["seen"] = now
    return user


def ctx(request, allow_password_change=False):
    if not owner_exists():
        raise Redirect("/kreator")
    user = load_user(request)
    if not user:
        nxt = request.url.path
        raise Redirect("/logowanie" + (f"?next={quote(nxt)}" if nxt not in ("/", "/logowanie") else ""))
    if user["must_change_password"] and not allow_password_change:
        raise Redirect("/zmien-haslo")
    settings = db.get_settings()
    if (settings.get("twofa_enabled") == "1" and user["role"] == "owner" and not user["totp_enabled"]
            and not allow_password_change and not request.url.path.startswith("/profil/2fa")):
        raise Redirect("/profil/2fa?wymagane=1")
    if (user["role"] == "owner" and not settings.get("https_owner_tested")
            and https_lan.direct_tls_from_network(request.scope)):
        # Warunek „Wymagaj HTTPS”: właściciel połączył się przez HTTPS z innego urządzenia.
        db.set_setting("https_owner_tested", db.now_str())
        settings["https_owner_tested"] = db.now_str()
        security.audit(user, "https", None, "https", None, "Pierwsze połączenie właściciela przez HTTPS z innego urządzenia",
                       ip=client_ip(request))
    return Ctx(request, user, access.load_module_perms(user), settings)


async def form_data(request):
    form = await request.form()
    if not security.csrf_valid(request.session, form.get("csrf")):
        raise HTTPException(400, "Sesja formularza wygasła. Odśwież stronę i spróbuj ponownie.")
    return form


def _public_settings():
    """Ustawienia dla stron przed zalogowaniem: bez sekretów, nazwy firmy i danych kopii (od 1.2.0)."""
    hidden = config.SECRET_SETTINGS | {"company_name", "backup_key", "backup_salt", "backup_dir2", sekrety.FINGERPRINT_SETTING}
    return {k: v for k, v in db.get_settings().items() if k not in hidden}


def render(request, name, c=None, status=200, **kw):
    if not kw.pop("keep_code", False):
        request.session.pop("show_code", None)  # kod odzyskiwania znika z sesji po opuszczeniu strony z kodem
    flashes = request.session.pop("flash", [])
    context = {
        "user": c.user if c else None,
        "perms": c.perms if c else None,
        "is_owner": c.is_owner if c else False,
        "acc": c.acc if c else None,
        "settings": c.settings if c else _public_settings(),
        "flashes": flashes,
        "csrf": security.csrf_token(request.session),
        "path": request.url.path,
        "session_hash": request.scope.get("nz_session_hash"),
        "today": date.today().isoformat(),
    }
    context.update(kw)
    return templates.TemplateResponse(request, name, context, status_code=status)


def go(url):
    return RedirectResponse(url, status_code=303)


def module_or_404(module):
    if module not in config.MODULES:
        raise HTTPException(404)
    return config.MODULES[module]


REAUTH_SECONDS = 300


def reauth_error(request, c, form):
    """Z2: ponowne potwierdzenie hasłem (i kodem 2FA, gdy włączone) przed ważną zmianą.
    Po udanym potwierdzeniu przez 5 minut kolejne ważne zmiany nie wymagają hasła. Zwraca opis błędu albo None."""
    now = time.time()
    if now - float(request.session.get("reauth_at") or 0) < REAUTH_SECONDS:
        return None
    pw = form.get("confirm_password") or ""
    need_code = bool(c.user["totp_enabled"] and c.user["totp_secret"] and c.settings.get("twofa_enabled") == "1")
    if not pw:
        return "Potwierdź tę zmianę swoim hasłem" + (" i kodem z aplikacji." if need_code else ".")
    user = db.one("SELECT * FROM users WHERE id=?", (c.user["id"],))
    if not security.verify_password(pw, user["password_hash"]):
        security.throttle_fail(f"u:{user['username'].lower()}")
        return "Nieprawidłowe hasło potwierdzające."
    if user["totp_enabled"] and user["totp_secret"] and c.settings.get("twofa_enabled") == "1":
        counter = totp.verify(db.reveal("totp_secret", user["totp_secret"]), form.get("confirm_code") or "", user["totp_last"])
        if counter is None:
            return "Podaj aktualny kod z aplikacji uwierzytelniającej."
        db.execute("UPDATE users SET totp_last=? WHERE id=?", (counter, user["id"]))
    request.session["reauth_at"] = now
    return None


def int_or_none(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def float_or_none(value):
    try:
        n = float(str(value).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


# ======================================================================
#  PLIKI: ZDJĘCIA I ZAŁĄCZNIKI
# ======================================================================

def _ext(filename):
    return Path(filename or "").suffix.lower()


async def store_upload(upload: UploadFile, images_only=False):
    """Zapisuje plik; zwraca (stored_name, size, mime) albo rzuca ValueError."""
    ext = _ext(upload.filename)
    allowed = config.IMAGE_EXTENSIONS if images_only else config.ALLOWED_EXTENSIONS
    if ext not in allowed or ext in files.BLOCKED_EXTENSIONS:
        raise ValueError(f"Niedozwolony typ pliku: {upload.filename}")
    data = await upload.read()
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"Plik {upload.filename} jest większy niż {config.MAX_UPLOAD_MB} MB")
    if not data:
        raise ValueError(f"Plik {upload.filename} jest pusty")
    # Typ ustala serwer po zawartości; typ podany przez przeglądarkę (upload.content_type) jest ignorowany.
    mime = files.check_upload(upload.filename, data, allowed)
    stored = secrets.token_hex(16) + ext
    (config.UPLOAD_DIR / stored).write_bytes(data)
    return stored, len(data), mime


def remove_file(stored_name):
    if stored_name:
        p = config.UPLOAD_DIR / Path(stored_name).name
        p.unlink(missing_ok=True)


async def save_attachments(c: Ctx, form, module, object_id=None, term_id=None, history_id=None):
    category = form.get("file_category") if form.get("file_category") in config.FILE_CATEGORIES else None
    errors, saved = [], 0
    for up in form.getlist("files"):
        if not isinstance(up, UploadFile) or not up.filename:
            continue
        try:
            stored, size, mime = await store_upload(up)
        except ValueError as e:
            errors.append(str(e))
            continue
        aid = db.execute(
            """INSERT INTO attachments(module,object_id,term_id,original_name,stored_name,mime,size,uploaded_by,uploaded_at,
                   category,history_id) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (module, object_id, term_id, Path(up.filename).name, stored, mime, size, c.user["id"], db.now_str(),
             category, history_id),
        )
        c.audit("upload", module, "załącznik", aid, f"Dodano załącznik {up.filename}", None,
                {"object_id": object_id, "plik": Path(up.filename).name})
        saved += 1
    for e in errors:
        flash(c.request, e, "error")
    return saved


def attachments_for(module, object_id=None, term_id=None, history_id=None):
    if history_id:
        rows = db.query("SELECT * FROM attachments WHERE history_id=? ORDER BY uploaded_at DESC", (history_id,))
    elif term_id:
        rows = db.query("SELECT * FROM attachments WHERE term_id=? ORDER BY uploaded_at DESC", (term_id,))
    else:
        rows = db.query(
            "SELECT * FROM attachments WHERE module=? AND object_id=? AND term_id IS NULL AND history_id IS NULL AND defect_id IS NULL "
            "ORDER BY uploaded_at DESC",
            (module, object_id),
        )
    return _mark_images(rows)


def attachments_linked(module, object_id):
    """Pliki wszystkich terminów i wpisów historii jednej karty (jednym zapytaniem)."""
    return _mark_images(db.query(
        "SELECT * FROM attachments WHERE term_id IN (SELECT term_id FROM service_history WHERE module=? AND object_id=?) "
        "OR history_id IN (SELECT id FROM service_history WHERE module=? AND object_id=?) ORDER BY uploaded_at DESC",
        (module, object_id, module, object_id)))


def _mark_images(rows):
    for r in rows:
        r["is_image"] = _ext(r["original_name"]) in config.IMAGE_EXTENSIONS and (r["mime"] or "").startswith("image/")
    return rows


# ======================================================================
#  PWA
# ======================================================================

@app.get("/sw.js")
def service_worker():
    # Numer wersji nie jest widoczny przed zalogowaniem – w adresach plików jest tylko jej skrót (od 1.2.0).
    js = (config.BASE_DIR / "static" / "js" / "sw.js").read_text(encoding="utf-8").replace(config.APP_VERSION, ASSET_V)
    return Response(js, media_type="application/javascript",
                    headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest")
def manifest():
    data = {  # bez nazwy firmy – manifest jest dostępny przed zalogowaniem (od 1.2.0)
        "name": config.APP_NAME,
        "short_name": config.APP_NAME,
        "description": config.APP_TAGLINE,
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#F2F5FA",
        "theme_color": "#1F3B70",
        "lang": "pl",
        "icons": [
            {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "/static/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    return JSONResponse(data, media_type="application/manifest+json")


@app.get("/offline", response_class=HTMLResponse)
def offline(request: Request):
    return render(request, "offline.html")


# ======================================================================
#  KREATOR PIERWSZEGO URUCHOMIENIA
# ======================================================================

def _setup_step(request):
    if request.session.get("setup_code"):
        return 3
    return 2 if request.session.get("setup_company") else 1


@app.get("/kreator", response_class=HTMLResponse)
def setup_get(request: Request, krok: int = 0):
    if owner_exists() and not request.session.get("setup_code"):
        return go("/logowanie")
    if not owner_exists():
        kod_instalacyjny.ensure()
    step = _setup_step(request)
    if krok == 1 and step == 2:
        step = 1
    return render(request, "setup.html", step=step, data=request.session.get("setup_company") or {},
                  code=request.session.get("setup_code"), errors=[])


@app.post("/kreator/firma")
async def setup_company(request: Request):
    if owner_exists():
        return go("/logowanie")
    form = await form_data(request)
    ip_key = f"kreator:{client_ip(request)}"
    wait = security.throttle_wait(ip_key)
    if wait:
        return render(request, "setup.html", step=1, data={}, errors=[f"Za dużo prób. Spróbuj za {wait} s."], status=429)
    if not kod_instalacyjny.check(form.get("install_code")):
        security.throttle_fail(ip_key)
        return render(request, "setup.html", step=1, data={k: form.get(k) for k in ("company_name", "remind_days", "urgent_days")},
                      errors=["Nieprawidłowy kod instalacyjny. Znajdziesz go w pliku kod-instalacyjny.txt w folderze danych "
                              "programu albo w oknie konsoli serwera."], status=400)
    security.throttle_reset(ip_key)
    name = (form.get("company_name") or "").strip()
    remind, urgent = int_or_none(form.get("remind_days")), int_or_none(form.get("urgent_days"))
    remind = 30 if remind is None else remind
    urgent = 7 if urgent is None else urgent
    errors = []
    if not name:
        errors.append("Podaj nazwę firmy.")
    if not 1 <= remind <= 365:
        errors.append("Okres przypomnień musi mieścić się w zakresie 1–365 dni.")
    if not 0 <= urgent <= remind:
        errors.append("Próg „pilne” nie może być większy niż okres przypomnień.")
    data = {"company_name": name, "remind_days": remind, "urgent_days": urgent}
    if errors:
        return render(request, "setup.html", step=1, data=data, errors=errors)
    request.session["setup_company"] = data
    return go("/kreator")


@app.post("/kreator/wlasciciel")
async def setup_owner(request: Request):
    if owner_exists():
        return go("/logowanie")
    company = request.session.get("setup_company")
    if not company:
        return go("/kreator")
    form = await form_data(request)
    f = {k: (form.get(k) or "").strip() for k in ("full_name", "username", "email", "phone")}
    pw, pw2 = form.get("password") or "", form.get("password2") or ""
    errors = []
    if not f["full_name"]:
        errors.append("Podaj imię i nazwisko właściciela.")
    if len(f["username"]) < 3 or " " in f["username"]:
        errors.append("Login musi mieć co najmniej 3 znaki i nie może zawierać spacji.")
    problems = security.password_problems(pw, f["username"])
    if problems:
        errors.append("Hasło nie spełnia wymagań: " + ", ".join(problems) + ".")
    if pw != pw2:
        errors.append("Hasła nie są takie same.")
    if errors:
        return render(request, "setup.html", step=2, data=company, owner=f, errors=errors)
    code = security.generate_recovery_code()
    with db.tx() as conn:
        for k in ("company_name", "remind_days", "urgent_days"):
            conn.execute("UPDATE settings SET value=? WHERE key=?", (str(company[k]), k))
        cur = conn.execute(
            """INSERT INTO users(username,password_hash,full_name,email,phone,role,is_primary,
                                 recovery_hash,recovery_created_at,created_at)
               VALUES(?,?,?,?,?,'owner',1,?,?,?)""",
            (f["username"], security.hash_password(pw), f["full_name"], f["email"], f["phone"],
             security.hash_recovery_code(code), db.now_str(), db.now_str()),
        )
        uid = cur.lastrowid
    user = db.one("SELECT * FROM users WHERE id=?", (uid,))
    security.audit(user, "setup", None, "system", None, "Kreator: utworzono głównego właściciela i ustawienia firmy",
                   ip=client_ip(request))
    request.session["setup_code"] = code
    request.session["setup_uid"] = uid
    kod_instalacyjny.remove()
    return go("/kreator")


@app.get("/kreator/kod.txt")
def setup_code_file(request: Request):
    code = request.session.get("setup_code")
    if not code:
        raise HTTPException(404)
    return _code_file(code, db.get_settings().get("company_name"))


def _code_file(code, company):
    text = (
        f"{config.APP_NAME} – kod odzyskiwania konta właściciela\r\n"
        f"Firma: {company or ''}\r\n"
        f"Wygenerowano: {datetime.now().strftime('%d.%m.%Y %H:%M')}\r\n\r\n"
        f"KOD: {code}\r\n\r\n"
        "Kod pozwala ustawić nowe hasło, gdy zapomnisz obecnego.\r\n"
        "Przechowuj go w bezpiecznym miejscu, oddzielnie od komputera.\r\n"
        "Po użyciu kodu program wygeneruje nowy.\r\n"
    )
    return Response(text.encode("utf-8"), media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="kod-odzyskiwania.txt"'})


@app.post("/kreator/zakoncz")
async def setup_finish(request: Request):
    code = request.session.get("setup_code")
    uid = request.session.get("setup_uid")
    if not code or not uid:
        return go("/logowanie")
    form = await form_data(request)
    if not form.get("saved"):
        return render(request, "setup.html", step=3, code=code, data={},
                      errors=["Potwierdź, że kod odzyskiwania został zapisany."])
    db.set_setting("setup_done", "1")
    user = db.one("SELECT * FROM users WHERE id=?", (uid,))
    for k in ("setup_code", "setup_uid", "setup_company"):
        request.session.pop(k, None)
    _start_session(request, user)
    try:
        svc.create_backup("start")
    except Exception:
        pass
    flash(request, "Program jest gotowy. Dodaj pracowników, pojazdy, maszyny i terminy.")
    return go("/")


# ======================================================================
#  LOGOWANIE
# ======================================================================

def _start_session(request, user):
    csrf = request.session.get("csrf")
    request.session.clear()
    if csrf:
        request.session["csrf"] = csrf
    request.session["uid"] = user["id"]
    request.session["sv"] = user["session_version"]
    request.session["login_ts"] = time.time()
    sessions.rotate(request)
    security.throttle_reset(client_ip(request))
    db.execute("UPDATE users SET last_login=?, failed_attempts=0, locked_until=NULL WHERE id=?",
               (db.now_str(), user["id"]))


def _account_key(username):
    return "u:" + (username or "").strip().lower()[:80]


def _register_fail(user, request, reason, username=None):
    security.throttle_fail(client_ip(request))
    if user or username:
        # Z6: spowolnienie także dla konta (próby z wielu adresów), bez trwałej blokady.
        key = _account_key(user["username"] if user else username)
        security.throttle_fail(key, max_delay=config.LOGIN_ACCOUNT_MAX_DELAY)
        if user:
            fails = (db.one("SELECT fails FROM login_throttle WHERE ip=?", (key,)) or {}).get("fails", 0)
            if fails == config.LOGIN_FREE_FAILS or (fails > config.LOGIN_FREE_FAILS and fails % 20 == 0):
                security.alert("password", f"Seria błędnych haseł dla konta {user['username']}: {fails} prób "
                                           f"(ostatnia z adresu {client_ip(request)}).", user["id"])
    security.audit(user, "login_failed", None, "konto", user["id"] if user else None, reason, ip=client_ip(request))


def _throttled(request, username=None):
    wait = security.throttle_wait(client_ip(request))
    if username:
        wait = max(wait, security.throttle_wait(_account_key(username)))
    return wait


DEVICE_COOKIE = "niezapominajka_urzadzenie"


def _device_check(request, response, user):
    """Z5: rozpoznawanie urządzenia (losowy znacznik w ciasteczku). Nowe urządzenie konta – alert dla właścicieli."""
    raw = request.cookies.get(DEVICE_COOKIE) or ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,64}", raw):
        raw = secrets.token_urlsafe(24)
    dev = hashlib.sha256(("urzadzenie:" + raw).encode()).hexdigest()
    ua = (request.headers.get("user-agent") or "")[:200]
    known = db.one("SELECT 1 FROM known_devices WHERE user_id=? AND device=?", (user["id"], dev))
    had_any = db.one("SELECT 1 FROM known_devices WHERE user_id=? LIMIT 1", (user["id"],))
    now = db.now_str()
    db.execute("""INSERT INTO known_devices(user_id,device,first_seen,last_seen,ip,user_agent) VALUES(?,?,?,?,?,?)
                  ON CONFLICT(user_id,device) DO UPDATE SET last_seen=excluded.last_seen, ip=excluded.ip,
                  user_agent=excluded.user_agent""", (user["id"], dev, now, now, client_ip(request), ua))
    if not known and had_any:
        security.alert("device", f"Logowanie na konto {user['username']} z nowego urządzenia "
                                 f"(adres {client_ip(request)}, {_short_ua(ua)}).", user["id"])
    response.set_cookie(DEVICE_COOKIE, raw, max_age=3 * 365 * 86400, httponly=True, samesite="lax",
                        secure=sessions.is_https(request.scope))
    return response


def _short_ua(ua):
    for name in ("Edg", "Firefox", "Chrome", "Safari"):
        if name in ua:
            system = next((x for x in ("Android", "iPhone", "Windows", "Mac OS", "Linux") if x in ua), "")
            return f"{ {'Edg': 'Edge'}.get(name, name)} {system}".strip()
    return ua[:60] or "nieznana przeglądarka"


@app.get("/logowanie", response_class=HTMLResponse)
def login_get(request: Request, next: str = "/"):
    if not owner_exists():
        return go("/kreator")
    if load_user(request):
        return go("/")
    idle = request.session.pop("idle_logout", None)
    return render(request, "login.html", next=safe_back(next, "/"),
                  error="Wylogowano po 30 minutach bezczynności (konto właściciela). Zaloguj się ponownie." if idle else None,
                  insecure=insecure_connection(request))


@app.post("/logowanie")
async def login_post(request: Request):
    form = await form_data(request)
    username = (form.get("username") or "").strip()
    password = form.get("password") or ""
    nxt = safe_back(form.get("next"), "/")
    insecure = insecure_connection(request)
    wait = _throttled(request, username)
    if wait:
        return render(request, "login.html", next=nxt, username=username, error=security.wait_message(wait),
                      insecure=insecure)
    user = db.one("SELECT * FROM users WHERE username=? COLLATE NOCASE", (username,))
    if not user:
        security.burn_password_check(password)  # ten sam czas odpowiedzi co dla istniejącego loginu
    if not user or not security.verify_password(password, user["password_hash"]):
        _register_fail(user, request, "Nieudane logowanie" + (f": {username[:60]}" if not user else ""), username)
        return render(request, "login.html", next=nxt, username=username, error="Nieprawidłowy login lub hasło.",
                      insecure=insecure)
    if not user["active"]:
        _register_fail(user, request, "Próba logowania na nieaktywne konto")
        return render(request, "login.html", next=nxt, username=username,
                      error="Konto jest wyłączone. Skontaktuj się z właścicielem.", insecure=insecure)
    if user["totp_enabled"] and user["totp_secret"] and db.get_settings().get("twofa_enabled") == "1":
        request.session["pending_uid"] = user["id"]
        request.session["pending_ts"] = time.time()
        request.session["pending_next"] = nxt
        return go("/logowanie/kod")
    _start_session(request, user)
    security.throttle_reset(_account_key(user["username"]))
    security.audit(user, "login", None, "konto", user["id"], "Zalogowano", ip=client_ip(request))
    return _device_check(request, go(nxt), user)


def _pending_user(request):
    uid = request.session.get("pending_uid")
    if not uid or time.time() - request.session.get("pending_ts", 0) > 300:
        request.session.pop("pending_uid", None)
        return None
    return db.one("SELECT * FROM users WHERE id=? AND active=1", (uid,))


@app.get("/logowanie/kod", response_class=HTMLResponse)
def login_code_get(request: Request):
    if not _pending_user(request):
        return go("/logowanie")
    return render(request, "login_code.html", error=None)


@app.post("/logowanie/kod")
async def login_code_post(request: Request):
    form = await form_data(request)
    user = _pending_user(request)
    if not user:
        flash(request, "Minęło zbyt dużo czasu. Zaloguj się ponownie.", "warn")
        return go("/logowanie")
    wait = _throttled(request, user["username"])
    if wait:
        return render(request, "login_code.html", error=security.wait_message(wait))
    counter = totp.verify(db.reveal("totp_secret", user["totp_secret"]), form.get("code"), user["totp_last"])
    if counter is None:
        _register_fail(user, request, "Nieprawidłowy kod logowania dwuetapowego")
        return render(request, "login_code.html", error="Nieprawidłowy kod. Sprawdź, czy czas w telefonie jest ustawiony automatycznie.")
    db.execute("UPDATE users SET totp_last=? WHERE id=?", (counter, user["id"]))
    nxt = safe_back(request.session.get("pending_next"), "/")
    _start_session(request, user)
    security.throttle_reset(_account_key(user["username"]))
    security.audit(user, "login", None, "konto", user["id"], "Zalogowano (z kodem dwuetapowym)", ip=client_ip(request))
    return _device_check(request, go(nxt), user)


@app.post("/wyloguj")
async def logout(request: Request):
    await form_data(request)
    user = load_user(request)
    if user:
        security.audit(user, "logout", None, "konto", user["id"], "Wylogowano", ip=client_ip(request))
    request.session.clear()
    sessions.destroy(request)  # sesja znika z serwera – skopiowane ciasteczko przestaje działać
    return go("/logowanie")


@app.get("/odzyskiwanie", response_class=HTMLResponse)
def recovery_get(request: Request):
    return render(request, "recovery.html", error=None, new_code=None)


GENERIC_RECOVERY_ERROR = "Nieprawidłowy login właściciela lub kod odzyskiwania."


@app.post("/odzyskiwanie")
async def recovery_post(request: Request):
    form = await form_data(request)
    username = (form.get("username") or "").strip()
    code = form.get("code") or ""
    pw, pw2 = form.get("password") or "", form.get("password2") or ""
    wait = _throttled(request)
    if wait:
        return render(request, "recovery.html", username=username, new_code=None, error=security.wait_message(wait))
    # Kod działa tylko dla aktywnego właściciela. Wyłączone konto nie wróci samo przez kod odzyskiwania.
    user = db.one("SELECT * FROM users WHERE username=? COLLATE NOCASE AND role='owner' AND active=1", (username,))
    if not user or not user["recovery_hash"]:
        security.burn_password_check(code)
        _register_fail(user, request, "Nieudana próba użycia kodu odzyskiwania")
        return render(request, "recovery.html", username=username, new_code=None, error=GENERIC_RECOVERY_ERROR)
    if not security.verify_recovery_code(code, user["recovery_hash"]):
        _register_fail(user, request, "Nieudana próba użycia kodu odzyskiwania")
        return render(request, "recovery.html", username=username, new_code=None, error=GENERIC_RECOVERY_ERROR)
    problems = security.password_problems(pw, user["username"])
    if problems or pw != pw2:
        msg = ("Hasło nie spełnia wymagań: " + ", ".join(problems) + ".") if problems else "Hasła nie są takie same."
        return render(request, "recovery.html", username=username, new_code=None, error=msg)
    new_code = security.generate_recovery_code()
    db.execute(
        """UPDATE users SET password_hash=?, recovery_hash=?, recovery_created_at=?, must_change_password=0,
                  failed_attempts=0, locked_until=NULL, session_version=session_version+1,
                  totp_enabled=0, totp_secret=NULL, totp_last=NULL WHERE id=?""",
        (security.hash_password(pw), security.hash_recovery_code(new_code), db.now_str(), user["id"]),
    )
    sessions.delete_user_sessions(user["id"])
    security.throttle_reset(client_ip(request))
    security.audit(user, "recovery", None, "konto", user["id"], "Ustawiono nowe hasło kodem odzyskiwania (logowanie dwuetapowe wyłączone – skonfiguruj je ponownie)",
                   ip=client_ip(request))
    _offer_code(request, new_code)
    return render(request, "recovery.html", new_code=new_code, error=None, keep_code=True)


def _offer_code(request, code):
    """Kod do jednorazowego pobrania jako plik .txt – ważny 10 minut i tylko do następnej strony."""
    request.session["show_code"] = {"code": code, "ts": time.time()}


@app.get("/kod-odzyskiwania.txt")
def code_download(request: Request):
    item = request.session.pop("show_code", None)
    if not isinstance(item, dict) or time.time() - item.get("ts", 0) > 600:
        raise HTTPException(404, "Kod można pobrać tylko zaraz po jego wyświetleniu.")
    return _code_file(item["code"], db.get_settings().get("company_name"))


# ======================================================================
#  PROFIL I HASŁO
# ======================================================================

@app.get("/zmien-haslo", response_class=HTMLResponse)
def force_password_get(request: Request):
    c = ctx(request, allow_password_change=True)
    return render(request, "change_password.html", c, errors=[])


@app.post("/zmien-haslo")
async def force_password_post(request: Request):
    c = ctx(request, allow_password_change=True)
    form = await form_data(request)
    errors = _change_password(c, form)
    if errors:
        return render(request, "change_password.html", c, errors=errors)
    flash(request, "Hasło zostało zmienione.")
    return go("/")


def _change_password(c, form):
    current = form.get("current") or ""
    pw, pw2 = form.get("password") or "", form.get("password2") or ""
    errors = []
    if not security.verify_password(current, c.user["password_hash"]):
        errors.append("Obecne hasło jest nieprawidłowe.")
    problems = security.password_problems(pw, c.user["username"])
    if problems:
        errors.append("Nowe hasło nie spełnia wymagań: " + ", ".join(problems) + ".")
    if pw != pw2:
        errors.append("Nowe hasła nie są takie same.")
    if current and pw == current:
        errors.append("Nowe hasło musi różnić się od obecnego.")
    if errors:
        return errors
    db.execute("UPDATE users SET password_hash=?, must_change_password=0, session_version=session_version+1 WHERE id=?",
               (security.hash_password(pw), c.user["id"]))
    # Zmiana hasła wylogowuje wszystkie inne urządzenia; bieżąca sesja dostaje nowy identyfikator.
    sessions.delete_user_sessions(c.user["id"], except_token_hash=c.request.scope.get("nz_session_hash"))
    sessions.rotate(c.request)
    c.audit("password", None, "konto", c.user["id"], "Zmiana własnego hasła (inne urządzenia wylogowane)")
    c.request.session["sv"] = c.user["session_version"] + 1
    return []


@app.get("/profil", response_class=HTMLResponse)
def profile_get(request: Request):
    c = ctx(request)
    emp = db.one("SELECT * FROM employees WHERE id=?", (c.user["employee_id"],)) if c.user["employee_id"] else None
    return render(request, "profile.html", c, errors=[], employee=emp, new_code=None,
                  session_count=sessions.count_user_sessions(c.user["id"]))


@app.post("/profil/wyloguj-wszedzie")
async def logout_everywhere(request: Request):
    c = ctx(request)
    await form_data(request)
    sessions.delete_user_sessions(c.user["id"])
    db.execute("UPDATE users SET session_version=session_version+1 WHERE id=?", (c.user["id"],))
    c.audit("logout", None, "konto", c.user["id"], "Wylogowano na wszystkich urządzeniach")
    request.session.clear()
    sessions.destroy(request)
    flash(request, "Wylogowano na wszystkich urządzeniach.")
    return go("/logowanie")


@app.post("/profil/dane")
async def profile_data(request: Request):
    c = ctx(request)
    form = await form_data(request)
    before = dict(c.user)
    vals = {k: (form.get(k) or "").strip() for k in ("full_name", "email", "phone")}
    channel = form.get("notify_channel") if form.get("notify_channel") in config.USER_CHANNELS else "none"
    db.execute("UPDATE users SET full_name=?, email=?, phone=?, notify_channel=? WHERE id=?",
               (vals["full_name"], vals["email"], vals["phone"], channel, c.user["id"]))
    c.audit("update", None, "konto", c.user["id"], "Zmiana danych własnego konta", before,
            db.one("SELECT * FROM users WHERE id=?", (c.user["id"],)))
    flash(request, "Zapisano dane konta.")
    return go("/profil")


@app.post("/profil/haslo")
async def profile_password(request: Request):
    c = ctx(request)
    form = await form_data(request)
    errors = _change_password(c, form)
    if errors:
        return render(request, "profile.html", c, errors=errors, employee=None, new_code=None,
                      session_count=sessions.count_user_sessions(c.user["id"]))
    flash(request, "Hasło zostało zmienione.")
    return go("/profil")


@app.post("/profil/kod")
async def profile_new_code(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    if not security.verify_password(form.get("current") or "", c.user["password_hash"]):
        return render(request, "profile.html", c, errors=["Aby wygenerować nowy kod, podaj poprawne obecne hasło."],
                      employee=None, new_code=None, session_count=sessions.count_user_sessions(c.user["id"]))
    code = security.generate_recovery_code()
    db.execute("UPDATE users SET recovery_hash=?, recovery_created_at=? WHERE id=?",
               (security.hash_recovery_code(code), db.now_str(), c.user["id"]))
    c.audit("recovery_code", None, "konto", c.user["id"], "Wygenerowano nowy kod odzyskiwania")
    _offer_code(request, code)
    c.user = db.one("SELECT * FROM users WHERE id=?", (c.user["id"],))
    return render(request, "profile.html", c, errors=[], employee=None, new_code=code, keep_code=True,
                  session_count=sessions.count_user_sessions(c.user["id"]))


# ======================================================================
#  PULPIT – PRZYPOMNIENIA
# ======================================================================

def _filtered_terms(c, module=None, view="todo", q="", mine=False, object_id=None, maps=None):
    where, params = c.acc.terms_sql()
    sql = f"SELECT * FROM terms WHERE {where}"
    if module:
        sql += " AND module=?"
        params.append(module)
    if object_id:
        sql += " AND object_id=?"
        params.append(object_id)
    if mine:
        own, own_p = svc.own_employee_filter(c.user)
        if own:
            sql += " AND " + own
            params += own_p
        else:
            sql += " AND 0"
    if view == "done":
        sql += " AND status='done' ORDER BY done_date DESC, due_date DESC LIMIT 500"
    else:
        sql += " AND status='open' ORDER BY due_date"
    terms = svc.enrich_terms(db.query(sql, params), c.settings, maps)
    if view == "todo":
        terms = [t for t in terms if t["status_key"] in ("overdue", "urgent", "soon")]
    elif view in ("overdue", "urgent", "soon"):
        terms = [t for t in terms if t["status_key"] == view]
    if q:
        ql = q.lower()
        terms = [t for t in terms if ql in " ".join(str(x or "") for x in (
            t["display_title"], t["object_name"], t["responsible_name"], t.get("notes"),
            t.get("counterparty"), t.get("document_number"))).lower()]
    return terms


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, widok: str = "todo", modul: str = "", q: str = "", moje: int = 0):
    c = ctx(request)
    module = modul if modul in config.MODULES else None
    maps = svc.name_maps()
    terms = _filtered_terms(c, module, widok, q.strip(), bool(moje), maps=maps)
    all_open = _filtered_terms(c, None, "all", maps=maps)
    counts = {k: sum(1 for t in all_open if t["status_key"] == k) for k in ("overdue", "urgent", "soon")}
    mine_count = 0
    if c.user["employee_id"]:
        mine_count = sum(1 for t in _filtered_terms(c, None, "todo", mine=True, maps=maps))
    no_code = c.is_owner and not c.user["recovery_hash"]
    visible_modules = [m for m in config.MODULES if c.can(m, "view")]
    return render(request, "dashboard.html", c, terms=terms, counts=counts, view=widok, module=module,
                  q=q, mine=bool(moje), mine_count=mine_count, no_code=no_code,
                  visible_modules=visible_modules, defects_new=defects.pending_count(c),
                  alerts=security.unseen_alerts() if c.is_owner else [],
                  remote_no_2fa=c.is_owner and (c.settings.get("remote_mode") or "off") != "off" and extra.remote_2fa_problem(c.settings),
                  my_cards=[(m, o) for m, o in c.acc.reportable() if c.acc.caretaker_of(m, o)])


# ======================================================================
#  MODUŁY – LISTA I KARTA OBIEKTU
# ======================================================================

@app.get("/m/{module}", response_class=HTMLResponse)
def module_list(request: Request, module: str, q: str = "", widok: str = "all"):
    meta = module_or_404(module)
    c = ctx(request)
    c.require(module, "view")
    if not meta["has_objects"]:
        terms = _filtered_terms(c, module, widok if widok in ("all", "todo", "done", "overdue") else "all", q.strip())
        return render(request, "company_list.html", c, module=module, meta=meta, terms=terms, q=q, view=widok)
    objects = svc.all_objects(module)
    where, params = c.acc.terms_sql()
    terms = svc.enrich_terms(db.query(f"SELECT * FROM terms WHERE module=? AND status='open' AND {where}", [module] + params),
                             c.settings)
    order = {"overdue": 0, "urgent": 1, "soon": 2, "ok": 3}
    by_obj = {}
    for t in terms:
        by_obj.setdefault(t["object_id"], []).append(t)
    emps = {e["id"]: e for e in svc.employees_brief()}
    # Notatek poufnych nie przeszukujemy dla osób bez prawa edycji – wynik zdradzałby ich treść.
    searchable = [f["name"] for f in visible_fields(c, module)]
    rows = []
    for o in objects:
        ts = sorted(by_obj.get(o["id"], []), key=lambda t: (order[t["status_key"]], t["due_date"]))
        o = dict(o)
        o["display"] = svc.object_display(module, o)
        o["open_count"] = len(ts)
        o["next_term"] = ts[0] if ts else None
        o["worst"] = ts[0]["status_key"] if ts else None
        o["responsible"] = emps.get(o.get("responsible_employee_id"))
        rows.append(o)
    if q:
        ql = q.strip().lower()
        rows = [o for o in rows if ql in " ".join(str(o.get(n) or "") for n in searchable).lower()
                or ql in o["display"].lower()]
    if widok == "alert":
        rows = [o for o in rows if o["worst"] in ("overdue", "urgent", "soon")]
    return render(request, "module_list.html", c, module=module, meta=meta, rows=rows, q=q, view=widok)


def visible_fields(c, module, level=access.VIEW):
    """Pola karty bez notatek poufnych, gdy konto nie ma do nich dostępu (od 1.2.0 osobne ustawienie)."""
    return [f for f in config.MODULES[module]["fields"] if not f.get("restricted") or c.acc.private_notes(level)]


@app.get("/m/{module}/nowy", response_class=HTMLResponse)
def object_new(request: Request, module: str):
    meta = module_or_404(module)
    if not meta["has_objects"]:
        return go(f"/terminy/nowy?modul={module}")
    c = ctx(request)
    c.require(module, "add")
    return render(request, "object_form.html", c, module=module, meta=meta, obj={}, errors=[],
                  custom=svc.custom_fields(module), cvalues={}, employees=svc.employees_brief())


def parse_custom(module, form):
    """Własne pola (cf_*) karty albo wpisu historii."""
    cvals, errors = {}, []
    for cf in svc.custom_fields(module):
        raw = (form.get(f"cf_{cf['id']}") or "").strip()
        if cf["field_type"] == "number" and raw and float_or_none(raw) is None:
            errors.append(f"Pole „{cf['name']}” musi być liczbą.")
        if cf["field_type"] == "date" and raw and not svc.parse_date(raw):
            errors.append(f"Pole „{cf['name']}” musi być datą.")
        if cf["required"] and not raw:
            errors.append(f"Pole „{cf['name']}” jest wymagane.")
        cvals[cf["id"]] = raw
    return cvals, errors


def _bosses(employee_id):
    """Wszyscy przełożeni pracownika w górę. Kończy się także wtedy, gdy w starszych danych jest już pętla."""
    boss = {e["id"]: e["supervisor_id"] for e in db.query("SELECT id, supervisor_id FROM employees")}
    out, cur = [], boss.get(employee_id)
    while cur and cur not in out:
        out.append(cur)
        cur = boss.get(cur)
    return out


def _parse_object_form(c, module, form, object_id=None):
    meta = config.MODULES[module]
    data, errors = {}, []
    for f in visible_fields(c, module, access.EDIT):
        raw = (form.get(f["name"]) or "").strip()
        if f.get("upper"):
            raw = " ".join(raw.upper().split())
        if f["type"] in ("number", "employee"):
            val = int_or_none(raw) if raw else None
            if raw and val is None:
                errors.append(f"Pole „{f['label']}” musi być liczbą.")
        elif f["type"] == "date":
            val = raw if svc.parse_date(raw) else None
        elif f["type"] == "select":
            val = raw if raw in f["options"] else f.get("default")
        else:
            val = raw or f.get("blank")
        if f["type"] == "employee" and val and not svc.get_object("employees", val):
            val = None
        if f["name"] == "supervisor_id" and val and object_id:
            if val == object_id:
                errors.append("Pracownik nie może być swoim przełożonym.")
            elif object_id in _bosses(val):
                errors.append("Ten przełożony podlega pośrednio temu pracownikowi. Wybierz inną osobę.")
        if f.get("required") and val in (None, ""):
            errors.append(f"Pole „{f['label']}” jest wymagane.")
        if f["type"] == "email" and val and "@" not in val:
            errors.append("Podaj poprawny adres e-mail.")
        if f.get("unique") and val:
            dup = db.one(f"SELECT id FROM {meta['table']} WHERE {f['name']}=? COLLATE NOCASE AND id<>?",
                         (val, object_id or 0))
            if dup:
                errors.append(f"{f['label']} „{val}” jest już zapisany w innym rekordzie.")
        data[f["name"]] = val
    cvals, cf_errors = parse_custom(module, form)
    errors += cf_errors
    return data, cvals, errors


async def _handle_photo(form, current=None):
    up = form.get("photo")
    if form.get("remove_photo"):
        remove_file(current)
        current = None
    if isinstance(up, UploadFile) and up.filename:
        stored, _, _ = await store_upload(up, images_only=True)
        remove_file(current)
        current = stored
    return current


@app.post("/m/{module}/nowy")
async def object_create(request: Request, module: str):
    meta = module_or_404(module)
    c = ctx(request)
    c.require(module, "add")
    form = await form_data(request)
    data, cvals, errors = _parse_object_form(c, module, form)
    photo = None
    if not errors:
        try:
            photo = await _handle_photo(form)
        except ValueError as e:
            errors.append(str(e))
    if errors:
        return render(request, "object_form.html", c, module=module, meta=meta, obj=data, errors=errors,
                      custom=svc.custom_fields(module), cvalues=cvals, employees=svc.employees_brief())
    cols = list(data) + ["photo_path", "created_at", "updated_at"]
    vals = list(data.values()) + [photo, db.now_str(), db.now_str()]
    with db.tx() as conn:
        cur = conn.execute(f"INSERT INTO {meta['table']}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", vals)
        oid = cur.lastrowid
        svc.save_custom_values(conn, module, oid, cvals)
    obj = svc.get_object(module, oid)
    c.audit("create", module, meta["single"].lower(), oid, f"Dodano: {svc.object_display(module, obj)}", None, obj)
    flash(request, f"Dodano: {svc.object_display(module, obj)}.")
    return go(f"/m/{module}/{oid}")


@app.get("/m/{module}/{oid}", response_class=HTMLResponse)
def object_detail(request: Request, module: str, oid: int, rodzaj: str = "", rok: str = ""):
    meta = module_or_404(module)
    c = ctx(request)
    obj = svc.get_object(module, oid)
    if not obj:
        raise HTTPException(404)
    own = module == "employees" and c.user["employee_id"] == oid
    card = c.acc.card(module, obj)
    if not card:
        raise HTTPException(403)
    if card == "simple":
        return defects.simple_card(request, c, module, obj)
    where, params = c.acc.terms_sql()
    rows = db.query(f"SELECT * FROM terms WHERE module=? AND object_id=? AND {where} ORDER BY status, due_date",
                    [module, oid] + params)
    terms = svc.enrich_terms(rows, c.settings)
    open_terms = [t for t in terms if t["status"] == "open"]
    done_terms = sorted([t for t in terms if t["status"] == "done"], key=lambda t: t["done_date"] or "", reverse=True)
    people = {f["name"]: svc.get_object("employees", obj[f["name"]])
              for f in meta["fields"] if f["type"] == "employee" and obj.get(f["name"])}
    extra = {}
    if module == "employees":
        extra["vehicles"] = [dict(v, display=svc.object_display("vehicles", v)) for v in db.query(
            f"SELECT * FROM vehicles WHERE responsible_employee_id=? ORDER BY {svc.object_order('vehicles')}", (oid,))]
        extra["machines"] = db.query("SELECT * FROM machines WHERE responsible_employee_id=? ORDER BY name", (oid,))
        extra["account"] = db.one("SELECT id, username FROM users WHERE employee_id=?", (oid,))
        extra.update(kadry.employee_card(c, oid, open_terms))
    if module in config.HISTORY_MODULES:
        extra["history"] = kadry.history_card(c, module, oid, rodzaj, rok)
        # Terminy z wpisem w historii serwisowej pokazujemy tylko w niej, bez powtarzania.
        linked = {r["term_id"] for r in db.query(
            "SELECT term_id FROM service_history WHERE module=? AND object_id=? AND term_id IS NOT NULL", (module, oid))}
        extra["done_total"] = len(done_terms)
        done_terms = [t for t in done_terms if t["id"] not in linked]
    if c.can(module, "edit"):
        extra["changes"] = object_changes(module, oid, 6, acc=c.acc)
    if module in config.HISTORY_MODULES:
        extra["defects"] = defects.for_object(c, module, oid)
    return render(request, "object_detail.html", c, module=module, meta=meta, obj=obj,
                  title=svc.object_display(module, obj), open_terms=open_terms, done_terms=done_terms,
                  custom=svc.custom_fields(module), cvalues=svc.custom_values(module, oid),
                  attachments=attachments_for(module, oid), people=people, fields=visible_fields(c, module), extra=extra, own=own)


@app.get("/m/{module}/{oid}/edycja", response_class=HTMLResponse)
def object_edit(request: Request, module: str, oid: int):
    meta = module_or_404(module)
    c = ctx(request)
    c.require(module, "edit")
    obj = svc.get_object(module, oid)
    if not obj:
        raise HTTPException(404)
    return render(request, "object_form.html", c, module=module, meta=meta, obj=obj, errors=[],
                  custom=svc.custom_fields(module), cvalues=svc.custom_values(module, oid),
                  employees=svc.employees_brief())


@app.post("/m/{module}/{oid}/edycja")
async def object_update(request: Request, module: str, oid: int):
    meta = module_or_404(module)
    c = ctx(request)
    c.require(module, "edit")
    before = svc.get_object(module, oid)
    if not before:
        raise HTTPException(404)
    form = await form_data(request)
    data, cvals, errors = _parse_object_form(c, module, form, oid)
    photo = before.get("photo_path")
    if not errors:
        try:
            photo = await _handle_photo(form, photo)
        except ValueError as e:
            errors.append(str(e))
    if errors:
        obj = dict(before)
        obj.update(data)
        return render(request, "object_form.html", c, module=module, meta=meta, obj=obj, errors=errors,
                      custom=svc.custom_fields(module), cvalues=cvals, employees=svc.employees_brief())
    before_cv = svc.custom_values(module, oid)
    sets = ", ".join(f"{k}=?" for k in data) + ", photo_path=?, updated_at=?"
    with db.tx() as conn:
        conn.execute(f"UPDATE {meta['table']} SET {sets} WHERE id=?",
                     list(data.values()) + [photo, db.now_str(), oid])
        svc.save_custom_values(conn, module, oid, cvals)
    after = svc.get_object(module, oid)
    names = {cf["id"]: cf["name"] for cf in svc.custom_fields(module)}
    b = dict(before)
    a = dict(after)
    for fid, name in names.items():
        b["pole: " + name] = before_cv.get(fid, "")
        a["pole: " + name] = cvals.get(fid, "")
    c.audit("update", module, meta["single"].lower(), oid, f"Zmieniono: {svc.object_display(module, after)}", b, a)
    flash(request, "Zapisano zmiany.")
    return go(f"/m/{module}/{oid}")


@app.post("/m/{module}/{oid}/usun")
async def object_delete(request: Request, module: str, oid: int):
    meta = module_or_404(module)
    c = ctx(request)
    c.require(module, "delete")
    await form_data(request)
    obj = svc.get_object(module, oid)
    if not obj:
        raise HTTPException(404)
    files = db.query("SELECT stored_name FROM attachments WHERE module=? AND (object_id=? OR term_id IN "
                     "(SELECT id FROM terms WHERE module=? AND object_id=?))", (module, oid, module, oid))
    n_terms = db.one("SELECT COUNT(*) n FROM terms WHERE module=? AND object_id=?", (module, oid))["n"]
    with db.tx() as conn:
        conn.execute("DELETE FROM attachments WHERE term_id IN (SELECT id FROM terms WHERE module=? AND object_id=?)", (module, oid))
        conn.execute("DELETE FROM attachments WHERE module=? AND object_id=?", (module, oid))
        conn.execute("DELETE FROM custom_values WHERE module=? AND object_id IN "
                     "(SELECT id FROM service_history WHERE module=? AND object_id=?)", (hist.section(module), module, oid))
        conn.execute("DELETE FROM service_history WHERE module=? AND object_id=?", (module, oid))
        conn.execute("DELETE FROM terms WHERE module=? AND object_id=?", (module, oid))
        conn.execute("DELETE FROM defect_reports WHERE module=? AND object_id=?", (module, oid))
        conn.execute("DELETE FROM custom_values WHERE module=? AND object_id=?", (module, oid))
        conn.execute(f"DELETE FROM {meta['table']} WHERE id=?", (oid,))
    for f in files:
        remove_file(f["stored_name"])
    remove_file(obj.get("photo_path"))
    c.audit("delete", module, meta["single"].lower(), oid,
            f"Usunięto: {svc.object_display(module, obj)} (terminów: {n_terms}, plików: {len(files)})", obj, None)
    flash(request, f"Usunięto: {svc.object_display(module, obj)}.")
    return go(f"/m/{module}")


@app.get("/zdjecie/{module}/{oid}")
def object_photo(request: Request, module: str, oid: int):
    module_or_404(module)
    c = ctx(request)
    obj = svc.get_object(module, oid)
    if obj and not c.acc.card(module, obj):
        raise HTTPException(403)
    if not obj or not obj.get("photo_path"):
        raise HTTPException(404)
    p = config.UPLOAD_DIR / Path(obj["photo_path"]).name
    if not p.exists():
        raise HTTPException(404)
    mime, inline = files.serve_info(p, p.name)
    if not mime.startswith("image/"):
        mime, inline = "application/octet-stream", False
    return FileResponse(p, media_type=mime, headers=files.file_headers(mime, inline, "zdjecie" + p.suffix, quote))


# ======================================================================
#  TERMINY
# ======================================================================

def _term_or_404(c, tid, action="view"):
    """Termin z kontrolą dostępu: podgląd – co najmniej „Podgląd” rodzaju, zmiany – „Edycja”,
    usuwanie – „Edycja” i prawo usuwania w module, powiadamianie – „Podgląd” i prawo powiadamiania."""
    t = db.one("SELECT * FROM terms WHERE id=?", (tid,))
    if not t:
        raise HTTPException(404)
    need = access.VIEW if action in ("view", "notify") else access.EDIT
    if not c.acc.can_term(t, need):
        raise HTTPException(403)
    if action in ("delete", "notify") and not c.can(t["module"], action):
        raise HTTPException(403)
    return t


def _term_form_ctx(c, module, term, errors, objects=None):
    # Lista rodzajów: tylko te, które konto może edytować (plus obecny rodzaj edytowanego terminu).
    cats = [k for k in svc.categories(module) if c.acc.cat_level(k["id"]) >= access.EDIT
            or (term.get("category_id") and k["id"] == term.get("category_id"))]
    return dict(
        module=module, meta=config.MODULES[module], term=term, errors=errors,
        cats=cats, employees=svc.employees_brief(),
        objects=[{"id": o["id"], "display": svc.object_display(module, o),
                  "resp": o["id"] if module == "employees" else None}
                 for o in (svc.all_objects(module) if config.MODULES[module]["has_objects"] else [])],
    )


@app.get("/terminy/nowy", response_class=HTMLResponse)
def term_new(request: Request, modul: str = "", obiekt: int = 0):
    c = ctx(request)
    if modul not in config.MODULES:
        allowed = [m for m in config.MODULES if c.can(m, "add") and c.acc.cats_with(m, access.EDIT)]
        if not allowed:
            raise HTTPException(403)
        return render(request, "term_pick.html", c, allowed=allowed)
    c.require(modul, "add")
    if not c.acc.cats_with(modul, access.EDIT):
        raise HTTPException(403, "Brak dostępu do żadnego rodzaju terminu w tym module.")
    term = {"object_id": obiekt or None, "responsible_employee_id": None}
    return render(request, "term_form.html", c, **_term_form_ctx(c, modul, term, []))


def _parse_term_form(module, form, c=None, current=None):
    """current: edytowany termin (jego rodzaj może zostać, nawet gdy zniknął z listy)."""
    meta = config.MODULES[module]
    errors = []
    category = (form.get("category") or "").strip()
    new_category = category == "__new__"
    if new_category:
        category = (form.get("category_new") or "").strip()
    t = {
        "category": category,
        "title": (form.get("title") or "").strip() or None,
        "due_date": (form.get("due_date") or "").strip(),
        "object_id": int_or_none(form.get("object_id")) if meta["has_objects"] else None,
        "interval_value": int_or_none(form.get("interval_value")) if form.get("recurring") else None,
        "interval_unit": form.get("interval_unit") if form.get("recurring") else None,
        "remind_days": int_or_none(form.get("remind_days")),
        "responsible_employee_id": int_or_none(form.get("responsible_employee_id")),
        "counterparty": (form.get("counterparty") or "").strip() or None,
        "amount": float_or_none(form.get("amount")) if (form.get("amount") or "").strip() else None,
        "document_number": (form.get("document_number") or "").strip() or None,
        "notes": (form.get("notes") or "").strip() or None,
    }
    if not t["category"]:
        errors.append("Wybierz rodzaj sprawy.")
    elif c is not None:
        cid = access.category_id(module, t["category"])
        if new_category and not c.is_owner:
            errors.append("Nowy rodzaj sprawy może dodać tylko właściciel.")
        elif new_category and cid:
            errors.append("Taki rodzaj sprawy już istnieje – wybierz go z listy.")
        elif not new_category and current and t["category"] == current["category"] and current.get("category_id") is None:
            if not c.is_owner:
                errors.append("Ten termin ma rodzaj spoza listy. Zmienić go może tylko właściciel.")
        elif not new_category and (cid is None or c.acc.cat_level(cid) < access.EDIT):
            errors.append("Brak dostępu do wybranego rodzaju sprawy.")
        t["category_id"] = cid if not (current and t["category"] == current["category"] and current.get("category_id") is None) \
            else current.get("category_id")
    if t["responsible_employee_id"] and not svc.get_object("employees", t["responsible_employee_id"]):
        t["responsible_employee_id"] = None
    if not svc.parse_date(t["due_date"]):
        errors.append("Podaj poprawną datę terminu.")
    if meta["has_objects"]:
        if not t["object_id"] or not svc.get_object(module, t["object_id"]):
            errors.append(f"Wybierz: {meta['single'].lower()}.")
    if form.get("recurring"):
        if not t["interval_value"] or t["interval_value"] < 1 or t["interval_unit"] not in config.INTERVAL_UNITS:
            errors.append("Podaj, co ile powtarza się termin (liczba większa od zera).")
    if t["remind_days"] is not None and not 0 <= t["remind_days"] <= 365:
        errors.append("Własny okres przypomnienia musi mieścić się w zakresie 0–365 dni.")
    if (form.get("amount") or "").strip() and t["amount"] is None:
        errors.append("Kwota musi być liczbą.")
    return t, errors


@app.post("/terminy/nowy")
async def term_create(request: Request):
    c = ctx(request)
    form = await form_data(request)
    module = form.get("module")
    module_or_404(module)
    c.require(module, "add")
    t, errors = _parse_term_form(module, form, c)
    if errors:
        return render(request, "term_form.html", c, **_term_form_ctx(c, module, t, errors))
    if not t["responsible_employee_id"]:
        t["responsible_employee_id"] = svc.default_responsible(module, t["object_id"], t.get("category_id"))
    if form.get("category") == "__new__" and c.is_owner:
        t["category_id"] = db.execute("INSERT INTO categories(module,name,interval_value,interval_unit,sort) VALUES(?,?,?,?,99)",
                                      (module, t["category"], t["interval_value"], t["interval_unit"]))
    t.update(module=module, status="open", created_by=c.user["id"], created_at=db.now_str(), updated_at=db.now_str())
    cols = list(t)
    tid = db.execute(f"INSERT INTO terms({','.join(cols)}) VALUES({','.join('?' * len(cols))})", list(t.values()))
    await save_attachments(c, form, module, t["object_id"], tid)
    term = svc.enrich_terms([db.one("SELECT * FROM terms WHERE id=?", (tid,))], c.settings)[0]
    c.audit("create", module, "termin", tid, f"Dodano termin: {term['display_title']} – {term['object_name']} ({svc.fmt_date(term['due_date'])})",
            None, db.one("SELECT * FROM terms WHERE id=?", (tid,)))
    flash(request, "Dodano termin.")
    return go(safe_back(form.get("back"), f"/terminy/{tid}"))


@app.get("/terminy/{tid}", response_class=HTMLResponse)
def term_detail(request: Request, tid: int):
    c = ctx(request)
    t = _term_or_404(c, tid)
    term = svc.enrich_terms([t], c.settings)[0]
    history = []
    if term["module"] in config.OBJECT_MODULES:
        history = db.query("SELECT * FROM terms WHERE module=? AND object_id=? AND category=? AND id<>? ORDER BY due_date DESC",
                           (t["module"], t["object_id"], t["category"], tid))
    else:
        history = db.query("SELECT * FROM terms WHERE module='company' AND category=? AND COALESCE(counterparty,'')=COALESCE(?,'') AND id<>? ORDER BY due_date DESC LIMIT 30",
                           (t["category"], t["counterparty"], tid))
    history = svc.enrich_terms([h for h in history if c.acc.can_term(h)], c.settings)
    return render(request, "term_detail.html", c, term=term, history=history, level=c.acc.term_level(t),
                  entry=db.one("SELECT id FROM service_history WHERE term_id=?", (tid,)),
                  attachments=attachments_for(t["module"], term_id=tid),
                  creator=db.one("SELECT username, full_name FROM users WHERE id=?", (t["created_by"],)) if t["created_by"] else None,
                  doer=db.one("SELECT username, full_name FROM users WHERE id=?", (t["done_by"],)) if t["done_by"] else None)


@app.get("/terminy/{tid}/edycja", response_class=HTMLResponse)
def term_edit(request: Request, tid: int):
    c = ctx(request)
    t = _term_or_404(c, tid, "edit")
    if t["interval_value"]:
        t["recurring"] = True
    return render(request, "term_form.html", c, **_term_form_ctx(c, t["module"], t, []))


@app.post("/terminy/{tid}/edycja")
async def term_update(request: Request, tid: int):
    c = ctx(request)
    before = _term_or_404(c, tid, "edit")
    form = await form_data(request)
    module = before["module"]
    t, errors = _parse_term_form(module, form, c, before)
    if errors:
        t["id"] = tid
        return render(request, "term_form.html", c, **_term_form_ctx(c, module, t, errors))
    linked = db.one("SELECT id FROM leaves WHERE term_id=?", (tid,)) or \
        db.one("SELECT id FROM employee_licenses WHERE term_id=?", (tid,))
    if linked:  # przypomnienie z urlopu lub uprawnienia zostaje przy tym samym pracowniku
        t["object_id"] = before["object_id"]
    t["updated_at"] = db.now_str()
    with db.tx() as conn:
        conn.execute(f"UPDATE terms SET {', '.join(k + '=?' for k in t)} WHERE id=?", list(t.values()) + [tid])
        conn.execute("UPDATE service_history SET object_id=? WHERE term_id=?", (t["object_id"], tid))
        conn.execute("UPDATE attachments SET object_id=? WHERE term_id=?", (t["object_id"], tid))
        conn.execute("UPDATE employee_licenses SET valid_until=? WHERE term_id=?", (t["due_date"], tid))
    await save_attachments(c, form, module, t["object_id"], tid)
    after = db.one("SELECT * FROM terms WHERE id=?", (tid,))
    e = svc.enrich_terms([after], c.settings)[0]
    c.audit("update", module, "termin", tid, f"Zmieniono termin: {e['display_title']} – {e['object_name']}", before, after)
    flash(request, "Zapisano zmiany terminu.")
    return go(f"/terminy/{tid}")


@app.post("/terminy/{tid}/usun")
async def term_delete(request: Request, tid: int):
    c = ctx(request)
    t = _term_or_404(c, tid, "delete")
    form = await form_data(request)
    e = svc.enrich_terms([t], c.settings)[0]
    entry = db.one("SELECT id FROM service_history WHERE term_id=?", (tid,))
    files = [] if entry else db.query("SELECT stored_name FROM attachments WHERE term_id=?", (tid,))
    with db.tx() as conn:
        if entry:  # wpis w historii serwisowej zostaje razem z dokumentami
            conn.execute("UPDATE attachments SET history_id=?, term_id=NULL WHERE term_id=?", (entry["id"], tid))
        conn.execute("DELETE FROM attachments WHERE term_id=?", (tid,))
        conn.execute("DELETE FROM terms WHERE id=?", (tid,))
    for f in files:
        remove_file(f["stored_name"])
    c.audit("delete", t["module"], "termin", tid, f"Usunięto termin: {e['display_title']} – {e['object_name']}", t, None)
    flash(request, "Usunięto termin." + (" Wpis w historii serwisowej pozostał w karcie." if entry else ""))
    back = safe_back(form.get("back"), f"/m/{t['module']}/{t['object_id']}" if t["object_id"] else f"/m/{t['module']}")
    return go(back)


@app.get("/terminy/{tid}/wykonane", response_class=HTMLResponse)
def term_done_get(request: Request, tid: int):
    c = ctx(request)
    t = _term_or_404(c, tid, "edit")
    if t["status"] == "done":
        return go(f"/terminy/{tid}")
    term = svc.enrich_terms([t], c.settings)[0]
    today = date.today()
    base = svc.parse_date(t["due_date"]) if t["module"] == "company" else today
    nxt = svc.add_interval(base, t["interval_value"], t["interval_unit"]) if term["recurring"] else None
    kind, wanted = hist.suggest(t["category"], hist.kinds(t["module"]))
    entry = {"kind": kind, "contractor": t["counterparty"], "on": wanted,
             "cost": t["amount"] if c.acc.costs(t["module"], access.EDIT) else None}
    return render(request, "term_done.html", c, term=term, next_date=nxt.isoformat() if nxt else "",
                  base_mode="due" if t["module"] == "company" else "done", errors=[], entry=entry, cvalues={}, form={})


@app.post("/terminy/{tid}/wykonane")
async def term_done_post(request: Request, tid: int):
    c = ctx(request)
    t = _term_or_404(c, tid, "edit")
    form = await form_data(request)
    done_date = (form.get("done_date") or "").strip()
    note = (form.get("done_note") or "").strip() or None
    term = svc.enrich_terms([t], c.settings)[0]
    errors = []
    if not svc.parse_date(done_date):
        errors.append("Podaj datę wykonania.")
    next_date = (form.get("next_date") or "").strip()
    plan_next = bool(form.get("plan_next"))
    if plan_next and not svc.parse_date(next_date):
        errors.append("Podaj datę kolejnego terminu.")
    entry, cvals = None, {}
    if t["status"] == "done":  # podwójne kliknięcie „Zapisz”
        return go(f"/terminy/{tid}")
    if t["module"] in config.HISTORY_MODULES and form.get("to_history"):
        entry, entry_errors = kadry.parse_history(form, t["module"], done_on=done_date)
        if not c.acc.costs(t["module"], access.EDIT):
            entry["cost"] = None
        cvals, cf_errors = parse_custom(hist.section(t["module"]), form)
        entry_errors += cf_errors
        errors += [e for e in entry_errors if e not in errors]
        note = note or entry["description"]
    if errors:
        shown = dict(entry or {}, on=bool(entry))
        for k in ("meter", "cost"):  # pokazujemy to, co wpisano, nawet gdy to nie liczba
            shown[k] = form.get("h_" + k) or ""
        return render(request, "term_done.html", c, term=term, next_date=next_date, base_mode="done", errors=errors,
                      entry=shown, cvalues=cvals, form=form)
    with db.tx() as conn:
        # Warunek status='open' w jednej transakcji: drugie równoczesne kliknięcie niczego już nie zapisze.
        if not conn.execute("UPDATE terms SET status='done', done_date=?, done_note=?, done_by=?, updated_at=? "
                            "WHERE id=? AND status='open'", (done_date, note, c.user["id"], db.now_str(), tid)).rowcount:
            return go(f"/terminy/{tid}")
        new_id = None
        if plan_next:
            copy = {k: t[k] for k in ("module", "object_id", "category", "title", "interval_value", "interval_unit",
                                      "remind_days", "responsible_employee_id", "counterparty", "amount",
                                      "document_number", "notes")}
            copy["category_id"] = t.get("category_id")
            copy.update(due_date=next_date, status="open", previous_id=tid, created_by=c.user["id"],
                        created_at=db.now_str(), updated_at=db.now_str())
            cols = list(copy)
            new_id = conn.execute(f"INSERT INTO terms({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                  list(copy.values())).lastrowid
            # Odnowione uprawnienie pracownika dostaje nową datę ważności i nowe przypomnienie.
            conn.execute("UPDATE employee_licenses SET valid_until=?, term_id=?, updated_at=? WHERE term_id=?",
                         (next_date, new_id, db.now_str(), tid))
        entry_id = None
        if entry:
            entry.update(module=t["module"], object_id=t["object_id"], term_id=tid, created_by=c.user["id"],
                         created_at=db.now_str(), updated_at=db.now_str())
            entry_id = conn.execute(f"INSERT INTO service_history({','.join(entry)}) VALUES({','.join('?' * len(entry))})",
                                    list(entry.values())).lastrowid
            svc.save_custom_values(conn, hist.section(t["module"]), entry_id, cvals)
    await save_attachments(c, form, t["module"], t["object_id"], tid)
    desc = f"Wykonano: {term['display_title']} – {term['object_name']} ({svc.fmt_date(done_date)})"
    if new_id:
        desc += f"; zaplanowano kolejny na {svc.fmt_date(next_date)}"
    c.audit("done", t["module"], "termin", tid, desc, t, db.one("SELECT * FROM terms WHERE id=?", (tid,)))
    if entry_id:
        saved = hist.with_custom(db.one("SELECT * FROM service_history WHERE id=?", (entry_id,)))
        c.audit("create", t["module"], "wpis historii", entry_id,
                f"Dodano do historii serwisowej: {hist.kind_label(t['module'], saved['kind'])} – {term['object_name']}", None, saved)
        kadry.warn_meter(request, t["module"], saved)
    flash(request, "Oznaczono jako wykonane." + (" Dodano wpis do historii serwisowej." if entry_id else "") + (f" Kolejny termin: {svc.fmt_date(next_date)}." if new_id else ""))
    return go(f"/terminy/{new_id or tid}")


@app.post("/terminy/{tid}/przywroc")
async def term_reopen(request: Request, tid: int):
    c = ctx(request)
    t = _term_or_404(c, tid, "edit")
    await form_data(request)
    entry = db.one("SELECT * FROM service_history WHERE term_id=?", (tid,))
    if entry:
        entry = hist.with_custom(entry)
    with db.tx() as conn:
        if entry:  # dokumenty dodane do wpisu wracają do terminu, wpis znika z historii
            conn.execute("UPDATE attachments SET term_id=?, history_id=NULL WHERE history_id=?", (tid, entry["id"]))
            conn.execute("DELETE FROM custom_values WHERE module=? AND object_id=?", (hist.section(entry["module"]), entry["id"]))
            conn.execute("DELETE FROM service_history WHERE id=?", (entry["id"],))
        conn.execute("UPDATE terms SET status='open', done_date=NULL, done_note=NULL, done_by=NULL, updated_at=? "
                     "WHERE id=?", (db.now_str(), tid))
    if entry:
        c.audit("delete", t["module"], "wpis historii", entry["id"],
                f"Usunięto wpis z historii serwisowej (cofnięto wykonanie): {hist.kind_label(entry['module'], entry['kind'])}",
                entry, None)
    e = svc.enrich_terms([t], c.settings)[0]
    c.audit("reopen", t["module"], "termin", tid, f"Cofnięto wykonanie: {e['display_title']} – {e['object_name']}", t,
            db.one("SELECT * FROM terms WHERE id=?", (tid,)))
    flash(request, "Termin ponownie jest otwarty. Jeśli program zaplanował już kolejny termin, sprawdź go lub usuń.", "warn")
    return go(f"/terminy/{tid}")


# ======================================================================
#  ZAŁĄCZNIKI
# ======================================================================

@app.post("/zalaczniki")
async def attachment_upload(request: Request):
    c = ctx(request)
    form = await form_data(request)
    module = form.get("module")
    module_or_404(module)
    term_id = int_or_none(form.get("term_id"))
    object_id = int_or_none(form.get("object_id"))
    if term_id:
        t = _term_or_404(c, term_id, "edit")
        module, object_id = t["module"], t["object_id"]
    else:
        c.require(module, "edit")
        if not config.MODULES[module]["has_objects"] or not svc.get_object(module, object_id):
            raise HTTPException(404)
    n = await save_attachments(c, form, module, object_id, term_id)
    if n:
        flash(request, f"Dodano plików: {n}.")
    return go(safe_back(form.get("back"), "/"))


def _attachment_access(c, a, action="view"):
    """Plik terminu – jak termin, wpisu historii – jak wpis, zgłoszenia – jak zgłoszenie, karty – jak karta."""
    need = access.VIEW if action == "view" else access.EDIT
    if c.acc.attachment_level(a) < need:
        raise HTTPException(403)
    if action == "delete" and not a.get("defect_id") and not c.can(a["module"], "delete"):
        raise HTTPException(403)


@app.get("/zalaczniki/{aid}")
def attachment_get(request: Request, aid: int, pobierz: int = 0):
    c = ctx(request)
    a = db.one("SELECT * FROM attachments WHERE id=?", (aid,))
    if not a:
        raise HTTPException(404)
    _attachment_access(c, a)
    p = config.UPLOAD_DIR / Path(a["stored_name"]).name
    if not p.exists():
        raise HTTPException(404, "Plik nie istnieje na serwerze.")
    # Typ i sposób otwarcia ustala serwer (rozszerzenie + zawartość), nigdy typ zapisany przy wysyłce.
    mime, inline = files.serve_info(p, a["original_name"])
    inline = inline and not pobierz
    return FileResponse(p, media_type=mime, headers=files.file_headers(mime, inline, a["original_name"], quote))


@app.post("/zalaczniki/{aid}/usun")
async def attachment_delete(request: Request, aid: int):
    c = ctx(request)
    form = await form_data(request)
    a = db.one("SELECT * FROM attachments WHERE id=?", (aid,))
    if not a:
        raise HTTPException(404)
    _attachment_access(c, a, "delete")
    db.execute("DELETE FROM attachments WHERE id=?", (aid,))
    remove_file(a["stored_name"])
    c.audit("delete", a["module"], "załącznik", aid, f"Usunięto załącznik {a['original_name']}", a, None)
    flash(request, "Usunięto plik.")
    return go(safe_back(form.get("back"), "/"))


# ======================================================================
#  POWIADOMIENIA (RĘCZNE SMS / E-MAIL)
# ======================================================================

@app.get("/api/terminy/{tid}/powiadomienie")
def notify_data(request: Request, tid: int):
    c = ctx(request)
    t = _term_or_404(c, tid, "notify")
    term = svc.enrich_terms([t], c.settings)[0]
    contacts = []
    # Pełna lista kontaktów tylko dla osób, które i tak widzą kartotekę pracowników;
    # pozostali dostają wyłącznie osobę odpowiedzialną za ten termin.
    full_list = c.is_owner or c.can("employees", "view")
    for e in svc.employees_brief():
        if not full_list and e["id"] != t["responsible_employee_id"]:
            continue
        if e["phone"] or e["email"]:
            contacts.append({"key": f"e{e['id']}", "name": f"{e['first_name']} {e['last_name']}",
                             "info": e["position"] or "pracownik", "phone": svc.normalize_phone(e["phone"]),
                             "email": e["email"] or "", "default": e["id"] == t["responsible_employee_id"]})
    for u in db.query("SELECT id, username, full_name, phone, email, employee_id FROM users WHERE active=1"):
        if full_list and (u["phone"] or u["email"]) and not u["employee_id"]:
            contacts.append({"key": f"u{u['id']}", "name": u["full_name"] or u["username"], "info": "użytkownik programu",
                             "phone": svc.normalize_phone(u["phone"]), "email": u["email"] or "", "default": False})
    s = c.settings
    first = next((x for x in contacts if x["default"]), contacts[0] if contacts else None)
    first_name = (first["name"].split(" ")[0] if first else "")
    return {
        "term": {"id": tid, "title": term["display_title"], "object": term["object_name"],
                 "due": svc.fmt_date(term["due_date"]), "left": term["left_label"]},
        "contacts": contacts,
        "sms": svc.render_template(s.get("template_sms"), term, s, c.user, "{osoba}"),
        "email_subject": svc.render_template(s.get("template_email_subject"), term, s, c.user, "{osoba}"),
        "email_body": svc.render_template(s.get("template_email_body"), term, s, c.user, "{osoba}"),
        "default_first_name": first_name,
    }


@app.post("/api/powiadomienie")
async def notify_log(request: Request):
    c = ctx(request)
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(400)
    if not security.csrf_valid(request.session, data.get("csrf")):
        raise HTTPException(400)
    t = _term_or_404(c, int_or_none(data.get("term_id")) or 0, "notify")
    channel = "SMS" if data.get("channel") == "sms" else "e-mail"
    copied = data.get("mode") == "copy"
    term = svc.enrich_terms([t], c.settings)[0]
    recipient = str(data.get("recipient") or "")[:120]
    address = str(data.get("address") or "")[:120]
    c.audit("notify", t["module"], "termin", t["id"],
            (f"Skopiowano treść powiadomienia {channel}" + (f" do: {recipient} ({address})" if recipient else "") if copied
             else f"Powiadomienie {channel} do: {recipient} ({address})")
            + f" – {term['display_title']}, {term['object_name']}",
            None, {"sposób": "skopiowanie treści" if copied else "otwarcie aplikacji", "kanał": channel, "odbiorca": recipient, "adres": address, "treść": str(data.get("text") or "")[:1000]})
    return {"ok": True}


# ======================================================================
#  EKSPORT
# ======================================================================

def require_export(c):
    """Eksport, wydruki i pobieranie kalendarza wymagają osobnej zgody (od 1.2.0)."""
    if not c.acc.can_export():
        raise HTTPException(403, "Brak zgody na eksport i wydruki. Poproś właściciela o jej nadanie.")


def _export_response(fmt, filename, title, headers, rows):
    if fmt == "xlsx":
        body = svc.to_xlsx(title, headers, rows)
        mt = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        body = svc.to_csv(headers, rows)
        mt = "text/csv; charset=utf-8"
    stamp = date.today().isoformat()
    return Response(body, media_type=mt,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{filename}-{stamp}.{fmt}')}"})


@app.get("/eksport/terminy.{fmt}")
def export_terms(request: Request, fmt: str, widok: str = "all", modul: str = "", q: str = "", moje: int = 0):
    c = ctx(request)
    if fmt not in ("csv", "xlsx"):
        raise HTTPException(404)
    require_export(c)
    module = modul if modul in config.MODULES else None
    if module:
        c.require(module, "view")
    terms = _filtered_terms(c, module, widok, q.strip(), bool(moje))
    headers = ["Moduł", "Dotyczy", "Sprawa", "Termin", "Status", "Pozostało", "Odpowiedzialny",
               "Cykl", "Kontrahent", "Kwota", "Nr dokumentu", "Wykonano", "Uwagi"]
    rows = [[config.MODULES[t["module"]]["label"], t["object_name"], t["display_title"], svc.fmt_date(t["due_date"]),
             t["status_label"], t["left_label"], t["responsible_name"],
             f"co {t['interval_value']} {config.INTERVAL_UNITS.get(t['interval_unit'], '')}" if t["recurring"] else "",
             t.get("counterparty"), t.get("amount"), t.get("document_number"),
             svc.fmt_date(t["done_date"]) if t["done_date"] else "", t.get("notes")] for t in terms]
    c.audit("export", module, "terminy", None, f"Eksport terminów ({fmt}, {len(rows)} wierszy)")
    return _export_response(fmt, "terminy", "Terminy", headers, rows)


@app.get("/eksport/m/{module}.{fmt}")
def export_module(request: Request, module: str, fmt: str):
    meta = module_or_404(module)
    c = ctx(request)
    c.require(module, "view")
    require_export(c)
    if fmt not in ("csv", "xlsx") or not meta["has_objects"]:
        raise HTTPException(404)
    emps = {e["id"]: f"{e['first_name']} {e['last_name']}" for e in svc.employees_brief()}
    cfs = svc.custom_fields(module)
    fields = visible_fields(c, module)
    headers = [f["label"] for f in fields] + [cf["name"] for cf in cfs]
    rows = []
    for o in svc.all_objects(module):
        cv = svc.custom_values(module, o["id"])
        row = []
        for f in fields:
            v = o.get(f["name"])
            if f["type"] == "employee":
                v = emps.get(v, "")
            elif f["type"] == "date":
                v = svc.fmt_date(v) if v else ""
            elif f["type"] == "select":
                v = f["options"].get(v or f.get("default"), "")
            row.append(v)
        row += [cv.get(cf["id"], "") for cf in cfs]
        rows.append(row)
    c.audit("export", module, meta["label"].lower(), None, f"Eksport: {meta['label']} ({fmt}, {len(rows)} wierszy)")
    return _export_response(fmt, meta["label"].lower(), meta["label"], headers, rows)


# ======================================================================
#  PANEL WŁAŚCICIELA
# ======================================================================

@app.get("/panel", response_class=HTMLResponse)
def panel(request: Request):
    c = ctx(request)
    c.require_owner()
    stats = {
        "users": db.one("SELECT COUNT(*) n FROM users")["n"],
        "employees": db.one("SELECT COUNT(*) n FROM employees")["n"],
        "vehicles": db.one("SELECT COUNT(*) n FROM vehicles")["n"],
        "machines": db.one("SELECT COUNT(*) n FROM machines")["n"],
        "terms": db.one("SELECT COUNT(*) n FROM terms WHERE status='open'")["n"],
        "log": db.one("SELECT COUNT(*) n FROM audit_log")["n"],
    }
    backups = svc.list_backups()
    return render(request, "panel/index.html", c, stats=stats, last_backup=backups[0] if backups else None,
                  insecure=insecure_connection(request), portable=config.PORTABLE, data_dir=str(config.DATA_DIR))


# ---------- Użytkownicy ----------

@app.get("/panel/uzytkownicy", response_class=HTMLResponse)
def users_list(request: Request):
    c = ctx(request)
    c.require_owner()
    users = db.query("""SELECT u.*, e.first_name || ' ' || e.last_name AS employee_name
                        FROM users u LEFT JOIN employees e ON e.id=u.employee_id
                        ORDER BY u.role DESC, u.username""")
    for u in users:
        u["perms"] = security.load_permissions(u)
    return render(request, "panel/users.html", c, users=users)


def _user_form_ctx(c, u, errors, perms=None, levels=None, template_uid=None):
    """Formularz konta. template_uid – „skopiuj uprawnienia z…” (wypełnia formularz, zapis dopiero po kliknięciu)."""
    src = template_uid or u.get("id")
    src_user = db.one("SELECT * FROM users WHERE id=?", (src,)) if src else None
    if perms is None:
        perms = (security.load_permissions(src_user) if src_user else
                 {m: {a: False for a in config.ACTIONS} for m in config.MODULES})
    if levels is None:
        levels = access.load_levels(src) if src_user else ({}, {})
    cats = {m: svc.categories(m) for m in config.MODULES}
    others = db.query("SELECT id, username, full_name FROM users WHERE role='user' AND id<>? ORDER BY username", (u.get("id") or 0,))
    return dict(u=u, errors=errors, employees=svc.employees_brief(), uperms=perms, ucats=levels[0], usens=levels[1],
                cats_by_module=cats, SENSITIVE=access.SENSITIVE, copy_users=others, template_uid=template_uid,
                needs_reauth=time.time() - float(c.request.session.get("reauth_at") or 0) >= REAUTH_SECONDS,
                responsible_cats=_responsible_without_access(u, levels[0]) if u.get("id") else [])


def _responsible_without_access(u, cat_levels):
    """Rodzaje, za które pracownik tego konta odpowiada, a konto nie ma do nich dostępu (ostrzeżenie w panelu)."""
    if not u.get("employee_id") or u.get("role") == "owner":
        return []
    return [r for r in db.query("SELECT * FROM categories WHERE responsible_employee_id=?", (u["employee_id"],))
            if not cat_levels.get(r["id"])]


def _parse_user_form(form, uid=None):
    u = {k: (form.get(k) or "").strip() for k in ("username", "full_name", "email", "phone")}
    u["role"] = "owner" if form.get("role") == "owner" else "user"
    u["employee_id"] = int_or_none(form.get("employee_id"))
    u["active"] = 1 if form.get("active") else 0
    u["notify_channel"] = form.get("notify_channel") if form.get("notify_channel") in config.USER_CHANNELS else "none"
    errors = []
    if len(u["username"]) < 3 or " " in u["username"]:
        errors.append("Login musi mieć co najmniej 3 znaki i nie może zawierać spacji.")
    elif db.one("SELECT id FROM users WHERE username=? COLLATE NOCASE AND id<>?", (u["username"], uid or 0)):
        errors.append("Taki login już istnieje.")
    if u["email"] and "@" not in u["email"]:
        errors.append("Podaj poprawny adres e-mail.")
    if u["employee_id"] and db.one("SELECT id FROM users WHERE employee_id=? AND id<>?", (u["employee_id"], uid or 0)):
        errors.append("Ten pracownik ma już przypisane inne konto.")
    perms = {m: {a: bool(form.get(f"p_{m}_{a}")) for a in config.ACTIONS} for m in config.MODULES}
    for m in perms:
        if any(perms[m].values()):
            perms[m]["view"] = True
    # Poziomy per rodzaj terminu (0 brak, 1 podgląd, 2 edycja) i dane wrażliwe. Brak pola = brak dostępu.
    def lvl(name, allowed=(0, 1, 2)):
        v = int_or_none(form.get(name))
        return v if v in allowed else 0
    # Bez podglądu modułu jego rodzaje i dane wrażliwe są wyłączane – zapis (i dziennik) pokazuje faktyczny dostęp.
    cats = {r["id"]: (lvl(f"c_{r['id']}") if perms.get(r["module"], {}).get("view") else 0) for r in svc.categories()}
    sens = {k: (lvl(f"s_{k}", (0, 1, 2) if meta[2] else (0, 2))
                if not meta[0] or perms.get(meta[0], {}).get("view") or k in ("report_vehicles", "report_machines") else 0)
            for k, meta in access.SENSITIVE.items()}
    return u, perms, (cats, sens), errors


def _levels_summary(perms, levels):
    """Opis uprawnień do dziennika: moduły, poziomy rodzajów i danych wrażliwych."""
    cats, sens = levels
    names = {r["id"]: (r["module"], r["name"]) for r in svc.categories()}
    word = {1: "podgląd", 2: "edycja"}
    parts = [_perm_summary(perms)]
    by_mod = {}
    for cid, v in sorted(cats.items()):
        if v and cid in names:
            m, n = names[cid]
            by_mod.setdefault(m, []).append(f"{n} – {word[v]}")
    for m, items in by_mod.items():
        parts.append(f"Rodzaje ({config.MODULES[m]['label']}): " + ", ".join(items))
    s_on = [f"{access.SENSITIVE[k][1]} – {word.get(v, v)}" for k, v in sens.items() if v]
    if s_on:
        parts.append("Dane wrażliwe: " + ", ".join(s_on))
    return "; ".join(parts)


def _save_access(uid, perms, levels):
    security.save_permissions(uid, perms)
    with db.tx() as conn:
        access.save_levels(conn, uid, *levels)


@app.get("/panel/uzytkownicy/nowy", response_class=HTMLResponse)
def user_new(request: Request, wzor: int = 0):
    c = ctx(request)
    c.require_owner()
    return render(request, "panel/user_form.html", c, **_user_form_ctx(c, {"active": 1, "role": "user"}, [], template_uid=wzor or None))


@app.post("/panel/uzytkownicy/nowy")
async def user_create(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    u, perms, levels, errors = _parse_user_form(form)
    if not errors and (u["role"] == "owner" or any(any(a.values()) for a in perms.values())
                       or any(levels[0].values()) or any(levels[1].values())):
        err = reauth_error(request, c, form)
        if err:
            errors.append(err)
    pw = form.get("password") or ""
    if pw:
        problems = security.password_problems(pw, u["username"])
        if problems:
            errors.append("Hasło nie spełnia wymagań: " + ", ".join(problems) + ".")
    else:
        pw = security.generate_temp_password()
    if errors:
        return render(request, "panel/user_form.html", c, **_user_form_ctx(c, u, errors, perms, levels))
    uid = db.execute(
        """INSERT INTO users(username,password_hash,full_name,email,phone,role,employee_id,active,notify_channel,
                             must_change_password,created_at) VALUES(?,?,?,?,?,?,?,?,?,1,?)""",
        (u["username"], security.hash_password(pw), u["full_name"], u["email"], u["phone"], u["role"],
         u["employee_id"], u["active"], u["notify_channel"], db.now_str()),
    )
    if u["role"] == "user":
        _save_access(uid, perms, levels)
    created = db.one("SELECT * FROM users WHERE id=?", (uid,))
    after = dict(created)
    after["uprawnienia"] = _levels_summary(perms, levels) if u["role"] == "user" else "właściciel – pełny dostęp"
    security.alert("permissions", f"{c.user['username']} utworzył(a) konto {u['username']} "
                   f"({'właściciel' if u['role'] == 'owner' else 'użytkownik'}).", uid)
    c.audit("create", None, "konto", uid, f"Dodano konto {u['username']} ({'właściciel' if u['role'] == 'owner' else 'użytkownik'})", None, after)
    return render(request, "panel/temp_password.html", c, target=created, password=pw, created=True)


def _perm_summary(perms):
    parts = []
    for m, acts in perms.items():
        on = [config.ACTIONS[a].lower() for a, v in acts.items() if v]
        if on:
            parts.append(f"{config.MODULES[m]['label']}: {', '.join(on)}")
    return "; ".join(parts) or "brak"


@app.get("/panel/uzytkownicy/{uid}", response_class=HTMLResponse)
def user_edit(request: Request, uid: int, wzor: int = 0):
    c = ctx(request)
    c.require_owner()
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(404)
    return render(request, "panel/user_form.html", c, **_user_form_ctx(c, u, [], template_uid=wzor or None),
                  protected=_primary_protected(c, u), session_count=sessions.count_user_sessions(uid),
                  user_sessions=sessions.list_user_sessions(uid, request.scope.get("nz_session_hash")))


def _primary_protected(c, target):
    """Konto głównego właściciela edytowane przez innego właściciela – hasło, 2FA, login i e-mail są chronione."""
    return bool(target["is_primary"]) and target["id"] != c.user["id"]


def _owner_guard(c, target, new_role=None, new_active=None, deleting=False):
    """Zasady bezpieczeństwa dla kont właścicieli."""
    errors = []
    is_self = target["id"] == c.user["id"]
    demote = target["role"] == "owner" and new_role == "user"
    deactivate = target["active"] and new_active == 0
    if target["is_primary"] and (demote or deactivate or deleting):
        errors.append("Głównego właściciela nie można usunąć, wyłączyć ani zmienić mu roli.")
    if is_self and (demote or deactivate or deleting):
        errors.append("Nie możesz usunąć, wyłączyć ani odebrać sobie roli właściciela.")
    if target["role"] == "owner" and (demote or deactivate or deleting):
        others = db.one("SELECT COUNT(*) n FROM users WHERE role='owner' AND active=1 AND id<>?", (target["id"],))["n"]
        if others < 1:
            errors.append("W programie musi pozostać co najmniej jeden aktywny właściciel.")
    return errors


@app.post("/panel/uzytkownicy/{uid}")
async def user_update(request: Request, uid: int):
    c = ctx(request)
    c.require_owner()
    before = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not before:
        raise HTTPException(404)
    form = await form_data(request)
    u, perms, levels, errors = _parse_user_form(form, uid)
    old_levels = access.load_levels(uid)
    old_perms = security.load_permissions(before) if before["role"] == "user" else None
    access_changed = (before["role"] != u["role"] or before["active"] != u["active"]
                      or (u["role"] == "user" and (old_perms != perms or old_levels[0] != {k: v for k, v in levels[0].items() if v}
                                                   or old_levels[1] != {k: v for k, v in levels[1].items() if v})))
    if access_changed and not errors:
        err = reauth_error(request, c, form)
        if err:
            errors.append(err)
    if _primary_protected(c, before):
        # Login i e-mail głównego właściciela zmienia tylko on sam (w profilu albo tutaj na własnym koncie).
        u["username"], u["email"] = before["username"], before["email"]
        errors = [e for e in errors if "login" not in e.lower()]
    errors += _owner_guard(c, before, u["role"], u["active"])
    if errors:
        u["id"] = uid
        u["is_primary"] = before["is_primary"]
        return render(request, "panel/user_form.html", c, **_user_form_ctx(c, u, errors, perms, levels),
                      protected=_primary_protected(c, before), session_count=sessions.count_user_sessions(uid))
    before_perms = (_levels_summary(old_perms, old_levels) if before["role"] == "user" else "właściciel – pełny dostęp")
    bump = 1 if (before["active"] and not u["active"]) or before["role"] != u["role"] else 0
    db.execute("""UPDATE users SET username=?, full_name=?, email=?, phone=?, role=?, employee_id=?, active=?,
                  notify_channel=?, session_version=session_version+? WHERE id=?""",
               (u["username"], u["full_name"], u["email"], u["phone"], u["role"], u["employee_id"], u["active"],
                u["notify_channel"], bump, uid))
    if bump:
        sessions.delete_user_sessions(uid)
    if before["role"] == "owner" and (u["role"] != "owner" or not u["active"]) and before["recovery_hash"]:
        # Wyłączenie konta lub odebranie roli właściciela unieważnia jego kod odzyskiwania.
        db.execute("UPDATE users SET recovery_hash=NULL, recovery_created_at=NULL WHERE id=?", (uid,))
    if u["role"] == "user":
        _save_access(uid, perms, levels)
    else:
        db.execute("DELETE FROM user_permissions WHERE user_id=?", (uid,))
        with db.tx() as conn:
            access.save_levels(conn, uid, {}, {})
    after = db.one("SELECT * FROM users WHERE id=?", (uid,))
    b, a = dict(before), dict(after)
    b["uprawnienia"] = before_perms
    a["uprawnienia"] = _levels_summary(perms, levels) if u["role"] == "user" else "właściciel – pełny dostęp"
    if access_changed:
        security.alert("permissions", f"{c.user['username']} zmienił(a) uprawnienia konta {u['username']}.", uid)
    c.audit("update", None, "konto", uid, f"Zmieniono konto {u['username']}", b, a)
    flash(request, "Zapisano konto i uprawnienia.")
    return go("/panel/uzytkownicy")


@app.post("/panel/uzytkownicy/{uid}/sesje/{sid}/wyloguj")
async def user_session_logout(request: Request, uid: int, sid: str):
    """Z5: wylogowanie jednego urządzenia konta."""
    c = ctx(request)
    c.require_owner()
    await form_data(request)
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(404)
    if _primary_protected(c, u):
        raise HTTPException(403)
    n = sessions.delete_session(uid, sid)
    c.audit("logout", None, "konto", uid, f"Wylogowano jedno urządzenie konta {u['username']}" if n else "Brak takiej sesji")
    flash(request, "Wylogowano urządzenie." if n else "Ta sesja już wygasła.")
    return go(f"/panel/uzytkownicy/{uid}#sesje")


@app.post("/profil/sesje/{sid}/wyloguj")
async def own_session_logout(request: Request, sid: str):
    c = ctx(request)
    await form_data(request)
    n = sessions.delete_session(c.user["id"], sid)
    c.audit("logout", None, "konto", c.user["id"], "Wylogowano jedno ze swoich urządzeń")
    flash(request, "Wylogowano urządzenie." if n else "Ta sesja już wygasła.")
    return go("/profil#sesje")


@app.get("/panel/bezpieczenstwo", response_class=HTMLResponse)
def security_alerts_page(request: Request):
    c = ctx(request)
    c.require_owner()
    rows = db.query("SELECT a.*, u.username FROM security_alerts a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 300")
    return render(request, "panel/alerts.html", c, rows=rows, kinds=security.ALERT_KINDS)


@app.post("/panel/bezpieczenstwo/przeczytane")
async def security_alerts_seen(request: Request):
    c = ctx(request)
    c.require_owner()
    await form_data(request)
    db.execute("UPDATE security_alerts SET seen=1 WHERE seen=0")
    flash(request, "Oznaczono alerty jako przeczytane.")
    return go("/panel/bezpieczenstwo")


@app.post("/panel/uzytkownicy/{uid}/haslo")
async def user_reset_password(request: Request, uid: int):
    c = ctx(request)
    c.require_owner()
    await form_data(request)
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(404)
    if u["id"] == c.user["id"]:
        flash(request, "Własne hasło zmienisz w profilu.", "warn")
        return go(f"/panel/uzytkownicy/{uid}")
    if _primary_protected(c, u):
        flash(request, "Hasło głównego właściciela może zmienić tylko on sam (albo kodem odzyskiwania).", "error")
        return go(f"/panel/uzytkownicy/{uid}")
    pw = security.generate_temp_password()
    db.execute("""UPDATE users SET password_hash=?, must_change_password=1, failed_attempts=0, locked_until=NULL,
                  session_version=session_version+1 WHERE id=?""", (security.hash_password(pw), uid))
    sessions.delete_user_sessions(uid)
    c.audit("password_reset", None, "konto", uid, f"Nadano hasło tymczasowe dla {u['username']}")
    return render(request, "panel/temp_password.html", c, target=u, password=pw, created=False)


@app.post("/panel/uzytkownicy/{uid}/wyloguj")
async def user_logout_all(request: Request, uid: int):
    c = ctx(request)
    c.require_owner()
    await form_data(request)
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(404)
    if _primary_protected(c, u):
        flash(request, "Głównego właściciela może wylogować tylko on sam.", "error")
        return go(f"/panel/uzytkownicy/{uid}")
    n = sessions.count_user_sessions(uid)
    sessions.delete_user_sessions(uid, except_token_hash=request.scope.get("nz_session_hash"))
    if uid != c.user["id"]:
        db.execute("UPDATE users SET session_version=session_version+1 WHERE id=?", (uid,))
    c.audit("logout", None, "konto", uid, f"Właściciel wylogował konto {u['username']} na wszystkich urządzeniach")
    flash(request, f"Wylogowano konto {u['username']} (aktywnych sesji: {n}).")
    return go(f"/panel/uzytkownicy/{uid}")


@app.post("/panel/uzytkownicy/{uid}/usun")
async def user_delete(request: Request, uid: int):
    c = ctx(request)
    c.require_owner()
    await form_data(request)
    u = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(404)
    errors = _owner_guard(c, u, deleting=True)
    if errors:
        for e in errors:
            flash(request, e, "error")
        return go(f"/panel/uzytkownicy/{uid}")
    db.execute("DELETE FROM users WHERE id=?", (uid,))
    sessions.delete_user_sessions(uid)
    c.audit("delete", None, "konto", uid, f"Usunięto konto {u['username']}", u, None)
    flash(request, f"Usunięto konto {u['username']}.")
    return go("/panel/uzytkownicy")


# ---------- Rodzaje spraw ----------

@app.get("/panel/rodzaje", response_class=HTMLResponse)
def categories_page(request: Request):
    c = ctx(request)
    c.require_owner()
    cats = svc.categories()
    usage = {(r["module"], r["category"]): r["n"] for r in db.query("SELECT module, category, COUNT(*) n FROM terms GROUP BY module, category")}
    open_resp = {(r["category_id"]): r["n"] for r in db.query(
        "SELECT t.category_id, COUNT(*) n FROM terms t JOIN categories k ON k.id=t.category_id WHERE t.status='open' "
        "AND k.responsible_employee_id IS NOT NULL AND COALESCE(t.responsible_employee_id,0)<>k.responsible_employee_id "
        "GROUP BY t.category_id")}
    accounts = {u["employee_id"]: u for u in db.query("SELECT * FROM users WHERE employee_id IS NOT NULL AND active=1")}
    for cat in cats:
        cat["used"] = usage.get((cat["module"], cat["name"]), 0)
        cat["to_reassign"] = open_resp.get(cat["id"], 0)
        acc_user = accounts.get(cat.get("responsible_employee_id"))
        cat["resp_no_access"] = None
        if acc_user and acc_user["role"] == "user":
            if access.Access(acc_user).cat_level(cat["id"]) < access.VIEW:
                cat["resp_no_access"] = acc_user
    entries = {(r["module"], r["kind"]): r["n"] for r in db.query("SELECT module, kind, COUNT(*) n FROM service_history GROUP BY module, kind")}
    for k in db.query("SELECT * FROM history_kinds ORDER BY module, sort, name"):
        cats.append({**k, "module": hist.section(k["module"]), "used": entries.get((k["module"], k["key"]), 0),
                     "locked": k["key"] in config.HISTORY_KINDS_LOCKED})
    handlers = {m: int_or_none(c.settings.get(f"defect_handler_{m}")) for m in config.HISTORY_MODULES}
    return render(request, "panel/categories.html", c, cats=cats, employees=svc.employees_brief(), handlers=handlers)


def _history_kind_save(request, c, form, module):
    """Dodanie albo usunięcie rodzaju wpisu w historii pojazdów / maszyn."""
    label = config.HISTORY_SECTIONS[hist.section(module)]["label"]
    if form.get("action") == "add":
        name = " ".join((form.get("name") or "").split())[:80]
        low = name.casefold()
        # Nazwa wbudowana (np. przywracana „Naprawa”) wraca pod dawnym kluczem, więc obejmuje też stare wpisy.
        key = next((k for k, l in config.HISTORY_KINDS.items() if low in (k, l.casefold())), name)
        name = config.HISTORY_KINDS.get(key, name)
        if not name:
            flash(request, "Podaj nazwę rodzaju wpisu.", "error")
        elif any(low in (k.casefold(), n.casefold()) or k == key for k, n in hist.kinds(module).items()):
            flash(request, "Taki rodzaj już istnieje w tym module.", "error")
        else:
            order = list(config.HISTORY_KINDS)
            # Własne rodzaje przed „Inne”, które zostaje na końcu listy.
            kid = db.execute("INSERT INTO history_kinds(module,key,name,sort) VALUES(?,?,?,?)",
                             (module, key, name, order.index(key) if key in order else order.index("inne") - 1))
            c.audit("create", module, "rodzaj wpisu", kid, f"Dodano rodzaj wpisu ({label}): {name}")
            flash(request, f"Dodano: {name}.")
    elif form.get("action") == "delete":
        before = db.one("SELECT * FROM history_kinds WHERE id=? AND module=?", (int_or_none(form.get("id")), module))
        if before and before["key"] in config.HISTORY_KINDS_LOCKED:
            flash(request, f"Rodzaju „{before['name']}” nie można usunąć – program z niego korzysta.", "error")
        elif before:
            db.execute("DELETE FROM history_kinds WHERE id=?", (before["id"],))
            c.audit("delete", module, "rodzaj wpisu", before["id"], f"Usunięto rodzaj wpisu ({label}): {before['name']}", before, None)
            flash(request, f"Usunięto: {before['name']}. Istniejące wpisy pozostały bez zmian.")
    return go("/panel/rodzaje")


@app.post("/panel/rodzaje")
async def categories_save(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    action = form.get("action")
    if form.get("module") in config.HISTORY_SECTIONS:
        return _history_kind_save(request, c, form, config.HISTORY_SECTIONS[form.get("module")]["module"])
    if action == "add":
        module = form.get("module")
        module_or_404(module)
        name = (form.get("name") or "").strip()
        iv = int_or_none(form.get("interval_value"))
        iu = form.get("interval_unit") if iv else None
        if not name:
            flash(request, "Podaj nazwę rodzaju sprawy.", "error")
        elif db.one("SELECT id FROM categories WHERE module=? AND name=? COLLATE NOCASE", (module, name)):
            flash(request, "Taki rodzaj już istnieje w tym module.", "error")
        else:
            cid = db.execute("INSERT INTO categories(module,name,interval_value,interval_unit,sort) VALUES(?,?,?,?,50)",
                             (module, name, iv, iu))
            c.audit("create", module, "rodzaj sprawy", cid, f"Dodano rodzaj sprawy: {name}")
            flash(request, f"Dodano: {name}.")
    elif action == "update":
        cid = int_or_none(form.get("id"))
        before = db.one("SELECT * FROM categories WHERE id=?", (cid,))
        if before:
            iv = int_or_none(form.get("interval_value"))
            iu = form.get("interval_unit") if iv else None
            name = " ".join((form.get("name") or before["name"]).split())[:120] or before["name"]
            resp = int_or_none(form.get("responsible_employee_id")) if "responsible_employee_id" in form else before["responsible_employee_id"]
            if resp and not svc.get_object("employees", resp):
                resp = None
            if name != before["name"] and db.one("SELECT id FROM categories WHERE module=? AND name=? COLLATE NOCASE AND id<>?",
                                                 (before["module"], name, cid)):
                flash(request, "Taki rodzaj już istnieje w tym module.", "error")
                return go("/panel/rodzaje")
            with db.tx() as conn:
                conn.execute("UPDATE categories SET name=?, interval_value=?, interval_unit=?, responsible_employee_id=? WHERE id=?",
                             (name, iv, iu, resp, cid))
                if name != before["name"]:
                    # Dostęp jest przypisany do numeru rodzaju, więc zmiana nazwy niczego nie otwiera ani nie zabiera.
                    conn.execute("UPDATE terms SET category=? WHERE category_id=?", (name, cid))
            c.audit("update", before["module"], "rodzaj sprawy", cid, f"Zmieniono rodzaj sprawy: {before['name']}", before,
                    db.one("SELECT * FROM categories WHERE id=?", (cid,)))
            flash(request, "Zapisano." + (" Otwarte terminy z inną osobą odpowiedzialną możesz przepisać przyciskiem „Przepisz”."
                                          if resp and resp != before["responsible_employee_id"] else ""))
    elif action == "reassign":
        # Przepisanie osoby odpowiedzialnej w otwartych terminach – dopiero po zatwierdzeniu przez właściciela.
        cid = int_or_none(form.get("id"))
        cat = db.one("SELECT * FROM categories WHERE id=?", (cid,))
        if cat and cat["responsible_employee_id"] and form.get("confirm") == "1":
            n = db.execute_rowcount("UPDATE terms SET responsible_employee_id=?, updated_at=? WHERE category_id=? AND status='open' "
                                    "AND COALESCE(responsible_employee_id,0)<>?",
                                    (cat["responsible_employee_id"], db.now_str(), cid, cat["responsible_employee_id"]))
            c.audit("update", cat["module"], "rodzaj sprawy", cid,
                    f"Przepisano osobę odpowiedzialną w otwartych terminach rodzaju {cat['name']} ({n})")
            flash(request, f"Przepisano otwarte terminy: {n}.")
    elif action == "grant":
        # Nadanie podglądu rodzaju kontu osoby odpowiedzialnej (propozycja z ostrzeżenia).
        cid, uid = int_or_none(form.get("id")), int_or_none(form.get("user_id"))
        cat = db.one("SELECT * FROM categories WHERE id=?", (cid,))
        target = db.one("SELECT * FROM users WHERE id=? AND role='user'", (uid,))
        if cat and target:
            err = reauth_error(request, c, form)
            if err:
                flash(request, err, "error")
                return go("/panel/rodzaje")
            p = security.load_permissions(target)
            if not p[cat["module"]]["view"]:
                p[cat["module"]]["view"] = True
                security.save_permissions(uid, p)
            db.execute("INSERT INTO category_permissions(user_id,category_id,level) VALUES(?,?,1) "
                       "ON CONFLICT(user_id,category_id) DO UPDATE SET level=MAX(level,1)", (uid, cid))
            c.audit("update", None, "konto", uid, f"Nadano podgląd rodzaju {cat['name']} kontu {target['username']}",
                    {"rodzaj": cat["name"], "poziom": "brak"}, {"rodzaj": cat["name"], "poziom": "podgląd"})
            security.alert("permissions", f"{c.user['username']} nadał(a) kontu {target['username']} podgląd rodzaju {cat['name']}.", uid)
            flash(request, f"Konto {target['username']} widzi teraz rodzaj „{cat['name']}”.")
    elif action == "defect_handler":
        module = form.get("module")
        if module in config.HISTORY_MODULES:
            eid = int_or_none(form.get("employee_id"))
            before = c.settings.get(f"defect_handler_{module}") or ""
            db.set_setting(f"defect_handler_{module}", str(eid) if eid and svc.get_object("employees", eid) else "")
            c.audit("settings", module, "ustawienia", None, "Zmieniono osobę od zgłoszeń usterek",
                    {"osoba od usterek": before}, {"osoba od usterek": str(eid or "")})
            flash(request, "Zapisano osobę od zgłoszeń usterek.")
    elif action == "delete":
        cid = int_or_none(form.get("id"))
        before = db.one("SELECT * FROM categories WHERE id=?", (cid,))
        if before:
            db.execute("DELETE FROM categories WHERE id=?", (cid,))
            c.audit("delete", before["module"], "rodzaj sprawy", cid, f"Usunięto rodzaj sprawy: {before['name']}", before, None)
            flash(request, f"Usunięto: {before['name']}. Istniejące terminy pozostały bez zmian.")
    return go("/panel/rodzaje")


# ---------- Własne pola ----------

def _field_module(module):
    """Moduł do dziennika zdarzeń: pola historii należą do pojazdów albo maszyn."""
    return config.HISTORY_SECTIONS.get(module, {}).get("module", module)


@app.get("/panel/pola", response_class=HTMLResponse)
def fields_page(request: Request):
    c = ctx(request)
    c.require_owner()
    fields = db.query("SELECT * FROM custom_fields ORDER BY module, sort, name")
    return render(request, "panel/fields.html", c, fields=fields)


@app.post("/panel/pola")
async def fields_save(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    action = form.get("action")
    if action == "add":
        module = form.get("module")
        if module not in config.OBJECT_MODULES and module not in config.HISTORY_SECTIONS:
            raise HTTPException(400)
        name = (form.get("name") or "").strip()
        ftype = form.get("field_type") if form.get("field_type") in ("text", "number", "date") else "text"
        if not name:
            flash(request, "Podaj nazwę pola.", "error")
        elif db.one("SELECT id FROM custom_fields WHERE module=? AND name=? COLLATE NOCASE", (module, name)):
            flash(request, "Pole o tej nazwie już istnieje w tym module.", "error")
        else:
            fid = db.execute("INSERT INTO custom_fields(module,name,field_type,required) VALUES(?,?,?,?)",
                             (module, name, ftype, 1 if form.get("required") else 0))
            c.audit("create", _field_module(module), "własne pole", fid, f"Dodano własne pole: {name}")
            flash(request, f"Dodano pole „{name}”.")
    elif action == "toggle":
        fid = int_or_none(form.get("id"))
        f = db.one("SELECT * FROM custom_fields WHERE id=?", (fid,))
        if f:
            db.execute("UPDATE custom_fields SET required=? WHERE id=?", (0 if f["required"] else 1, fid))
            c.audit("update", _field_module(f["module"]), "własne pole", fid, f"Zmieniono wymagalność pola: {f['name']}")
    elif action == "delete":
        fid = int_or_none(form.get("id"))
        f = db.one("SELECT * FROM custom_fields WHERE id=?", (fid,))
        if f:
            with db.tx() as conn:
                conn.execute("DELETE FROM custom_values WHERE field_id=?", (fid,))
                conn.execute("DELETE FROM custom_fields WHERE id=?", (fid,))
            c.audit("delete", _field_module(f["module"]), "własne pole", fid, f"Usunięto własne pole: {f['name']} (wraz z wartościami)", f, None)
            flash(request, f"Usunięto pole „{f['name']}”.")
    return go("/panel/pola")


# ---------- Ustawienia i szablony ----------

@app.get("/panel/ustawienia", response_class=HTMLResponse)
def settings_page(request: Request):
    c = ctx(request)
    c.require_owner()
    return render(request, "panel/settings.html", c, errors=[])


@app.post("/panel/ustawienia")
async def settings_save(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    before = dict(c.settings)
    name = (form.get("company_name") or "").strip()
    remind = int_or_none(form.get("remind_days"))
    urgent = int_or_none(form.get("urgent_days"))
    errors = []
    if not name:
        errors.append("Podaj nazwę firmy.")
    if remind is None or not 1 <= remind <= 365:
        errors.append("Okres przypomnień: 1–365 dni.")
    if urgent is None or not 0 <= urgent <= (remind or 0):
        errors.append("Próg „pilne” musi być mniejszy lub równy okresowi przypomnień.")
    tpl = {k: (form.get(k) or "").strip() for k in ("template_sms", "template_email_subject", "template_email_body")}
    for k, v in tpl.items():
        if not v:
            tpl[k] = config.DEFAULT_SETTINGS[k]
    if errors:
        c.settings.update({"company_name": name, "remind_days": form.get("remind_days"), "urgent_days": form.get("urgent_days"), **tpl})
        return render(request, "panel/settings.html", c, errors=errors)
    for k, v in {"company_name": name, "remind_days": str(remind), "urgent_days": str(urgent),
                 "leave_carry_first": "1" if form.get("leave_carry_first") else "0", **tpl}.items():
        db.set_setting(k, v)
    c.audit("settings", None, "ustawienia", None, "Zmieniono ustawienia programu", before, db.get_settings())
    flash(request, "Zapisano ustawienia.")
    return go("/panel/ustawienia")


@app.post("/panel/ustawienia/domyslne-szablony")
async def templates_reset(request: Request):
    c = ctx(request)
    c.require_owner()
    await form_data(request)
    for k in ("template_sms", "template_email_subject", "template_email_body"):
        db.set_setting(k, config.DEFAULT_SETTINGS[k])
    c.audit("settings", None, "ustawienia", None, "Przywrócono domyślne szablony wiadomości")
    flash(request, "Przywrócono domyślne szablony.")
    return go("/panel/ustawienia")


# ---------- Kopie zapasowe ----------

@app.get("/panel/kopie", response_class=HTMLResponse)
def backups_page(request: Request):
    c = ctx(request)
    c.require_owner()
    return render(request, "panel/backups.html", c, backups=svc.list_backups(), backup_dir=str(config.BACKUP_DIR),
                  has_password=kopie.has_password(), key_path=str(sekrety.key_path()), portable=config.PORTABLE,
                  needs_reauth=time.time() - float(request.session.get("reauth_at") or 0) >= REAUTH_SECONDS,
                  restore=request.session.get("restore_preview"))


@app.post("/panel/kopie")
async def backup_create(request: Request):
    c = ctx(request)
    c.require_owner()
    await form_data(request)
    try:
        p = svc.create_backup("reczna")
    except (OSError, kopie.BackupError) as exc:
        flash(request, f"Nie udało się utworzyć kopii: {exc}", "error")
        return go("/panel/kopie")
    c.audit("backup", None, "kopia", None, f"Utworzono kopię zapasową {p.name}")
    flash(request, f"Utworzono i sprawdzono kopię {p.name}." if p.suffix == ".nzk" else
          f"Utworzono kopię {p.name}. Uwaga: kopia nie jest zaszyfrowana – ustaw hasło kopii.")
    return go("/panel/kopie")


@app.post("/panel/kopie/haslo")
async def backup_password(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    err = reauth_error(request, c, form)
    pw, pw2 = form.get("backup_password") or "", form.get("backup_password2") or ""
    if not err and form.get("action") == "clear":
        kopie.clear_password()
        c.audit("backup", None, "kopia", None, "Wyłączono szyfrowanie kopii hasłem")
        security.alert("backup", f"{c.user['username']} wyłączył(a) szyfrowanie kopii zapasowych hasłem.")
        flash(request, "Kopie nie będą szyfrowane. Każda kopia będzie zawierać dane jawnie (bez haseł i tokenów).")
        return go("/panel/kopie")
    if not err:
        problems = security.password_problems(pw)
        if problems:
            err = "Hasło kopii nie spełnia wymagań: " + ", ".join(problems) + "."
        elif pw != pw2:
            err = "Hasła kopii nie są takie same."
    if err:
        flash(request, err, "error")
        return go("/panel/kopie")
    kopie.set_password(pw)
    c.audit("backup", None, "kopia", None, "Ustawiono hasło kopii zapasowych")
    security.alert("backup", f"{c.user['username']} ustawił(a) nowe hasło kopii zapasowych.")
    flash(request, "Ustawiono hasło kopii. Zapisz je w bezpiecznym miejscu – bez niego kopii nie da się przywrócić.")
    return go("/panel/kopie")


@app.post("/panel/kopie/ustawienia")
async def backup_settings(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    before = {k: c.settings.get(k, "") for k in ("backup_dir2", "backup_alert_days")}
    d2 = (form.get("backup_dir2") or "").strip()[:400]
    if d2 and not Path(d2).is_absolute():
        flash(request, "Podaj pełną ścieżkę drugiego folderu (np. D:\\Kopie albo /mnt/usb/kopie).", "error")
        return go("/panel/kopie")
    if d2 and Path(d2).resolve() in (config.BACKUP_DIR.resolve(), config.DATA_DIR.resolve()):
        flash(request, "Drugi folder musi być inny niż folder danych i folder kopii.", "error")
        return go("/panel/kopie")
    days = int_or_none(form.get("backup_alert_days"))
    db.set_setting("backup_dir2", d2)
    db.set_setting("backup_alert_days", str(days if days and 1 <= days <= 60 else 3))
    c.audit("settings", None, "ustawienia", None, "Zmieniono ustawienia kopii zapasowych", before,
            {k: db.get_settings().get(k, "") for k in before})
    flash(request, "Zapisano ustawienia kopii.")
    return go("/panel/kopie")


@app.post("/panel/kopie/zaszyfruj")
async def backup_encrypt_old(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    try:
        p = kopie.encrypt_existing(form.get("name") or "")
    except (OSError, kopie.BackupError) as exc:
        flash(request, f"Nie udało się zaszyfrować kopii: {exc}", "error")
        return go("/panel/kopie")
    c.audit("backup", None, "kopia", None, f"Zaszyfrowano starą kopię {p.name}")
    flash(request, f"Zaszyfrowano kopię jako {p.name}. Jawny plik usunięto.")
    return go("/panel/kopie")


@app.post("/panel/kopie/usun")
async def backup_delete(request: Request):
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    err = reauth_error(request, c, form)
    if err:
        flash(request, err, "error")
        return go("/panel/kopie")
    p = config.BACKUP_DIR / Path(form.get("name") or "").name
    if not p.name.startswith("kopia-") or not p.exists():
        raise HTTPException(404)
    p.unlink()
    c.audit("backup", None, "kopia", None, f"Usunięto kopię {p.name}")
    flash(request, f"Usunięto kopię {p.name}.")
    return go("/panel/kopie")


@app.post("/panel/kopie/potwierdz")
async def backup_confirm(request: Request):
    """Z2: potwierdzenie hasłem przed pobraniem kopii (ważne 5 minut)."""
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    err = reauth_error(request, c, form)
    if err:
        flash(request, err, "error")
    else:
        flash(request, "Potwierdzono. Przez 5 minut możesz pobierać i usuwać kopie.")
    return go("/panel/kopie")


@app.get("/panel/kopie/{name}")
def backup_download(request: Request, name: str):
    c = ctx(request)
    c.require_owner()
    p = config.BACKUP_DIR / Path(name).name
    if not p.exists() or not p.name.startswith("kopia-") or p.suffix not in (".zip", ".nzk"):
        raise HTTPException(404)
    if time.time() - float(request.session.get("reauth_at") or 0) >= REAUTH_SECONDS:
        flash(request, "Pobranie kopii wymaga potwierdzenia hasłem (a przy logowaniu dwuetapowym także kodem z aplikacji).", "error")
        return go("/panel/kopie")
    c.audit("backup_download", None, "kopia", None, f"Pobrano kopię {p.name}")
    security.alert("backup", f"{c.user['username']} pobrał(a) kopię zapasową {p.name}.")
    return FileResponse(p, media_type="application/zip" if p.suffix == ".zip" else "application/octet-stream", filename=p.name)


@app.post("/panel/kopie/przywroc", response_class=HTMLResponse)
async def backup_restore_check(request: Request):
    """Przywracanie, krok 1: hasło właściciela, sprawdzenie kopii i podgląd zawartości."""
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    err = reauth_error(request, c, form)
    if err:
        flash(request, err, "error")
        return go("/panel/kopie")
    upload, name = form.get("file"), Path(form.get("name") or "").name
    src, tmp_upload = None, None
    try:
        if isinstance(upload, UploadFile) and upload.filename:
            tmp_upload = config.TMP_DIR / f".wgrana-{secrets.token_hex(6)}"
            with open(tmp_upload, "wb") as f:
                while chunk := await upload.read(1024 * 1024):
                    f.write(chunk)
            src = tmp_upload
        elif name and name.startswith("kopia-") and (config.BACKUP_DIR / name).exists():
            src = config.BACKUP_DIR / name
        else:
            flash(request, "Wybierz plik kopii.", "error")
            return go("/panel/kopie")
        work, preview = kopie.open_for_restore(src, form.get("backup_password") or "")
    except kopie.BackupError as exc:
        c.audit("backup", None, "kopia", None, f"Odrzucono kopię do przywrócenia: {exc}")
        return render(request, "panel/backups.html", c, status=400, backups=svc.list_backups(), backup_dir=str(config.BACKUP_DIR),
                      has_password=kopie.has_password(), key_path=str(sekrety.key_path()), portable=config.PORTABLE,
                      needs_reauth=False, restore=None, restore_error=str(exc))
    finally:
        if tmp_upload:
            tmp_upload.unlink(missing_ok=True)
    old = request.session.get("restore_work")
    if old:
        shutil.rmtree(config.TMP_DIR / Path(old).name, ignore_errors=True)
    request.session["restore_work"] = work.name
    request.session["restore_preview"] = {k: v for k, v in preview.items() if k != "fingerprint"}
    return go("/panel/kopie#przywracanie")


@app.post("/panel/kopie/przywroc/zatwierdz")
async def backup_restore_apply(request: Request):
    """Przywracanie, krok 2: kopia obecnego stanu, podmiana, przy błędzie powrót; potem wszyscy logują się od nowa."""
    c = ctx(request)
    c.require_owner()
    form = await form_data(request)
    work = request.session.pop("restore_work", None)
    preview = request.session.pop("restore_preview", None)
    if form.get("action") == "cancel" or not work:
        if work:
            shutil.rmtree(config.TMP_DIR / Path(work).name, ignore_errors=True)
        flash(request, "Anulowano przywracanie.")
        return go("/panel/kopie")
    err = reauth_error(request, c, form)
    if err:
        shutil.rmtree(config.TMP_DIR / Path(work).name, ignore_errors=True)
        flash(request, err + " Wybierz kopię ponownie.", "error")
        return go("/panel/kopie")
    user = dict(c.user)
    try:
        safety = kopie.restore(config.TMP_DIR / Path(work).name)
    except Exception as exc:  # przywracanie wróciło do stanu sprzed – pokazujemy przyczynę
        flash(request, f"Nie udało się przywrócić kopii, program wrócił do poprzedniego stanu: {exc}", "error")
        return go("/panel/kopie")
    created = svc.fmt_datetime(preview.get("created")) if preview.get("created") else "?"
    security.audit(user, "backup", None, "kopia", None,
                   f"Przywrócono kopię zapasową (firma: {preview.get('company', '')}, z dnia {created}). "
                   f"Kopia stanu sprzed przywrócenia: {safety.name}", ip=client_ip(request))
    security.alert("backup", f"{user['username']} przywrócił(a) kopię zapasową. Wszyscy zostali wylogowani.", mail=True)
    try:
        await https_lan.sterownik.restart_here()  # urząd z kopii, certyfikat na adresy tego komputera
    except Exception as exc:
        print("HTTPS po przywróceniu kopii:", exc)
    request.session.clear()  # ta sesja też – żeby jej nie zapisać ponownie po przywróceniu
    return go("/logowanie")


# ---------- Dziennik zdarzeń ----------

AUDIT_ACTIONS = {
    "https": "HTTPS", "create": "Dodanie", "update": "Zmiana", "delete": "Usunięcie", "done": "Wykonanie", "reopen": "Cofnięcie wykonania",
    "notify": "Powiadomienie", "upload": "Dodanie pliku", "login": "Logowanie", "logout": "Wylogowanie",
    "login_failed": "Nieudane logowanie", "password": "Zmiana hasła", "password_reset": "Hasło tymczasowe",
    "recovery": "Odzyskanie konta", "recovery_code": "Nowy kod odzyskiwania", "unlock": "Odblokowanie konta",
    "export": "Eksport", "backup": "Kopia zapasowa", "backup_download": "Pobranie kopii", "settings": "Ustawienia",
    "setup": "Kreator", "notify_auto": "Powiadomienia automatyczne", "notify_test": "Test powiadomień",
    "import": "Import z Excela", "twofa": "Logowanie dwuetapowe", "update_check": "Aktualizacje", "remote": "Dostęp zdalny",
    "calendar": "Kalendarz",
}


def _audit_query(od="", do="", uzytkownik="", akcja="", modul="", q=""):
    sql, params = "SELECT * FROM audit_log WHERE 1=1", []
    if svc.parse_date(od):
        sql += " AND ts >= ?"
        params.append(od + " 00:00:00")
    if svc.parse_date(do):
        sql += " AND ts <= ?"
        params.append(do + " 23:59:59")
    if uzytkownik:
        sql += " AND username = ?"
        params.append(uzytkownik)
    if akcja:
        sql += " AND action = ?"
        params.append(akcja)
    if modul:
        sql += " AND module = ?"
        params.append(modul)
    if q:
        sql += " AND (description LIKE ? OR before_json LIKE ? OR after_json LIKE ?)"
        params += [f"%{q}%"] * 3
    return sql + " ORDER BY id DESC", params


CHANGE_ACTIONS = ("update", "done", "reopen", "settings")


def _with_changes(rows):
    for r in rows:
        r["changes"] = security.diff(r["before_json"], r["after_json"]) if r["action"] in CHANGE_ACTIONS else []
        r["snapshot"] = json.loads(r["after_json"] or r["before_json"] or "null") if r["action"] in ("create", "delete", "notify") else None
    return rows


CHANGE_LABELS = {
    "title": "Opis", "category": "Rodzaj", "due_date": "Termin", "status": "Stan", "done_date": "Data wykonania",
    "done_note": "Notatka", "remind_days": "Przypomnienie (dni)", "responsible_employee_id": "Osoba odpowiedzialna",
    "interval_value": "Powtarzanie", "interval_unit": "Jednostka powtarzania", "counterparty": "Kontrahent", "amount": "Kwota",
    "document_number": "Nr dokumentu", "notes": "Uwagi", "name": "Nazwa", "number": "Numer", "issued_on": "Data wydania",
    "returned_on": "Data zwrotu", "categories": "Kategorie", "valid_until": "Ważne do", "done_on": "Data wykonania",
    "kind": "Rodzaj", "meter": "Licznik", "description": "Opis", "contractor": "Wykonawca", "cost": "Koszt",
    "invoice": "Nr faktury", "result": "Wynik", "photo": "Zdjęcie", "photo_path": "Zdjęcie", "employee_id": "Pracownik",
}
# Dodatkowe nazwy w dzienniku zdarzeń (konta, ustawienia, pliki, listy w panelu).
AUDIT_LABELS = {
    "id": "Nr rekordu", "term_id": "Nr terminu", "object_id": "Nr karty", "previous_id": "Nr poprzedniego terminu",
    "history_id": "Nr wpisu historii", "module": "Moduł", "done_by": "Wykonał", "created_by": "Dodał",
    "uploaded_by": "Dodał", "created_at": "Dodano", "updated_at": "Zmieniono", "uploaded_at": "Dodano",
    "username": "Login", "full_name": "Imię i nazwisko", "email": "E-mail", "phone": "Telefon", "role": "Rola",
    "is_primary": "Główny właściciel", "active": "Aktywne", "must_change_password": "Wymagana zmiana hasła",
    "recovery_created_at": "Kod odzyskiwania z dnia", "last_login": "Ostatnie logowanie",
    "totp_secret": "Klucz logowania dwuetapowego", "totp_enabled": "Logowanie dwuetapowe",
    "calendar_token": "Adres kalendarza", "calendar_token_hash": "Adres kalendarza", "notify_channel": "Powiadomienia automatyczne",
    "defect_id": "Nr zgłoszenia usterki", "category_id": "Nr rodzaju sprawy",
    "original_name": "Plik", "stored_name": "Nazwa pliku na dysku", "mime": "Typ pliku", "size": "Rozmiar",
    "sort": "Kolejność", "key": "Oznaczenie", "field_type": "Rodzaj pola", "required": "Pole wymagane",
    "employees": "Pracownicy", "vehicles": "Pojazdy", "machines": "Maszyny", "terms": "Terminy",
    "note": "Notatka", "uprawnienia": "Uprawnienia", "company_name": "Nazwa firmy", "urgent_days": "Pilne (dni przed terminem)",
    "leave_carry_first": "Najpierw urlop zaległy", "setup_done": "Wdrożenie zakończone",
    "template_sms": "Szablon SMS", "template_email_subject": "Szablon tematu e-maila", "template_email_body": "Szablon treści e-maila",
    "update_check": "Sprawdzanie aktualizacji", "update_latest": "Najnowsza wersja", "update_url": "Adres nowej wersji",
    "update_checked_at": "Ostatnie sprawdzenie aktualizacji", "program_version": "Wersja programu",
    "notify_enabled": "Wysyłka automatyczna", "notify_hour": "Godzina wysyłki", "notify_last_run": "Ostatnia wysyłka",
    "notify_stage_soon": "Przypomnienie „wkrótce”", "notify_stage_urgent": "Przypomnienie „pilne”",
    "notify_stage_overdue": "Przypomnienie po terminie", "notify_repeat_days": "Powtarzanie po terminie (dni)",
    "notify_digest_empty": "Zestawienie także bez terminów", "smtp_host": "Serwer poczty", "smtp_port": "Port poczty",
    "smtp_security": "Szyfrowanie poczty", "smtp_user": "Login poczty", "smtp_password": "Hasło poczty",
    "smtp_from": "Adres nadawcy", "smtp_from_name": "Nazwa nadawcy", "sms_provider": "Bramka SMS",
    "smsapi_token": "Token SMSAPI", "smsapi_from": "Nadawca SMS", "smsapi_test": "SMSAPI – tryb testowy",
    "android_mode": "Bramka w telefonie – tryb", "android_url": "Bramka w telefonie – adres",
    "android_user": "Bramka w telefonie – login", "android_password": "Bramka w telefonie – hasło",
    "remote_mode": "Dostęp zdalny", "public_url": "Adres publiczny", "https_cert": "Plik certyfikatu",
    "https_key": "Plik klucza", "twofa_enabled": "Logowanie dwuetapowe",
    "https_mode": "HTTPS w sieci lokalnej", "https_port": "Port HTTPS", "https_require": "Wymagaj HTTPS",
    "https_owner_tested": "Właściciel połączył się przez HTTPS", "https_alerts": "Przypomnienia o certyfikacie",
}
YES_NO = {"is_primary", "active", "must_change_password", "totp_enabled", "required", "leave_carry_first", "setup_done",
          "update_check", "notify_enabled", "notify_stage_soon", "notify_stage_urgent", "notify_stage_overdue",
          "notify_digest_empty", "smsapi_test", "twofa_enabled"}
VALUE_LABELS = {
    "role": {"owner": "właściciel", "user": "użytkownik"}, "field_type": {"text": "tekst", "number": "liczba", "date": "data"},
    "smtp_security": {"starttls": "STARTTLS", "ssl": "SSL/TLS", "none": "bez szyfrowania"},
    "android_mode": {"local": "sieć firmowa", "cloud": "chmura"}, "sms_provider": config.SMS_PROVIDERS,
    "remote_mode": config.REMOTE_MODES, "https_mode": https_lan.MODES, "https_require": {"0": "nie", "1": "tak"}, "module": {k: m["label"] for k, m in {**config.MODULES, **config.HISTORY_SECTIONS}.items()},
}


def _employee_names():
    return {e["id"]: f"{e['first_name']} {e['last_name']}" for e in svc.employees_brief()}


def _readable(rows):
    """Dziennik zdarzeń po polsku: nazwy pól i wartości. Zapis w bazie zostaje bez zmian."""
    names = _employee_names()
    users = {u["id"]: u["username"] for u in db.query("SELECT id, username FROM users")}
    base = {**AUDIT_LABELS, **CHANGE_LABELS}
    labels = {m: {**base, **{f["name"]: f["label"] for f in meta["fields"]}} if meta.get("fields") else base
              for m, meta in config.MODULES.items()}

    def value(key, v, module):
        if v in (None, ""):
            return v
        if key in YES_NO:
            return "tak" if str(v) == "1" else "nie"
        if key in VALUE_LABELS:
            return VALUE_LABELS[key].get(v, v)
        if key in ("done_by", "created_by", "uploaded_by"):
            return users.get(v, "usunięte konto")
        if key == "size":
            return svc.human_size(v)
        if key == "kind" and module not in config.HISTORY_MODULES:
            return v
        return _change_value(key, v, names, module)

    for r in rows:
        m = r["module"]
        lab = labels.get(m, base)
        r["changes"] = [(lab.get(k, k), value(k, b, m), value(k, a, m)) for k, b, a in r["changes"]]
        if isinstance(r["snapshot"], dict):
            r["snapshot"] = [(lab.get(k, k), value(k, v, m)) for k, v in r["snapshot"].items()
                             if v not in (None, "") and k not in ("password_hash", "recovery_hash")]
    return rows


CHANGE_SKIP = {"id", "term_id", "done_by", "created_by", "previous_id", "created_at", "updated_at", "object_id", "module"}


def _change_value(key, value, names, module):
    """Czytelna wartość w historii zmian karty."""
    if value in (None, ""):
        return value
    if key in ("supervisor_id", "responsible_employee_id", "employee_id"):
        return names.get(value, "usunięty pracownik")
    if key == "status":
        return {"open": "otwarty", "done": "wykonany"}.get(value, value)
    if key == "notify_channel":
        return config.USER_CHANNELS.get(value, value)
    if key == "kind":
        return hist.kind_label(module, value)
    if key == "result":
        return config.HISTORY_RESULTS.get(value, value)
    if key == "interval_unit":
        return config.INTERVAL_UNITS.get(value, value)
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return svc.fmt_date(value)
    return value


LEAVE_LABEL_TO_KIND = {v["label"]: k for k, v in config.LEAVE_KINDS.items()}


def _audit_visible(acc, r):
    """Czy konto może zobaczyć wpis historii zmian karty. Usuwa z wpisu pola, do których nie ma dostępu."""
    if acc is None or acc.owner:
        return True
    snap = {}
    for raw in (r.get("after_json"), r.get("before_json")):
        if raw:
            try:
                snap = {**json.loads(raw), **snap}
            except ValueError:
                pass
    rt, rid = r["record_type"], r["record_id"]
    if rt == "termin":
        t = db.one("SELECT * FROM terms WHERE id=?", (rid,)) if rid else None
        if not t:
            cid = snap.get("category_id") or access.category_id(r["module"], snap.get("category"))
            t = {"id": rid or 0, "module": r["module"], "object_id": snap.get("object_id"), "category_id": cid}
            if snap.get("category") == config.LEAVE_TERM_CATEGORY:
                return acc.leave_level(snap.get("object_id"), "wypoczynkowy") >= access.VIEW
        if not acc.can_term(t):
            return False
    elif rt == "załącznik":
        a = db.one("SELECT * FROM attachments WHERE id=?", (rid,)) if rid else None
        if not a and snap.get("module"):
            a = snap
        if not a or acc.attachment_level(a) < access.VIEW:
            return False
    elif rt == "wpis historii":
        h = db.one("SELECT * FROM service_history WHERE id=?", (rid,)) if rid else None
        h = h or {"module": r["module"], "term_id": snap.get("term_id")}
        if acc.history_level(h) < access.VIEW:
            return False
        if not acc.costs(r["module"]):
            r["changes"] = [x for x in r["changes"] if x[0] != "cost"]
            if isinstance(r.get("snapshot"), dict):
                r["snapshot"].pop("cost", None)
    elif rt == "urlop":
        kind = LEAVE_LABEL_TO_KIND.get(snap.get("rodzaj"), "inny")
        if acc.leave_level(snap.get("employee_id"), kind) < access.VIEW:
            return False
    elif rt == "zgłoszenie usterki":
        d = db.one("SELECT * FROM defect_reports WHERE id=?", (rid,)) if rid else None
        if not d or acc.defect_level(d) < access.VIEW:
            return False
    elif rt == "pracownik" and not acc.private_notes():
        r["changes"] = [x for x in r["changes"] if x[0] != "private_notes"]
        if isinstance(r.get("snapshot"), dict):
            r["snapshot"].pop("private_notes", None)
        if r["action"] == "update" and not r["changes"]:
            return False
    return True


def object_changes(module, oid, limit, offset=0, acc=None, with_total=False):
    """Historia zmian karty (pracownik, pojazd, maszyna) z dziennika zdarzeń – tylko wpisy, do których konto ma dostęp."""
    if acc is None or acc.owner:
        rows = _with_changes(db.query("SELECT * FROM audit_log WHERE module=? AND object_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
                                      (module, oid, limit, offset)))
        total = db.one("SELECT COUNT(*) n FROM audit_log WHERE module=? AND object_id=?", (module, oid))["n"]
    else:
        rows = [r for r in _with_changes(db.query("SELECT * FROM audit_log WHERE module=? AND object_id=? ORDER BY id DESC",
                                                  (module, oid))) if _audit_visible(acc, r)]
        total = len(rows)
        rows = rows[offset:offset + limit]
    labels = {**CHANGE_LABELS, **{f["name"]: f["label"] for f in config.MODULES[module]["fields"]}}
    names = _employee_names()
    for r in rows:
        r["changes"] = [(labels.get(k, k), _change_value(k, b, names, module), _change_value(k, a, names, module))
                        for k, b, a in r["changes"] if k not in CHANGE_SKIP]
    return (rows, total) if with_total else rows


@app.get("/panel/dziennik", response_class=HTMLResponse)
def audit_page(request: Request, od: str = "", do: str = "", uzytkownik: str = "", akcja: str = "",
               modul: str = "", q: str = "", strona: int = 1):
    c = ctx(request)
    c.require_owner()
    sql, params = _audit_query(od, do, uzytkownik, akcja, modul, q)
    per = 50
    strona = max(1, strona)
    total = db.one(f"SELECT COUNT(*) n FROM ({sql})", params)["n"]
    rows = _readable(_with_changes(db.query(sql + f" LIMIT {per} OFFSET {(strona - 1) * per}", params)))
    users = [r["username"] for r in db.query("SELECT DISTINCT username FROM audit_log WHERE username IS NOT NULL ORDER BY username")]
    filters = dict(od=od, do=do, uzytkownik=uzytkownik, akcja=akcja, modul=modul, q=q)
    qs = "&".join(f"{k}={quote(str(v))}" for k, v in filters.items() if v)
    return render(request, "panel/audit.html", c, rows=rows, total=total, page=strona, pages=max(1, (total + per - 1) // per),
                  users=users, actions=AUDIT_ACTIONS, f=filters, qs=qs)


@app.get("/panel/dziennik.{fmt}")
def audit_export(request: Request, fmt: str, od: str = "", do: str = "", uzytkownik: str = "", akcja: str = "",
                 modul: str = "", q: str = ""):
    c = ctx(request)
    c.require_owner()
    if fmt not in ("csv", "xlsx"):
        raise HTTPException(404)
    sql, params = _audit_query(od, do, uzytkownik, akcja, modul, q)
    rows = _readable(_with_changes(db.query(sql + " LIMIT 50000", params)))
    headers = ["Data i godzina", "Użytkownik", "Operacja", "Moduł", "Rekord", "Opis", "Zmiany", "Adres IP"]
    out = []
    for r in rows:
        out.append([r["ts"], r["username"], AUDIT_ACTIONS.get(r["action"], r["action"]),
                    config.MODULES.get(r["module"], {}).get("label", ""),
                    f"{r['record_type'] or ''} #{r['record_id']}" if r["record_id"] else (r["record_type"] or ""),
                    r["description"], "; ".join(f"{k}: {'puste' if b in (None, '') else b} → {'puste' if a in (None, '') else a}" for k, b, a in r["changes"]),
                    r["ip"]])
    c.audit("export", None, "dziennik", None, f"Eksport dziennika zdarzeń ({fmt}, {len(out)} wierszy)")
    return _export_response(fmt, "dziennik-zdarzen", "Dziennik", headers, out)


# Dodatkowe strony: pomoc, o programie, powiadomienia, dostęp zdalny, 2FA, import, kalendarz.
from . import extra  # noqa: E402,F401
# Urlopy, wydany sprzęt i uprawnienia pracowników, historia serwisowa, historia zmian.
from . import kadry  # noqa: E402
# Zgłaszanie usterek pojazdów i maszyn (od 1.2.0).
from . import defects  # noqa: E402
# HTTPS w sieci lokalnej: panel i instrukcja dla telefonu (od 1.2.0).
from . import https_panel  # noqa: E402,F401
