"""Niezapominajka – historia serwisowa pojazdów i maszyn."""
import re
from datetime import date

from . import config, db, services as svc

_SKIP = re.compile(r"ubezpiecz|leasing|\brat[ay]\b|\boc\b|\bac\b|podat|opłat|polis|abonament|winiet")
_KINDS = [("udt", r"\budt\b|dozor"), ("opony", r"opon|\bkół\b|\bkoła\b"), ("naprawa", r"napraw|awari|remont|usterk"),
          ("serwis", r"serwis|konserwac|\bolej"), ("przeglad", r"przegląd|badani")]


def section(module):
    """Nazwa działu historii w panelu i we własnych polach."""
    return "history_" + module


def kinds(module, *used):
    """{klucz: nazwa} rodzajów do wyboru; „used” dodaje rodzaje usunięte z listy, ale obecne we wpisach."""
    out = {r["key"]: r["name"] for r in db.query("SELECT key, name FROM history_kinds WHERE module=? ORDER BY sort, name", (module,))}
    for key in used:
        if key and key not in out:
            out[key] = config.HISTORY_KINDS.get(key, key)
    return out


def used_kinds(module, object_id):
    return [r["kind"] for r in db.query("SELECT DISTINCT kind FROM service_history WHERE module=? AND object_id=?", (module, object_id))]


def kind_label(module, key):
    return kinds(module, key).get(key, "")


def suggest(category, available):
    """(rodzaj wpisu, czy domyślnie zapisać do historii) na podstawie rodzaju sprawy w terminie."""
    c = str(category or "").lower()
    kind = next((k for k, rx in _KINDS if k in available and re.search(rx, c)), "inne")
    return kind, not _SKIP.search(c)


def query(module, object_id, kind="", year=""):
    sql = "SELECT * FROM service_history WHERE module=? AND object_id=?"
    params = [module, object_id]
    if kind:
        sql += " AND kind=?"
        params.append(kind)
    if re.fullmatch(r"\d{4}", str(year or "")):
        sql += " AND substr(done_on,1,4)=?"
        params.append(str(year))
    rows = db.query(sql + " ORDER BY done_on DESC, id DESC", params)
    names = kinds(module, *{r["kind"] for r in rows})
    fields = svc.custom_fields(section(module))
    values = {}
    if fields:
        for v in db.query("SELECT c.object_id, c.field_id, c.value FROM custom_values c JOIN service_history h ON h.id=c.object_id "
                          "WHERE c.module=? AND h.module=? AND h.object_id=?", (section(module), module, object_id)):
            values.setdefault(v["object_id"], {})[v["field_id"]] = v["value"]
    for r in rows:
        r["kind_label"] = names[r["kind"]]
        r["values"] = values.get(r["id"], {})
        r["custom"] = [(f["name"], svc.fmt_date(r["values"][f["id"]]) if f["field_type"] == "date" else r["values"][f["id"]])
                       for f in fields if r["values"].get(f["id"])]
        r["result_label"] = config.HISTORY_RESULTS.get(r["result"], "")
    return rows


def summary(rows):
    year = str(date.today().year)
    metered = [r for r in rows if r["meter"] is not None]
    return {
        "inspection": next((r for r in rows if r["kind"] in ("przeglad", "udt")), None),
        "service": next((r for r in rows if r["kind"] == "serwis"), None),
        "meter": metered[0] if metered else None,
        "cost_year": sum(r["cost"] or 0 for r in rows if r["done_on"][:4] == year),
        "cost_total": sum(r["cost"] or 0 for r in rows),
        "years": sorted({r["done_on"][:4] for r in rows}, reverse=True),
    }


def meter_warning(module, row):
    """Ostrzeżenie, gdy licznik cofa się względem sąsiednich wpisów."""
    if row["meter"] is None:
        return None
    unit = config.METER[module]["unit"]
    base = "SELECT meter, done_on FROM service_history WHERE module=? AND object_id=? AND id<>? AND meter IS NOT NULL "
    p = (module, row["object_id"], row["id"], row["done_on"])
    prev = db.one(base + "AND done_on<=? ORDER BY meter DESC LIMIT 1", p)
    if prev and row["meter"] < prev["meter"]:
        return prev, unit, "niższy niż wcześniejszy"
    nxt = db.one(base + "AND done_on>? ORDER BY meter LIMIT 1", p)
    if nxt and row["meter"] > nxt["meter"]:
        return nxt, unit, "wyższy niż późniejszy"
    return None


def with_custom(row):
    """Wpis razem z własnymi polami – do dziennika zdarzeń."""
    mod = section(row["module"])
    values = svc.custom_values(mod, row["id"])
    return {**row, **{"pole: " + f["name"]: values.get(f["id"]) or "" for f in svc.custom_fields(mod)}}
