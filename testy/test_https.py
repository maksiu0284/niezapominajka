"""HTTPS w sieci lokalnej (1.2.0): lokalny urząd, dwa kroki, wymóg HTTPS, klucze prywatne, awarie, wiersz poleceń.

Tylko fikcyjne dane (baza testowa 1.1.2, firma i osoby zmyślone). Klient „z sieci” łączy się z adresu
sieciowego komputera (nie 127.0.0.1), więc program nie traktuje go jako „ten komputer”.
"""
import base64
import datetime as dt
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import httpx
import pytest

from atak import adres_lan, wolny_port
from pomoc import PAKIET, PW, PYTHON, ROOT, Klient, Serwer, baza, klucz_2fa

LAN = adres_lan()
pytestmark = pytest.mark.skipif(not LAN, reason="brak adresu sieciowego innego niż 127.0.0.1")


# ---------------------------------------------------------------- pomocnicze
def cli(dane, *args, env=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith("NIEZAPOMINAJKA_")}
    e.update({"PYTHONIOENCODING": "utf-8", **(env or {})})
    return subprocess.run([PYTHON, "run.py", "--dane", str(dane), *args], cwd=PAKIET, env=e, capture_output=True,
                          text=True, encoding="utf-8", timeout=120)


def kod_python(dane, kod):
    """Kod z modułami programu na tym folderze danych (np. podpis obcego certyfikatu kluczem urzędu)."""
    e = {k: v for k, v in os.environ.items() if not k.startswith("NIEZAPOMINAJKA_")}
    e.update({"PYTHONIOENCODING": "utf-8", "NIEZAPOMINAJKA_DANE": str(dane)})
    r = subprocess.run([PYTHON, "-c", kod], cwd=PAKIET, env=e, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def ustaw(s, key, value):
    s.q("insert into settings(key,value) values(?,?) on conflict(key) do update set value=excluded.value", key, value)


def ustawienie(s, key):
    r = s.q("select value from settings where key=?", key)
    return r[0][0] if r else None


def wlasciciel_2fa(s):
    """Konto „szef” z włączonym logowaniem dwuetapowym. Zwraca (klient, klucz TOTP)."""
    from app import totp
    c = Klient(s, "szef")
    c.get("/panel/ustawienia")
    c.post("/panel/ustawienia/bezpieczenstwo", {"twofa_enabled": "1", "confirm_password": PW})
    r = c.get("/profil/2fa")
    secret = klucz_2fa(r.text)
    c.post("/profil/2fa/wlacz", {"code": totp.code_at(secret, int(time.time()) // 30)})
    assert s.q("select totp_enabled from users where username='szef'") == [(1,)]
    return c, secret


def kod(s, secret):
    """Aktualny kod 2FA; w testach zerujemy „ostatni użyty”, żeby nie czekać 30 s między potwierdzeniami."""
    from app import totp
    s.q("update users set totp_last=0 where username='szef'")
    return totp.code_at(secret, int(time.time()) // 30)


def potw(s, secret):
    return {"confirm_password": PW, "confirm_code": kod(s, secret)}


def https_klient(port, ca, host="127.0.0.1", **kw):
    ctx = ssl.create_default_context(cafile=str(ca))
    return httpx.Client(base_url=f"https://{host}:{port}", verify=ctx, timeout=30, **kw)


def zaloguj(c, login, pw, secret=None, s=None):
    """Logowanie klientem httpx (dowolny adres), z kodem 2FA gdy trzeba. Zwraca odpowiedź końcową."""
    r = c.get("/logowanie", follow_redirects=True)
    tok = re.search(r'name="csrf" value="([^"]+)"', r.text)[1]
    r = c.post("/logowanie", data={"csrf": tok, "username": login, "password": pw}, follow_redirects=True)
    if secret and "/logowanie/kod" in str(r.url):
        tok = re.search(r'name="csrf" value="([^"]+)"', r.text)[1]
        r = c.post("/logowanie/kod", data={"csrf": tok, "code": kod(s, secret)}, follow_redirects=True)
    return r


def czeka_https(port, ca, sekund=20):
    for _ in range(sekund * 4):
        try:
            if https_klient(port, ca).get("/logowanie").status_code < 500:
                return True
        except httpx.HTTPError:
            time.sleep(.25)
    return False


def lan_http(s, **kw):
    return httpx.Client(base_url=f"http://{LAN}:{s.port}", timeout=30, **kw)


def brama_zamknieta(s, firma=None):
    """HTTP z sieci po „Wymagaj HTTPS”: tylko instrukcja, bez logowania, formularzy i ciasteczek."""
    k = lan_http(s)
    r = k.get("/")
    assert r.status_code == 200 and "Przejdź do bezpiecznego adresu" in r.text
    assert "set-cookie" not in r.headers
    assert 'name="password"' not in r.text
    if firma:
        assert firma not in r.text
    przed = s.q("select count(*) from audit_log")[0][0]
    r = k.post("/logowanie", data={"username": "szef", "password": PW, "csrf": "x"})
    assert r.status_code == 403 and "set-cookie" not in r.headers
    assert s.q("select count(*) from audit_log")[0][0] == przed


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    """Program słuchający w sieci, z fikcyjną bazą 1.1.2 i właścicielem z 2FA."""
    dane = baza("1.1.2", tmp_path_factory.mktemp("https") / "dane")
    with Serwer(dane, host="0.0.0.0") as s:
        c, secret = wlasciciel_2fa(s)
        st = {"s": s, "c": c, "secret": secret, "port": wolny_port(), "dane": dane,
              "firma": ustawienie(s, "company_name")}
        yield st
        assert "Traceback" not in s.tekst(), s.tekst()[-4000:]


# ---------------------------------------------------------------- włączanie i dwa kroki
def test_wlaczenie_z_panelu(srv):
    s, c, sec, P = srv["s"], srv["c"], srv["secret"], srv["port"]
    html = c.get("/panel/https").text
    assert "Certyfikat obejmie" in html and "localhost" in html and LAN in html  # lista przed utworzeniem
    # bez kodu 2FA / ze złym hasłem – nic się nie dzieje
    r = c.post("/panel/https/wlacz", {"https_port": str(P), "confirm_password": PW})
    assert "kod" in r.text.lower() and ustawienie(s, "https_mode") == "off"
    r = c.post("/panel/https/wlacz", {"https_port": str(P), "confirm_password": "zle-haslo-111", "confirm_code": kod(s, sec)})
    assert "Nieprawidłowe hasło" in r.text and ustawienie(s, "https_mode") == "off"
    # zajęty port – czytelny komunikat
    zajety = socket.socket()
    zajety.bind(("0.0.0.0", 0))
    zajety.listen(1)
    try:
        r = c.post("/panel/https/wlacz", {"https_port": str(zajety.getsockname()[1]), **potw(s, sec)})
        assert "jest zajęty" in r.text and ustawienie(s, "https_mode") == "off"
    finally:
        zajety.close()
    r = c.post("/panel/https/wlacz", {"https_port": str(P), **potw(s, sec)})
    assert "HTTPS działa na porcie" in r.text, r.text[-2000:]
    assert ustawienie(s, "https_mode") == "local" and ustawienie(s, "https_require") == "0"
    ca = srv["dane"] / "https" / "urzad.crt"
    srv["ca"] = ca
    assert https_klient(P, ca).get("/logowanie").status_code == 200
    assert https_klient(P, ca, host=LAN).get("/logowanie").status_code == 200
    # krok 1: oba adresy równolegle, panel ostrzega o haśle przez HTTP
    assert 'name="password"' in lan_http(s).get("/logowanie").text
    html = c.get("/panel/https").text
    assert "bez szyfrowania" in html and "disabled" in html
    assert srv["dane"].joinpath("https", "urzad.key").read_bytes().startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----")
    assert s.q("select count(*) from audit_log where action='https' and description like 'Włączono HTTPS%'")[0][0] == 1


def test_wymagaj_dopiero_po_polaczeniu_z_innego_urzadzenia(srv):
    s, c, sec, P, ca = srv["s"], srv["c"], srv["secret"], srv["port"], srv["ca"]
    r = c.post("/panel/https/wymagaj", {"action": "on", **potw(s, sec)})
    assert "dopiero, gdy właściciel" in r.text and ustawienie(s, "https_require") == "0"
    # właściciel z sieci przez zwykłe HTTP (krok 1) – ta sesja ma się skończyć po włączeniu wymogu
    h = lan_http(s)
    assert "Wyloguj" in zaloguj(h, "szef", PW, sec, s).text
    srv["stare_ciasteczko"] = dict(h.cookies)
    assert ustawienie(s, "https_owner_tested") in ("", None)
    # właściciel z innego urządzenia przez HTTPS
    t = https_klient(P, ca, host=LAN)
    assert "Wyloguj" in zaloguj(t, "szef", PW, sec, s).text
    assert ustawienie(s, "https_owner_tested")
    srv["https_klient"] = t
    r = c.post("/panel/https/wymagaj", {"action": "on", **potw(s, sec)})
    assert ustawienie(s, "https_require") == "1", r.text[-1500:]
    assert s.q("select count(*) from sessions where kanal='http' or kanal is null")[0][0] == 0
    assert "Wyloguj" in t.get("/").text  # sesja HTTPS działa dalej


def test_http_z_sieci_po_wymogu_nic_nie_przechodzi(srv):
    s, P = srv["s"], srv["port"]
    brama_zamknieta(s, srv["firma"])
    k = lan_http(s)
    # stare ciasteczko z HTTP – przez HTTP i przez HTTPS
    for name, val in srv["stare_ciasteczko"].items():
        k.cookies.set(name, val)
    r = k.get("/panel")
    assert "Przejdź do bezpiecznego adresu" in r.text and "Panel właściciela" not in r.text
    t = https_klient(P, srv["ca"], host=LAN)
    for name, val in srv["stare_ciasteczko"].items():
        t.cookies.set(name, val)
    r = t.get("/", follow_redirects=True)
    assert "/logowanie" in str(r.url) and "Wyloguj" not in r.text
    # link kalendarza przez HTTP
    c = srv["c"]
    c.get("/profil")
    c.post("/profil/kalendarz")
    tok = re.search(r"/kalendarz/([A-Za-z0-9_-]{20,})\.ics", c.get("/profil").text)[1]
    r = lan_http(s).get(f"/kalendarz/{tok}.ics")
    assert "BEGIN:VCALENDAR" not in r.text and "Adres kalendarza" in r.text
    assert "BEGIN:VCALENDAR" in https_klient(P, srv["ca"], host=LAN).get(f"/kalendarz/{tok}.ics").text
    # fałszywe nagłówki z sieci
    for hdr in ({"X-Forwarded-For": "127.0.0.1"}, {"X-Forwarded-Proto": "https"}, {"Host": f"localhost:{s.port}"},
                {"Host": f"127.0.0.1:{s.port}", "X-Forwarded-For": "127.0.0.1", "X-Forwarded-Proto": "https"}):
        k = lan_http(s, headers=hdr)
        r = k.get("/logowanie")
        assert "Przejdź do bezpiecznego adresu" in r.text, hdr
        przed = s.q("select count(*) from employees")[0][0]
        assert k.post("/logowanie", data={"username": "szef", "password": PW}).status_code == 403
        assert k.post("/m/employees/nowy", data={"first_name": "Atak", "last_name": "Testowy"}).status_code == 403
        assert s.q("select count(*) from employees")[0][0] == przed
    assert lan_http(s, headers={"Host": "zly.fikcja.test"}).get("/").status_code == 400
    # publiczny certyfikat urzędu – tylko certyfikat
    r = lan_http(s).get("/https/ca.crt")
    assert r.content.startswith(b"-----BEGIN CERTIFICATE-----") and b"PRIVATE" not in r.content


def test_localhost_i_posrednik_dzialaja(srv):
    s, sec = srv["s"], srv["secret"]
    # ten komputer po HTTP
    c = httpx.Client(base_url=f"http://127.0.0.1:{s.port}", timeout=30)
    assert "Wyloguj" in zaloguj(c, "szef", PW, sec, s).text
    # pośrednik na 127.0.0.1 (Tailscale Serve, cloudflared): X-Forwarded-For i X-Forwarded-Proto. Przeglądarka widzi
    # tam https, więc ciasteczko ma flagę Secure – httpx po http:// by go nie odesłał, dlatego nosimy je ręcznie.
    hdr = {"X-Forwarded-For": "100.64.0.7", "X-Forwarded-Proto": "https", "Host": "localhost"}
    p = httpx.Client(base_url=f"http://127.0.0.1:{s.port}", timeout=30, headers=hdr)
    jar = {}

    def go(method, url, **kw):
        for _ in range(5):
            r = p.request(method, url, headers={"Cookie": "; ".join(f"{k}={v}" for k, v in jar.items())}, **kw)
            for v in r.headers.get_list("set-cookie"):
                name, _, rest = v.partition("=")
                jar[name] = rest.split(";")[0]
                assert "Secure" in v
            if r.status_code not in (302, 303):
                return r
            method, url, kw = "GET", r.headers["location"], {}
        return r
    r = go("GET", "/logowanie")
    tok = re.search(r'name="csrf" value="([^"]+)"', r.text)[1]
    r = go("POST", "/logowanie", data={"csrf": tok, "username": "szef", "password": PW})
    tok = re.search(r'name="csrf" value="([^"]+)"', r.text)[1]
    r = go("POST", "/logowanie/kod", data={"csrf": tok, "code": kod(s, sec)})
    assert "Wyloguj" in r.text
    assert s.q("select ip from audit_log where action='login' order by id desc limit 1") == [("100.64.0.7",)]


# ---------------------------------------------------------------- certyfikat
def test_certyfikat_lancuch_nazwy_tls(srv, tmp_path):
    P, ca, dane = srv["port"], srv["ca"], srv["dane"]
    # openssl s_client z weryfikacją łańcucha i nazwy
    for host, name in (("127.0.0.1", "localhost"), (LAN, LAN)):
        flag = "-verify_ip" if re.match(r"^\d", name) else "-verify_hostname"
        r = subprocess.run(["openssl", "s_client", "-connect", f"{host}:{P}", "-CAfile", str(ca), "-verify_return_error",
                            flag, name, "-servername", "localhost"], input="", capture_output=True, text=True, timeout=30)
        assert "Verify return code: 0 (ok)" in r.stdout, r.stdout[-1500:] + r.stderr[-500:]
    # nieznana nazwa – odrzucona
    with pytest.raises(httpx.ConnectError):
        https_klient(P, ca, host="127.0.0.2").get("/")
    ctx = ssl.create_default_context(cafile=str(ca))
    with socket.create_connection(("127.0.0.1", P)) as raw:
        with pytest.raises(ssl.SSLCertVerificationError):
            ctx.wrap_socket(raw, server_hostname="bank.example.com")
    # TLS starszy niż 1.2 – odrzucony przez serwer (klient specjalnie dopuszcza stare wersje)
    for ver in (ssl.TLSVersion.TLSv1, ssl.TLSVersion.TLSv1_1):
        old = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        old.check_hostname = False
        old.verify_mode = ssl.CERT_NONE
        old.set_ciphers("ALL:@SECLEVEL=0")
        old.minimum_version = ver
        old.maximum_version = ver
        with socket.create_connection(("127.0.0.1", P)) as raw:
            with pytest.raises(ssl.SSLError):
                old.wrap_socket(raw)
    new = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    new.load_verify_locations(str(ca))
    new.maximum_version = ssl.TLSVersion.TLSv1_2
    with socket.create_connection(("127.0.0.1", P)) as raw:
        with new.wrap_socket(raw, server_hostname="localhost") as t:
            assert t.version() == "TLSv1.2"
    # budowa urzędu: ograniczenie nazw, zakaz urzędów pośrednich, certyfikat serwera ≤ 397 dni
    out = kod_python(dane, """
from app import db, https_lan
from cryptography import x509
db.init()
ca, key = https_lan.load_ca()
bc = ca.extensions.get_extension_for_class(x509.BasicConstraints)
nc = ca.extensions.get_extension_for_class(x509.NameConstraints)
srv = https_lan._load_cert(https_lan.folder() / https_lan.SRV_CRT)
print(bc.critical, bc.value.ca, bc.value.path_length, nc.critical, (srv.not_valid_after_utc - srv.not_valid_before_utc).days)
print(sorted(str(g.value) for g in nc.value.permitted_subtrees))
""")
    first = out.splitlines()[0].split()
    assert first[:4] == ["True", "True", "0", "True"] and int(first[4]) <= 398
    assert "bank.example.com" not in out and "com" not in out.splitlines()[1].split("'")


def test_urzad_nie_podpisze_obcej_domeny(srv, tmp_path):
    """Kluczem urzędu (wyciągniętym z programu) podpisujemy certyfikat dla obcej domeny i urząd pośredni:
    weryfikacja musi je odrzucić (openssl, Python/OpenSSL)."""
    dane, ca = srv["dane"], srv["ca"]
    kod_python(dane, f"""
import datetime as dt
from pathlib import Path
from app import db, https_lan
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
db.init()
ca, ca_key = https_lan.load_ca()
now = dt.datetime.now(dt.timezone.utc)
out = Path(r"{tmp_path}")
def leaf(name, issuer, issuer_key, file, ip=False):
    k = ec.generate_private_key(ec.SECP256R1())
    import ipaddress
    san = x509.IPAddress(ipaddress.ip_address(name)) if ip else x509.DNSName(name)
    c = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
         .issuer_name(issuer.subject).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(now + dt.timedelta(days=30))
         .add_extension(x509.SubjectAlternativeName([san]), critical=False)
         .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
         .sign(issuer_key, hashes.SHA256()))
    (out / (file + ".pem")).write_bytes(c.public_bytes(serialization.Encoding.PEM))
    (out / (file + ".key")).write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return c, k
leaf("bank.example.com", ca, ca_key, "obca")
leaf("8.8.8.8", ca, ca_key, "obce_ip", ip=True)
leaf("serwer.local", ca, ca_key, "lokalna")
ik = ec.generate_private_key(ec.SECP256R1())
inter = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "posredni")]))
         .issuer_name(ca.subject).public_key(ik.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(now + dt.timedelta(days=30))
         .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
         .sign(ca_key, hashes.SHA256()))
(out / "posredni.pem").write_bytes(inter.public_bytes(serialization.Encoding.PEM))
leaf("serwer2.local", inter, ik, "przez_posredni")
""")
    def verify(*args):
        return subprocess.run(["openssl", "verify", "-CAfile", str(ca), *args], capture_output=True, text=True)
    assert verify(str(tmp_path / "lokalna.pem")).returncode == 0  # kontrola: dozwolona nazwa przechodzi
    r = verify(str(tmp_path / "obca.pem"))
    assert r.returncode != 0 and "subtree" in (r.stdout + r.stderr).lower(), r.stdout + r.stderr
    r = verify(str(tmp_path / "obce_ip.pem"))
    assert r.returncode != 0 and "subtree" in (r.stdout + r.stderr).lower(), r.stdout + r.stderr
    r = verify("-untrusted", str(tmp_path / "posredni.pem"), str(tmp_path / "przez_posredni.pem"))
    assert r.returncode != 0 and "path length" in (r.stdout + r.stderr).lower(), r.stdout + r.stderr
    # Python (OpenSSL) jako klient TLS: serwer z obcym certyfikatem podpisanym urzędem
    sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    sctx.load_cert_chain(str(tmp_path / "obca.pem"), str(tmp_path / "obca.key"))
    srv_sock = socket.socket()
    srv_sock.bind(("127.0.0.1", 0))
    srv_sock.listen(1)
    import threading

    def accept():
        try:
            conn, _ = srv_sock.accept()
            with sctx.wrap_socket(conn, server_side=True):
                pass
        except (OSError, ssl.SSLError):
            pass
    t = threading.Thread(target=accept, daemon=True)
    t.start()
    cctx = ssl.create_default_context(cafile=str(ca))
    with socket.create_connection(srv_sock.getsockname()) as raw:
        with pytest.raises(ssl.SSLCertVerificationError):
            cctx.wrap_socket(raw, server_hostname="bank.example.com")
    srv_sock.close()
    srv["obca"] = tmp_path


# ---------------------------------------------------------------- klucze prywatne
def _znaczniki_kluczy(dane):
    out = kod_python(dane, """
import base64
from app import db, https_lan
from cryptography.hazmat.primitives import serialization
db.init()
for name in (https_lan.CA_KEY, https_lan.SRV_KEY):
    k = https_lan._load_key(https_lan.folder() / name, name)
    der = k.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    raw = k.private_numbers().private_value.to_bytes(32, "big")
    print(raw.hex(), base64.b64encode(der).decode(), base64.b64encode(raw).decode())
""")
    marks = []
    for line in out.split("\n"):
        if line.strip():
            h, b64der, b64raw = line.split()
            marks += [bytes.fromhex(h), h.encode(), h.upper().encode(), b64der[20:60].encode(), b64raw.encode()]
    return marks


def _szukaj(marks, data: bytes):
    return [m[:8] for m in marks if m in data] + (["PEM jawny"] if b"BEGIN PRIVATE KEY" in data or b"BEGIN EC PRIVATE KEY" in data else [])


def test_klucze_prywatne_nigdzie_jawnie(srv):
    s, c, sec, P, dane = srv["s"], srv["c"], srv["secret"], srv["port"], srv["dane"]
    marks = _znaczniki_kluczy(dane)
    znalezione = []
    # odpowiedzi: właściciel przez HTTPS i lokalnie, strony publiczne, brama HTTP, dziennik i eksport dziennika
    t = srv["https_klient"]
    from atak import trasy
    adresy = [p for m, p in trasy(dane) if m == "GET" and "{" not in p and not p.startswith("/static")
              and p not in ("/wyloguj",)]
    for url in adresy + ["/panel/dziennik?q=HTTPS", "/panel/dziennik/eksport.csv", "/https/ca.crt"]:
        for k in (t, c.c, lan_http(s)):
            try:
                r = k.get(url)
            except httpx.HTTPError:
                continue
            znalezione += [(url, x) for x in _szukaj(marks, r.content + str(r.headers).encode())]
    # kopie: zaszyfrowana (po odszyfrowaniu) i bez hasła
    c.get("/panel/kopie")
    bh = "Kopia#Haslo2026x1"
    c.post("/panel/kopie/haslo", {"backup_password": bh, "backup_password2": bh, **potw(s, sec)})
    c.post("/panel/kopie", {})
    kod_python(dane, f"""
from pathlib import Path
from app import config, db, kopie
db.init()
for p in sorted(config.BACKUP_DIR.glob('kopia-*.nzk')):
    kopie.decrypt_file(p, Path(str(p) + '.odszyfrowana.zip'), password={bh!r})
""")
    nzk = sorted((dane / "kopie").glob("*.odszyfrowana.zip"))
    assert nzk
    with zipfile.ZipFile(nzk[-1]) as z:
        names = z.namelist()
        assert "https/urzad.key" in names and "https/urzad.crt" in names  # urząd w części zaszyfrowanej
        for n in names:
            znalezione += [(n, x) for x in _szukaj(marks, z.read(n))]
    for p in (dane / "kopie").glob("*.zip"):
        if p.name.endswith(".odszyfrowana.zip"):
            p.unlink()
            continue
        with zipfile.ZipFile(p) as z:
            assert not [n for n in z.namelist() if n.startswith("https/")], p.name  # kopia bez hasła: bez urzędu
            for n in z.namelist():
                znalezione += [(p.name + ":" + n, x) for x in _szukaj(marks, z.read(n))]
    # pliki: baza, WAL, dziennik programu, tymczasowe, cały folder danych i folder klucza
    klucz = dane.parent / (dane.name + "-klucz")
    for root in (dane, klucz):
        for p in root.rglob("*"):
            if p.is_file():
                znalezione += [(str(p.relative_to(root.parent)), x) for x in _szukaj(marks, p.read_bytes())]
    znalezione += [("log serwera", x) for x in _szukaj(marks, s.log.read_bytes())]
    assert not znalezione, znalezione
    # prawa plików kluczy: tylko dla programu (na Windows chronią je uprawnienia folderu danych, nie bity trybu)
    if os.name != "nt":
        for n in ("urzad.key", "serwer.key"):
            assert (dane / "https" / n).stat().st_mode & 0o077 == 0, n


# ---------------------------------------------------------------- awarie (kolejne restarty na tych samych danych)
def _restart(st):
    st["s"].__exit__()
    st["s"] = Serwer(st["dane"], host="0.0.0.0").__enter__()
    srv_s = st["s"]
    for _ in range(40):  # HTTPS startuje zaraz po HTTP
        if "HTTPS" in srv_s.tekst() or czeka_https(st["port"], st["ca"], 1):
            break
    return srv_s


def _lokalny_wlasciciel(st):
    c = httpx.Client(base_url=f"http://127.0.0.1:{st['s'].port}", timeout=30)
    assert "Wyloguj" in zaloguj(c, "szef", PW, st["secret"], st["s"]).text
    return c


def test_awarie_nie_otwieraja_http(srv, tmp_path):
    st = srv
    d = st["dane"] / "https"
    fp_before = re.search(r"([0-9A-F]{2}(:[0-9A-F]{2}){31})", cli(st["dane"], "--https", "status", "--bez-qr").stdout)[1]
    # 1. zwykły restart – urząd i port zostają
    s = _restart(st)
    assert czeka_https(st["port"], st["ca"])
    brama_zamknieta(s, st["firma"])
    # 2. brak klucza serwera – program sam wystawia nowy z urzędu
    (d / "serwer.key").unlink()
    s = _restart(st)
    assert czeka_https(st["port"], st["ca"])
    assert s.q("select count(*) from audit_log where description like 'Wystawiono nowy certyfikat serwera HTTPS (brak%'")[0][0] >= 1
    # 3. zmieniony adres IP: certyfikat bez adresu sieciowego – odnowienie przy starcie
    kod_python(st["dane"], f"""
from app import db, https_lan
db.init()
ca, key = https_lan.load_ca()
orig = https_lan.planned
https_lan.planned = lambda s=None: {{"dns": ["localhost"], "ip": ["127.0.0.1"]}}
https_lan.issue_server(ca, key)
""")
    s = _restart(st)
    assert czeka_https(st["port"], st["ca"], 20)
    assert https_klient(st["port"], st["ca"], host=LAN).get("/logowanie").status_code == 200
    assert s.q("select count(*) from audit_log where description like '%zmienił się adres komputera%'")[0][0] >= 1
    # 4. wygasły certyfikat serwera przy działającym urzędzie – odnowienie
    kod_python(st["dane"], """
import datetime as dt
from app import db, https_lan
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
db.init()
ca, ca_key = https_lan.load_ca()
k = ec.generate_private_key(ec.SECP256R1())
now = dt.datetime.now(dt.timezone.utc)
c = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
     .issuer_name(ca.subject).public_key(k.public_key()).serial_number(x509.random_serial_number())
     .not_valid_before(now - dt.timedelta(days=30)).not_valid_after(now - dt.timedelta(days=1))
     .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False).sign(ca_key, hashes.SHA256()))
https_lan._write(https_lan.folder() / https_lan.SRV_KEY, https_lan._key_pem(k, https_lan.SRV_KEY), private=True)
https_lan._write(https_lan.folder() / https_lan.SRV_CRT, c.public_bytes(serialization.Encoding.PEM))
""")
    s = _restart(st)
    assert czeka_https(st["port"], st["ca"])
    # 5. uszkodzony klucz urzędu i brak certyfikatu serwera – HTTPS nie działa, HTTP z sieci NIE wraca
    shutil.copy(d / "urzad.key", tmp_path / "urzad.key.kopia")
    (d / "urzad.key").write_bytes(b"-----BEGIN ENCRYPTED PRIVATE KEY-----\nzepsute\n-----END ENCRYPTED PRIVATE KEY-----\n")
    (d / "serwer.crt").unlink()
    s = _restart(st)
    time.sleep(1)
    assert not czeka_https(st["port"], st["ca"], 2)
    brama_zamknieta(s, st["firma"])
    assert "chwilowo nie działa" in lan_http(s).get("/").text
    c = _lokalny_wlasciciel(st)
    r = c.get("/panel/https")
    assert "HTTPS nie działa" in r.text and "Napraw HTTPS" in r.text
    assert "HTTPS nie działa" in s.tekst()
    # 6. wygasły certyfikat serwera i niedziałający urząd – nadal zamknięte
    # (stan z punktu 5: brak certyfikatu serwera) – naprawa poleceniem: nowy urząd
    r = cli(st["dane"], "--https", "napraw")
    assert r.returncode == 0 and "NOWY urząd" in r.stdout, r.stdout + r.stderr
    s = _restart(st)
    assert czeka_https(st["port"], st["ca"])
    fp_after = re.search(r"([0-9A-F]{2}(:[0-9A-F]{2}){31})", cli(st["dane"], "--https", "status", "--bez-qr").stdout)[1]
    assert fp_after != fp_before
    assert s.q("select count(*) from audit_log where description like 'Naprawa HTTPS z wiersza poleceń%'")[0][0] >= 1
    # 7. zajęty port HTTPS – czytelny komunikat, sieć nadal zamknięta
    st["s"].__exit__()
    zajety = socket.socket()
    zajety.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    zajety.bind(("0.0.0.0", st["port"]))
    zajety.listen(1)
    proba = socket.socket()
    with pytest.raises(OSError):
        proba.bind(("0.0.0.0", st["port"]))
    proba.close()
    try:
        poczatek = len(Path(str(st["dane"]) + "-serwer.log").read_bytes())
        st["s"] = s = Serwer(st["dane"], host="0.0.0.0").__enter__()
        for _ in range(40):
            if "nie działa" in s.log.read_bytes()[poczatek:].decode("utf-8", "replace"):
                break
            time.sleep(.25)
        nowy = s.log.read_bytes()[poczatek:].decode("utf-8", "replace")
        assert "jest zajęty" in nowy, nowy
        brama_zamknieta(s, st["firma"])
    finally:
        zajety.close()
    s = _restart(st)
    assert czeka_https(st["port"], st["ca"])
    srv["fp"] = fp_after


def test_przywrocenie_kopii_na_innym_komputerze(srv, tmp_path):
    """Kopia zaszyfrowana z urzędem – na „nowym komputerze” ten sam urząd, telefony bez zmian."""
    st = srv
    s, sec = st["s"], st["secret"]
    c = _lokalny_wlasciciel(st)
    tok = re.search(r'name="csrf" value="([^"]+)"', c.get("/panel/kopie").text)[1]
    bh = "Kopia#Haslo2026x2"
    c.post("/panel/kopie/haslo", data={"csrf": tok, "backup_password": bh, "backup_password2": bh, **potw(s, sec)})
    c.post("/panel/kopie", data={"csrf": tok})
    kopia = sorted((st["dane"] / "kopie").glob("kopia-*.nzk"))[-1]
    ca_pem = (st["dane"] / "https" / "urzad.crt").read_bytes()
    # nowy komputer: świeża instalacja z bazą testową, inny folder danych i inny klucz sekretów
    nowe = baza("1.1.2", tmp_path / "nowy" / "dane")
    with Serwer(nowe, host="0.0.0.0") as n:
        k, sec2 = wlasciciel_2fa(n)
        k.get("/panel/kopie")
        r = k.post("/panel/kopie/przywroc", {"backup_password": bh, **potw(n, sec2)},
                   files={"file": (kopia.name, kopia.read_bytes(), "application/octet-stream")})
        assert r.status_code == 200, r.text[-1500:]
        r = k.post("/panel/kopie/przywroc/zatwierdz", {"backup_password": bh, **potw(n, sec2)})
        assert (nowe / "https" / "urzad.crt").read_bytes() == ca_pem
        for _ in range(40):
            if czeka_https(st["port"], st["ca"], 1):
                break
        # ten sam port co w kopii był zajęty przez pierwszy program – sprawdzamy po zatrzymaniu pierwszego
    st["s"].__exit__()
    with Serwer(nowe, host="0.0.0.0") as n:
        assert czeka_https(st["port"], st["ca"]), n.tekst()[-2000:]
        # certyfikat ze „starego” urzędu – telefony ze starym certyfikatem urzędu łączą się bez zmian
        assert https_klient(st["port"], st["ca"], host=LAN).get("/logowanie").status_code == 200
        brama_zamknieta(n)
    st["s"] = Serwer(st["dane"], host="0.0.0.0").__enter__()


# ---------------------------------------------------------------- wiersz poleceń i aktualizacja
def test_wiersz_polecen(tmp_path):
    dane = baza("1.1.2", tmp_path / "dane")
    P = wolny_port()
    r = cli(dane, "--https", "status", "--bez-qr")
    assert r.returncode == 0 and "Wyłączony" in r.stdout
    r = cli(dane, "--https", "wlacz", "--port-https", str(P))
    assert r.returncode == 0 and "Wymóg HTTPS NIE jest włączony" in r.stdout and "ufw allow" in r.stdout
    r = cli(dane, "--https", "status", "--bez-qr")
    assert "Odcisk SHA-256" in r.stdout and "localhost" in r.stdout and "ssh -L 8001:localhost:" in r.stdout
    assert "Wymagaj HTTPS:          nie" in r.stdout
    r2 = cli(dane, "--https", "status", "--krotko")
    assert "https://" in r2.stdout and "Odcisk" in r2.stdout
    r = cli(dane, "--napraw-https")
    assert r.returncode == 0 and "nowy certyfikat serwera" in r.stdout
    r = cli(dane, "--wylacz-https")
    assert r.returncode == 0
    import sqlite3
    con = sqlite3.connect(dane / "niezapominajka.db")
    st = dict(con.execute("select key, value from settings where key like 'https_%'").fetchall())
    opisy = [x[0] for x in con.execute("select description from audit_log where action='https'")]
    con.close()
    assert st["https_mode"] == "off" and st["https_require"] == "0"
    assert any("Włączono HTTPS z wiersza" in o for o in opisy) and any("Naprawa HTTPS" in o for o in opisy) \
        and any("Wyłączono HTTPS z wiersza" in o for o in opisy)
    assert (dane / "https" / "urzad.crt").exists()  # urząd zostaje


def test_aktualizacja_nie_wlacza_https_i_zachowuje_wlasny_certyfikat(tmp_path):
    from test_posrednik import certyfikat
    # 1.1.2 bez certyfikatu: HTTPS wyłączony
    dane = baza("1.1.2", tmp_path / "a" / "dane")
    with Serwer(dane) as s:
        assert ustawienie(s, "https_mode") == "off" and ustawienie(s, "https_require") == "0"
        assert s.q("select count(*) from employees")[0][0] > 0
    # 1.1.2 z własnym certyfikatem (działał na porcie programu i zamykał HTTP) → własny certyfikat na porcie HTTPS,
    # wymóg HTTPS włączony, HTTP z sieci zamknięte
    dane = baza("1.1.2", tmp_path / "b" / "dane")
    cert, key = certyfikat(tmp_path)
    import sqlite3
    P = wolny_port()
    con = sqlite3.connect(dane / "niezapominajka.db")
    for k_, v in (("https_cert", str(cert)), ("https_key", str(key)), ("https_port", str(P))):
        con.execute("insert or replace into settings(key,value) values(?,?)", (k_, v))
    con.commit()
    con.close()
    with Serwer(dane, host="0.0.0.0") as s:
        assert ustawienie(s, "https_mode") == "manual" and ustawienie(s, "https_require") == "1"
        ctx = ssl.create_default_context(cafile=str(cert))
        ctx.check_hostname = False
        for _ in range(40):
            try:
                assert httpx.get(f"https://127.0.0.1:{P}/logowanie", verify=ctx,
                                 headers={"Host": "127.0.0.1"}).status_code == 200
                break
            except httpx.HTTPError:
                time.sleep(.25)
        else:
            raise AssertionError(s.tekst()[-2000:])
        brama_zamknieta(s)
        # plik certyfikatu znika → HTTPS nie działa, HTTP z sieci nadal zamknięte
        Path(cert).unlink()
    with Serwer(dane, host="0.0.0.0") as s:
        brama_zamknieta(s)
        assert "HTTPS nie działa" in s.tekst()


@pytest.mark.skipif(not os.environ.get("NIEZAPOMINAJKA_TEST_STARA_120"), reason="podaj folder z testową 1.2.0 (commit 637d9a1)")
def test_aktualizacja_z_testowej_1_2_0(tmp_path):
    """Baza przygotowana przez testową 1.2.0 (bez HTTPS) – dane zostają, HTTPS wyłączony."""
    stara = Path(os.environ["NIEZAPOMINAJKA_TEST_STARA_120"])
    dane = baza("1.1.2", tmp_path / "dane")
    e = {k: v for k, v in os.environ.items() if not k.startswith("NIEZAPOMINAJKA_")}
    r = subprocess.run([PYTHON, "-c", "from app import db; db.init(); print(db.one('select count(*) n from employees')['n'])"],
                       cwd=stara, env={**e, "NIEZAPOMINAJKA_DANE": str(dane)}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    przed = int(r.stdout.split()[-1])
    with Serwer(dane) as s:
        assert s.q("select count(*) from employees")[0][0] == przed
        assert ustawienie(s, "https_mode") == "off"
        assert "Wyloguj" in Klient(s, "szef").get("/").text
