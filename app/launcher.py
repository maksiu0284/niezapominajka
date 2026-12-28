"""Niezapominajka – uruchamianie serwera: konsola, ikona w zasobniku (Windows) i okno (Linux).

Copyright (C) 2026 Maksymilian Staszewski – licencja GNU AGPL v3 lub nowsza.
"""
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from . import config, db, https_lan, kod_instalacyjny, sekrety, services as svc


EXIT_NEWER_DATABASE = 3  # ten sam kod w niezapominajka.service (bez ponawiania startu)


def local_url():
    """Na tym komputerze program zawsze działa po HTTP (port 8000) – także przy włączonym HTTPS dla sieci."""
    return f"http://localhost:{config.PORT}"


def _port_busy():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", config.PORT)) == 0


def _is_ours():
    """Czy na porcie działa już Niezapominajka (np. druga próba uruchomienia)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{config.PORT}/manifest.webmanifest", timeout=2) as r:
            return config.APP_NAME.encode() in r.read(4000)
    except Exception:  # nosec B110
        return False


def _install_code():
    """Z3: przed utworzeniem właściciela – kod instalacyjny do kreatora (plik w folderze danych + konsola)."""
    if db.one("SELECT id FROM users WHERE role='owner' LIMIT 1"):
        kod_instalacyjny.remove()
        return None
    return kod_instalacyjny.ensure()


def start_url():
    """Adres otwierany po starcie; przy pierwszym uruchomieniu – kreator z kodem w części po # (nie trafia do serwera)."""
    code = _install_code()
    return local_url() + (f"/kreator#kod={code}" if code else "")


def make_server():
    db.init()
    from .main import app
    return https_lan.make_http_server(app)


def banner():
    lines = [f"{config.APP_NAME} {config.APP_VERSION}", f"Dane programu: {config.DATA_DIR}",
             f"Na tym komputerze: {local_url()}"]
    code = _install_code()
    if code:
        lines.append(f"Kod instalacyjny do kreatora: {code}  (także w pliku {kod_instalacyjny.path()})")
    s = db.get_settings()
    if config.HOST not in ("127.0.0.1", "localhost"):
        if https_lan.mode(s) != "off":
            lines.append(f"W sieci firmowej (HTTPS, port {https_lan.port(s)}): "
                         + (svc.lan_url() if https_lan.STAN["aktywny"] else "nie działa – szczegóły wyżej"))
            lines.append(f"Instrukcja certyfikatu dla telefonu: {svc.lan_help_url()}")
            if not https_lan.required(s):
                lines.append(f"Zwykłe HTTP z sieci nadal działa: http://{svc.lan_address()}:{config.PORT} (hasła bez szyfrowania)")
        else:
            lines.append(f"W sieci firmowej (telefon, inne komputery): {svc.lan_url()}")
    else:
        lines.append("Tylko ten komputer (nasłuch na 127.0.0.1) – dostęp z sieci przez Tailscale albo Cloudflare.")
    return lines


def _message(title, text):
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)
            return
        except Exception:
            pass
    print(f"{title}: {text}", file=sys.stderr)


# ---------------------------------------------------------------- konsola

def run_console(open_browser=False):
    if _port_busy():
        print(f"Port {config.PORT} jest zajęty. Program już działa albo port używa inny program. "
              f"Uruchom z opcją --port, np. --port 8080.")
        return 1
    try:
        server = make_server()
    except db.NewerDatabase as exc:
        print(exc, file=sys.stderr)
        return EXIT_NEWER_DATABASE
    except sekrety.KeyProblem as exc:
        print(exc, file=sys.stderr)
        return sekrety.EXIT_KEY_PROBLEM
    def _banner():
        print(flush=True)
        for line in banner():
            print("  " + line, flush=True)
        print("  Zatrzymanie: Ctrl+C\n", flush=True)
    server.po_starcie = _banner
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(start_url())).start()
    server.run()
    return 0


# ---------------------------------------------------------------- tryb okienkowy

def _open_folder(path):
    path = str(path)
    try:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            env = dict(os.environ)
            for k in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH"):
                env.pop(k, None)
            subprocess.Popen(["xdg-open", path], env=env)
    except Exception as exc:  # pragma: no cover
        _message(config.APP_NAME, f"Nie można otworzyć folderu: {exc}")


def _open_browser(url):
    if os.environ.get("APPIMAGE"):
        # Przeglądarka nie może dziedziczyć bibliotek z obrazu AppImage.
        env = dict(os.environ)
        for k in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH", "TCL_LIBRARY", "TK_LIBRARY"):
            env.pop(k, None)
        try:
            subprocess.Popen(["xdg-open", url], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            pass
    webbrowser.open(url)


def run_desktop(open_browser=True):
    if _port_busy():
        if _is_ours():
            code = kod_instalacyjny._read()
            _open_browser(local_url() + (f"/kreator#kod={code}" if code else ""))
            return 0
        _message(config.APP_NAME, f"Port {config.PORT} jest zajęty przez inny program. "
                                  f"Uruchom Niezapominajkę z opcją --port, np. --port 8080.")
        return 1
    try:
        server = make_server()
    except db.NewerDatabase as exc:
        _message(config.APP_NAME, str(exc))
        return EXIT_NEWER_DATABASE
    except sekrety.KeyProblem as exc:
        _message(config.APP_NAME, str(exc))
        return sekrety.EXIT_KEY_PROBLEM
    t = threading.Thread(target=server.run, name="serwer", daemon=True)
    t.start()
    for _ in range(150):
        if getattr(server, "gotowy", False) or not t.is_alive():
            break
        time.sleep(0.1)
    if not getattr(server, "gotowy", False):
        _message(config.APP_NAME, f"Nie udało się uruchomić serwera. Szczegóły w pliku {config.LOG_FILE}.")
        return 1
    if open_browser:
        _open_browser(start_url())

    def stop():
        server.should_exit = True
        t.join(timeout=10)

    if os.name == "nt":
        try:
            return _tray(stop)
        except Exception as exc:
            print(f"Ikona w zasobniku niedostępna: {exc}")
    try:
        return _window(stop)
    except Exception as exc:
        print(f"Okno niedostępne ({exc}) – serwer działa w tle. Zatrzymanie: Ctrl+C.")
        try:
            while t.is_alive():
                t.join(1)
        except KeyboardInterrupt:
            stop()
        return 0


def _icon_path(name):
    return config.BASE_DIR / "static" / "icons" / name


def _tray(stop):
    import pystray
    from PIL import Image

    image = Image.open(_icon_path("icon-192.png"))

    def show_address(icon, item):
        threading.Thread(target=_show_address, daemon=True).start()

    def _show_address():
        extra = ""
        if https_lan.mode() != "off":
            extra = (f"\n\nCertyfikat dla telefonu (instrukcja): {svc.lan_help_url()}"
                     + ("" if https_lan.STAN["aktywny"] else f"\nUWAGA: HTTPS nie działa: {https_lan.STAN['problem']}"))
        _message(config.APP_NAME, "Adres dla telefonu i innych komputerów w sieci firmowej:\n\n"
                 f"{svc.lan_url()}{extra}\n\nNa telefonie otwórz go w przeglądarce i wybierz „Dodaj do ekranu głównego”.")

    def quit_app(icon, item):
        icon.visible = False
        stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Otwórz Niezapominajkę", lambda i, it: _open_browser(local_url()), default=True),
        pystray.MenuItem("Adres dla telefonu", show_address),
        pystray.MenuItem("Folder danych", lambda i, it: _open_folder(config.DATA_DIR)),
        pystray.MenuItem("Pomoc", lambda i, it: _open_browser(local_url() + "/pomoc")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Zakończ", quit_app),
    )
    icon = pystray.Icon("niezapominajka", image, f"{config.APP_NAME} {config.APP_VERSION} – działa", menu)
    icon.run()
    return 0


def _window(stop):
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(config.APP_NAME)
    root.resizable(False, False)
    try:
        root.iconphoto(True, tk.PhotoImage(file=str(_icon_path("icon-192.png"))).subsample(3, 3))
    except Exception:
        pass
    frm = ttk.Frame(root, padding=18)
    frm.grid()
    ttk.Label(frm, text=f"{config.APP_NAME} {config.APP_VERSION}", font=("TkDefaultFont", 13, "bold")).grid(column=0, row=0, columnspan=3, sticky="w")
    ttk.Label(frm, text="Program działa. Zamknięcie tego okna zatrzymuje program.").grid(column=0, row=1, columnspan=3, sticky="w", pady=(2, 10))
    ttk.Label(frm, text="Na tym komputerze:").grid(column=0, row=2, sticky="w")
    e1 = ttk.Entry(frm, width=36)
    e1.insert(0, local_url())
    e1.configure(state="readonly")
    e1.grid(column=1, row=2, columnspan=2, sticky="we", pady=2)
    ttk.Label(frm, text="Telefon / sieć firmowa:").grid(column=0, row=3, sticky="w")
    e2 = ttk.Entry(frm, width=36)
    e2.insert(0, svc.lan_url())
    e2.configure(state="readonly")
    e2.grid(column=1, row=3, columnspan=2, sticky="we", pady=2)
    if https_lan.mode() != "off":
        ttk.Label(frm, text="Certyfikat dla telefonu:").grid(column=0, row=4, sticky="w")
        e3 = ttk.Entry(frm, width=36)
        e3.insert(0, svc.lan_help_url() if https_lan.STAN["aktywny"] else "HTTPS nie działa: " + https_lan.STAN["problem"])
        e3.configure(state="readonly")
        e3.grid(column=1, row=4, columnspan=2, sticky="we", pady=2)
    ttk.Label(frm, text=f"Dane: {config.DATA_DIR}", foreground="#65708A").grid(column=0, row=5, columnspan=3, sticky="w", pady=(6, 12))

    def quit_app():
        root.destroy()

    ttk.Button(frm, text="Otwórz w przeglądarce", command=lambda: _open_browser(local_url())).grid(column=0, row=6, sticky="w")
    ttk.Button(frm, text="Folder danych", command=lambda: _open_folder(config.DATA_DIR)).grid(column=1, row=6)
    ttk.Button(frm, text="Zakończ", command=quit_app).grid(column=2, row=6, sticky="e")
    root.protocol("WM_DELETE_WINDOW", quit_app)
    root.mainloop()
    stop()
    return 0
