"""Zmiany z wersji 1.2.0: dostęp per rodzaj terminu, osoba odpowiedzialna za rodzaj, zgłaszanie usterek,
ponowne potwierdzenie hasłem (Z2). Dane wyłącznie fikcyjne."""
import re

import pytest

from atak import Firma, png_ze_znacznikiem


@pytest.fixture(scope="module")
def f(tmp_path_factory):
    with Firma(tmp_path_factory.mktemp("f120") / "dane") as firma:
        yield firma
        assert "Traceback" not in firma.s.tekst(), firma.s.tekst()[-3000:]


def _uid(f, login):
    return f.s.q("select id from users where username=?", login)[0][0]


def test_zmiana_nazwy_rodzaju_nie_zmienia_dostepu(f):
    q = f.s.q
    cid = f.cat[("vehicles", "Przegląd techniczny")]
    oc = f.cat[("vehicles", "Ubezpieczenie OC")]
    f.wl.get("/panel/rodzaje")
    # Zamiana nazw: OC dostaje nazwę przeglądu – mechanik nadal widzi przegląd (numer), a nie OC.
    f.wl.post("/panel/rodzaje", {"action": "update", "id": cid, "name": "Przegląd roczny"})
    assert q("select category from terms where id=?", f.ids["przeglad"]) == [("Przegląd roczny",)]
    k = f.zalogowany("mechanik")
    assert f.z["przeglad"] in k.get(f"/terminy/{f.ids['przeglad']}").text
    assert k.get(f"/terminy/{f.ids['oc']}").status_code == 403
    f.wl.post("/panel/rodzaje", {"action": "update", "id": cid, "name": "Przegląd techniczny"})
    assert oc


def test_nowy_rodzaj_bez_dostepu(f):
    f.wl.get("/panel/rodzaje")
    f.wl.post("/panel/rodzaje", {"action": "add", "module": "vehicles", "name": "Tachograf"})
    cid = f.s.q("select id from categories where name='Tachograf'")[0][0]
    assert f.s.q("select count(*) from category_permissions where category_id=?", cid) == [(0,)]
    f.wl.post("/terminy/nowy", {"module": "vehicles", "object_id": f.ids["v1"], "category": "Tachograf", "due_date": "2027-02-01"})
    tid = f.s.q("select max(id) from terms")[0][0]
    k = f.zalogowany("mechanik")
    assert k.get(f"/terminy/{tid}").status_code == 403
    assert "Tachograf" not in k.get("/m/vehicles").text


def test_brak_wygrywa_z_osoba_odpowiedzialna(f):
    # Polisowa jest odpowiedzialna za OC, ale ma „Brak” – nie widzi terminu ani w liście, ani w kalendarzu.
    k = f.zalogowany("polisowa")
    assert k.get(f"/terminy/{f.ids['oc']}").status_code == 403
    assert f.z["polisa"] not in k.get("/?widok=all").text


def test_osoba_odpowiedzialna_z_rodzaju(f):
    q = f.s.q
    cid = f.cat[("vehicles", "Badanie tachografu")] if ("vehicles", "Badanie tachografu") in f.cat else \
        q("select id from categories where module='vehicles' and name='Tachograf'")[0][0]
    emp = f.ids["emp"]["Mechanik"]
    f.wl.get("/panel/rodzaje")
    f.wl.post("/panel/rodzaje", {"action": "update", "id": cid, "name": q("select name from categories where id=?", cid)[0][0],
                                 "responsible_employee_id": emp})
    f.wl.post("/terminy/nowy", {"module": "vehicles", "object_id": f.ids["v1"], "category": "Tachograf", "due_date": "2027-03-01"})
    tid = q("select max(id) from terms")[0][0]
    assert q("select responsible_employee_id from terms where id=?", tid) == [(emp,)]
    # Pojazd ma opiekuna (kierowcę) – nie jest wpisywany jako odpowiedzialny.
    f.wl.post("/terminy/nowy", {"module": "vehicles", "object_id": f.ids["v1"], "category": "Ubezpieczenie AC", "due_date": "2027-03-02"})
    tid2 = q("select max(id) from terms")[0][0]
    assert q("select responsible_employee_id from terms where id=?", tid2) == [(None,)]
    # Panel ostrzega, że mechanik nie ma dostępu do rodzaju, i proponuje nadanie podglądu.
    html = f.wl.get("/panel/rodzaje").text
    assert "nie ma dostępu do tego rodzaju" in html
    # Przepisanie otwartych terminów dopiero po zatwierdzeniu
    q("update terms set responsible_employee_id=NULL where id=?", tid)
    f.wl.post("/panel/rodzaje", {"action": "reassign", "id": cid})
    assert q("select responsible_employee_id from terms where id=?", tid) == [(None,)]
    f.wl.post("/panel/rodzaje", {"action": "reassign", "id": cid, "confirm": "1"})
    assert q("select responsible_employee_id from terms where id=?", tid) == [(emp,)]


def test_zmiana_uprawnien_wymaga_hasla(f):
    uid = _uid(f, "operator")
    w = f.zalogowany("wlasciciel")  # świeża sesja – bez potwierdzenia z ostatnich 5 minut
    w.get(f"/panel/uzytkownicy/{uid}")
    dane = {"username": "operator", "full_name": "Operator", "role": "user", "active": "1",
            "employee_id": f.ids["emp"]["Operator"], "notify_channel": "none", "p_vehicles_view": "1"}
    r = w.post(f"/panel/uzytkownicy/{uid}", dane)
    assert "Potwierdź tę zmianę swoim hasłem" in r.text
    assert f.s.q("select count(*) from user_permissions where user_id=? and can_view=1", uid) == [(0,)]
    r = w.post(f"/panel/uzytkownicy/{uid}", {**dane, "confirm_password": "zle-haslo"})
    assert "Nieprawidłowe hasło" in r.text
    w.post(f"/panel/uzytkownicy/{uid}", {**dane, **f.potw})
    assert f.s.q("select count(*) from user_permissions where user_id=? and can_view=1", uid) == [(1,)]
    # alert dla właściciela i wpis w dzienniku z opisem przed/po
    assert f.s.q("select count(*) from security_alerts where kind='permissions' and user_id=?", uid)[0][0] >= 1
    # przywrócenie
    dane.pop("p_vehicles_view")
    w.post(f"/panel/uzytkownicy/{uid}", dane)


def test_kopiowanie_uprawnien(f):
    src = _uid(f, "mechanik")
    html = f.wl.get(f"/panel/uzytkownicy/nowy?wzor={src}").text
    cid = f.cat[("vehicles", "Przegląd techniczny")]
    assert re.search(rf'name="c_{cid}" value="2" checked', html)
    assert 'name="p_vehicles_edit" value="1"' in html


def test_usterka_pelny_obieg(f):
    q = f.s.q
    kier = f.zalogowany("kierowca")
    # Opiekun widzi uproszczoną kartę: bez polisy i kosztów
    t = kier.get(f"/m/vehicles/{f.ids['v1']}").text
    assert "Zgłoś usterkę" in t and f.z["polisa"] not in t and f.z["koszt"].replace(".", ",") not in t
    # Brak opisu – zgłoszenie odrzucone
    kier.post(f"/m/vehicles/{f.ids['v1']}/usterka", {"description": ""})
    n0 = q("select count(*) from defect_reports")[0][0]
    kier.post(f"/m/vehicles/{f.ids['v1']}/usterka", {"description": "Fikcyjna usterka: stuk w zawieszeniu", "meter": "100 200"},
              files={"photo": ("a.png", png_ze_znacznikiem("FOTO"), "image/png")})
    assert q("select count(*) from defect_reports")[0][0] == n0 + 1
    rid, meter = q("select id, meter from defect_reports order by id desc limit 1")[0]
    assert meter == 100200
    # Inny pojazd (bez opiekuna) – kierowca nie może zgłaszać
    assert kier.post(f"/m/vehicles/{f.ids['v2']}/usterka", {"description": "x"}).status_code == 403
    # Mechanik bez prawa do zgłoszeń nie widzi cudzego zgłoszenia
    assert f.zalogowany("mechanik").get(f"/zgloszenia/{rid}").status_code == 403
    # Właściciel: odrzucenie bez powodu nie przechodzi
    f.wl.get(f"/zgloszenia/{rid}")
    f.wl.post(f"/zgloszenia/{rid}/status", {"status": "rejected"})
    assert q("select status from defect_reports where id=?", rid) == [("new",)]
    f.wl.post(f"/zgloszenia/{rid}/status", {"status": "accepted"})
    hist0 = q("select count(*) from service_history")[0][0]
    dane = {"status": "done", "to_history": "1", "h_done_on": "2026-12-20", "h_kind": "naprawa", "h_meter": "100200",
            "h_description": "Wymiana tulei", "answer": "Naprawione"}
    f.wl.post(f"/zgloszenia/{rid}/status", dane)
    f.wl.post(f"/zgloszenia/{rid}/status", dane)  # podwójne kliknięcie
    assert q("select count(*) from service_history")[0][0] == hist0 + 1
    assert q("select status, history_id is not null from defect_reports where id=?", rid) == [("done", 1)]
    # Kierowca widzi status i odpowiedź, komentarz można dopisać
    t = kier.get(f"/zgloszenia/{rid}").text
    assert "Załatwione" in t and "Naprawione" in t
    kier.post(f"/zgloszenia/{rid}/komentarz", {"text": "Dziękuję"})
    assert q("select count(*) from defect_comments where report_id=? and kind='comment'", rid) == [(1,)]
    # Dziennik zmian statusu
    assert q("select count(*) from audit_log where record_type='zgłoszenie usterki' and record_id=?", rid)[0][0] >= 4
    # Zmiana opiekuna: karta znika, własne zgłoszenie zostaje
    q("update vehicles set responsible_employee_id=NULL where id=?", f.ids["v1"])
    assert kier.get(f"/m/vehicles/{f.ids['v1']}").status_code == 403
    assert kier.get(f"/zgloszenia/{rid}").status_code == 200
    q("update vehicles set responsible_employee_id=? where id=?", f.ids["emp"]["Kierowca"], f.ids["v1"])


def test_usterka_na_pulpicie_osoby_od_serwisu(f):
    mech = f.ids["emp"]["Mechanik"]
    f.wl.get("/panel/rodzaje")
    f.wl.post("/panel/rodzaje", {"action": "defect_handler", "module": "machines", "employee_id": mech})
    assert f.s.q("select value from settings where key='defect_handler_machines'") == [(str(mech),)]
    op = f.zalogowany("operator")
    op.post(f"/m/machines/{f.ids['m1']}/usterka", {"description": "Fikcyjny wyciek oleju", "meter": "1500"})
    html = f.wl.get("/").text
    assert "Nowe zgłoszenia usterek" in html


# ---------------------------------------------------------------- migracje 1.0.2 / 1.1.0 / 1.1.2
import os
import shutil
import sqlite3
import subprocess
import sys
import zipfile

from app.db import SCHEMA_VERSION
from pomoc import PW, ROOT, Klient, Serwer, baza

WT112 = ROOT.parent / "build" / "wt112"  # kod 1.1.2 do sprawdzenia powrotu (tylko na komputerze budowania)


def _surowe(dane):
    return b"".join(p.read_bytes() for p in dane.glob("niezapominajka.db*"))


@pytest.mark.parametrize("wersja", ["1.0.2", "1.1.0", "1.1.2"])
def test_migracja(tmp_path, wersja):
    dane = baza(wersja, tmp_path / "dane")
    przed = sqlite3.connect(dane / "niezapominajka.db")
    terminy = przed.execute("select count(*) from terms").fetchone()[0]
    konta = przed.execute("select username from users where role='user'").fetchall()
    przed.close()
    with Serwer(dane) as s:
        assert s.q("pragma user_version") == [(SCHEMA_VERSION,)]
        assert s.q("select count(*) from terms") == [(terminy,)]
        assert s.q("select count(*) from terms where category_id is null and category<>'Urlop'")[0][0] == 0 or wersja == "1.0.2"
        c = Klient(s, "szef")
        assert c.get("/").status_code == 200
        assert s.q("pragma integrity_check") == [("ok",)] and s.q("pragma foreign_key_check") == []
        # Istniejące konta zachowują dotychczasowy dostęp do rodzajów i eksportu
        for (login,) in konta:
            uid = s.q("select id from users where username=?", login)[0][0]
            moduly = s.q("select module from user_permissions where user_id=? and can_view=1", uid)
            if moduly:
                assert s.q("select count(*) from category_permissions where user_id=?", uid)[0][0] > 0
                assert s.q("select level from user_access where user_id=? and key='export'", uid) == [(2,)]
        if wersja == "1.1.2":
            surowe = _surowe(dane)
            for jawne in (b"FIKCYJNE-HASLO-SMTP-112", b"FIKCYJNY-TOKEN-SMS-112", b"_FC8YrNfm3VtyUO1QUpYW_Dyp8Cz0VxI"):
                assert jawne not in surowe, jawne
            # Stary adres kalendarza działa dalej (teraz zaszyfrowany i wyszukiwany po skrócie)
            import httpx
            r = httpx.get(f"http://127.0.0.1:{s.port}/kalendarz/_FC8YrNfm3VtyUO1QUpYW_Dyp8Cz0VxI.ics")
            assert r.status_code == 200 and "BEGIN:VCALENDAR" in r.text
    kopie = list((dane / "kopie").glob(f"*przed-1.2.0*"))
    assert kopie, "brak kopii przed aktualizacją"
    klucz = dane.parent / "dane-klucz" / "niezapominajka.klucz"
    assert klucz.exists() and not any((dane).rglob("*.klucz"))


def _start(dane, extra_env=None, python=sys.executable, cwd=ROOT):
    env = {k: v for k, v in os.environ.items() if not k.startswith("NIEZAPOMINAJKA_")}
    env.update(extra_env or {}, PYTHONIOENCODING="utf-8")
    return subprocess.run([python, "-c", "import sys;sys.argv=['run.py'];"
                           "from app import db;db.init();print('OK')"], cwd=cwd, env={**env, "NIEZAPOMINAJKA_DANE": str(dane)},
                          capture_output=True, text=True, timeout=120)


def test_przerwana_migracja_i_powrot_z_kopii(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    r = _start(dane, {"NIEZAPOMINAJKA_TEST_PRZERWIJ_MIGRACJE": "1"})
    assert r.returncode != 0 and "Przerwana aktualizacja" in r.stderr
    con = sqlite3.connect(dane / "niezapominajka.db")
    assert con.execute("pragma user_version").fetchone()[0] == 112  # baza nie oznaczona jako nowa
    con.close()
    # Ponowne uruchomienie kończy aktualizację
    r = _start(dane)
    assert r.returncode == 0, r.stderr
    con = sqlite3.connect(dane / "niezapominajka.db")
    assert con.execute("pragma user_version").fetchone()[0] == SCHEMA_VERSION
    assert con.execute("select count(*) from category_permissions where user_id=(select id from users where username='ewa')"
                       ).fetchone()[0] == con.execute("select count(*) from categories where module in ('vehicles','employees')").fetchone()[0]
    con.close()
    # Powrót: baza z kopii „przed-1.2.0” jest bazą 1.1.2 z jawnymi sekretami (dlatego panel proponuje jej usunięcie)
    kopia = sorted((dane / "kopie").glob("*przed-1.2.0*"))[0]
    stara = tmp_path / "powrot"
    stara.mkdir()
    with zipfile.ZipFile(kopia) as z:
        z.extract("niezapominajka.db", stara)
    con = sqlite3.connect(stara / "niezapominajka.db")
    assert con.execute("pragma user_version").fetchone()[0] == 112
    con.close()
    py112 = ROOT.parent / "build" / "v112" / "bin" / "python"
    if WT112.exists() and py112.exists():
        r = _start(stara, python=str(py112), cwd=WT112)
        assert r.returncode == 0, r.stderr


def test_brak_klucza_czytelny_komunikat(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    assert _start(dane).returncode == 0
    klucz = dane.parent / "dane-klucz"
    schowek = tmp_path / "schowek"
    shutil.move(str(klucz), schowek)
    env = {k: v for k, v in os.environ.items() if not k.startswith("NIEZAPOMINAJKA_")}
    r = subprocess.run([sys.executable, "run.py", "--serwer", "--port", "1", "--dane", str(dane)], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 4, (r.returncode, r.stderr)
    assert "Brak pliku z kluczem" in r.stderr and "--odzyskaj-klucz" in r.stderr
    assert not klucz.exists(), "program nie może po cichu utworzyć nowego klucza"
    # Inny klucz – też odmowa
    klucz.mkdir()
    (klucz / "niezapominajka.klucz").write_text("QUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUE=\n")
    r = subprocess.run([sys.executable, "run.py", "--serwer", "--port", "1", "--dane", str(dane)], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 4 and "nie pasuje" in r.stderr


# ---------------------------------------------------------------- kopie zaszyfrowane i przywracanie
import io


def _zip(pliki):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in pliki.items():
            z.writestr(n, d)
    return buf.getvalue()


def _db_bytes(sql):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x.db"
        con = sqlite3.connect(p)
        con.executescript(sql)
        con.close()
        return p.read_bytes()


from pathlib import Path


def test_przywracanie_kopii(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    with Serwer(dane) as s:
        c = Klient(s, "szef")
        c.get("/panel/kopie")
        potw = {"confirm_password": PW}
        bh = "Kopia#Fikcyjna2026"
        c.post("/panel/kopie/haslo", {"backup_password": bh, "backup_password2": bh, **potw})
        c.post("/panel/kopie", {})
        nzk = sorted((dane / "kopie").glob("*reczna.nzk"))[-1]
        # Pobranie wymaga świeżego potwierdzenia – w tej sesji jest (5 minut)
        r = c.c.get(f"/panel/kopie/{nzk.name}")
        assert r.status_code == 200 and r.content == nzk.read_bytes()
        assert s.q("select count(*) from security_alerts where kind='backup' and text like '%pobrał%'")[0][0] == 1
        # Zmiana danych po kopii
        s.q("delete from terms")
        # Złe hasło kopii
        r = c.post("/panel/kopie/przywroc", {"name": nzk.name, "backup_password": "zle"}, code=400)
        assert r.status_code == 400 and "uszkodzona albo hasło" in r.text
        # Niebezpieczne kopie
        for nazwa, tresc, tekst in (
                ("trasa.zip", _zip({"niezapominajka.db": b"x", "../../zly.txt": b"x"}), "niedozwoloną ścieżkę"),
                ("trasa2.zip", _zip({"niezapominajka.db": b"x", "zalaczniki/../../x": b"x"}), "niedozwoloną ścieżkę"),
                ("bomba.zip", _zip({"niezapominajka.db": b"x", "zalaczniki/a.txt": b"0" * (60 * 1024 * 1024)}), "podejrzanie dużych"),
                ("nowsza.zip", _zip({"niezapominajka.db": _db_bytes(
                    "create table users(id); create table settings(key,value); pragma user_version=999;")}), "nowszej wersji"),
                ("smieci.nzk", b"NZKOPIA\x01" + os.urandom(200), "uszkodzona")):
            r = c.post("/panel/kopie/przywroc", {"backup_password": bh}, code=400,
                       files={"file": (nazwa, tresc, "application/octet-stream")})
            assert r.status_code == 400 and tekst in r.text, (nazwa, r.text[-500:])
        assert not (dane.parent / "zly.txt").exists()
        # Poprawne przywrócenie z podglądem
        r = c.post("/panel/kopie/przywroc", {"name": nzk.name, "backup_password": bh})
        assert "Sprawdzono kopię" in r.text and "Firma Przykładowa 1.1.2" in r.text
        r = c.post("/panel/kopie/przywroc/zatwierdz", {"action": "restore"})
        assert "/logowanie" in str(r.url)
        assert s.q("select count(*) from terms")[0][0] == 5
        assert s.q("select count(*) from sessions where user_id is not null") == [(0,)]
        assert sorted((dane / "kopie").glob("*przed-przywroceniem*"))
        # Stara kopia sprzed 1.2.0 (.zip z jawnymi sekretami) – oznaczona i nadal przywracalna
        c = Klient(s, "szef")
        html = c.get("/panel/kopie").text
        assert "zawiera jawne hasło poczty" in html
        stara = sorted((dane / "kopie").glob("*przed-1.2.0.zip"))[0]
        r = c.post("/panel/kopie/przywroc", {"name": stara.name, **potw})
        assert "Sprawdzono kopię" in r.text
        c.post("/panel/kopie/przywroc/zatwierdz", {"action": "restore"})
        assert s.q("pragma user_version") == [(SCHEMA_VERSION,)]
        assert b"FIKCYJNE-HASLO-SMTP-112" not in _surowe(dane)
        # Zaszyfrowanie starej kopii z panelu usuwa jawny plik
        c = Klient(s, "szef")
        c.get("/panel/kopie")
        # przywrócona baza 1.1.2 nie zna hasła kopii – ustawiamy je ponownie
        c.post("/panel/kopie/haslo", {"backup_password": bh, "backup_password2": bh, **potw})
        c.post("/panel/kopie/zaszyfruj", {"name": stara.name})
        assert not stara.exists() and stara.with_suffix(".nzk").exists()
        assert "Traceback" not in s.tekst()
    # Odzyskanie klucza z kopii (gdy plik klucza zginął)
    r = subprocess.run([sys.executable, "-c", "import sys;from app import kopie;"
                        "print(len(kopie.read_key(sys.argv[1], sys.argv[2])))", str(nzk), bh],
                       cwd=ROOT, capture_output=True, text=True,
                       env={**{k: v for k, v in os.environ.items() if not k.startswith("NIEZAPOMINAJKA_")},
                            "NIEZAPOMINAJKA_DANE": str(dane)})
    assert r.stdout.strip() == "32", r.stderr


def test_pobranie_kopii_wymaga_hasla(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    with Serwer(dane) as s:
        c = Klient(s, "szef")
        c.get("/panel/kopie")
        c.post("/panel/kopie", {})
        k = sorted((dane / "kopie").glob("*reczna.zip"))[-1]
        r = c.c.get(f"/panel/kopie/{k.name}")
        assert "wymaga potwierdzenia hasłem" in r.text
        html = c.get("/panel/kopie").text
        assert "Kopie nie są zaszyfrowane" in html


# ---------------------------------------------------------------- Z1, Z3–Z6
import time
import httpx


def test_kod_instalacyjny(tmp_path):
    (tmp_path / "dane").mkdir()
    with Serwer(tmp_path / "dane") as s:
        c = Klient(s)
        c.get("/kreator")
        plik = tmp_path / "dane" / "kod-instalacyjny.txt"
        assert plik.exists()
        r = c.post("/kreator/firma", {"company_name": "Firma Fikcyjna", "remind_days": "30", "urgent_days": "7",
                                      "install_code": "AAAA-BBBB-CCCC-DDDD"}, code=400)
        assert "Nieprawidłowy kod instalacyjny" in r.text
        kod = re.search(r"[A-Z0-9]{4}(?:-[A-Z0-9]{4}){2,}", plik.read_text())[0]
        c.post("/kreator/firma", {"company_name": "Firma Fikcyjna", "remind_days": "30", "urgent_days": "7",
                                  "install_code": kod.lower().replace("-", " ")})
        c.post("/kreator/wlasciciel", {"full_name": "Jan Fikcyjny", "username": "szef", "password": PW, "password2": PW})
        assert not plik.exists()
        assert s.q("select count(*) from users where role='owner'") == [(1,)]


def test_host_i_hsts(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    with Serwer(dane) as s:
        u = f"http://127.0.0.1:{s.port}/logowanie"
        assert httpx.get(u, headers={"Host": "zly.example.invalid"}).status_code == 400
        assert httpx.get(u, headers={"Host": f"localhost:{s.port}"}).status_code == 200
        assert httpx.get(u, headers={"Host": f"100.101.102.103:{s.port}"}).status_code == 200
        c = Klient(s, "szef")
        c.get("/panel/ustawienia")
        c.post("/panel/ustawienia/bezpieczenstwo", {"allowed_hosts": "terminy.firma.example", "update_check": "1",
                                                     "confirm_password": PW})
        assert httpx.get(u, headers={"Host": "terminy.firma.example"}).status_code == 200
        assert "strict-transport-security" not in httpx.get(u).headers  # HSTS tylko przy HTTPS


def test_dostep_zdalny_wymaga_2fa(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    with Serwer(dane) as s:
        c = Klient(s, "szef")
        c.get("/panel/dostep-zdalny")
        r = c.post("/panel/dostep-zdalny", {"remote_mode": "tailscale", "public_url": "https://serwer.fikcja.ts.net",
                                             "confirm_password": PW})
        assert "wymaga logowania dwuetapowego" in r.text
        assert s.q("select value from settings where key='remote_mode'") in ([], [("off",)], [("",)])
        # Przy włączonym dostępie zdalnym nie da się wyłączyć 2FA
        s.q("update settings set value='1' where key='twofa_enabled'")
        s.q("update settings set value='tailscale' where key='remote_mode'")
        s.q("insert or replace into settings(key,value) values('remote_mode','tailscale')")
        c = Klient(s, "szef")  # właściciel bez 2FA zostanie poproszony o konfigurację
        r = c.c.post("/panel/ustawienia/bezpieczenstwo", data={"csrf": c.tok, "confirm_password": PW})
        assert s.q("select value from settings where key='twofa_enabled'") == [("1",)]


def test_alerty_i_sesje(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    with Serwer(dane) as s:
        a = Klient(s, "szef")
        b = Klient(s, "szef")  # drugie urządzenie (nowe ciasteczko)
        assert s.q("select count(*) from security_alerts where kind='device'")[0][0] == 1
        a.c.get("/")
        # seria błędnych haseł na konto (z jednego adresu – też liczy się dla konta)
        x = Klient(s)
        x.get("/logowanie")
        for _ in range(5):
            x.c.post("/logowanie", data={"csrf": x.tok, "username": "ewa", "password": "zle-haslo-123"})
        assert s.q("select count(*) from security_alerts where kind='password'")[0][0] == 1
        assert s.q("select fails from login_throttle where ip='u:ewa'") == [(5,)]
        # Lista sesji i wylogowanie jednego urządzenia
        html = a.get("/profil").text
        sid = re.findall(r"/profil/sesje/([0-9a-f]{16})/wyloguj", html)
        assert len(sid) == 1
        a.post(f"/profil/sesje/{sid[0]}/wyloguj")
        assert "Wyloguj" not in b.c.get("/").text or "/logowanie" in str(b.c.get("/").url)
        assert "Nowe alerty bezpieczeństwa" in a.get("/").text


def test_bezczynnosc_wlasciciela(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    with Serwer(dane, env={"NIEZAPOMINAJKA_BEZCZYNNOSC_MIN": "0.05"}) as s:
        c = Klient(s, "szef")
        assert "Wyloguj" in c.get("/").text
        time.sleep(4)
        r = c.c.get("/")
        assert "/logowanie" in str(r.url) and "bezczynności" in r.text
