from calendar import Calendar
from datetime import date, timedelta
from html import escape
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from school_admin import CLASSES, InputError, parse_day
from school_operations import EVENT_TYPES, event_date, finance_months, month_begin, upcoming_events
from school_platform import AUDIT_CATEGORIES, SUBJECTS, TERMS, WEEKDAYS, STAFF_ROLES, integer
from school_providers import available


from school_more import MODULES as MORE_MODULES, render as render_more

REPORT_LAYOUTS = ("classic", "compact", "modern")
MODULES = {
    "admissions": ("Admissions", "Manage enquiries and enrol learners in a class."),
    "reports": ("Scores and reports", "Enter assessments, publish results and print term reports."),
    "id-cards": ("Learner ID cards", "Print learner cards and record a check-in from a scanner."),
    "billing": ("Class billing", "Raise a bill for every learner in a class."),
    "messages": ("School updates", "Publish notices to the family portal and send individual messages."),
    "lessons": ("Lesson planning", "Draft lesson notes and manage the review process."),
    "timetable": ("Timetable", "Publish a weekly class schedule."),
    "staff": ("Staff and roles", "Maintain staff assignments and the demo teacher’s access."),
    "events": ("School calendar", "Plan school events and manage opening and closing dates."),
    "staff-register": ("Staff register", "Mark staff attendance for a selected day."),
    "finance-summary": ("Finance summary", "Compare fee collections with recorded payroll."),
    "classes": ("Classes", "View the current class groups and enrolment."),
    "subjects": ("Subjects", "View the subjects available for scheduling and assessments."),
    "parents": ("Parents", "Browse the guardians linked to the learner roll."),
    "promotion": ("Promotion", "Move a learner to a higher class."),
    "bulk-upload": ("Bulk student upload", "Import multiple students from a CSV spreadsheet."),
    "teachers": ("Teachers", "Review the staff members assigned to teach."),
    "teacher-create": ("Add a teacher", "Enter the teacher’s details and class assignment."),
    "staff-roles": ("Roles & permissions", "Review which portals each staff role can access."),
    "staff-audit": ("Staff audit", "Review recorded staff changes."),
    "staff-records": ("Sign-in records", "Review past staff attendance."),
    "verify-receipt": ("Verify a receipt", "Check a receipt number against the school’s payments."),
    "settings": ("Account Settings", "Manage your profile, password, school information and security."),
    "audit": ("Audit logs", "Review recorded changes to school data. Events begin when logging is enabled."),
    "website": ("School website", "Edit and publish the public school profile."),
    **MORE_MODULES,
}


def e(value):
    return escape(str(value), quote=True)


def gh(pesewas):
    return f"GH₵{pesewas / 100:,.2f}"


def base(title, body, *, noindex=True):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{'<meta name="robots" content="noindex">' if noindex else ''}
<title>{e(title)} | NexBridge EduOs</title><link rel="icon" href="/favicon/favicon-32x32.png">
<link rel="stylesheet" href="/fonts/fonts.css"><link rel="stylesheet" href="/assets/school-admin.css?v=bugfix1">
<link rel="stylesheet" href="/assets/school-modules.css"><link rel="stylesheet" href="/assets/school-operations.css"><script src="/assets/school-modules.js?v=ibas4" defer></script>
</head><body>{body}</body></html>"""


def link(text, href, primary=False):
    style = "primary" if primary else "subtle"
    return f'<a class="button {style}" href="{e(href)}">{e(text)}</a>'


def notice(message="", error=False):
    if not message:
        return ""
    return f'<p class="notice{" error" if error else " success"}" role="{"alert" if error else "status"}">{e(message)}</p>'


# The dashboard and feature routes share the exact same nav and topbar markup.
def school_workspace(title, content, active, *, extra_head=""):
    workspace = Path(__file__).with_name("workspace.html").read_text(encoding="utf-8")
    frame = workspace.split("<!-- school-shell:start -->", 1)[1].split("<!-- school-shell:end -->", 1)[0]
    frame = frame.replace(' aria-current="page"', "", 1)
    for key in ("overview", "learners", "attendance", "fees"):
        frame = frame.replace(f'href="#{key}"', f'href="/workspace#{key}"')
    active_url = {
        "fees": "/workspace#fees",
        "portal": "/portal-login",
        "offline": "/workspace#attendance",
        "learner": "/workspace#learners",
        "id-cards": "/workspace#learners",
        "lessons": "/school-admin/timetable",
        "result-review": "/school-admin/reports",
        "bulk-upload": "/school-admin/students/upload",
        "staff-roles": "/school-admin/staff/roles",
        "staff-audit": "/school-admin/staff/audit",
        "staff-records": "/school-admin/teacher-attendance/records",
        "teacher-create": "/school-admin/teachers",
    }.get(active, "/school-admin/" + active)
    frame = frame.replace(f'<a href="{active_url}"', f'<a aria-current="page" href="{active_url}"', 1)
    frame = frame.replace('id="current-view">Overview', f'id="current-view">{e(title)}')
    frame = frame.replace(
        '<button type="button" class="button subtle search-action" id="quick-search">',
        '<a class="button subtle search-action" id="quick-search" href="/workspace?focus=learner#learners">'
    ).replace('Find a learner</span></button>', 'Find a learner</span></a>')
    frame = frame.replace("Loading follow-ups.", "Open the overview for attendance and fee follow-ups.")
    frame = frame.replace("Skip to dashboard", "Skip to content")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>{e(title)} | NexBridge EduOs School Admin</title><link rel="icon" href="/favicon/favicon-32x32.png?v=4">
<link rel="stylesheet" href="/fonts/fonts.css"><link rel="stylesheet" href="/assets/school-admin.css?v=bugfix1">
<link rel="stylesheet" href="/assets/school-modules.css"><link rel="stylesheet" href="/assets/school-v18.css?v=office1">
<link rel="stylesheet" href="/assets/school-operations.css">
<link rel="stylesheet" href="/assets/school-ibas.css">
<link rel="stylesheet" href="/assets/school-settings.css">
<link rel="stylesheet" href="/assets/school-loading.css">
<script src="/assets/school-loading.js" defer></script>
<link rel="stylesheet" href="/assets/school-jarvis.css?v=3">
<script src="/assets/school-jarvis-core.js?v=1" defer></script>
<script src="/assets/school-jarvis.js?v=3" defer></script>
<script src="/assets/school-settings.js" defer></script>
<script src="/assets/school-shell.js?v=ibas3" defer></script><script src="/assets/school-modules.js?v=ibas4" defer></script>
{extra_head}</head><body class="eduos-v18 school-feature ibas-admin">{frame}
<div class="feature-content">{content}</div></div></main></div></body></html>"""


def nav_page(title, intro, contents, active="", message="", error=False):
    heading = f'<header class="page-heading"><div><h1>{e(title)}</h1><p>{e(intro)}</p></div></header>'
    return school_workspace(title, heading + notice(message, error) + contents, active)


def admin_offline_page():
    template = (Path(__file__).parent / "site" / "offline-tools.html").read_text(encoding="utf-8")
    content = template.split('<main class="portal-shell">', 1)[1].split("</main>", 1)[0]
    content = content.replace('class="module-header"', 'class="page-heading"', 1).replace(
        '<a class="button subtle" id="offline-back" href="/workspace">School dashboard</a>', '')
    return school_workspace("Offline classroom tools", content, "offline",
                            extra_head='<script src="/assets/school-offline.js" defer></script>')


def field(label, name, *, type_="text", value="", options=None, required=True,
          maxlen=160, extra="", selected=""):
    needed = " required" if required else ""
    if options is not None:
        pairs = [item if isinstance(item, tuple) else (item, item) for item in options]
        choices = "".join(f'<option value="{e(key)}"{" selected" if str(key) == str(selected) else ""}>{e(text)}</option>'
                          for key, text in pairs)
        control = f'<select name="{e(name)}"{needed} {extra}>{choices}</select>'
    elif type_ == "textarea":
        control = f'<textarea name="{e(name)}" maxlength="{maxlen}" rows="4"{needed} {extra}>{e(value)}</textarea>'
    else:
        control = f'<input type="{e(type_)}" name="{e(name)}" value="{e(value)}" maxlength="{maxlen}"{needed} {extra}>'
    return f'<label>{e(label)}{control}</label>'


def form(title, action, fields, label, path="", extra=""):
    return f"""<section class="module-card"><h2>{e(title)}</h2>
<form method="post" action="{e(path)}" class="module-form" {extra}>
<input type="hidden" name="action" value="{e(action)}">{fields}
<button class="button primary" type="submit">{e(label)}</button></form></section>"""


def table(title, headers, rows, empty="Nothing to show yet."):
    head = "".join(f'<th scope="col">{e(label)}</th>' for label in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    if not body:
        body = f'<tr><td colspan="{len(headers)}" class="empty-state">{e(empty)}</td></tr>'
    return f'<section class="module-card module-table"><h2>{e(title)}</h2><div class="table-scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div></section>'


def badge(text):
    return f'<span class="module-badge">{e(text)}</span>'


def option_learners(store, class_name=None):
    return [(row["id"], f'{row["name"]} · {row["class_name"]}') for row in store.learners(class_name)]


def amount_field(label="Amount in GH₵", name="amount", **kwargs):
    return field(label, name, type_="number", extra='min="0" max="100000" step=".01"', **kwargs)


def small_action(action, identifier, label, extra="", path=""):
    return f'<form class="inline-form" method="post" action="{e(path)}"><input type="hidden" name="action" value="{e(action)}"><input type="hidden" name="id" value="{e(identifier)}">{extra}<button class="button subtle" type="submit">{e(label)}</button></form>'


def render_module(store, key, params, message="", error=False, answer=""):
    title, intro = MODULES[key]
    content = render_more(store,key,params) if key in MORE_MODULES else RENDERERS[key](store, params, answer)
    if key == "billing":
        title = "Finance"
        content = finance_tabs("billing") + content
    if key == "reports":
        content = '<div class="report-actions">' + link("Review unpublished results","/school-admin/result-review") + "</div>" + content
    if key == "timetable":
        content = '<div class="report-actions">' + link("Lesson planning","/school-admin/lessons") + "</div>" + content
    return nav_page(title, intro, content, key, message, error)



def finance_tabs(active):
    options = (("fees","/workspace#fees","Fees & receipts"),("billing","/school-admin/billing","Class billing"),
               ("reconciliation","/school-admin/reconciliation","Reconciliation"))
    return '<nav class="finance-tabs" aria-label="Finance views">' + "".join(
        f'<a href="{href}"' + (' aria-current="page"' if key == active else '') + f'>{e(label)}</a>'
        for key,href,label in options) + "</nav>"


def learner_profile(store, raw_id):
    try:
        learner_id = integer(raw_id, "learner ID")
    except InputError:
        return None
    rows = store.rows("""SELECT s.name,s.class_name,s.guardian,s.term_fee,
        COALESCE((SELECT SUM(amount) FROM payments WHERE student_id=s.id),0) AS paid
        FROM students s WHERE id=?""", (learner_id,))
    if not rows:
        return None
    learner = rows[0]
    due = max(0,learner["term_fee"]-learner["paid"])
    admissions = store.rows("SELECT class_name,status FROM applications WHERE student_id=? ORDER BY id DESC", (learner_id,))
    entries = store.rows("SELECT day,status FROM attendance WHERE student_id=? ORDER BY day DESC LIMIT 12", (learner_id,))
    payments = store.rows("SELECT id,day,method,amount FROM payments WHERE student_id=? ORDER BY id DESC LIMIT 12", (learner_id,))
    results = store.rows("""SELECT g.term,COUNT(*) AS subjects,COALESCE(r.published,0) AS published
        FROM scores g LEFT JOIN reports r ON r.student_id=g.student_id AND r.term=g.term
        WHERE g.student_id=? GROUP BY g.term,r.published ORDER BY g.term DESC""", (learner_id,))
    content = '<div class="report-actions">' + link("Learner directory","/workspace#learners") + link("Learner ID card",f"/school-admin/id-cards?student={learner_id}") + "</div>"
    content += table("Learner record", ("Learner ID","Class","Guardian","Term fees","Paid","Balance"),
                      [(f"SR-{learner_id:04d}",e(learner["class_name"]),e(learner["guardian"]),gh(learner["term_fee"]),gh(learner["paid"]),gh(due))])
    content += table("Admission history", ("Class","Status"), [(e(r["class_name"]),badge(r["status"])) for r in admissions],
                     "No application was linked to this learner.")
    content += table("Recent attendance", ("Date","Status"), [(e(r["day"]),badge(r["status"].title())) for r in entries],
                     "No attendance has been recorded.")
    content += table("Recent payments", ("Date","Method","Amount","Receipt"), [(e(r["day"]),e(r["method"]),gh(r["amount"]),
                     link("View receipt",f'/school-admin/receipt?id={r["id"]}')) for r in payments])
    content += table("Results", ("Term","Subjects","Status","Report"), [(e(r["term"]),str(r["subjects"]),
                     badge("Published" if r["published"] else "Unpublished"),
                     link("Open report","/school-admin/reports?"+urlencode({"student":learner_id,"term":r["term"]}))) for r in results])
    return nav_page(learner["name"],"Learner profile · "+learner["class_name"],content,"learner")


def result_review(store):
    entries = [(e(r["name"]),e(r["class_name"]),e(r["term"]),str(r["subjects"]),
                link("Review report","/school-admin/reports?"+urlencode({"student":r["id"],"term":r["term"]})))
               for r in store.unpublished_results()]
    return nav_page("Unpublished results","Scored term reports that are not available in the family portal yet.",
                    table("Result sheets to review",("Learner","Class","Term","Subjects","Action"),entries,
                          "No scored reports are waiting to be published."),"result-review")


def reconciliation(store):
    rows = store.rows("""SELECT c.reference,c.student_id,c.amount,c.state,p.id AS receipt_id
        FROM checkouts c LEFT JOIN payments p ON p.reference=c.reference AND p.student_id=c.student_id
        ORDER BY (c.state='pending') DESC,c.rowid DESC LIMIT 100""")
    records = []
    for r in rows:
        confirmed = r["state"]=="paid" and r["receipt_id"] is not None
        records.append((e(r["reference"]),link(f'SR-{r["student_id"]:04d}',f'/school-admin/learner?id={r["student_id"]}'),
                        gh(r["amount"]),badge("Confirmed" if confirmed else "Awaiting verification"),
                        link("View receipt",f'/school-admin/receipt?id={r["receipt_id"]}') if confirmed else "No receipt yet"))
    content = finance_tabs("reconciliation") + table("Online checkouts",("Reference","Learner","Amount","Status","Receipt"),records,
                                                    "No online checkouts have been recorded yet.")
    return nav_page("Payment reconciliation",
                    "Pending checkouts do not count as payments. Bank settlement matching is not enabled in this demo.",
                    content,"reconciliation")


def admissions(store, params, answer):
    pending = params.get("view") == "pending"
    rows = store.rows("SELECT * FROM applications WHERE status IN ('Enquiry','Review') ORDER BY id DESC") if pending else store.rows(
        "SELECT * FROM applications ORDER BY id DESC")
    filters = '<div class="report-actions">' + link("All applications","/school-admin/admissions",not pending) + link(
        "Pending review","/school-admin/admissions?view=pending",pending) + "</div>"
    body = []
    for row in rows:
        actions = ""
        if row["status"] in ("Enquiry", "Review"):
            if row["status"] == "Enquiry":
                actions += small_action("review", row["id"], "Review")
            actions += small_action("enrol", row["id"], "Enrol")
            actions += small_action("archive", row["id"], "Archive")
        body.append((e(row["name"]), e(row["guardian"]), e(row["class_name"]), badge(row["status"]), actions))
    return form("New enquiry", "create", field("Learner name", "name") + field("Guardian name", "guardian")
        + field("Intended class", "class_name", options=CLASSES) + field("Guardian email", "email", type_="email"),
        "Save enquiry") + filters + table("Admissions pipeline", ("Learner", "Guardian", "Class", "Status", "Actions"), body)


def score_form(store, path="", class_name=None, draft=None):
    draft = draft or {}
    scores = field("Learner", "student_id", options=option_learners(store, class_name), selected=draft.get("student_id", ""))
    scores += field("Term", "term", options=TERMS, selected=draft.get("term", "Term 2"))
    scores += field("Subject", "subject", options=SUBJECTS, selected=draft.get("subject", ""))
    scores += field("Class score out of 50", "class_score", type_="number", value=draft.get("class_score", ""), extra='min="0" max="50" step="1"')
    scores += field("Exam score out of 50", "exam_score", type_="number", value=draft.get("exam_score", ""), extra='min="0" max="50" step="1"')
    return form("Record a score", "score", scores, "Save score", path)


def reports(store, params, answer):
    options = option_learners(store)
    selected = params.get("student", str(options[0][0]) if options else "")
    term = params.get("term", "Term 2")
    submitted = params.get("submitted", {})
    from school_settings import values as setting_values
    layout = params.get("layout", setting_values(store,"report")["layout"])
    if layout not in REPORT_LAYOUTS:
        layout = "classic"
    student = next((row for row in store.learners() if str(row["id"]) == selected), None)
    if term not in TERMS:
        term = "Term 2"
    controls = field("Learner", "student", options=options, selected=selected) + field("Term", "term", options=TERMS, selected=term)
    controls += field("Print design", "layout", options=REPORT_LAYOUTS, selected=layout)
    search = f'<section class="module-card"><h2>Term report</h2><form method="get" class="module-form">{controls}<button class="button subtle">Load report</button></form></section>'
    score_input = score_form(store, draft=submitted if submitted.get("action") == "score" else None)
    if not student:
        return score_input + search
    scores = store.report_rows(student["id"], term)
    comments = store.rows("SELECT * FROM reports WHERE student_id=? AND term=?", (student["id"], term))
    saved = comments[0] if comments else {}
    draft = submitted if submitted.get("action") == "report" else saved
    report_fields = f'<input type="hidden" name="student_id" value="{student["id"]}"><input type="hidden" name="term" value="{e(term)}">'
    report_fields += field("Teacher comment", "teacher_note", value=draft.get("teacher_note", ""), type_="textarea", maxlen=450)
    report_fields += field("Head teacher comment", "head_note", value=draft.get("head_note", ""), type_="textarea", maxlen=450)
    visibility = draft.get("publish", "yes" if saved.get("published") else "no")
    report_fields += field("Visibility", "publish", options=(("no", "Draft"), ("yes", "Publish to portal")), selected=visibility)
    published = badge("Published to portal" if saved.get("published") else "Draft")
    vals = [(e(row["subject"]), str(row["class_score"]), str(row["exam_score"]), str(row["total"])) for row in scores]
    mean = f'{sum(row["total"] for row in scores) / len(scores):.1f}%' if scores else "—"
    peers = store.rows("""
        SELECT s.id, AVG(g.class_score + g.exam_score) AS mean FROM scores g JOIN students s ON s.id=g.student_id
        WHERE s.class_name=? AND g.term=? GROUP BY s.id
    """, (student["class_name"], term))
    rank = "—" if not scores else 1 + sum(1 for row in peers if row["mean"] > sum(g["total"] for g in scores) / len(scores))
    print_report = f'<article class="print-sheet report-{layout}"><p class="print-school">Sunbird Ridge Academy</p><h2>{e(student["name"])}</h2><p>{e(student["class_name"])} · {e(term)} · Average {mean} · Class position {rank}</p>{table("Assessment results", ("Subject", "Class", "Exam", "Total"), vals)}<p>{e(saved.get("teacher_note", ""))}</p><p>{e(saved.get("head_note", ""))}</p></article>'
    return score_input + search + f'<div class="report-actions">{published}<button class="button subtle" type="button" data-print>Print report</button></div>' + print_report + form("Report comments and release", "report", report_fields, "Save report")


CODE39 = {
    "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn", "4": "nnnwwnnnw",
    "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw", "8": "wnnwnnwnn", "9": "nnwwnnwnn",
    "S": "nnwnnnwwn", "R": "wnwnnnwnn", "-": "nwnnnnwnw", "*": "nwnnwnwnn",
}


def barcode(value):
    bars, x = [], 10
    for char in "*" + value + "*":
        for index, weight in enumerate(CODE39[char]):
            width = 3 if weight == "w" else 1
            if index % 2 == 0:
                bars.append(f'<rect x="{x}" width="{width}" height="44"/>')
            x += width
        x += 1
    return f'<svg class="learner-barcode" viewBox="0 0 {x + 10} 44" role="img" aria-label="Barcode {e(value)}">{"".join(bars)}</svg>'


def ids(store, params, answer):
    options = option_learners(store)
    selected = params.get("student", str(options[0][0]) if options else "")
    student = next((row for row in store.learners() if str(row["id"]) == selected), None)
    controls = f'<section class="module-card"><h2>Print an ID card</h2><form class="module-form" method="get">{field("Learner", "student", options=options, selected=selected)}<button class="button subtle">Load card</button></form></section>'
    id_card = ""
    if student:
        code = f'SR-{student["id"]:04d}'
        id_card = f'<div class="report-actions"><button class="button subtle" type="button" data-print>Print ID card</button></div><article class="print-sheet learner-pass"><p>Sunbird Ridge Academy</p><h2>{e(student["name"])}</h2><p>{e(student["class_name"])} · {code}</p>{barcode(code)}</article>'
    scanner = form("Scan a check-in", "scan", field("Scan the barcode or enter the ID", "code", value="", extra='placeholder="SR-0032" autocomplete="off"') +
        field("Register date", "day", type_="date", value=date.today().isoformat()), "Mark present")
    return controls + id_card + scanner


def billing(store, params, answer):
    rows = store.rows("SELECT * FROM bills ORDER BY id DESC")
    return form("Raise a class bill", "bill", field("Class", "class_name", options=CLASSES) + field("Bill description", "label") +
        amount_field("Amount per learner in GH₵"), "Bill class") + table("Class bills", ("Description", "Class", "Learners", "Per learner", "Total"),
        [(e(row["label"]), e(row["class_name"]), str(row["learners"]), gh(row["amount"]), gh(row["amount"] * row["learners"])) for row in rows])


def messages(store, params, answer):
    posts = store.rows("SELECT * FROM notices ORDER BY id DESC")
    log = store.rows("SELECT * FROM deliveries ORDER BY id DESC LIMIT 25")
    options = [("", "All classes"), *[(item, item) for item in CLASSES]]
    channel_status = available()
    modes = " · ".join(f"{name.upper()} {'configured' if on else 'needs configuration'}" for name, on in channel_status.items() if name in ("email", "sms"))
    publish = form("Publish a portal announcement", "notice", field("Title", "title") + field("Audience", "class_name", options=options) +
        field("Message", "body", type_="textarea", maxlen=2000), "Publish announcement")
    send = form("Send one message", "deliver", f'<p>{e(modes)}</p><input type="hidden" name="reference" value="{uuid4().hex}">' +
        field("Channel", "channel", options=("email","sms")) + field("Recipient email or phone", "recipient") +
        field("Subject", "subject") + field("Message", "body", type_="textarea", maxlen=1600), "Send message")
    return f'<div class="module-columns">{publish}{send}</div>' + table("Published announcements", ("Title","Audience","Message","Date"),
        [(e(row["title"]), e(row["class_name"] or "All classes"), e(row["body"]), e(row["published_on"])) for row in posts]) + table("Delivery log", ("Channel","Recipient","Subject","Status"),
        [(e(row["channel"]), e(row["recipient"]), e(row["subject"]), badge(row["state"])) for row in log])


def lesson_form(path="", class_name=None, draft=None):
    draft = draft or {}
    fields = f'<input type="hidden" name="lesson_id" value="{e(draft["id"])}">' if draft else ""
    fields += field("Class", "class_name", options=[class_name] if class_name else CLASSES, selected=draft.get("class_name", ""))
    fields += field("Subject", "subject", options=SUBJECTS, selected=draft.get("subject", ""))
    fields += field("Week", "week", type_="number", value=draft.get("week", 1), extra='min="1" max="16"') + field("Topic", "topic", value=draft.get("topic", ""))
    fields += field("NaCCA-style notes", "body", type_="textarea", value=draft.get("body", ""), maxlen=3200, extra='placeholder="Learning goal, starter, activity and assessment"')
    fields += field("Save as", "submit", options=(("no", "Draft"), ("yes", "Submit for review")))
    return form("Edit lesson note" if draft else "New lesson note", "lesson", fields, "Save lesson note", path)


def lessons(store, params, answer):
    rows = store.rows("SELECT * FROM lessons ORDER BY id DESC")
    items = []
    for row in rows:
        stage = row["status"]
        actions = ""
        if stage in ("Draft", "Needs changes"):
            actions = link("Edit", f'?edit={row["id"]}') + small_action("submit", row["id"], "Submit")
        elif stage == "Submitted":
            actions = small_action("approve", row["id"], "Approve") + small_action("return", row["id"], "Request changes")
        items.append((e(row["topic"]), e(row["class_name"]), str(row["week"]), badge(stage),
                      f'<details><summary>Read note</summary><p class="rich-text">{e(row["body"])}</p></details>', actions))
    draft = next((row for row in rows if str(row["id"]) == params.get("edit") and row["status"] in ("Draft", "Needs changes")), None)
    return lesson_form(draft=draft) + table("Lesson notes", ("Topic","Class","Week","Status","Notes","Review"), items)


def timetable_rows(store, class_name=None):
    if class_name:
        rows = store.rows("SELECT * FROM timetable WHERE class_name=?", (class_name,))
    else:
        rows = store.rows("SELECT * FROM timetable")
    return sorted(rows, key=lambda r: (WEEKDAYS.index(r["weekday"]), r["begins"], r["class_name"]))


def timetable_table(store, class_name=None):
    return table("Published timetable", ("Day","Start","End","Class","Subject"),
        [(e(row["weekday"]), e(row["begins"]), e(row["ends"]), e(row["class_name"]), e(row["subject"])) for row in timetable_rows(store,class_name)])


def timetable(store, params, answer):
    fields = field("Class", "class_name", options=CLASSES) + field("Weekday", "weekday", options=WEEKDAYS)
    fields += field("Begins", "begins", type_="time") + field("Ends", "ends", type_="time") + field("Subject", "subject", options=SUBJECTS)
    return form("Add a class session", "schedule", fields, "Publish session") + timetable_table(store)


def staff(store, params, answer):
    rows = store.rows("SELECT * FROM staff ORDER BY name")
    fields = field("Name", "name") + field("Email", "email", type_="email") + field("Role", "role", options=STAFF_ROLES)
    fields += field("Assigned class", "class_name", options=CLASSES) + field("Subject or responsibility", "subject")
    return form("Add or update a staff assignment", "staff", fields, "Save assignment") + table("School team",
        ("Name","Email","Role","Class","Assignment"), [(e(r["name"]), e(r["email"]), badge(r["role"]), e(r["class_name"]), e(r["subject"])) for r in rows])


def bulk_upload(store, params, answer):
    instructions = (
        '<p>Use the columns <code>name,class_name,guardian,term_fee</code>. '
        'Term fee is optional. Use the class names shown in the class directory. '
        'You can import up to 150 students at once.</p>'
    )
    csv_file = '<label>CSV file<input id="bulk-csv-file" type="file" accept=".csv,text/csv"></label>'
    draft = params.get("submitted", {}).get("roster", "")
    error = '<p id="bulk-csv-error" class="notice error" role="alert" hidden></p>'
    content = csv_file + error + field("CSV data", "roster", value=draft[:48000], type_="textarea", maxlen=48000)
    return instructions + form("Upload your student list", "import", content, "Import students", "/school-admin/students/upload")


def teachers(store, params, answer):
    people = store.rows("SELECT name,email,class_name,subject FROM staff WHERE role='Teacher' ORDER BY name")
    return link("Add a teacher", "/school-admin/teachers/new", True) + table(
        "Teachers", ("Name", "Email", "Class", "Assignment"),
        [(e(row["name"]), e(row["email"]), e(row["class_name"]), e(row["subject"])) for row in people]
    )


def teacher_create(store, params, answer):
    draft = params.get("submitted", {})
    fields = field("Full name", "name", value=draft.get("name", ""))
    fields += field("Email address", "email", value=draft.get("email", ""), type_="email")
    fields += field("Assigned class", "class_name", options=CLASSES, selected=draft.get("class_name", ""))
    fields += field("Subject or responsibility", "subject", value=draft.get("subject", ""), maxlen=80)
    return form("Personal information and assignment", "teacher", fields, "Save teacher", "/school-admin/teachers/new")


def staff_roles(store, params, answer):
    assigned = {row["role"]: row["total"] for row in store.rows("SELECT role,COUNT(*) AS total FROM staff GROUP BY role")}
    access = {"Teacher": "Class attendance, lesson notes and assessment scores",
              "Accounts": "Fee balances, payments and receipts",
              "School administrator": "School administration workspace"}
    return table("Roles", ("Role", "Staff assigned", "Workspace access"), [
        (e(role), str(assigned.get(role, 0)), e(access[role])) for role in STAFF_ROLES
    ])


def staff_audit(store, params, answer):
    return audit(store, params, answer, fixed_area="Staff")


def staff_records(store, params, answer):
    try:
        end = parse_day(params.get("end"))
    except InputError:
        end = parse_day(None)
    start = end - timedelta(days=29)
    filters = '<form method="get" class="module-form">' + field(
        "Through date", "end", type_="date", value=end.isoformat(), extra=f'max="{date.today().isoformat()}"'
    ) + '<button class="button subtle">Find records</button></form>'
    rows = store.rows("""
        SELECT a.day,s.name,s.role,a.status FROM staff_attendance a JOIN staff s ON s.id=a.staff_id
        WHERE a.day BETWEEN ? AND ? ORDER BY a.day DESC,s.name
    """, (start.isoformat(), end.isoformat()))
    return '<section class="module-card">' + filters + '</section>' + table(
        "Attendance grid", ("Date", "Staff member", "Role", "Status"),
        [(e(row["day"]), e(row["name"]), e(row["role"]), badge(row["status"].title())) for row in rows],
        "No sign-in records for these dates."
    )


def verify_receipt(store, params, answer):
    code = params.get("number", "").strip().upper()
    control = '<section class="module-card"><form method="get" class="module-form">' + field(
        "Receipt number", "number", value=code, maxlen=16, extra='placeholder="SR-P0001"'
    ) + '<button class="button primary">Verify</button></form></section>'
    if not code:
        return control
    number = code.removeprefix("SR-P")
    if not code.startswith("SR-P") or not number.isascii() or not number.isdigit() or len(number) > 9:
        return control + notice("Enter a receipt number such as SR-P0001.", True)
    rows = store.rows("SELECT id,day,amount,method FROM payments WHERE id=?", (int(number),))
    if not rows:
        return control + notice("No payment matches that receipt number.", True)
    row = rows[0]
    return control + table("Verified receipt", ("Date", "Paid", "Method", "Receipt"), [
        (e(row["day"]), gh(row["amount"]), e(row["method"]), link(code, f'/school-admin/receipt?id={row["id"]}'))
    ])


def website(store, params, answer):
    settings = store.rows("SELECT * FROM school_site WHERE id=1")[0]
    fields = field("Headline", "headline", value=settings["headline"]) + field("Introduction", "intro", type_="textarea", value=settings["intro"], maxlen=600)
    fields += field("Announcement", "announcement", type_="textarea", value=settings["announcement"], maxlen=350)
    fields += field("Contact email", "email", type_="email", value=settings["email"]) + field("Contact phone", "phone", type_="tel", value=settings["phone"])
    fields += field("Visibility", "publish", options=(("no","Draft"),("yes","Published")), selected="yes" if settings["published"] else "no")
    return form("School profile", "site", fields, "Save school website") + link("View public school website", "/school")


def settings(store, params, answer):
    from school_settings import render_settings
    return render_settings(store, params)


def legacy_settings(store, params, answer):
    current = store.workspace_settings()
    profile = form("Overview display", "settings",
                   field("School display name", "display_name", value=current["display_name"], maxlen=75)
                   + field("Term shown on overview", "overview_term", options=TERMS, selected=current["overview_term"]),
                   "Save settings")
    details = """<section class="module-card"><h2>Workspace access</h2>
<p>Manage staff assignments and roles. This local demo does not manage school passwords.</p>
<div class="report-actions">""" + link("Staff and roles", "/school-admin/staff") + link("Sign-in help", "/forgot-password") + "</div></section>"
    return profile + details


def audit(store, params, answer, fixed_area=None):
    picked = params.get("category", "")
    category = fixed_area or (picked if picked in AUDIT_CATEGORIES else "")
    path = "/school-admin/staff/audit" if fixed_area else "/school-admin/audit"
    try:
        page = integer(params.get("page", "1"), "page")
    except InputError:
        page = 1
    rows, page, last, total = store.audit_page(category, page)
    filters = '<form method="get" action="/school-admin/audit" class="module-form">' + field(
        "Area", "category", options=(("", "All areas"), *[(label,label) for label in AUDIT_CATEGORIES]), selected=category
    ) + '<button type="submit" class="button subtle">Apply filter</button></form>'
    output = table("Recorded changes", ("Time (GMT)", "Area", "Change", "Record"), [
        (e(row["created_at"]), badge(row["category"]), e(row["event"]), e(row["record_ref"])) for row in rows
    ], "No activity matches this view. New changes appear here once saved.")
    def page_link(label, number):
        query = {"page": number}
        if category and not fixed_area:
            query["category"] = category
        return link(label, path + "?" + urlencode(query))
    paging = '<nav class="report-actions" aria-label="Audit log pages">'
    if page > 1:
        paging += page_link("Previous", page - 1)
    paging += f'<span>Page {page} of {last} · {total} events</span>'
    if page < last:
        paging += page_link("Next", page + 1)
    filter_section = '' if fixed_area else '<section class="module-card"><h2>Filter activity</h2>' + filters + '</section>'
    return filter_section + output + paging + "</nav>"


def calendar_link(month, day=None):
    query = {"month": month.isoformat()[:7]}
    if day:
        query["day"] = day.isoformat()
    return "/school-admin/events?" + urlencode(query)


def events(store, params, answer):
    today = date.today()
    try:
        chosen = event_date(params["day"]) if params.get("day") else today
        month = event_date(params.get("month", chosen.isoformat()[:7]) + "-01")
        if month_begin(chosen) != month:
            chosen = month
    except InputError:
        month, chosen = month_begin(today), today
    month_events = store.rows("""
        SELECT * FROM school_events WHERE active=1 AND event_day>=? AND event_day<? ORDER BY event_day,begins,id
    """, (month.isoformat(), month_begin(month,1).isoformat()))
    event_days = {row["event_day"] for row in month_events}
    cells = []
    for day in Calendar().itermonthdates(month.year, month.month):
        if day.month != month.month:
            cells.append('<span class="op-calendar-empty" aria-hidden="true"></span>')
            continue
        has_events = day.isoformat() in event_days
        day_label = day.strftime("%A, %d %B %Y") + (", has events" if has_events else "")
        cells.append(f'<a href="{e(calendar_link(month,day))}" aria-label="{e(day_label)}" '
                     f'{"aria-current=date" if day == chosen else ""} class="op-calendar-day{" has-events" if has_events else ""}">{day.day}</a>')
    headings = "".join(f"<span>{name}</span>" for name in ("Mon","Tue","Wed","Thu","Fri","Sat","Sun"))
    prior = link("Previous month", calendar_link(month_begin(month,-1))) if month > date(2000,1,1) else ""
    following = link("Next month", calendar_link(month_begin(month,1))) if month < date(2100,12,1) else ""
    calendar = f'<section class="module-card"><div class="op-calendar-title"><h2>{month.strftime("%B %Y")}</h2><div>{prior}{following}</div></div><div class="op-calendar">{headings}{"".join(cells)}</div></section>'
    daily = [
        (e(row["begins"] or "All day"), e(row["title"]), e(row["category"]), e(row["details"]),
         small_action("cancel",row["id"],"Cancel event", path=calendar_link(month,chosen)))
        for row in month_events if row["event_day"] == chosen.isoformat()
    ]
    entry = field("Event name","title",maxlen=90) + field("Date","day",type_="date",value=chosen.isoformat())
    entry += field("Start time (optional)","begins",type_="time",required=False)
    entry += field("Category","category",options=EVENT_TYPES) + field("Details","details",type_="textarea",maxlen=400,required=False)
    entry += field("Share with families","publish",options=(("no","Keep internal"),("yes","Show in family portal")))
    dates = field("Term","term",options=TERMS,selected=store.workspace_settings()["overview_term"])
    dates += field("Academic year starts in","school_year",type_="number",value=today.year,extra='min="2000" max="2099"')
    dates += field("School opens","opens",type_="date") + field("School closes","closes",type_="date")
    saved_dates = store.rows("SELECT * FROM academic_term_dates ORDER BY school_year DESC,term")
    next_events = upcoming_events(store, today)
    return calendar + table(chosen.strftime("Events on %d %B"), ("Time","Event","Category","Details","Actions"), daily, "No events on this day.") + form("Add event", "create", entry, "Add to calendar") + table("Coming up", ("Date","Time","Event"), [(e(row["event_day"]),e(row["begins"] or "All day"),e(row["title"])) for row in next_events], "No upcoming events.") + form("Term dates", "term", dates, "Save term dates") + table("Saved terms", ("Term","Academic year","Opens","Closes"), [(e(row["term"]),f'{row["school_year"]}/{row["school_year"]+1}',e(row["opens"]),e(row["closes"])) for row in saved_dates])


def staff_register(store, params, answer):
    try:
        day = parse_day(params.get("day"))
    except InputError:
        day = parse_day(None)
    choice = field("Register date", "day", type_="date", value=day.isoformat(), extra=f'max="{date.today().isoformat()}"')
    filter_form = f'<section class="module-card"><form method="get" class="module-form">{choice}<button class="button subtle">Open date</button></form></section>'
    staff_list = store.rows("""
        SELECT s.id,s.name,s.role,s.class_name,a.status FROM staff s
        LEFT JOIN staff_attendance a ON a.staff_id=s.id AND a.day=? ORDER BY s.name
    """, (day.isoformat(),))
    items = []
    for member in staff_list:
        options = field("Status","status",options=(("present","Present"),("late","Late"),("absent","Absent")),selected=member["status"] or "")
        controls = f'<form method="post" class="module-form op-inline" aria-label="Attendance for {e(member["name"])}"><input type="hidden" name="action" value="mark"><input type="hidden" name="staff_id" value="{member["id"]}"><input type="hidden" name="day" value="{day.isoformat()}">{options}<button class="button subtle">Save</button></form>'
        items.append((e(member["name"]),e(member["role"]),badge((member["status"] or "unmarked").title()),controls))
    return filter_form + table("Daily staff register", ("Staff member","Role","Attendance","Set status"), items)


def finance_summary(store, params, answer):
    data = finance_months(store, date.today())
    rows = [(e(date.fromisoformat(row["month"]+"-01").strftime("%B %Y")), gh(row["fees"]),gh(row["payroll"])) for row in data]
    members = [(row["id"],row["name"]) for row in store.rows("SELECT id,name FROM staff ORDER BY name")]
    fields = field("Staff member","staff_id",options=members) + field("Paid on","paid_on",type_="date",value=date.today().isoformat(),extra=f'max="{date.today().isoformat()}"')
    fields += amount_field("Amount already paid in GH₵") + field("Payment reference","reference",maxlen=80)
    payroll = store.rows("SELECT p.*,s.name FROM payroll_records p JOIN staff s ON s.id=p.staff_id ORDER BY p.paid_on DESC,p.id DESC LIMIT 50")
    return table("Six-month summary", ("Month","Fees received","Payroll recorded"), rows) + form("Log an existing payroll payment","payroll",fields,"Record paid amount") + table("Payroll history", ("Staff member","Paid on","Amount","Reference"), [(e(row["name"]),e(row["paid_on"]),gh(row["amount"]),e(row["reference"])) for row in payroll]) + link("Open fee ledger","/workspace#fees")


def classes(store, params, answer):
    enrolled = {row["class_name"]: row["total"] for row in store.rows(
        "SELECT class_name,COUNT(*) AS total FROM students GROUP BY class_name"
    )}
    return table("Class groups", ("Class", "Learners", "Register"), [
        (e(group), str(enrolled.get(group, 0)),
         link("Open register", "/workspace?" + urlencode({"class": group}) + "#attendance"))
        for group in CLASSES
    ])


def subjects(store, params, answer):
    return table("Subject catalogue", ("Subject",), [(e(subject),) for subject in SUBJECTS])


def parents(store, params, answer):
    return table("Guardians", ("Name", "Learner", "Class"), [
        (e(row["guardian"]), link(row["name"], f'/school-admin/learner?id={row["id"]}'), e(row["class_name"]))
        for row in store.rows("SELECT id,name,class_name,guardian FROM students ORDER BY guardian,name")
    ])


def promotion(store, params, answer):
    moves = []
    for row in store.learners():
        current = row["class_name"]
        destinations = [group for group in CLASSES if group.split()[1] > current.split()[1]]
        controls = "Highest available level"
        if destinations:
            fields = field("Next class", "class_name", options=[("", "Select a class"), *destinations])
            fields += f'<input type="hidden" name="current_class" value="{e(current)}">'
            fields += f'<input type="hidden" name="student_id" value="{row["id"]}">'
            controls = f'<form method="post" class="module-form op-inline"><input type="hidden" name="action" value="promote">{fields}<button class="button subtle">Promote</button></form>'
        moves.append((e(row["name"]), e(current), controls))
    return table("Promote learners", ("Learner", "Current class", "Next class"), moves)


RENDERERS = dict(settings=settings, audit=audit, admissions=admissions, reports=reports, **{
    "id-cards": ids, "staff-register": staff_register, "finance-summary": finance_summary, "bulk-upload": bulk_upload,
    "staff-roles": staff_roles, "staff-audit": staff_audit, "staff-records": staff_records,
    "teacher-create": teacher_create, "verify-receipt": verify_receipt,
}, billing=billing, teachers=teachers,
                 messages=messages, lessons=lessons, timetable=timetable, staff=staff, events=events, website=website,
                 classes=classes, subjects=subjects, parents=parents, promotion=promotion)


def public_school(store):
    settings = store.rows("SELECT * FROM school_site WHERE id=1 AND published=1")
    if not settings:
        return None
    school = settings[0]
    return base(school["headline"], f'<main class="school-public"><img src="/assets/nexbridge-mark.png" alt="NexBridge EduOs" width="60" height="60">'
        f'<h1>{e(school["headline"])}</h1><p>{e(school["intro"])}</p><div class="school-public-photo"></div>'
        f'<section class="module-card"><h2>From the school office</h2><p>{e(school["announcement"])}</p>'
        f'<p>Email: {e(school["email"])} · Phone: {e(school["phone"])}</p>{link("Family and learner portal","/portal-login",True)}</section></main>', noindex=False)


def portal_login(error=False, inside_admin=False):
    fields = field("Email", "email", type_="email") + field("Password", "password", type_="password", maxlen=128)
    alerts = notice("Those sign-in details did not match an active portal account." if error else "", True)
    sign_in = alerts + form("Sign in", "login", fields, "Open portal", "/portal-login")
    if inside_admin:
        return nav_page("Family & learner portal", "Sign in with a separate family, learner or teacher account.",
                        sign_in, "portal")
    return base("Portal sign-in", '<main class="portal-shell"><h1>Sunbird Ridge Academy portal</h1>'
                '<p>Use a demo family, learner or teacher account.</p>' + sign_in + '</main>')


def receipt_page(store, receipt, learner=None, back="/workspace#fees"):
    payments = store.rows("""
        SELECT p.*,s.name,s.class_name FROM payments p JOIN students s ON s.id=p.student_id
        WHERE p.id=? AND (? IS NULL OR s.id=?)
    """, (receipt, learner, learner))
    if not payments:
        return None
    payment = payments[0]
    if back == "/workspace#fees":
        code = f'SR-P{payment["id"]:04d}'
        details = (
            ("Receipt number", code), ("Learner", payment["name"]),
            ("Class", payment["class_name"]), ("Date", payment["day"]),
            ("Payment method", payment["method"]),
        )
        rows = "".join(f"<div><dt>{e(label)}</dt><dd>{e(value)}</dd></div>" for label, value in details)
        body = f"""
<header class="module-header receipt-header">
  {link("Back to fees", back)}
  <button class="button primary" type="button" data-print>Print receipt</button>
</header>
<article class="print-sheet receipt-printer" data-receipt-printer aria-label="Fee receipt">
  <div class="receipt-printer-notice"><span class="receipt-check" aria-hidden="true">&#10003;</span>
    <div><strong>Payment recorded</strong><p>Receipt {e(code)} has been issued.</p></div>
  </div>
  <div class="receipt-printer-machine" aria-hidden="true">
    <div class="receipt-machine-label"><span>EDUOS / RECEIPT PRINTER</span><i></i></div>
    <div class="receipt-machine-slot"></div>
  </div>
  <div class="receipt-paper-clip">
    <section class="receipt-paper" aria-label="Payment receipt">
      <div class="receipt-schoolmark"><img src="/assets/nexbridge-mark.png" alt="" width="42" height="42"></div>
      <p class="print-school">Sunbird Ridge Academy</p>
      <h1>Fee receipt</h1>
      <dl class="receipt-fields">{rows}</dl>
      <div class="receipt-total"><span>Amount received</span><strong>{gh(payment["amount"])}</strong></div>
      <p class="receipt-footer">Thank you. Please retain this receipt for your records.</p>
    </section>
  </div>
  <div class="receipt-printer-actions">
    <button class="button subtle" type="button" data-receipt-replay>Replay animation</button>
    <button class="button subtle" type="button" data-receipt-copy="{e(code)}">Copy receipt number</button>
  </div>
  <p class="receipt-feedback" role="status" aria-live="polite"></p>
</article>"""
        return school_workspace(
            "Fee receipt", body, "fees",
            extra_head='<link rel="stylesheet" href="/assets/school-receipt.css?v=1"><script src="/assets/school-receipt.js?v=1" defer></script>',
        )
    body = f'<main class="portal-shell"><header class="module-header">{link("Back", back)}'
    body += '<button class="button primary" type="button" data-print>Print receipt</button></header>'
    body += f'<article class="print-sheet"><p class="print-school">Sunbird Ridge Academy</p><h1>Fee receipt SR-P{payment["id"]:04d}</h1>'
    body += table("Payment details", ("Learner", "Class", "Date", "Method", "Amount received"),
                  [(e(payment["name"]), e(payment["class_name"]), e(payment["day"]), e(payment["method"]), gh(payment["amount"]))])
    return base("Fee receipt", body + "</article></main>")


def portal_home(store, role, identifier, message="", error=False, params=None):
    params = params or {}
    signout = '<form method="post" action="/portal/logout"><button class="button subtle" type="submit">Sign out</button></form>'
    alerts = notice(message, error)
    if role == "teacher":
        teacher = store.staff_member(identifier, "Teacher")
        if not teacher:
            raise InputError("This teacher account is inactive.")
        group = teacher["class_name"]
        lessons_rows = store.rows("SELECT * FROM lessons WHERE class_name=? ORDER BY id DESC", (group,))
        draft = next((row for row in lessons_rows if str(row["id"]) == params.get("edit") and row["status"] in ("Draft", "Needs changes")), None)
        body = score_form(store, "/portal", group) + lesson_form("/portal", group, draft) + timetable_table(store, group)
        body += table("Class lesson notes", ("Topic","Week","Review","Actions"), [
            (e(r["topic"]), str(r["week"]), badge(r["status"]), link("Edit", f'?edit={r["id"]}') if r["status"] in ("Draft","Needs changes") else "")
            for r in lessons_rows
        ])
        return base("Teacher portal", f'<main class="portal-shell"><header class="module-header"><div><h1>Teacher portal</h1><p>{e(teacher["name"])} · {e(group)}</p></div>{signout}</header>{alerts}{link("Attendance and offline tools","/offline-tools.html?from=portal")}{body}</main>')
    if role == "accounts":
        member = store.staff_member(identifier, "Accounts")
        if not member:
            raise InputError("This accounts role is inactive.")
        snapshot = store.snapshot()
        owing = [row for row in snapshot["students"] if row["term_fee"] > row["paid"]]
        options = [(row["id"], f'{row["name"]} · {gh(row["term_fee"] - row["paid"])} due') for row in owing]
        fields = f'<input type="hidden" name="reference" value="{uuid4()}">' + field("Learner", "student_id", options=options) + amount_field()
        fields += field("Method", "method", options=snapshot["payment_methods"]) + field("Date", "day", type_="date", value=date.today().isoformat())
        content = form("Record a payment", "record", fields, "Save payment", "/portal") if options else notice("No outstanding balances.")
        content += table("Latest payments", ("Learner", "Date", "Method", "Amount", "Receipt"),
                         [(e(row["name"]), e(row["day"]), e(row["method"]), gh(row["amount"]), link("Receipt", f'/portal/receipt?id={row["id"]}')) for row in snapshot["payments"]])
        return base("Accounts portal", f'<main class="portal-shell"><header class="module-header"><div><h1>Accounts portal</h1><p>{e(member["name"])}</p></div>{signout}</header>{alerts}{content}</main>')
    student_rows = store.rows("SELECT * FROM students WHERE id=?", (identifier,))
    if not student_rows:
        raise InputError("The linked learner could not be found.")
    student = student_rows[0]
    report_rows = store.rows("""
        SELECT r.term,r.teacher_note,r.head_note,g.subject,g.class_score+g.exam_score AS total
        FROM reports r JOIN scores g ON g.student_id=r.student_id AND g.term=r.term
        WHERE r.student_id=? AND r.published=1 ORDER BY r.term,g.subject
    """, (identifier,))
    attendance = store.rows("SELECT day,status FROM attendance WHERE student_id=? ORDER BY day DESC LIMIT 15", (identifier,))
    payments = store.rows("SELECT id,day,amount,method FROM payments WHERE student_id=? ORDER BY id DESC", (identifier,))
    posts = store.rows("SELECT title,body,published_on FROM notices WHERE class_name IN ('',?) ORDER BY id DESC", (student["class_name"],))
    due = max(0, student["term_fee"] - sum(row["amount"] for row in payments))
    result = table("Published results", ("Term","Subject","Score","Teacher comment","Head teacher comment"),
        [(e(row["term"]),e(row["subject"]),str(row["total"]),e(row["teacher_note"]),e(row["head_note"])) for row in report_rows],
        "No term reports have been published.")
    result += table("Recent attendance", ("Date","Status"), [(e(row["day"]),badge(row["status"].title())) for row in attendance])
    result += timetable_table(store, student["class_name"])
    result += table(f"Fee balance · {gh(due)}", ("Date","Method","Paid","Receipt"),[
        (e(row["day"]),e(row["method"]),gh(row["amount"]),link("Receipt", f'/portal/receipt?id={row["id"]}')) for row in payments])
    if role == "family" and due:
        if available()["paystack"]:
            result += form("Pay fees online", "checkout", amount_field(), "Continue to Paystack", "/portal")
        else:
            result += '<p class="notice">Online checkout is available once the school connects Paystack.</p>'
    result += table("School updates", ("Notice","Message","Date"), [(e(row["title"]),e(row["body"]),e(row["published_on"])) for row in posts])
    shared_events = store.rows("""
        SELECT event_day,begins,title,details FROM school_events
        WHERE active=1 AND published=1 AND event_day>=?
        ORDER BY event_day,begins,id LIMIT 8
    """, (date.today().isoformat(),))
    result += table("School calendar", ("Date","Time","Event","Details"), [
        (e(row["event_day"]),e(row["begins"] or "All day"),e(row["title"]),e(row["details"]))
        for row in shared_events
    ], "No upcoming events have been shared.")
    return base("School portal", f'<main class="portal-shell"><header class="module-header"><div><h1>{e(student["name"])}</h1><p>{e(student["class_name"])} · {e(role.title())} portal</p></div>{signout}</header>{alerts}{result}</main>')
