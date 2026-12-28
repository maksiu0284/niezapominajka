"""Niezapominajka – lista dozwolonych adresów (nagłówek Host), od 1.2.0.

Chroni przed atakiem „DNS rebinding”: obca strona w przeglądarce pracownika nie może podszyć się pod program
cudzą nazwą domeny. Dozwolone są:
- adresy IP podane wprost (sieć lokalna, Tailscale 100.64.0.0/10, localhost) – takiej nazwy nie da się przejąć,
- localhost, nazwa komputera (także z .local i pełna nazwa),
- adres z dostępu zdalnego (Panel → Dostęp zdalny, np. nazwa Tailscale albo domena Cloudflare),
- nazwy wpisane ręcznie w Panel → Ustawienia → Bezpieczeństwo.
Naprawa, gdy właściciel się zablokuje: http://localhost:PORT działa zawsze (serwer bez ekranu: tunel
ssh -L 8001:localhost:PORT UZYTKOWNIK@ADRES i http://localhost:8001).
"""
import ipaddress
import socket
import time
from urllib.parse import urlparse

from . import db

_cache = {"t": 0, "names": set()}


def _names():
    now = time.time()
    if now - _cache["t"] < 30:
        return _cache["names"]
    names = {"localhost"}
    try:
        h = socket.gethostname().lower()
        names |= {h, h + ".local", socket.getfqdn().lower()}
    except OSError:
        pass
    s = db.get_settings()
    pub = urlparse((s.get("public_url") or "").strip()).hostname
    if pub:
        names.add(pub.lower())
    for x in (s.get("allowed_hosts") or "").replace(";", ",").replace("\n", ",").split(","):
        x = x.strip().lower()
        if x:
            names.add(urlparse("//" + x).hostname or x)
    _cache.update(t=now, names=names)
    return names


def reset_cache():
    _cache["t"] = 0


def host_name(raw: str):
    raw = (raw or "").strip().lower()
    if not raw:
        return ""
    try:
        return urlparse("//" + raw).hostname or ""
    except ValueError:
        return ""


def allowed(raw_host: str) -> bool:
    name = host_name(raw_host)
    if not name:
        return False
    try:
        ip = ipaddress.ip_address(name)
        return True if ip else False  # adres IP podany wprost – nie da się go przejąć nazwą domeny
    except ValueError:
        pass
    if name.endswith(".localhost"):
        return True
    return name in _names()
