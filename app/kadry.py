"""Niezapominajka – strony modułów: urlopy, wydany sprzęt i uprawnienia pracowników,
historia serwisowa pojazdów i maszyn oraz historia zmian w kartach."""
import re
from datetime import date, timedelta
from urllib.parse import quote

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, Response

from . import access, config, db, history as hist, leave, services as svc
from .main import (_export_response, app, require_export, attachments_for, attachments_linked, ctx, flash, float_or_none, form_data, go, int_or_none,
                   module_or_404, object_changes, parse_custom, remove_file, render, safe_back, save_attachments, templates)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _money(v):
    return f"{v or 0:,.2f}".replace(",", "\u00a0").replace(".", ",") + " zł"


def _meter(v):
    return f"{v:,}".replace(",", "\u00a0")


def _count(n, one, few, many):
    if n == 1:
        return f"{n} {one}"
    return f"{n} {few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many}"


def _cost_input(v):
    """Kwota do pola formularza: 500 → „500”, 12.5 → „12,50”; tekst z błędem zostaje bez zmian."""
    if v is None or isinstance(v, str):
        return v or ""
    return str(int(v)) if v == int(v) else f"{v:.2f}".replace(".", ",")


templates.env.filters.update(money=_money, meter=_meter, cost_input=_cost_input)
templates.env.globals["days_word"] = svc.days_word


def _text(form, key, limit=2000):
    return (form.get(key) or "").strip()[:limit] or None


def _iso(value):
    """Poprawna data ISO albo None."""
    d = svc.parse_date((value or "").strip()) if value else None
    return d.isoformat() if d else None


# ======================================================================
#  URLOPY
# ======================================================================

def _leave_access(c):
    """Kalendarz widzą osoby z podglądem pracowników; konto powiązane z pracownikiem – tylko własny."""
    if not c.can("employees", "view") and not c.user["employee_id"]:
        raise HTTPException(403)


def _visible_employees(c):
    emps = svc.employees_brief()
    if not c.can("employees", "view"):
        emps = [e for e in emps if e["id"] == c.user["employee_id"]]
    return emps


def _balances(c):
    """Liczniki wszystkich pracowników naraz – na strony z listą osób."""
    return leave.balances(leave.carry_first(c.settings))


def _balance(c, employee_id, year, calc=None):
    """Liczniki urlopu albo None, gdy konto nie ma dostępu do limitów tej osoby (własne widzi zawsze)."""
    if not c.acc.limits(employee_id):
        return None
    b = (calc or leave.balances(leave.carry_first(c.settings), employee_id))(employee_id, year)
    for k in list(b["other"]):
        if c.acc.leave_level(employee_id, k) < access.VIEW:
            b["other"].pop(k, None)
    return b


def _can_edit_leaves(c):
    return c.acc.sens("leaves") >= access.EDIT or c.acc.sens("sick") >= access.EDIT


def _require_leave(c, employee_id, kind):
    if c.acc.leave_level(employee_id, kind) < access.EDIT:
        raise HTTPException(403)


def employee_card(c, oid, open_terms):
    """Dane dodatkowe karty pracownika."""
    today = date.today()
    year = today.year
    rows = leave.entries(c.acc, oid, start=f"{year}-01-01")
    limit = (today + timedelta(days=30)).isoformat()
    return {
        "balance": _balance(c, oid, year),
        "leaves": rows,
        "items": db.query("SELECT * FROM employee_items WHERE employee_id=? "
                          "ORDER BY returned_on IS NOT NULL, issued_on DESC, id DESC", (oid,)),
        "licenses": db.query("SELECT * FROM employee_licenses WHERE employee_id=? "
                             "ORDER BY valid_until IS NULL, valid_until, name", (oid,)),
        "subordinates": db.query("SELECT id, first_name, last_name FROM employees WHERE supervisor_id=? "
                                 "ORDER BY last_name, first_name", (oid,)),
        "sum_overdue": sum(1 for t in open_terms if t["due_date"] < today.isoformat()),
        "sum_30": sum(1 for t in open_terms if today.isoformat() <= t["due_date"] <= limit),
    }


@app.get("/urlopy", response_class=HTMLResponse)
def leaves_page(request: Request, m: str = ""):
    c = ctx(request)
    _leave_access(c)
    today = date.today()
    first = svc.parse_date(m + "-01") if re.fullmatch(r"\d{4}-\d{2}", m) else None
    if not first or not 2000 <= first.year <= 2100:
        first = today.replace(day=1)
    nxt = (first + timedelta(days=32)).replace(day=1)
    prev = (first - timedelta(days=1)).replace(day=1)
    last = nxt - timedelta(days=1)
    names = leave.holidays(first.year)
    days = []
    for i in range(last.day):
        d = first + timedelta(days=i)
        iso = d.isoformat()
        days.append({"iso": iso, "n": d.day, "wd": leave.WEEKDAYS[d.weekday()], "weekend": d.weekday() >= 5,
                     "holiday": names.get(iso), "today": d == today})
    entries = leave.entries(c.acc, start=first.isoformat(), end=last.isoformat())
    cells = {}
    for e in entries:
        for d in e["days"]:
            cells.setdefault(e["employee_id"], {})[d] = e
    calc = _balances(c)
    rows = [{**e, "cells": cells.get(e["id"], {}), "balance": _balance(c, e["id"], first.year, calc)}
            for e in _visible_employees(c)]
    return render(request, "leaves.html", c, rows=rows, days=days, entries=entries, month=first.strftime("%Y-%m"),
                  month_label=f"{leave.MONTHS[first.month]} {first.year}", year=first.year,
                  prev=prev.strftime("%Y-%m"), next=nxt.strftime("%Y-%m"),
                  holidays=[d for d in days if d["holiday"]], shown_kinds={e["kind"] for e in entries}, can_edit=_can_edit_leaves(c),
                  can_limits=c.acc.limits(level=access.EDIT))


def _leave_form(request, c, values, errors, original=None, back="/urlopy"):
    today = date.today()
    emps = svc.employees_brief()
    own_id = original["id"] if original else 0
    busy, balances = {}, {}
    for r in db.query("SELECT d.employee_id, d.day, l.kind FROM leave_days d JOIN leaves l ON l.id=d.leave_id "
                      "WHERE d.leave_id<>?", (own_id,)):
        # Rodzaj cudzej nieobecności tylko dla osób z dostępem (np. zwolnienie lekarskie) – reszta widzi „zajęte”.
        label = config.LEAVE_KINDS.get(r["kind"], {}).get("label", "") if c.acc.leave_level(r["employee_id"], r["kind"]) else "inna nieobecność"
        busy.setdefault(r["employee_id"], {})[r["day"]] = label
    # Lata, dla których formularz pokazuje pozostałe dni (także lata edytowanego wpisu).
    years = {today.year - 1, today.year, today.year + 1} | {int(d[:4]) for d in (original or {}).get("days", [])}
    calc = _balances(c)
    for e in emps:
        balances[e["id"]] = {}
        if not c.acc.limits(e["id"]):
            continue
        for y in years:
            b = calc(e["id"], y)
            left, od = b["left"], b["on_demand"] - b["on_demand_used"]
            if original and original["employee_id"] == e["id"]:  # dni tego wpisu wracają do puli na czas edycji
                n = sum(1 for d in original["days"] if d[:4] == str(y))
                if config.LEAVE_KINDS.get(original["kind"], {}).get("limit"):
                    left += n
                if original["kind"] == "na_zadanie":
                    od += n
            balances[e["id"]][y] = {"left": left, "od": od, "set": b["is_set"]}
    span = range(today.year - 2, today.year + 6)
    data = {"busy": busy, "balances": balances, "holidays": {k: v for y in span for k, v in leave.holidays(y).items()},
            "limitKinds": [k for k, v in config.LEAVE_KINDS.items() if v["limit"]], "today": today.isoformat()}
    kinds = {k: v for k, v in config.LEAVE_KINDS.items()
             if c.acc.sens("sick" if v.get("restricted") else "leaves") >= access.EDIT or c.is_owner}
    return render(request, "leave_form.html", c, v=values, errors=errors, employees=emps, data=data,
                  editing=original, back=back, kinds=kinds)


@app.get("/urlopy/nowy", response_class=HTMLResponse)
def leave_new(request: Request, pracownik: int = 0, dzien: str = "", wroc: str = ""):
    c = ctx(request)
    if not _can_edit_leaves(c):
        raise HTTPException(403)
    day = _iso(dzien)
    v = {"employee_id": pracownik or None, "kind": "wypoczynkowy", "days": [day] if day else [], "note": "",
         "remind": False, "remind_days": 7, "responsible": pracownik or None}
    return _leave_form(request, c, v, [], back=safe_back(wroc, "/urlopy"))


@app.get("/urlopy/{lid}/edycja", response_class=HTMLResponse)
def leave_edit(request: Request, lid: int, wroc: str = ""):
    c = ctx(request)
    r = leave.get(lid)
    if not r:
        raise HTTPException(404)
    _require_leave(c, r["employee_id"], r["kind"])
    t = db.one("SELECT * FROM terms WHERE id=?", (r["term_id"],)) if r["term_id"] else None
    v = {**r, "remind": bool(t), "remind_days": t["remind_days"] if t and t["remind_days"] is not None else 7,
         "responsible": t["responsible_employee_id"] if t else r["employee_id"]}
    return _leave_form(request, c, v, [], r, safe_back(wroc, "/urlopy"))


def _parse_leave(form):
    days, bad = leave.parse_days(form.get("days"))
    v = {"employee_id": int_or_none(form.get("employee_id")), "kind": form.get("kind"), "days": days,
         "note": _text(form, "note", 500), "remind": bool(form.get("remind")),
         "remind_days": int_or_none(form.get("remind_days")), "responsible": int_or_none(form.get("responsible"))}
    errors = []
    emp = svc.get_object("employees", v["employee_id"]) if v["employee_id"] else None
    if not emp:
        errors.append("Wybierz pracownika.")
    if v["kind"] not in config.LEAVE_KINDS:
        errors.append("Wybierz rodzaj nieobecności.")
        v["kind"] = "wypoczynkowy"
    if config.LEAVE_KINDS[v["kind"]].get("restricted"):
        # Przypomnienie byłoby widoczne w terminach dla wszystkich, a zwolnienie jest tylko dla uprawnionych.
        v["remind"] = False
    if bad:
        errors.append("Lista dni zawiera nieprawidłową datę.")
    if not days:
        errors.append("Zaznacz w kalendarzu co najmniej jeden dzień.")
    if v["remind"] and (v["remind_days"] is None or not 0 <= v["remind_days"] <= 365):
        errors.append("Przypomnienie: podaj liczbę dni od 0 do 365.")
    if v["responsible"] and not svc.get_object("employees", v["responsible"]):
        v["responsible"] = None
    return v, errors, emp


def _conflicts(conn, employee_id, days, leave_id=0):
    taken = {r["day"] for r in conn.execute("SELECT day FROM leave_days WHERE employee_id=? AND leave_id<>?",
                                            (employee_id, leave_id))}
    return [d for d in days if d in taken]


def _drop_term(conn, term_id):
    """Usuwa przypomnienie razem z załącznikami; zwraca nazwy plików do skasowania z dysku."""
    names = [r["stored_name"] for r in conn.execute("SELECT stored_name FROM attachments WHERE term_id=?", (term_id,))]
    conn.execute("DELETE FROM attachments WHERE term_id=?", (term_id,))
    conn.execute("DELETE FROM terms WHERE id=?", (term_id,))
    return names


def _sync_leave_term(conn, c, lid, v, old_term):
    """Przypomnienie o urlopie to zwykły termin – działa na nim cała dotychczasowa obsługa powiadomień."""
    today = date.today().isoformat()
    future = [d for d in v["days"] if d >= today]
    if v["remind"] and not future and old_term:
        return []  # urlop już się odbył – zostawiamy wykonane przypomnienie
    if not v["remind"] or not future:
        return _drop_term(conn, old_term["id"]) if old_term else []
    t = {"category": config.LEAVE_TERM_CATEGORY,
         "title": f"{config.LEAVE_KINDS[v['kind']]['label']}: {leave.describe(v['days'])} ({svc.days_word(len(v['days']))})",
         "due_date": v["days"][0] if v["days"][0] >= today else future[0], "object_id": v["employee_id"],
         "remind_days": v["remind_days"], "responsible_employee_id": v["responsible"], "updated_at": db.now_str()}
    if old_term:
        if old_term["due_date"] != t["due_date"]:  # przesunięty urlop – przypominamy od nowa
            t.update(status="open", done_date=None, done_note=None, done_by=None)
        conn.execute(f"UPDATE terms SET {', '.join(k + '=?' for k in t)} WHERE id=?", list(t.values()) + [old_term["id"]])
    else:
        t.update(module="employees", status="open", created_by=c.user["id"], created_at=db.now_str())
        tid = conn.execute(f"INSERT INTO terms({','.join(t)}) VALUES({','.join('?' * len(t))})", list(t.values())).lastrowid
        conn.execute("UPDATE leaves SET term_id=? WHERE id=?", (tid, lid))
    return []


async def _save_leave(request, lid=None):
    c = ctx(request)
    if not _can_edit_leaves(c):
        raise HTTPException(403)
    before = leave.get(lid) if lid else None
    if lid and not before:
        raise HTTPException(404)
    if before:
        _require_leave(c, before["employee_id"], before["kind"])
    form = await form_data(request)
    back = safe_back(form.get("back"), "/urlopy")
    v, errors, emp = _parse_leave(form)
    if emp and v["kind"] in config.LEAVE_KINDS:
        _require_leave(c, v["employee_id"], v["kind"])
    removed = []
    if not errors:
        old_term = db.one("SELECT * FROM terms WHERE id=?", (before["term_id"],)) if before and before["term_id"] else None
        now = db.now_str()
        with db.tx() as conn:
            clash = _conflicts(conn, v["employee_id"], v["days"], lid or 0)
            if clash:
                errors.append(f"{emp['first_name']} {emp['last_name']} ma już wpis w dniach: {leave.describe(clash)}. "
                              "Jeden dzień może mieć tylko jeden rodzaj nieobecności.")
            else:
                new_id = lid
                if lid:
                    conn.execute("UPDATE leaves SET employee_id=?, kind=?, note=?, updated_at=? WHERE id=?",
                                 (v["employee_id"], v["kind"], v["note"], now, lid))
                    conn.execute("DELETE FROM leave_days WHERE leave_id=?", (lid,))
                else:
                    new_id = conn.execute(
                        "INSERT INTO leaves(employee_id,kind,note,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                        (v["employee_id"], v["kind"], v["note"], c.user["id"], now, now)).lastrowid
                conn.executemany("INSERT INTO leave_days(employee_id,day,leave_id) VALUES(?,?,?)",
                                 [(v["employee_id"], d, new_id) for d in v["days"]])
                removed = _sync_leave_term(conn, c, new_id, v, old_term)
    if errors:
        return _leave_form(request, c, v, errors, before, back)
    for name in removed:
        remove_file(name)
    after = leave.get(new_id)
    label = config.LEAVE_KINDS[v["kind"]]["label"]
    who = f"{emp['first_name']} {emp['last_name']}"
    c.audit("update" if lid else "create", "employees", "urlop", new_id,
            f"{'Zmieniono' if lid else 'Dodano'}: {label} – {who}, {leave.describe(v['days'])}",
            leave.audit_view(before), leave.audit_view(after))
    if before and before["employee_id"] != v["employee_id"]:  # ślad także w karcie poprzedniego pracownika
        c.audit("delete", "employees", "urlop", new_id, f"Przeniesiono wpis ({label}) na: {who}", leave.audit_view(before), None)
    flash(request, f"Zapisano: {label.lower()} – {who}, {svc.days_word(len(v['days']))}.")
    if config.LEAVE_KINDS[v["kind"]]["limit"]:
        for y in sorted({int(d[:4]) for d in v["days"]}):
            b = leave.balance(v["employee_id"], y, leave.carry_first(c.settings))
            if not b["is_set"]:
                flash(request, f"{who}: brak limitu urlopu na {y} rok. Wpisz go w „Limity urlopów”.", "warn")
            elif b["left"] < 0:
                flash(request, f"{who}: przekroczono limit urlopu na {y} rok o {svc.days_word(-b['left'])}.", "warn")
            if v["kind"] == "na_zadanie" and b["is_set"] and b["on_demand_over"]:
                flash(request, f"{who}: przekroczono limit urlopu na żądanie w {y} roku "
                               f"({b['on_demand_used']} z {b['on_demand']}).", "warn")
    if form.get("remind") and not after["term_id"] and not config.LEAVE_KINDS[v["kind"]].get("restricted"):
        flash(request, "Urlop jest w przeszłości, więc przypomnienia nie ustawiono.", "warn")
    return go(back)


@app.post("/urlopy/nowy")
async def leave_create(request: Request):
    return await _save_leave(request)


@app.post("/urlopy/{lid}/edycja")
async def leave_update(request: Request, lid: int):
    return await _save_leave(request, lid)


@app.post("/urlopy/{lid}/usun")
async def leave_delete(request: Request, lid: int):
    c = ctx(request)
    form = await form_data(request)
    r = leave.get(lid)
    if not r:
        raise HTTPException(404)
    _require_leave(c, r["employee_id"], r["kind"])
    emp = svc.get_object("employees", r["employee_id"])
    with db.tx() as conn:
        names = _drop_term(conn, r["term_id"]) if r["term_id"] else []
        conn.execute("DELETE FROM leaves WHERE id=?", (lid,))
    for n in names:
        remove_file(n)
    c.audit("delete", "employees", "urlop", lid,
            f"Usunięto: {config.LEAVE_KINDS.get(r['kind'], {}).get('label', '')} – {svc.object_display('employees', emp)}, "
            f"{leave.describe(r['days'])}", leave.audit_view(r), None)
    flash(request, "Usunięto wpis. Dni wróciły do puli." if config.LEAVE_KINDS.get(r["kind"], {}).get("limit") else "Usunięto wpis.")
    return go(safe_back(form.get("back"), "/urlopy"))


def _limit_rows(c, year):
    rows, limits, calc = [], {}, _balances(c)
    for r in db.query("SELECT * FROM leave_limits WHERE year<=? ORDER BY year", (year,)):
        limits.setdefault(r["employee_id"], {})[r["year"]] = r
    for e in svc.employees_brief():
        mine = dict(limits.get(e["id"], {}))
        cur = mine.pop(year, None)
        prev = mine[max(mine)] if mine else None
        b = _balance(c, e["id"], year, calc)
        base = cur or prev
        rows.append({**e, "saved": bool(cur), "hint_year": prev["year"] if prev and not cur else None,
                     "days": base["days"] if base else "",
                     "on_demand": base["on_demand"] if base else config.LEAVE_ON_DEMAND_DEFAULT,
                     "carry_over": cur["carry_over"] if cur and cur["carry_over"] is not None else "", "balance": b})
    return rows


@app.get("/urlopy/limity", response_class=HTMLResponse)
def limits_page(request: Request, rok: int = 0):
    c = ctx(request)
    if not c.acc.limits(level=access.EDIT):
        raise HTTPException(403)
    year = rok if 2000 <= rok <= 2100 else date.today().year
    return render(request, "leave_limits.html", c, year=year, rows=_limit_rows(c, year), errors=[],
                  carry_first=leave.carry_first(c.settings))


@app.post("/urlopy/limity")
async def limits_save(request: Request):
    c = ctx(request)
    if not c.acc.limits(level=access.EDIT):
        raise HTTPException(403)
    form = await form_data(request)
    year = int_or_none(form.get("year")) or 0
    if not 2000 <= year <= 2100:
        raise HTTPException(400)
    rows, errors, changes = _limit_rows(c, year), [], []
    for r in rows:
        key = f"_{r['id']}"
        if f"days{key}" not in form:
            continue
        raw = {k: (form.get(k + key) or "").strip() for k in ("days", "on_demand", "carry_over")}
        name = f"{r['first_name']} {r['last_name']}"
        vals = {}
        for k, label in (("days", "limit roczny"), ("on_demand", "na żądanie"), ("carry_over", "zaległy")):
            n = int_or_none(raw[k]) if raw[k] else None
            if raw[k] and (n is None or not 0 <= n <= 366):
                errors.append(f"{name}: „{label}” musi być liczbą dni od 0 do 366.")
            vals[k] = n
        if vals["days"] is not None and vals["on_demand"] is not None and vals["on_demand"] > vals["days"] > 0:
            errors.append(f"{name}: dni na żądanie nie mogą przekraczać limitu rocznego.")
        r.update(raw)
        changes.append((r["id"], name, vals))
    if errors:
        return render(request, "leave_limits.html", c, year=year, rows=rows, errors=errors,
                      carry_first=leave.carry_first(c.settings))
    n = 0
    for eid, name, v in changes:
        old = db.one("SELECT days, on_demand, carry_over FROM leave_limits WHERE employee_id=? AND year=?", (eid, year))
        if v["days"] is None and v["carry_over"] is None:
            if not old:
                continue
            db.execute("DELETE FROM leave_limits WHERE employee_id=? AND year=?", (eid, year))
            new = None
        else:
            new = {"days": v["days"] or 0, "on_demand": v["on_demand"] or 0, "carry_over": v["carry_over"]}
            if old == new:
                continue
            db.execute("INSERT OR REPLACE INTO leave_limits(employee_id,year,days,on_demand,carry_over) VALUES(?,?,?,?,?)",
                       (eid, year, new["days"], new["on_demand"], new["carry_over"]))

        def view(x):
            return {"employee_id": eid, "limit": x["days"] if x else None, "na żądanie": x["on_demand"] if x else None,
                    "zaległy": ("automatycznie" if x["carry_over"] is None else x["carry_over"]) if x else None}
        c.audit("update", "employees", "limit urlopu", eid, f"Limit urlopu na {year} rok: {name}", view(old), view(new))
        n += 1
    flash(request, f"Zapisano limity na {year} rok ({_count(n, 'zmiana', 'zmiany', 'zmian')}).")
    return go(f"/urlopy/limity?rok={year}")


@app.get("/eksport/urlopy.{fmt}")
def leaves_export(request: Request, fmt: str, rok: int = 0):
    c = ctx(request)
    _leave_access(c)
    require_export(c)
    if fmt not in ("xlsx", "csv", "ics"):
        raise HTTPException(404)
    year = rok if 2000 <= rok <= 2100 else date.today().year
    entries = leave.entries(c.acc, start=f"{year}-01-01", end=f"{year}-12-31")
    c.audit("export", "employees", "urlopy", None, f"Eksport urlopów za {year} rok ({fmt}, {len(entries)} wpisów)")
    if fmt == "ics":
        ev = [(e["id"], f"{e['label']} – {e['employee_name']}", a, b) for e in entries for a, b in leave.runs(e["days"])]
        return Response(svc.terms_to_ics([], c.settings, "", ev), media_type="text/calendar; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="urlopy-{year}.ics"'})
    today = date.today().isoformat()
    heads = ["Pracownik", "Rodzaj", "Dni", "Liczba dni", "Wykorzystane", "Zaplanowane", "Notatka"]
    out = [[e["employee_name"], e["label"], e["when"], len(e["days"]), sum(d <= today for d in e["days"]),
            sum(d > today for d in e["days"]), e["note"]] for e in entries]
    if fmt == "csv":
        return _export_response(fmt, f"urlopy-{year}", "Urlopy", heads, out)
    bh = ["Pracownik", "Limit roczny", "Zaległy", "Razem", "Wykorzystano", "Zaplanowano", "Pozostało",
          "w tym zaległy", "Na żądanie – limit", "Na żądanie – użyte", "Na żądanie – pozostało"]
    br, calc = [], _balances(c)
    for e in _visible_employees(c):
        b = _balance(c, e["id"], year, calc)
        if b is None:
            continue
        br.append([f"{e['first_name']} {e['last_name']}", b["days"], b["carry"], b["total"], b["used"], b["planned"],
                   b["left"], b["carry_left"], b["on_demand"], b["on_demand_used"], b["on_demand_left"]])
    body = svc.to_xlsx_sheets([(f"Stan {year}", bh, br), ("Wpisy", heads, out)])
    return Response(body, media_type=XLSX, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'urlopy-{year}.xlsx')}"})


# ======================================================================
#  KARTA PRACOWNIKA: SPRZĘT I UPRAWNIENIA
# ======================================================================

SUBS = {
    "sprzet": {
        "table": "employee_items", "one": "Wydany sprzęt", "new": "Wydaj sprzęt", "anchor": "sprzet",
        "fields": [("name", "Co wydano", "text", True), ("number", "Numer / rozmiar", "text", False),
                   ("issued_on", "Data wydania", "date", False), ("returned_on", "Data zwrotu", "date", False),
                   ("notes", "Uwagi", "textarea", False)],
    },
    "uprawnienia": {
        "table": "employee_licenses", "one": "Uprawnienie", "new": "Dodaj uprawnienie", "anchor": "uprawnienia",
        "fields": [("name", "Nazwa uprawnienia", "text", True), ("number", "Numer dokumentu", "text", False),
                   ("categories", "Kategorie / zakres", "text", False), ("valid_until", "Ważne do", "date", False),
                   ("notes", "Uwagi", "textarea", False)],
    },
}


def _sub(c, oid, sub, action, sid=None):
    if sub not in SUBS:
        raise HTTPException(404)
    c.require("employees", action)
    emp = svc.get_object("employees", oid)
    row = db.one(f"SELECT * FROM {SUBS[sub]['table']} WHERE id=? AND employee_id=?", (sid, oid)) if sid else None
    if not emp or (sid and not row):
        raise HTTPException(404)
    return SUBS[sub], emp, row


def _sub_page(request, c, sub, emp, row, errors=()):
    v = dict(row or {})
    if sub == "uprawnienia" and "remind" not in v:
        t = db.one("SELECT remind_days FROM terms WHERE id=?", (v["term_id"],)) if v.get("term_id") else None
        v["remind"] = bool(t) or not v.get("id")
        v["remind_days"] = t["remind_days"] if t and t["remind_days"] is not None else ""
    if sub == "sprzet" and not row:
        v["issued_on"] = date.today().isoformat()
    return render(request, "employee_sub.html", c, sub=sub, meta=SUBS[sub], emp=emp, v=v, errors=errors)


@app.get("/m/employees/{oid}/{sub}/nowy", response_class=HTMLResponse)
def sub_new(request: Request, oid: int, sub: str):
    c = ctx(request)
    _, emp, _ = _sub(c, oid, sub, "edit")
    return _sub_page(request, c, sub, emp, None)


@app.get("/m/employees/{oid}/{sub}/{sid}/edycja", response_class=HTMLResponse)
def sub_edit(request: Request, oid: int, sub: str, sid: int):
    c = ctx(request)
    _, emp, row = _sub(c, oid, sub, "edit", sid)
    return _sub_page(request, c, sub, emp, row)


def _license_category(conn):
    """Rodzaj „uprawnienia” dla przypomnień o ważności – tworzony, gdy go brak (dostęp nadaje się w panelu)."""
    conn.execute("INSERT OR IGNORE INTO categories(module,name,sort) VALUES('employees',?,99)", (config.LICENSE_TERM_CATEGORY,))
    return conn.execute("SELECT id FROM categories WHERE module='employees' AND name=?",
                        (config.LICENSE_TERM_CATEGORY,)).fetchone()["id"]


def _sync_license_term(conn, c, row, remind, remind_days):
    if not remind or not row["valid_until"]:
        if row["term_id"]:
            t = conn.execute("SELECT status FROM terms WHERE id=?", (row["term_id"],)).fetchone()
            if t and t["status"] == "open":
                return _drop_term(conn, row["term_id"])
            conn.execute("UPDATE employee_licenses SET term_id=NULL WHERE id=?", (row["id"],))
        return []
    title = row["name"] + (f" ({row['categories']})" if row["categories"] else "")
    t = {"title": title, "due_date": row["valid_until"], "remind_days": remind_days, "document_number": row["number"],
         "updated_at": db.now_str()}
    if row["term_id"]:
        old = conn.execute("SELECT due_date FROM terms WHERE id=?", (row["term_id"],)).fetchone()
        if old and old["due_date"] != row["valid_until"]:
            t.update(status="open", done_date=None, done_note=None, done_by=None)
        conn.execute(f"UPDATE terms SET {', '.join(k + '=?' for k in t)} WHERE id=?", list(t.values()) + [row["term_id"]])
    else:
        t.update(module="employees", object_id=row["employee_id"], responsible_employee_id=row["employee_id"],
                 category=config.LICENSE_TERM_CATEGORY, category_id=_license_category(conn), status="open",
                 created_by=c.user["id"], created_at=db.now_str())
        tid = conn.execute(f"INSERT INTO terms({','.join(t)}) VALUES({','.join('?' * len(t))})", list(t.values())).lastrowid
        conn.execute("UPDATE employee_licenses SET term_id=? WHERE id=?", (tid, row["id"]))
    return []


async def _save_sub(request, oid, sub, sid=None):
    c = ctx(request)
    meta, emp, before = _sub(c, oid, sub, "edit", sid)
    form = await form_data(request)
    v, errors = {}, []
    for name, label, kind, req in meta["fields"]:
        raw = _text(form, name)
        if kind == "date" and raw:
            v[name] = _iso(raw)
            if not v[name]:
                errors.append(f"„{label}”: nieprawidłowa data.")
        else:
            v[name] = raw
        if req and not raw:
            errors.append(f"Pole „{label}” jest wymagane.")
    if sub == "sprzet" and v["issued_on"] and v["returned_on"] and v["returned_on"] < v["issued_on"]:
        errors.append("Data zwrotu nie może być wcześniejsza niż data wydania.")
    remind, rd = bool(form.get("remind")), int_or_none(form.get("remind_days"))
    if sub == "uprawnienia" and (form.get("remind_days") or "").strip() and (rd is None or not 0 <= rd <= 365):
        errors.append("Przypomnienie: podaj liczbę dni od 0 do 365.")
    if errors:
        row = {**(before or {}), **v}
        if sub == "uprawnienia":
            row.update(remind=remind, remind_days=form.get("remind_days") or "")
        return _sub_page(request, c, sub, emp, row, errors)
    now, removed = db.now_str(), []
    with db.tx() as conn:
        if sid:
            conn.execute(f"UPDATE {meta['table']} SET {', '.join(k + '=?' for k in v)}, updated_at=? WHERE id=?",
                         list(v.values()) + [now, sid])
        else:
            cols = list(v) + ["employee_id", "created_at", "updated_at"]
            sid_new = conn.execute(f"INSERT INTO {meta['table']}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                   list(v.values()) + [oid, now, now]).lastrowid
        rid = sid or sid_new
        if sub == "uprawnienia":
            row = dict(conn.execute("SELECT * FROM employee_licenses WHERE id=?", (rid,)).fetchone())
            removed = _sync_license_term(conn, c, row, remind, rd)
    for n in removed:
        remove_file(n)
    after = db.one(f"SELECT * FROM {meta['table']} WHERE id=?", (rid,))
    c.audit("update" if sid else "create", "employees", meta["one"].lower(), rid,
            f"{'Zmieniono' if sid else 'Dodano'}: {meta['one'].lower()} „{v['name']}” – {svc.object_display('employees', emp)}",
            before, after)
    flash(request, f"Zapisano: {v['name']}.")
    return go(f"/m/employees/{oid}#{meta['anchor']}")


@app.post("/m/employees/{oid}/{sub}/nowy")
async def sub_create(request: Request, oid: int, sub: str):
    return await _save_sub(request, oid, sub)


@app.post("/m/employees/{oid}/{sub}/{sid}/edycja")
async def sub_update(request: Request, oid: int, sub: str, sid: int):
    return await _save_sub(request, oid, sub, sid)


@app.post("/m/employees/{oid}/sprzet/{sid}/zwrot")
async def item_returned(request: Request, oid: int, sid: int):
    c = ctx(request)
    await form_data(request)
    _, emp, before = _sub(c, oid, "sprzet", "edit", sid)
    db.execute("UPDATE employee_items SET returned_on=?, updated_at=? WHERE id=?",
               (date.today().isoformat(), db.now_str(), sid))
    c.audit("update", "employees", "wydany sprzęt", sid, f"Zwrócono: {before['name']} – {svc.object_display('employees', emp)}",
            before, db.one("SELECT * FROM employee_items WHERE id=?", (sid,)))
    flash(request, f"Zapisano zwrot: {before['name']}.")
    return go(f"/m/employees/{oid}#sprzet")


@app.post("/m/employees/{oid}/{sub}/{sid}/usun")
async def sub_delete(request: Request, oid: int, sub: str, sid: int):
    c = ctx(request)
    await form_data(request)
    meta, emp, before = _sub(c, oid, sub, "delete", sid)
    names = []
    with db.tx() as conn:
        if before.get("term_id"):
            t = conn.execute("SELECT status FROM terms WHERE id=?", (before["term_id"],)).fetchone()
            if t and t["status"] == "open":
                names = _drop_term(conn, before["term_id"])
        conn.execute(f"DELETE FROM {meta['table']} WHERE id=?", (sid,))
    for n in names:
        remove_file(n)
    c.audit("delete", "employees", meta["one"].lower(), sid,
            f"Usunięto: {meta['one'].lower()} „{before['name']}” – {svc.object_display('employees', emp)}", before, None)
    flash(request, f"Usunięto: {before['name']}.")
    return go(f"/m/employees/{oid}#{meta['anchor']}")


@app.post("/zalaczniki/{aid}/kategoria")
async def attachment_category(request: Request, aid: int):
    c = ctx(request)
    form = await form_data(request)
    a = db.one("SELECT * FROM attachments WHERE id=? AND module='employees' AND term_id IS NULL", (aid,))
    if not a:
        raise HTTPException(404)
    c.require("employees", "edit")
    cat = form.get("file_category") if form.get("file_category") in config.FILE_CATEGORIES else None
    db.execute("UPDATE attachments SET category=? WHERE id=?", (cat, aid))
    c.audit("update", "employees", "załącznik", aid, f"Zmieniono kategorię pliku {a['original_name']}",
            {"object_id": a["object_id"], "kategoria": config.FILE_CATEGORIES.get(a["category"], "")},
            {"object_id": a["object_id"], "kategoria": config.FILE_CATEGORIES.get(cat, "")})
    flash(request, "Zmieniono kategorię pliku.")
    return go(f"/m/employees/{a['object_id']}#pliki")


@app.get("/m/{module}/{oid}/zmiany", response_class=HTMLResponse)
def changes_page(request: Request, module: str, oid: int, strona: int = 1):
    meta = module_or_404(module)
    c = ctx(request)
    c.require(module, "edit")
    obj = svc.get_object(module, oid)
    if not obj:
        raise HTTPException(404)
    per = 50
    _, total = object_changes(module, oid, 1, 0, acc=c.acc, with_total=True)
    pages = max(1, (total + per - 1) // per)
    page = min(max(1, strona), pages)
    rows = object_changes(module, oid, per, (page - 1) * per, acc=c.acc)
    return render(request, "object_changes.html", c, module=module, meta=meta, obj=obj, total=total, page=page, pages=pages,
                  title=svc.object_display(module, obj), rows=rows)


# ======================================================================
#  HISTORIA SERWISOWA
# ======================================================================

def parse_history(form, module, done_on=None, current=None):
    """Pola wpisu historii (h_*). done_on: data wspólna z oknem „Wykonane”;
    current: rodzaj edytowanego wpisu (mógł już zniknąć z listy)."""
    errors = []
    raw_meter = re.sub(r"[\s\u00a0]", "", form.get("h_meter") or "")
    raw_cost = re.sub(r"[\s\u00a0]", "", form.get("h_cost") or "")
    v = {
        "done_on": _iso(done_on if done_on is not None else form.get("h_done_on")),
        "kind": form.get("h_kind") if form.get("h_kind") in hist.kinds(module, current) else "inne",
        "meter": int(raw_meter) if re.fullmatch(r"\d{1,9}", raw_meter) else None,
        "description": _text(form, "h_description"),
        "contractor": _text(form, "h_contractor", 200),
        "cost": float_or_none(raw_cost) if raw_cost else None,
        "invoice": _text(form, "h_invoice", 100),
        "result": form.get("h_result") if form.get("h_result") in config.HISTORY_RESULTS else None,
    }
    if not v["done_on"]:
        errors.append("Podaj datę wykonania.")
    if raw_meter and v["meter"] is None:
        errors.append("Licznik musi być liczbą całkowitą, bez jednostki.")
    if raw_cost and (v["cost"] is None or not 0 <= v["cost"] < 1e9):
        errors.append("Koszt musi być liczbą.")
    return v, errors


def warn_meter(request, module, row):
    w = hist.meter_warning(module, row)
    if w:
        other, unit, what = w
        flash(request, f"Sprawdź licznik: {_meter(row['meter'])} {unit} jest {what} odczyt "
                       f"{_meter(other['meter'])} {unit} z {svc.fmt_date(other['done_on'])}. Wpis został zapisany.", "warn")


def _history_rows(c, module, oid, kind="", year="", costs=True):
    """Wpisy historii widoczne dla konta: bez wpisów z ukrytych terminów, koszty tylko z dostępem do kosztów."""
    hidden = c.acc.hidden_history_terms(module, oid)
    rows = [r for r in hist.query(module, oid, kind, year) if r["term_id"] not in hidden]
    if not costs or not c.acc.costs(module):
        for r in rows:
            r["cost"] = None
    return rows


def history_card(c, module, oid, kind="", year=""):
    everything = _history_rows(c, module, oid)
    rows = _history_rows(c, module, oid, kind, year) if kind or year else everything
    by_term, by_entry = {}, {}
    for a in attachments_linked(module, oid):
        if a["history_id"]:
            by_entry.setdefault(a["history_id"], []).append(a)
        elif a["term_id"]:
            by_term.setdefault(a["term_id"], []).append(a)
    for r in rows:
        r["files"] = by_term.get(r["term_id"], []) + by_entry.get(r["id"], [])
    return {"rows": rows, "sum": hist.summary(everything), "total": len(everything), "kind": kind, "year": year,
            "costs": c.acc.costs(module), "costs_edit": c.acc.costs(module, access.EDIT),
            "kinds": hist.kinds(module, *hist.used_kinds(module, oid)),
            "filtered_cost": sum(r["cost"] or 0 for r in rows)}


def _hist_object(c, module, oid, action):
    if module not in config.HISTORY_MODULES:
        raise HTTPException(404)
    c.require(module, action)
    obj = svc.get_object(module, oid)
    if not obj:
        raise HTTPException(404)
    return obj


def _hist_entry(c, hid, action):
    r = db.one("SELECT * FROM service_history WHERE id=?", (hid,))
    if not r:
        raise HTTPException(404)
    obj = _hist_object(c, r["module"], r["object_id"], action)
    if c.acc.history_level(r) < (access.VIEW if action == "view" else access.EDIT):
        raise HTTPException(403)
    return r, obj


def _hist_page(request, c, module, obj, v, errors=(), cvalues=None):
    if not c.acc.costs(module):
        v = {**v, "cost": None}
    return render(request, "history_form.html", c, module=module, obj=obj, title=svc.object_display(module, obj), v=v,
                  costs_edit=c.acc.costs(module, access.EDIT),
                  errors=errors, cvalues=cvalues or {}, kind_was=v.get("kind_was"), files=attachments_for(module, history_id=v["id"]) if v.get("id") else [])


@app.get("/m/{module}/{oid}/historia/nowy", response_class=HTMLResponse)
def history_new(request: Request, module: str, oid: int):
    c = ctx(request)
    obj = _hist_object(c, module, oid, "edit")
    return _hist_page(request, c, module, obj, {"done_on": date.today().isoformat(), "kind": "serwis"})


@app.get("/historia/{hid}/edycja", response_class=HTMLResponse)
def history_edit(request: Request, hid: int):
    c = ctx(request)
    r, obj = _hist_entry(c, hid, "edit")
    return _hist_page(request, c, r["module"], obj, {**r, "kind_was": r["kind"]},
                      cvalues=svc.custom_values(hist.section(r["module"]), hid))


async def _save_history(request, c, module, obj, before=None):
    form = await form_data(request)
    v, errors = parse_history(form, module, current=before and before["kind"])
    if not c.acc.costs(module, access.EDIT):  # bez prawa do kosztów koszt zostaje bez zmian
        v["cost"] = before["cost"] if before else None
    cvals, cf_errors = parse_custom(hist.section(module), form)
    errors += cf_errors
    if errors:
        shown = {**(before or {}), **v, "meter": form.get("h_meter"), "cost": form.get("h_cost"),
                 "done_on": form.get("h_done_on"), "kind_was": before and before["kind"]}
        return _hist_page(request, c, module, obj, shown, errors, cvals)
    v["updated_at"] = db.now_str()
    old = hist.with_custom(before) if before else None
    if before:
        hid = before["id"]
        with db.tx() as conn:
            conn.execute(f"UPDATE service_history SET {', '.join(k + '=?' for k in v)} WHERE id=?", list(v.values()) + [hid])
            if before["term_id"]:
                conn.execute("UPDATE terms SET done_date=? WHERE id=? AND status='done'", (v["done_on"], before["term_id"]))
            svc.save_custom_values(conn, hist.section(module), hid, cvals)
    else:
        v.update(module=module, object_id=obj["id"], created_by=c.user["id"], created_at=db.now_str())
        with db.tx() as conn:
            hid = conn.execute(f"INSERT INTO service_history({','.join(v)}) VALUES({','.join('?' * len(v))})",
                               list(v.values())).lastrowid
            svc.save_custom_values(conn, hist.section(module), hid, cvals)
    await save_attachments(c, form, module, obj["id"], history_id=hid)
    after = hist.with_custom(db.one("SELECT * FROM service_history WHERE id=?", (hid,)))
    c.audit("update" if before else "create", module, "wpis historii", hid,
            f"{'Zmieniono wpis' if before else 'Dodano wpis'} w historii serwisowej: {hist.kind_label(module, v['kind'])} – "
            f"{svc.object_display(module, obj)} ({svc.fmt_date(v['done_on'])})", old, after)
    warn_meter(request, module, after)
    flash(request, "Zapisano wpis w historii serwisowej.")
    return go(f"/m/{module}/{obj['id']}#historia")


@app.post("/m/{module}/{oid}/historia/nowy")
async def history_create(request: Request, module: str, oid: int):
    c = ctx(request)
    return await _save_history(request, c, module, _hist_object(c, module, oid, "edit"))


@app.post("/historia/{hid}/edycja")
async def history_update(request: Request, hid: int):
    c = ctx(request)
    r, obj = _hist_entry(c, hid, "edit")
    return await _save_history(request, c, r["module"], obj, r)


@app.post("/historia/{hid}/usun")
async def history_delete(request: Request, hid: int):
    c = ctx(request)
    await form_data(request)
    r, obj = _hist_entry(c, hid, "delete")
    r = hist.with_custom(r)
    names = [a["stored_name"] for a in db.query("SELECT stored_name FROM attachments WHERE history_id=?", (hid,))]
    with db.tx() as conn:
        conn.execute("DELETE FROM attachments WHERE history_id=?", (hid,))
        conn.execute("DELETE FROM custom_values WHERE module=? AND object_id=?", (hist.section(r["module"]), hid))
        conn.execute("DELETE FROM service_history WHERE id=?", (hid,))
    for n in names:
        remove_file(n)
    c.audit("delete", r["module"], "wpis historii", hid,
            f"Usunięto wpis z historii serwisowej: {hist.kind_label(r['module'], r['kind'])} – "
            f"{svc.object_display(r['module'], obj)} ({svc.fmt_date(r['done_on'])})", r, None)
    flash(request, "Usunięto wpis z historii serwisowej." + (" Wykonany termin jest nadal na liście wykonanych." if r["term_id"] else ""))
    return go(f"/m/{r['module']}/{obj['id']}#historia")


@app.get("/m/{module}/{oid}/historia/druk", response_class=HTMLResponse)
def history_print(request: Request, module: str, oid: int, rodzaj: str = "", rok: str = "", koszty: int = 1):
    c = ctx(request)
    obj = _hist_object(c, module, oid, "view")
    require_export(c)
    costs = bool(koszty) and c.acc.costs(module)
    rows = _history_rows(c, module, oid, rodzaj, rok, costs)
    return render(request, "history_print.html", c, module=module, meta=config.MODULES[module], obj=obj, rows=rows,
                  title=svc.object_display(module, obj), costs=costs, kind=rodzaj, year=rok,
                  kind_label=hist.kind_label(module, rodzaj) if rodzaj else "",
                  total=sum(r["cost"] or 0 for r in rows))


@app.get("/eksport/historia/{module}/{oid}.{fmt}")
def history_export(request: Request, module: str, oid: int, fmt: str, rodzaj: str = "", rok: str = "", koszty: int = 1):
    c = ctx(request)
    obj = _hist_object(c, module, oid, "view")
    require_export(c)
    if fmt not in ("xlsx", "csv"):
        raise HTTPException(404)
    costs = bool(koszty) and c.acc.costs(module)
    unit = config.METER[module]
    heads = ["Data", "Rodzaj", f"{unit['label']} ({unit['unit']})", "Co zrobiono / części", "Wykonawca", "Wynik", "Nr faktury"]
    fields = svc.custom_fields(hist.section(module))
    heads += [f["name"] for f in fields]
    rows = [[svc.fmt_date(r["done_on"]), r["kind_label"], r["meter"], r["description"], r["contractor"], r["result_label"],
             r["invoice"]] + [dict(r["custom"]).get(f["name"], "") for f in fields] + ([r["cost"]] if costs else []) for r in _history_rows(c, module, oid, rodzaj, rok, costs)]
    name = svc.object_display(module, obj)
    c.audit("export", module, "historia serwisowa", oid, f"Eksport historii serwisowej: {name} ({fmt}, {len(rows)} wierszy)")
    safe = re.sub(r"[^\w-]+", "-", name).strip("-") or str(oid)
    return _export_response(fmt, f"historia-{safe}", "Historia serwisowa", heads + (["Koszt"] if costs else []), rows)
