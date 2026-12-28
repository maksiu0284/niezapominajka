-- Baza testowa z wersji 1.1.2. Wyłącznie dane fikcyjne (hasło SMTP i token SMS też są fikcyjne).
PRAGMA foreign_keys=OFF;
BEGIN TRANSACTION;
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
INSERT INTO settings VALUES('company_name','Firma Przykładowa 1.1.2');
INSERT INTO settings VALUES('remind_days','30');
INSERT INTO settings VALUES('urgent_days','7');
INSERT INTO settings VALUES('leave_carry_first','1');
INSERT INTO settings VALUES('setup_done','1');
INSERT INTO settings VALUES('template_sms','Dzień dobry {osoba}. Przypomnienie z firmy {firma}: {sprawa} – {obiekt}. Termin: {termin} ({ile}). Proszę o zajęcie się sprawą.');
INSERT INTO settings VALUES('template_email_subject','Przypomnienie: {sprawa} – termin {termin}');
INSERT INTO settings VALUES('template_email_body',replace('Dzień dobry {osoba},\n\nprzypominam o terminie: {sprawa}\nDotyczy: {obiekt}\nTermin: {termin} ({ile})\n\nProszę o zajęcie się sprawą.\n\nPozdrawiam\n{nadawca}\n{firma}','\n',char(10)));
INSERT INTO settings VALUES('update_check','0');
INSERT INTO settings VALUES('update_latest','');
INSERT INTO settings VALUES('update_url','');
INSERT INTO settings VALUES('update_checked_at','');
INSERT INTO settings VALUES('notify_enabled','0');
INSERT INTO settings VALUES('notify_hour','7');
INSERT INTO settings VALUES('notify_last_run','');
INSERT INTO settings VALUES('notify_stage_soon','1');
INSERT INTO settings VALUES('notify_stage_urgent','1');
INSERT INTO settings VALUES('notify_stage_overdue','1');
INSERT INTO settings VALUES('notify_repeat_days','7');
INSERT INTO settings VALUES('notify_digest_empty','0');
INSERT INTO settings VALUES('smtp_host','smtp.example.invalid');
INSERT INTO settings VALUES('smtp_port','587');
INSERT INTO settings VALUES('smtp_security','starttls');
INSERT INTO settings VALUES('smtp_user','');
INSERT INTO settings VALUES('smtp_password','FIKCYJNE-HASLO-SMTP-112');
INSERT INTO settings VALUES('smtp_from','');
INSERT INTO settings VALUES('smtp_from_name','');
INSERT INTO settings VALUES('sms_provider','none');
INSERT INTO settings VALUES('smsapi_token','FIKCYJNY-TOKEN-SMS-112');
INSERT INTO settings VALUES('smsapi_from','');
INSERT INTO settings VALUES('smsapi_test','0');
INSERT INTO settings VALUES('android_mode','local');
INSERT INTO settings VALUES('android_url','');
INSERT INTO settings VALUES('android_user','');
INSERT INTO settings VALUES('android_password','');
INSERT INTO settings VALUES('remote_mode','off');
INSERT INTO settings VALUES('public_url','');
INSERT INTO settings VALUES('https_cert','');
INSERT INTO settings VALUES('https_key','');
INSERT INTO settings VALUES('twofa_enabled','0');
INSERT INTO settings VALUES('program_version','1.1.2');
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
INSERT INTO employees VALUES(1,'Jan','Przykładowy',NULL,'111111112','jan@example.invalid',NULL,NULL,NULL,NULL,'none','2026-12-28 10:48:31','2026-12-28 10:48:31',NULL,NULL,NULL,NULL,NULL,'PoufneXYZ');
INSERT INTO employees VALUES(2,'Ewa','Testowa',NULL,'111111113','ewa@example.invalid',NULL,NULL,NULL,NULL,'none','2026-12-28 10:48:31','2026-12-28 10:48:31',NULL,NULL,NULL,NULL,NULL,NULL);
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
INSERT INTO vehicles VALUES(1,'Bus 1.1.2','WA 00112',NULL,NULL,NULL,1,NULL,NULL,'2026-12-28 10:48:31','2026-12-28 10:48:31');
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
INSERT INTO machines VALUES(1,'Wózek 1.1.2','INW-112',NULL,NULL,NULL,2,NULL,NULL,'2026-12-28 10:48:31','2026-12-28 10:48:31');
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
INSERT INTO users VALUES(1,'szef','$2b$12$l8zHGlqDq1iKVztUnzJRTOjCtWr4nla0CFwl6nW2a.CLcAgaUssp2','Szef Testowy','szef@example.invalid','111111111','owner',1,NULL,1,0,0,NULL,1,'$2b$12$rCMkz8UeMpnVID.U4kg1tOGK1ZVvgYXEzpCfmWgENOh17creTI.y6','2026-12-28 10:48:30','2026-12-28 10:48:30',NULL,0,NULL,'_FC8YrNfm3VtyUO1QUpYW_Dyp8Cz0VxI','none','2026-12-28 10:48:30');
INSERT INTO users VALUES(2,'ewa','$2b$12$sLIHvN1Wn8SYKWUs9PJSjeoic7ucZlS43i8UtGBNJr143/FNxStlu','Ewa Testowa','','','user',0,2,1,1,0,NULL,1,NULL,NULL,NULL,NULL,0,NULL,NULL,'none','2026-12-28 10:48:31');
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
INSERT INTO user_permissions VALUES(2,'employees',1,0,0,0,0);
INSERT INTO user_permissions VALUES(2,'vehicles',1,0,0,0,0);
CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    name TEXT NOT NULL,
    interval_value INTEGER,
    interval_unit TEXT,
    sort INTEGER NOT NULL DEFAULT 0,
    UNIQUE(module, name)
);
INSERT INTO categories VALUES(1,'employees','Badania lekarskie okresowe',NULL,NULL,0);
INSERT INTO categories VALUES(2,'employees','Szkolenie BHP okresowe',NULL,NULL,1);
INSERT INTO categories VALUES(3,'employees','Koniec umowy',NULL,NULL,2);
INSERT INTO categories VALUES(4,'employees','Uprawnienia (UDT, SEP, prawo jazdy)',NULL,NULL,3);
INSERT INTO categories VALUES(5,'employees','Badania psychotechniczne',5,'years',4);
INSERT INTO categories VALUES(6,'employees','Ubezpieczenie pracownika',12,'months',5);
INSERT INTO categories VALUES(7,'employees','Inne',NULL,NULL,6);
INSERT INTO categories VALUES(8,'vehicles','Przegląd techniczny',12,'months',7);
INSERT INTO categories VALUES(9,'vehicles','Ubezpieczenie OC',12,'months',8);
INSERT INTO categories VALUES(10,'vehicles','Ubezpieczenie AC',12,'months',9);
INSERT INTO categories VALUES(11,'vehicles','Serwis okresowy',12,'months',10);
INSERT INTO categories VALUES(12,'vehicles','Wymiana opon',6,'months',11);
INSERT INTO categories VALUES(13,'vehicles','Legalizacja tachografu',2,'years',12);
INSERT INTO categories VALUES(14,'vehicles','Rata leasingu',1,'months',13);
INSERT INTO categories VALUES(15,'vehicles','Inne',NULL,NULL,14);
INSERT INTO categories VALUES(16,'machines','Przegląd okresowy',12,'months',15);
INSERT INTO categories VALUES(17,'machines','Serwis',6,'months',16);
INSERT INTO categories VALUES(18,'machines','Badanie UDT',12,'months',17);
INSERT INTO categories VALUES(19,'machines','Pomiary elektryczne',5,'years',18);
INSERT INTO categories VALUES(20,'machines','Kalibracja / legalizacja',12,'months',19);
INSERT INTO categories VALUES(21,'machines','Inne',NULL,NULL,20);
INSERT INTO categories VALUES(22,'company','Płatność',1,'months',21);
INSERT INTO categories VALUES(23,'company','Podatek',1,'months',22);
INSERT INTO categories VALUES(24,'company','ZUS',1,'months',23);
INSERT INTO categories VALUES(25,'company','Licencja / abonament',12,'months',24);
INSERT INTO categories VALUES(26,'company','Umowa najmu / dzierżawy',NULL,NULL,25);
INSERT INTO categories VALUES(27,'company','Ubezpieczenie firmy',12,'months',26);
INSERT INTO categories VALUES(28,'company','Inne',NULL,NULL,27);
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
INSERT INTO terms VALUES(1,'vehicles',1,'Ubezpieczenie OC',NULL,'2027-01-20','open',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'fikcyjne',NULL,1,'2026-12-28 10:48:31','2026-12-28 10:48:31');
INSERT INTO terms VALUES(2,'vehicles',1,'Przegląd techniczny',NULL,'2027-01-20','open',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'fikcyjne',NULL,1,'2026-12-28 10:48:31','2026-12-28 10:48:31');
INSERT INTO terms VALUES(3,'machines',1,'Badanie UDT',NULL,'2027-01-20','open',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'fikcyjne',NULL,1,'2026-12-28 10:48:31','2026-12-28 10:48:31');
INSERT INTO terms VALUES(4,'employees',1,'Badania lekarskie okresowe',NULL,'2027-01-20','open',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'fikcyjne',NULL,1,'2026-12-28 10:48:31','2026-12-28 10:48:31');
INSERT INTO terms VALUES(5,'company',NULL,'Podatek',NULL,'2027-01-20','open',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'fikcyjne',NULL,1,'2026-12-28 10:48:31','2026-12-28 10:48:31');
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
INSERT INTO audit_log VALUES(1,'2026-12-28 10:48:30',1,'szef','setup',NULL,'system',NULL,'Kreator: utworzono głównego właściciela i ustawienia firmy',NULL,NULL,'127.0.0.1',NULL);
INSERT INTO audit_log VALUES(2,'2026-12-28 10:48:31',1,'szef','create','employees','pracownik',1,'Dodano: Jan Przykładowy',NULL,'{"id": 1, "first_name": "Jan", "last_name": "Przykładowy", "position": null, "phone": "111111112", "email": "jan@example.invalid", "contract_type": null, "hired_on": null, "notes": null, "photo_path": null, "notify_channel": "none", "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31", "department": null, "supervisor_id": null, "emergency_name": null, "emergency_relation": null, "emergency_phone": null, "private_notes": "PoufneXYZ"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(3,'2026-12-28 10:48:31',1,'szef','create','employees','pracownik',2,'Dodano: Ewa Testowa',NULL,'{"id": 2, "first_name": "Ewa", "last_name": "Testowa", "position": null, "phone": "111111113", "email": "ewa@example.invalid", "contract_type": null, "hired_on": null, "notes": null, "photo_path": null, "notify_channel": "none", "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31", "department": null, "supervisor_id": null, "emergency_name": null, "emergency_relation": null, "emergency_phone": null, "private_notes": null}','127.0.0.1',2);
INSERT INTO audit_log VALUES(4,'2026-12-28 10:48:31',1,'szef','create','vehicles','pojazd',1,'Dodano: Bus 1.1.2 (WA 00112)',NULL,'{"id": 1, "name": "Bus 1.1.2", "registration": "WA 00112", "brand_model": null, "vin": null, "production_year": null, "responsible_employee_id": 1, "notes": null, "photo_path": null, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(5,'2026-12-28 10:48:31',1,'szef','create','machines','maszyna',1,'Dodano: Wózek 1.1.2 (INW-112)',NULL,'{"id": 1, "name": "Wózek 1.1.2", "inventory_number": "INW-112", "serial_number": null, "manufacturer": null, "location": null, "responsible_employee_id": 2, "notes": null, "photo_path": null, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(6,'2026-12-28 10:48:31',1,'szef','create','vehicles','termin',1,'Dodano termin: Ubezpieczenie OC – Bus 1.1.2 (WA 00112) (20.01.2027)',NULL,'{"id": 1, "module": "vehicles", "object_id": 1, "category": "Ubezpieczenie OC", "title": null, "due_date": "2027-01-20", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": null, "amount": null, "document_number": null, "notes": "fikcyjne", "previous_id": null, "created_by": 1, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(7,'2026-12-28 10:48:31',1,'szef','create','vehicles','termin',2,'Dodano termin: Przegląd techniczny – Bus 1.1.2 (WA 00112) (20.01.2027)',NULL,'{"id": 2, "module": "vehicles", "object_id": 1, "category": "Przegląd techniczny", "title": null, "due_date": "2027-01-20", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": null, "amount": null, "document_number": null, "notes": "fikcyjne", "previous_id": null, "created_by": 1, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(8,'2026-12-28 10:48:31',1,'szef','create','machines','termin',3,'Dodano termin: Badanie UDT – Wózek 1.1.2 (INW-112) (20.01.2027)',NULL,'{"id": 3, "module": "machines", "object_id": 1, "category": "Badanie UDT", "title": null, "due_date": "2027-01-20", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": null, "amount": null, "document_number": null, "notes": "fikcyjne", "previous_id": null, "created_by": 1, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(9,'2026-12-28 10:48:31',1,'szef','create','employees','termin',4,'Dodano termin: Badania lekarskie okresowe – Jan Przykładowy (20.01.2027)',NULL,'{"id": 4, "module": "employees", "object_id": 1, "category": "Badania lekarskie okresowe", "title": null, "due_date": "2027-01-20", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": null, "amount": null, "document_number": null, "notes": "fikcyjne", "previous_id": null, "created_by": 1, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(10,'2026-12-28 10:48:31',1,'szef','create','company','termin',5,'Dodano termin: Podatek – Firma (20.01.2027)',NULL,'{"id": 5, "module": "company", "object_id": null, "category": "Podatek", "title": null, "due_date": "2027-01-20", "status": "open", "done_date": null, "done_note": null, "done_by": null, "interval_value": null, "interval_unit": null, "remind_days": null, "responsible_employee_id": null, "counterparty": null, "amount": null, "document_number": null, "notes": "fikcyjne", "previous_id": null, "created_by": 1, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',NULL);
INSERT INTO audit_log VALUES(11,'2026-12-28 10:48:31',1,'szef','create','vehicles','wpis historii',1,'Dodano wpis w historii serwisowej: Naprawa – Bus 1.1.2 (WA 00112) (01.11.2026)',NULL,'{"id": 1, "module": "vehicles", "object_id": 1, "term_id": null, "done_on": "2026-11-01", "kind": "naprawa", "meter": null, "description": "Wymiana klocków (fikcyjne)", "contractor": null, "cost": 300.0, "invoice": null, "result": null, "created_by": 1, "created_at": "2026-12-28 10:48:31", "updated_at": "2026-12-28 10:48:31"}','127.0.0.1',1);
INSERT INTO audit_log VALUES(12,'2026-12-28 10:48:31',1,'szef','create','employees','urlop',1,'Dodano: Urlop wypoczynkowy – Jan Przykładowy, 21.12.2026–22.12.2026',NULL,'{"employee_id": 1, "rodzaj": "Urlop wypoczynkowy", "dni": "21.12.2026–22.12.2026", "liczba dni": 2, "notatka": null, "term_id": null}','127.0.0.1',1);
INSERT INTO audit_log VALUES(13,'2026-12-28 10:48:31',1,'szef','create',NULL,'konto',2,'Dodano konto ewa (użytkownik)',NULL,'{"id": 2, "username": "ewa", "full_name": "Ewa Testowa", "email": "", "phone": "", "role": "user", "is_primary": 0, "employee_id": 2, "active": 1, "must_change_password": 1, "recovery_created_at": null, "last_login": null, "totp_secret": "", "totp_enabled": 0, "calendar_token": "", "notify_channel": "none", "created_at": "2026-12-28 10:48:31", "uprawnienia": "Pracownicy: podgląd; Pojazdy: podgląd"}','127.0.0.1',NULL);
INSERT INTO audit_log VALUES(14,'2026-12-28 10:48:31',1,'szef','calendar',NULL,'konto',1,'Utworzono nowy adres subskrypcji kalendarza',NULL,NULL,'127.0.0.1',NULL);
CREATE TABLE notification_sent (
    term_id INTEGER NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
    recipient TEXT NOT NULL,
    channel TEXT NOT NULL,
    stage TEXT NOT NULL,
    ts TEXT NOT NULL,
    PRIMARY KEY(term_id, recipient, channel, stage)
);
CREATE TABLE digest_sent (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel TEXT NOT NULL,
    day TEXT NOT NULL,
    address TEXT NOT NULL,
    PRIMARY KEY(user_id, channel, day, address)
);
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
CREATE TABLE leave_limits (
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    year INTEGER NOT NULL,
    days INTEGER NOT NULL DEFAULT 0,
    on_demand INTEGER NOT NULL DEFAULT 4,
    carry_over INTEGER,
    PRIMARY KEY(employee_id, year)
);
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
INSERT INTO leaves VALUES(1,1,'wypoczynkowy',NULL,NULL,1,'2026-12-28 10:48:31','2026-12-28 10:48:31');
CREATE TABLE leave_days (
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    day DATE NOT NULL,
    leave_id INTEGER NOT NULL REFERENCES leaves(id) ON DELETE CASCADE,
    PRIMARY KEY(employee_id, day)
);
INSERT INTO leave_days VALUES(1,'2026-12-21',1);
INSERT INTO leave_days VALUES(1,'2026-12-22',1);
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
INSERT INTO service_history VALUES(1,'vehicles',1,NULL,'2026-11-01','naprawa',NULL,'Wymiana klocków (fikcyjne)',NULL,300.0,NULL,NULL,1,'2026-12-28 10:48:31','2026-12-28 10:48:31');
CREATE TABLE history_kinds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    module TEXT NOT NULL,
    key TEXT NOT NULL,
    name TEXT NOT NULL,
    sort INTEGER NOT NULL DEFAULT 0,
    UNIQUE(module, key)
);
INSERT INTO history_kinds VALUES(1,'vehicles','przeglad','Przegląd',0);
INSERT INTO history_kinds VALUES(2,'vehicles','serwis','Serwis',1);
INSERT INTO history_kinds VALUES(3,'vehicles','naprawa','Naprawa',2);
INSERT INTO history_kinds VALUES(4,'vehicles','opony','Opony',3);
INSERT INTO history_kinds VALUES(5,'vehicles','udt','UDT',4);
INSERT INTO history_kinds VALUES(6,'vehicles','inne','Inne',5);
INSERT INTO history_kinds VALUES(7,'machines','przeglad','Przegląd',0);
INSERT INTO history_kinds VALUES(8,'machines','serwis','Serwis',1);
INSERT INTO history_kinds VALUES(9,'machines','naprawa','Naprawa',2);
INSERT INTO history_kinds VALUES(10,'machines','udt','UDT',4);
INSERT INTO history_kinds VALUES(11,'machines','inne','Inne',5);
CREATE TABLE login_throttle (
    ip TEXT PRIMARY KEY,
    fails INTEGER NOT NULL DEFAULT 0,
    last_fail REAL,
    next_allowed REAL
);
DELETE FROM sqlite_sequence;
INSERT INTO sqlite_sequence VALUES('history_kinds',11);
INSERT INTO sqlite_sequence VALUES('categories',28);
INSERT INTO sqlite_sequence VALUES('users',2);
INSERT INTO sqlite_sequence VALUES('audit_log',14);
INSERT INTO sqlite_sequence VALUES('employees',2);
INSERT INTO sqlite_sequence VALUES('vehicles',1);
INSERT INTO sqlite_sequence VALUES('machines',1);
INSERT INTO sqlite_sequence VALUES('terms',5);
INSERT INTO sqlite_sequence VALUES('service_history',1);
INSERT INTO sqlite_sequence VALUES('leaves',1);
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
COMMIT;
PRAGMA user_version=112;
