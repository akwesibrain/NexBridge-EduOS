"""Read-only aggregate reports for the local EduOS / Jarvis demonstration."""
from contextlib import closing
from datetime import timedelta

from school_admin import parse_day


def jarvis_report(store, raw_day=None):
    day = parse_day(raw_day)
    start = day - timedelta(days=6)
    selected, beginning = day.isoformat(), start.isoformat()
    store.initialise()
    with closing(store.connection()) as db, db:
        db.execute("BEGIN")
        school = dict(db.execute("SELECT display_name, overview_term FROM workspace_settings WHERE id=1").fetchone())
        classes = [dict(row) for row in db.execute("""
            SELECT s.class_name AS name, COUNT(*) AS enrolled, COUNT(a.status) AS marked,
                   COALESCE(SUM(a.status='present'),0) AS present,
                   COALESCE(SUM(a.status='late'),0) AS late,
                   COALESCE(SUM(a.status='absent'),0) AS absent
            FROM students s LEFT JOIN attendance a ON a.student_id=s.id AND a.day=?
            GROUP BY s.class_name ORDER BY s.class_name
        """, (selected,))]
        fees = dict(db.execute("""
            SELECT COALESCE(SUM(s.term_fee),0) AS billed,
                   COALESCE(SUM(COALESCE(p.paid,0)),0) AS paid,
                   COALESCE(SUM(MAX(s.term_fee-COALESCE(p.paid,0),0)),0) AS outstanding,
                   COALESCE(SUM(s.term_fee>COALESCE(p.paid,0)),0) AS accounts
            FROM students s LEFT JOIN (SELECT student_id, SUM(amount) AS paid
                FROM payments WHERE day<=? GROUP BY student_id) p ON p.student_id=s.id
        """, (selected,)).fetchone())
        fees["collected_today"] = db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM payments WHERE day=?", (selected,)
        ).fetchone()[0]
        weekly = dict(db.execute("""
            SELECT COUNT(DISTINCT day) AS marked_days, COUNT(*) AS marked,
                   COALESCE(SUM(status IN ('present','late')),0) AS attended
            FROM attendance WHERE day BETWEEN ? AND ?
        """, (beginning, selected)).fetchone())
        weekly["collected"] = db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM payments WHERE day BETWEEN ? AND ?",
            (beginning, selected)
        ).fetchone()[0]
        queue = dict(db.execute("""
            SELECT
              (SELECT COUNT(*) FROM applications WHERE status IN ('Enquiry','Review')) AS admissions,
              (SELECT COUNT(*) FROM (SELECT g.student_id,g.term FROM scores g
                LEFT JOIN reports r ON r.student_id=g.student_id AND r.term=g.term
                WHERE COALESCE(r.published,0)=0 GROUP BY g.student_id,g.term)) AS results,
              (SELECT COUNT(*) FROM checkouts WHERE state='pending') AS checkouts
        """).fetchone())
    return {"schema_version": 1, "mode": "local-demo", "day": selected, "school": school,
            "classes": classes, "fees": fees, "weekly": {"start": beginning, **weekly},
            "office_queue": queue}
