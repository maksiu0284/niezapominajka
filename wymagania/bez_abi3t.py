"""Usuwa z wymagania/windows.txt sumy kontrolne paczek „abi3t” (np. bcrypt-…-cp315-abi3.abi3t-win_amd64.whl).

Takie paczki wymagają biblioteki python3t.dll, której PyInstaller nie dołącza do programu dla Windows –
wersja przenośna i instalator kończyły się wtedy błędem „DLL load failed while importing _bcrypt”.
Bez tych sum pip wybiera zwykłą paczkę abi3 tej samej wersji (wymaga python3.dll, dołączanej przez PyInstaller).
Uruchamiane przez wymagania/odswiez.sh; potrzebuje dostępu do pypi.org.
Użycie: python wymagania/bez_abi3t.py wymagania/windows.txt
"""
import json
import re
import sys
import urllib.request
from pathlib import Path


def pliki(nazwa, wersja):
    with urllib.request.urlopen(f"https://pypi.org/pypi/{nazwa}/{wersja}/json", timeout=30) as r:  # nosec B310
        return {u["digests"]["sha256"]: u["filename"] for u in json.load(r)["urls"]}


def main(sciezka):
    p = Path(sciezka)
    wiersze = p.read_text(encoding="utf-8").splitlines(keepends=True)
    wynik, mapa, usuniete = [], {}, []
    for w in wiersze:
        m = re.match(r"^([A-Za-z0-9_.-]+)==([^ ;\\]+)", w)
        if m:
            mapa = pliki(m[1], m[2])
            wynik.append(w)
            continue
        h = re.match(r"^\s+--hash=sha256:([0-9a-f]{64})", w)
        if h and "abi3t" in mapa.get(h[1], ""):
            usuniete.append(mapa[h[1]])
            continue
        wynik.append(w)
    # Ostatnia suma pakietu kończy się bez „\”; po usunięciu musi tak zostać.
    tekst = "".join(wynik)
    tekst = re.sub(r"(--hash=sha256:[0-9a-f]{64}) \\\n(?!\s+--hash)", r"\1\n", tekst)
    p.write_text(tekst, encoding="utf-8")
    for f in usuniete:
        print("bez paczki abi3t:", f)


if __name__ == "__main__":
    main(sys.argv[1])
