"""Przypadki testowe liczone kodem wersji na komputer (Niezapominajka 1.2.0).

Uruchom w katalogu ze źródłami 1.2.0:  python3 wektory_z_komputera.py ŚCIEŻKA_DO/wektory.json
Aplikacja na telefon porównuje z nimi swoje wyniki (test/zgodnosc_test.dart).
"""
import json, os, random, sqlite3, sys, tempfile
from datetime import date, timedelta

os.environ.setdefault("NIEZAPOMINAJKA_DANE", tempfile.mkdtemp())
sys.path.insert(0, os.getcwd())
from app import services as svc, leave, history, files, config, db  # noqa: E402

rnd = random.Random(20261228)
out = {"zrodlo": f"Niezapominajka {config.APP_VERSION}"}

# --- okresy (terminy cykliczne)
okresy = []
starty = [date(2024, 1, 31), date(2024, 2, 29), date(2023, 2, 28), date(2025, 12, 31), date(2026, 8, 31), date(2000, 2, 29)]
starty += [date(2000, 1, 1) + timedelta(days=rnd.randrange(0, 40000)) for _ in range(300)]
for d in starty:
    for unit in ("days", "months", "years"):
        for v in (1, 2, 3, 5, 6, 11, 12, 13, 24, 25, 100, 400):
            r = svc.add_interval(d, v, unit)
            okresy.append([d.isoformat(), v, unit, r.isoformat() if r else None])
okresy.append(["2026-01-01", 0, "months", None])
out["okresy"] = okresy

# --- statusy terminów
class Dzis(date):
    teraz = date(2026, 12, 28)
    @classmethod
    def today(cls):
        return cls.teraz

svc.date = Dzis
statusy = []
for _ in range(600):
    due = Dzis.teraz + timedelta(days=rnd.randrange(-60, 120))
    rem = rnd.choice([None, 0, 1, 7, 14, 30, 60])
    st = {"urgent_days": str(rnd.choice([0, 3, 7, 14])), "remind_days": str(rnd.choice([7, 30, 45]))}
    status = rnd.choice(["open", "open", "open", "done"])
    t = {"status": status, "due_date": due.isoformat(), "remind_days": rem}
    statusy.append([t, st, svc.term_status(t, st)])
out["statusy_dzis"] = Dzis.teraz.isoformat()
out["statusy"] = statusy
out["ile_zostalo"] = [[n, svc.left_label(n)] for n in range(-20, 40)] + [[None, svc.left_label(None)]]

# --- święta
out["swieta"] = {y: leave.holidays(y) for y in range(2000, 2101)}

# --- liczniki urlopów
conn = sqlite3.connect(":memory:")
conn.row_factory = sqlite3.Row
conn.executescript("""
CREATE TABLE leave_limits(employee_id INT, year INT, days INT, on_demand INT, carry_over INT, PRIMARY KEY(employee_id,year));
CREATE TABLE leaves(id INTEGER PRIMARY KEY, employee_id INT, kind TEXT);
CREATE TABLE leave_days(employee_id INT, day TEXT, leave_id INT, PRIMARY KEY(employee_id, day));
""")
leave.db.query = lambda sql, params=(): [dict(r) for r in conn.execute(sql, params).fetchall()]
leave.date = Dzis
kinds = list(config.LEAVE_KINDS)
scen = []
for emp in range(1, 41):
    limity = {}
    for y in range(2023, 2028):
        if rnd.random() < 0.8:
            carry = rnd.choice([None, None, None, 0, 3, 10])
            limity[y] = (rnd.choice([0, 20, 26]), rnd.choice([0, 4, 2]), carry)
            conn.execute("INSERT INTO leave_limits VALUES(?,?,?,?,?)", (emp, y, *limity[y]))
    dni = []
    used = set()
    for _ in range(rnd.randrange(0, 6)):
        kind = rnd.choice(kinds)
        lid = conn.execute("INSERT INTO leaves(employee_id,kind) VALUES(?,?)", (emp, kind)).lastrowid
        start = date(2023, 1, 1) + timedelta(days=rnd.randrange(0, 365 * 5))
        for i in range(rnd.randrange(1, 15)):
            d = (start + timedelta(days=i)).isoformat()
            if d in used:
                continue
            used.add(d)
            conn.execute("INSERT INTO leave_days VALUES(?,?,?)", (emp, d, lid))
            dni.append([d, kind])
    for carry_first in (True, False):
        calc = leave.balances(carry_first, emp)
        for y in range(2023, 2029):
            scen.append({"limity": {str(k): list(v) for k, v in limity.items()}, "dni": dni, "rok": y,
                         "najpierw_zalegle": carry_first, "wynik": calc(emp, y)})
out["urlopy_dzis"] = Dzis.teraz.isoformat()
out["urlopy"] = scen

# --- dni robocze z zakresu nie istnieją na komputerze (tylko kalendarz); opis okresów:
out["opis_dni"] = []
for _ in range(50):
    s = date(2026, 1, 1) + timedelta(days=rnd.randrange(0, 700))
    ds = sorted({(s + timedelta(days=rnd.randrange(0, 20))).isoformat() for _ in range(rnd.randrange(1, 10))})
    out["opis_dni"].append([ds, leave.describe(ds)])

# --- historia serwisowa: podpowiedź rodzaju
nazwy = [c[1] for c in config.DEFAULT_CATEGORIES] + ["Wymiana oleju", "Naprawa skrzyni", "Dozór techniczny", "Rata za ciągnik",
         "Polisa OC", "Opłata za autostradę", "Badanie techniczne", "Koła zimowe", "Udt wózka", "Remont silnika", "Usterka hamulców"]
out["podpowiedz"] = [[n, list(history.suggest(n, set(config.HISTORY_KINDS)))] for n in nazwy]

# --- sprawdzanie plików
probki = {
    "a.pdf": b"%PDF-1.7 abc", "a.jpg": b"\xff\xd8\xff\xe0", "a.png": b"\x89PNG\r\n\x1a\n...", "a.gif": b"GIF89a..",
    "a.webp": b"RIFF\x00\x00\x00\x00WEBPVP8", "a.docx": b"PK\x03\x04..", "a.xls": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1..",
    "a.rtf": b"{\\rtf1", "a.txt": "zażółć gęślą jaźń".encode(), "b.txt": "zażółć".encode("cp1250"), "c.txt": b"\x00\x01",
    "a.heic": b"\x00\x00\x00\x18ftypheic", "zly.pdf": b"<html>", "a.svg": b"<svg/>", "a.html": b"<html>", "a.exe": b"MZ",
    "zly.png": b"\xff\xd8\xff", "a.csv": b"a;b\n1;2",
}
wyn = []
for n, d in probki.items():
    try:
        wyn.append([n, list(d), files.check_upload(n, d, config.ALLOWED_EXTENSIONS)])
    except ValueError:
        wyn.append([n, list(d), None])
out["pliki"] = wyn
out["telefony"] = [[p, svc.normalize_phone(p)] for p in ["111111111", "111 111 112", "0048111111113", "+48 111-111-114", "", "12345"]]

with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False)
print("zapisano", sys.argv[1], {k: len(v) for k, v in out.items() if isinstance(v, (list, dict))})
