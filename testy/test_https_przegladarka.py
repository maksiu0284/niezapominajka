"""Czy prawdziwa przeglądarka (Chromium) respektuje ograniczenie nazw lokalnego urzędu.

Urząd programu trafia do osobnej bazy certyfikatów NSS (jak „zainstalowany przez użytkownika”). Przeglądarka
ma otworzyć program pod adresem IP i nazwą lokalną, a odrzucić certyfikat dla obcej domeny i obcego IP
podpisany tym samym urzędem. Test pomijany, gdy nie ma Chromium (NIEZAPOMINAJKA_TEST_CHROME) albo certutil.
"""
import os
import shutil
import socket
import ssl
import subprocess
import threading

import pytest

from atak import wolny_port
from pomoc import Serwer, baza
from test_https import LAN, cli, kod_python

CHROME = os.environ.get("NIEZAPOMINAJKA_TEST_CHROME") or next(
    (p for p in ("/opt/pplx-chromium/chrome", shutil.which("chromium") or "", shutil.which("google-chrome") or "")
     if p and os.path.exists(p)), None)
pytestmark = pytest.mark.skipif(not CHROME or not shutil.which("certutil") or not LAN,
                                reason="brak Chromium, certutil albo adresu sieciowego")


def chrome(home, url, resolver=""):
    args = [CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run", f"--user-data-dir={home}/profil",
            "--virtual-time-budget=4000", "--dump-dom", url]
    if resolver:
        args.insert(1, f"--host-resolver-rules={resolver}")
    r = subprocess.run(args, env={**os.environ, "HOME": str(home)}, capture_output=True, text=True, timeout=90)
    return r.stdout + r.stderr


class TlsSerwer:
    """Mały serwer HTTPS z podanym certyfikatem (obca domena podpisana urzędem programu)."""

    def __init__(self, cert, key):
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(cert, key)
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            try:
                with self.ctx.wrap_socket(conn, server_side=True) as t:
                    t.recv(4096)
                    t.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n"
                              b"<html><body>OBCA-STRONA-ZALADOWANA</body></html>")
            except (OSError, ssl.SSLError):
                pass


def test_chromium_respektuje_ograniczenie_nazw(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    P = wolny_port()
    assert cli(dane, "--https", "wlacz", "--port-https", str(P)).returncode == 0
    kod_python(dane, f"""
import datetime as dt, ipaddress
from pathlib import Path
from app import db, https_lan
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
db.init()
ca, ca_key = https_lan.load_ca()
now = dt.datetime.now(dt.timezone.utc)
for file, names in (("obca", [x509.DNSName("bank.example.com"), x509.IPAddress(ipaddress.ip_address("8.8.8.8"))]),
                    ("lokalna", [x509.DNSName("drukarka.lan")])):
    k = ec.generate_private_key(ec.SECP256R1())
    c = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "bank.example.com")]))
         .issuer_name(ca.subject).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(now + dt.timedelta(days=30))
         .add_extension(x509.SubjectAlternativeName(names), critical=False)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
         .sign(ca_key, hashes.SHA256()))
    Path(r"{tmp_path}", file + ".pem").write_bytes(c.public_bytes(serialization.Encoding.PEM))
    Path(r"{tmp_path}", file + ".key").write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
""")
    home = tmp_path / "dom"
    (home / ".pki" / "nssdb").mkdir(parents=True)
    db_ = f"sql:{home}/.pki/nssdb"
    subprocess.run(["certutil", "-d", db_, "-N", "--empty-password"], check=True)
    subprocess.run(["certutil", "-d", db_, "-A", "-t", "C,,", "-n", "Niezapominajka", "-i", str(dane / "https" / "urzad.crt")],
                   check=True)
    obca = TlsSerwer(str(tmp_path / "obca.pem"), str(tmp_path / "obca.key"))
    lokalna = TlsSerwer(str(tmp_path / "lokalna.pem"), str(tmp_path / "lokalna.key"))
    with Serwer(dane, host="0.0.0.0") as s:
        import time
        for _ in range(40):
            if "W sieci firmowej (HTTPS" in s.tekst():
                break
            time.sleep(.25)
        # program pod adresem sieciowym i nazwą lokalną – przeglądarka ufa urzędowi
        out = chrome(home, f"https://{LAN}:{P}/logowanie")
        assert "Zaloguj się" in out, out[-1500:]
        out = chrome(home, f"https://localhost:{P}/logowanie")
        assert "Zaloguj się" in out, out[-1500:]
        # kontrola: ten sam sposób wystawienia, ale nazwa lokalna (.lan) – przeglądarka ładuje stronę
        out = chrome(home, f"https://drukarka.lan:{lokalna.port}/", resolver="MAP drukarka.lan 127.0.0.1")
        assert "OBCA-STRONA-ZALADOWANA" in out, out[-1500:]
        # obca domena i obcy adres IP podpisane tym samym urzędem – odrzucone
        out = chrome(home, f"https://bank.example.com:{obca.port}/", resolver=f"MAP bank.example.com 127.0.0.1")
        assert "OBCA-STRONA-ZALADOWANA" not in out, out[-1500:]
        assert "ERR_CERT" in out or "NAME_CONSTRAINT" in out or "net::" in out or "Your connection is not private" in out
        print("Chromium – obca domena:", next((ln for ln in out.splitlines() if "ERR_" in ln), out[-300:]))
