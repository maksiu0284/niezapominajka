"""Niezapominajka – urlopy i nieobecności: limity, liczniki, święta ustawowe.

Zasady:
- liczą się tylko dni zaznaczone w kalendarzu przez uprawnioną osobę, zawsze całe,
- dzień do dziś włącznie = wykorzystany, późniejszy = zaplanowany; oba zmniejszają pozostałą pulę,
- urlop na żądanie zmniejsza i własny limit, i pulę ogólną,
- niewykorzystane dni przechodzą na kolejny rok jako zaległe (można wpisać własną liczbę).
"""
import re
from datetime import date, timedelta

from . import config, db, services as svc

MONTHS = ["", "styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień",
          "październik", "listopad", "grudzień"]
WEEKDAYS = ["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"]


# ---------- ŚWIĘTA USTAWOWE ----------

def easter(year):
    """Niedziela wielkanocna (algorytm Meeusa/Jonesa/Butchera)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def holidays(year):
    e = easter(year)
    out = {
        date(year, 1, 1): "Nowy Rok",
        date(year, 1, 6): "Święto Trzech Króli",
        e: "Wielkanoc",
        e + timedelta(days=1): "Poniedziałek Wielkanocny",
        date(year, 5, 1): "Święto Pracy",
        date(year, 5, 3): "Święto Konstytucji 3 Maja",
        e + timedelta(days=49): "Zesłanie Ducha Świętego",
        e + timedelta(days=60): "Boże Ciało",
        date(year, 8, 15): "Wniebowzięcie NMP",
        date(year, 11, 1): "Wszystkich Świętych",
        date(year, 11, 11): "Święto Niepodległości",
        date(year, 12, 25): "Boże Narodzenie",
        date(year, 12, 26): "Drugi dzień Bożego Narodzenia",
    }
    if year >= 2025:
        out[date(year, 12, 24)] = "Wigilia"
    return {d.isoformat(): n for d, n in sorted(out.items())}


# ---------- DNI ----------

def parse_days(text):
    """Lista dat z pola formularza („2026-12-01,2026-12-02”). Zwraca (posortowane ISO, czy były błędne)."""
    out, bad = set(), False
    for part in re.split(r"[,\s]+", str(text or "")):
        if not part:
            continue
        d = svc.parse_date(part) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", part) else None
        if d and 2000 <= d.year <= 2100:
            out.add(d.isoformat())
        else:
            bad = True
    return sorted(out), bad


def runs(days):
    """Ciągłe okresy z listy dat ISO: [(pierwszy, ostatni)]."""
    out = []
    for iso in sorted(days):
        d = date.fromisoformat(iso)
        if out and d - out[-1][1] == timedelta(days=1):
            out[-1][1] = d
        else:
            out.append([d, d])
    return [tuple(r) for r in out]


def describe(days):
    """„21.12.2026–23.12.2026, 28.12.2026”."""
    return ", ".join(a.strftime("%d.%m.%Y") if a == b else f"{a.strftime('%d.%m.%Y')}–{b.strftime('%d.%m.%Y')}"
                     for a, b in runs(days))


# ---------- WPISY ----------

def can_see(user, perms, employee_id):
    return perms["employees"]["view"] or bool(user.get("employee_id")) and user["employee_id"] == employee_id


def _hidden_kinds(user, perms, employee_id):
    """Zwolnienia lekarskie widzi osoba z prawem edycji oraz sam pracownik."""
    if perms["employees"]["edit"] or user.get("employee_id") == employee_id:
        return set()
    return {k for k, v in config.LEAVE_KINDS.items() if v.get("restricted")}


def entries(user, perms, employee_id=None, start=None, end=None):
    """Wpisy widoczne dla użytkownika. Każdy ma pole days (dni z zakresu start–end)."""
    sql = ("SELECT l.*, d.day, e.first_name, e.last_name FROM leave_days d JOIN leaves l ON l.id=d.leave_id "
           "JOIN employees e ON e.id=l.employee_id WHERE 1=1")
    params = []
    if not perms["employees"]["view"]:
        sql += " AND l.employee_id=?"
        params.append(user.get("employee_id") or 0)
    if employee_id:
        sql += " AND l.employee_id=?"
        params.append(employee_id)
    if start:
        sql += " AND d.day>=?"
        params.append(start)
    if end:
        sql += " AND d.day<=?"
        params.append(end)
    today = date.today().isoformat()
    out = {}
    for r in db.query(sql + " ORDER BY d.day", params):
        if r["kind"] in _hidden_kinds(user, perms, r["employee_id"]):
            continue
        day = r.pop("day")
        x = out.setdefault(r["id"], {**r, "days": [], "planned": False,
                                     "meta": config.LEAVE_KINDS.get(r["kind"], config.LEAVE_KINDS["inny"]),
                                     "employee_name": f"{r['first_name']} {r['last_name']}"})
        x["days"].append(day)
        x["planned"] = x["planned"] or day > today
    for x in out.values():
        x["label"] = x["meta"]["label"]
        x["when"] = describe(x["days"])
    return sorted(out.values(), key=lambda x: x["days"][0])


def get(leave_id):
    """Wpis z pełną listą dni albo None."""
    r = db.one("SELECT * FROM leaves WHERE id=?", (leave_id,))
    if r:
        r["days"] = [d["day"] for d in db.query("SELECT day FROM leave_days WHERE leave_id=? ORDER BY day", (leave_id,))]
    return r


def audit_view(r):
    """Czytelna postać wpisu do dziennika zdarzeń."""
    if not r:
        return None
    return {"employee_id": r["employee_id"], "rodzaj": config.LEAVE_KINDS.get(r["kind"], {}).get("label", r["kind"]),
            "dni": describe(r["days"]), "liczba dni": len(r["days"]), "notatka": r["note"], "term_id": r["term_id"]}


# ---------- LICZNIKI ----------

def balances(carry_first=True, employee_id=None):
    """Liczniki wszystkich pracowników (albo jednego) z dwóch zapytań. Zwraca funkcję (pracownik, rok) → liczniki."""
    limit_kinds = [k for k, v in config.LEAVE_KINDS.items() if v["limit"]]
    where, params = (" WHERE employee_id=?", [employee_id]) if employee_id is not None else ("", [])
    limits, counts, used = {}, {}, {}
    for r in db.query("SELECT * FROM leave_limits" + where, params):
        limits.setdefault(r["employee_id"], {})[r["year"]] = r
    for r in db.query("SELECT d.employee_id, substr(d.day,1,4) y, l.kind, d.day>? AS planned, COUNT(*) n "
                      "FROM leave_days d JOIN leaves l ON l.id=d.leave_id" + where.replace("employee_id", "d.employee_id")
                      + " GROUP BY d.employee_id, y, l.kind, planned", [date.today().isoformat()] + params):
        key = (r["employee_id"], int(r["y"]))
        counts.setdefault(key, {})[(r["kind"], r["planned"])] = r["n"]
        if r["kind"] in limit_kinds:
            used[key] = used.get(key, 0) + r["n"]

    def calc(emp, year):
        rows, cnt = limits.get(emp, {}), counts.get((emp, year), {})
        # Zaległe dni: od pierwszego roku z limitem przenosimy niewykorzystaną resztę na kolejne lata.
        auto = 0
        if rows:
            for y in range(min(rows), year):
                row = rows.get(y) or {}
                carry = row.get("carry_over") if row.get("carry_over") is not None else auto
                auto = max(0, carry + (row.get("days") or 0) - used.get((emp, y), 0))
        row = rows.get(year)
        manual = bool(row) and row["carry_over"] is not None
        carry = row["carry_over"] if manual else auto
        days = row["days"] if row else 0
        od_limit = row["on_demand"] if row else 0
        taken = sum(cnt.get((k, 0), 0) for k in limit_kinds)
        planned = sum(cnt.get((k, 1), 0) for k in limit_kinds)
        od_used = cnt.get(("na_zadanie", 0), 0) + cnt.get(("na_zadanie", 1), 0)
        total_used = taken + planned
        carry_used = min(total_used, carry) if carry_first else min(max(0, total_used - days), carry)
        left = days + carry - total_used
        return {
            "year": year, "is_set": bool(row), "days": days, "carry": carry, "carry_auto": auto, "carry_manual": manual,
            "total": days + carry, "used": taken, "planned": planned, "left": left,
            "carry_left": carry - carry_used, "current_left": days - (total_used - carry_used),
            "on_demand": od_limit, "on_demand_used": od_used,
            # Dni na żądanie są częścią puli, więc nie może ich zostać więcej niż dni ogółem.
            "on_demand_left": max(0, min(od_limit - od_used, left)), "on_demand_over": od_used > od_limit,
            "other": {k: cnt.get((k, 0), 0) + cnt.get((k, 1), 0) for k, v in config.LEAVE_KINDS.items() if not v["limit"]},
        }
    return calc


def balance(employee_id, year, carry_first=True):
    """Liczniki urlopu pracownika w danym roku."""
    return balances(carry_first, employee_id)(employee_id, year)


def carry_first(settings):
    return settings.get("leave_carry_first", "1") == "1"


# ---------- PRZYPOMNIENIA ----------

def close_past_terms():
    """Przypomnienie o urlopie, który już się zaczął, nie powinno zostać jako „po terminie”."""
    db.execute("UPDATE terms SET status='done', done_date=due_date, updated_at=? WHERE status='open' AND due_date<? "
               "AND id IN (SELECT term_id FROM leaves WHERE term_id IS NOT NULL)",
               (db.now_str(), date.today().isoformat()))


def ics_events(user, perms, year_from=None):
    """Okresy urlopów do kalendarza telefonu (bieżący i przyszłe lata)."""
    start = f"{year_from or date.today().year}-01-01"
    out = []
    for x in entries(user, perms, start=start):
        for a, b in runs(x["days"]):
            out.append((x["id"], f"{x['label']} – {x['employee_name']}", a, b))
    return out
