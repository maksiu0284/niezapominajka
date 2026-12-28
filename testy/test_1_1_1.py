"""Zmiany z wersji 1.1.1: aktualizacja z 1.1.0, rodzaje wpisów i własne pola historii, karty, urlopy."""
from app.config import APP_VERSION
from app.db import SCHEMA_VERSION as db_wersja
import datetime as dt
import io
import re

import pytest
from openpyxl import load_workbook

from pomoc import Klient, Serwer, baza

T = dt.date.today().isoformat()


@pytest.fixture
def prog(tmp_path):
    with Serwer(baza("1.1.0", tmp_path / "dane")) as s:
        yield s, Klient(s, "szef")
        assert "Traceback" not in s.tekst()


def opcje(html, pole="h_kind"):
    box = re.search(rf'<select name="{pole}".*?</select>', html, re.S)[0]
    return re.findall(r'<option value="([^"]*)"', box)


def test_aktualizacja_z_110(tmp_path):
    dane = baza("1.1.0", tmp_path / "dane")
    with Serwer(dane) as s:
        assert s.q("pragma user_version") == [(db_wersja,)]
        # Wpis usunięty wcześniej przez użytkownika nie wraca, pozostałe są bez zmian.
        assert s.q("select module,kind,meter,cost from service_history order by id") == [
            ("machines", "opony", 900, 400.0), ("vehicles", "naprawa", 120000, 250.0)]
        assert s.q("select days from leave_limits") == [(26,)]
        assert len(list((dane / "kopie").glob(f"*przed-{APP_VERSION}*"))) == 1
        # „Opony” znikają z listy maszyn, ale stary wpis zachowuje nazwę i da się go zmienić.
        c = Klient(s, "szef")
        assert "opony" in opcje(c.get("/m/vehicles/1/historia/nowy").text)
        assert "opony" not in opcje(c.get("/m/machines/1/historia/nowy").text)
        karta = c.get("/m/machines/1").text
        assert '<span class="pill">Opony</span>' in karta and "opony" in opcje(karta, "rodzaj")
        hid = s.q("select id from service_history where module='machines'")[0][0]
        assert "opony" in opcje(c.get(f"/historia/{hid}/edycja").text)
        c.post(f"/historia/{hid}/edycja", {"h_done_on": T, "h_kind": "opony", "h_meter": "901"})
        assert s.q("select kind,meter from service_history where id=?", hid) == [("opony", 901)]
        c.post("/panel/rodzaje", {"action": "delete", "module": "history_vehicles",
                                  "id": s.q("select id from history_kinds where module='vehicles' and key='naprawa'")[0][0]})
    with Serwer(dane) as s:  # kolejny start: bez nowej kopii i bez przywracania usuniętych rodzajów
        assert len(list((dane / "kopie").glob(f"*przed-{APP_VERSION}*"))) == 1
        assert s.q("select count(*) from history_kinds where module='vehicles' and key='naprawa'") == [(0,)]
        assert s.q("select count(*) from service_history") == [(2,)]


def test_nowa_baza(tmp_path):
    (tmp_path / "dane").mkdir()
    with Serwer(tmp_path / "dane") as s:
        assert s.q("select count(*) from history_kinds where module='vehicles'") == [(6,)]
        assert s.q("select count(*) from history_kinds where module='machines'") == [(5,)]
        assert not list((s.dane / "kopie").glob("*przed*"))


def test_rodzaje_wpisow(prog):
    s, c = prog
    dodaj = lambda nazwa, dzial="history_vehicles": c.post("/panel/rodzaje", {"action": "add", "module": dzial, "name": nazwa}).text
    panel = c.get("/panel/rodzaje").text
    assert panel.count("Historia pojazdów") >= 2 and panel.count("Historia maszyn") >= 2
    assert "Dodano: Myjnia" in dodaj("Myjnia  ")
    for powtorka in ("myjnia", "MYJNIA", "Przegląd", "przegląd", "udt"):
        assert "już istnieje" in dodaj(powtorka)
    assert "Podaj nazwę" in dodaj("  ")
    assert "Dodano" in dodaj("Myjnia", "history_machines")  # listy są osobne
    # Nowy rodzaj od razu w obu formularzach i w filtrze.
    lista = opcje(c.get("/m/vehicles/1/historia/nowy").text)
    assert "Myjnia" in lista and lista[-1] == "inne"
    c.post("/terminy/nowy", {"module": "vehicles", "object_id": 1, "category": "Serwis okresowy", "due_date": T})
    tid = s.q("select max(id) from terms")[0][0]
    assert "Myjnia" in opcje(c.get(f"/terminy/{tid}/wykonane").text)
    c.post(f"/terminy/{tid}/wykonane", {"done_date": T, "to_history": 1, "h_kind": "Myjnia"})
    assert s.q("select kind from service_history where term_id=?", tid) == [("Myjnia",)]
    assert "Wpisów: 1" in c.get("/m/vehicles/1?rodzaj=Myjnia").text
    assert "Myjnia" in c.get("/m/vehicles/1/historia/druk?rodzaj=Myjnia").text
    # Usunięcie zostawia wpis z nazwą, rodzaj znika z nowych formularzy.
    kid = s.q("select id from history_kinds where module='vehicles' and key='Myjnia'")[0][0]
    c.post("/panel/rodzaje", {"action": "delete", "module": "history_vehicles", "id": kid})
    assert "Myjnia" not in opcje(c.get("/m/vehicles/1/historia/nowy").text)
    karta = c.get("/m/vehicles/1").text
    assert '<span class="pill">Myjnia</span>' in karta and "Myjnia" in opcje(karta, "rodzaj")
    # Podstawowych rodzajów nie da się usunąć.
    for key in ("przeglad", "serwis", "udt", "inne"):
        kid = s.q("select id from history_kinds where module='machines' and key=?", key)[0][0]
        assert "nie można usunąć" in c.post("/panel/rodzaje", {"action": "delete", "module": "history_machines", "id": kid}).text
    # Usunięta i dodana ponownie „Naprawa” obejmuje dawne wpisy.
    kid = s.q("select id from history_kinds where module='vehicles' and key='naprawa'")[0][0]
    c.post("/panel/rodzaje", {"action": "delete", "module": "history_vehicles", "id": kid})
    dodaj("naprawa")
    assert s.q("select name from history_kinds where module='vehicles' and key='naprawa'") == [("Naprawa",)]
    assert "Wpisów: 1" in c.get("/m/vehicles/1?rodzaj=naprawa").text
    # Zwykłe rodzaje spraw działają jak dotąd.
    c.post("/panel/rodzaje", {"action": "add", "module": "vehicles", "name": "Gaśnica", "interval_value": 12, "interval_unit": "months"})
    assert s.q("select interval_value from categories where name='Gaśnica'") == [(12,)]
    c.get("/panel/dziennik")


def test_pola_historii(prog):
    s, c = prog
    for modul, nazwa, typ, wym in (("history_vehicles", "Gwarancja do", "date", 1), ("history_vehicles", "Roboczogodziny", "number", ""),
                                   ("history_machines", "Protokół", "text", ""), ("vehicles", "Karta paliwowa", "text", "")):
        c.post("/panel/pola", {"action": "add", "module": modul, "name": nazwa, "field_type": typ, "required": wym})
    ids = {n: i for i, n in s.q("select id, name from custom_fields")}
    gw, rb = f"cf_{ids['Gwarancja do']}", f"cf_{ids['Roboczogodziny']}"
    form = c.get("/m/vehicles/1/historia/nowy").text
    assert gw in form and rb in form and "Protokół" not in form and "Karta paliwowa" not in form
    assert "Protokół" in c.get("/m/machines/1/historia/nowy").text
    assert "Gwarancja do" not in c.get("/m/vehicles/1/edycja").text
    # Wymagane tylko przy zapisie wpisu, z zachowaniem wpisanych wartości.
    r = c.post("/m/vehicles/1/historia/nowy", {"h_done_on": T, "h_kind": "serwis", rb: "3,5"}).text
    assert "„Gwarancja do” jest wymagane" in r and 'value="3,5"' in r
    r = c.post("/m/vehicles/1/historia/nowy", {"h_done_on": T, "h_kind": "serwis", gw: "2027-05-06", rb: "abc"}).text
    assert "musi być liczbą" in r
    c.post("/m/vehicles/1/historia/nowy", {"h_done_on": T, "h_kind": "serwis", gw: "2027-05-06", rb: "3,5"})
    hid = s.q("select max(id) from service_history")[0][0]
    for url in ("/m/vehicles/1", "/m/vehicles/1/historia/druk"):
        r = c.get(url).text
        assert "06.05.2027" in r and "Roboczogodziny" in r and "3,5" in r
    ws = load_workbook(io.BytesIO(c.get("/eksport/historia/vehicles/1.xlsx").content)).active
    dane = "|".join(str(v) for row in ws.values for v in row)
    assert "Gwarancja do" in dane and "06.05.2027" in dane and "Koszt" in dane
    assert 'value="2027-05-06"' in c.get(f"/historia/{hid}/edycja").text
    c.post(f"/historia/{hid}/edycja", {"h_done_on": T, "h_kind": "serwis", gw: "2028-01-02"})
    assert "pole: Gwarancja do" in c.get("/m/vehicles/1/zmiany").text
    # „Wykonane”: bez wpisu do historii pole nie jest wymagane, z wpisem – tak.
    ids_t = []
    for _ in range(2):
        c.post("/terminy/nowy", {"module": "vehicles", "object_id": 1, "category": "Serwis okresowy", "due_date": T})
        ids_t.append(s.q("select max(id) from terms")[0][0])
    c.post(f"/terminy/{ids_t[0]}/wykonane", {"done_date": T})
    assert s.q("select status from terms where id=?", ids_t[0]) == [("done",)]
    r = c.post(f"/terminy/{ids_t[1]}/wykonane", {"done_date": T, "to_history": 1, "h_kind": "serwis", rb: "7"}).text
    assert "jest wymagane" in r and 'value="7"' in r and s.q("select status from terms where id=?", ids_t[1]) == [("open",)]
    c.post(f"/terminy/{ids_t[1]}/wykonane", {"done_date": T, "to_history": 1, "h_kind": "serwis", gw: "2027-01-01"})
    ile = lambda: s.q("select count(distinct object_id) from custom_values where module='history_vehicles'")[0][0]
    assert ile() == 2
    c.get(f"/terminy/{ids_t[1]}")
    c.post(f"/terminy/{ids_t[1]}/przywroc")
    assert ile() == 1
    c.post(f"/historia/{hid}/usun")
    assert ile() == 0
    c.post("/m/vehicles/1/historia/nowy", {"h_done_on": T, "h_kind": "serwis", gw: "2027-05-06"})
    c.post("/m/vehicles/1/usun")
    assert ile() == 0
    c.get("/panel/pola")
    c.post("/panel/pola", {"action": "add", "module": "company", "name": "x"}, 400)


def test_urlopy_i_kafelki(prog):
    s, c = prog
    c.post("/urlopy/nowy", {"employee_id": 1, "kind": "wypoczynkowy", "days": T})
    r = c.get("/urlopy").text
    assert "data-leave-filter" in r and r.count("data-emp=") == 6 and len(re.findall(r'data-emp="[^"]*" data-off', r)) == 2
    kafelek = re.search(r'<a class="obj" href="/m/vehicles/1">.*?</a>', c.get("/m/vehicles").text, re.S)[0]
    assert kafelek.count("WA 00001") == 1


def test_uprawnienia(prog):
    s, c = prog
    c.get("/panel/uzytkownicy/nowy")
    c.post("/panel/uzytkownicy/nowy", {"username": "podglad", "full_name": "P", "role": "user", "password": "Tajne#Haslo2026x",
                                       "active": 1, "notify_channel": "none", "p_vehicles_view": 1, "p_employees_view": 1, "confirm_password": "Tajne#Haslo2026x"})
    s.q("update users set must_change_password=0")
    v = Klient(s, "podglad")
    for url in ("/panel/rodzaje", "/panel/pola", "/m/vehicles/1/historia/nowy", "/m/machines/1"):
        v.get(url, 403)
    v.post("/panel/rodzaje", {"action": "add", "module": "history_vehicles", "name": "Obcy"}, 403)
    assert s.q("select count(*) from history_kinds where name='Obcy'") == [(0,)]
    c.get("/urlopy/nowy")
    c.post("/urlopy/nowy", {"employee_id": 1, "kind": "zwolnienie", "days": T})
    # Filtr „nieobecni” nie może zdradzać zwolnienia lekarskiego osobie bez prawa edycji.
    assert not re.search(r'data-emp="[^"]*" data-off', v.get("/urlopy").text)
    assert re.search(r'data-emp="[^"]*" data-off', c.get("/urlopy").text)
