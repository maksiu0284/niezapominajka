"""Zmiany z wersji 1.1.2: poprawki z listy błędów i audytu."""
from app.db import SCHEMA_VERSION as db_wersja
import datetime as dt
import io
import os
import re
import sqlite3
import subprocess
import sys
import zipfile

import pytest
from openpyxl import load_workbook

from pomoc import PW, ROOT, Klient, Serwer, baza

T = dt.date.today().isoformat()


@pytest.fixture
def prog(tmp_path):
    with Serwer(baza("1.1.0", tmp_path / "dane")) as s:
        yield s, Klient(s, "szef")
        assert "Traceback" not in s.tekst()


def w_folderze(dane, kod, **env):
    """Uruchamia kod z modułami programu na osobnym folderze danych."""
    r = subprocess.run([sys.executable, "-c", kod], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8", "NIEZAPOMINAJKA_DANE": str(dane), **env})
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


# ---------------------------------------------------------------- start, wersja, sesje

def test_starsza_baza_bez_polskiej_konsoli(tmp_path):
    dane = baza("1.0.2", tmp_path / "dane")
    r = subprocess.run([sys.executable, "run.py", "--wersja"], cwd=ROOT, capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert r.returncode == 0, r.stderr
    kod = ("import sys; sys.argv=['run.py','--wersja']\nimport run\ntry: run.main()\nexcept SystemExit: pass\n"
           "from app import db; db.init(); print('zażółć → ok')")
    r = subprocess.run([sys.executable, "-c", kod], cwd=ROOT, capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252", "NIEZAPOMINAJKA_DANE": str(dane)})
    assert r.returncode == 0, r.stderr
    assert sqlite3.connect(dane / "niezapominajka.db").execute("pragma user_version").fetchone() == (db_wersja,)


def test_baza_z_nowszej_wersji(tmp_path):
    dane = baza("1.1.0", tmp_path / "dane")
    con = sqlite3.connect(dane / "niezapominajka.db")
    con.execute("pragma user_version=999")
    con.commit(); con.close()
    przed = (dane / "niezapominajka.db").read_bytes()
    r = subprocess.run([sys.executable, "run.py", "--serwer", "--port", "0", "--dane", str(dane)], cwd=ROOT,
                       capture_output=True, timeout=60, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 3 and "nowsz" in (r.stdout + r.stderr).decode("utf-8")
    assert (dane / "niezapominajka.db").read_bytes() == przed
    assert not list(dane.glob("kopie/*.zip"))


def test_sesje(tmp_path):
    dane = baza("1.1.0", tmp_path / "dane")
    with Serwer(dane) as s:
        c = Klient(s, "szef")
        ciastka = c.c.cookies
        c.post("/panel/kopie", {"action": "create"})
        kopia = max((dane / "kopie").glob("*.zip"), key=lambda p: p.stat().st_mtime)
        with zipfile.ZipFile(kopia) as z:
            (tmp_path / "k.db").write_bytes(z.read("niezapominajka.db"))
        assert sqlite3.connect(tmp_path / "k.db").execute("select count(*) from sessions").fetchone() == (0,)
        assert s.q("select count(*) from sessions")[0][0] >= 1
        assert not list((dane / "kopie").glob(".tmp*"))
    with Serwer(dane) as s:  # ta sama wersja: sesja zostaje
        c = Klient(s); c.c.cookies = ciastka
        assert "Wyloguj" in c.get("/").text
        s.q("update settings set value='1.1.1' where key='program_version'")
    with Serwer(dane) as s:  # inna wersja: trzeba się zalogować
        c = Klient(s); c.c.cookies = ciastka
        assert "Wyloguj" not in c.get("/").text
        Klient(s, "szef")


# ---------------------------------------------------------------- import

def wzor(c, pracownicy=(), pojazdy=(), maszyny=(), terminy=()):
    wb = load_workbook(io.BytesIO(c.get("/panel/import/wzor.xlsx").content))
    for nazwa, wiersze in (("Pracownicy", pracownicy), ("Pojazdy", pojazdy), ("Maszyny", maszyny), ("Terminy", terminy)):
        ws = wb[nazwa]
        kol = {str(x.value).rstrip(" *").lower(): x.column for x in ws[1] if x.value}
        if ws.max_row > 1:
            ws.delete_rows(2, ws.max_row)
        for i, w in enumerate(wiersze, 2):
            for k, v in w.items():
                ws.cell(i, kol[k.lower()], v)
    out = io.BytesIO(); wb.save(out)
    return out.getvalue()


def wgraj(c, plik):
    return c.post("/panel/import", files={"file": ("dane.xlsx", plik)}).text


def zatwierdz(c, html, **dane):
    tok = re.search(r'name="token" value="([^"]+)"', html)
    assert tok, re.sub(r"<[^>]+>", " ", html)[-3000:]
    return c.post("/panel/import/zatwierdz", {"token": tok[1], **dane}).text


def os_(imie, nazwisko, **k):
    return {"Imię": imie, "Nazwisko": nazwisko, **k}


KOL = {"module": "Moduł", "object": "Dotyczy", "category": "Rodzaj sprawy", "due_date": "Termin", "amount": "Kwota"}
POJ = {"name": "Nazwa / oznaczenie", "registration": "Numer rejestracyjny"}


def termin(modul, kto, rodzaj="Inne", kwota=None):
    return {KOL["module"]: modul, KOL["object"]: kto, KOL["category"]: rodzaj, KOL["due_date"]: dt.date(2030, 5, 6), KOL["amount"]: kwota}


def test_import_istniejacych(prog):
    s, c = prog
    rej = s.q("select registration from vehicles where id=1")[0][0]
    prac = s.q("select count(*) from employees")[0][0]
    plik = wzor(c, [os_("jan", "PRZYKŁADOWY", Stanowisko="Inne"), os_("Nowa", "Osoba")], [{POJ["name"]: "Auto", POJ["registration"]: rej}],
                [], [termin("Pracownicy", "Jan Przykładowy"), termin("Pojazdy", rej.lower()), termin("Sprawy firmy", "")])
    html = wgraj(c, plik)
    assert 'name="dodaj"' in html and "Pominięte" in html
    zatwierdz(c, html)
    assert s.q("select count(*) from employees") == [(prac + 1,)]
    assert s.q("select position from employees where id=1") == [("Mechanik",)]
    assert s.q("select module,object_id from terms where due_date='2030-05-06' order by module") == [
        ("company", None), ("employees", 1), ("vehicles", 1)]
    # Drugi raz ten sam plik: nic nowego, więc nic się nie zapisuje.
    html = wgraj(c, plik)
    assert "Nie ma nic nowego" in html
    assert "wszystko z tego pliku" in zatwierdz(c, html)
    assert s.q("select count(*) from terms where due_date='2030-05-06'") == [(3,)]


def test_import_nowa_osoba_o_tym_samym_nazwisku(prog):
    s, c = prog
    html = wgraj(c, wzor(c, [os_("Jan", "Przykładowy")], terminy=[termin("Pracownicy", "Jan Przykładowy")]))
    zatwierdz(c, html, dodaj="2")
    nowy = s.q("select max(id) from employees where last_name='Przykładowy'")[0][0]
    assert nowy > 1
    assert s.q("select object_id,responsible_employee_id from terms where due_date='2030-05-06'") == [(nowy, nowy)]


def test_import_bledy(prog):
    s, c = prog
    ile = lambda: s.q("select (select count(*) from employees),(select count(*) from terms)")
    przed = ile()
    for kwota in ("inf", "nan", "1e400", "1e20"):
        html = wgraj(c, wzor(c, terminy=[termin("Sprawy firmy", "", kwota=kwota)]))
        assert "Kwota musi być liczbą" in html and 'name="token"' not in html
    html = wgraj(c, wzor(c, [os_("A", "Pierwszy", Przełożony="B Drugi"), os_("B", "Drugi", Przełożony="A Pierwszy")]))
    assert "tworzą pętlę" in html and 'name="token"' not in html
    # Kopia się nie udaje (folder kopii zastąpiony plikiem): import przerwany.
    html = wgraj(c, wzor(c, [os_("Nowa", "Osoba")]))
    kopie = s.dane / "kopie"
    kopie.rename(s.dane / "kopie-x"); kopie.write_text("x")
    assert "Import przerwano" in zatwierdz(c, html)
    kopie.unlink(); (s.dane / "kopie-x").rename(kopie)
    assert ile() == przed


# ---------------------------------------------------------------- powiadomienia, adres, HTTPS

def test_zestawienie_raz_dziennie(tmp_path):
    wynik = w_folderze(baza("1.1.0", tmp_path / "dane"), """
from app import db, notify, services as svc
db.init()
db.execute("UPDATE users SET notify_channel='email', email='szef@example.com' WHERE username='szef'")
db.execute("INSERT INTO terms(module,category,due_date,status,created_at,updated_at) VALUES('company','Inne','2020-01-01','open','x','x')")
for k,v in dict(notify_enabled='1', smtp_host='x', smtp_from='a@example.com', smtp_user='a', smtp_password='b').items(): db.set_setting(k,v)
wyslane=[]
notify.send_email=lambda *a,**k: wyslane.append(a)
a=notify.run_daily('manual'); b=notify.run_daily('manual')
print(a, b, len(wyslane))
assert a['sent']>=1 and b['sent']==0 and b['repeated']>=1 and len(wyslane)==a['sent']
""")
    assert "repeated" in wynik


def test_https(prog, tmp_path):
    """Od 1.2.0 własny certyfikat podaje się w Panel → HTTPS; wadliwe pliki nie są zapisywane."""
    s, c = prog
    zly = tmp_path / "zly.pem"; zly.write_text("to nie certyfikat")
    c.get("/panel/https")
    dane = {"https_cert": str(zly), "https_key": str(zly), "https_port": "18999", "confirm_password": PW}
    html = c.post("/panel/https/wlasny", dane).text
    assert s.q("select value from settings where key='https_cert'") in ([], [("",)])
    assert s.q("select value from settings where key='https_mode'") in ([], [("off",)])
    assert "certyfikat" in html.lower() or "dwuetapowego" in html
    # dostęp zdalny nie zmienia już plików certyfikatu
    c.get("/panel/dostep-zdalny")
    c.post("/panel/dostep-zdalny", {"remote_mode": "off", "public_url": "", "https_cert": str(zly), "https_key": str(zly)})
    assert s.q("select value from settings where key='https_cert'") in ([], [("",)])


def test_https_dziala_i_ostrzega(tmp_path):
    """Własny certyfikat z wcześniejszej wersji, którego już nie ma: program NIE wraca po cichu do HTTP dla sieci."""
    dane = baza("1.1.0", tmp_path / "dane")
    wynik = w_folderze(dane, """
from app import db, services as svc
db.init()
print(svc.tls_files({'https_cert':'','https_key':''}))
assert svc.tls_files({'https_cert':'/brak/a.pem','https_key':'/brak/b.pem'})[2]
assert not svc.tls_files({})[2]
assert svc.lan_url().startswith('http://')
db.set_setting('https_cert','/brak/a.pem'); db.set_setting('https_key','/brak/b.pem')
db.set_setting('https_mode','manual'); db.set_setting('https_require','1')
""")
    assert wynik
    with Serwer(dane) as s:
        assert "HTTPS nie działa" in Klient(s, "szef").get("/").text


# ---------------------------------------------------------------- karty, dziennik, urlopy

def test_petla_przelozonych_i_usuwanie(prog):
    s, c = prog
    s.q("update employees set supervisor_id=1 where id=2")
    s.q("update employees set supervisor_id=2 where id=3")
    osoba = {"first_name": "Jan", "last_name": "Przykładowy"}
    r = c.post("/m/employees/1/edycja", {**osoba, "supervisor_id": "3"})
    assert "podlega pośrednio" in r.text and s.q("select supervisor_id from employees where id=1") == [(None,)]
    s.q("update employees set supervisor_id=3 where id=1")  # pętla ze starszej wersji nie zawiesza programu
    c.post("/m/employees/1/edycja", {**osoba, "supervisor_id": ""})
    assert s.q("select supervisor_id from employees where id=1") == [(None,)]
    for i in range(8):
        s.q("insert into terms(module,object_id,category,due_date,status,done_date,created_at,updated_at) values('vehicles',1,'Inne',?,'done',?,?,?)", T, T, T, T)
    ile = s.q("select count(*) from terms where module='vehicles' and object_id=1")[0][0]
    wpisy = s.q("select count(*) from service_history where module='vehicles' and object_id=1")[0][0]
    html = c.get("/m/vehicles/1").text
    assert f"wszystkimi terminami ({ile}), wpisami historii ({wpisy}) i plikami" in html


def test_dziennik_po_polsku(prog):
    s, c = prog
    c.get("/profil")
    tid = s.q("select id from terms where status='open' limit 1")
    if not tid:
        s.q("insert into terms(module,category,due_date,status,created_at,updated_at) values('company','Inne',?,'open',?,?)", T, T, T)
        tid = s.q("select id from terms where status='open' limit 1")
    r = c.c.post("/api/powiadomienie", json={"csrf": c.tok, "term_id": tid[0][0], "channel": "sms", "mode": "copy",
                                              "recipient": "", "address": "", "text": "Treść"})
    assert r.status_code == 200, r.text
    assert "Skopiowano treść" in s.q("select description from audit_log order by id desc limit 1")[0][0]
    c.post("/panel/uzytkownicy/nowy", {"username": "ewa", "full_name": "Ewa Testowa", "role": "user", "active": "1"})
    html = c.get("/panel/dziennik").text
    assert "Rola" in html and "użytkownik" in html
    for klucz in ("must_change_password", "full_name", "notify_channel", "is_primary"):
        assert klucz not in html
    csv = c.get("/panel/dziennik.csv").content.decode("utf-8-sig")
    assert "Skopiowano treść" in csv and "must_change_password" not in csv


def test_dziennik_zna_wszystkie_pola(tmp_path):
    w_folderze(baza("1.1.0", tmp_path / "dane"), """
from app import config, db, main
c = db.connect(); brak=set()
for t in ('users','terms','employees','vehicles','machines','attachments','service_history','leaves','employee_equipment','employee_qualifications','categories','custom_fields'):
    kol=[r[1] for r in c.execute(f'pragma table_info({t})')]
    m = t if t in config.MODULES else None
    pola={f['name'] for f in config.MODULES[m]['fields']} if m else set()
    brak |= {(t,k) for k in kol if k not in main.AUDIT_LABELS and k not in main.CHANGE_LABELS and k not in pola}
brak |= {('settings',k) for k in config.DEFAULT_SETTINGS if k not in main.AUDIT_LABELS and k not in main.CHANGE_LABELS}
brak -= {('users',k) for k in ('password_hash','recovery_hash','session_version','failed_attempts','locked_until','totp_last')}
assert not brak, brak
""")


def test_kreator_zero(tmp_path):
    (tmp_path / "dane").mkdir()
    with Serwer(tmp_path / "dane") as s:
        c = Klient(s)
        pole = lambda h, n: re.search(rf'name="{n}"[^>]*value="([^"]*)"', h)[1]
        html = c.get("/kreator").text
        assert (pole(html, "remind_days"), pole(html, "urgent_days")) == ("30", "7")
        # 0 dni przypomnienia jest poza zakresem 1–365: ma być błąd, a nie cicha zamiana na 30.
        kod = re.search(r"[A-Z0-9]{4}(?:-[A-Z0-9]{4}){2,}", (tmp_path / "dane" / "kod-instalacyjny.txt").read_text())[0]
        html = c.post("/kreator/firma", {"company_name": "Firma Testowa", "remind_days": "0", "urgent_days": "0",
                                         "install_code": kod}).text
        assert "1–365" in html and (pole(html, "remind_days"), pole(html, "urgent_days")) == ("0", "0")
        c.post("/kreator/firma", {"company_name": "Firma Testowa", "remind_days": "14", "urgent_days": "0", "install_code": kod})
        c.post("/kreator/wlasciciel", {"full_name": "Jan Testowy", "username": "szef", "password": PW, "password2": PW})
        assert s.q("select key,value from settings where key in ('remind_days','urgent_days') order by key") == [
            ("remind_days", "14"), ("urgent_days", "0")]


def test_urlopy(prog):
    s, c = prog
    html = c.get("/urlopy").text
    assert "/eksport/urlopy.csv?rok=" in html
    assert c.get(f"/eksport/urlopy.csv?rok={T[:4]}").status_code == 200


def test_liczniki_i_liczba_zapytan(tmp_path):
    """Liczniki wszystkich osób naraz są takie same jak liczone pojedynczo, a zapytań nie przybywa z liczbą osób."""
    w_folderze(baza("1.1.0", tmp_path / "dane"), """
import random, sqlite3
from datetime import date, timedelta
from app import config, db, leave
db.init()
random.seed(5); rok=date.today().year
emps=[r['id'] for r in db.query('SELECT id FROM employees')]
kinds=list(config.LEAVE_KINDS)
kol=[r['name'] for r in db.query('PRAGMA table_info(leaves)')]
with db.tx() as c:
    c.execute('DELETE FROM leave_days'); c.execute('DELETE FROM leaves'); c.execute('DELETE FROM leave_limits')
    for e in emps:
        for y in range(rok-2,rok+2):
            if random.random()<.7:
                c.execute('INSERT INTO leave_limits(employee_id,year,days,on_demand,carry_over) VALUES(?,?,?,?,?)',(e,y,random.choice([20,26]),4,random.choice([None,None,3])))
        for i in range(12):
            d=date(rok-2,1,2)+timedelta(days=90*i+e)
            dane={'employee_id':e,'kind':random.choice(kinds),'created_at':'x','updated_at':'x','date_from':str(d),'date_to':str(d)}
            dane={k:v for k,v in dane.items() if k in kol}
            cur=c.execute(f"INSERT INTO leaves({','.join(dane)}) VALUES({','.join('?'*len(dane))})",list(dane.values()))
            for k in range(3): c.execute('INSERT INTO leave_days(leave_id,employee_id,day) VALUES(?,?,?)',(cur.lastrowid,e,str(d+timedelta(days=k))))
n=[0]; q=db.query
def licz(*a,**k): n[0]+=1; return q(*a,**k)
db.query=licz
for cf in (True,False):
    n[0]=0; f=leave.balances(cf); razem={(e,y):f(e,y) for e in emps for y in range(rok-2,rok+2)}
    assert n[0]==2
    assert all(leave.balance(e,y,cf)==v for (e,y),v in razem.items())
    v=[x for x in razem.values() if x['used']]; assert v
    for x in razem.values(): assert x['left']==x['days']+x['carry']-x['used']-x['planned']
""")


# ---------------------------------------------------------------- skrypty serwera Linux

@pytest.mark.skipif(sys.platform == "win32", reason="skrypty Linuksa")
def test_port_w_instalatorze(tmp_path):
    """Skrypty na atrapach systemctl i ufw, ze ścieżkami przeniesionymi do folderu testu."""
    linux = ROOT / "packaging" / "linux"
    k = tmp_path / "paczka"; b = tmp_path / "bin"; r = tmp_path / "root"
    for d in (k / "python", k / "app", b, r / "etc/systemd/system", r / "opt", r / "var/lib", r / "usr/local/bin"):
        d.mkdir(parents=True)
    for n in ("install.sh", "uninstall.sh", "niezapominajka.service", "niezapominajka-https"):
        t = (linux / n).read_text(encoding="utf-8")
        for p in ("/etc/systemd", "/opt/niezapominajka", "/var/lib/niezapominajka", "/usr/local/bin"):
            t = t.replace(p, str(r) + p)
        (k / n).write_text(t, encoding="utf-8")
    atrapy = {"systemctl": "exit 0", "useradd": "exit 0", "chown": "exit 0", "sleep": "exit 0", "hostname": "echo 10.0.0.1",
              "id": "[ \"$1\" = -u ] && echo 0; exit 0",
              "ufw": f"echo \"$*\" >> {tmp_path}/ufw.log\n[ \"$2\" = numbered ] && printf '[ 1] 8443/tcp   ALLOW IN   192.168.0.0/16   # Niezapominajka HTTPS\\n[ 2] 9443/tcp   ALLOW IN   Anywhere\\n' && exit 0\n[ \"$1\" = status ] && printf 'Status: active\\n8123/tcp   ALLOW   Anywhere   # Niezapominajka\\n9000/tcp   ALLOW   Anywhere\\n'; exit 0"}
    for n, t in atrapy.items():
        (b / n).write_text("#!/bin/sh\n" + t + "\n"); (b / n).chmod(0o755)
    env = {**os.environ, "PATH": f"{b}:{os.environ['PATH']}"}
    unit = r / "etc/systemd/system/niezapominajka.service"

    def run(n, *a, kod=0):
        x = subprocess.run(["bash", str(k / n), *a], env=env, capture_output=True, text=True)
        assert x.returncode == kod, x.stdout + x.stderr
        return x.stdout

    run("install.sh"); assert "NIEZAPOMINAJKA_PORT=8000\n" in unit.read_text()
    run("install.sh", "--port", "8123"); assert "NIEZAPOMINAJKA_PORT=8123\n" in unit.read_text()
    run("install.sh"); assert "NIEZAPOMINAJKA_PORT=8123\n" in unit.read_text()
    assert "RestartPreventExitStatus=3" in unit.read_text()
    run("install.sh", "--port", "abc", kod=1)
    run("uninstall.sh")
    log = (tmp_path / "ufw.log").read_text()
    assert "delete allow 8123/tcp" in log and "9000" not in log and not unit.exists()
    assert not (r / "usr/local/bin/niezapominajka-https").exists()
    assert "--force delete 1" in log and "delete 2" not in log


def test_wylaczenie_tailscale_nie_rusza_innych_uslug(tmp_path):
    w_folderze(baza("1.1.0", tmp_path / "dane"), """
import json
from app import config, main, extra
def stan(*cele): return 0, json.dumps({'Web': {'pc.example.ts.net:443': {'Handlers': {f'/{i}': {'Proxy': c} for i, c in enumerate(cele)}}}})
P=config.PORT
for odp, wynik in ((stan(f'http://127.0.0.1:{P}'),True),(stan(f'https+insecure://127.0.0.1:{P}'),True),
                   (stan('http://127.0.0.1:3000'),False),(stan(f'http://127.0.0.1:{P}','http://127.0.0.1:3000'),False),
                   ((0,'{}'),None),((1,'blad'),None)):
    extra._run=lambda *a,**k: odp
    assert extra._ts_serves_us('tailscale') is wynik, odp
""")
