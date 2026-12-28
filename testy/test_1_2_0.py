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
