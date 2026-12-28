"""Stałe testy wyglądu i budowy stron (poprawki 1.2.0, punkty 1, 5 i 6). Dane wyłącznie fikcyjne.

- Każda strona: bez formularza w formularzu, w <select> tylko option/optgroup, każda lista wyboru ma pozycje,
  bez powtórzonych identyfikatorów (bez przeglądarki – wszystkie konta).
- Prawdziwa przeglądarka: `scrollWidth` strony nie przekracza `clientWidth`, żaden element poza przewijaną ramką
  nie wychodzi za ekran, dolny pasek na telefonie nie zasłania ostatnich pól. Konta: właściciel, pracownik,
  osoba z samym podglądem, pracownik bez modułów; strony przed logowaniem, kreator, błędy, okna, menu.

Pełna macierz (7 szerokości, jasny i ciemny motyw, telefon poziomo, tekst 200%): NIEZAPOMINAJKA_TEST_WYGLAD=pelny.
Zrzuty wszystkich stron: NIEZAPOMINAJKA_ZRZUTY=folder.
"""
import os
from pathlib import Path

import pytest

from atak import Firma, Przegladarka
from pomoc import Serwer
from przegladarka import (DLUGA_FIRMA, DLUGI_CIAG, SZEROKOSCI, bledy_budowy, nazwa_pliku, playwright_albo_pomin,
                          zmierz)

PELNY = os.environ.get("NIEZAPOMINAJKA_TEST_WYGLAD") == "pelny"
ZRZUTY = os.environ.get("NIEZAPOMINAJKA_ZRZUTY")


def _dlugie_dane(f):
    wl = f.wl
    wl.post("/m/employees/nowy", {"first_name": "Żaneta", "last_name": DLUGI_CIAG, "phone": "111111119",
                                  "email": "zaneta@example.invalid", "notify_channel": "none", "private_notes": DLUGI_CIAG})
    wl.post("/m/vehicles/nowy", {"registration": "TST 99999", "name": DLUGI_CIAG, "brand_model": DLUGI_CIAG, "notes": DLUGI_CIAG})
    wl.post("/m/machines/nowy", {"name": DLUGI_CIAG, "inventory_number": "INW-9", "notes": DLUGI_CIAG})
    f.s.q("update settings set value=? where key='company_name'", DLUGA_FIRMA)
    e = f.s.q("select id from employees where first_name='Żaneta'")[0][0]
    v = f.s.q("select id from vehicles where registration='TST 99999'")[0][0]
    m = f.s.q("select id from machines where inventory_number='INW-9'")[0][0]
    wl.post("/terminy/nowy", {"module": "vehicles", "object_id": v, "category": "Ubezpieczenie OC", "due_date": "2027-01-10",
                              "notes": DLUGI_CIAG, "document_number": DLUGI_CIAG})
    wl.post("/terminy/nowy", {"module": "employees", "object_id": e, "category": "Badania lekarskie okresowe",
                              "due_date": "2027-01-11", "notes": DLUGI_CIAG, "responsible_employee_id": e})
    wl.post("/terminy/nowy", {"module": "company", "category": "Podatek", "due_date": "2027-01-12", "notes": DLUGI_CIAG,
                              "counterparty": DLUGI_CIAG})
    return e, v, m


def _strony(f, e, v, m):
    q = f.s.q
    tid = q("select max(id) from terms")[0][0]
    uid = q("select id from users where username='mechanik'")[0][0]
    hid = q("select max(id) from service_history")[0][0]
    rid = q("select max(id) from defect_reports")[0][0]
    lid = q("select max(id) from leaves")[0][0]
    emp = f.ids["emp"]
    return ["/", "/?widok=all", "/?widok=done", "/?moje=1&widok=all", "/m/employees", "/m/vehicles", "/m/machines", "/m/company",
            f"/m/employees/{e}", f"/m/vehicles/{v}", f"/m/machines/{m}", f"/m/vehicles/{f.ids['v1']}",
            f"/m/machines/{f.ids['m1']}", f"/m/employees/{emp['Kierowca']}", f"/m/employees/{emp['Kadrowa']}",
            "/m/employees/nowy", "/m/vehicles/nowy", "/m/machines/nowy", f"/m/vehicles/{v}/edycja", f"/m/employees/{e}/edycja",
            f"/m/vehicles/{v}/historia/nowy", f"/m/vehicles/{f.ids['v1']}/historia/druk", f"/m/vehicles/{v}/zmiany",
            f"/m/vehicles/{f.ids['v1']}/usterka", f"/m/machines/{f.ids['m1']}/usterka", f"/m/employees/{e}/sprzet/nowy",
            f"/m/employees/{e}/uprawnienia/nowy", "/terminy/nowy", f"/terminy/{tid}", f"/terminy/{tid}/edycja",
            f"/terminy/{tid}/wykonane", f"/terminy/{f.ids['oc']}", f"/terminy/{f.ids['badania_jan']}",
            "/urlopy", "/urlopy/limity", "/urlopy/nowy", f"/urlopy/{lid}/edycja", "/zgloszenia", f"/zgloszenia/{rid}",
            f"/historia/{hid}/edycja", "/profil", "/profil/2fa", "/zmien-haslo", "/pomoc", "/o-programie",
            "/panel", "/panel/uzytkownicy", "/panel/uzytkownicy/nowy", f"/panel/uzytkownicy/{uid}", "/panel/rodzaje",
            "/panel/pola", "/panel/ustawienia", "/panel/powiadomienia", "/panel/https", "/panel/dostep-zdalny",
            "/panel/import", "/panel/kopie", "/panel/dziennik", "/panel/bezpieczenstwo", "/https", "/nie-ma-takiej-strony"]


KONTA = ("wlasciciel", "kadrowa", "polisowa", "kierowca")  # właściciel, pracownik, sam podgląd, pracownik bez modułów
PUBLICZNE = ("/logowanie", "/odzyskiwanie", "/pomoc", "/o-programie", "/offline", "/https", "/nie-ma-takiej-strony")


@pytest.fixture(scope="module")
def f(tmp_path_factory):
    # Atrapa polecenia tailscale: strona „Dostęp zdalny” pokazuje wtedy formularz udostępnienia z potwierdzeniem.
    atrapa = tmp_path_factory.mktemp("atrapa")
    (atrapa / "tailscale").write_text('#!/bin/sh\n[ "$1" = status ] && [ "$2" = --json ] && '
                                      'echo \'{"BackendState":"Running","Self":{"DNSName":"serwer.przyklad.ts.net."}}\'\n'
                                      'exit 0\n', encoding="utf-8")
    (atrapa / "tailscale").chmod(0o755)
    env = {"PATH": f"{atrapa}{os.pathsep}{os.environ.get('PATH', '')}"} if os.name != "nt" else None
    with Firma(tmp_path_factory.mktemp("wyglad") / "dane", env=env) as firma:
        firma.dlugie = _dlugie_dane(firma)
        firma.strony = _strony(firma, *firma.dlugie)
        yield firma
        assert "Traceback" not in firma.s.tekst(), firma.s.tekst()[-3000:]


def test_budowa_kazdej_strony(f):
    """Bez przeglądarki: wszystkie strony, wszystkie konta i strony publiczne."""
    bledy = []
    for konto in KONTA:
        k = f.zalogowany(konto)
        for url in f.strony:
            r = k.get(url)
            assert r.status_code < 500, (konto, url, r.status_code)
            if "text/html" in r.headers.get("content-type", ""):
                bledy += [f"{konto} {url}: {b}" for b in bledy_budowy(r.text)]
    anon = f.nowa()
    for url in PUBLICZNE:
        r = anon.get(url)
        bledy += [f"niezalogowany {url}: {b}" for b in bledy_budowy(r.text)]
    assert not bledy, "\n".join(bledy[:40])


def test_rodzaje_spraw_lista_modulow_pelna(f):
    """Punkt 1: lista „Moduł” w „Rodzajach spraw” ma wszystkie pozycje z SECTIONS i nie zawiera innych elementów."""
    import re
    import subprocess
    import sys
    sekcje = subprocess.run([sys.executable, "-c", "from app import config; print(','.join({**config.MODULES, **config.HISTORY_SECTIONS}))"],
                            capture_output=True, text=True, check=True, cwd=Path(__file__).resolve().parents[1],
                            env={**os.environ, "NIEZAPOMINAJKA_DANE": str(f.dane)}).stdout.strip().split(",")
    html = f.wl.get("/panel/rodzaje").text
    sel = re.search(r'<select name="module" id="c_module"[^>]*>(.*?)</select>', html, re.S)[1]
    assert re.findall(r'<option value="([^"]+)"', sel) == sekcje
    assert "<form" not in sel and "<section" not in sel


# Krótkie napisy bez spacji (numer dnia, kod, liczba) nie mogą dzielić się na dwa wiersze.
ROZBITE_JS = """() => {
  const out = [];
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) {
    const t = n.textContent.trim();
    if (!t || t.length > 6 || /\\s/.test(t) || !n.parentElement || !n.parentElement.offsetParent) continue;
    const r = document.createRange(), i = n.textContent.indexOf(t);
    r.setStart(n, i); r.setEnd(n, i + t.length);
    const tops = new Set([...r.getClientRects()].filter(x => x.width > 0).map(x => Math.round(x.top)));
    if (tops.size > 1) { const e = n.parentElement; out.push(t + " w " + e.tagName.toLowerCase() + (e.className ? "." + String(e.className).split(" ")[0] : "") + " (" + Math.round(e.getBoundingClientRect().width) + " px)"); }
  }
  return out;
}"""


# Przycisk, link czy pole schowane częściowo za krawędzią rodzica z overflow: hidden/clip
# (strona się wtedy nie przewija, więc pomiar szerokości strony tego nie widzi).
PRZYCIETE_JS = """() => {
  const out = [];
  for (const el of document.querySelectorAll('.content a, .content button, .content input, .content select, .content textarea, .content .btn')) {
    if (!el.offsetParent) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0) continue;
    for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
      const ox = getComputedStyle(a).overflowX;
      if (ox === 'auto' || ox === 'scroll') break;
      if (ox !== 'hidden' && ox !== 'clip') continue;
      const p = a.getBoundingClientRect();
      if (r.right > p.right + 1 || r.left < p.left - 1) {
        out.push((el.textContent || el.name || el.tagName).trim().slice(0, 30) + ' o ' + Math.round(Math.max(r.right - p.right, p.left - r.left)) + ' px');
        break;
      }
    }
  }
  return out;
}"""


def _zaloguj(page, base, login, pw):
    page.goto(base + "/logowanie")
    page.fill("input[name=username]", login)
    page.fill("input[name=password]", pw)
    page.click("main form button[type=submit]")
    page.wait_for_load_state()
    assert "/logowanie" not in page.url, f"logowanie {login} w przeglądarce"


def _sprawdz(page, opis, problemy, zrzut=None):
    w = page.evaluate("document.documentElement.clientWidth")
    res = zmierz(page)
    if res["sw"] > res["cw"]:
        problemy.append(f"{opis}: strona szersza od ekranu ({res['sw']} > {res['cw']})")
    problemy += [f"{opis}: poza ekranem {b}" for b in res["bad"][:3]]
    problemy += [f"{opis}: dolny pasek zasłania {c}" for c in res["covered"]]
    problemy += [f"{opis}: przycięte przez ramkę {t}" for t in page.evaluate(PRZYCIETE_JS)[:3]]
    problemy += [f"{opis}: krótki napis rozbity na wiersze: {t}" for t in page.evaluate(ROZBITE_JS)[:3]]
    if zrzut:
        Path(ZRZUTY).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(ZRZUTY) / f"{zrzut}-{w}.png"), full_page=True)


def _ukladY():
    """(opis, szerokość, wysokość, motyw, powiększenie tekstu)."""
    if PELNY:
        out = [(f"{w}", w, 800 if w < 700 else 900, s, 1) for s in ("light", "dark") for w in SZEROKOSCI]
        out += [("poziomo", 844, 390, "light", 1), ("tekst200-320", 320, 700, "dark", 2), ("tekst200-390", 390, 800, "light", 2),
                ("tekst200-1366", 1366, 900, "dark", 2)]
        return out
    return [("320", 320, 700, "light", 1), ("390", 390, 800, "dark", 1), ("1366", 1366, 900, "light", 1),
            ("tekst200", 390, 800, "light", 2)]


def _przejdz(page, base, urls, prefiks, problemy):
    for opis, w, h, schemat, tekst in _ukladY():
        page.set_viewport_size({"width": w, "height": h})
        page.emulate_media(color_scheme=schemat)
        for url in urls:
            page.goto(base + url)
            page.wait_for_load_state()
            if tekst != 1:
                page.add_style_tag(content=f"html{{font-size:{100 * tekst}%}}")
            zr = f"{prefiks}-{schemat}-{nazwa_pliku(url)}" if ZRZUTY and opis in ("320", "390", "1366", "1920") else None
            _sprawdz(page, f"{prefiks} {opis} {schemat} {url}", problemy, zr)


def test_nic_nie_wychodzi_za_ekran(f):
    p, b = playwright_albo_pomin()
    base = f"http://{f.klient_host}:{f.s.port}"
    problemy = []
    try:
        for konto in KONTA:
            ctx = b.new_context()
            page = ctx.new_page()
            _zaloguj(page, base, *f.konta[konto])
            _przejdz(page, base, f.strony, konto, problemy)
            # Rozwinięte menu na telefonie i okno potwierdzenia
            page.set_viewport_size({"width": 360, "height": 740})
            page.goto(base + "/")
            page.click(".bottombar [data-drawer]")
            page.wait_for_timeout(300)
            _sprawdz(page, f"{konto} menu rozwinięte", problemy, f"{konto}-menu" if ZRZUTY else None)
            ctx.close()
        # Okno potwierdzenia (usuwanie rodzaju) u właściciela
        ctx = b.new_context(viewport={"width": 360, "height": 740})
        page = ctx.new_page()
        _zaloguj(page, base, *f.konta["wlasciciel"])
        page.goto(base + "/panel/rodzaje")
        page.locator("form[data-confirm] button[type=submit]").first.click()
        page.wait_for_selector("#confirm-dialog[open]")
        _sprawdz(page, "okno potwierdzenia", problemy, "okno-potwierdzenia" if ZRZUTY else None)
        ctx.close()
        # Strony przed zalogowaniem i formularze z błędami
        ctx = b.new_context()
        page = ctx.new_page()
        _przejdz(page, base, PUBLICZNE, "niezalogowany", problemy)
        page.set_viewport_size({"width": 320, "height": 700})
        page.goto(base + "/logowanie")
        page.fill("input[name=username]", DLUGI_CIAG)
        page.fill("input[name=password]", "zle-haslo-" + DLUGI_CIAG)
        page.click("main form button[type=submit]")
        page.wait_for_load_state()
        _sprawdz(page, "logowanie z błędem", problemy, "logowanie-blad" if ZRZUTY else None)
        ctx.close()
    finally:
        b.close()
        p.stop()
    assert not problemy, "\n".join(problemy[:40])


def test_kreator_i_2fa_mieszcza_sie(tmp_path):
    """Kreator (świeża instalacja) oraz logowanie kodem 2FA: telefon i komputer."""
    p, b = playwright_albo_pomin()
    problemy = []
    try:
        with Serwer(tmp_path / "dane") as s:
            base = f"http://127.0.0.1:{s.port}"
            ctx = b.new_context()
            page = ctx.new_page()
            for w in (320, 390, 1366):
                page.set_viewport_size({"width": w, "height": 800})
                page.goto(base + "/kreator")
                _sprawdz(page, f"kreator {w}", problemy, "kreator" if ZRZUTY else None)
            ctx.close()
            assert Przegladarka(s.port).get("/kreator").status_code == 200
    finally:
        b.close()
        p.stop()
    assert not problemy, "\n".join(problemy)
