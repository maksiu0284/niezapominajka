"""Zabezpieczenia wprowadzone w 1.0.2 – pilnują, żeby kolejne zmiany ich nie osłabiły."""
import hashlib
import io

import pytest
from openpyxl import load_workbook

from pomoc import PW, Klient, Serwer, baza


@pytest.fixture
def prog(tmp_path):
    with Serwer(baza("1.1.0", tmp_path / "dane")) as s:
        yield s, Klient(s, "szef")
        assert "Traceback" not in s.tekst()


def test_sesja_tylko_na_serwerze(prog):
    s, c = prog
    token = c.c.cookies["niezapominajka_sid"]
    assert s.q("select count(*) from sessions where id=?", token) == [(0,)]  # w bazie jest tylko skrót
    assert s.q("select count(*) from sessions where id=?", hashlib.sha256(token.encode()).hexdigest()) == [(1,)]
    c.post("/wyloguj")
    obcy = Klient(s)
    obcy.c.cookies.set("niezapominajka_sid", token)
    assert "Wyloguj" not in obcy.get("/").text


def test_opoznienie_po_blednych_haslach(prog):
    s, _ = prog
    c = Klient(s)
    c.get("/logowanie")
    for _ in range(7):
        r = c.c.post("/logowanie", data={"csrf": c.tok, "username": "szef", "password": "zle"})
    r = c.c.post("/logowanie", data={"csrf": c.tok, "username": "szef", "password": PW})
    assert "Wyloguj" not in r.text and s.q("select fails from login_throttle")[0][0] >= 5
    # Konto nie jest blokowane: po odczekaniu właściwe hasło działa.
    s.q("update login_throttle set next_allowed=0")
    Klient(s, "szef")


def test_formularz_bez_csrf(prog):
    s, c = prog
    r = c.c.post("/panel/rodzaje", data={"action": "add", "module": "vehicles", "name": "Obcy"})
    assert r.status_code in (400, 403) and s.q("select count(*) from categories where name='Obcy'") == [(0,)]


def test_naglowki_i_pliki(prog):
    s, c = prog
    h = c.get("/").headers
    assert "frame-ancestors" in h.get("content-security-policy", "") or h.get("x-frame-options")
    c.post("/zalaczniki", {"module": "vehicles", "object_id": 1, "back": "/"},
           files=[("files", ("strona.html", b"<script>alert(1)</script>", "image/png")),
                  ("files", ("udaje.png", b"<html><script>alert(1)</script>", "image/png"))])
    for (aid,) in s.q("select id from attachments"):
        r = c.get(f"/zalaczniki/{aid}")
        assert r.headers["content-disposition"].startswith("attachment") and "html" not in r.headers["content-type"]
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-security-policy"]
    if s.q("select count(*) from attachments") != [(0,)]:
        assert "Wyloguj" not in Klient(s).get(f"/zalaczniki/{aid}").text


def test_formuly_w_eksporcie(prog):
    s, c = prog
    s.q("update vehicles set name='=1+1' where id=1")
    assert "'=1+1" in c.get("/eksport/m/vehicles.csv").content.decode("utf-8-sig")
    ws = load_workbook(io.BytesIO(c.get("/eksport/m/vehicles.xlsx").content)).active
    pola = [x for w in ws.iter_rows() for x in w if x.value and "1+1" in str(x.value)]
    assert pola and all(x.data_type == "s" for x in pola)


def test_uprawnienia_uzytkownika(prog):
    s, c = prog
    c.post("/panel/uzytkownicy/nowy", {"username": "ewa", "full_name": "Ewa Testowa", "role": "user", "active": "1"})
    s.q("update users set password_hash=(select password_hash from users where username='szef'), must_change_password=0 where username='ewa'")
    u = Klient(s, "ewa")
    for adres in ("/panel/dziennik", "/panel/kopie", "/panel/uzytkownicy", "/panel/import", "/m/vehicles"):
        u.get(adres, 403)
    # Usunięcie konta kończy jego sesję od razu.
    uid = s.q("select id from users where username='ewa'")[0][0]
    c.post(f"/panel/uzytkownicy/{uid}/usun")
    assert s.q("select count(*) from users where id=?", uid) == [(0,)]
    assert s.q("select count(*) from sessions where user_id=?", uid) == [(0,)]
    assert "Wyloguj" not in u.get("/").text
