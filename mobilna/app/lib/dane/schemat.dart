// Schemat bazy telefonu. Nazwy tabel i kolumn jak w wersji na komputer (app/db.py 1.2.0),
// bez kont, uprawnień, sesji i wysyłki. Załączniki są w bazie (BLOB), więc są zaszyfrowane razem z nią.

const int wersjaSchematu = 1;

const String schemat = '''
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS employees (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  first_name TEXT NOT NULL, last_name TEXT NOT NULL,
  position TEXT, department TEXT, phone TEXT, email TEXT, contract_type TEXT, hired_on DATE,
  emergency_name TEXT, emergency_relation TEXT, emergency_phone TEXT,
  notes TEXT, private_notes TEXT, created_at TEXT, updated_at TEXT
);

CREATE TABLE IF NOT EXISTS vehicles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL DEFAULT '', registration TEXT NOT NULL UNIQUE, brand_model TEXT, vin TEXT,
  production_year INTEGER,
  responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
  notes TEXT, created_at TEXT, updated_at TEXT
);

CREATE TABLE IF NOT EXISTS machines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, inventory_number TEXT UNIQUE, serial_number TEXT, manufacturer TEXT, location TEXT,
  responsible_employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
  notes TEXT, created_at TEXT, updated_at TEXT
);

CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  module TEXT NOT NULL, name TEXT NOT NULL, interval_value INTEGER, interval_unit TEXT,
  sort INTEGER NOT NULL DEFAULT 0, UNIQUE(module, name)
);

CREATE TABLE IF NOT EXISTS terms (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  module TEXT NOT NULL, object_id INTEGER,
  category TEXT NOT NULL, category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
  title TEXT, due_date DATE NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','done')),
  done_date DATE, done_note TEXT,
  interval_value INTEGER, interval_unit TEXT, remind_days INTEGER,
  counterparty TEXT, amount REAL, document_number TEXT, notes TEXT,
  previous_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
  created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_terms_due ON terms(status, due_date);
CREATE INDEX IF NOT EXISTS idx_terms_obj ON terms(module, object_id);

CREATE TABLE IF NOT EXISTS service_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  module TEXT NOT NULL, object_id INTEGER NOT NULL,
  term_id INTEGER UNIQUE REFERENCES terms(id) ON DELETE SET NULL,
  done_on DATE NOT NULL, kind TEXT NOT NULL, meter INTEGER, description TEXT, contractor TEXT,
  cost REAL, invoice TEXT, result TEXT, created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_history_obj ON service_history(module, object_id, done_on);
CREATE TABLE IF NOT EXISTS history_kinds (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  module TEXT NOT NULL, key TEXT NOT NULL, name TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0,
  UNIQUE(module, key)
);

CREATE TABLE IF NOT EXISTS defect_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  module TEXT NOT NULL, object_id INTEGER NOT NULL,
  description TEXT NOT NULL, meter INTEGER,
  status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','accepted','done','rejected')),
  answer TEXT, history_id INTEGER REFERENCES service_history(id) ON DELETE SET NULL,
  created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_defects_obj ON defect_reports(module, object_id);

CREATE TABLE IF NOT EXISTS attachments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  module TEXT NOT NULL, object_id INTEGER,
  term_id INTEGER REFERENCES terms(id) ON DELETE CASCADE,
  history_id INTEGER REFERENCES service_history(id) ON DELETE CASCADE,
  defect_id INTEGER REFERENCES defect_reports(id) ON DELETE CASCADE,
  category TEXT, original_name TEXT NOT NULL, mime TEXT, size INTEGER, data BLOB NOT NULL,
  uploaded_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_att_obj ON attachments(module, object_id);

CREATE TABLE IF NOT EXISTS leave_limits (
  employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  year INTEGER NOT NULL, days INTEGER NOT NULL DEFAULT 0, on_demand INTEGER NOT NULL DEFAULT 4,
  carry_over INTEGER, PRIMARY KEY(employee_id, year)
);
CREATE TABLE IF NOT EXISTS leaves (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, note TEXT, term_id INTEGER REFERENCES terms(id) ON DELETE SET NULL,
  created_at TEXT, updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_leaves_emp ON leaves(employee_id);
CREATE TABLE IF NOT EXISTS leave_days (
  employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
  day DATE NOT NULL, leave_id INTEGER NOT NULL REFERENCES leaves(id) ON DELETE CASCADE,
  PRIMARY KEY(employee_id, day)
);
CREATE INDEX IF NOT EXISTS idx_leave_days_leave ON leave_days(leave_id);
''';
