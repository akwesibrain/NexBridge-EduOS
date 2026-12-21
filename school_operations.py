from contextlib import closing
from csv import DictReader, Error as CSVError
from datetime import date, time, timedelta
from io import StringIO
from sqlite3 import IntegrityError

from school_admin import ATTENDANCE, CLASSES, InputError, learner_values, money_in_pesewas, parse_day, required_text


EVENT_TYPES = ("Academic", "Exams", "Family", "School closure", "Other")
OPERATIONS_SCHEMA = """
    CREATE TABLE IF NOT EXISTS school_events (
        id INTEGER PRIMARY KEY, title TEXT NOT NULL, event_day TEXT NOT NULL, begins TEXT NOT NULL,
        category TEXT NOT NULL, details TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
        published INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX IF NOT EXISTS school_events_day ON school_events(event_day,active);
    CREATE TABLE IF NOT EXISTS academic_term_dates (
        id INTEGER PRIMARY KEY, term TEXT NOT NULL, school_year INTEGER NOT NULL,
        opens TEXT NOT NULL, closes TEXT NOT NULL, UNIQUE(term,school_year)
    );
    CREATE TABLE IF NOT EXISTS staff_attendance (
        id INTEGER PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(id),
        day TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('present','late','absent')),
        UNIQUE(staff_id,day)
    );
    CREATE TABLE IF NOT EXISTS payroll_records (
        id INTEGER PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(id),
        paid_on TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount > 0), reference TEXT NOT NULL UNIQUE
    );
"""


def event_date(value):
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise InputError("Choose a valid school date.") from None
    if day.isoformat() != value or not 2000 <= day.year <= 2100:
        raise InputError("Choose a date between 2000 and 2100.")
    return day


def month_begin(day, offset=0):
    year, index = divmod(day.year * 12 + day.month - 1 + offset, 12)
    return date(year, index + 1, 1)


def positive_id(value):
    if not isinstance(value, str) or not value.isascii() or not value.isdigit() or not 1 <= len(value) <= 9:
        raise InputError("Select a valid record.")
    result = int(value)
    if not result:
        raise InputError("Select a valid record.")
    return result


def record_event(store, form):
    title = required_text(form.get("title"), "an event title", 90)
    day = event_date(form.get("day")).isoformat()
    category = form.get("category")
    if category not in EVENT_TYPES:
        raise InputError("Select an event category.")
    begins = form.get("begins", "").strip()
    if begins:
        try:
            if len(begins) != 5 or time.fromisoformat(begins).isoformat(timespec="minutes") != begins:
                raise ValueError
        except ValueError:
            raise InputError("Enter a start time such as 09:30.") from None
    details = form.get("details", "").strip()
    if len(details) > 400:
        raise InputError("Keep the event note at or below 400 characters.")
    store.initialise()
    with closing(store.connection()) as db, db:
        db.execute("INSERT INTO school_events (title,event_day,begins,category,details,published) VALUES (?,?,?,?,?,?)",
                   (title, day, begins, category, details, int(form.get("publish") == "yes")))


def cancel_event(store, form):
    event = positive_id(form.get("id"))
    store.initialise()
    with closing(store.connection()) as db, db:
        if not db.execute("UPDATE school_events SET active=0 WHERE id=? AND active=1", (event,)).rowcount:
            raise InputError("That event is already cancelled or unavailable.")


def record_term(store, form):
    term = form.get("term")
    if term not in ("Term 1", "Term 2", "Term 3"):
        raise InputError("Choose a school term.")
    school_year = positive_id(form.get("school_year"))
    opens, closes = event_date(form.get("opens")), event_date(form.get("closes"))
    if not 2000 <= school_year < 2100 or opens.year not in (school_year, school_year + 1) or closes.year > school_year + 1:
        raise InputError("Use dates within the academic year.")
    if closes < opens:
        raise InputError("Closing day must come on or after opening day.")
    store.initialise()
    with closing(store.connection()) as db, db:
        db.execute("""
            INSERT INTO academic_term_dates (term,school_year,opens,closes) VALUES (?,?,?,?)
            ON CONFLICT(term,school_year) DO UPDATE SET opens=excluded.opens,closes=excluded.closes
        """, (term, school_year, opens.isoformat(), closes.isoformat()))


def record_staff_attendance(store, form):
    staff_id = positive_id(form.get("staff_id"))
    day = parse_day(form.get("day"), required=True).isoformat()
    status = form.get("status")
    if status not in ATTENDANCE:
        raise InputError("Select present, late or absent.")
    store.initialise()
    with closing(store.connection()) as db, db:
        if not db.execute("SELECT 1 FROM staff WHERE id=?", (staff_id,)).fetchone():
            raise InputError("That staff member could not be found.")
        db.execute("""
            INSERT INTO staff_attendance (staff_id,day,status) VALUES (?,?,?)
            ON CONFLICT(staff_id,day) DO UPDATE SET status=excluded.status
        """, (staff_id, day, status))


def record_payroll(store, form):
    staff_id = positive_id(form.get("staff_id"))
    paid_on = parse_day(form.get("paid_on"), required=True).isoformat()
    amount = money_in_pesewas(form.get("amount"))
    reference = required_text(form.get("reference"), "a payment reference", 80)
    if amount <= 0:
        raise InputError("Enter a payroll amount greater than zero.")
    store.initialise()
    with closing(store.connection()) as db, db:
        if not db.execute("SELECT 1 FROM staff WHERE id=?", (staff_id,)).fetchone():
            raise InputError("That staff member could not be found.")
        try:
            db.execute("INSERT INTO payroll_records (staff_id,paid_on,amount,reference) VALUES (?,?,?,?)",
                       (staff_id, paid_on, amount, reference))
        except IntegrityError:
            raise InputError("This payroll reference has already been recorded.") from None


def upcoming_events(store, selected, limit=4):
    return store.rows("""
        SELECT * FROM school_events WHERE active=1 AND event_day>=?
        ORDER BY event_day, begins, id LIMIT ?
    """, (selected.isoformat(), limit))


def calendar_events(store, month):
    return store.rows("""
        SELECT id,title,event_day FROM school_events WHERE active=1
        AND event_day>=? AND event_day<? ORDER BY event_day,begins,id
    """, (month.isoformat(), month_begin(month, 1).isoformat()))


def finance_months(store, selected):
    dates = [month_begin(selected, offset).isoformat()[:7] for offset in range(-5, 1)]
    fees = store.rows("""
        SELECT SUBSTR(day,1,7) AS month, SUM(amount) AS total FROM payments
        WHERE day BETWEEN ? AND ? GROUP BY month
    """, (dates[0] + "-01", selected.isoformat()))
    payroll = store.rows("""
        SELECT SUBSTR(paid_on,1,7) AS month, SUM(amount) AS total FROM payroll_records
        WHERE paid_on BETWEEN ? AND ? GROUP BY month
    """, (dates[0] + "-01", selected.isoformat()))
    totals = [{row["month"]: row["total"] for row in rows} for rows in (fees,payroll)]
    return [{"month": month, "fees": totals[0].get(month,0), "payroll": totals[1].get(month,0)} for month in dates]


def promote_learner(store, form):
    learner = positive_id(form.get("student_id"))
    current = form.get("current_class")
    target = form.get("class_name")
    if current not in CLASSES or target not in CLASSES or CLASSES.index(target) <= CLASSES.index(current):
        raise InputError("Choose a higher class for the learner.")
    if target.split()[1] == current.split()[1]:
        raise InputError("Choose a higher basic level for promotion.")
    store.initialise()
    with closing(store.connection()) as db, db:
        if not db.execute("UPDATE students SET class_name=? WHERE id=? AND class_name=?", (target, learner, current)).rowcount:
            raise InputError("The learner’s class changed. Reload the page before promoting.")


def import_learners(store, form):
    source = form.get("roster", "").lstrip("\ufeff")
    if not source or len(source) > 48000:
        raise InputError("Choose a CSV file under 48,000 characters.")
    roster = DictReader(StringIO(source, newline=""), strict=True)
    students = []
    try:
        if roster.fieldnames not in (["name", "class_name", "guardian"], ["name", "class_name", "guardian", "term_fee"]):
            raise InputError("Use the CSV headers name,class_name,guardian,term_fee. The last column is optional.")
        for entry in roster:
            if len(students) >= 150:
                raise InputError("Upload at most 150 students at a time.")
            if None in entry or any(value is None for value in entry.values()):
                raise InputError(f"Line {roster.line_num} has the wrong number of columns.")
            try:
                students.append(learner_values({key: value.strip() for key, value in entry.items()}))
            except InputError as error:
                raise InputError(f"Line {roster.line_num}: {error}") from None
    except CSVError:
        raise InputError(f"Check the CSV formatting near line {roster.line_num}.") from None
    if not students:
        raise InputError("Add at least one student to the CSV file.")
    store.initialise()
    with closing(store.connection()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        existing = {tuple(value.casefold() for value in row) for row in db.execute(
            "SELECT name,class_name,guardian FROM students"
        )}
        additions = []
        for student in students:
            identity = tuple(value.casefold() for value in student[:3])
            if identity not in existing:
                additions.append(student)
                existing.add(identity)
        db.executemany("INSERT INTO students (name,class_name,guardian,term_fee) VALUES (?,?,?,?)", additions)
    return len(additions), len(students) - len(additions)


def attendance_series(store, selected):
    start = selected - timedelta(days=selected.weekday() + 28)
    return store.rows("""
        SELECT day,'Students' AS group_name,COUNT(*) AS marked,
               SUM(CASE WHEN status IN ('present','late') THEN 1 ELSE 0 END) AS present
        FROM attendance WHERE day BETWEEN ? AND ? GROUP BY day
        UNION ALL
        SELECT a.day,'Teachers',COUNT(*),
               SUM(CASE WHEN a.status IN ('present','late') THEN 1 ELSE 0 END)
        FROM staff_attendance a JOIN staff s ON s.id=a.staff_id
        WHERE s.role='Teacher' AND a.day BETWEEN ? AND ? GROUP BY a.day
        ORDER BY day
    """, (start.isoformat(), selected.isoformat()) * 2)


def overview_signals(store, selected, term):
    staff_metrics = store.rows("""
        SELECT COUNT(*) AS listed,
          COALESCE(SUM(CASE WHEN a.status IS NOT NULL THEN 1 ELSE 0 END),0) AS marked,
          COALESCE(SUM(CASE WHEN a.status IN ('present','late') THEN 1 ELSE 0 END),0) AS present
        FROM staff s LEFT JOIN staff_attendance a ON a.staff_id=s.id AND a.day=?
    """, (selected.isoformat(),))[0]
    period = store.rows("SELECT opens,closes,school_year FROM academic_term_dates WHERE term=? ORDER BY school_year DESC LIMIT 1", (term,))
    return {
        "staff": staff_metrics,
        "teachers": store.rows("SELECT COUNT(*) AS total FROM staff WHERE role='Teacher'")[0]["total"],
        "attendance": attendance_series(store, selected),
        "events": upcoming_events(store, date.today()),
        "term": period[0] if period else None,
        "finance": finance_months(store, selected),
        "recent_learners": store.rows("SELECT id,name,class_name FROM students ORDER BY id DESC LIMIT 4"),
    }
