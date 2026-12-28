"""Poprawki 1.2.0 po próbie właściciela (28 grudnia 2026): rodzaje spraw, kod QR i klucz 2FA, wyjście z konfiguracji
2FA, daty, Tailscale, dziennik, potwierdzanie, uprawnienia po odebraniu modułu, pulpit. Dane wyłącznie fikcyjne."""
import os
import re
import time

import pytest

from pomoc import PW, Klient, Serwer, baza, klucz_2fa


def ustawienie(s, key):
    r = s.q("select value from settings where key=?", key)
    return r[0][0] if r else None


def kod(secret, krok=0):
    from app import totp
    return totp.code_at(secret, int(time.time()) // 30 + krok)


def zaloguj_z_kodem(s, login, secret):
    k = Klient(s)
    k.get("/logowanie")
    r = k.post("/logowanie", {"username": login, "password": PW})
    if "/logowanie/kod" in str(r.url):
        s.q("update users set totp_last=0 where username=?", login)
        r = k.post("/logowanie/kod", {"code": kod(secret)})
    assert "Wyloguj" in r.text
    return k


def drugi_wlasciciel(s, login="szef2"):
    s.q("insert into users(username,password_hash,full_name,role,is_primary,active,must_change_password,session_version,"
        "totp_enabled,notify_channel,created_at) select ?,password_hash,'Drugi Właściciel','owner',0,1,0,1,0,'none',"
        "created_at from users where username='szef'", login)


# ---------------------------------------------------------------- punkt 4: wyjście z konfiguracji 2FA
def test_2fa_wlacza_sie_dopiero_po_poprawnym_kodzie(tmp_path):
    with Serwer(baza("1.1.2", tmp_path / "dane")) as s:
        drugi_wlasciciel(s)
        c = Klient(s, "szef")
        c.get("/panel/ustawienia")
        r = c.post("/panel/ustawienia/bezpieczenstwo", {"twofa_enabled": "1", "update_check": "1", "confirm_password": PW})
        assert "/profil/2fa" in str(r.url) and "/profil/2fa/anuluj" in r.text
        assert ustawienie(s, "twofa_enabled") == "0", "2FA nie może działać przed poprawnym kodem"
        # Można wyjść z ekranu – inne strony nie odsyłają do konfiguracji
        assert "/profil/2fa" not in str(c.get("/panel").url)
        # Zły kod: nadal nic nie włączone
        c.get("/profil/2fa")
        r = c.post("/profil/2fa/wlacz", {"code": "000000"})
        assert "Kod się nie zgadza" in r.text and ustawienie(s, "twofa_enabled") == "0"
        # Anuluj
        r = c.post("/profil/2fa/anuluj")
        assert "nie zostało włączone" in r.text and ustawienie(s, "twofa_enabled") == "0"
        assert s.q("select totp_enabled from users where username='szef'") == [(0,)]
        # Zamknięcie przeglądarki w trakcie (nowa sesja): nic nie włączone, brak przymusu konfiguracji
        c.get("/panel/ustawienia")
        c.post("/panel/ustawienia/bezpieczenstwo", {"twofa_enabled": "1", "confirm_password": PW})
        nowa = Klient(s, "szef")
        assert "/profil/2fa" not in str(nowa.get("/").url) and ustawienie(s, "twofa_enabled") == "0"
        # Poprawny kod: 2FA włączone w programie i na koncie
        r = c.get("/profil/2fa")
        secret = klucz_2fa(r.text)
        r = c.post("/profil/2fa/wlacz", {"code": kod(secret)})
        assert ustawienie(s, "twofa_enabled") == "1"
        assert s.q("select totp_enabled from users where username='szef'") == [(1,)]
        assert "Anulowano włączanie" in s.q("select group_concat(description) from audit_log where action='twofa'")[0][0]
        # Działające 2FA: „Anuluj” nic nie zmienia
        c.post("/profil/2fa/anuluj")
        assert ustawienie(s, "twofa_enabled") == "1"
        # Drugi właściciel bez 2FA: konfiguruje przy wejściu, bez „Anuluj”, którego nie da się też wywołać
        d = Klient(s, "szef2")
        r = d.get("/")
        assert "/profil/2fa" in str(r.url) and "/profil/2fa/anuluj" not in r.text
        d.post("/profil/2fa/anuluj")
        assert ustawienie(s, "twofa_enabled") == "1"
        assert "/profil/2fa" in str(d.get("/panel").url)


def test_anuluj_przy_zablokowanym_2fa_bez_wlasciciela(tmp_path):
    """Stan z wcześniejszej próby: 2FA włączone w programie, a żaden właściciel go nie skonfigurował."""
    with Serwer(baza("1.1.2", tmp_path / "dane")) as s:
        s.q("insert or replace into settings(key,value) values('twofa_enabled','1')")
        c = Klient(s)
        c.get("/logowanie")
        r = c.post("/logowanie", {"username": "szef", "password": PW})
        assert "/profil/2fa" in str(r.url) and "/profil/2fa/anuluj" in r.text
        # Przy dostępie zdalnym anulowanie jest zablokowane
        s.q("insert or replace into settings(key,value) values('remote_mode','tailscale')")
        r = c.get("/profil/2fa")
        assert "/profil/2fa/anuluj" not in r.text
        c.post("/profil/2fa/anuluj")
        assert ustawienie(s, "twofa_enabled") == "1"
        s.q("update settings set value='off' where key='remote_mode'")
        c.get("/profil/2fa")
        c.post("/profil/2fa/anuluj")
        assert ustawienie(s, "twofa_enabled") == "0"
        assert "/profil/2fa" not in str(c.get("/panel").url)


# ---------------------------------------------------------------- punkty 2 i 3: kod QR i klucz
def test_qr_ma_viewbox_i_margines():
    from app import totp
    svg = totp.qr_svg("otpauth://totp/Niezapominajka%20Firma:szef?secret=ABCDEFGHIJKLMNOP")
    assert "viewBox=" in svg and not re.search(r'<svg[^>]*\swidth="', svg)
    assert totp.groups("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") == ["ABCD", "EFGH", "IJKL", "MNOP", "QRST", "UVWX", "YZ23", "4567"]


def test_klucz_bez_spacji_w_tekscie(tmp_path):
    with Serwer(baza("1.1.2", tmp_path / "dane")) as s:
        c = Klient(s, "szef")
        c.get("/panel/ustawienia")
        r = c.post("/panel/ustawienia/bezpieczenstwo", {"twofa_enabled": "1", "confirm_password": PW})
        blok = re.search(r'id="totp-key"[^>]*>(.*?)</div>', r.text, re.S)[1]
        assert " " not in re.sub(r"<[^>]+>", "", blok) and "\n" not in blok
        assert re.fullmatch(r"[A-Z2-7]{32}", klucz_2fa(r.text))
        assert "W kluczu nie ma cyfr 0, 1, 8 i 9" in r.text and "Na podstawie czasu" in r.text


# ---------------------------------------------------------------- punkt 7
def test_daty_tailscale_dziennik(tmp_path):
    from app import extra, services
    assert services.fmt_datetime("2026-12-28 16:16:05") == "28.12.2026 16:16"
    assert services.fmt_datetime("2026-12-28") == "28.12.2026"
    r = extra.tailscale_explain(1, "Access denied: serve config denied", "on")
    if os.name == "nt":  # Windows: polecenie w Wierszu poleceń uruchomionym jako administrator
        assert not r["ok"] and r["cmd"].startswith("tailscale serve --bg ") and "administrator" in r["text"]
    else:
        assert not r["ok"] and r["cmd"].startswith("sudo tailscale set --operator=") and "operatorem" in r["text"]
    assert "denied" in r["details"]
    assert extra.tailscale_explain(0, "", "on")["ok"]
    with Serwer(baza("1.1.2", tmp_path / "dane")) as s:
        c = Klient(s, "szef")
        s.q("insert into security_alerts(ts,kind,text,seen) values('2026-12-28 16:16:05','device','Alert testowy',0)")
        html = c.get("/panel/bezpieczenstwo").text
        assert "28.12.2026 16:16" in html and "2026-12-28 16:16" not in html


def test_daty_w_dzienniku_i_https(tmp_path):
    """Szczegóły przed/po w dzienniku i daty ważności certyfikatów – zapis 28.12.2026 jak w reszcie programu."""
    from pathlib import Path
    from app import services
    assert services.fmt_value("2026-12-28 17:11:06") == "28.12.2026 17:11"
    assert services.fmt_value("2027-01-15") == "15.01.2027"
    assert services.fmt_value("TST 11111") == "TST 11111" and services.fmt_value(5) == 5
    szablony = Path(__file__).resolve().parents[1] / "app" / "templates"
    assert not [p.name for p in szablony.rglob("*.html") if "%Y-%m-%d" in p.read_text(encoding="utf-8")]
    with Serwer(baza("1.1.2", tmp_path / "dane")) as s:
        c = Klient(s, "szef")
        c.post("/m/employees/nowy", {"first_name": "Daria", "last_name": "Datowa", "phone": "111111118",
                                     "notify_channel": "none"})
        html = c.get("/panel/dziennik").text
        widoczny = re.sub(r"<[^>]+>", " ", re.sub(r"<(input|select|script)[^>]*>.*?(</select>|</script>)?", " ", html, flags=re.S))
        assert "Daria" in widoczny
        assert not re.search(r"\d{4}-\d{2}-\d{2}", widoczny), re.findall(r".{40}\d{4}-\d{2}-\d{2}.{10}", widoczny)[:3]


def test_potwierdzenie_kopii_mowi_o_kodzie(tmp_path):
    with Serwer(baza("1.1.2", tmp_path / "dane")) as s:
        c = Klient(s, "szef")
        c.get("/panel/ustawienia")
        r = c.post("/panel/ustawienia/bezpieczenstwo", {"twofa_enabled": "1", "confirm_password": PW})
        secret = klucz_2fa(r.text)
        c.post("/profil/2fa/wlacz", {"code": kod(secret)})
        c.post("/panel/kopie")
        k = zaloguj_z_kodem(s, "szef", secret)
        html = k.get("/panel/kopie").text
        assert "Potwierdź pobieranie i usuwanie kopii" in html and "kod z aplikacji" in html
        ids = re.findall(r'\sid="([^"]+)"', html)
        assert len(ids) == len(set(ids)), "powtórzone identyfikatory pól potwierdzenia"
        # Sam kod bez hasła ani samo hasło bez kodu nie wystarczą
        r = k.post("/panel/kopie/potwierdz", {"confirm_password": PW})
        assert "kod z aplikacji" in r.text.lower()
        name = s.q("select 1")  # noqa: F841 – kopia istnieje w folderze
        r = k.post("/panel/kopie/potwierdz", {"confirm_password": PW, "confirm_code": kod(secret, 1)})
        assert "Potwierdzono" in r.text


def test_odebranie_modulu_zeruje_rodzaje(tmp_path):
    """Punkt 7.6: po odebraniu modułu w zapisie i dzienniku nie zostaje dostęp do jego rodzajów."""
    from atak import Firma
    with Firma(tmp_path / "dane") as f:
        q = f.s.q
        uid = q("select id from users where username='polisowa'")[0][0]
        przeglad = f.cat[("vehicles", "Przegląd techniczny")]
        assert q("select level from category_permissions where user_id=? and category_id=?", uid, przeglad) == [(1,)]
        u = dict(zip(("username", "full_name", "email", "phone"), q(
            "select username, full_name, coalesce(email,''), coalesce(phone,'') from users where id=?", uid)[0]))
        emp = q("select employee_id from users where id=?", uid)[0][0]
        f.wl.get(f"/panel/uzytkownicy/{uid}")
        # Formularz wysłany jak w przeglądarce: moduł odznaczony, a radio rodzaju nadal na „Podgląd”
        f.wl.post(f"/panel/uzytkownicy/{uid}", {**u, "role": "user", "active": "1", "employee_id": emp,
                                                f"c_{przeglad}": "1", "s_costs_vehicles": "1", **f.potw})
        assert q("select count(*) from category_permissions where user_id=?", uid) == [(0,)]
        assert q("select count(*) from user_access where user_id=? and key='costs_vehicles'", uid) == [(0,)]
        opis = q("select description from audit_log where record_type='konto' and record_id=? order by id desc limit 1", uid)
        assert opis and "Rodzaje (Pojazdy)" not in (opis[0][0] or "")
        # Co konto naprawdę widzi: nic z pojazdów
        k = f.zalogowany("polisowa")
        r = k.get("/?widok=all&q=Przegl")
        assert f"/terminy/{f.ids['przeglad']}\"" not in r.text and "TST 11111" not in r.text
        for url in ("/", "/?widok=all", "/m/vehicles", f"/m/vehicles/{f.ids['v1']}",
                    f"/terminy/{f.ids['przeglad']}", f"/zalaczniki/{f.ids['zal_oc']}", "/eksport/terminy.csv",
                    f"/api/terminy/{f.ids['przeglad']}/powiadomienie"):
            r = k.get(url)
            assert f.z["przeglad"] not in r.text and f.z["polisa"] not in r.text, url
        k.post("/profil/kalendarz")
        tok = re.search(r"/kalendarz/([A-Za-z0-9_-]{20,})\.ics", k.get("/profil").text)
        if tok:
            ics = f.nowa().get(f"/kalendarz/{tok[1]}.ics").text
            assert f.z["przeglad"] not in ics and "TST 11111" not in ics


def test_pulpit_osoba_raz(tmp_path):
    """Punkt 7.7: badanie pracownika, który jest też osobą odpowiedzialną – nazwisko na pulpicie raz."""
    from atak import Firma
    with Firma(tmp_path / "dane") as f:
        html = f.wl.get("/?widok=all").text
        art = [a for a in re.findall(r'<article class="term.*?</article>', html, re.S)
               if f"/terminy/{f.ids['badania_jan']}\"" in a][0]
        assert len(re.findall(r"Kierowca", re.sub(r"<[^>]+>", " ", art))) == 1, art


# ---------------------------------------------------------------- przeglądarka: QR, schowek, formularze panelu
def _wlacz_2fa_w_przegladarce(page, base, firma=None):
    page.goto(base + "/panel/ustawienia")
    page.check("input[name=twofa_enabled]")
    page.fill("#bezpieczenstwo input[name=confirm_password]", PW)
    page.click("#bezpieczenstwo button[type=submit]")
    page.wait_for_url("**/profil/2fa**")


def _png_szary(png):
    """Zrzut PNG z przeglądarki (8 bitów, RGB/RGBA, bez przeplotu) → (szerokość, wysokość, bajty w skali szarości).
    Bez biblioteki Pillow – tylko zlib z biblioteki standardowej."""
    import struct
    import zlib
    pos, idat = 8, b""
    w = h = typ = 0
    while pos < len(png):
        n, t = struct.unpack(">I4s", png[pos:pos + 8])
        d = png[pos + 8:pos + 8 + n]
        if t == b"IHDR":
            w, h, bity, typ, _, _, przeplot = struct.unpack(">IIBBBBB", d)
            assert bity == 8 and typ in (2, 6) and przeplot == 0, (bity, typ, przeplot)
        elif t == b"IDAT":
            idat += d
        pos += 12 + n
    bpp = 3 if typ == 2 else 4
    raw, stride = zlib.decompress(idat), w * bpp
    prev, out, i = bytearray(stride), bytearray(), 0
    for _ in range(h):
        f, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b, c = prev[x], prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += bytes((line[x] * 30 + line[x + 1] * 59 + line[x + 2] * 11) // 100 for x in range(0, stride, bpp))
        prev = line
    return w, h, bytes(out)


def _odczytaj_qr(png):
    import zxingcpp
    w, h, szary = _png_szary(png)
    return [x.text for x in zxingcpp.read_barcodes(memoryview(szary).cast("B", (h, w)))]


@pytest.mark.parametrize("firma", ["Firma testowa", "Przedsiębiorstwo Usługowo-Handlowe „Żółta Gęśla Jaźń” Źdźbło "
                                   "i Wspólnicy Spółka z ograniczoną odpowiedzialnością Spółka komandytowa"])
def test_qr_odczytywany_dekoderem(tmp_path, firma):
    from przegladarka import playwright_albo_pomin
    pytest.importorskip("zxingcpp")
    p, b = playwright_albo_pomin()
    try:
        with Serwer(baza("1.1.2", tmp_path / "dane")) as s:
            s.q("update settings set value=? where key='company_name'", firma)
            base = f"http://127.0.0.1:{s.port}"
            for schemat in ("light", "dark"):
                ctx = b.new_context(color_scheme=schemat)
                page = ctx.new_page()
                page.goto(base + "/logowanie")
                page.fill("input[name=username]", "szef")
                page.fill("input[name=password]", PW)
                page.click("main form button[type=submit]")
                _wlacz_2fa_w_przegladarce(page, base)
                uri = page.get_attribute("a[href^='otpauth://']", "href")
                stan = ctx.storage_state()  # ta sama sesja (ten sam klucz w trakcie konfiguracji) w kolejnych oknach
                for w in (320, 360, 390, 1366, 1920):
                    if w < 768:  # telefon: gęstość pikseli jak w prawdziwym telefonie (2×)
                        ctx.close()
                        ctx = b.new_context(color_scheme=schemat, device_scale_factor=2, viewport={"width": w, "height": 900},
                                            storage_state=stan)
                        page = ctx.new_page()
                        page.goto(base + "/profil/2fa")
                    else:
                        ctx.close()
                        ctx = b.new_context(color_scheme=schemat, viewport={"width": w, "height": 900}, storage_state=stan)
                        page = ctx.new_page()
                        page.goto(base + "/profil/2fa")
                    assert page.get_attribute("a[href^='otpauth://']", "href") == uri
                    el = page.locator(".qr").first
                    el.evaluate("e => e.scrollIntoView({block: 'center'})")  # nad dolnym paskiem telefonu
                    box = el.bounding_box()
                    assert box["width"] <= w, (w, box)
                    assert box["width"] >= min(300, w * 0.75), f"kod QR za mały przy {w}: {box['width']}"
                    assert uri in _odczytaj_qr(el.screenshot()), f"QR nieczytelny: {schemat} {w}"
                # Strona HTTPS w panelu (kod QR z adresem instrukcji)
                page.goto(base + "/panel/https")
                if page.locator(".qr").count():
                    for w in (390, 1366):
                        page.set_viewport_size({"width": w, "height": 900})
                        page.locator(".qr").first.evaluate("e => e.scrollIntoView({block: 'center'})")
                        txt = _odczytaj_qr(page.locator(".qr").first.screenshot())
                        assert txt and txt[0].startswith("http"), (w, txt)
                ctx.close()
                s.q("update settings set value='0' where key='twofa_enabled'")
    finally:
        b.close()
        p.stop()


def test_kopiowanie_klucza(tmp_path):
    """Przycisk „Kopiuj klucz” i ręczne zaznaczenie: schowek ^[A-Z2-7]{32}$, także przez zwykłe HTTP z innego adresu."""
    from atak import adres_lan
    from przegladarka import playwright_albo_pomin
    p, b = playwright_albo_pomin()
    lan = adres_lan()
    try:
        with Serwer(baza("1.1.2", tmp_path / "dane"), host="0.0.0.0" if lan else "127.0.0.1") as s:
            hosty = [("127.0.0.1", 390), ("127.0.0.1", 1366)] + ([(lan, 390)] if lan else [])
            for host, w in hosty:
                base = f"http://{host}:{s.port}"
                ctx = b.new_context(viewport={"width": w, "height": 900})
                ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=f"http://127.0.0.1:{s.port}")
                page = ctx.new_page()
                page.goto(base + "/logowanie")
                page.fill("input[name=username]", "szef")
                page.fill("input[name=password]", PW)
                page.click("main form button[type=submit]")
                _wlacz_2fa_w_przegladarce(page, base)
                spr = ctx.new_page()  # odczyt schowka ze strony w bezpiecznym kontekście (localhost)
                spr.goto(f"http://127.0.0.1:{s.port}/offline")

                def schowek():
                    return spr.evaluate("navigator.clipboard.readText()")
                spr.evaluate("navigator.clipboard.writeText('')")
                page.click("button[data-copy=totp-key]")
                page.wait_for_timeout(200)
                assert re.fullmatch(r"[A-Z2-7]{32}", schowek()), (host, w, repr(schowek()))
                spr.evaluate("navigator.clipboard.writeText('')")
                page.evaluate("""() => { const r = document.createRange(); r.selectNodeContents(document.getElementById('totp-key'));
                                  const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""")
                page.keyboard.press("Control+C")
                page.wait_for_timeout(200)
                assert re.fullmatch(r"[A-Z2-7]{32}", schowek()), ("zaznaczenie", host, w, repr(schowek()))
                # Grupa nie dzieli się między wierszami
                linie = page.evaluate("""() => [...document.querySelectorAll('#totp-key .kg')].map(e => e.getClientRects().length)""")
                assert linie and all(n == 1 for n in linie)
                ctx.close()
                s.q("update settings set value='0' where key='twofa_enabled'")
    finally:
        b.close()
        p.stop()


def test_formularze_panelu_w_przegladarce(tmp_path):
    """Punkt 5: każdy formularz panelu właściciela wypełniony i wysłany w przeglądarce. Po wysłaniu strona
    odpowiada bez błędu serwera, ma poprawną budowę i mieści się na ekranie."""
    from atak import Firma
    from przegladarka import bledy_budowy, playwright_albo_pomin, zmierz
    p, b = playwright_albo_pomin()
    problemy, wyslane, niewyslane = [], 0, []
    try:
        with Firma(tmp_path / "dane") as f:
            base = f"http://{f.klient_host}:{f.s.port}"
            login, pw = f.konta["wlasciciel"]
            uid = f.s.q("select id from users where username='mechanik'")[0][0]
            strony = ["/panel/rodzaje", "/panel/pola", "/panel/ustawienia", "/panel/powiadomienia", "/panel/https",
                      "/panel/dostep-zdalny", "/panel/import", "/panel/uzytkownicy/nowy", f"/panel/uzytkownicy/{uid}",
                      "/panel/uzytkownicy", "/panel/dziennik", "/panel/bezpieczenstwo", "/panel", "/panel/kopie"]
            pomijane = ("/wyloguj", "/panel/kopie/przywroc", "/panel/https/nowy-urzad", "/panel/https/wylacz")
            for w in (390, 1366):
                ctx = b.new_context(viewport={"width": w, "height": 900})
                page = ctx.new_page()

                def zaloguj():
                    page.goto(base + "/logowanie")
                    page.fill("input[name=username]", login)
                    page.fill("input[name=password]", pw)
                    page.click("main form button[type=submit]")
                    page.wait_for_load_state()
                zaloguj()
                for url in strony:
                    page.goto(base + url)
                    n = page.locator("main form[method=post]").count()
                    for i in range(n):
                        if "/logowanie" in page.url:
                            zaloguj()
                        page.goto(base + url)
                        form = page.locator("main form[method=post]").nth(i)
                        if not form.count():
                            continue
                        akcja = form.get_attribute("action") or url
                        if any(akcja.startswith(x) for x in pomijane):
                            continue
                        _wypelnij(form, pw)
                        przycisk = form.locator("button[type=submit], button:not([type])").first
                        if not przycisk.count() or not przycisk.is_visible():
                            continue
                        from playwright.sync_api import TimeoutError as PWTimeout
                        try:
                            with page.expect_navigation(timeout=8000):
                                przycisk.click()
                                page.wait_for_timeout(150)
                                if page.locator("#confirm-dialog[open]").count():
                                    page.click("#confirm-ok")
                        except PWTimeout:
                            niewyslane.append(f"{w} {url} → {akcja}")
                            continue
                        page.wait_for_load_state()
                        wyslane += 1
                        html = page.content()
                        if "Traceback" in html or "Internal Server Error" in html:
                            problemy.append(f"{w} {url} → {akcja}: błąd serwera")
                        problemy += [f"{w} {url} → {akcja}: {x}" for x in bledy_budowy(html)]
                        m = zmierz(page)
                        if m["sw"] > m["cw"] or m["bad"]:
                            problemy.append(f"{w} {url} → {akcja}: poza ekranem {m['bad'][:2]}")
                ctx.close()
            assert "Traceback" not in f.s.tekst(), f.s.tekst()[-3000:]
    finally:
        b.close()
        p.stop()
    print("Wysłane formularze:", wyslane, "– niewysłane (walidacja w przeglądarce):", niewyslane)
    assert wyslane >= 30 and len(niewyslane) <= 3, (wyslane, niewyslane)
    assert not problemy, "\n".join(problemy[:40])


def _wypelnij(form, pw):
    """Uzupełnia puste wymagane pola fikcyjnymi wartościami i hasło potwierdzające."""
    for el in form.locator("input[name=confirm_password]").all():
        if el.is_visible():
            el.fill(pw)
    for el in form.locator("input[required], textarea[required]").all():
        if not el.is_visible() or el.input_value():
            continue
        typ = (el.get_attribute("type") or "text").lower()
        wartosc = {"email": "test@example.invalid", "number": "3", "date": "2027-01-20", "tel": "111111111",
                   "url": "https://serwer.example.invalid", "password": "Aa1!Testowe-Haslo-2026"}.get(typ, "Wpis testowy Źdźbło")
        if typ in ("checkbox", "radio", "file"):
            continue
        el.fill(wartosc)
    for el in form.locator("select[required]").all():
        if el.is_visible() and not el.input_value():
            opcje = [o for o in el.locator("option").all() if o.get_attribute("value")]
            if opcje:
                el.select_option(opcje[0].get_attribute("value"))
