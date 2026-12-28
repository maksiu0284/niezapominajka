"""Testy ataku (rozdział 7 zadania 1.2.0): osoby bez prawa próbują zdobyć poufne dane.

Każdy poufny element ma losowy znacznik. Najpierw sprawdzamy, że właściciel widzi każdy znacznik,
potem przeglądamy KAŻDY adres programu jako każdy atakujący i szukamy znaczników w treści, nagłówkach
i rozpakowanych plikach. Nowa trasa bez reguły w REGULY przerywa test.
"""
import concurrent.futures as cf
import io
import re
import sqlite3
import zipfile

import pytest

from atak import Firma, haslo, png_ze_znacznikiem, trasy

# Każda trasa programu musi mieć tu regułę: kto może z niej korzystać.
#   pub – bez logowania, log – zalogowany (dalsze sprawdzenie w programie), wl – tylko właściciel,
#   tok – adres z tajnym tokenem.
REGULY = {
    "/": "log", "/static": "pub", "/sw.js": "pub", "/manifest.webmanifest": "pub", "/offline": "pub", "/licencja": "pub",
    "/pomoc": "pub", "/o-programie": "pub", "/logowanie": "pub", "/logowanie/kod": "pub", "/odzyskiwanie": "pub",
    "/kreator": "pub", "/kreator/firma": "pub", "/kreator/wlasciciel": "pub", "/kreator/zakoncz": "pub",
    "/kreator/kod.txt": "pub", "/kod-odzyskiwania.txt": "pub", "/wyloguj": "log", "/kalendarz/{token}.ics": "tok",
    "/https/ca.crt": "pub", "/https": "pub",
}
LOG_PREFIX = ("/m/", "/terminy", "/zalaczniki", "/zdjecie/", "/api/", "/eksport/", "/profil", "/zmien-haslo", "/urlopy",
              "/historia/", "/zgloszenia", "/potwierdz")
WL_PREFIX = ("/panel",)

POUFNE = ("polisa", "polisa_nr", "ac", "zalacznik", "zalacznik_nazwa", "koszt", "notatka", "zwolnienie", "urlop",
          "podatek", "udt", "usterka", "zdjecie", "przeglad")
SEKRETY = ("smtp", "token", "bramka")
WOLNO = {  # znaczniki, które dany atakujący może zobaczyć
    "anonim": set(),
    "kierowca": {"firma", "usterka", "zdjecie"},
    "operator": {"firma"},
    "mechanik": {"firma", "przeglad", "zwolnienie"},  # własne zwolnienie widzi zawsze
    "kadrowa": {"firma"},
    "polisowa": {"firma", "przeglad", "urlop"},
}


def warianty(nazwa, wartosc):
    if nazwa == "koszt":
        zl, gr = wartosc.split(".")
        tys = f"{zl[:-3]}\u00a0{zl[-3:]}"
        return [wartosc, f"{zl},{gr}", f"{tys},{gr}", f"{zl[:-3]} {zl[-3:]},{gr}"]
    return [wartosc]


def tresc(r):
    """Tekst odpowiedzi razem z nagłówkami i zawartością archiwów (XLSX, ZIP)."""
    czesci = [str(r.headers), r.content.decode("utf-8", "replace")]
    if r.content[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                for n in z.namelist():
                    czesci.append(n)
                    czesci.append(z.read(n).decode("utf-8", "replace"))
        except zipfile.BadZipFile:
            pass
    return "\n".join(czesci)


def wycieki(firma, kto, tekst):
    wolno = WOLNO[kto]
    out = []
    for k in POUFNE + SEKRETY + ("firma",):
        if k in wolno:
            continue
        if any(w in tekst for w in warianty(k, firma.z[k])):
            out.append(k)
    return out


@pytest.fixture(scope="module")
def firma(tmp_path_factory):
    with Firma(tmp_path_factory.mktemp("atak") / "dane") as f:
        yield f
        assert "Traceback" not in f.s.tekst(), f.s.tekst()[-3000:]


def wartosci(firma):
    q = firma.s.q
    return {
        "module": ["employees", "vehicles", "machines", "company"],
        "oid": sorted({r[0] for t in ("employees", "vehicles", "machines") for r in q(f"select id from {t}")}),
        "tid": [r[0] for r in q("select id from terms")],
        "aid": [r[0] for r in q("select id from attachments")],
        "hid": [r[0] for r in q("select id from service_history")],
        "lid": [r[0] for r in q("select id from leaves")],
        "uid": [r[0] for r in q("select id from users")],
        "sid": [1], "sub": ["sprzet", "uprawnienia"], "fmt": ["csv", "xlsx", "ics"],
        "name": [p.name for p in (firma.dane / "kopie").glob("kopia-*")][:3] or ["kopia-x.zip"],
        "token": [firma.ids.get("kal_mechanik") or "x" * 32],
        "rid": [r[0] for r in q("select id from defect_reports")] if q(
            "select 1 from sqlite_master where name='defect_reports'") else [1],
    }


def adresy(firma, metoda="GET"):
    vals = wartosci(firma)
    out = []
    for m, sciezka in trasy(firma.dane):
        if m != metoda or sciezka.startswith("/static"):
            continue
        params = re.findall(r"{(\w+)(?::\w+)?}", sciezka)
        lista = [sciezka]
        for p in params:
            assert p in vals, f"Nowy parametr trasy bez wartości testowych: {p} w {sciezka}"
            lista = [x.replace("{" + p + "}", str(v), 1) for x in lista for v in vals[p]]
        out += lista
    return out


def test_kazda_trasa_ma_regule(firma):
    brak = []
    for m, sciezka in trasy(firma.dane):
        if sciezka in REGULY or sciezka.startswith(LOG_PREFIX + WL_PREFIX):
            continue
        brak.append(f"{m} {sciezka}")
    assert not brak, "Trasy bez reguły dostępu: " + ", ".join(brak)


def test_wlasciciel_widzi_znaczniki(firma):
    """Bez tego brak wycieku niczego nie dowodzi."""
    wl = firma.wl
    i = firma.ids
    tekst = "\n".join(tresc(wl.get(u)) for u in (
        f"/terminy/{i['oc']}", f"/terminy/{i['ac']}", f"/terminy/{i['przeglad']}", f"/terminy/{i['udt']}",
        f"/terminy/{i['podatek']}", f"/zalaczniki/{i['zal_oc']}", f"/m/vehicles/{i['v1']}",
        f"/m/employees/{i['emp']['Kierowca']}", "/urlopy?m=2026-12", "/urlopy?m=2027-02", "/zgloszenia",
        *[f"/urlopy/{lid}/edycja" for (lid,) in firma.s.q("select id from leaves")]))
    zgl = firma.s.q("select id from defect_reports") if firma.s.q(
        "select 1 from sqlite_master where name='defect_reports'") else []
    for (rid,) in zgl:
        tekst += tresc(wl.get(f"/zgloszenia/{rid}"))
        for (aid,) in firma.s.q("select id from attachments where defect_id=?", rid):
            tekst += tresc(wl.get(f"/zalaczniki/{aid}"))
    brak = [k for k in POUFNE + ("firma",) if not any(w in tekst for w in warianty(k, firma.z[k]))]
    assert not brak, f"Właściciel nie widzi: {brak}"


@pytest.mark.parametrize("kto", ["anonim", "kierowca", "operator", "mechanik", "kadrowa", "polisowa"])
def test_kazdy_adres_bez_wycieku(firma, kto):
    k = firma.nowa() if kto == "anonim" else firma.zalogowany(kto)
    znalezione, bledy = {}, []
    for url in adresy(firma):
        if url in ("/wyloguj",) or (url.startswith("/kalendarz/") and kto != "mechanik"):
            continue
        r = k.c.get(url, follow_redirects=False)
        if r.status_code >= 500:
            bledy.append(f"{url}: {r.status_code}")
        w = wycieki(firma, kto, tresc(r))
        if w:
            znalezione[url] = w
    # wyszukiwanie po znacznikach (drogi pośrednie). Szukamy początku znacznika, żeby echo frazy
    # w polu wyszukiwania nie wyglądało jak wyciek; wyciekiem jest pełny znacznik w wynikach.
    for kz in POUFNE:
        fraza = firma.z[kz][:-4]
        for url in (f"/?widok=all&q={fraza}", f"/m/vehicles?q={fraza}", f"/m/employees?q={fraza}",
                    f"/eksport/terminy.csv?widok=all&q={fraza}"):
            r = k.c.get(url, follow_redirects=False)
            w = wycieki(firma, kto, tresc(r))
            if w:
                znalezione[url] = w
    assert not bledy, bledy
    assert not znalezione, f"{kto}: wycieki {znalezione}"


def test_licznik_i_rodzaj_nie_zdradzaja_ukrytych(firma):
    k = firma.zalogowany("mechanik")
    for url in ("/m/vehicles", f"/m/vehicles/{firma.ids['v1']}", "/?widok=all", "/terminy/nowy?modul=vehicles"):
        assert "Ubezpieczenie OC" not in k.get(url).text, url


def test_zmiany_bez_prawa(firma):
    """Atakujący próbują zmienić rekordy, do których nie mają prawa. Nic nie może się zapisać."""
    q = firma.s.q
    def stan():
        return (q("select * from terms where id in (?,?,?,?)", firma.ids["oc"], firma.ids["ac"], firma.ids["udt"], firma.ids["podatek"]),
                q("select cost from service_history"), q("select private_notes from employees"),
                q("select username, role, active, employee_id from users order by id"),
                q("select count(*) from attachments"), q("select count(*) from terms"))
    przed = stan()
    i = firma.ids
    proby = [
        (f"/terminy/{i['oc']}/edycja", {"category": "Ubezpieczenie OC", "due_date": "2030-01-01", "object_id": i["v1"], "notes": "x"}),
        (f"/terminy/{i['oc']}/wykonane", {"done_date": "2026-12-28"}),
        (f"/terminy/{i['oc']}/usun", {}),
        ("/terminy/nowy", {"module": "vehicles", "object_id": i["v1"], "category": "Ubezpieczenie OC", "due_date": "2030-01-01"}),
        ("/terminy/nowy", {"module": "vehicles", "object_id": i["v1"], "category": "__new__", "category_new": "Nowy ukryty",
                           "due_date": "2030-01-01"}),
        ("/zalaczniki", {"module": "vehicles", "term_id": i["oc"]}),
        (f"/zalaczniki/{i['zal_oc']}/usun", {}),
        ("/profil/dane", {"full_name": "x", "role": "owner", "employee_id": i["emp"]["Kierowca"], "active": "1"}),
        ("/panel/uzytkownicy/1", {"username": "x", "role": "user"}),
        (f"/m/employees/{i['emp']['Kierowca']}/edycja", {"first_name": "Jan", "last_name": "Kierowca", "private_notes": "x"}),
    ]
    for kto in ("kierowca", "operator", "mechanik", "kadrowa", "polisowa"):
        k = firma.zalogowany(kto)
        k.get("/")
        for url, dane in proby:
            files = {"files": ("a.txt", b"x", "text/plain")} if url == "/zalaczniki" else None
            r = k.post(url, dane, files=files)
            assert r.status_code < 500, (kto, url, r.status_code)
    assert stan() == przed


def test_przed_zalogowaniem_bez_nazwy_firmy_i_wersji(firma):
    from app import config
    k = firma.nowa()
    for url in ("/logowanie", "/pomoc", "/odzyskiwanie", "/o-programie", "/offline", "/manifest.webmanifest", "/kreator"):
        t = tresc(k.get(url))
        assert firma.z["firma"] not in t, url
        assert config.APP_VERSION not in t, url


def test_bardzo_dlugie_haslo(firma):
    dlugie = "Ż" * 60 + "Aa1!xyz"  # > 72 bajty
    k = firma.nowa()
    k.get("/logowanie")
    assert k.post("/logowanie", {"username": "mechanik", "password": dlugie}).status_code == 200
    k = firma.zalogowany("mechanik")
    k.get("/profil")
    r = k.post("/profil/haslo", {"current": firma.konta["mechanik"][1], "password": dlugie, "password2": dlugie})
    assert r.status_code == 200
    if "Hasło zostało zmienione" in r.text:  # bezpieczne rozwiązanie: długie hasło działa
        k2 = firma.nowa()
        assert "Wyloguj" in k2.zaloguj("mechanik", dlugie).text
        k.get("/profil")
        k.post("/profil/haslo", {"current": dlugie, "password": firma.konta["mechanik"][1], "password2": firma.konta["mechanik"][1]})


def test_falszywy_host(firma):
    k = firma.nowa(headers={"Host": "atak.example.invalid"})
    r = k.c.get("/logowanie")
    assert r.status_code == 400


def test_stara_sesja_i_stary_kalendarz(firma):
    k = firma.zalogowany("mechanik")
    assert firma.z["przeglad"] in k.get(f"/terminy/{firma.ids['przeglad']}").text
    stary = firma.ids["kal_mechanik"]
    assert firma.nowa().c.get(f"/kalendarz/{stary}.ics").status_code == 200
    k.get("/profil")
    k.post("/profil/kalendarz")
    assert firma.nowa().c.get(f"/kalendarz/{stary}.ics").status_code == 404
    # Odebranie modułu w trakcie sesji działa od razu
    uid = firma.s.q("select id from users where username='mechanik'")[0][0]
    firma.s.q("update user_permissions set can_view=0, can_edit=0, can_add=0 where user_id=?", uid)
    assert k.c.get(f"/terminy/{firma.ids['przeglad']}").status_code == 403
    firma.s.q("update user_permissions set can_view=1, can_edit=1, can_add=1 where user_id=? and module='vehicles'", uid)


def test_wylaczone_konto(firma):
    login, pw = firma.konta["wylaczony"]
    r = firma.nowa().zaloguj(login, pw)
    assert "Wyloguj" not in r.text


def test_kradziez_bazy(firma):
    """Plik bazy, WAL i kopie bez klucza: brak jawnych sekretów."""
    surowe = b""
    for p in firma.dane.glob("niezapominajka.db*"):
        surowe += p.read_bytes()
    for k in SEKRETY:
        assert firma.z[k].encode() not in surowe, f"Jawny sekret w pliku bazy: {k}"
    tok = firma.ids["kal_mechanik"]
    assert tok.encode() not in surowe, "Jawny token kalendarza w bazie"


def test_kopia_zaszyfrowana_i_jeden_bajt(firma):
    wl = firma.wl
    wl.get("/panel/kopie")
    bh = haslo()
    wl.post("/panel/kopie/haslo", {"backup_password": bh, "backup_password2": bh, **firma.potw})
    wl.post("/panel/kopie", {})
    kopie = sorted((firma.dane / "kopie").glob("kopia-*.nzk"))
    assert kopie, "Brak zaszyfrowanej kopii"
    dane = kopie[-1].read_bytes()
    for k in POUFNE + SEKRETY:
        for w in warianty(k, firma.z[k]):
            assert w.encode() not in dane, k
    zly = bytearray(dane)
    zly[len(zly) // 2] ^= 1
    wl.get("/panel/kopie")
    r = wl.post("/panel/kopie/przywroc", {"backup_password": bh, **firma.potw},
                files={"file": ("zla.nzk", bytes(zly), "application/octet-stream")})
    assert r.status_code < 500 and "uszkodzona" in r.text.lower()


def test_rownoczesnosc(firma):
    """20 osób naraz i podwójne „wykonane” tego samego terminu."""
    k = firma.zalogowany("mechanik")
    login, pw = firma.konta["mechanik"]

    def jeden(_):
        x = firma.nowa()
        r = x.zaloguj(login, pw)
        return r.status_code, x.c.get("/?widok=all").status_code
    with cf.ThreadPoolExecutor(20) as ex:
        wyniki = list(ex.map(jeden, range(20)))
    assert all(a < 500 and b < 500 for a, b in wyniki), wyniki
    tid = firma.ids["przeglad"]
    k.get(f"/terminy/{tid}/wykonane")
    tok = k.tok
    def zrob(_):
        return k.c.post(f"/terminy/{tid}/wykonane", data={"csrf": tok, "done_date": "2026-12-28", "to_history": "1",
                                                           "h_kind": "przeglad"}).status_code
    with cf.ThreadPoolExecutor(2) as ex:
        kody = list(ex.map(zrob, range(2)))
    assert all(c < 500 for c in kody), kody
    assert firma.s.q("select count(*) from service_history where term_id=?", tid) == [(1,)]
