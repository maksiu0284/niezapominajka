"""Niezapominajka – import danych z Excela (pracownicy, pojazdy, maszyny, terminy).

Przebieg: właściciel pobiera wzór, uzupełnia arkusze, wgrywa plik, program pokazuje
podgląd z błędami i dopiero po zatwierdzeniu zapisuje wszystko w jednej transakcji.
"""
import io
import math
from datetime import date, datetime

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from . import config, db, services as svc

SHEETS = {"employees": "Pracownicy", "vehicles": "Pojazdy", "machines": "Maszyny"}
TERM_SHEET = "Terminy"
MODULE_BY_LABEL = {m["label"].lower(): k for k, m in config.MODULES.items()}
UNIT_BY_LABEL = {"dni": "days", "dzień": "days", "dni.": "days", "miesięcy": "months", "miesiące": "months",
                 "miesiąc": "months", "mies.": "months", "lat": "years", "lata": "years", "rok": "years"}

TERM_COLUMNS = [
    ("module", "Moduł", True), ("object", "Dotyczy", False), ("category", "Rodzaj sprawy", True),
    ("title", "Opis / szczegół", False), ("due_date", "Termin", True), ("interval_value", "Co ile", False),
    ("interval_unit", "Jednostka (dni / miesięcy / lat)", False), ("responsible", "Osoba odpowiedzialna", False),
    ("remind_days", "Przypomnienie (dni przed)", False), ("counterparty", "Kontrahent / urząd", False),
    ("amount", "Kwota", False), ("document_number", "Nr dokumentu", False), ("notes", "Uwagi", False),
]


def _object_columns(module):
    return [(f["name"], f["label"] + (" *" if f.get("required") else ""), f) for f in config.MODULES[module]["fields"]]


# ---------------------------------------------------------------- wzór

def template_xlsx():
    wb = Workbook()
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="2D5BA8")
    info = wb.active
    info.title = "Instrukcja"
    rows = [
        [f"{config.APP_NAME} – wzór importu danych"], [],
        ["1. Uzupełnij arkusze Pracownicy, Pojazdy, Maszyny i Terminy. Kolumny z gwiazdką (*) są wymagane."],
        ["2. Daty wpisuj jako datę Excela albo w formacie RRRR-MM-DD lub DD.MM.RRRR."],
        ["3. Kierowcę, opiekuna, przełożonego i osobę odpowiedzialną wpisz jako „Imię Nazwisko” – tak jak w arkuszu Pracownicy lub w programie."],
        ["4. W arkuszu Terminy kolumna „Dotyczy”:"],
        ["    • Pracownicy – „Imię Nazwisko”,  • Pojazdy – numer rejestracyjny,  • Maszyny – numer inwentarzowy lub nazwa,"],
        ["    • Sprawy firmy – zostaw puste (kontrahenta wpisz w kolumnie „Kontrahent / urząd”)."],
        ["5. Nieznany rodzaj sprawy zostanie dodany do listy rodzajów."],
        ["6. Termin cykliczny: wpisz „Co ile” (np. 12) i jednostkę (dni / miesięcy / lat)."],
        ["7. Wgraj plik w Panelu właściciela → Import z Excela. Program najpierw pokaże podgląd i błędy."],
        ["8. Osoba, numer rejestracyjny lub numer inwentarzowy, które już są w programie, zostaną pominięte, a ich terminy dopisane do istniejącej karty."],
        ["    Danych istniejącej karty import nie zmienia. Drugą osobę o tym samym imieniu i nazwisku dodasz, zaznaczając ją w podglądzie."],
        [], ["Przykład wiersza w arkuszu Terminy:"],
        ["Pojazdy", "DW 12345", "Przegląd techniczny", "", "2027-03-15", 12, "miesięcy", "Jan Kowalski", "", "", "", "", ""],
    ]
    for r in rows:
        info.append(r)
    info["A1"].font = Font(bold=True, size=14, color="2D5BA8")
    info.column_dimensions["A"].width = 110

    for module, title in SHEETS.items():
        ws = wb.create_sheet(title)
        cols = _object_columns(module)
        ws.append([label for _, label, _ in cols])
        for i, (_, label, f) in enumerate(cols, start=1):
            cell = ws.cell(row=1, column=i)
            cell.font, cell.fill = head_font, head_fill
            cell.alignment = Alignment(vertical="center")
            ws.column_dimensions[cell.column_letter].width = max(16, len(label) + 4)
        ws.freeze_panes = "A2"
    ws = wb.create_sheet(TERM_SHEET)
    ws.append([label + (" *" if req else "") for _, label, req in TERM_COLUMNS])
    for i in range(1, len(TERM_COLUMNS) + 1):
        cell = ws.cell(row=1, column=i)
        cell.font, cell.fill = head_font, head_fill
        ws.column_dimensions[cell.column_letter].width = max(16, len(str(cell.value)) + 4)
    ws.freeze_panes = "A2"
    dv = DataValidation(type="list", formula1='"' + ",".join(m["label"] for m in config.MODULES.values()) + '"',
                        allow_blank=False)
    dv2 = DataValidation(type="list", formula1='"dni,miesięcy,lat"', allow_blank=True)
    ws.add_data_validation(dv)
    ws.add_data_validation(dv2)
    dv.add("A2:A2000")
    dv2.add("G2:G2000")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- odczyt

def _text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return " ".join(str(v).split())


def _date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = _text(v)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y.%m.%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _num(v, integer=False):
    if v in (None, ""):
        return None
    try:
        n = float(v if isinstance(v, (int, float)) else _text(v).replace(" ", "").replace(",", "."))
    except (ValueError, OverflowError):
        return "BŁĄD"
    if not math.isfinite(n) or abs(n) >= 1e15:
        return "BŁĄD"
    return int(n) if integer else n


# Nagłówki kolumn we wzorach pobranych ze starszych wersji.
OLD_LABELS = {"notify_channel": "automatyczne powiadomienia"}


def _rows(ws):
    header = [(_text(c.value).rstrip(" *").lower()) for c in ws[1]]
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if row is None or all(v in (None, "") for v in row):
            continue
        yield idx, {header[i]: row[i] for i in range(min(len(header), len(row))) if header[i]}


def _emp_key(name):
    return " ".join(str(name or "").lower().split())


def _namesake_note(name):
    return f"W programie jest więcej niż jedna osoba „{name}” – użyto karty dodanej najwcześniej."


def resolve(targets, module, name):
    """Czego dotyczy nazwa z pliku: ("id", karta), ("row", nowy wiersz) albo (None, None)."""
    if not name or module not in targets:
        return None, None
    return targets[module].get(_emp_key(name) if module == "employees" else name.lower(), (None, None))


def _boss_loops(items, targets):
    """Wiersze pracowników, których przełożeni tworzą pętlę (nowe osoby mogą zapętlić się tylko między sobą)."""
    boss = {}
    for item in items:
        ref = item["emp_refs"].get("supervisor_id")
        kind, target = targets.get(_emp_key(ref), (None, None)) if ref else (None, None)
        if kind == "row" and target != item["row"]:
            boss[item["row"]] = target
    out = []
    for start in boss:
        seen, cur = set(), start
        while cur in boss and cur not in seen:
            seen.add(cur)
            cur = boss[cur]
            if cur == start:
                out.append(start)
                break
    return out


def _term_key(module, object_id, t):
    return (module, object_id, str(t["due_date"]), *(str(t[k] or "").strip().lower() for k in
                                                     ("category", "title", "counterparty", "document_number")))


def parse(content: bytes, add_rows=()):
    """Zwraca (plan, błędy, ostrzeżenia). Plan zawiera gotowe rekordy do zapisu.

    Rekordy, które już są w programie, są pomijane, a terminy trafiają do istniejących kart.
    add_rows: wiersze arkusza Pracownicy, które mimo tego samego imienia i nazwiska są nową osobą.
    plan["targets"][moduł] mówi, czego dotyczy nazwa z pliku: ("id", karta) albo ("row", nowy wiersz)."""
    errors, warnings = [], []
    try:
        wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception:
        return None, [("plik", 0, "To nie jest poprawny plik Excela (.xlsx).")], []
    plan = {"employees": [], "vehicles": [], "machines": [], "terms": [], "new_categories": [],
            "skipped": {"employees": 0, "vehicles": 0, "machines": 0, "terms": 0}, "same_name": []}

    emps = {}
    namesakes = set()
    for e in sorted(svc.employees_brief(), key=lambda e: e["id"]):
        k = _emp_key(f"{e['first_name']} {e['last_name']}")
        if k in emps:
            namesakes.add(k)
        emps.setdefault(k, ("id", e["id"]))
    vehicles = {str(v["registration"]).lower(): ("id", v["id"])
                for v in svc.all_objects("vehicles") if v.get("registration")}
    # Maszynę można wskazać numerem albo nazwą; numer ma pierwszeństwo.
    mach_no, mach_name = {}, {}
    for m in sorted(svc.all_objects("machines"), key=lambda m: m["id"]):
        if m.get("inventory_number"):
            mach_no[str(m["inventory_number"]).lower()] = ("id", m["id"])
        if m.get("name"):
            mach_name.setdefault(str(m["name"]).lower(), ("id", m["id"]))
    unique = {"vehicles": vehicles, "machines": mach_no}

    all_errors = errors
    for module, title in SHEETS.items():
        if title not in wb.sheetnames:
            continue
        cols = _object_columns(module)
        seen_unique = {}
        for rownum, row in _rows(wb[title]):
            rec, emp_refs, errors, known = {}, {}, [], None  # błędy wiersza liczą się tylko, gdy nie jest pomijany
            for name, label, f in cols:
                raw = row.get(f["label"].lower(), row.get(OLD_LABELS.get(name)))
                if f["type"] == "date":
                    val = _date(raw) if raw not in (None, "") else None
                    if raw not in (None, "") and not val:
                        errors.append((title, rownum, f"„{f['label']}”: nieprawidłowa data „{_text(raw)}”."))
                    val = val.isoformat() if val else None
                elif f["type"] == "number":
                    val = _num(raw, integer=True)
                    if val == "BŁĄD":
                        errors.append((title, rownum, f"„{f['label']}” musi być liczbą."))
                        val = None
                elif f["type"] == "select":
                    lbl = _text(raw).lower()
                    val = next((k for k, v in f["options"].items() if v.lower() == lbl or k == lbl), f.get("default"))
                elif f["type"] == "employee":
                    val = None
                    if _text(raw):
                        emp_refs[name] = _text(raw)
                else:
                    val = _text(raw) or f.get("blank")
                    if val and f.get("upper"):
                        val = val.upper()
                if f.get("required") and val in (None, "") and f["type"] != "employee":
                    errors.append((title, rownum, f"Brak wymaganego pola „{f['label']}”."))
                if f["type"] == "email" and val and "@" not in val:
                    errors.append((title, rownum, f"Nieprawidłowy e-mail „{val}”."))
                if f.get("unique") and val:
                    key = val.lower()
                    if unique[module].get(key, ("",))[0] == "id":
                        known = (f["label"], val, unique[module][key])
                    elif key in seen_unique:
                        errors.append((title, rownum, f"{f['label']} „{val}” powtarza się (wiersz {seen_unique[key]})."))
                    seen_unique.setdefault(key, rownum)
                rec[name] = val
            if known:
                label, val, target = known
                plan["skipped"][module] += 1
                warnings.append((title, rownum, f"{label} „{val}” jest już w programie – wiersz pominięto, terminy trafią do istniejącej karty."))
                if module == "machines" and rec.get("name"):
                    mach_name.setdefault(rec["name"].lower(), target)
                continue
            if module == "employees" and rec.get("first_name") and rec.get("last_name"):
                name = f"{rec['first_name']} {rec['last_name']}"
                k = _emp_key(name)
                if k in emps:
                    add = rownum in add_rows
                    plan["same_name"].append({"row": rownum, "name": name, "add": add,
                                              "where": "w programie" if emps[k][0] == "id" else "wcześniej w pliku"})
                    if not add:
                        plan["skipped"][module] += 1
                        continue
                    namesakes.discard(k)
                emps[k] = ("row", rownum)
            all_errors += errors
            if module == "vehicles" and rec.get("registration"):
                vehicles.setdefault(rec["registration"].lower(), ("row", rownum))
            if module == "machines":
                if rec.get("inventory_number"):
                    mach_no.setdefault(rec["inventory_number"].lower(), ("row", rownum))
                if rec.get("name"):
                    mach_name.setdefault(rec["name"].lower(), ("row", rownum))
            plan[module].append({"row": rownum, "data": rec, "emp_refs": emp_refs})
    errors = all_errors

    machines = {**mach_name, **mach_no}
    targets = plan["targets"] = {"employees": emps, "vehicles": vehicles, "machines": machines}
    known_emps = set(emps)
    for module in SHEETS:
        for item in plan[module]:
            for name, ref in item["emp_refs"].items():
                if _emp_key(ref) not in known_emps:
                    errors.append((SHEETS[module], item["row"], f"Nie znaleziono pracownika „{ref}”."))
                elif _emp_key(ref) in namesakes:
                    warnings.append((SHEETS[module], item["row"], _namesake_note(ref)))
    for rownum in _boss_loops(plan["employees"], emps):
        errors.append((SHEETS["employees"], rownum, "Przełożeni tworzą pętlę (osoba byłaby pośrednio swoim przełożonym)."))

    # Indeksy obiektów do arkusza Terminy
    saved_terms = {_term_key(t["module"], t["object_id"], t) for t in db.query("SELECT * FROM terms WHERE status='open'")}
    cats = {(c["module"], c["name"].lower()) for c in svc.categories()}

    if TERM_SHEET in wb.sheetnames:
        for rownum, row in _rows(wb[TERM_SHEET]):
            g = {key: row.get(label.lower()) for key, label, _ in TERM_COLUMNS}
            module = MODULE_BY_LABEL.get(_text(g["module"]).lower())
            if not module:
                errors.append((TERM_SHEET, rownum, f"Nieznany moduł „{_text(g['module'])}”. Użyj: Pracownicy, Pojazdy, Maszyny, Sprawy firmy."))
                continue
            obj = _text(g["object"])
            if module == "employees" and _emp_key(obj) not in known_emps:
                errors.append((TERM_SHEET, rownum, f"Nie znaleziono pracownika „{obj}”."))
            if module == "vehicles" and obj.lower() not in vehicles:
                errors.append((TERM_SHEET, rownum, f"Nie znaleziono pojazdu o numerze „{obj}”."))
            if module == "machines" and obj.lower() not in machines:
                errors.append((TERM_SHEET, rownum, f"Nie znaleziono maszyny „{obj}”."))
            category = _text(g["category"])
            if not category:
                errors.append((TERM_SHEET, rownum, "Brak rodzaju sprawy."))
            elif (module, category.lower()) not in cats:
                cats.add((module, category.lower()))
                plan["new_categories"].append((module, category))
                warnings.append((TERM_SHEET, rownum, f"Nowy rodzaj sprawy „{category}” zostanie dodany."))
            due = _date(g["due_date"])
            if not due:
                errors.append((TERM_SHEET, rownum, f"Nieprawidłowa lub pusta data terminu „{_text(g['due_date'])}”."))
            iv = _num(g["interval_value"], integer=True)
            iu_raw = _text(g["interval_unit"]).lower()
            iu = UNIT_BY_LABEL.get(iu_raw, iu_raw if iu_raw in config.INTERVAL_UNITS else None)
            if iv == "BŁĄD" or (iv is not None and iv < 1):
                errors.append((TERM_SHEET, rownum, "„Co ile” musi być liczbą większą od zera."))
                iv = None
            if iv and not iu:
                errors.append((TERM_SHEET, rownum, "Podaj jednostkę cyklu: dni, miesięcy albo lat."))
            remind = _num(g["remind_days"], integer=True)
            if remind == "BŁĄD" or (remind is not None and not 0 <= remind <= 365):
                errors.append((TERM_SHEET, rownum, "Przypomnienie: liczba dni 0–365."))
                remind = None
            amount = _num(g["amount"])
            if amount == "BŁĄD":
                errors.append((TERM_SHEET, rownum, "Kwota musi być liczbą."))
                amount = None
            resp = _text(g["responsible"])
            if resp and _emp_key(resp) not in known_emps:
                errors.append((TERM_SHEET, rownum, f"Nie znaleziono osoby odpowiedzialnej „{resp}”."))
            for ref in {_emp_key(x): x for x in (obj if module == "employees" else "", resp) if x}.values():
                if _emp_key(ref) in namesakes:
                    warnings.append((TERM_SHEET, rownum, _namesake_note(ref)))
            term = {"row": rownum, "module": module, "object": obj, "category": category,
                    "title": _text(g["title"]) or None, "due_date": due.isoformat() if due else None,
                    "interval_value": iv if iu else None, "interval_unit": iu if iv else None,
                    "remind_days": remind, "responsible": resp, "counterparty": _text(g["counterparty"]) or None,
                    "amount": amount, "document_number": _text(g["document_number"]) or None,
                    "notes": _text(g["notes"]) or None}
            kind, oid = resolve(targets, module, obj)
            if (kind == "id" or module == "company") and _term_key(module, oid, term) in saved_terms:
                plan["skipped"]["terms"] += 1
                warnings.append((TERM_SHEET, rownum, f"Taki sam otwarty termin („{category}”, {svc.fmt_date(term['due_date'])}) jest już w programie – pominięto."))
                continue
            plan["terms"].append(term)
    total = sum(len(plan[k]) for k in ("employees", "vehicles", "machines", "terms"))
    if total == 0 and not errors and not any(plan["skipped"].values()):
        errors.append(("plik", 0, "Plik nie zawiera danych do importu. Uzupełnij arkusze wzoru."))
    return plan, errors, warnings


# ---------------------------------------------------------------- zapis

def apply(plan, user_id):
    """Zapisuje plan w jednej transakcji. Zwraca liczniki."""
    now = db.now_str()
    counts = {"employees": 0, "vehicles": 0, "machines": 0, "terms": 0, "categories": 0}
    with db.tx() as conn:
        new_ids = {"employees": {}, "vehicles": {}, "machines": {}}

        def find(module, name):
            kind, value = resolve(plan["targets"], module, name)
            return new_ids[module].get(value) if kind == "row" else value

        for item in plan["employees"]:
            d = dict(item["data"])
            cols = list(d) + ["created_at", "updated_at"]
            cur = conn.execute(f"INSERT INTO employees({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                               list(d.values()) + [now, now])
            new_ids["employees"][item["row"]] = cur.lastrowid
            item["id"] = cur.lastrowid
            counts["employees"] += 1
        # Przełożony może być w tym samym pliku, w dalszym wierszu – dlatego dopiero teraz.
        for item in plan["employees"]:
            for name, ref in item["emp_refs"].items():
                boss = find("employees", ref)
                if boss != item["id"]:
                    conn.execute(f"UPDATE employees SET {name}=? WHERE id=?", (boss, item["id"]))
        for module in ("vehicles", "machines"):
            for item in plan[module]:
                d = dict(item["data"])
                for name, ref in item["emp_refs"].items():
                    d[name] = find("employees", ref)
                cols = list(d) + ["created_at", "updated_at"]
                cur = conn.execute(f"INSERT INTO {module}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                                   list(d.values()) + [now, now])
                new_ids[module][item["row"]] = cur.lastrowid
                counts[module] += 1
        for module, name in plan["new_categories"]:
            cur = conn.execute("INSERT OR IGNORE INTO categories(module,name,sort) VALUES(?,?,99)", (module, name))
            counts["categories"] += cur.rowcount
        for t in plan["terms"]:
            m = t["module"]
            oid = find(m, t["object"])
            resp = find("employees", t["responsible"])
            if resp is None:
                if m == "employees":
                    resp = oid
                elif m in ("vehicles", "machines") and oid:
                    row = conn.execute(f"SELECT responsible_employee_id FROM {m} WHERE id=?", (oid,)).fetchone()
                    resp = row["responsible_employee_id"] if row else None
            conn.execute(
                """INSERT INTO terms(module,object_id,category,title,due_date,status,interval_value,interval_unit,
                   remind_days,responsible_employee_id,counterparty,amount,document_number,notes,created_by,created_at,updated_at)
                   VALUES(?,?,?,?,?,'open',?,?,?,?,?,?,?,?,?,?,?)""",
                (m, oid, t["category"], t["title"], t["due_date"], t["interval_value"], t["interval_unit"],
                 t["remind_days"], resp, t["counterparty"], t["amount"], t["document_number"], t["notes"],
                 user_id, now, now))
            counts["terms"] += 1
    return counts
