from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from sqlite3 import connect, Row
from threading import Lock
from uuid import UUID


CLASSES = ("Basic 4 Blue", "Basic 5 Blue", "Basic 5 Gold", "Basic 6 Gold")
ATTENDANCE = ("present", "late", "absent")
PAYMENT_METHODS = ("Mobile money", "Bank transfer", "Card", "Cash")
FIRST_RECORD_DAY = date(2000, 1, 1)
ROSTER = (
    ("Eyram Sika Nartey", "Basic 5 Blue", "Abla Nartey", 1050),
    ("Darrell Ofori", "Basic 5 Blue", "Ama Ofori", 980),
    ("Dzifa Kusi", "Basic 5 Blue", "Selina Kusi", 930),
    ("Joel Lamptey", "Basic 5 Blue", "Daniel Lamptey", 900),
    ("Afi Adjei", "Basic 5 Blue", "Grace Adjei", 1040),
    ("Elikem Doku", "Basic 5 Blue", "Michael Doku", 290),
    ("Araba Ansah", "Basic 5 Blue", "Naana Ansah", 0),
    ("Nana K. Owusu", "Basic 4 Blue", "Ellen Owusu", 0),
    ("Serwah Daaku", "Basic 4 Blue", "Linda Daaku", 0),
    ("Mawuli Agbenyo", "Basic 4 Blue", "Faith Agbenyo", 0),
    ("Maame Sefa Boakye", "Basic 4 Blue", "Felicia Boakye", 0),
    ("Joseph Aryeh", "Basic 4 Blue", "Mary Aryeh", 0),
    ("Fafa Akpalu", "Basic 4 Blue", "Ruth Akpalu", 0),
    ("Kwabena Opoku", "Basic 4 Blue", "Esther Opoku", 0),
    ("Naa Shika Mensah", "Basic 5 Gold", "Irene Mensah", 0),
    ("Kobby Baah", "Basic 5 Gold", "Patience Baah", 0),
    ("Efua Osei", "Basic 5 Gold", "Agnes Osei", 0),
    ("Nii Armah Tackie", "Basic 5 Gold", "Hannah Tackie", 0),
    ("Caroline Kyeremeh", "Basic 5 Gold", "Joana Kyeremeh", 0),
    ("Kwame Yeboah", "Basic 5 Gold", "Rita Yeboah", 0),
    ("Nana Adom Awuah", "Basic 5 Gold", "Beatrice Awuah", 0),
    ("Sena Ashong", "Basic 6 Gold", "Margaret Ashong", 0),
    ("Kafui Tettey", "Basic 6 Gold", "David Tettey", 0),
    ("Yaw Appau", "Basic 6 Gold", "Miriam Appau", 0),
    ("Adjoa Sasu", "Basic 6 Gold", "Lydia Sasu", 0),
    ("Michael Addo", "Basic 6 Gold", "Gloria Addo", 0),
    ("Afia Oforikrom", "Basic 6 Gold", "Patricia Oforikrom", 0),
    ("Samuel Otoo", "Basic 6 Gold", "Mercy Otoo", 0),
)


class InputError(ValueError):
    pass


def school_days(through, count):
    days = []
    day = through
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    return list(reversed(days))


def parse_day(raw, *, required=False):
    if raw is None:
        if required:
            raise InputError("Choose a date before saving.")
        return school_days(date.today(), 1)[0]
    try:
        day = date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise InputError("Choose a valid date.") from None
    if day.isoformat() != raw or not FIRST_RECORD_DAY <= day <= date.today():
        raise InputError("Choose a date between 1 January 2000 and today.")
    return day


def required_text(value, label, limit=90):
    cleaned = value.strip() if isinstance(value, str) else ""
    if not cleaned or len(cleaned) > limit or "\0" in cleaned:
        raise InputError(f"Enter {label} using up to {limit} characters.")
    return cleaned


def money_in_pesewas(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0 or amount > 100000 or amount.as_tuple().exponent < -2:
            raise InvalidOperation
    except InvalidOperation:
        raise InputError("Enter an amount up to GH₵100,000 with at most two decimal places.") from None
    return int(amount * 100)


def learner_values(payload):
    name = required_text(payload.get("name"), "a learner name")
    guardian = required_text(payload.get("guardian"), "a guardian name")
    class_name = payload.get("class_name")
    if class_name not in CLASSES:
        raise InputError("Select an available class.")
    supplied_fee = payload.get("term_fee")
    term_fee = money_in_pesewas(0 if supplied_fee is None or supplied_fee == "" else supplied_fee)
    return name, class_name, guardian, term_fee


def require_learner(db, student_id, class_name=None):
    record = db.execute("SELECT class_name FROM students WHERE id=?", (student_id,)).fetchone()
    if not record or (class_name is not None and record["class_name"] != class_name):
        raise InputError("That learner is not available in this class." if class_name is not None else "That learner could not be found.")


class SchoolStore:
    def __init__(self, file):
        self.file = file
        self.initialised = False
        self.lock = Lock()

    def connection(self):
        database = connect(self.file, timeout=5)
        database.row_factory = Row
        database.execute("PRAGMA foreign_keys = ON")
        return database

    def initialise(self):
        with self.lock:
            if self.initialised:
                return
            self.file.parent.mkdir(parents=True, exist_ok=True)
            with closing(self.connection()) as db:
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS school_store_meta (
                        name TEXT PRIMARY KEY
                    );
                    CREATE TABLE IF NOT EXISTS students (
                        id INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        class_name TEXT NOT NULL,
                        guardian TEXT NOT NULL,
                        term_fee INTEGER NOT NULL CHECK(term_fee >= 0)
                    );
                    CREATE TABLE IF NOT EXISTS attendance (
                        day TEXT NOT NULL,
                        student_id INTEGER NOT NULL REFERENCES students(id),
                        status TEXT NOT NULL CHECK(status IN ('present', 'late', 'absent')),
                        PRIMARY KEY (day, student_id)
                    );
                    CREATE TABLE IF NOT EXISTS payments (
                        id INTEGER PRIMARY KEY,
                        student_id INTEGER NOT NULL REFERENCES students(id),
                        amount INTEGER NOT NULL CHECK(amount > 0),
                        method TEXT NOT NULL,
                        day TEXT NOT NULL,
                        reference TEXT NOT NULL UNIQUE
                    );
                """)
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    first_start = db.execute("INSERT OR IGNORE INTO school_store_meta VALUES ('initialised')").rowcount
                    has_roster = db.execute("SELECT 1 FROM students LIMIT 1").fetchone()
                    legacy_platform = db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='platform_meta'"
                    ).fetchone()
                    if first_start and not has_roster and not legacy_platform:
                        self.seed(db)
            self.initialised = True

    def seed(self, db):
        db.executemany(
            "INSERT INTO students (id, name, class_name, guardian, term_fee) VALUES (?, ?, ?, ?, ?)",
            ((i, name, class_name, guardian, fee * 100) for i, (name, class_name, guardian, fee) in enumerate(ROSTER, 32)),
        )
        recent = school_days(date.today(), 5)
        for day, absences in zip(recent, (3, 1, 4, 1, 2)):
            db.executemany(
                "INSERT INTO attendance VALUES (?, ?, ?)",
                ((day.isoformat(), 32 + i, "absent" if i >= len(ROSTER) - absences else ("late" if i == 3 else "present"))
                 for i in range(len(ROSTER))),
            )
        entries = [(32, 480, "Mobile money", recent[2])] + [
            (student, amount, method, recent[-1])
            for student, amount, method in (
                (32, 570, "Mobile money"), (33, 355, "Mobile money"), (34, 930, "Bank transfer"),
                (35, 715, "Mobile money"), (36, 1040, "Card"), (37, 290, "Card"),
            )
        ]
        db.executemany(
            "INSERT INTO payments (student_id, amount, method, day, reference) VALUES (?, ?, ?, ?, ?)",
            ((student, amount * 100, method, day.isoformat(), f"seed-{i}")
             for i, (student, amount, method, day) in enumerate(entries, 1)),
        )

    def snapshot(self, raw_day=None):
        day = parse_day(raw_day)
        trend_days = school_days(day, 5)
        if trend_days[-1] != day:
            trend_days = trend_days[1:] + [day]
        dates = [item.isoformat() for item in trend_days if item >= FIRST_RECORD_DAY]
        selected = day.isoformat()
        self.initialise()
        with closing(self.connection()) as db, db:
            db.execute("BEGIN")
            learners = [dict(row) for row in db.execute("""
                SELECT s.*, a.status, COALESCE(p.paid, 0) AS paid
                FROM students AS s
                LEFT JOIN attendance AS a ON a.student_id = s.id AND a.day = ?
                LEFT JOIN (
                    SELECT student_id, SUM(amount) AS paid FROM payments GROUP BY student_id
                ) AS p ON p.student_id = s.id
                ORDER BY s.name COLLATE NOCASE, s.id
            """, (selected,))]
            trend = {day: 0 for day in dates}
            trend.update((row["day"], row["count"]) for row in db.execute("""
                SELECT day, COUNT(*) AS count FROM attendance
                WHERE day BETWEEN ? AND ? AND status IN ('present', 'late')
                GROUP BY day
            """, (dates[0], dates[-1])) if row["day"] in trend)
            payments = [dict(row) for row in db.execute("""
                SELECT p.id, p.day, p.amount, p.method, s.name, s.class_name
                FROM payments p JOIN students s ON s.id = p.student_id
                ORDER BY p.day DESC, p.id DESC LIMIT 50
            """)]
            collected = db.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM payments WHERE day = ?", (selected,)
            ).fetchone()[0]
        return {
            "day": selected,
            "today": date.today().isoformat(),
            "first_record_day": FIRST_RECORD_DAY.isoformat(),
            "classes": CLASSES,
            "payment_methods": PAYMENT_METHODS,
            "students": learners,
            "payments": payments,
            "trend": [{"day": value, "count": count} for value, count in trend.items()],
            "collected": collected,
        }

    def add_student(self, payload):
        values = learner_values(payload)
        self.initialise()
        with closing(self.connection()) as db, db:
            cursor = db.execute(
                "INSERT INTO students (name, class_name, guardian, term_fee) VALUES (?, ?, ?, ?)",
                values,
            )
            return {"id": cursor.lastrowid}

    def mark_attendance(self, payload, class_name=None):
        day = parse_day(payload.get("day"), required=True).isoformat()
        student_id, status = payload.get("student_id"), payload.get("status")
        if type(student_id) is not int or not 0 < student_id < 2**63 or status not in ATTENDANCE:
            raise InputError("Choose a learner and attendance status.")
        self.initialise()
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            require_learner(db, student_id, class_name)
            db.execute("""
                INSERT INTO attendance (day, student_id, status) VALUES (?, ?, ?)
                ON CONFLICT(day, student_id) DO UPDATE SET status = excluded.status
            """, (day, student_id, status))
        return {"status": status}

    def record_payment(self, payload):
        student_id, method = payload.get("student_id"), payload.get("method")
        amount = money_in_pesewas(payload.get("amount"))
        day = parse_day(payload.get("day"), required=True).isoformat()
        if type(student_id) is not int or not 0 < student_id < 2**63 or method not in PAYMENT_METHODS or amount <= 0:
            raise InputError("Choose a learner, payment method and positive amount.")
        try:
            reference = UUID(payload.get("reference")).hex
        except (TypeError, ValueError, AttributeError):
            raise InputError("Open the payment form again and retry.") from None
        self.initialise()
        with closing(self.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id, student_id, amount, method, day FROM payments WHERE reference = ?", (reference,)).fetchone()
            if existing:
                if (existing["student_id"], existing["amount"], existing["method"], existing["day"]) != (student_id, amount, method, day):
                    raise InputError("This payment reference is already in use.")
                return {"id": existing["id"]}
            balance = db.execute("""
                SELECT s.term_fee - COALESCE(SUM(p.amount), 0)
                FROM students s LEFT JOIN payments p ON p.student_id = s.id
                WHERE s.id = ? GROUP BY s.id
            """, (student_id,)).fetchone()
            if balance is None:
                raise InputError("That learner could not be found.")
            if amount > balance[0]:
                raise InputError("The payment is larger than this learner’s outstanding balance.")
            cursor = db.execute(
                "INSERT INTO payments (student_id, amount, method, day, reference) VALUES (?, ?, ?, ?, ?)",
                (student_id, amount, method, day, reference),
            )
            return {"id": cursor.lastrowid}
