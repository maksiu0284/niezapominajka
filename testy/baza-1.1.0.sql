-- Baza testowa z wersji 1.1.0. Wyłącznie dane fikcyjne.
BEGIN TRANSACTION;
CREATE TABLE attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    object_id INTEGER,
    term_id INTEGER REFERENCES terms(id) ON DELETE CASCADE,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL,
    mime TEXT,
    size INTEGER,
    uploaded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    uploaded_at TEXT
, category TEXT, history_id INTEGER REFERENCES service_history(id) ON DELETE CASCADE);
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    user_id INTEGER,
    username TEXT,
    action TEXT NOT NULL,
    module TEXT,
    record_type TEXT,
    record_id INTEGER,
    description TEXT,
    before_json TEXT,
    after_json TEXT,
    ip TEXT
, object_id INTEGER);
INSERT INTO "audit_log" VALUES(1,'2026-12-22 08:38:03',1,'szef','setup',NULL,'system',NULL,'Kreator: utworzono głównego właściciela i ustawienia firmy',NULL,NULL,'127.0.0.1',NULL);
INSERT INTO "audit_log" VALUES(2,'2026-12-22 08:38:03',1,'szef','create','employees','pracownik',1,'Dodano: Jan Przykładowy',NULL,'{"id": 1, "first_name": "Jan", "last_name": "Przykładowy", "position": "Mechanik", "phone": "111111111", "email": null, "contract_type": null, "hired_on": null, "notes": null, "photo_path": null, "notify_channel": "none", "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(3,'2026-12-22 08:38:03',1,'szef','create','employees','pracownik',2,'Dodano: Ewa Testowa',NULL,'{"id": 2, "first_name": "Ewa", "last_name": "Testowa", "position": "Mechanik", "phone": "111111111", "email": null, "contract_type": null, "hired_on": null, "notes": null, "photo_path": null, "notify_channel": "none", "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',2);
INSERT INTO "audit_log" VALUES(4,'2026-12-22 08:38:03',1,'szef','create','employees','pracownik',3,'Dodano: Piotr Fikcyjny',NULL,'{"id": 3, "first_name": "Piotr", "last_name": "Fikcyjny", "position": "Mechanik", "phone": "111111111", "email": null, "contract_type": null, "hired_on": null, "notes": null, "photo_path": null, "notify_channel": "none", "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',3);
INSERT INTO "audit_log" VALUES(5,'2026-12-22 08:38:03',1,'szef','create','vehicles','pojazd',1,'Dodano: Bus dostawczy (WA 00001)',NULL,'{"id": 1, "name": "Bus dostawczy", "registration": "WA 00001", "brand_model": null, "vin": null, "production_year": null, "responsible_employee_id": 1, "notes": null, "photo_path": null, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(6,'2026-12-22 08:38:03',1,'szef','create','machines','maszyna',1,'Dodano: Podnośnik',NULL,'{"id": 1, "name": "Podnośnik", "inventory_number": null, "serial_number": null, "manufacturer": null, "location": null, "responsible_employee_id": 2, "notes": null, "photo_path": null, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(7,'2026-12-22 08:38:03',1,'szef','create','vehicles','termin',1,'Dodano termin: Przegląd rejestracyjny – Bus dostawczy (WA 00001) (27.12.2026)',NULL,'{"id": 1, "module": "vehicles", "object_id": 1, "category": "Przegląd rejestracyjny", "title": null, "due_date": "2026-12-27", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": 149.0, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(8,'2026-12-22 08:38:03',1,'szef','create','vehicles','termin',2,'Dodano termin: Ubezpieczenie OC/AC – Bus dostawczy (WA 00001) (27.12.2026)',NULL,'{"id": 2, "module": "vehicles", "object_id": 1, "category": "Ubezpieczenie OC/AC", "title": null, "due_date": "2026-12-27", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": 1800.0, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(9,'2026-12-22 08:38:03',1,'szef','create','machines','termin',3,'Dodano termin: Serwis – Podnośnik (27.12.2026)',NULL,'{"id": 3, "module": "machines", "object_id": 1, "category": "Serwis", "title": null, "due_date": "2026-12-27", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": 500.0, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(10,'2026-12-22 08:38:04',1,'szef','create','employees','termin',4,'Dodano termin: Badania lekarskie – Jan Przykładowy (27.12.2026)',NULL,'{"id": 4, "module": "employees", "object_id": 1, "category": "Badania lekarskie", "title": null, "due_date": "2026-12-27", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": null, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:04", "updated_at": "2026-12-22 08:38:04"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(11,'2026-12-22 08:38:04',1,'szef','done','vehicles','termin',1,'Wykonano: Przegląd rejestracyjny – Bus dostawczy (WA 00001) (23.10.2026)','{"id": 1, "module": "vehicles", "object_id": 1, "category": "Przegląd rejestracyjny", "title": null, "due_date": "2026-12-27", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": 149.0, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','{"id": 1, "module": "vehicles", "object_id": 1, "category": "Przegląd rejestracyjny", "title": null, "due_date": "2026-12-27", "status": "done", "done_date": "2026-10-23", "done_note": "wszystko dobrze", "done_by": 1, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": 149.0, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:04"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(12,'2026-12-22 08:38:04',1,'szef','done','vehicles','termin',2,'Wykonano: Ubezpieczenie OC/AC – Bus dostawczy (WA 00001) (23.10.2026)','{"id": 2, "module": "vehicles", "object_id": 1, "category": "Ubezpieczenie OC/AC", "title": null, "due_date": "2026-12-27", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": 1800.0, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:03"}','{"id": 2, "module": "vehicles", "object_id": 1, "category": "Ubezpieczenie OC/AC", "title": null, "due_date": "2026-12-27", "status": "done", "done_date": "2026-10-23", "done_note": "wszystko dobrze", "done_by": 1, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": "Warsztat ABC", "amount": 1800.0, "document_number": null, "notes": null, "previous_id": null, "created_by": 1, "created_at": "2026-12-22 08:38:03", "updated_at": "2026-12-22 08:38:04"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(13,'2026-12-22 10:47:36',1,'szef','login',NULL,'konto',1,'Zalogowano',NULL,NULL,'127.0.0.1',NULL);
INSERT INTO "audit_log" VALUES(14,'2026-12-22 10:47:36',1,'szef','delete','vehicles','wpis historii',1,'Usunięto wpis z historii serwisowej: Przegląd – Bus dostawczy (WA 00001) (23.10.2026)','{"id": 1, "module": "vehicles", "object_id": 1, "term_id": 1, "done_on": "2026-10-23", "kind": "przeglad", "meter": null, "description": "wszystko dobrze", "contractor": "Warsztat ABC", "cost": 149.0, "invoice": null, "result": null, "created_by": 1, "created_at": "2026-12-22 10:47:35", "updated_at": "2026-12-22 10:47:35"}',NULL,'127.0.0.1',1);
INSERT INTO "audit_log" VALUES(15,'2026-12-22 10:47:36',1,'szef','create','machines','wpis historii',2,'Dodano wpis w historii serwisowej: Opony – Podnośnik (21.11.2026)',NULL,'{"id": 2, "module": "machines", "object_id": 1, "term_id": null, "done_on": "2026-11-21", "kind": "opony", "meter": 900, "description": "Koła podnośnika", "contractor": null, "cost": 400.0, "invoice": null, "result": null, "created_by": 1, "created_at": "2026-12-22 10:47:36", "updated_at": "2026-12-22 10:47:36"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(16,'2026-12-22 10:47:36',1,'szef','create','vehicles','wpis historii',3,'Dodano wpis w historii serwisowej: Naprawa – Bus dostawczy (WA 00001) (22.10.2026)',NULL,'{"id": 3, "module": "vehicles", "object_id": 1, "term_id": null, "done_on": "2026-10-22", "kind": "naprawa", "meter": 120000, "description": null, "contractor": null, "cost": 250.0, "invoice": null, "result": null, "created_by": 1, "created_at": "2026-12-22 10:47:36", "updated_at": "2026-12-22 10:47:36"}','127.0.0.1',1);
INSERT INTO "audit_log" VALUES(17,'2026-12-22 10:47:36',1,'szef','update','employees','limit urlopu',1,'Limit urlopu na 2026 rok: Jan Przykładowy','{"employee_id": 1, "limit": null, "na żądanie": null, "zaległy": null}','{"employee_id": 1, "limit": 26, "na żądanie": 4, "zaległy": "automatycznie"}','127.0.0.1',1);
CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    name TEXT NOT NULL,
    interval_value INTEGER,
    interval_unit TEXT,
    sort INTEGER NOT NULL DEFAULT 0,
    UNIQUE(module, name)
);
INSERT INTO "categories" VALUES(1,'employees','Badania lekarskie okresowe',NULL,NULL,0);
INSERT INTO "categories" VALUES(2,'employees','Szkolenie BHP okresowe',NULL,NULL,1);
INSERT INTO "categories" VALUES(3,'employees','Koniec umowy',NULL,NULL,2);
INSERT INTO "categories" VALUES(4,'employees','Uprawnienia (UDT, SEP, prawo jazdy)',NULL,NULL,3);
INSERT INTO "categories" VALUES(5,'employees','Badania psychotechniczne',5,'years',4);
INSERT INTO "categories" VALUES(6,'employees','Ubezpieczenie pracownika',12,'months',5);
INSERT INTO "categories" VALUES(7,'employees','Inne',NULL,NULL,6);
INSERT INTO "categories" VALUES(8,'vehicles','Przegląd techniczny',12,'months',7);
INSERT INTO "categories" VALUES(9,'vehicles','Ubezpieczenie OC',12,'months',8);
INSERT INTO "categories" VALUES(10,'vehicles','Ubezpieczenie AC',12,'months',9);
INSERT INTO "categories" VALUES(11,'vehicles','Serwis okresowy',12,'months',10);
INSERT INTO "categories" VALUES(12,'vehicles','Wymiana opon',6,'months',11);
INSERT INTO "categories" VALUES(13,'vehicles','Legalizacja tachografu',2,'years',12);
INSERT INTO "categories" VALUES(14,'vehicles','Rata leasingu',1,'months',13);
INSERT INTO "categories" VALUES(15,'vehicles','Inne',NULL,NULL,14);
INSERT INTO "categories" VALUES(16,'machines','Przegląd okresowy',12,'months',15);
INSERT INTO "categories" VALUES(17,'machines','Serwis',6,'months',16);
INSERT INTO "categories" VALUES(18,'machines','Badanie UDT',12,'months',17);
INSERT INTO "categories" VALUES(19,'machines','Pomiary elektryczne',5,'years',18);
INSERT INTO "categories" VALUES(20,'machines','Kalibracja / legalizacja',12,'months',19);
INSERT INTO "categories" VALUES(21,'machines','Inne',NULL,NULL,20);
INSERT INTO "categories" VALUES(22,'company','Płatność',1,'months',21);
INSERT INTO "categories" VALUES(23,'company','Podatek',1,'months',22);
INSERT INTO "categories" VALUES(24,'company','ZUS',1,'months',23);
INSERT INTO "categories" VALUES(25,'company','Licencja / abonament',12,'months',24);
INSERT INTO "categories" VALUES(26,'company','Umowa najmu / dzierżawy',NULL,NULL,25);
INSERT INTO "categories" VALUES(27,'company','Ubezpieczenie firmy',12,'months',26);
INSERT INTO "categories" VALUES(28,'company','Inne',NULL,NULL,27);
CREATE TABLE custom_fields (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    name TEXT NOT NULL,
    field_type TEXT NOT NULL CHECK(field_type IN ('text','number','date')),
    required INTEGER NOT NULL DEFAULT 0,
    sort INTEGER NOT NULL DEFAULT 0,
    UNIQUE(module, name)
);
CREATE TABLE custom_values (
    module TEXT NOT NULL,
    object_id INTEGER NOT NULL,
    field_id INTEGER NOT NULL REFERENCES custom_fields(id) ON DELETE CASCADE,
    value TEXT,
    PRIMARY KEY(module, object_id, field_id)
);
CREATE TABLE employee_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    number TEXT,
    issued_on DATE,
    returned_on DATE,
    notes TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE employee_licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    number TEXT,
    categories TEXT,
    valid_until DATE,
    notes TEXT,
    term_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    position TEXT,
    phone TEXT,
    email TEXT,
    contract_type TEXT,
    hired_on DATE,
    notes TEXT,
    photo_path TEXT,
    notify_channel TEXT NOT NULL DEFAULT 'none',
    created_at TEXT,
    updated_at TEXT
, department TEXT, supervisor_id INTEGER REFERENCES employees(id) ON DELETE SET NULL, emergency_name TEXT, emergency_relation TEXT, emergency_phone TEXT, private_notes TEXT);
INSERT INTO "employees" VALUES(1,'Jan','Przykładowy','Mechanik','111111111',NULL,NULL,NULL,NULL,NULL,'none','2026-12-22 08:38:03','2026-12-22 08:38:03',NULL,NULL,NULL,NULL,NULL,NULL);
INSERT INTO "employees" VALUES(2,'Ewa','Testowa','Mechanik','111111111',NULL,NULL,NULL,NULL,NULL,'none','2026-12-22 08:38:03','2026-12-22 08:38:03',NULL,NULL,NULL,NULL,NULL,NULL);
INSERT INTO "employees" VALUES(3,'Piotr','Fikcyjny','Mechanik','111111111',NULL,NULL,NULL,NULL,NULL,'none','2026-12-22 08:38:03','2026-12-22 08:38:03',NULL,NULL,NULL,NULL,NULL,NULL);
CREATE TABLE leave_days (
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    day DATE NOT NULL,
    leave_id INTEGER NOT NULL REFERENCES leaves(id) ON DELETE CASCADE,
    PRIMARY KEY(employee_id, day)
);
CREATE TABLE leave_limits (
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    days INTEGER NOT NULL DEFAULT 0,
    on_demand INTEGER NOT NULL DEFAULT 4,
    carry_over INTEGER,
    PRIMARY KEY(employee_id, year)
);
INSERT INTO "leave_limits" VALUES(1,2026,26,4,NULL);
CREATE TABLE leaves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    note TEXT,
    term_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE login_throttle (
    ip TEXT PRIMARY KEY,
    fails INTEGER NOT NULL DEFAULT 0,
    last_fail REAL,
    next_allowed REAL
);
CREATE TABLE machines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    inventory_number TEXT UNIQUE,
    serial_number TEXT,
    manufacturer TEXT,
    location TEXT,
    responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    notes TEXT,
    photo_path TEXT,
    created_at TEXT,
    updated_at TEXT
);
INSERT INTO "machines" VALUES(1,'Podnośnik',NULL,NULL,NULL,NULL,2,NULL,NULL,'2026-12-22 08:38:03','2026-12-22 08:38:03');
CREATE TABLE notification_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    channel TEXT NOT NULL,
    recipient TEXT,
    address TEXT,
    term_id INTEGER,
    subject TEXT,
    ok INTEGER NOT NULL,
    error TEXT
);
CREATE TABLE notification_sent (
    term_id INTEGER NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
    recipient TEXT NOT NULL,
    channel TEXT NOT NULL,
    stage TEXT NOT NULL,
    ts TEXT NOT NULL,
    PRIMARY KEY(term_id, recipient, channel, stage)
);
CREATE TABLE service_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    object_id INTEGER NOT NULL,
    term_id INTEGER UNIQUE REFERENCES terms(id) ON DELETE SET NULL,
    done_on DATE NOT NULL,
    kind TEXT NOT NULL,
    meter INTEGER,
    description TEXT,
    contractor TEXT,
    cost REAL,
    invoice TEXT,
    result TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
INSERT INTO "service_history" VALUES(2,'machines',1,NULL,'2026-11-21','opony',900,'Koła podnośnika',NULL,400.0,NULL,NULL,1,'2026-12-22 10:47:36','2026-12-22 10:47:36');
INSERT INTO "service_history" VALUES(3,'vehicles',1,NULL,'2026-10-22','naprawa',120000,NULL,NULL,250.0,NULL,NULL,1,'2026-12-22 10:47:36','2026-12-22 10:47:36');
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    user_id INTEGER,
    data TEXT,
    created_at TEXT,
    last_seen TEXT,
    expires_at REAL NOT NULL,
    ip TEXT,
    user_agent TEXT
);
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
INSERT INTO "settings" VALUES('company_name','Firma Testowa');
INSERT INTO "settings" VALUES('remind_days','30');
INSERT INTO "settings" VALUES('urgent_days','7');
INSERT INTO "settings" VALUES('setup_done','1');
INSERT INTO "settings" VALUES('template_sms','Dzień dobry {osoba}. Przypomnienie z firmy {firma}: {sprawa} – {obiekt}. Termin: {termin} ({ile}). Proszę o zajęcie się sprawą.');
INSERT INTO "settings" VALUES('template_email_subject','Przypomnienie: {sprawa} – termin {termin}');
INSERT INTO "settings" VALUES('template_email_body','Dzień dobry {osoba},

przypominam o terminie: {sprawa}
Dotyczy: {obiekt}
Termin: {termin} ({ile})

Proszę o zajęcie się sprawą.

Pozdrawiam
{nadawca}
{firma}');
INSERT INTO "settings" VALUES('update_check','0');
INSERT INTO "settings" VALUES('update_latest','');
INSERT INTO "settings" VALUES('update_url','');
INSERT INTO "settings" VALUES('update_checked_at','');
INSERT INTO "settings" VALUES('notify_enabled','0');
INSERT INTO "settings" VALUES('notify_hour','7');
INSERT INTO "settings" VALUES('notify_last_run','');
INSERT INTO "settings" VALUES('notify_stage_soon','1');
INSERT INTO "settings" VALUES('notify_stage_urgent','1');
INSERT INTO "settings" VALUES('notify_stage_overdue','1');
INSERT INTO "settings" VALUES('notify_repeat_days','7');
INSERT INTO "settings" VALUES('notify_digest_empty','0');
INSERT INTO "settings" VALUES('smtp_host','');
INSERT INTO "settings" VALUES('smtp_port','587');
INSERT INTO "settings" VALUES('smtp_security','starttls');
INSERT INTO "settings" VALUES('smtp_user','');
INSERT INTO "settings" VALUES('smtp_password','');
INSERT INTO "settings" VALUES('smtp_from','');
INSERT INTO "settings" VALUES('smtp_from_name','');
INSERT INTO "settings" VALUES('sms_provider','none');
INSERT INTO "settings" VALUES('smsapi_token','');
INSERT INTO "settings" VALUES('smsapi_from','');
INSERT INTO "settings" VALUES('smsapi_test','0');
INSERT INTO "settings" VALUES('android_mode','local');
INSERT INTO "settings" VALUES('android_url','');
INSERT INTO "settings" VALUES('android_user','');
INSERT INTO "settings" VALUES('android_password','');
INSERT INTO "settings" VALUES('remote_mode','off');
INSERT INTO "settings" VALUES('public_url','');
INSERT INTO "settings" VALUES('https_cert','');
INSERT INTO "settings" VALUES('https_key','');
INSERT INTO "settings" VALUES('twofa_enabled','0');
INSERT INTO "settings" VALUES('leave_carry_first','1');
CREATE TABLE terms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    object_id INTEGER,
    category TEXT NOT NULL,
    title TEXT,
    due_date DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','done')),
    done_date DATE,
    done_note TEXT,
    done_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    interval_value INTEGER,
    interval_unit TEXT,
    remind_days INTEGER,
    responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    counterparty TEXT,
    amount REAL,
    document_number TEXT,
    notes TEXT,
    previous_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT,
    updated_at TEXT
);
INSERT INTO "terms" VALUES(1,'vehicles',1,'Przegląd rejestracyjny',NULL,'2026-12-27','done','2026-10-23','wszystko dobrze',1,NULL,NULL,NULL,NULL,'Warsztat ABC',149.0,NULL,NULL,NULL,1,'2026-12-22 08:38:03','2026-12-22 08:38:04');
INSERT INTO "terms" VALUES(2,'vehicles',1,'Ubezpieczenie OC/AC',NULL,'2026-12-27','done','2026-10-23','wszystko dobrze',1,NULL,NULL,NULL,NULL,'Warsztat ABC',1800.0,NULL,NULL,NULL,1,'2026-12-22 08:38:03','2026-12-22 08:38:04');
INSERT INTO "terms" VALUES(3,'machines',1,'Serwis',NULL,'2026-12-27','open',NULL,NULL,NULL,NULL,NULL,NULL,NULL,'Warsztat ABC',500.0,NULL,NULL,NULL,1,'2026-12-22 08:38:03','2026-12-22 08:38:03');
INSERT INTO "terms" VALUES(4,'employees',1,'Badania lekarskie',NULL,'2026-12-27','open',NULL,NULL,NULL,NULL,NULL,NULL,NULL,'Warsztat ABC',NULL,NULL,NULL,NULL,1,'2026-12-22 08:38:04','2026-12-22 08:38:04');
CREATE TABLE user_permissions (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    module TEXT NOT NULL,
    can_view INTEGER NOT NULL DEFAULT 0,
    can_add INTEGER NOT NULL DEFAULT 0,
    can_edit INTEGER NOT NULL DEFAULT 0,
    can_delete INTEGER NOT NULL DEFAULT 0,
    can_notify INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(user_id, module)
);
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    full_name TEXT,
    email TEXT,
    phone TEXT,
    role TEXT NOT NULL CHECK(role IN ('owner','user')),
    is_primary INTEGER NOT NULL DEFAULT 0,
    employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    active INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    session_version INTEGER NOT NULL DEFAULT 1,
    recovery_hash TEXT,
    recovery_created_at TEXT,
    last_login TEXT,
    totp_secret TEXT,
    totp_enabled INTEGER NOT NULL DEFAULT 0,
    totp_last INTEGER,
    calendar_token TEXT,
    notify_channel TEXT NOT NULL DEFAULT 'none',
    created_at TEXT
);
INSERT INTO "users" VALUES(1,'szef','$2b$12$6z0el3a/XEHKRnI/ontQB.lS9rZrvrGo4ZrORynDWdvyrMRDkePW6','Anna Wzór','','','owner',1,NULL,1,0,0,NULL,1,'$2b$12$4TLs9cKk34O46pbsfKuLOOeBupzNwnQMH/dGz54lg8SPqEn7.03Tu','2026-12-22 08:38:03','2026-12-22 10:47:36',NULL,0,NULL,NULL,'none','2026-12-22 08:38:03');
CREATE TABLE vehicles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    registration TEXT NOT NULL UNIQUE,
    brand_model TEXT,
    vin TEXT,
    production_year INTEGER,
    responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
    notes TEXT,
    photo_path TEXT,
    created_at TEXT,
    updated_at TEXT
);
INSERT INTO "vehicles" VALUES(1,'Bus dostawczy','WA 00001',NULL,NULL,NULL,1,NULL,NULL,'2026-12-22 08:38:03','2026-12-22 08:38:03');
CREATE INDEX idx_terms_due ON terms(status, due_date);
CREATE INDEX idx_terms_obj ON terms(module, object_id);
CREATE INDEX idx_audit_ts ON audit_log(ts);
CREATE INDEX idx_notif_ts ON notification_log(ts);
CREATE INDEX idx_sessions_user ON sessions(user_id);
CREATE INDEX idx_leaves_emp ON leaves(employee_id);
CREATE INDEX idx_leave_days_day ON leave_days(day);
CREATE INDEX idx_leave_days_leave ON leave_days(leave_id);
CREATE INDEX idx_items_emp ON employee_items(employee_id);
CREATE INDEX idx_licenses_emp ON employee_licenses(employee_id);
CREATE INDEX idx_history_obj ON service_history(module, object_id, done_on);
CREATE INDEX idx_audit_obj ON audit_log(module, object_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('categories',28);
INSERT INTO "sqlite_sequence" VALUES('users',1);
INSERT INTO "sqlite_sequence" VALUES('audit_log',17);
INSERT INTO "sqlite_sequence" VALUES('employees',3);
INSERT INTO "sqlite_sequence" VALUES('vehicles',1);
INSERT INTO "sqlite_sequence" VALUES('machines',1);
INSERT INTO "sqlite_sequence" VALUES('terms',4);
INSERT INTO "sqlite_sequence" VALUES('service_history',3);
COMMIT;
PRAGMA user_version = 110;
