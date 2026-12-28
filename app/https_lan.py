"""Niezapominajka – HTTPS w sieci lokalnej (od 1.2.0).

- Program sam tworzy lokalny urząd certyfikacji (CA) i certyfikat serwera (biblioteka cryptography).
- Urząd ma ograniczenie nazw (Name Constraints): adresy prywatne, nazwy lokalne i nazwy tego serwera,
  oraz zakaz urzędów pośrednich (pathLenConstraint = 0). Nie podpisze się pod obcą stronę.
- HTTPS działa na osobnym porcie (domyślnie 8443). Port 8000 na tym komputerze (localhost) zostaje po HTTP
  dla Tailscale, Cloudflare i lokalnej naprawy.
- Po „Wymagaj HTTPS” port 8000 od strony sieci pokazuje tylko instrukcję i publiczny certyfikat urzędu.
- Klucze prywatne leżą w folderze danych jako PEM zaszyfrowany hasłem wyprowadzonym z klucza sekretów
  (ten sam klucz co dla haseł w bazie, poza folderem danych). Biblioteka ssl czyta je bez pliku jawnego.
- Błąd certyfikatu nigdy nie przełącza programu po cichu na HTTP dla sieci.

Ręcznie podany certyfikat (Panel → HTTPS → Własny certyfikat) działa tak samo: na porcie HTTPS.
"""
import asyncio
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import os
import socket
import ssl
import threading
from pathlib import Path

from . import config, db, sekrety

DEFAULT_PORT = 8443
CA_DAYS = 3650           # urząd: 10 lat
SERVER_DAYS = 397        # certyfikat serwera: najwyżej 397 dni
RENEW_DAYS = 30          # odnowienie certyfikatu serwera na 30 dni przed końcem
ALERT_DAYS = (90, 30, 7)  # przypomnienia o końcu ważności urzędu i własnego certyfikatu
LOOPBACK = ("127.0.0.1", "::1")

CA_CRT, CA_KEY, SRV_CRT, SRV_KEY = "urzad.crt", "urzad.key", "serwer.crt", "serwer.key"
KEY_FILES = (CA_KEY, SRV_KEY)

PRIVATE_NETS = tuple(ipaddress.ip_network(x) for x in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16", "100.64.0.0/10",
    "::1/128", "fc00::/7", "fe80::/10"))
# Nazwy lokalne, pod które urząd może wystawiać certyfikaty (obejmuje też poddomeny).
LOCAL_SUFFIXES = ("localhost", "local", "lan", "internal", "home.arpa")
# Nazwy jednoczłonowe, które są domenami publicznymi – nigdy nie trafiają do ograniczeń urzędu.
PUBLIC_TLDS = {"com", "net", "org", "pl", "eu", "de", "uk", "us", "io", "app", "dev", "info", "biz", "co", "cloud",
               "online", "site", "xyz", "me", "tv", "gov", "edu", "mil", "int", "arpa"}

MODES = {"off": "Wyłączony", "local": "Lokalny urząd programu", "manual": "Własny certyfikat"}

# Stan nasłuchu HTTPS w tym procesie (ustawia sterownik).
STAN = {"aktywny": False, "problem": "", "port": None, "od": ""}


class Problem(Exception):
    """Czytelny opis, czemu HTTPS nie może działać."""


# ---------------------------------------------------------------- ustawienia
def folder() -> Path:
    return config.DATA_DIR / "https"


def mode(s=None) -> str:
    s = s if s is not None else db.get_settings()
    m = s.get("https_mode") or "off"
    return m if m in MODES else "off"


def port(s=None) -> int:
    s = s if s is not None else db.get_settings()
    try:
        p = int(s.get("https_port") or DEFAULT_PORT)
    except ValueError:
        p = DEFAULT_PORT
    return p if 1 <= p <= 65535 else DEFAULT_PORT


def required(s=None) -> bool:
    """Czy port HTTP od strony sieci jest zamknięty (wymóg HTTPS)."""
    s = s if s is not None else db.get_settings()
    return mode(s) != "off" and s.get("https_require") == "1"


def from_network_http(scope) -> bool:
    """Żądanie z innego urządzenia przez zwykłe HTTP (port 8000). Liczy się adres połączenia, nie nagłówki."""
    if scope.get("nz_kanal", "http") != "http":
        return False
    peer = scope.get("nz_peer")
    if peer is None:
        peer = (scope.get("client") or ("", 0))[0]
    return peer not in LOOPBACK


def direct_tls_from_network(scope) -> bool:
    peer = scope.get("nz_peer") or (scope.get("client") or ("", 0))[0]
    return scope.get("nz_kanal") == "https" and peer not in LOOPBACK


# ---------------------------------------------------------------- nazwy i adresy
def _ip(x):
    try:
        return ipaddress.ip_address(x)
    except ValueError:
        return None


def is_private(ip) -> bool:
    ip = _ip(str(ip)) if not isinstance(ip, (ipaddress.IPv4Address, ipaddress.IPv6Address)) else ip
    return bool(ip) and any(ip in n for n in PRIVATE_NETS)


def computer_names():
    out = []
    try:
        h = socket.gethostname().strip().lower().rstrip(".")
        if h and not _ip(h):
            out.append(h)
            if "." not in h:
                out.append(h + ".local")
        f = socket.getfqdn().strip().lower().rstrip(".")
        if f and "." in f and not _ip(f) and f not in out and f != "localhost" and not f.endswith(".in-addr.arpa"):
            out.append(f)
    except OSError:
        pass
    return out


def lan_ips():
    """Prywatne adresy IP tego komputera (trasa domyślna, kilka sieci, nazwa komputera)."""
    found = []
    for probe in ("10.255.255.255", "192.168.255.255", "172.31.255.255", "100.100.100.100"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 1))
                found.append(s.getsockname()[0])
        except OSError:
            pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            found.append(info[4][0].split("%")[0])
    except OSError:
        pass
    out = []
    for x in found:
        ip = _ip(x)
        if ip and is_private(ip) and not ip.is_loopback and str(ip) not in out:
            out.append(str(ip))
    return out


def allowed_entries(s):
    """Nazwy i adresy z „Dozwolonych adresów” (Panel → Ustawienia → Bezpieczeństwo)."""
    from urllib.parse import urlparse
    names, ips = [], []
    for x in (s.get("allowed_hosts") or "").replace(";", ",").replace("\n", ",").split(","):
        x = x.strip().lower()
        if not x:
            continue
        try:
            host = urlparse("//" + x).hostname or x
        except ValueError:
            continue
        host = host.rstrip(".")
        if _ip(host):
            if is_private(host) and host not in ips:
                ips.append(host)
        elif host and host not in names:
            names.append(host)
    return names, ips


def planned(s=None):
    """Lista nazw i adresów do certyfikatu serwera (pokazywana przed utworzeniem)."""
    s = s if s is not None else db.get_settings()
    dns = ["localhost"] + computer_names()
    an, ai = allowed_entries(s)
    dns += [n for n in an if n not in dns]
    ips = ["127.0.0.1", "::1"] + lan_ips()
    ips += [i for i in ai if i not in ips]
    return {"dns": dns, "ip": ips}


def _constraint_names(s):
    """Nazwy DNS, które urząd może podpisywać (razem z poddomenami)."""
    names = list(LOCAL_SUFFIXES)
    an, _ = allowed_entries(s)
    for n in computer_names() + an:
        if any(n == x or n.endswith("." + x) for x in names):
            continue
        if "." not in n and (n in PUBLIC_TLDS or n.startswith("xn--")):
            continue
        names.append(n)
    return names


def _dns_ok(name, permitted):
    return any(name == p or name.endswith("." + p) for p in permitted)


def ca_permits(ca_cert, name):
    from cryptography import x509
    try:
        nc = ca_cert.extensions.get_extension_for_class(x509.NameConstraints).value
    except x509.ExtensionNotFound:
        return False
    ip = _ip(name)
    if ip:
        nets = [g.value for g in (nc.permitted_subtrees or []) if isinstance(g, x509.IPAddress)]
        return any(ip in n for n in nets if n.version == ip.version)
    dns = [g.value.lower() for g in (nc.permitted_subtrees or []) if isinstance(g, x509.DNSName)]
    return _dns_ok(name, dns)


# ---------------------------------------------------------------- pliki i klucze
def _password(name: str) -> bytes:
    """Hasło do zaszyfrowanego PEM klucza – z klucza sekretów (poza folderem danych). Nigdzie nie zapisywane."""
    return hmac.new(sekrety.current_key(), b"niezapominajka-https:" + name.encode(), hashlib.sha256).hexdigest().encode()


def _write(path: Path, data: bytes, private=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(path.parent, 0o700)
    tmp = path.with_name("." + path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _key_pem(key, name):
    from cryptography.hazmat.primitives import serialization
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.BestAvailableEncryption(_password(name)))


def _load_key(path: Path, name):
    from cryptography.hazmat.primitives import serialization
    if not path.exists():
        raise Problem(f"Brak pliku klucza: {path.name}.")
    try:
        return serialization.load_pem_private_key(path.read_bytes(), password=_password(name))
    except (ValueError, TypeError) as exc:
        raise Problem(f"Klucz {path.name} jest uszkodzony albo zaszyfrowany innym kluczem programu.") from exc
    except sekrety.KeyProblem as exc:
        raise Problem(str(exc)) from exc


def _load_cert(path: Path):
    from cryptography import x509
    if not path.exists():
        raise Problem(f"Brak pliku certyfikatu: {path.name}.")
    try:
        return x509.load_pem_x509_certificate(path.read_bytes())
    except ValueError as exc:
        raise Problem(f"Certyfikat {path.name} jest uszkodzony.") from exc


def _now():
    return dt.datetime.now(dt.timezone.utc)


def fingerprint(cert) -> str:
    from cryptography.hazmat.primitives import hashes
    return ":".join(f"{b:02X}" for b in cert.fingerprint(hashes.SHA256()))


def ca_exists():
    return (folder() / CA_CRT).exists()


def load_ca():
    """(certyfikat, klucz) urzędu albo Problem."""
    cert = _load_cert(folder() / CA_CRT)
    key = _load_key(folder() / CA_KEY, CA_KEY)
    if cert.public_key().public_numbers() != key.public_key().public_numbers():
        raise Problem("Klucz urzędu nie pasuje do jego certyfikatu.")
    if cert.not_valid_after_utc <= _now():
        raise Problem("Urząd certyfikacji wygasł. Utwórz nowy urząd i zainstaluj go ponownie na urządzeniach.")
    return cert, key


def ca_cert_pem():
    p = folder() / CA_CRT
    return p.read_bytes() if p.exists() else None


def create_ca(s=None):
    """Nowy urząd. Stary certyfikat serwera jest usuwany (zostanie wystawiony od nowa)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    s = s if s is not None else db.get_settings()
    key = ec.generate_private_key(ec.SECP256R1())
    host = (computer_names() or ["serwer"])[0]
    name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Niezapominajka"),
                      x509.NameAttribute(NameOID.COMMON_NAME, f"Niezapominajka - urzad lokalny ({host})"[:64])])
    now = _now()
    permitted = [x509.DNSName(n) for n in _constraint_names(s)] + [x509.IPAddress(n) for n in PRIVATE_NETS]
    ski = x509.SubjectKeyIdentifier.from_public_key(key.public_key())
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(now + dt.timedelta(days=CA_DAYS))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                         crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.NameConstraints(permitted_subtrees=permitted, excluded_subtrees=None), critical=True)
            .add_extension(ski, critical=False)
            .sign(key, hashes.SHA256()))
    from cryptography.hazmat.primitives import serialization
    _write(folder() / CA_KEY, _key_pem(key, CA_KEY), private=True)
    _write(folder() / CA_CRT, cert.public_bytes(serialization.Encoding.PEM))
    for n in (SRV_CRT, SRV_KEY):
        (folder() / n).unlink(missing_ok=True)
    return cert, key


def server_names(ca_cert, s=None):
    """(nazwy w certyfikacie, nazwy poza ograniczeniami urzędu)."""
    p = planned(s)
    inside, outside = [], []
    for n in p["dns"] + p["ip"]:
        (inside if ca_permits(ca_cert, n) else outside).append(n)
    return inside, outside


def issue_server(ca_cert, ca_key, s=None):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    names, _ = server_names(ca_cert, s)
    key = ec.generate_private_key(ec.SECP256R1())
    now = _now()
    end = min(now + dt.timedelta(days=SERVER_DAYS), ca_cert.not_valid_after_utc - dt.timedelta(minutes=1))
    san = [x509.IPAddress(ipaddress.ip_address(n)) if _ip(n) else x509.DNSName(n) for n in names]
    cn = next((n for n in names if _ip(n) and not _ip(n).is_loopback), names[0] if names else "localhost")
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn[:64])]))
            .issuer_name(ca_cert.subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(hours=1)).not_valid_after(end)
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                         crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))
    _write(folder() / SRV_KEY, _key_pem(key, SRV_KEY), private=True)
    _write(folder() / SRV_CRT, cert.public_bytes(serialization.Encoding.PEM))
    return cert


def cert_names(cert):
    from cryptography import x509
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return []
    return [str(g.value) for g in san]


def needs_renewal(cert, ca_cert, s=None):
    """Powód odnowienia albo pusty napis: koniec ważności blisko, nowy adres komputera, inny urząd."""
    if cert.not_valid_after_utc - _now() < dt.timedelta(days=RENEW_DAYS):
        return "zbliża się koniec ważności"
    if cert.issuer != ca_cert.subject:
        return "certyfikat pochodzi z innego urzędu"
    try:
        cert.verify_directly_issued_by(ca_cert)
    except (ValueError, TypeError, Exception):  # InvalidSignature i inne
        return "certyfikat nie jest podpisany tym urzędem"
    have = set(cert_names(cert))
    want = set(server_names(ca_cert, s)[0])
    if want - have:
        return "zmienił się adres komputera (" + ", ".join(sorted(want - have)) + ")"
    return ""


def _context(certfile, keyfile, password):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.options |= ssl.OP_NO_COMPRESSION
    try:
        ctx.load_cert_chain(str(certfile), str(keyfile), password=password)
    except (OSError, ValueError, ssl.SSLError) as exc:
        raise Problem("Certyfikat i klucz nie pasują do siebie, są uszkodzone albo klucz jest zabezpieczony hasłem.") from exc
    return ctx


def manual_files(s):
    """Sprawdza ręcznie podane pliki. Zwraca (certyfikat x509) albo Problem."""
    from cryptography import x509
    cert, key = (s.get("https_cert") or "").strip(), (s.get("https_key") or "").strip()
    if not cert or not key:
        raise Problem("Nie podano plików certyfikatu i klucza.")
    for p in (cert, key):
        try:
            with open(p, "rb"):
                pass
        except FileNotFoundError:
            raise Problem(f"Nie znaleziono pliku: {p}")
        except OSError:
            raise Problem(f"Program nie może odczytać pliku: {p} (sprawdź uprawnienia i położenie)")
    try:
        c = x509.load_pem_x509_certificates(Path(cert).read_bytes())[0]
    except (ValueError, IndexError):
        raise Problem("Plik certyfikatu jest uszkodzony (oczekiwano PEM).")
    if c.not_valid_after_utc <= _now():
        raise Problem(f"Własny certyfikat wygasł {c.not_valid_after_utc:%Y-%m-%d}.")
    _context(cert, key, lambda: "")
    return c


def check_manual(cert, key):
    """Sprawdzenie plików przy zapisie w panelu. Zwraca opis problemu albo pusty napis."""
    try:
        manual_files({"https_cert": cert, "https_key": key})
        return ""
    except Problem as exc:
        return str(exc)


def prepare(s=None, audit_user=None, ip=None):
    """Przygotowuje certyfikat (odnawia, gdy trzeba i się da) i zwraca kontekst SSL albo Problem."""
    s = s if s is not None else db.get_settings()
    m = mode(s)
    if m == "manual":
        manual_files(s)
        return _context(s["https_cert"].strip(), s["https_key"].strip(), lambda: "")
    if m != "local":
        raise Problem("HTTPS jest wyłączony.")
    srv = None
    try:
        srv = _load_cert(folder() / SRV_CRT)
        _load_key(folder() / SRV_KEY, SRV_KEY)
    except Problem as exc:
        srv_problem = str(exc)
        srv = None
    try:
        ca_cert, ca_key = load_ca()
        ca_problem = ""
    except Problem as exc:
        ca_cert = ca_key = None
        ca_problem = str(exc)
    reason = ""
    if ca_cert is not None:
        reason = "brak lub uszkodzenie certyfikatu serwera" if srv is None else needs_renewal(srv, ca_cert, s)
        if reason:
            srv = issue_server(ca_cert, ca_key, s)
            _log(audit_user, f"Wystawiono nowy certyfikat serwera HTTPS ({reason})", ip)
    elif srv is None:
        raise Problem(f"Urząd certyfikacji nie działa: {ca_problem} Certyfikat serwera też nie: {srv_problem}")
    elif srv.not_valid_after_utc <= _now():
        raise Problem(f"Certyfikat serwera wygasł, a urzędu nie da się użyć: {ca_problem}")
    return _context(folder() / SRV_CRT, folder() / SRV_KEY, _password(SRV_KEY))


def _log(user, text, ip=None):
    from . import security
    try:
        security.audit(user, "https", None, "https", None, text, ip=ip or "program")
    except Exception:  # nosec B110
        pass


def info(s=None):
    """Dane do panelu: urząd, certyfikat serwera, nazwy, odciski. Bez kluczy prywatnych."""
    s = s if s is not None else db.get_settings()
    out = {"mode": mode(s), "port": port(s), "required": required(s), "planned": planned(s), "ca": None,
           "server": None, "manual": None, "outside": [], "problem": STAN["problem"], "active": STAN["aktywny"]}
    try:
        c = _load_cert(folder() / CA_CRT)
        out["ca"] = {"fingerprint": fingerprint(c), "until": c.not_valid_after_utc, "since": c.not_valid_before_utc,
                     "days": (c.not_valid_after_utc - _now()).days}
        out["outside"] = server_names(c, s)[1]
    except Problem:
        pass
    try:
        c = _load_cert(folder() / SRV_CRT)
        out["server"] = {"until": c.not_valid_after_utc, "names": cert_names(c), "fingerprint": fingerprint(c),
                         "days": (c.not_valid_after_utc - _now()).days}
    except Problem:
        pass
    if out["mode"] == "manual":
        try:
            c = manual_files(s)
            out["manual"] = {"until": c.not_valid_after_utc, "days": (c.not_valid_after_utc - _now()).days,
                             "names": cert_names(c)}
        except Problem as exc:
            out["manual"] = {"problem": str(exc)}
    return out


# ---------------------------------------------------------------- kopie zapasowe
def backup_files():
    """Pliki do części ZASZYFROWANEJ kopii (klucze są dodatkowo zaszyfrowane kluczem sekretów)."""
    d = folder()
    return [d / n for n in (CA_CRT, CA_KEY, SRV_CRT, SRV_KEY) if (d / n).exists()]


def reencrypt(old_key: bytes, new_key: bytes):
    """Po zmianie klucza sekretów (przywrócenie kopii bez plików HTTPS) – przeszyfrowanie kluczy prywatnych."""
    from cryptography.hazmat.primitives import serialization
    if old_key == new_key:
        return
    for name in KEY_FILES:
        p = folder() / name
        if not p.exists():
            continue
        pw_old = hmac.new(old_key, b"niezapominajka-https:" + name.encode(), hashlib.sha256).hexdigest().encode()
        try:
            key = serialization.load_pem_private_key(p.read_bytes(), password=pw_old)
        except (ValueError, TypeError):
            continue
        _write(p, _key_pem(key, name), private=True)


# ---------------------------------------------------------------- przypomnienia i odnawianie (zadanie w tle)
def _alert_once(tag, text):
    from . import security
    sent = set(json.loads(db.get_settings().get("https_alerts") or "[]"))
    if tag in sent:
        return
    sent.add(tag)
    db.set_setting("https_alerts", json.dumps(sorted(sent)[-50:]))
    security.alert("https", text)


def expiry_alerts(s=None):
    s = s if s is not None else db.get_settings()
    m = mode(s)
    target = None
    if m == "local":
        try:
            c = _load_cert(folder() / CA_CRT)
            target = ("urzad", c, "Urząd certyfikacji HTTPS")
        except Problem:
            return
    elif m == "manual":
        try:
            from cryptography import x509
            c = x509.load_pem_x509_certificates(Path(s.get("https_cert") or "").read_bytes())[0]
            target = ("wlasny", c, "Własny certyfikat HTTPS")
        except (OSError, ValueError, IndexError):
            return
    if not target:
        return
    tag, c, label = target
    days = (c.not_valid_after_utc - _now()).days
    for limit in ALERT_DAYS:
        if days <= limit:
            _alert_once(f"{tag}:{c.serial_number:x}:{limit}",
                        f"{label} traci ważność {c.not_valid_after_utc:%Y-%m-%d} (za {max(days, 0)} dni). "
                        + ("Utwórz nowy urząd w Panel → HTTPS i zainstaluj go na telefonach i komputerach."
                           if tag == "urzad" else "Wgraj nowy certyfikat i podaj go w Panel → HTTPS."))
            break


def worker_tick(tick):
    """Co 10 minut: odnowienie certyfikatu serwera (koniec ważności, nowy adres IP). Raz na godzinę: przypomnienia."""
    s = db.get_settings()
    if mode(s) == "off":
        return
    if tick % 60 == 7:
        expiry_alerts(s)
    if tick % 10 != 3:
        return
    if mode(s) == "local" and STAN["aktywny"]:
        try:
            ca_cert, _ = load_ca()
            srv = _load_cert(folder() / SRV_CRT)
            reason = needs_renewal(srv, ca_cert, s)
        except Problem:
            return
        if reason:
            print(f"HTTPS: odnawiam certyfikat serwera ({reason}).")
            sterownik.restart_threadsafe()


# ---------------------------------------------------------------- nasłuch HTTPS w działającym serwerze
class Wejscie:
    """Oznacza żądanie: którym portem przyszło (http/https) i z jakiego adresu fizycznie połączenia.
    Nagłówki X-Forwarded-* są uwzględniane wyłącznie od pośrednika na tym samym komputerze (127.0.0.1)."""

    def __init__(self, app, kanal):
        from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
        self.app = ProxyHeadersMiddleware(app, trusted_hosts="127.0.0.1")
        self.kanal = kanal

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            scope["nz_kanal"] = self.kanal
            scope["nz_peer"] = (scope.get("client") or ("", 0))[0]
        await self.app(scope, receive, send)


def port_free(p, host=None):
    host = host or config.HOST
    fam = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(fam, socket.SOCK_STREAM) as s:
        if os.name == "nt":
            s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
        try:
            s.bind((host, p))
            return True
        except OSError:
            return False


def busy_message(p):
    return (f"Port {p} jest zajęty przez inny program. Wybierz inny port HTTPS w Panel → HTTPS "
            f"(na komputerze z programem: http://localhost:{config.PORT}/panel/https; na serwerze bez ekranu: "
            f"sudo niezapominajka-https wlacz --port-https INNY_PORT albo panel przez tunel "
            f"ssh -L 8001:localhost:{config.PORT} UZYTKOWNIK@ADRES i http://localhost:8001/panel/https).")


class Sterownik:
    """Uruchamia, zatrzymuje i restartuje nasłuch HTTPS w pętli serwera HTTP."""

    def __init__(self):
        self.loop = None
        self.app = None
        self.srv = None
        self.sock = None
        self.task = None
        self.lock = threading.Lock()

    async def start(self):
        STAN.update(aktywny=False, problem="", port=None, od="")
        s = db.get_settings()
        if mode(s) == "off":
            return
        p = port(s)
        try:
            ctx = prepare(s)
        except Problem as exc:
            STAN["problem"] = str(exc)
            _report(s)
            return
        import uvicorn
        fam = socket.AF_INET6 if ":" in config.HOST else socket.AF_INET
        sock = socket.socket(fam, socket.SOCK_STREAM)
        bound = False
        for _ in range(10):  # po restarcie system może chwilę trzymać port (Windows)
            try:
                if os.name == "nt":
                    sock.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1)
                else:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((config.HOST, p))
                bound = True
                break
            except OSError:
                sock.close()
                sock = socket.socket(fam, socket.SOCK_STREAM)
                await asyncio.sleep(0.3)
        if not bound:
            sock.close()
            STAN["problem"] = busy_message(p)
            _report(s)
            return
        sock.listen(128)
        sock.setblocking(False)
        cfg = uvicorn.Config(Wejscie(self.app, "https"), host=config.HOST, port=p, lifespan="off", proxy_headers=False,
                             log_level="warning", log_config=None, ssl_context_factory=lambda c, d: ctx,
                             server_header=False)
        cfg.load()
        srv = uvicorn.Server(cfg)
        srv.lifespan = cfg.lifespan_class(cfg)
        await srv.startup(sockets=[sock])
        self.srv, self.sock = srv, sock
        self.task = asyncio.create_task(srv.main_loop())
        STAN.update(aktywny=True, port=p, od=db.now_str())

    async def stop(self):
        """Zamyka nasłuch od razu; trwające żądania (np. to, które zleciło restart) kończą się normalnie."""
        srv, sock, task = self.srv, self.sock, self.task
        self.srv = self.sock = self.task = None
        STAN.update(aktywny=False, port=None)
        if srv is None:
            return
        srv.should_exit = True
        for server in getattr(srv, "servers", []):
            server.close()
        for conn in list(srv.server_state.connections):
            try:
                conn.shutdown()
            except Exception:  # nosec B110
                pass
        if task:
            try:
                await asyncio.wait_for(task, 3)
            except (asyncio.TimeoutError, Exception):  # nosec B110
                pass
        try:
            sock.close()
        except OSError:
            pass

    async def restart(self):
        async with self._alock():
            await self.stop()
            await self.start()

    async def restart_here(self):
        """Z żądania obsługiwanego w pętli serwera (strony panelu)."""
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if self.loop is not None and running is self.loop:
            await self.restart()
        else:
            await asyncio.to_thread(self.restart_threadsafe)

    def _alock(self):
        if not hasattr(self, "_async_lock"):
            self._async_lock = asyncio.Lock()
        return self._async_lock

    def restart_threadsafe(self, timeout=40):
        """Z wątku (strona panelu, zadanie w tle): restart nasłuchu. Bez działającej pętli – tylko sprawdzenie."""
        with self.lock:
            if self.loop is None or not self.loop.is_running():
                STAN.update(aktywny=False, problem="")
                try:
                    if mode() != "off":
                        prepare()
                except Problem as exc:
                    STAN["problem"] = str(exc)
                return
            asyncio.run_coroutine_threadsafe(self.restart(), self.loop).result(timeout)


sterownik = Sterownik()


def _report(s):
    p = STAN["problem"]
    if required(s):
        print(f"UWAGA: HTTPS nie działa: {p}\n  Z innych urządzeń program jest niedostępny (wymagany HTTPS). Na tym "
              f"komputerze otwórz http://localhost:{config.PORT}/panel/https i naciśnij „Napraw”, albo uruchom "
              f"program z opcją --napraw-https.\n  Serwer bez ekranu: sudo niezapominajka-https napraw (albo panel przez "
              f"tunel ssh -L 8001:localhost:{config.PORT} UZYTKOWNIK@ADRES i http://localhost:8001/panel/https).", flush=True)
    else:
        print(f"UWAGA: HTTPS nie działa: {p}\n  Z sieci działa tylko zwykłe HTTP (wymóg HTTPS nie jest włączony). "
              f"Naprawa: http://localhost:{config.PORT}/panel/https albo opcja --napraw-https; serwer bez ekranu: "
              f"sudo niezapominajka-https napraw.", flush=True)


def make_http_server(app):
    """Serwer HTTP na porcie 8000; przy starcie i zatrzymaniu uruchamia i zatrzymuje nasłuch HTTPS."""
    import uvicorn

    class Serwer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.should_exit:
                return
            sterownik.loop = asyncio.get_running_loop()
            sterownik.app = app
            await sterownik.start()
            self.gotowy = True
            hook = getattr(self, "po_starcie", None)
            if hook:
                hook()

        async def shutdown(self, sockets=None):
            await sterownik.stop()
            await super().shutdown(sockets=sockets)

    import sys
    cfg = uvicorn.Config(Wejscie(app, "http"), host=config.HOST, port=config.PORT, proxy_headers=False,
                         log_level="warning", log_config=None if sys.stdout is None else uvicorn.config.LOGGING_CONFIG,
                         server_header=False)
    return Serwer(cfg)


# ---------------------------------------------------------------- wiersz poleceń (serwer bez ekranu: sudo niezapominajka-https)
def _cmd(action: str) -> str:
    """Polecenie do wpisania: na serwerze z paczki – sudo niezapominajka-https, gdzie indziej – opcja programu."""
    if os.environ.get("NIEZAPOMINAJKA_POLECENIE") == "niezapominajka-https":
        return f"sudo niezapominajka-https {action}"
    return {"napraw": "program z opcją --napraw-https"}.get(action, f"program z opcją --https {action}")


SERVER_HINT = ("Panel z innego komputera: ssh -L 8001:localhost:{port} UZYTKOWNIK@ADRES, potem http://localhost:8001/panel/https")


def _cli_init():
    try:
        db.init()
        return None
    except sekrety.KeyProblem as exc:
        print(exc)
        return sekrety.EXIT_KEY_PROBLEM
    except db.NewerDatabase as exc:
        print(exc)
        return 3


def _probe(p):
    """Czy nasłuch HTTPS odpowiada na tym komputerze (uścisk TLS z weryfikacją urzędem programu)."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    pem = ca_cert_pem()
    if mode() == "local" and pem:
        ctx.load_verify_locations(cadata=pem.decode())
        ctx.check_hostname = True
        name = "localhost"
    else:
        ctx.verify_mode = ssl.CERT_NONE
        name = None
    host = "127.0.0.1" if config.HOST in ("0.0.0.0", "127.0.0.1", "") else config.HOST
    try:
        with socket.create_connection((host, p), timeout=3) as raw:
            with ctx.wrap_socket(raw, server_hostname=name) as tls:
                return "działa (" + tls.version() + ")"
    except ssl.SSLCertVerificationError as exc:
        return f"odpowiada, ale certyfikat nie przechodzi weryfikacji ({exc.verify_message})"
    except (OSError, ssl.SSLError):
        return "nie odpowiada (usługa zatrzymana albo HTTPS nie wystartował – zobacz: journalctl -u niezapominajka)"


def _print_qr(text):
    try:
        import segno
        import shutil
        import sys
        if not sys.stdout.isatty() or shutil.get_terminal_size((80, 24)).columns < 60:
            return
        print("Ten sam odcisk jako kod QR – zeskanuj telefonem i porównaj z tekstem na stronie instrukcji:")
        segno.make(text, error="l").terminal(compact=True)
    except Exception:  # nosec B110
        pass


def cli_status(qr=True, short=False):
    err = _cli_init()
    if err is not None:
        return err
    s = db.get_settings()
    m = mode(s)
    p = port(s)
    from . import services as svc
    ip = svc.lan_address()
    if short:
        if m == "off":
            return 0
        if config.HOST in ("127.0.0.1", "localhost"):
            print("UWAGA: program słucha tylko na 127.0.0.1 (--tylko-lokalnie) – HTTPS nie jest dostępny z sieci. "
                  "Zmiana: sudo ./install.sh --cala-siec")
        print(f"HTTPS: https://{ip}:{p}  (instrukcja dla telefonu: http://{ip}:{config.PORT}/https)")
        try:
            print("Odcisk SHA-256 urzędu: " + fingerprint(_load_cert(folder() / CA_CRT)))
        except Problem:
            pass
        return 0
    print(f"HTTPS w sieci lokalnej: {MODES[m]}")
    if m == "off":
        print(f"Program w sieci działa przez zwykłe HTTP: http://{ip}:{config.PORT}")
        print(f"Włączenie: {_cmd('wlacz')}   (albo Panel → HTTPS)")
        if ca_exists():
            print("Urząd z wcześniejszego włączenia jest zachowany – telefony z jego certyfikatem nie wymagają zmian.")
        return 0
    print(f"Adres HTTPS:            https://{ip}:{p}")
    print(f"Instrukcja dla telefonu: http://{ip}:{config.PORT}/https")
    print(f"Wymagaj HTTPS:          {'tak – zwykłe HTTP z sieci zamknięte' if required(s) else 'nie – zwykłe HTTP z sieci nadal działa (hasła bez szyfrowania)'}")
    print(f"Nasłuch HTTPS:          {_probe(p)}")
    if config.HOST in ("127.0.0.1", "localhost"):
        print("UWAGA: program słucha tylko na 127.0.0.1 (--tylko-lokalnie) – HTTPS nie jest dostępny z sieci.")
    rc = 0
    fp = ""
    if m == "local":
        try:
            ca = _load_cert(folder() / CA_CRT)
            fp = fingerprint(ca)
            print(f"Urząd ważny do:         {ca.not_valid_after_utc:%Y-%m-%d} ({(ca.not_valid_after_utc - _now()).days} dni)")
            try:
                load_ca()
            except Problem as exc:
                print(f"PROBLEM z urzędem:      {exc}")
                rc = 1
        except Problem as exc:
            print(f"PROBLEM z urzędem:      {exc}")
            rc = 1
        try:
            srv = _load_cert(folder() / SRV_CRT)
            print(f"Certyfikat serwera do:  {srv.not_valid_after_utc:%Y-%m-%d} ({(srv.not_valid_after_utc - _now()).days} dni)")
            print("Nazwy w certyfikacie:   " + ", ".join(cert_names(srv)))
            try:
                ca_cert, _ = load_ca()
                reason = needs_renewal(srv, ca_cert, s)
                if reason:
                    print(f"Do odnowienia:          {reason} – program zrobi to sam (albo: {_cmd('napraw')})")
            except Problem:
                pass
        except Problem as exc:
            print(f"PROBLEM z certyfikatem serwera: {exc}")
            rc = 1
    else:
        try:
            c = manual_files(s)
            print(f"Własny certyfikat do:   {c.not_valid_after_utc:%Y-%m-%d}; nazwy: " + ", ".join(cert_names(c)))
            fp = fingerprint(c)
        except Problem as exc:
            print(f"PROBLEM z własnym certyfikatem: {exc}")
            rc = 1
    if fp:
        print(f"Odcisk SHA-256:         {fp}")
        print("Porównaj go na telefonie przed instalacją certyfikatu (strona instrukcji pokazuje ten sam odcisk).")
        if qr:
            _print_qr("SHA256 " + fp)
    print(SERVER_HINT.format(port=config.PORT))
    return rc


def cli_enable(p=None):
    err = _cli_init()
    if err is not None:
        return err
    s = db.get_settings()
    p = p or port(s)
    if not 1024 <= p <= 65535 or p == config.PORT:
        print(f"Nieprawidłowy port HTTPS: {p} (1024–65535, inny niż {config.PORT}).")
        return 1
    if mode(s) == "local" and p == port(s):
        print("HTTPS z urzędem programu jest już włączony.")
    else:
        if mode(s) == "off" or p != port(s):
            if not port_free(p):
                print(busy_message(p) + f"\nInny port: {_cmd('wlacz')} --port-https INNY_PORT")
                return 1
    try:
        ca_cert, ca_key = load_ca()
        created = False
    except Problem:
        ca_cert, ca_key = create_ca(s)
        created = True
    issue_server(ca_cert, ca_key, s)
    before = {"https_mode": mode(s), "https_port": s.get("https_port")}
    db.set_setting("https_port", str(p))
    db.set_setting("https_mode", "local")
    from . import security
    security.audit(None, "https", None, "https", None,
                   f"Włączono HTTPS z wiersza poleceń (port {p}, {'nowy urząd' if created else 'istniejący urząd'})",
                   before, {"https_mode": "local", "https_port": str(p)}, ip="wiersz poleceń")
    names, outside = server_names(ca_cert, s)
    print(("Utworzono nowy urząd certyfikacji." if created else "Użyto istniejącego urzędu certyfikacji.")
          + f" HTTPS na porcie {p}. Wymóg HTTPS NIE jest włączony – zwykłe HTTP z sieci nadal działa.")
    print("Certyfikat obejmuje: " + ", ".join(names))
    if outside:
        print("Poza ograniczeniami urzędu (pominięte): " + ", ".join(outside))
    print("Odcisk SHA-256 urzędu: " + fingerprint(ca_cert))
    print(f"Zapora (gdy używasz ufw): sudo ufw allow from 192.168.0.0/16 to any port {p} proto tcp comment \"Niezapominajka HTTPS\"")
    print("Wymóg HTTPS włączysz w panelu (Panel → HTTPS) po pierwszym logowaniu przez HTTPS z telefonu. "
          + SERVER_HINT.format(port=config.PORT))
    return 0


def cli(action, port=None, qr=True, short=False):
    if action == "status":
        return cli_status(qr=qr, short=short)
    if action == "wlacz":
        return cli_enable(port)
    if action == "napraw":
        return cli_repair()
    return cli_disable()


def cli_repair():
    err = _cli_init()
    if err is not None:
        return err
    s = db.get_settings()
    m = mode(s)
    if m == "off":
        print("HTTPS w sieci lokalnej jest wyłączony – nie ma czego naprawiać. Włączysz go w Panel → HTTPS.")
        _log(None, "Naprawa HTTPS z wiersza poleceń: HTTPS wyłączony, bez zmian", "wiersz poleceń")
        return 0
    if m == "manual":
        try:
            manual_files(s)
            print("Własny certyfikat jest w porządku. Uruchom program ponownie.")
            _log(None, "Naprawa HTTPS z wiersza poleceń: własny certyfikat w porządku", "wiersz poleceń")
            return 0
        except Problem as exc:
            print(f"Własny certyfikat nie działa: {exc}\nPodmień pliki albo wyłącz HTTPS: --wylacz-https "
                  "(sieć wróci wtedy do zwykłego HTTP).")
            _log(None, f"Naprawa HTTPS z wiersza poleceń nieudana: {exc}", "wiersz poleceń")
            return 1
    try:
        ca_cert, ca_key = load_ca()
        new_ca = False
    except Problem as exc:
        print(f"Urząd certyfikacji nie działa: {exc}\nTworzę NOWY urząd. Telefony i komputery muszą usunąć stary "
              "certyfikat i zainstalować nowy (instrukcja: adres /https).")
        ca_cert, ca_key = create_ca(s)
        new_ca = True
    issue_server(ca_cert, ca_key, s)
    print("Wystawiono nowy certyfikat serwera. Odcisk urzędu (porównaj na telefonach):\n  " + fingerprint(ca_cert))
    print("Uruchom program ponownie (sudo niezapominajka-https robi to sam).")
    _log(None, "Naprawa HTTPS z wiersza poleceń: " + ("nowy urząd i certyfikat serwera" if new_ca else "nowy certyfikat serwera"),
         "wiersz poleceń")
    return 0


def cli_disable():
    err = _cli_init()
    if err is not None:
        return err
    before = {"https_mode": mode(), "https_require": db.get_settings().get("https_require", "0")}
    db.set_setting("https_mode", "off")
    db.set_setting("https_require", "0")
    from . import security
    security.audit(None, "https", None, "https", None, "Wyłączono HTTPS z wiersza poleceń (--wylacz-https)",
                   before, {"https_mode": "off", "https_require": "0"}, ip="wiersz poleceń")
    print("HTTPS w sieci lokalnej wyłączony. Program w sieci działa znowu przez zwykłe HTTP (hasła bez szyfrowania).\n"
          "Certyfikat urzędu zostaje – ponowne włączenie w Panel → HTTPS nie wymaga instalacji na telefonach.\n"
          "Uruchom program ponownie (sudo niezapominajka-https robi to sam).")
    return 0
