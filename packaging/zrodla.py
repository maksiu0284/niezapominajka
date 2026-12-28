"""Lista plików źródłowych wydania i paczka zip.

    python3 packaging/zrodla.py             tworzy niezapominajka-X.Y.Z-zrodla.zip (w dist/)
    python3 packaging/zrodla.py --sprawdz   porównuje rozpakowane pliki z PLIKI.sha256

Do paczki i na GitHub trafiają tylko pliki z dozwolonych miejsc. Baza, załączniki, kopie,
klucze i hasła zatrzymują skrypt."""
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRS = {"app", "testy", "packaging", ".github", "wymagania"}
FILES = {".gitignore", "CHANGELOG.md", "LICENSE", "README.md", "PUBLIKACJA.md", "WYDANIE.md", "pytest.ini", "run.py",
         "requirements.txt", "SECURITY.md", "start.bat", "start.sh", "wydaj-wersje.sh", "opublikuj-wersje.sh"}
EXT = {".py", ".js", ".css", ".html", ".png", ".svg", ".ico", ".webmanifest", ".json", ".sh", ".yml", ".iss", ".spec", ".bat",
       ".txt", ".in", ".desktop", ".service", ".sql", ".woff2", ".md"}
BAD = {"dane", "dane-klucz", "kopie", "zalaczniki", "certyfikaty", "niezapominajka.db"}
SECRET = re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{32,}|github_pat_[A-Za-z0-9_]{40,}")


def wersja():
    return re.search(r'^APP_VERSION = "(\d+\.\d+\.\d+)"$', (ROOT / "app/config.py").read_text(encoding="utf-8"), re.M)[1]


def lista():
    for p in sorted(ROOT.rglob("*")):
        r = p.relative_to(ROOT)
        if r.parts[0] not in DIRS | FILES or "__pycache__" in r.parts:
            continue
        if p.is_symlink() or BAD.intersection(r.parts) or p.name.startswith(".env"):
            raise SystemExit(f"Niedozwolona ścieżka: {r}")
        if not p.is_file():
            continue
        if str(r) not in FILES and p.suffix not in EXT and p.name not in ("AppRun", "niezapominajka-https"):
            raise SystemExit(f"Plik spoza listy: {r}")
        b = p.read_bytes()
        if b.startswith((b"SQLite format", b"PK\x03\x04")) or SECRET.search(b):
            raise SystemExit(f"Nie wysyłaj: {r}")
        yield r.as_posix(), hashlib.sha256(b).hexdigest()


def main():
    items = dict(lista())
    if FILES - set(items):
        raise SystemExit(f"Brakuje plików: {sorted(FILES - set(items))}")
    manifest = "".join(f"{h}  {p}\n" for p, h in items.items())
    if "--sprawdz" in sys.argv:
        spis = ROOT / "PLIKI.sha256"
        if not spis.is_file() or spis.read_text(encoding="utf-8") != manifest:
            raise SystemExit("Pliki różnią się od oryginalnej paczki. Rozpakuj zip jeszcze raz do pustego folderu.")
        print("Pliki zweryfikowane:", len(items))
        return
    name = f"niezapominajka-{wersja()}"
    dest = ROOT / "dist" / f"{name}-zrodla.zip"
    dest.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for f in items:
            z.write(ROOT / f, f"{name}/{f}")
        z.writestr(f"{name}/PLIKI.sha256", manifest)
    print(dest, len(items))


if __name__ == "__main__":
    main()
