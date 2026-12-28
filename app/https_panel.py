"""Niezapominajka – HTTPS w sieci lokalnej: panel właściciela i instrukcja dla telefonu (od 1.2.0)."""
import time

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, Response

from . import config, db, https_lan, security, services as svc, sessions, totp
from .main import ASSET_V, _public_https_info, _https_target, app, ctx, flash, form_data, go, render, templates


def _fresh_confirm(request, c, form):
    """Włączenie HTTPS, nowy urząd i zmiana wymogu: zawsze świeże potwierdzenie hasłem i kodem 2FA."""
    user = db.one("SELECT * FROM users WHERE id=?", (c.user["id"],))
    if c.settings.get("twofa_enabled") != "1" or not user["totp_enabled"] or not user["totp_secret"]:
        return ("Ta zmiana wymaga logowania dwuetapowego na Twoim koncie. Włącz je w Panel → Ustawienia → "
                "Bezpieczeństwo i skonfiguruj w Profilu.")
    pw = form.get("confirm_password") or ""
    wait = security.throttle_wait(f"u:{user['username'].lower()}")
    if wait:
        return security.wait_message(wait)
    if not pw or not security.verify_password(pw, user["password_hash"]):
        security.throttle_fail(f"u:{user['username'].lower()}")
        return "Nieprawidłowe hasło potwierdzające."
    counter = totp.verify(db.reveal("totp_secret", user["totp_secret"]), form.get("confirm_code") or "", user["totp_last"])
    if counter is None:
        return "Podaj aktualny kod z aplikacji uwierzytelniającej."
    db.execute("UPDATE users SET totp_last=? WHERE id=?", (counter, user["id"]))
    request.session["reauth_at"] = time.time()
    return None


def _page(request, c, errors=None, port_value=None):
    info = https_lan.info(c.settings)
    help_url = svc.lan_help_url()
    return render(request, "panel/https.html", c, info=info, errors=errors or [], help_url=help_url,
                  qr=totp.qr_svg(help_url), https_url=svc.lan_url() if info["active"] else "",
                  local=(request.scope.get("nz_peer") or "") in https_lan.LOOPBACK,
                  port_value=port_value or info["port"], http_port=config.PORT,
                  owner_tested=c.settings.get("https_owner_tested") or "",
                  only_local=config.HOST in ("127.0.0.1", "localhost", "::1"))


def _owner(request):
    c = ctx(request)
    c.require_owner()
    return c


@app.get("/panel/https", response_class=HTMLResponse)
def https_page(request: Request):
    return _page(request, _owner(request))


def _port_from(form, c):
    try:
        p = int((form.get("https_port") or "").strip() or https_lan.port(c.settings))
    except ValueError:
        return None, "Port musi być liczbą od 1024 do 65535."
    if not 1024 <= p <= 65535:
        return None, "Port musi być liczbą od 1024 do 65535."
    if p == config.PORT:
        return None, f"Port HTTPS musi być inny niż port programu ({config.PORT})."
    if p != https_lan.STAN.get("port") and not https_lan.port_free(p):
        return None, https_lan.busy_message(p)
    return p, None


async def _restart(c, request, ok_msg):
    await https_lan.sterownik.restart_here()
    if https_lan.STAN["aktywny"]:
        flash(request, ok_msg)
    else:
        flash(request, "HTTPS nie uruchomił się: " + (https_lan.STAN["problem"] or "nieznany błąd"), "error")


@app.post("/panel/https/wlacz")
async def https_enable(request: Request):
    c = _owner(request)
    form = await form_data(request)
    errors = []
    err = _fresh_confirm(request, c, form)
    if err:
        errors.append(err)
    p, perr = _port_from(form, c)
    if perr:
        errors.append(perr)
    if errors:
        return _page(request, c, errors, port_value=form.get("https_port"))
    before = {"https_mode": https_lan.mode(c.settings), "https_port": c.settings.get("https_port")}
    created = False
    try:
        ca_cert, ca_key = https_lan.load_ca()
    except https_lan.Problem:
        ca_cert, ca_key = https_lan.create_ca(c.settings)
        created = True
    https_lan.issue_server(ca_cert, ca_key, c.settings)
    db.set_setting("https_port", str(p))
    db.set_setting("https_mode", "local")
    c.audit("https", None, "https", None,
            f"Włączono HTTPS w sieci lokalnej (port {p}, {'nowy urząd' if created else 'istniejący urząd'}, "
            f"odcisk {https_lan.fingerprint(ca_cert)[:23]}…)", before, {"https_mode": "local", "https_port": str(p)})
    security.alert("https", f"{c.user['username']} włączył(a) HTTPS w sieci lokalnej (port {p}).", mail=False)
    await _restart(c, request, f"HTTPS działa na porcie {p}. Zainstaluj certyfikat urzędu na telefonach według instrukcji "
                         "poniżej. Zwykłe HTTP z sieci nadal działa, dopóki nie włączysz „Wymagaj HTTPS”.")
    return go("/panel/https")


@app.post("/panel/https/port")
async def https_port(request: Request):
    c = _owner(request)
    form = await form_data(request)
    from .main import reauth_error
    err = reauth_error(request, c, form)
    p, perr = _port_from(form, c)
    if err or perr:
        return _page(request, c, [x for x in (err, perr) if x], port_value=form.get("https_port"))
    before = c.settings.get("https_port")
    db.set_setting("https_port", str(p))
    c.audit("https", None, "https", None, f"Zmieniono port HTTPS na {p}", {"https_port": before}, {"https_port": str(p)})
    if https_lan.mode() != "off":
        await _restart(c, request, f"HTTPS działa teraz na porcie {p}. Telefony muszą otworzyć nowy adres.")
    else:
        flash(request, f"Zapisano port HTTPS {p}.")
    return go("/panel/https")


@app.post("/panel/https/wymagaj")
async def https_require(request: Request):
    c = _owner(request)
    form = await form_data(request)
    on = form.get("action") == "on"
    err = _fresh_confirm(request, c, form)
    if not err and on:
        if https_lan.mode(c.settings) == "off" or not https_lan.STAN["aktywny"]:
            err = "Najpierw HTTPS musi działać."
        elif not c.settings.get("https_owner_tested"):
            err = ("„Wymagaj HTTPS” można włączyć dopiero, gdy właściciel połączy się przez HTTPS z innego urządzenia "
                   "(np. telefonu z zainstalowanym certyfikatem). Dzięki temu nie zamkniesz sobie dostępu.")
    if err:
        return _page(request, c, [err])
    db.set_setting("https_require", "1" if on else "0")
    ended = sessions.end_http_sessions() if on else 0
    c.audit("https", None, "https", None, ("Włączono wymóg HTTPS w sieci (zakończono sesje z HTTP: %d)" % ended) if on
            else "Wyłączono wymóg HTTPS – zwykłe HTTP z sieci znowu działa", {"https_require": "0" if on else "1"},
            {"https_require": "1" if on else "0"})
    security.alert("https", f"{c.user['username']} {'włączył(a)' if on else 'wyłączył(a)'} wymóg HTTPS w sieci.", mail=not on)
    flash(request, "Wymagany HTTPS: zwykłe HTTP z sieci pokazuje już tylko instrukcję i certyfikat. Sesje założone przez "
                   "HTTP zostały zakończone." if on else "Wymóg HTTPS wyłączony. Hasła przez zwykłe HTTP znowu idą bez szyfrowania.",
          "ok" if on else "warn")
    return go("/panel/https")


@app.post("/panel/https/odnow")
async def https_renew(request: Request):
    c = _owner(request)
    form = await form_data(request)
    from .main import reauth_error
    err = reauth_error(request, c, form)
    if err:
        return _page(request, c, [err])
    try:
        ca_cert, ca_key = https_lan.load_ca()
    except https_lan.Problem as exc:
        return _page(request, c, [f"Urzędu nie da się użyć: {exc} Utwórz nowy urząd."])
    https_lan.issue_server(ca_cert, ca_key, c.settings)
    c.audit("https", None, "https", None, "Ręczne odnowienie certyfikatu serwera HTTPS")
    await _restart(c, request, "Wystawiono nowy certyfikat serwera. Telefony nie wymagają zmian.")
    return go("/panel/https")


@app.post("/panel/https/napraw")
async def https_repair(request: Request):
    """Naprawa: nowy certyfikat serwera z istniejącego urzędu i ponowne uruchomienie nasłuchu."""
    c = _owner(request)
    form = await form_data(request)
    from .main import reauth_error
    err = reauth_error(request, c, form)
    if err:
        return _page(request, c, [err])
    m = https_lan.mode(c.settings)
    if m == "local":
        try:
            ca_cert, ca_key = https_lan.load_ca()
            https_lan.issue_server(ca_cert, ca_key, c.settings)
        except https_lan.Problem as exc:
            c.audit("https", None, "https", None, f"Naprawa HTTPS nieudana: {exc}")
            return _page(request, c, [f"Urzędu nie da się użyć: {exc} Utwórz nowy urząd albo wyłącz HTTPS."])
    c.audit("https", None, "https", None, "Naprawa HTTPS z panelu")
    await _restart(c, request, "HTTPS działa ponownie.")
    return go("/panel/https")


@app.post("/panel/https/nowy-urzad")
async def https_new_ca(request: Request):
    c = _owner(request)
    form = await form_data(request)
    err = _fresh_confirm(request, c, form)
    if not err and form.get("zrozumialem") != "1":
        err = "Zaznacz, że rozumiesz skutki utworzenia nowego urzędu."
    if err:
        return _page(request, c, [err])
    old = https_lan.info(c.settings).get("ca") or {}
    ca_cert, ca_key = https_lan.create_ca(c.settings)
    https_lan.issue_server(ca_cert, ca_key, c.settings)
    c.audit("https", None, "https", None, "Utworzono nowy urząd certyfikacji HTTPS",
            {"odcisk": (old.get("fingerprint") or "")[:23]}, {"odcisk": https_lan.fingerprint(ca_cert)[:23]})
    security.alert("https", f"{c.user['username']} utworzył(a) nowy urząd certyfikacji HTTPS. Telefony i komputery muszą "
                            "usunąć stary certyfikat i zainstalować nowy.")
    await _restart(c, request, "Utworzono nowy urząd. Zainstaluj nowy certyfikat na wszystkich urządzeniach, a stary usuń – "
                         "dopiero wtedy przestanie być zaufany.")
    return go("/panel/https")


@app.post("/panel/https/wylacz")
async def https_disable(request: Request):
    c = _owner(request)
    form = await form_data(request)
    err = _fresh_confirm(request, c, form)
    if err:
        return _page(request, c, [err])
    before = {"https_mode": https_lan.mode(c.settings), "https_require": c.settings.get("https_require")}
    db.set_setting("https_mode", "off")
    db.set_setting("https_require", "0")
    c.audit("https", None, "https", None, "Wyłączono HTTPS w sieci lokalnej", before, {"https_mode": "off", "https_require": "0"})
    security.alert("https", f"{c.user['username']} wyłączył(a) HTTPS w sieci lokalnej.")
    await https_lan.sterownik.restart_here()
    flash(request, "HTTPS wyłączony. W sieci program działa przez zwykłe HTTP (hasła bez szyfrowania). Certyfikat urzędu "
                   "zostaje – ponowne włączenie nie wymaga instalacji na telefonach.", "warn")
    return go("/panel/https")


@app.post("/panel/https/wlasny")
async def https_manual(request: Request):
    """Własny certyfikat (zaawansowane): pliki PEM na dysku tego komputera."""
    c = _owner(request)
    form = await form_data(request)
    cert, key = (form.get("https_cert") or "").strip(), (form.get("https_key") or "").strip()
    errors = []
    err = _fresh_confirm(request, c, form)
    if err:
        errors.append(err)
    if not cert or not key:
        errors.append("Podaj oba pliki: certyfikat i klucz.")
    else:
        problem = https_lan.check_manual(cert, key)
        if problem:
            errors.append(problem)
    p, perr = _port_from(form, c)
    if perr:
        errors.append(perr)
    if errors:
        return _page(request, c, errors, port_value=form.get("https_port"))
    before = {k: c.settings.get(k) for k in ("https_mode", "https_cert", "https_key", "https_port")}
    for k, v in (("https_cert", cert), ("https_key", key), ("https_port", str(p)), ("https_mode", "manual")):
        db.set_setting(k, v)
    c.audit("https", None, "https", None, "Własny certyfikat HTTPS", before,
            {"https_mode": "manual", "https_cert": cert, "https_key": key, "https_port": str(p)})
    await _restart(c, request, f"HTTPS z własnym certyfikatem działa na porcie {p}.")
    return go("/panel/https")


# ---------------------------------------------------------------- dla telefonu: instrukcja i certyfikat publiczny
@app.get("/https", response_class=HTMLResponse)
def https_info_page(request: Request):
    if https_lan.mode() == "off":
        raise HTTPException(404)
    body = templates.get_template("https_info.html").render(
        gate=False, target=_https_target(request.scope, "/"), calendar=False, info=_public_https_info(),
        port=config.PORT, APP_NAME=config.APP_NAME, ASSET_V=ASSET_V,
        csrf="", settings={}, user=None)
    return HTMLResponse(body)


@app.get("/https/ca.crt")
def https_ca(request: Request):
    """Wyłącznie publiczny certyfikat urzędu. Klucz prywatny nigdy nie jest wysyłany."""
    pem = https_lan.ca_cert_pem() if https_lan.mode() == "local" else None
    if not pem:
        raise HTTPException(404)
    return Response(pem, media_type="application/x-x509-ca-cert",
                    headers={"Content-Disposition": 'attachment; filename="niezapominajka-urzad.crt"'})
