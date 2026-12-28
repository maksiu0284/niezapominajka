"""Fikcyjna firma do testów ataku: losowe hasła, losowe znaczniki w każdym poufnym miejscu.

Wszystkie dane są zmyślone. Hasła losujemy przy każdym uruchomieniu. Scenariusz działa na wersji
1.1.2 (pola z 1.2.0 są wtedy ignorowane) i na 1.2.0, dzięki czemu test pokazuje znane braki starej wersji.
"""
import base64
import os
import re
import secrets
import string
import struct
import zlib
from pathlib import Path

import httpx

from pomoc import ROOT, Serwer

LITERY = string.ascii_letters + string.digits

# Tryb HTTPS testów ataku (rozdział 7 przez bezpośredni HTTPS):
#   NIEZAPOMINAJKA_TEST_HTTPS=1   – program dostaje lokalny urząd i wszystkie próby idą przez https://…:PORT_HTTPS
#   NIEZAPOMINAJKA_TEST_ADRES=lan – program słucha w sieci, a klient łączy się z adresu sieciowego (nie 127.0.0.1)
TRYB_HTTPS = os.environ.get("NIEZAPOMINAJKA_TEST_HTTPS") == "1"
ADRES_LAN = os.environ.get("NIEZAPOMINAJKA_TEST_ADRES") == "lan"
HTTPS = {"port": None, "ca": None}


def adres_lan():
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") else ip


def wolny_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def haslo():
    """Losowe silne hasło (12 znaków losowych + wymagane klasy)."""
    return "Aa1!" + "".join(secrets.choice(LITERY) for _ in range(16))


def znacznik(nazwa):
    return f"ZN{nazwa.upper()}{secrets.token_hex(6).upper()}"


def png_ze_znacznikiem(tekst):
    """Mały, poprawny PNG z tekstem w bloku tEXt (znacznik zdjęcia)."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    raw = b"\x00\xff\x00\x00"
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"tEXt", b"Comment\x00" + tekst.encode()) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Przegladarka:
    """Klient HTTP z obsługą tokenu CSRF z ostatniej strony."""

    def __init__(self, port, host="127.0.0.1", headers=None, https=None):
        https = TRYB_HTTPS if https is None else https
        if https and HTTPS["port"]:
            import ssl
            ctx = ssl.create_default_context(cafile=str(HTTPS["ca"]))  # pełna weryfikacja certyfikatu i nazwy
            self.c = httpx.Client(base_url=f"https://{host}:{HTTPS['port']}", follow_redirects=True, timeout=60,
                                  headers=headers or {}, verify=ctx)
        else:
            self.c = httpx.Client(base_url=f"http://{host}:{port}", follow_redirects=True, timeout=60, headers=headers or {})
        self.tok = None

    def _csrf(self, r):
        m = re.search(r'name="csrf" value="([^"]+)"', r.text) if "text/html" in r.headers.get("content-type", "") else None
        if m:
            self.tok = m[1]
        return r

    def get(self, url, **kw):
        return self._csrf(self.c.get(url, **kw))

    def post(self, url, dane=None, files=None, **kw):
        if not self.tok:
            self.get("/logowanie")
        d = {"csrf": self.tok}
        d.update(dane or {})
        return self._csrf(self.c.post(url, data=d, files=files, **kw))

    def zaloguj(self, login, pw, totp_secret=None):
        self.get("/logowanie")
        r = self.post("/logowanie", {"username": login, "password": pw})
        if totp_secret and "/logowanie/kod" in str(r.url):
            from app import totp
            import time
            r = self.post("/logowanie/kod", {"code": totp.code_at(totp_secret, int(time.time()) // 30)})
        return r


class Firma:
    """Uruchomiony program z fikcyjną firmą. Pola: s (serwer), wl (przeglądarka właściciela), z (znaczniki),
    konta {nazwa: (login, hasło)}, ids (numery rekordów)."""

    def __init__(self, dane, host="127.0.0.1", env=None):
        self.dane = Path(dane)
        self.host = host
        self.env = env
        self.klient_host = "127.0.0.1"
        if ADRES_LAN and adres_lan():
            self.host, self.klient_host = "0.0.0.0", adres_lan()
        self.z = {k: znacznik(k) for k in ("firma", "polisa", "polisa_nr", "ac", "koszt_opis", "notatka", "zwolnienie",
                                           "urlop", "zalacznik", "zalacznik_nazwa", "zdjecie", "smtp", "token", "bramka",
                                           "podatek", "udt", "usterka", "przeglad")}
        self.z["koszt"] = str(70000 + secrets.randbelow(9000)) + ".37"
        self.konta, self.ids = {}, {}

    # ------------------------------------------------------------ budowa
    def __enter__(self):
        if TRYB_HTTPS:
            import subprocess
            import sys
            from pomoc import PAKIET, PYTHON
            HTTPS["port"] = wolny_port()
            self.dane.mkdir(parents=True, exist_ok=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith("NIEZAPOMINAJKA_")}
            subprocess.run([PYTHON, "run.py", "--dane", str(self.dane), "--host", self.host, "--https", "wlacz",
                            "--port-https", str(HTTPS["port"])], cwd=PAKIET, env=env, check=True, capture_output=True)
            HTTPS["ca"] = self.dane / "https" / "urzad.crt"
        self.s = Serwer(self.dane, env=self.env, host=self.host).__enter__()
        try:
            self._buduj()
        except BaseException:
            self.s.__exit__()
            raise
        return self

    def __exit__(self, *exc):
        self.s.__exit__()

    def nowa(self, **kw):
        kw.setdefault("host", self.klient_host)
        return Przegladarka(self.s.port, **kw)

    def _kod_instalacyjny(self):
        p = self.dane / "kod-instalacyjny.txt"
        if p.exists():
            m = re.search(r"([A-Z0-9]{4}(?:-[A-Z0-9]{4}){2,})", p.read_text(encoding="utf-8"))
            return m[1] if m else ""
        return ""

    def _buduj(self):
        z = self.z
        wl = self.wl = self.nowa()
        self.konta["wlasciciel"] = ("wlasciciel", haslo())
        wl.get("/kreator")
        wl.post("/kreator/firma", {"company_name": z["firma"], "remind_days": "30", "urgent_days": "7",
                                    "install_code": self._kod_instalacyjny()})
        login, pw = self.konta["wlasciciel"]
        wl.post("/kreator/wlasciciel", {"full_name": "Wanda Właścicielka", "username": login, "email": "wlasciciel@example.invalid",
                                         "phone": "111111111", "password": pw, "password2": pw})
        r = wl.post("/kreator/zakoncz", {"saved": "1"})
        assert "Wyloguj" in r.text, "kreator nie zakończył się"
        self.potw = {"confirm_password": pw}
        # Pracownicy (fikcyjni)
        ludzie = [("Jan", "Kierowca"), ("Olek", "Operator"), ("Marek", "Mechanik"), ("Ewa", "Kadrowa"), ("Anna", "Polisowa"),
                  ("Zenon", "Wyłączony")]
        for i, (imie, nazw) in enumerate(ludzie):
            wl.post("/m/employees/nowy", {"first_name": imie, "last_name": nazw, "phone": f"11111111{i + 1}",
                                           "email": f"{imie.lower()}@example.invalid", "notify_channel": "none",
                                           "private_notes": z["notatka"] if imie == "Jan" else ""})
        emp = {r[1]: r[0] for r in self.s.q("select id, last_name from employees")}
        self.ids["emp"] = emp
        wl.post("/m/vehicles/nowy", {"registration": "TST 11111", "name": "Bus testowy", "responsible_employee_id": emp["Kierowca"]})
        wl.post("/m/vehicles/nowy", {"registration": "TST 22222", "name": "Osobówka testowa"})
        wl.post("/m/machines/nowy", {"name": "Wózek widłowy testowy", "inventory_number": "INW-1", "responsible_employee_id": emp["Operator"]})
        wl.post("/m/machines/nowy", {"name": "Tokarka testowa", "inventory_number": "INW-2"})
        v = {r[1]: r[0] for r in self.s.q("select id, registration from vehicles")}
        m = {r[1]: r[0] for r in self.s.q("select id, inventory_number from machines")}
        self.ids.update(v1=v["TST 11111"], v2=v["TST 22222"], m1=m["INW-1"], m2=m["INW-2"])
        dz = "2027-01-15"

        def termin(modul, obiekt, rodzaj, uwagi="", nr="", kwota="", odp=""):
            wl.post("/terminy/nowy", {"module": modul, "object_id": obiekt or "", "category": rodzaj, "due_date": dz,
                                       "notes": uwagi, "document_number": nr, "amount": kwota,
                                       "responsible_employee_id": odp})
            return self.s.q("select max(id) from terms")[0][0]
        self.ids["oc"] = termin("vehicles", self.ids["v1"], "Ubezpieczenie OC", z["polisa"], z["polisa_nr"], "1234.56",
                                emp["Polisowa"])
        self.ids["ac"] = termin("vehicles", self.ids["v2"], "Ubezpieczenie AC", z["ac"])
        self.ids["przeglad"] = termin("vehicles", self.ids["v1"], "Przegląd techniczny", z["przeglad"], odp=emp["Mechanik"])
        self.ids["udt"] = termin("machines", self.ids["m1"], "Badanie UDT", z["udt"])
        self.ids["podatek"] = termin("company", None, "Podatek", z["podatek"])
        self.ids["badania_jan"] = termin("employees", emp["Kierowca"], "Badania lekarskie okresowe", "", odp=emp["Kierowca"])
        # Załącznik do polisy (znacznik w treści i nazwie)
        wl.post("/zalaczniki", {"module": "vehicles", "term_id": self.ids["oc"], "back": "/"},
                files={"files": (f"{z['zalacznik_nazwa']}.txt", z["zalacznik"].encode(), "text/plain")})
        self.ids["zal_oc"] = self.s.q("select max(id) from attachments")[0][0]
        # Historia serwisowa z kosztem
        wl.post(f"/m/vehicles/{self.ids['v1']}/historia/nowy", {"h_done_on": "2026-12-01", "h_kind": "naprawa",
                                                               "h_description": "Wymiana klocków", "h_cost": z["koszt"],
                                                               "h_contractor": "Warsztat testowy"})
        # Urlopy: zwolnienie lekarskie Marka, urlop Anny
        wl.post("/urlopy/nowy", {"employee_id": emp["Mechanik"], "kind": "zwolnienie", "days": "2026-12-14,2026-12-15",
                                 "note": z["zwolnienie"]})
        wl.post("/urlopy/nowy", {"employee_id": emp["Polisowa"], "kind": "wypoczynkowy", "days": "2027-02-01,2027-02-02",
                                 "note": z["urlop"]})
        # Sekrety powiadomień
        wl.post("/panel/powiadomienia", {"notify_hour": "7", "notify_repeat_days": "7", "smtp_host": "127.0.0.1",
                                          "smtp_port": "2525", "smtp_security": "none", "smtp_user": "test",
                                          "smtp_password": z["smtp"], "smtp_from": "nadawca@example.invalid",
                                          "sms_provider": "smsapi", "smsapi_token": z["token"], "android_mode": "local",
                                          "android_password": z["bramka"]})
        # Konta: (nazwa, pracownik, uprawnienia modułów, pola 1.2.0)
        cat = {(r[1], r[2]): r[0] for r in self.s.q("select id, module, name from categories")}
        self.cat = cat

        def poziomy(modul, domyslny, wyjatki):
            out = {}
            for (mm, nazwa), cid in cat.items():
                if mm == modul:
                    out[f"c_{cid}"] = str(wyjatki.get(nazwa, domyslny))
            return out
        konta = [
            ("kierowca", "Kierowca", {}, {}),
            ("operator", "Operator", {}, {}),
            ("mechanik", "Mechanik", {"p_vehicles_view": "1", "p_vehicles_edit": "1", "p_vehicles_add": "1"},
             {**poziomy("vehicles", 0, {"Przegląd techniczny": 2, "Serwis okresowy": 2, "Wymiana opon": 2}),
              "s_costs_vehicles": "0"}),
            ("kadrowa", "Kadrowa", {"p_employees_view": "1"},
             {**poziomy("employees", 1, {}), "s_export": "2", "s_private_notes": "0", "s_sick": "0", "s_leaves": "0",
              "s_limits": "0"}),
            ("polisowa", "Polisowa", {"p_vehicles_view": "1"},
             {**poziomy("vehicles", 0, {"Przegląd techniczny": 1}), "s_costs_vehicles": "0"}),
            ("wylaczony", "Wyłączony", {"p_vehicles_view": "1", "p_vehicles_edit": "1"}, poziomy("vehicles", 2, {})),
        ]
        for nazwa, nazwisko, p, extra in konta:
            dane = {"username": nazwa, "full_name": nazwa.title(), "role": "user", "active": "1",
                    "employee_id": emp[nazwisko], "notify_channel": "none", **p, **extra, **self.potw}
            r = wl.post("/panel/uzytkownicy/nowy", dane)
            tymczasowe = re.search(r'id="code">([^<]+)<', r.text)[1].strip()
            pw = haslo()
            k = self.nowa()
            k.zaloguj(nazwa, tymczasowe)
            k.post("/zmien-haslo", {"current": tymczasowe, "password": pw, "password2": pw})
            k.post("/wyloguj")
            self.konta[nazwa] = (nazwa, pw)
        uid = self.s.q("select id from users where username='wylaczony'")[0][0]
        u = dict(zip(("username", "full_name", "email", "phone"), self.s.q(
            "select username, full_name, coalesce(email,''), coalesce(phone,'') from users where id=?", uid)[0]))
        wl.post(f"/panel/uzytkownicy/{uid}", {**u, "role": "user", "employee_id": emp["Wyłączony"], **self.potw})
        # Zgłoszenie usterki kierowcy (1.2.0) ze zdjęciem
        k = self.zalogowany("kierowca")
        k.get(f"/m/vehicles/{self.ids['v1']}")
        k.post(f"/m/vehicles/{self.ids['v1']}/usterka", {"description": z["usterka"], "meter": "123456"},
               files={"photo": ("usterka.png", png_ze_znacznikiem(z["zdjecie"]), "image/png")})
        # Kalendarz mechanika
        k = self.zalogowany("mechanik")
        k.get("/profil")
        k.post("/profil/kalendarz")
        tok = self.s.q("select calendar_token from users where username='mechanik'")[0][0] or ""
        r = k.get("/profil")
        m = re.search(r"/kalendarz/([A-Za-z0-9_-]{20,})\.ics", r.text)
        self.ids["kal_mechanik"] = m[1] if m else tok

    def zalogowany(self, nazwa, **kw):
        k = self.nowa(**kw)
        login, pw = self.konta[nazwa]
        r = k.zaloguj(login, pw)
        assert "Wyloguj" in r.text, f"logowanie {nazwa}"
        return k


def trasy(dane):
    """Lista tras programu (metoda, ścieżka) odczytana z aplikacji."""
    import os
    import subprocess
    import sys
    kod = ("from app.main import app\n"
           "for r in app.routes:\n"
           "    for m in sorted(getattr(r, 'methods', None) or ['GET']):\n"
           "        print(m, r.path)\n")
    out = subprocess.run([sys.executable, "-c", kod], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "NIEZAPOMINAJKA_DANE": str(dane)}, check=True).stdout
    return sorted({tuple(x.split(" ", 1)) for x in out.splitlines() if " " in x})


def b64(s):
    return base64.b64encode(s.encode()).decode()
