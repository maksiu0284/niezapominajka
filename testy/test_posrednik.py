"""Tryb zdalny bez internetu: klient z innego adresu niż 127.0.0.1 i pośrednik HTTPS na tym samym komputerze
(jak Tailscale Serve albo cloudflared), z poprawnymi i fałszywymi nagłówkami. Tylko fikcyjne dane."""
import asyncio
import datetime
import socket
import ssl
import threading
import time

import httpx
import pytest

from atak import Firma, Przegladarka

TAILNET_IP = "100.64.0.7"          # fikcyjny adres klienta, który „dopisuje” pośrednik
NAZWA = "posrednik.fikcja.test"   # fikcyjna nazwa pośrednika


def adres_lan():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") else ip


def certyfikat(folder):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, NAZWA)])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(NAZWA)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    c, k = folder / "cert.pem", folder / "key.pem"
    c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    k.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    return c, k


class Posrednik:
    """Pośrednik HTTPS → HTTP: dopisuje X-Forwarded-For (adres klienta) i ustawia X-Forwarded-Proto: https,
    tak jak robią to Tailscale Serve i cloudflared. Każde żądanie w osobnym połączeniu."""

    def __init__(self, cel_port, cert, key):
        self.cel = cel_port
        self.ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        self.ctx.load_cert_chain(cert, key)
        self.loop = asyncio.new_event_loop()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]

    async def _obsluz(self, r, w):
        try:
            head = await r.readuntil(b"\r\n\r\n")
            linie = head.decode("latin-1").split("\r\n")[:-2]
            start, hdr = linie[0], []
            xff = None
            for l in linie[1:]:
                k, _, v = l.partition(":")
                kl = k.strip().lower()
                if kl == "x-forwarded-for":
                    xff = v.strip()
                elif kl in ("x-forwarded-proto", "connection"):
                    continue
                else:
                    hdr.append(l)
            hdr.append("X-Forwarded-For: " + (f"{xff}, {TAILNET_IP}" if xff else TAILNET_IP))
            hdr.append("X-Forwarded-Proto: https")
            hdr.append("Connection: close")
            dl = next((int(l.split(":", 1)[1]) for l in hdr if l.lower().startswith("content-length:")), 0)
            body = await r.readexactly(dl) if dl else b""
            ur, uw = await asyncio.open_connection("127.0.0.1", self.cel)
            uw.write(("\r\n".join([start] + hdr) + "\r\n\r\n").encode("latin-1") + body)
            await uw.drain()
            while chunk := await ur.read(65536):
                w.write(chunk)
                await w.drain()
            uw.close()
        except (asyncio.IncompleteReadError, ConnectionError, ssl.SSLError):
            pass
        finally:
            w.close()

    def __enter__(self):
        ready = threading.Event()

        def run():
            asyncio.set_event_loop(self.loop)
            self.srv = self.loop.run_until_complete(
                asyncio.start_server(self._obsluz, "127.0.0.1", self.port, ssl=self.ctx))
            ready.set()
            self.loop.run_forever()
        self.t = threading.Thread(target=run, daemon=True)
        self.t.start()
        ready.wait(10)
        return self

    def __exit__(self, *a):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.t.join(5)


@pytest.fixture(scope="module")
def firma(tmp_path_factory):
    with Firma(tmp_path_factory.mktemp("zdalny") / "dane", host="0.0.0.0") as f:
        yield f
        assert "Traceback" not in f.s.tekst(), f.s.tekst()[-3000:]


def nieudane_ip(firma, login):
    return [r[0] for r in firma.s.q("select ip from audit_log where action='login_failed' and username=? "
                                    "order by id desc", login)]


def test_klient_z_sieci_lan_i_falszywe_naglowki(firma):
    lan = adres_lan()
    if not lan:
        pytest.skip("brak adresu sieciowego innego niż 127.0.0.1")
    k = Przegladarka(firma.s.port, host=lan, https=False, headers={"X-Forwarded-For": "127.0.0.1",
                                                       "X-Forwarded-Proto": "https"})
    r = k.get("/logowanie")
    assert r.status_code == 200
    # Fałszywe nagłówki z sieci nie robią z klienta „tego komputera” ani połączenia HTTPS
    r = k.post("/logowanie", {"username": "mechanik", "password": "zle-haslo-111111111"})
    assert nieudane_ip(firma, "mechanik")[0] == lan
    login, pw = firma.konta["mechanik"]
    r = k.zaloguj(login, pw)
    assert "Wyloguj" in r.text
    set_cookie = " ".join(v for kk, v in r.history[0].headers.multi_items() if kk.lower() == "set-cookie") \
        if r.history else ""
    assert "Secure" not in set_cookie
    # mechanik z sieci nie widzi polis ani kosztów
    for url in ("/", f"/m/vehicles/{firma.ids['v1']}", "/szukaj?q=" + firma.z["polisa"][:12]):
        t = k.get(url).text
        for z in ("polisa", "polisa_nr", "ac", "notatka", "zwolnienie"):
            assert firma.z[z] not in t, (url, z)
    # Nieznana nazwa w Host z sieci jest odrzucana
    r = httpx.get(f"http://{lan}:{firma.s.port}/logowanie", headers={"Host": "zly.fikcja.test"})
    assert r.status_code == 400


def test_posrednik_https(firma, tmp_path):
    cert, key = certyfikat(tmp_path)
    with Posrednik(firma.s.port, cert, key) as p:
        ctx = ssl.create_default_context(cafile=str(cert))

        def klient(headers=None):
            k = Przegladarka(p.port, https=False)
            k.c = httpx.Client(base_url=f"https://127.0.0.1:{p.port}", follow_redirects=True, timeout=60,
                               verify=ctx, headers={"Host": NAZWA, **(headers or {})})
            return k
        # certyfikat jest wystawiony na NAZWA – sprawdzanie nazwy wyłączamy tylko dla adresu 127.0.0.1
        ctx.check_hostname = False
        # 1. Nazwa pośrednika nieznana programowi → odrzucenie
        r = klient().get("/logowanie")
        assert r.status_code == 400
        # 2. Właściciel dopisuje nazwę (jak w Panel → Ustawienia → Bezpieczeństwo); lista odświeża się co 30 s
        firma.s.q("insert into settings(key, value) values('allowed_hosts', ?) "
                  "on conflict(key) do update set value=excluded.value", NAZWA)
        time.sleep(31)
        k = klient(headers={"X-Forwarded-For": "1.2.3.4"})
        r = k.get("/logowanie")
        assert r.status_code == 200
        assert firma.z["firma"] not in r.text
        k.post("/logowanie", {"username": "kierowca", "password": "zle-haslo-111111111"})
        # adres z fałszywego nagłówka klienta nie zastępuje adresu podanego przez pośrednika
        assert nieudane_ip(firma, "kierowca")[0] == TAILNET_IP
        login, pw = firma.konta["kierowca"]
        k.get("/logowanie")
        r = k.c.post("/logowanie", data={"csrf": k.tok, "username": login, "password": pw}, follow_redirects=False)
        cookies = " ".join(v for kk, v in r.headers.multi_items() if kk.lower() == "set-cookie")
        assert "Secure" in cookies and "HttpOnly" in cookies
        r = k.get("/")
        assert "Wyloguj" in r.text
        for z in ("polisa", "polisa_nr", "notatka", "zwolnienie", "koszt"):
            assert firma.z[z] not in r.text, z
        # 3. Fałszywy Host przez pośrednika nadal odrzucany
        r = klient(headers={"Host": "zly.fikcja.test"}).get("/logowanie")
        assert r.status_code == 400
