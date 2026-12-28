"""Niezapominajka – JEDNA funkcja decydująca o dostępie (od 1.2.0).

Korzystają z niej wszystkie strony, liczniki, wyszukiwanie, kalendarz ICS, eksport, wydruki, pliki, zdjęcia,
historia serwisowa, historia zmian karty, zgłoszenia usterek, przypomnienia i zestawienia.

Zasady:
- Właściciel widzi i zmienia wszystko.
- Moduł: podgląd, dodawanie, edycja, usuwanie, powiadamianie (jak dotąd).
- Rodzaj terminu (po numerze, nie po nazwie): 0 brak dostępu, 1 podgląd, 2 edycja. Termin z nieznanym rodzajem
  widzi tylko właściciel. Nowy rodzaj i nowe konto zaczynają bez dostępu.
- Bycie osobą odpowiedzialną NIE daje dostępu. „Brak dostępu” jest zawsze ważniejszy.
- Własne: karta, pliki karty, urlopy i terminy pracownika (np. badania) są widoczne dla niego zawsze.
- Dane wrażliwe osobno: koszty serwisów, notatki poufne, urlopy, zwolnienia i limity innych osób, eksport.
- Opiekun pojazdu/maszyny widzi tylko uproszczoną kartę i własne zgłoszenia usterek.
"""
from . import config, db

NONE, VIEW, EDIT = 0, 1, 2
LEVELS = {NONE: "Brak dostępu", VIEW: "Podgląd", EDIT: "Edycja"}

# Dane wrażliwe: klucz -> (moduł, opis, czy trzy poziomy)
SENSITIVE = {
    "costs_vehicles": ("vehicles", "Koszty serwisów", True),
    "costs_machines": ("machines", "Koszty serwisów", True),
    "defects_vehicles": ("vehicles", "Zgłoszenia usterek innych osób (edycja = obsługa zgłoszeń)", True),
    "defects_machines": ("machines", "Zgłoszenia usterek innych osób (edycja = obsługa zgłoszeń)", True),
    "private_notes": ("employees", "Notatki poufne o pracownikach", True),
    "leaves": ("employees", "Urlopy innych osób", True),
    "sick": ("employees", "Zwolnienia lekarskie innych osób", True),
    "limits": ("employees", "Limity urlopów i dni zaległe", True),
    "report_vehicles": ("vehicles", "Zgłaszanie usterek każdego pojazdu (nie tylko jako opiekun)", False),
    "report_machines": ("machines", "Zgłaszanie usterek każdej maszyny (nie tylko jako opiekun)", False),
    "export": (None, "Eksport do Excela i CSV, wydruki i pobieranie kalendarza", False),
}
LEAVE_KEYS = ("leaves", "sick", "limits")


def _empty_perms():
    return {m: {a: False for a in config.ACTIONS} for m in config.MODULES}


class Access:
    """Uprawnienia jednego konta. Tworzone raz na żądanie (Ctx) albo dla odbiorcy przypomnień."""

    def __init__(self, user, module_perms=None):
        self.user = user
        self.owner = bool(user) and user["role"] == "owner"
        self.eid = (user or {}).get("employee_id")
        self.uid = (user or {}).get("id")
        if module_perms is None:
            module_perms = load_module_perms(user)
        self.perms = module_perms
        self._cats = None
        self._sens = None
        self._cat_rows = None
        self._leave_terms = None

    # ------------------------------------------------------------ moduły
    def module(self, module, action="view"):
        return bool(self.perms.get(module, {}).get(action))

    # ------------------------------------------------------------ rodzaje terminów
    def _load(self):
        if self._cats is None:
            self._cats, self._sens = {}, {}
            if self.uid and not self.owner:
                for r in db.query("SELECT category_id, level FROM category_permissions WHERE user_id=?", (self.uid,)):
                    self._cats[r["category_id"]] = r["level"]
                for r in db.query("SELECT key, level FROM user_access WHERE user_id=?", (self.uid,)):
                    self._sens[r["key"]] = r["level"]

    def categories(self):
        """{id: wiersz kategorii} – wszystkie rodzaje terminów."""
        if self._cat_rows is None:
            self._cat_rows = {r["id"]: r for r in db.query("SELECT * FROM categories")}
        return self._cat_rows

    def cat_level(self, category_id):
        if self.owner:
            return EDIT
        cat = self.categories().get(category_id)
        if not cat or not self.module(cat["module"], "view"):
            return NONE
        self._load()
        return self._cats.get(category_id, NONE)

    def cats_with(self, module, level=VIEW):
        """Rodzaje modułu z co najmniej danym poziomem."""
        return [c for c in self.categories().values() if c["module"] == module and self.cat_level(c["id"]) >= level]

    # ------------------------------------------------------------ dane wrażliwe
    def sens(self, key):
        if self.owner:
            return EDIT
        meta = SENSITIVE.get(key)
        if not meta:
            return NONE
        if meta[0] and not self.module(meta[0], "view") and key not in ("report_vehicles", "report_machines"):
            return NONE
        self._load()
        return self._sens.get(key, NONE)

    def can_export(self):
        return self.sens("export") >= EDIT

    def costs(self, module, level=VIEW):
        return self.sens(f"costs_{module}") >= level if module in config.HISTORY_MODULES else False

    def private_notes(self, level=VIEW):
        return self.sens("private_notes") >= level

    # ------------------------------------------------------------ urlopy
    def leave_level(self, employee_id, kind):
        """Poziom dostępu do wpisu urlopu/nieobecności danego pracownika."""
        if self.owner:
            return EDIT
        restricted = config.LEAVE_KINDS.get(kind, {}).get("restricted")
        if self.eid and employee_id == self.eid:
            # własne wpisy zawsze widoczne; zmiana tylko z prawem do urlopów (zwolnień) innych osób
            return max(VIEW, self.sens("sick") if restricted else self.sens("leaves"))
        if not self.module("employees", "view"):
            return NONE
        return self.sens("sick") if restricted else self.sens("leaves")

    def leave_kinds(self, employee_id, level=VIEW):
        return [k for k in config.LEAVE_KINDS if self.leave_level(employee_id, k) >= level]

    def limits(self, employee_id=None, level=VIEW):
        if self.owner:
            return True
        if employee_id is not None and self.eid and employee_id == self.eid and level <= VIEW:
            return True
        return self.sens("limits") >= level

    def leave_term_ids(self):
        if self._leave_terms is None:
            self._leave_terms = {r["term_id"]: r for r in db.query(
                "SELECT term_id, employee_id, kind FROM leaves WHERE term_id IS NOT NULL")}
        return self._leave_terms

    # ------------------------------------------------------------ terminy
    def own_term(self, t):
        return bool(self.eid) and t["module"] == "employees" and t["object_id"] == self.eid

    def term_level(self, t):
        """0 / 1 / 2 dla jednego terminu."""
        if self.owner:
            return EDIT
        lv = self.leave_term_ids().get(t["id"])
        if lv:  # przypomnienie o urlopie: jak sam wpis urlopu
            return self.leave_level(lv["employee_id"], lv["kind"])
        lvl = self.cat_level(t.get("category_id"))
        if self.own_term(t):
            return max(VIEW, lvl)
        return lvl

    def can_term(self, t, level=VIEW):
        return self.term_level(t) >= level

    def terms_sql(self, alias=""):
        """(warunek SQL, parametry) – terminy widoczne dla konta. Musi zgadzać się z term_level()."""
        a = alias + "." if alias else ""
        if self.owner:
            return "1", []
        parts, params = [], []
        leave_ids = self.leave_term_ids()
        plain = f"{a}id NOT IN (SELECT term_id FROM leaves WHERE term_id IS NOT NULL)"
        cats = [cid for cid in self.categories() if self.cat_level(cid) >= VIEW]
        if cats:
            parts.append(f"({plain} AND {a}category_id IN ({','.join('?' * len(cats))}))")
            params += cats
        if self.eid:
            parts.append(f"({plain} AND {a}module='employees' AND {a}object_id=?)")
            params.append(self.eid)
        visible_leaves = [tid for tid, lv in leave_ids.items() if self.leave_level(lv["employee_id"], lv["kind"]) >= VIEW]
        if visible_leaves:
            parts.append(f"{a}id IN ({','.join('?' * len(visible_leaves))})")
            params += visible_leaves
        if not parts:
            return "0", []
        return "(" + " OR ".join(parts) + ")", params

    def can_add_term(self, module, category_id):
        return self.module(module, "add") and self.cat_level(category_id) >= EDIT

    # ------------------------------------------------------------ karty obiektów
    def caretaker_of(self, module, obj):
        """Czy konto jest opiekunem (kierowcą) tego pojazdu lub maszyny."""
        return (module in config.HISTORY_MODULES and bool(self.eid) and bool(obj)
                and obj.get("responsible_employee_id") == self.eid)

    def card(self, module, obj):
        """'full' – pełna karta, 'simple' – uproszczona karta opiekuna, None – brak dostępu."""
        if self.owner or self.module(module, "view"):
            return "full"
        if module == "employees" and obj and self.eid == obj.get("id"):
            return "full"
        if self.caretaker_of(module, obj) or (obj and self.can_report(module, obj)):
            return "simple"
        return None

    # ------------------------------------------------------------ zgłoszenia usterek
    def can_report(self, module, obj):
        if module not in config.HISTORY_MODULES or not obj:
            return False
        return self.owner or self.caretaker_of(module, obj) or self.sens(f"report_{module}") >= EDIT

    def reportable(self):
        """Pojazdy i maszyny, na które konto może zgłosić usterkę: [(moduł, obiekt)]."""
        out = []
        for m in config.HISTORY_MODULES:
            table = config.MODULES[m]["table"]
            if self.owner or self.sens(f"report_{m}") >= EDIT:
                rows = db.query(f"SELECT * FROM {table}")
            elif self.eid:
                rows = db.query(f"SELECT * FROM {table} WHERE responsible_employee_id=?", (self.eid,))
            else:
                rows = []
            out += [(m, r) for r in rows]
        return out

    def defects_menu(self):
        """Czy pokazać w menu „Usterki”."""
        if self.owner or any(self.sens(f"{k}_{m}") for k in ("defects", "report") for m in config.HISTORY_MODULES):
            return True
        if self.uid and db.one("SELECT 1 FROM defect_reports WHERE reporter_user_id=? LIMIT 1", (self.uid,)):
            return True
        return bool(self.eid) and any(db.one(f"SELECT 1 FROM {config.MODULES[m]['table']} WHERE responsible_employee_id=? LIMIT 1",
                                             (self.eid,)) for m in config.HISTORY_MODULES)

    def defect_level(self, report):
        if self.owner:
            return EDIT
        lvl = self.sens(f"defects_{report['module']}")
        if self.uid and report.get("reporter_user_id") == self.uid:
            lvl = max(lvl, VIEW)
        return lvl

    def defects_sql(self):
        if self.owner:
            return "1", []
        mods = [m for m in config.HISTORY_MODULES if self.sens(f"defects_{m}") >= VIEW]
        parts, params = ["reporter_user_id=?"], [self.uid or 0]
        if mods:
            parts.append(f"module IN ({','.join('?' * len(mods))})")
            params += mods
        return "(" + " OR ".join(parts) + ")", params

    # ------------------------------------------------------------ pliki
    def attachment_level(self, a, term=None, history=None, report=None):
        """Poziom dostępu do pliku: pliki terminu jak termin, wpisu historii jak wpis, karty jak karta."""
        if self.owner:
            return EDIT
        if a.get("defect_id"):
            report = report or db.one("SELECT * FROM defect_reports WHERE id=?", (a["defect_id"],))
            return self.defect_level(report) if report else NONE
        if a.get("term_id"):
            term = term or db.one("SELECT * FROM terms WHERE id=?", (a["term_id"],))
            return self.term_level(term) if term else NONE
        if a.get("history_id"):
            history = history or db.one("SELECT * FROM service_history WHERE id=?", (a["history_id"],))
            return self.history_level(history) if history else NONE
        if a["module"] == "employees" and self.eid and a.get("object_id") == self.eid:
            return max(VIEW, EDIT if self.module("employees", "edit") else VIEW)
        if not self.module(a["module"], "view"):
            return NONE
        return EDIT if self.module(a["module"], "edit") else VIEW

    # ------------------------------------------------------------ historia serwisowa
    def history_level(self, row):
        """Wpis historii: wymaga podglądu modułu; wpis z terminu – także dostępu do tego terminu."""
        if self.owner:
            return EDIT
        if not self.module(row["module"], "view"):
            return NONE
        lvl = EDIT if self.module(row["module"], "edit") else VIEW
        if row.get("term_id"):
            t = db.one("SELECT * FROM terms WHERE id=?", (row["term_id"],))
            if t:
                lvl = min(lvl, self.term_level(t))
        return lvl

    def hidden_history_terms(self, module, object_id):
        """Numery terminów karty, których konto nie widzi (do odfiltrowania wpisów historii)."""
        if self.owner:
            return set()
        rows = db.query("SELECT * FROM terms WHERE module=? AND object_id=?", (module, object_id))
        return {t["id"] for t in rows if not self.can_term(t)}

    def summary(self):
        return {"owner": self.owner, "perms": self.perms}


# ---------------------------------------------------------------- odczyt i zapis

def load_module_perms(user):
    perms = _empty_perms()
    if not user:
        return perms
    if user["role"] == "owner":
        return {m: {a: True for a in config.ACTIONS} for m in config.MODULES}
    for r in db.query("SELECT * FROM user_permissions WHERE user_id=?", (user["id"],)):
        if r["module"] in perms:
            for a in config.ACTIONS:
                perms[r["module"]][a] = bool(r["can_" + a])
    for m in perms:
        if not perms[m]["view"]:
            perms[m] = {a: False for a in config.ACTIONS}
    return perms


def load_levels(user_id):
    """(rodzaje {id: poziom}, dane wrażliwe {klucz: poziom}) do formularza konta."""
    cats = {r["category_id"]: r["level"] for r in db.query("SELECT category_id, level FROM category_permissions WHERE user_id=?", (user_id,))}
    sens = {r["key"]: r["level"] for r in db.query("SELECT key, level FROM user_access WHERE user_id=?", (user_id,))}
    return cats, sens


def save_levels(conn, user_id, cats, sens):
    conn.execute("DELETE FROM category_permissions WHERE user_id=?", (user_id,))
    conn.execute("DELETE FROM user_access WHERE user_id=?", (user_id,))
    for cid, lvl in cats.items():
        if lvl:
            conn.execute("INSERT INTO category_permissions(user_id,category_id,level) VALUES(?,?,?)", (user_id, cid, lvl))
    for k, lvl in sens.items():
        if lvl and k in SENSITIVE:
            conn.execute("INSERT INTO user_access(user_id,key,level) VALUES(?,?,?)", (user_id, k, lvl))


def for_user(user):
    return Access(user)


def category_id(module, name):
    r = db.one("SELECT id FROM categories WHERE module=? AND name=?", (module, name))
    return r["id"] if r else None
