"""Niezapominajka – zgłaszanie usterek pojazdów i maszyn (od 1.2.0). Ten sam schemat w obu modułach.

- Zgłasza opiekun (kierowca, operator) albo osoba z prawem „Zgłaszanie usterek” w module. Właściciel zawsze.
- Zgłaszający widzi uproszczoną kartę i własne zgłoszenia: bez polis, terminów, kosztów i historii serwisowej.
- Obsługuje właściciel albo osoba z „Zgłoszenia usterek: Edycja”. Powiadomienie dostaje osoba odpowiedzialna za
  serwis modułu (Panel → Rodzaje spraw), a gdy jej brak – właściciele.
- Statusy: nowe, przyjęte, załatwione, odrzucone (z powodem). Po wysłaniu treść się nie zmienia, można dopisać komentarz.
- Załatwienie proponuje wpis do historii serwisowej i łączy go ze zgłoszeniem (bez podwójnych wpisów).
"""
import re
import threading
from datetime import date

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from starlette.datastructures import UploadFile

from . import access, config, db, history as hist, notify, services as svc
from .main import _mark_images, app, ctx, flash, form_data, go, int_or_none, render, store_upload

STATUSES = {"new": "Nowe", "accepted": "Przyjęte", "done": "Załatwione", "rejected": "Odrzucone"}
RECORD = "zgłoszenie usterki"


def _report_or_404(c, rid, level=access.VIEW):
    r = db.one("SELECT * FROM defect_reports WHERE id=?", (rid,))
    if not r:
        raise HTTPException(404)
    if c.acc.defect_level(r) < level:
        raise HTTPException(403)
    return r


def _object(module, oid):
    if module not in config.HISTORY_MODULES:
        raise HTTPException(404)
    obj = svc.get_object(module, oid)
    if not obj:
        raise HTTPException(404)
    return obj


def _enrich(rows):
    names = {}
    for r in rows:
        key = (r["module"], r["object_id"])
        if key not in names:
            names[key] = svc.object_display(r["module"], svc.get_object(*key)) if svc.get_object(*key) else "(usunięty)"
        r["object_name"] = names[key]
        r["status_label"] = STATUSES.get(r["status"], r["status"])
        r["unit"] = config.METER[r["module"]]["unit"]
    return rows


def for_object(c, module, oid):
    """Zgłoszenia karty widoczne dla konta (pełna karta)."""
    where, params = c.acc.defects_sql()
    return _enrich(db.query(f"SELECT * FROM defect_reports WHERE module=? AND object_id=? AND {where} ORDER BY id DESC LIMIT 50",
                            [module, oid] + params))


def pending_count(c):
    """Nowe zgłoszenia do obsłużenia (pulpit)."""
    mods = [m for m in config.HISTORY_MODULES if c.acc.sens(f"defects_{m}") >= access.EDIT]
    if not mods:
        return 0
    return db.one(f"SELECT COUNT(*) n FROM defect_reports WHERE status='new' AND module IN ({','.join('?' * len(mods))})",
                  mods)["n"]


def simple_card(request, c, module, obj):
    """Uproszczona karta dla opiekuna: dane pojazdu/maszyny, zgłoszenie usterki i własne zgłoszenia."""
    mine = _enrich(db.query("SELECT * FROM defect_reports WHERE module=? AND object_id=? AND reporter_user_id=? ORDER BY id DESC",
                            (module, obj["id"], c.user["id"])))
    fields = [f for f in config.MODULES[module]["fields"] if f["name"] in
              ("registration", "name", "brand_model", "production_year", "inventory_number", "serial_number", "manufacturer",
               "location")]
    return render(request, "object_simple.html", c, module=module, meta=config.MODULES[module], obj=obj,
                  title=svc.object_display(module, obj), fields=fields, reports=mine,
                  can_report=c.acc.can_report(module, obj), meter=config.METER[module], errors=[], v={})


def handler_employee(module):
    eid = int_or_none(db.get_settings().get(f"defect_handler_{module}"))
    return svc.get_object("employees", eid) if eid else None


def _notify_new(report):
    """Powiadomienie o nowym zgłoszeniu: istniejące kanały, bez kosztów i danych polisy."""
    s = db.get_settings()
    obj = svc.get_object(report["module"], report["object_id"])
    what = svc.object_display(report["module"], obj)
    unit = config.METER[report["module"]]["unit"]
    text = (f"{config.APP_NAME}: nowe zgłoszenie usterki – {what}: {report['description'][:300]}"
            + (f" ({report['meter']} {unit})" if report["meter"] is not None else ""))
    link = f"{notify.base_url(s)}/zgloszenia/{report['id']}"
    recipients = []
    emp = handler_employee(report["module"])
    if emp:
        recipients.append((f"{emp['first_name']} {emp['last_name']}", emp.get("email"), emp.get("phone"), emp.get("notify_channel")))
    else:
        for u in db.query("SELECT * FROM users WHERE role='owner' AND active=1"):
            recipients.append((u["full_name"] or u["username"], u.get("email"), u.get("phone"), u.get("notify_channel")))
    for name, email, phone, channel in recipients:
        channel = channel or "none"
        if email and channel in ("email", "both") and notify.email_configured(s):
            try:
                notify.send_email(s, email, f"Zgłoszenie usterki: {what}", f"{text}\n\nSzczegóły: {link}\n")
                notify.log("usterka", "email", name, email, None, f"Zgłoszenie usterki: {what}", True)
            except notify.SendError as exc:
                notify.log("usterka", "email", name, email, None, f"Zgłoszenie usterki: {what}", False, str(exc))
        if phone and channel in ("sms", "both") and notify.sms_configured(s):
            try:
                notify.send_sms(s, phone, f"{text[:250]} {link}")
                notify.log("usterka", "sms", name, phone, None, f"Zgłoszenie usterki: {what}", True)
            except notify.SendError as exc:
                notify.log("usterka", "sms", name, phone, None, f"Zgłoszenie usterki: {what}", False, str(exc))


def _audit_view(r):
    return {"object_id": r["object_id"], "status": STATUSES.get(r["status"]), "opis": r["description"],
            "licznik": r["meter"], "odpowiedź": r["answer"], "nr wpisu historii": r["history_id"]}


def _meter(raw):
    raw = re.sub(r"[\s\u00a0]", "", raw or "")
    if not raw:
        return None, None
    if re.fullmatch(r"\d{1,9}", raw):
        return int(raw), None
    return None, "Licznik musi być liczbą całkowitą, bez jednostki."


@app.get("/m/{module}/{oid}/usterka")
def defect_form_redirect(request: Request, module: str, oid: int):
    """Adres formularza otwarty wprost (np. po odświeżeniu) – wróć do karty z formularzem zgłoszenia."""
    ctx(request)  # tylko po zalogowaniu; dostęp do karty sprawdza sama karta
    if module not in ("vehicles", "machines"):
        raise HTTPException(404)
    return go(f"/m/{module}/{oid}")


@app.post("/m/{module}/{oid}/usterka")
async def defect_create(request: Request, module: str, oid: int):
    c = ctx(request)
    obj = _object(module, oid)
    if not c.acc.can_report(module, obj):
        raise HTTPException(403)
    form = await form_data(request)
    desc = (form.get("description") or "").strip()[:2000]
    meter, err = _meter(form.get("meter"))
    errors = [] if desc else ["Opisz usterkę."]
    if err:
        errors.append(err)
    photo = form.get("photo")
    stored = None
    if not errors and isinstance(photo, UploadFile) and photo.filename:
        try:
            stored = await store_upload(photo, images_only=True)
        except ValueError as e:
            errors.append(str(e))
    if errors:
        flash(request, " ".join(errors), "error")
        return go(f"/m/{module}/{oid}#usterki")
    now = db.now_str()
    with db.tx() as conn:
        rid = conn.execute("""INSERT INTO defect_reports(module,object_id,reporter_user_id,reporter_name,description,meter,status,
                              created_at,updated_at) VALUES(?,?,?,?,?,?,'new',?,?)""",
                           (module, oid, c.user["id"], c.user["full_name"] or c.user["username"], desc, meter, now, now)).lastrowid
        if stored:
            name, size, mime = stored
            conn.execute("""INSERT INTO attachments(module,object_id,original_name,stored_name,mime,size,uploaded_by,uploaded_at,defect_id)
                            VALUES(?,?,?,?,?,?,?,?,?)""",
                         (module, oid, "usterka" + name[name.rfind("."):], name, mime, size, c.user["id"], now, rid))
    report = db.one("SELECT * FROM defect_reports WHERE id=?", (rid,))
    c.audit("create", module, RECORD, rid, f"Zgłoszono usterkę: {svc.object_display(module, obj)}", None, _audit_view(report))
    threading.Thread(target=_notify_new, args=(report,), daemon=True).start()
    flash(request, "Wysłano zgłoszenie usterki. Status zobaczysz na tej karcie.")
    return go(f"/zgloszenia/{rid}")


@app.get("/zgloszenia", response_class=HTMLResponse)
def defect_list(request: Request, status: str = ""):
    c = ctx(request)
    where, params = c.acc.defects_sql()
    sql = f"SELECT * FROM defect_reports WHERE {where}"
    if status in STATUSES:
        sql += " AND status=?"
        params.append(status)
    rows = _enrich(db.query(sql + " ORDER BY status<>'new', id DESC LIMIT 300", params))
    for r in rows:
        r["can_handle"] = c.acc.defect_level(r) >= access.EDIT
    return render(request, "defects.html", c, rows=rows, statuses=STATUSES, cur_status=status)


@app.get("/zgloszenia/{rid}", response_class=HTMLResponse)
def defect_detail(request: Request, rid: int):
    c = ctx(request)
    r = _enrich([_report_or_404(c, rid)])[0]
    obj = svc.get_object(r["module"], r["object_id"])
    comments = db.query("SELECT * FROM defect_comments WHERE report_id=? ORDER BY id", (rid,))
    photos = _mark_images(db.query("SELECT * FROM attachments WHERE defect_id=? ORDER BY id", (rid,)))
    handle = c.acc.defect_level(r) >= access.EDIT
    entry = db.one("SELECT * FROM service_history WHERE id=?", (r["history_id"],)) if r["history_id"] else None
    return render(request, "defect_detail.html", c, r=r, obj=obj, comments=comments, photos=photos, handle=handle,
                  statuses=STATUSES, entry=entry, card=c.acc.card(r["module"], obj) if obj else None,
                  kinds=hist.kinds(r["module"]), today_iso=date.today().isoformat())


@app.post("/zgloszenia/{rid}/komentarz")
async def defect_comment(request: Request, rid: int):
    c = ctx(request)
    r = _report_or_404(c, rid)
    form = await form_data(request)
    text = (form.get("text") or "").strip()[:2000]
    if text:
        db.execute("INSERT INTO defect_comments(report_id,user_id,username,kind,text,created_at) VALUES(?,?,?,?,?,?)",
                   (rid, c.user["id"], c.user["full_name"] or c.user["username"], "comment", text, db.now_str()))
        c.audit("update", r["module"], RECORD, rid, "Dopisano komentarz do zgłoszenia usterki", None,
                {"object_id": r["object_id"], "komentarz": text})
        flash(request, "Dodano komentarz.")
    return go(f"/zgloszenia/{rid}")


@app.post("/zgloszenia/{rid}/status")
async def defect_status(request: Request, rid: int):
    c = ctx(request)
    r = _report_or_404(c, rid, access.EDIT)
    form = await form_data(request)
    new = form.get("status")
    answer = (form.get("answer") or "").strip()[:2000] or None
    if new not in STATUSES or new == "new":
        raise HTTPException(400)
    if new == "rejected" and not answer:
        flash(request, "Przy odrzuceniu podaj powód.", "error")
        return go(f"/zgloszenia/{rid}")
    entry_id = None
    with db.tx() as conn:
        cur = conn.execute("SELECT * FROM defect_reports WHERE id=?", (rid,)).fetchone()
        if cur["status"] in ("done", "rejected") and new == cur["status"]:
            return go(f"/zgloszenia/{rid}")  # podwójne kliknięcie
        if new == "done" and form.get("to_history") and not cur["history_id"]:
            done_on = svc.parse_date(form.get("h_done_on")) or date.today()
            kind = form.get("h_kind") if form.get("h_kind") in hist.kinds(r["module"]) else "naprawa"
            meter, _ = _meter(form.get("h_meter"))
            desc = (form.get("h_description") or "").strip()[:2000] or r["description"]
            now = db.now_str()
            entry_id = conn.execute("""INSERT INTO service_history(module,object_id,done_on,kind,meter,description,contractor,
                                       created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                                    (r["module"], r["object_id"], done_on.isoformat(), kind,
                                     meter if meter is not None else r["meter"], desc,
                                     (form.get("h_contractor") or "").strip()[:200] or None, c.user["id"], now, now)).lastrowid
        changed = conn.execute("UPDATE defect_reports SET status=?, answer=COALESCE(?, answer), handled_by=?, "
                               "history_id=COALESCE(history_id, ?), updated_at=? WHERE id=? AND status=?",
                               (new, answer, c.user["id"], entry_id, db.now_str(), rid, cur["status"])).rowcount
        if not changed:
            raise HTTPException(409, "Zgłoszenie zmienił w tym czasie ktoś inny. Odśwież stronę.")
        conn.execute("INSERT INTO defect_comments(report_id,user_id,username,kind,text,created_at) VALUES(?,?,?,?,?,?)",
                     (rid, c.user["id"], c.user["full_name"] or c.user["username"], "status",
                      f"{STATUSES[new]}" + (f": {answer}" if answer else ""), db.now_str()))
    after = db.one("SELECT * FROM defect_reports WHERE id=?", (rid,))
    c.audit("update", r["module"], RECORD, rid, f"Zgłoszenie usterki: {STATUSES[r['status']]} → {STATUSES[new]}",
            _audit_view(r), _audit_view(after))
    if entry_id:
        c.audit("create", r["module"], "wpis historii", entry_id, "Dodano do historii serwisowej (zgłoszenie usterki)", None,
                hist.with_custom(db.one("SELECT * FROM service_history WHERE id=?", (entry_id,))))
    flash(request, f"Status zgłoszenia: {STATUSES[new].lower()}." + (" Dodano wpis do historii serwisowej." if entry_id else ""))
    return go(f"/zgloszenia/{rid}")

