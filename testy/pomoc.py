"""Pomocnicze: serwer testowy na osobnym folderze danych i prosty klient formularzy.
Testy nigdy nie używają prawdziwego folderu danych – każdy dostaje własny, tymczasowy."""
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
# Próba gotowej paczki: NIEZAPOMINAJKA_TEST_PAKIET=folder z run.py, NIEZAPOMINAJKA_TEST_PYTHON=jej Python
PAKIET = Path(os.environ.get("NIEZAPOMINAJKA_TEST_PAKIET") or ROOT)
PYTHON = os.environ.get("NIEZAPOMINAJKA_TEST_PYTHON") or sys.executable
PW = "Tajne#Haslo2026x"  # hasło fikcyjnego konta „szef” w bazach testowych


def baza(wersja, folder):
    """Folder danych z bazą utworzoną przez podaną, starszą wersję programu."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(folder / "niezapominajka.db")
    con.executescript((ROOT / "testy" / f"baza-{wersja}.sql").read_text(encoding="utf-8"))
    con.close()
    return folder


class Serwer:
    def __init__(self, dane, env=None, host="127.0.0.1"):
        self.dane = Path(dane)
        self.env = env or {}
        self.host = host
        self.log = self.dane.parent / (self.dane.name + "-serwer.log")

    def __enter__(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        for k in list(env):
            if k.startswith("NIEZAPOMINAJKA_"):
                env.pop(k)
        env.update(self.env)
        self.out = open(self.log, "ab")
        self.p = subprocess.Popen([PYTHON, "run.py", "--serwer", "--host", self.host, "--port", str(self.port),
                                   "--dane", str(self.dane)], cwd=PAKIET, env=env, stdout=self.out, stderr=subprocess.STDOUT)
        for _ in range(240):
            try:
                httpx.get(f"http://127.0.0.1:{self.port}/logowanie", timeout=2)
                return self
            except httpx.HTTPError:
                if self.p.poll() is not None:
                    break
                time.sleep(.25)
        self.__exit__()
        raise AssertionError("Serwer nie wystartował:\n" + self.tekst())

    def __exit__(self, *exc):
        self.p.terminate()
        self.p.wait(20)
        self.out.close()

    def tekst(self):
        return self.log.read_text(encoding="utf-8", errors="replace")

    def q(self, sql, *a):
        con = sqlite3.connect(self.dane / "niezapominajka.db", timeout=15)
        try:
            rows = con.execute(sql, a).fetchall()
            con.commit()
            return rows
        finally:
            con.close()


class Klient:
    def __init__(self, serwer, login=None):
        self.c = httpx.Client(base_url=f"http://127.0.0.1:{serwer.port}", follow_redirects=True, timeout=60)
        self.tok = None
        if login:
            self.get("/logowanie")
            r = self.post("/logowanie", {"username": login, "password": PW})
            assert "Wyloguj" in r.text, "logowanie " + login

    def _wynik(self, r, code):
        assert r.status_code == code, f"{r.request.method} {r.request.url}: {r.status_code}, oczekiwano {code}"
        m = re.search(r'name="csrf" value="([^"]+)"', r.text)
        if m:
            self.tok = m[1]
        return r

    def get(self, url, code=200):
        return self._wynik(self.c.get(url), code)

    def post(self, url, dane=None, code=200, files=None):
        return self._wynik(self.c.post(url, data={"csrf": self.tok, **(dane or {})}, files=files), code)


def klucz_2fa(html):
    """Klucz TOTP ze strony konfiguracji 2FA (grupy po 4 znaki w osobnych elementach, bez spacji w tekście)."""
    m = re.search(r'id="totp-key"[^>]*>(.*?)</div>', html, re.S)
    assert m, "brak klucza 2FA na stronie"
    return re.sub(r"<[^>]+>|\s", "", m[1])


def ok(opis, warunek):
    assert warunek, opis
