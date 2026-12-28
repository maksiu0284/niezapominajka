"""Próba gotowej paczki: pierwszy start, ponowny start i aktualizacja bazy 1.0.2 (dane fikcyjne).
Użycie: python packaging/proba_pakietu.py <program> [stałe argumenty...]"""
import hashlib
import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
WERSJA = re.search(r'^APP_VERSION = "(.+)"$', (ROOT / "app/config.py").read_text(encoding="utf-8"), re.M)[1]
def znacznik_statycznych(katalog, wersja):
    """Jak znacznik_statycznych w app/main.py (ASSET_V): wersja i zawartość plików statycznych."""
    h = hashlib.sha256(f"niezapominajka-statyczne:{wersja}".encode())
    for p in sorted(x for x in Path(katalog).rglob("*") if x.is_file() and "__pycache__" not in x.parts):
        h.update(p.relative_to(katalog).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:10]


ZNACZNIK = znacznik_statycznych(ROOT / "app" / "static", WERSJA)
CMD = [str(Path(sys.argv[1]).resolve()), *sys.argv[2:]]
WIN = os.name == "nt"


def stop(p):
    # Wersja jednoplikowa i AppImage mają proces potomny – zatrzymujemy całą grupę.
    if WIN:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    elif p.poll() is None:
        os.killpg(p.pid, signal.SIGTERM)
    try:
        p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill() if WIN else os.killpg(p.pid, signal.SIGKILL)
        p.wait(20)
    time.sleep(1)


def diagnoza(dane):
    """Koniec dziennika programu i lista plików – żeby nieudana próba na maszynie GitHub dała się zrozumieć."""
    out = []
    for f in (dane / "niezapominajka.log",):
        if f.exists():
            out.append(f"\n--- {f.name} ---\n" + f.read_text(encoding="utf-8", errors="replace")[-6000:])
    out.append("\n--- pliki danych ---\n" + "\n".join(str(x.relative_to(dane.parent)) for x in sorted(dane.parent.rglob("*"))[:60]))
    return "".join(out)


def start(dane, adres, tekst):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([*CMD, "--serwer", "--bez-przegladarki", "--host", "127.0.0.1", "--port", str(port), "--dane", str(dane)],
                         start_new_session=not WIN)
    try:
        for _ in range(180):
            if p.poll() is not None:
                raise SystemExit(f"Program zakończył pracę: {p.returncode}" + diagnoza(dane))
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{adres}", timeout=3) as r:
                    html = r.read().decode("utf-8")
                break
            except urllib.error.HTTPError as e:
                raise SystemExit(f"{adres}: błąd {e.code}")
            except OSError:
                time.sleep(.5)
        else:
            raise SystemExit("Program nie odpowiada" + diagnoza(dane))
        if tekst not in html:
            raise SystemExit(f"{adres}: brak tekstu „{tekst}”")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/sw.js", timeout=5) as r:
            # Od 1.2.0 numer wersji nie jest widoczny przed zalogowaniem – w sw.js jest tylko jej skrót.
            if WERSJA not in (sw := r.read().decode("utf-8")) and ZNACZNIK not in sw:
                raise SystemExit("Paczka zawiera inną wersję niż " + WERSJA)
    finally:
        stop(p)


def baza(dane):
    return closing(sqlite3.connect(dane / "niezapominajka.db"))


with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    nowe, stare = Path(tmp) / "nowe", Path(tmp) / "stare"
    nowe.mkdir()
    stare.mkdir()
    for _ in range(2):
        start(nowe, "/kreator", "Niezapominajka")
        with baza(nowe) as c:
            assert c.execute("pragma integrity_check").fetchone()[0] == "ok"
    with baza(stare) as c:
        c.executescript((ROOT / "testy/baza-1.0.2.sql").read_text(encoding="utf-8"))
        ile = lambda: [c.execute(f"select count(*) from {t}").fetchone()[0] for t in ("employees", "vehicles", "machines", "terms", "users")]
        przed = ile()
    for _ in range(2):
        start(stare, "/logowanie", "Niezapominajka")
    with baza(stare) as c:
        assert ile() == przed and przed[0] > 0, "liczba rekordów zmieniła się"
        assert c.execute("pragma user_version").fetchone()[0] >= 112
    assert len(list((stare / "kopie").glob(f"*przed-{WERSJA}*"))) == 1, "brak kopii sprzed aktualizacji"
sys.stdout.write(f"OK {WERSJA}: pierwszy start, ponowny start, aktualizacja z 1.0.2\n")
