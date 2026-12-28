"""Porównuje Pythona (a z nim OpenSSL i SQLite) wbudowanego w paczki z najnowszymi wydaniami.

Alerty Dependabot obejmują tylko biblioteki z requirements.txt. Python, OpenSSL i SQLite
w paczkach Windows i Linux trzeba sprawdzać osobno – robi to tygodniowe zadanie w GitHub Actions.

    python packaging/wersje_skladnikow.py

Kod wyjścia 1: jest nowsza poprawka Pythona tej samej gałęzi opublikowana co najmniej 7 dni temu
albo nowsze wydanie python-build-standalone z tą poprawką (zasada Z10).
"""
import datetime as dt
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ODCZEKANIE = dt.timedelta(days=7)


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "niezapominajka-wersje", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def _ver(v):
    return tuple(int(x) for x in v.split("."))


def main():
    build = (ROOT / "packaging/linux/build_linux.sh").read_text(encoding="utf-8")
    m = re.search(r"download/(\d{8})/cpython-(\d+\.\d+\.\d+)%2B", build)
    pbs_tag, linux = m[1], m[2]
    flows = (ROOT / ".github/workflows/wydanie.yml").read_text(encoding="utf-8")
    windows = sorted(set(re.findall(r"python-version: '([\d.]+)'", flows)))
    print(f"Linux (python-build-standalone {pbs_tag}): Python {linux}")
    print(f"Windows (GitHub Actions / python.org): Python {', '.join(windows)}")
    problemy = []
    if windows != [linux]:
        problemy.append(f"Różne wersje Pythona w paczkach: Linux {linux}, Windows {', '.join(windows)}")
    teraz = dt.datetime.now(dt.timezone.utc)
    galaz = ".".join(linux.split(".")[:2])
    wydania = _get("https://www.python.org/api/v2/downloads/release/?is_published=true")
    poprawki = []
    for w in wydania:
        mm = re.fullmatch(r"Python (\d+\.\d+\.\d+)", w.get("name", ""))
        if mm and mm[1].startswith(galaz + "."):
            data = dt.datetime.fromisoformat(w["release_date"].replace("Z", "+00:00"))
            if data.tzinfo is None:
                data = data.replace(tzinfo=dt.timezone.utc)
            poprawki.append((_ver(mm[1]), mm[1], data))
    poprawki.sort()
    gotowe = [p for p in poprawki if teraz - p[2] >= ODCZEKANIE]
    if gotowe and gotowe[-1][0] > _ver(linux):
        problemy.append(f"Nowsza poprawka Pythona {gotowe[-1][1]} z {gotowe[-1][2]:%Y-%m-%d} (w paczkach {linux})")
    rel = _get("https://api.github.com/repos/astral-sh/python-build-standalone/releases?per_page=10")
    for r in rel:
        if r.get("draft") or r.get("prerelease"):
            continue
        data = dt.datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
        if teraz - data < ODCZEKANIE:
            continue
        nazwy = [a["name"] for a in r.get("assets", [])]
        nowy = [n for n in nazwy if re.match(rf"cpython-{re.escape(galaz)}\.\d+\+\d+-x86_64-unknown-linux-gnu-install_only_stripped", n)]
        if r["tag_name"] > pbs_tag and nowy:
            problemy.append(f"Nowsze python-build-standalone {r['tag_name']} ({nowy[0]}) – nowszy OpenSSL/SQLite")
        break
    import ssl
    import sqlite3
    print(f"Ten komputer: {sys.version.split()[0]}, {ssl.OPENSSL_VERSION}, SQLite {sqlite3.sqlite_version}")
    for p in problemy:
        print(f"::warning::{p}")
    return 1 if problemy else 0


if __name__ == "__main__":
    sys.exit(main())
