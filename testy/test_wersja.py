"""Numer wersji musi być taki sam we wszystkich plikach wydania."""
import re

from pomoc import ROOT


def test_numer_wersji():
    tekst = lambda f: (ROOT / f).read_text(encoding="utf-8")
    v = re.search(r'^APP_VERSION = "(.+)"$', tekst("app/config.py"), re.M)[1]
    for f in ("app/static/js/sw.js", "packaging/windows/installer.iss", "packaging/windows/build_windows.bat",
              "packaging/windows/version.txt", "packaging/linux/niezapominajka.desktop", "README.md", "WYDANIE.md"):
        assert v in tekst(f), f"{f}: brak numeru {v}"
    assert f"({v.replace('.', ', ')}, 0)" in tekst("packaging/windows/version.txt")
    assert re.search(r"^## (\S+)", tekst("CHANGELOG.md"), re.M)[1] == v
