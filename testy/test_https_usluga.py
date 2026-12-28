"""HTTPS z ograniczeniami usługi systemd (niezapominajka.service), bez prawdziwego systemd:

- RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX – gniazdo AF_NETLINK jest blokowane (biblioteka LD_PRELOAD),
  więc odczyt adresów jak w `ip addr` się nie uda; program ma wykryć adres sieciowy inaczej,
- ProtectSystem=strict, PrivateTmp – cały system tylko do odczytu (bubblewrap), zapisywalne wyłącznie foldery
  z ReadWritePaths (dane i klucz), własny /tmp.
Pomijany, gdy brak bwrap albo kompilatora C.
"""
import os
import shutil
import ssl
import subprocess
import time

import httpx
import pytest

from atak import wolny_port
from pomoc import PAKIET, PYTHON, baza
from test_https import LAN

NETLINK_C = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <sys/socket.h>
int socket(int domain, int type, int protocol) {
  static int (*real)(int,int,int) = 0;
  if (!real) real = dlsym(RTLD_NEXT, "socket");
  if (domain == AF_NETLINK) { errno = EAFNOSUPPORT; return -1; }
  return real(domain, type, protocol);
}
"""
pytestmark = pytest.mark.skipif(not (shutil.which("bwrap") and shutil.which("gcc") and LAN),
                                reason="brak bwrap, gcc albo adresu sieciowego")


def test_https_w_ograniczeniach_uslugi(tmp_path):
    so = tmp_path / "bez-netlink.so"
    (tmp_path / "n.c").write_text(NETLINK_C)
    subprocess.run(["gcc", "-shared", "-fPIC", "-o", str(so), str(tmp_path / "n.c"), "-ldl"], check=True)
    dane = baza("1.1.2", tmp_path / "var" / "dane")
    klucz = tmp_path / "var" / "klucz"
    klucz.mkdir()
    P, H = wolny_port(), wolny_port()
    env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8", "LD_PRELOAD": str(so),
           "NIEZAPOMINAJKA_DANE": str(dane), "NIEZAPOMINAJKA_KLUCZ": str(klucz), "NIEZAPOMINAJKA_PORT": str(H),
           "NIEZAPOMINAJKA_HOST": "0.0.0.0", "PYTHONDONTWRITEBYTECODE": "1"}
    # pierwsze uruchomienie tworzy klucz sekretów; baza testowa ma już dane – zaczynamy od klucza programu
    box = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
           "--bind", str(dane), str(dane), "--bind", str(klucz), str(klucz), "--bind", str(so.parent / so.name), str(so),
           "--die-with-parent", "--chdir", str(PAKIET)]
    # sprawdzenie, że blokada działa jak w usłudze
    r = subprocess.run(box + [PYTHON, "-c", "import socket; socket.socket(socket.AF_NETLINK, socket.SOCK_RAW)"],
                       env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "Address family not supported" in r.stderr
    r = subprocess.run(box + [PYTHON, "-c", f"open('{PAKIET}/zapis-test', 'w')"], env=env, capture_output=True, text=True)
    assert r.returncode != 0  # system tylko do odczytu
    r = subprocess.run(box + [PYTHON, "-s", "run.py", "--https", "wlacz", "--port-https", str(P)], env=env,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    assert LAN in r.stdout.split("Certyfikat obejmuje:")[1].splitlines()[0], r.stdout
    log = open(tmp_path / "serwer.log", "wb")
    p = subprocess.Popen(box + [PYTHON, "-s", "run.py", "--serwer"], env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        ctx = ssl.create_default_context(cafile=str(dane / "https" / "urzad.crt"))
        for _ in range(80):
            try:
                assert httpx.get(f"https://{LAN}:{P}/logowanie", verify=ctx).status_code == 200
                break
            except httpx.HTTPError:
                time.sleep(.25)
        else:
            raise AssertionError((tmp_path / "serwer.log").read_text())
        r = subprocess.run(box + [PYTHON, "-s", "run.py", "--https", "status", "--bez-qr"], env=env,
                           capture_output=True, text=True, encoding="utf-8")
        assert "Nasłuch HTTPS:          działa" in r.stdout, r.stdout
        assert "Odcisk SHA-256" in r.stdout
    finally:
        p.terminate()
        p.wait(20)
        log.close()
    assert "Traceback" not in (tmp_path / "serwer.log").read_text()
    for n in ("urzad.key", "serwer.key"):
        assert (dane / "https" / n).stat().st_mode & 0o077 == 0
