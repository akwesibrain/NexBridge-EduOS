from contextlib import closing
from datetime import date
from secrets import token_urlsafe
from threading import Lock
from school_admin import CLASSES, InputError, SchoolStore, money_in_pesewas, parse_day, require_learner, required_text
from school_operations import OPERATIONS_SCHEMA
from school_settings import SCHEMA as SETTINGS_SCHEMA
from school_more import SCHEMA as MORE_SCHEMA


SUBJECTS = ("English Language", "Mathematics", "Science", "Social Studies", "Computing")
TERMS = ("Term 1", "Term 2", "Term 3")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
STAFF_ROLES = ("Teacher", "School administrator", "Accounts")


def pick(value, choices, label):
    if value not in choices:
        raise InputError(f"Choose a valid {label}.")
    return value


def integer(value, label, minimum=1, maximum=2**31 - 1):
    try:
        result = int(value)
        if isinstance(value, bool) or str(value).strip() != str(result) or not minimum <= result <= maximum:
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise InputError(f"Enter a valid {label}.") from None
    return result


def clock(value):
    if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
        raise InputError("Enter a time in hours and minutes.")
    integer(str(int(value[:2])) if value[:2].isdigit() else "", "hour", 0, 23)
    integer(str(int(value[3:])) if value[3:].isdigit() else "", "minute", 0, 59)
    return value


# Fixed server-side labels and record references only; no form values in audit messages.
AUDIT_RULES = (
    ("students", "Learners", "Learner", "id", "name class_name guardian term_fee"),
    ("applications", "Admissions", "Application", "id", "status student_id"),
    ("attendance", "Attendance", "Register entry", "student_id", "status"),
    ("payments", "Finance", "Payment", "id", ""),
    ("bills", "Finance", "Class bill", "id", ""),
    ("scores", "Academics", "Assessment score", "student_id", "class_score exam_score"),
    ("reports", "Academics", "Term report", "student_id", "teacher_note head_note published"),
    ("lessons", "Academics", "Lesson plan", "id", "topic body status"),
    ("timetable", "Academics", "Timetable entry", "id", "class_name weekday begins ends subject"),
    ("staff", "Staff", "Staff record", "id", "name email role class_name subject"),
    ("notices", "Communication", "Announcement", "id", "title body class_name"),
    ("workspace_settings", "Settings", "Workspace settings", "id", "display_name overview_term"),
    ("school_events", "Academics", "School event", "id", "active"),
    ("academic_term_dates", "Settings", "Term dates", "id", "opens closes"),
    ("staff_attendance", "Attendance", "Staff register entry", "id", "status"),
    ("payroll_records", "Finance", "Payroll record", "id", ""),
)
AUDIT_CATEGORIES = tuple(dict.fromkeys(row[1] for row in AUDIT_RULES))


def install_audit_triggers(db):
    for table, category, label, identifier, fields in AUDIT_RULES:
        events = [("INSERT", "created", "NEW"), ("DELETE", "removed", "OLD")]
        if fields:
            events.append(("UPDATE", "updated", "NEW"))
        for operation, verb, record in events:
            if table == "workspace_settings" and operation != "UPDATE":
                continue
            condition = " WHEN " + " OR ".join(
                f"OLD.{field} IS NOT NEW.{field}" for field in fields.split()
            ) if operation == "UPDATE" else ""
            reference = f"'Learner #' || {record}.{identifier}" if identifier == "student_id" else (
                "'School Admin'" if table == "workspace_settings" else f"'#' || {record}.{identifier}"
            )
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS audit_{table}_{operation.lower()}
                AFTER {operation} ON {table}{condition} BEGIN
                INSERT INTO audit_log(category,event,record_ref)
                VALUES ('{category}','{label} {verb}',{reference});
                END""")


class SchoolPlatform(SchoolStore):
    def __init__(self, path):
        super().__init__(path)
        self.modules_initialised = False
        self.modules_lock = Lock()

    def initialise(self):
        super().initialise()
        with self.modules_lock:
            if self.modules_initialised:
                return
            with closing(self.connection()) as db:
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS applications (
                        id INTEGER PRIMARY KEY, name TEXT NOT NULL, guardian TEXT NOT NULL,
                        class_name TEXT NOT NULL, email TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'Enquiry',
                        student_id INTEGER REFERENCES students(id)
                    );
                    CREATE TABLE IF NOT EXISTS scores (
                        student_id INTEGER NOT NULL REFERENCES students(id),
                        term TEXT NOT NULL, subject TEXT NOT NULL, class_score INTEGER NOT NULL,
                        exam_score INTEGER NOT NULL,
                        PRIMARY KEY (student_id, term, subject)
                    );
                    CREATE TABLE IF NOT EXISTS reports (
                        student_id INTEGER NOT NULL REFERENCES students(id), term TEXT NOT NULL,
                        teacher_note TEXT NOT NULL, head_note TEXT NOT NULL,
                        published INTEGER NOT NULL,
                        PRIMARY KEY(student_id, term)
                    );
                    CREATE TABLE IF NOT EXISTS lessons (
                        id INTEGER PRIMARY KEY, class_name TEXT NOT NULL, subject TEXT NOT NULL,
                        week INTEGER NOT NULL, topic TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL,
                        draft_key TEXT UNIQUE
                    );
                    CREATE TABLE IF NOT EXISTS notices (
                        id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL,
                        class_name TEXT NOT NULL, published_on TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS staff (
                        id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
                        role TEXT NOT NULL, class_name TEXT NOT NULL, subject TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS timetable (
                        id INTEGER PRIMARY KEY, class_name TEXT NOT NULL, weekday TEXT NOT NULL,
                        begins TEXT NOT NULL, ends TEXT NOT NULL, subject TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS bills (
                        id INTEGER PRIMARY KEY, class_name TEXT NOT NULL, label TEXT NOT NULL, amount INTEGER NOT NULL,
                        learners INTEGER NOT NULL, billed_on TEXT NOT NULL, UNIQUE(class_name, label)
                    );
                    CREATE TABLE IF NOT EXISTS school_site (
                        id INTEGER PRIMARY KEY CHECK(id = 1), headline TEXT NOT NULL, intro TEXT NOT NULL,
                        announcement TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL, published INTEGER NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS checkouts (
                        reference TEXT PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id),
                        amount INTEGER NOT NULL, email TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending'
                    );
                    CREATE TABLE IF NOT EXISTS deliveries (
                        id INTEGER PRIMARY KEY, reference TEXT NOT NULL UNIQUE, channel TEXT NOT NULL,
                        recipient TEXT NOT NULL, subject TEXT NOT NULL, state TEXT NOT NULL, submitted_on TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS workspace_settings (
                        id INTEGER PRIMARY KEY CHECK(id=1), display_name TEXT NOT NULL, overview_term TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS audit_log (
                        id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now')),
                        category TEXT NOT NULL, event TEXT NOT NULL, record_ref TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS audit_log_category ON audit_log(category,id);
                    CREATE TABLE IF NOT EXISTS platform_meta (name TEXT PRIMARY KEY);
                """)
                db.executescript(OPERATIONS_SCHEMA)
                db.executescript(SETTINGS_SCHEMA)
                db.executescript(MORE_SCHEMA)
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if db.execute("INSERT OR IGNORE INTO platform_meta VALUES ('seed-v1')").rowcount:
                        self.seed_modules(db)
                    db.execute("INSERT OR IGNORE INTO workspace_settings VALUES (1, ?, ?)",
                               ("Sunbird Ridge Academy", "Term 2"))
                    install_audit_triggers(db)
            self.modules_initialised = True

    def seed_modules(self, db):
        db.executemany("INSERT INTO applications (name,guardian,class_name,email,status) VALUES (?,?,?,?,?)", [
            ("Keziah Annan", "Ama Annan", "Basic 4 Blue", "keziah.guardian@example.test", "Enquiry"),
            ("Nii Tetteh Okai", "Diana Okai", "Basic 5 Blue", "nii.guardian@example.test", "Review"),
        ])
        db.executemany("INSERT INTO scores VALUES (?,?,?,?,?)", [
            (32, "Term 2", subject, mark, exam)
            for subject, mark, exam in zip(SUBJECTS, (37, 46, 43, 38, 39), (42, 48, 45, 40, 42))
        ] + [
            (33, "Term 2", subject, mark, exam)
            for subject, mark, exam in zip(SUBJECTS, (36, 40, 39, 37, 40), (39, 41, 43, 39, 42))
        ])
        db.executemany("INSERT INTO reports VALUES (?,?,?,?,1)", [
            (32, "Term 2", "Strong work in Mathematics.", "Keep building reading confidence."),
            (33, "Term 2", "Darrell participates well in class.", "Continue practising written explanations."),
        ])
        db.executemany("INSERT INTO staff (name,email,role,class_name,subject) VALUES (?,?,?,?,?)", [
            ("Mabel Nortey", "teacher@nexbridge.example", "Teacher", "Basic 5 Blue", "Mathematics"),
            ("Bright Tandoh", "bright@example.test", "Teacher", "Basic 4 Blue", "Science"),
            ("Patrick Glover", "patrick@example.test", "Accounts", "Basic 5 Gold", "Finance"),
        ])
        db.executemany("INSERT INTO timetable (class_name,weekday,begins,ends,subject) VALUES (?,?,?,?,?)", [
            ("Basic 5 Blue", "Monday", "08:30", "09:10", "Mathematics"),
            ("Basic 5 Blue", "Tuesday", "09:20", "10:00", "English Language"),
            ("Basic 5 Blue", "Thursday", "10:15", "10:55", "Science"),
            ("Basic 4 Blue", "Wednesday", "08:45", "09:25", "Science"),
        ])
        db.execute("INSERT INTO lessons (class_name,subject,week,topic,body,status) VALUES (?,?,?,?,?,?)", (
            "Basic 5 Blue", "Mathematics", 4, "Perimeter of rectangles",
            "Learners estimate and measure side lengths, then calculate the perimeter of a classroom object.", "Submitted",
        ))
        db.execute("INSERT INTO notices (title,body,class_name,published_on) VALUES (?,?,?,?)", (
            "Family meeting", "The parent association meets in the school library on Wednesday at 4:20 pm.", "", date.today().isoformat(),
        ))
        db.execute("INSERT INTO school_site (id,headline,intro,announcement,email,phone,published) VALUES (1,?,?,?,?,?,1)", (
            "Sunbird Ridge Academy", "A school community that helps each learner build confidence through classroom practice, creative work and family involvement.",
            "Contact our school office to ask about admissions or arrange a visit.", "nexbridgetecknologies@gmail.com", "0540309637",
        ))

    def rows(self, query, params=()):
        self.initialise()
        with closing(self.connection()) as db:
            return [dict(row) for row in db.execute(query, params)]

    def workspace_settings(self):
        return self.rows("SELECT display_name,overview_term FROM workspace_settings WHERE id=1")[0]

    def save_workspace_settings(self, payload):
        values = (
            required_text(payload.get("display_name"), "a school display name", 75),
            pick(payload.get("overview_term"), TERMS, "overview term"),
        )
        self.initialise()
        with closing(self.connection()) as db, db:
            db.execute("UPDATE workspace_settings SET display_name=?,overview_term=? WHERE id=1", values)

    def audit_page(self, category, page, page_size=25):
        self.initialise()
        where = " WHERE category=?" if category else ""
        filters = (category,) if category else ()
        with closing(self.connection()) as db, db:
            db.execute("BEGIN")
            total = db.execute("SELECT COUNT(*) FROM audit_log" + where, filters).fetchone()[0]
            last = max(1, (total + page_size - 1) // page_size)
            page = min(page, last)
            entries = [dict(row) for row in db.execute(
                "SELECT id,created_at,category,event,record_ref FROM audit_log" + where +
                " ORDER BY id DESC LIMIT ? OFFSET ?", (*filters, page_size, (page - 1) * page_size)
            )]
        return entries, page, last, total

    def unpublished_results(self):
        return self.rows("""SELECT s.id,s.name,s.class_name,g.term,COUNT(*) AS subjects
            FROM scores g JOIN students s ON s.id=g.student_id
            LEFT JOIN reports r ON r.student_id=g.student_id AND r.term=g.term
            WHERE COALESCE(r.published,0)=0 GROUP BY s.id,g.term
            ORDER BY s.class_name,s.name,g.term LIMIT 100""")

    def office_queue(self):
        return self.rows("""SELECT
            (SELECT COUNT(*) FROM applications WHERE status IN ('Enquiry','Review')) AS admissions,
            (SELECT COUNT(*) FROM (
                SELECT g.student_id,g.term FROM scores g
                LEFT JOIN reports r ON r.student_id=g.student_id AND r.term=g.term
                WHERE COALESCE(r.published,0)=0 GROUP BY g.student_id,g.term
            )) AS results,
            (SELECT COUNT(*) FROM checkouts WHERE state='pending') AS checkouts""")[0]

    def learners(self, class_name=None):
        if class_name:
            return self.rows("SELECT id,name,class_name FROM students WHERE class_name=? ORDER BY name", (class_name,))
        return self.rows("SELECT id,name,class_name FROM students ORDER BY name")

    def report_rows(self, student, term):
        return self.rows("SELECT subject,class_score,exam_score,class_score+exam_score AS total FROM scores WHERE student_id=? AND term=? ORDER BY subject", (student, term))

    def staff_member(self, email, role=None):
        rows = self.rows("SELECT * FROM staff WHERE email=? AND (? IS NULL OR role=?)", (email, role, role))
        return rows[0] if rows else None

    def save_score(self, payload, class_name=None):
        student = integer(payload.get("student_id"), "learner")
        term = pick(payload.get("term"), TERMS, "term")
        subject = pick(payload.get("subject"), SUBJECTS, "subject")
        class_score = integer(payload.get("class_score"), "class score", 0, 50)
        exam_score = integer(payload.get("exam_score"), "exam score", 0, 50)
        self.initialise()
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_learner(db, student, class_name)
            changes = db.execute("""
                INSERT INTO scores VALUES (?,?,?,?,?)
                ON CONFLICT(student_id,term,subject) DO UPDATE SET
                    class_score=excluded.class_score, exam_score=excluded.exam_score
                WHERE scores.class_score != excluded.class_score OR scores.exam_score != excluded.exam_score
            """, (student, term, subject, class_score, exam_score))
            if changes.rowcount:
                db.execute("UPDATE reports SET published=0 WHERE student_id=? AND term=?", (student, term))

    def save_report(self, payload):
        student = integer(payload.get("student_id"), "learner")
        term = pick(payload.get("term"), TERMS, "term")
        teacher_note = required_text(payload.get("teacher_note"), "a teacher comment", 450)
        head_note = required_text(payload.get("head_note"), "a head teacher comment", 450)
        published = int(payload.get("publish") == "yes")
        self.initialise()
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_learner(db, student)
            if not db.execute("SELECT 1 FROM scores WHERE student_id=? AND term=?", (student, term)).fetchone():
                raise InputError("Add a score before preparing this report.")
            db.execute("""
                INSERT INTO reports VALUES (?,?,?,?,?)
                ON CONFLICT(student_id,term) DO UPDATE SET
                    teacher_note=excluded.teacher_note, head_note=excluded.head_note, published=excluded.published
            """, (student, term, teacher_note, head_note, published))

    def save_lesson(self, payload, class_name=None):
        self.initialise()
        group = pick(payload.get("class_name"), CLASSES, "class")
        if class_name and class_name != group:
            raise InputError("Choose your assigned class.")
        values = (
            group, pick(payload.get("subject"), SUBJECTS, "subject"),
            integer(payload.get("week"), "week number", 1, 16),
            required_text(payload.get("topic"), "a lesson topic", 100),
            required_text(payload.get("body"), "a lesson plan", 3200),
            "Submitted" if payload.get("submit") == "yes" else "Draft",
        )
        draft_key = payload.get("draft_key") or None
        if draft_key is not None and (not isinstance(draft_key, str) or len(draft_key) > 64):
            raise InputError("Reopen the lesson form and try again.")
        with closing(self.connection()) as db, db:
            if payload.get("lesson_id"):
                lesson = integer(payload["lesson_id"], "lesson")
                changed = db.execute("""
                    UPDATE lessons SET class_name=?,subject=?,week=?,topic=?,body=?,status=?
                    WHERE id=? AND status IN ('Draft','Needs changes') AND (? IS NULL OR class_name=?)
                """, (*values, lesson, class_name, class_name))
                if not changed.rowcount:
                    raise InputError("Only drafts or returned notes can be edited.")
            else:
                db.execute("""
                    INSERT INTO lessons (class_name,subject,week,topic,body,status,draft_key)
                    VALUES (?,?,?,?,?,?,?) ON CONFLICT(draft_key) DO NOTHING
                """, (*values, draft_key))

    def move_lesson(self, payload):
        self.initialise()
        lesson_id = integer(payload.get("id"), "lesson")
        next_stage = pick(payload.get("status"), ("Submitted", "Approved", "Needs changes"), "lesson status")
        previous = ("Draft", "Needs changes") if next_stage == "Submitted" else ("Submitted", "Submitted")
        with closing(self.connection()) as db, db:
            changed = db.execute("UPDATE lessons SET status=? WHERE id=? AND status IN (?,?)", (next_stage, lesson_id, *previous))
            if not changed.rowcount:
                raise InputError("Reload the lessons and check the current review status.")

    def save_application(self, payload):
        self.initialise()
        values = (
            required_text(payload.get("name"), "the learner name"),
            required_text(payload.get("guardian"), "the guardian name"),
            pick(payload.get("class_name"), CLASSES, "class"),
            required_text(payload.get("email"), "an email address", 160),
        )
        with closing(self.connection()) as db, db:
            db.execute("INSERT INTO applications (name,guardian,class_name,email) VALUES (?,?,?,?)", values)

    def move_application(self, payload):
        self.initialise()
        application_id = integer(payload.get("id"), "application")
        status = pick(payload.get("status"), ("Review", "Enrolled", "Archived"), "application status")
        fee = money_in_pesewas(payload.get("term_fee") or 0) if status == "Enrolled" else 0
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM applications WHERE id=?", (application_id,)).fetchone()
            if not existing or existing["student_id"] or existing["status"] == "Archived":
                raise InputError("That application can no longer be changed.")
            student = None
            if status == "Enrolled":
                student = db.execute("INSERT INTO students (name,class_name,guardian,term_fee) VALUES (?,?,?,?)", (
                    existing["name"], existing["class_name"], existing["guardian"], fee,
                )).lastrowid
            db.execute("UPDATE applications SET status=?,student_id=? WHERE id=?", (status, student, application_id))

    def save_staff(self, payload, *, create_only=False):
        self.initialise()
        values = (
            required_text(payload.get("name"), "a staff name"),
            required_text(payload.get("email"), "a staff email", 160).lower(),
            pick(payload.get("role"), STAFF_ROLES, "role"),
            pick(payload.get("class_name"), CLASSES, "class"),
            required_text(payload.get("subject"), "an assignment", 80),
        )
        with closing(self.connection()) as db, db:
            statement = "INSERT INTO staff (name,email,role,class_name,subject) VALUES (?,?,?,?,?) ON CONFLICT(email)"
            if create_only:
                if not db.execute(statement + " DO NOTHING", values).rowcount:
                    raise InputError("A staff member already uses this email. Edit the assignment under All Staff.")
            else:
                db.execute(statement + """ DO UPDATE SET
                    name=excluded.name, role=excluded.role, class_name=excluded.class_name, subject=excluded.subject
                """, values)

    def save_timetable(self, payload):
        self.initialise()
        group = pick(payload.get("class_name"), CLASSES, "class")
        weekday = pick(payload.get("weekday"), WEEKDAYS, "weekday")
        start, end = clock(payload.get("begins")), clock(payload.get("ends"))
        subject = pick(payload.get("subject"), SUBJECTS, "subject")
        if start >= end:
            raise InputError("End time must be after the start time.")
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM timetable WHERE class_name=? AND weekday=? AND begins<? AND ends>?", (group, weekday, end, start)).fetchone():
                raise InputError("This class already has a lesson at that time.")
            db.execute("INSERT INTO timetable (class_name,weekday,begins,ends,subject) VALUES (?,?,?,?,?)", (group, weekday, start, end, subject))

    def bill_class(self, payload):
        self.initialise()
        group = pick(payload.get("class_name"), CLASSES, "class")
        label = required_text(payload.get("label"), "a bill description", 100)
        amount = money_in_pesewas(payload.get("amount"))
        if amount <= 0:
            raise InputError("The bill must be a positive amount.")
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute("SELECT COUNT(*) FROM students WHERE class_name=?", (group,)).fetchone()[0]
            if count == 0:
                raise InputError("Add learners to the class before billing it.")
            if not db.execute("INSERT OR IGNORE INTO bills (class_name,label,amount,learners,billed_on) VALUES (?,?,?,?,?)",
                 (group, label, amount, count, date.today().isoformat())).rowcount:
                raise InputError("A bill with that description already exists for this class.")
            db.execute("UPDATE students SET term_fee=term_fee+? WHERE class_name=?", (amount, group))

    def add_notice(self, payload):
        self.initialise()
        title = required_text(payload.get("title"), "an announcement title", 110)
        body = required_text(payload.get("body"), "an announcement", 2000)
        audience = pick(payload.get("class_name", ""), ("", *CLASSES), "audience")
        with closing(self.connection()) as db, db:
            db.execute("INSERT INTO notices (title,body,class_name,published_on) VALUES (?,?,?,?)", (title, body, audience, date.today().isoformat()))

    def save_site(self, payload):
        self.initialise()
        values = (
            required_text(payload.get("headline"), "a school site headline", 110),
            required_text(payload.get("intro"), "an introduction", 600),
            required_text(payload.get("announcement"), "an announcement", 350),
            required_text(payload.get("email"), "a contact email", 160),
            required_text(payload.get("phone"), "a contact number", 32),
            int(payload.get("publish") == "yes"),
        )
        with closing(self.connection()) as db, db:
            db.execute("REPLACE INTO school_site VALUES (1,?,?,?,?,?,?)", values)

    def reserve_checkout(self, student, email, raw_amount):
        self.initialise()
        amount = money_in_pesewas(raw_amount)
        if amount <= 0:
            raise InputError("Enter a positive amount.")
        reference = "NX-" + token_urlsafe(21).replace("_", "-")
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            balance = db.execute("""
                SELECT s.term_fee - COALESCE(SUM(p.amount),0) FROM students s
                LEFT JOIN payments p ON p.student_id=s.id WHERE s.id=? GROUP BY s.id
            """, (student,)).fetchone()
            if not balance or amount > balance[0]:
                raise InputError("The payment exceeds the outstanding balance.")
            db.execute("INSERT INTO checkouts (reference,student_id,amount,email) VALUES (?,?,?,?)", (reference, student, amount, email))
        return reference, amount

    def confirm_checkout(self, reference, amount):
        self.initialise()
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            entry = db.execute("SELECT * FROM checkouts WHERE reference=?", (reference,)).fetchone()
            if not entry or entry["amount"] != amount:
                raise InputError("The verified amount does not match the invoice.")
            if entry["state"] == "paid":
                return
            db.execute("INSERT INTO payments (student_id,amount,method,day,reference) VALUES (?,?,?,?,?)", (
                entry["student_id"], amount, "Paystack", date.today().isoformat(), reference,
            ))
            db.execute("UPDATE checkouts SET state='paid' WHERE reference=?", (reference,))

    def dispatch_status(self, ref, channel, recipient, subject, state):
        self.initialise()
        with closing(self.connection()) as db, db:
            if state == "Pending":
                return bool(db.execute("""
                    INSERT OR IGNORE INTO deliveries (reference,channel,recipient,subject,state,submitted_on)
                    VALUES (?,?,?,?,?,?)
                """, (ref, channel, recipient, subject, state, date.today().isoformat())).rowcount)
            db.execute("UPDATE deliveries SET state=? WHERE reference=?", (state, ref))
            return True
