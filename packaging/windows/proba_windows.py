"""Próba instalatora na maszynie Windows w GitHub Actions (dane wyłącznie fikcyjne):
instalacja 1.1.2 z bazą testową, aktualizacja do nowej wersji z zachowaniem danych, uruchomienie, logowanie,
HTTPS w sieci lokalnej, odinstalowanie (program i reguły zapory usunięte, dane zostają).

Użycie: python packaging/windows/proba_windows.py NOWY-instalator.exe STARY-1.1.2-instalator.exe
Uruchamiać tylko na jednorazowej maszynie testowej – zmienia %ProgramData%\\Niezapominajka.
"""
import hashlib
import http.cookiejar
import os
import re
import socket
import sqlite3
import ssl
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOWY, STARY = (str(Path(p).resolve()) for p in sys.argv[1:3])
# Domyślny folder instalatora (Program Files) – tylko wtedy program trzyma dane w %ProgramData%.
DEST = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Niezapominajka"
EXE = DEST / "Niezapominajka.exe"
DANE = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Niezapominajka"
PW = "Tajne#Haslo2026x"  # fikcyjne konto „szef” z testy/baza-1.1.2.sql
WERSJA = re.search(r'^APP_VERSION = "(.+)"$', (ROOT / "app/config.py").read_text(encoding="utf-8"), re.M)[1]


def znacznik_statycznych(katalog, wersja):
    """Jak znacznik_statycznych w app/main.py (ASSET_V): wersja i zawartość plików statycznych."""
    h = hashlib.sha256(f"niezapominajka-statyczne:{wersja}".encode())
    for p in sorted(x for x in Path(katalog).rglob("*") if x.is_file() and "__pycache__" not in x.parts):
        h.update(p.relative_to(katalog).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:10]


def krok(opis):
    print(f"== {opis}", flush=True)


def zabij():
    subprocess.run(["taskkill", "/IM", "Niezapominajka.exe", "/T", "/F"], capture_output=True)
    time.sleep(2)


def instaluj(exe):
    p = subprocess.run([exe, "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/TASKS=firewall"])
    if p.returncode:
        raise SystemExit(f"Instalacja {exe}: kod {p.returncode}")
    zabij()  # instalator może uruchomić program


def wolny_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def uruchom(port, *extra):
    p = subprocess.Popen([str(EXE), "--serwer", "--bez-przegladarki", "--host", "127.0.0.1", "--port", str(port), *extra])
    for _ in range(240):
        if p.poll() is not None:
            raise SystemExit(f"Program zakończył pracę: {p.returncode}")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/logowanie", timeout=3).read()
            return p
        except OSError:
            time.sleep(.5)
    raise SystemExit("Program nie odpowiada")


def zatrzymaj(p):
    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    p.wait(30)
    time.sleep(1)


def zaloguj(base, ctx=None):
    jar = http.cookiejar.CookieJar()
    handlers = [urllib.request.HTTPCookieProcessor(jar)]
    if ctx:
        handlers.append(urllib.request.HTTPSHandler(context=ctx))
    op = urllib.request.build_opener(*handlers)
    html = op.open(base + "/logowanie", timeout=10).read().decode("utf-8")
    csrf = re.search(r'name="csrf" value="([^"]+)"', html)[1]
    dane = urllib.parse.urlencode({"csrf": csrf, "username": "szef", "password": PW}).encode()
    html = op.open(base + "/logowanie", dane, timeout=20).read().decode("utf-8")
    if "Wyloguj" not in html:
        raise SystemExit(f"Logowanie przez {base} nie powiodło się")
    return op


def ile():
    with closing(sqlite3.connect(DANE / "niezapominajka.db")) as c:
        return [c.execute(f"select count(*) from {t}").fetchone()[0] for t in ("employees", "vehicles", "machines", "terms", "users")]


krok("Instalacja 1.1.2 i baza testowa 1.1.2")
instaluj(STARY)
DANE.mkdir(parents=True, exist_ok=True)
for f in DANE.glob("niezapominajka.db*"):
    f.unlink()
with closing(sqlite3.connect(DANE / "niezapominajka.db")) as c:
    c.executescript((ROOT / "testy/baza-1.1.2.sql").read_text(encoding="utf-8"))
przed = ile()
print("Dane przed aktualizacją:", przed)

krok(f"Aktualizacja do {WERSJA}")
instaluj(NOWY)
port = wolny_port()
p = uruchom(port)
try:
    znacznik = znacznik_statycznych(ROOT / "app" / "static", WERSJA)  # ASSET_V
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/sw.js", timeout=5) as r:
        if znacznik not in r.read().decode("utf-8"):
            raise SystemExit("Zainstalowana wersja nie jest " + WERSJA)
    zaloguj(f"http://127.0.0.1:{port}")
finally:
    zatrzymaj(p)
po = ile()
print("Dane po aktualizacji:", po)
if po != przed:
    raise SystemExit("Aktualizacja zmieniła liczbę rekordów")
print("Foldery obok danych:", [x.name for x in DANE.parent.glob("Niezapominajka*")])
if not list(DANE.rglob("*przed-1.2.0*")):
    raise SystemExit("Brak kopii „przed-1.2.0”")

krok("HTTPS w sieci lokalnej")
port_https = wolny_port()
r = subprocess.run([str(EXE), "--https", "wlacz", "--port-https", str(port_https)], capture_output=True, text=True, timeout=120)
print(r.stdout[-1500:], r.stderr[-1500:])
if r.returncode:
    raise SystemExit("--https wlacz: kod " + str(r.returncode))
ca = DANE / "https" / "urzad.crt"
ctx = ssl.create_default_context(cafile=str(ca))
port = wolny_port()
p = uruchom(port)
try:
    for _ in range(60):
        try:
            zaloguj(f"https://127.0.0.1:{port_https}", ctx)
            break
        except (OSError, ssl.SSLError):
            time.sleep(1)
    else:
        raise SystemExit("HTTPS nie odpowiada")
finally:
    zatrzymaj(p)
subprocess.run([str(EXE), "--wylacz-https"], capture_output=True, timeout=120)

krok("Odinstalowanie")
unins = sorted(DEST.glob("unins*.exe"))
if not unins:
    raise SystemExit("Brak programu odinstalowującego")
r = subprocess.run([str(unins[-1]), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"])
for _ in range(60):
    if not EXE.exists():
        break
    time.sleep(1)
if EXE.exists():
    raise SystemExit("Program nadal jest po odinstalowaniu")
for regula in ("Niezapominajka", "Niezapominajka HTTPS"):
    r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={regula}"], capture_output=True, text=True)
    if r.returncode == 0 and "Niezapominajka" in r.stdout:
        raise SystemExit(f"Reguła zapory „{regula}” została po odinstalowaniu")
if not (DANE / "niezapominajka.db").exists():
    raise SystemExit("Odinstalowanie usunęło dane – powinny zostać")
print("Próba Windows zakończona: instalacja, aktualizacja z 1.1.2, logowanie, HTTPS, odinstalowanie.")
