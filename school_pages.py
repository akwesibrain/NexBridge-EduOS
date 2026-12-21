from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from school_admin import CLASSES, InputError
from school_platform import AUDIT_CATEGORIES, SUBJECTS, TERMS, WEEKDAYS, STAFF_ROLES, integer
from school_providers import available


MODULES = {
    "admissions": ("Admissions", "Manage enquiries and enrol learners in a class."),
    "reports": ("Scores and reports", "Enter assessments, publish results and print term reports."),
    "id-cards": ("Learner ID cards", "Print learner cards and record a check-in from a scanner."),
    "billing": ("Class billing", "Raise a bill for every learner in a class."),
    "messages": ("School updates", "Publish notices to the family portal and send individual messages."),
    "lessons": ("Lesson planning", "Draft lesson notes and manage the review process."),
    "timetable": ("Timetable", "Publish a weekly class schedule."),
    "staff": ("Staff and roles", "Maintain staff assignments and the demo teacher’s access."),
    "settings": ("Settings", "Manage this school workspace and its overview."),
    "audit": ("Audit logs", "Review recorded changes to school data. Events begin when logging is enabled."),
    "website": ("School website", "Edit and publish the public school profile."),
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
<link rel="stylesheet" href="/fonts/fonts.css"><link rel="stylesheet" href="/assets/school-admin.css?v=finance1">
<link rel="stylesheet" href="/assets/school-modules.css"><script src="/assets/school-modules.js?v=finance1" defer></script>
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
        "billing": "/workspace#fees",
        "fees": "/workspace#fees",
        "portal": "/portal-login",
        "offline": "/workspace#attendance",
        "learner": "/workspace#learners",
        "id-cards": "/workspace#learners",
        "lessons": "/school-admin/timetable",
        "result-review": "/school-admin/reports",
        "reconciliation": "/workspace#fees",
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
<link rel="stylesheet" href="/fonts/fonts.css"><link rel="stylesheet" href="/assets/school-admin.css?v=finance1">
<link rel="stylesheet" href="/assets/school-modules.css"><link rel="stylesheet" href="/assets/school-v18.css?v=office1">
<script src="/assets/school-shell.js?v=office1" defer></script><script src="/assets/school-modules.js?v=shared1" defer></script>
{extra_head}</head><body class="eduos-v18 school-feature">{frame}
<div class="feature-content">{content}</div></div></main></div></body></html>"""


def nav_page(title, intro, contents, active="", message="", error=False):
    heading = f'<header class="page-heading"><div><h1>{e(title)}</h1><p>{e(intro)}</p></div></header>'
    return school_workspace(title, heading + notice(message, error) + contents, active)


def admin_offline_page():
    template = (Path(__file__).parent / "site" / "offline-tools.html").read_text(encoding="utf-8")
    content = template.split('<main class="portal-shell">', 1)[1].split("</main>", 1)[0]
    content = content.replace('class="module-header"', 'class="page-heading"', 1).replace(
        '<a class="button subtle" href="/workspace">School dashboard</a>', '')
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
    content = RENDERERS[key](store, params, answer)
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


def score_form(store, path="", class_name=None):
    scores = field("Learner", "student_id", options=option_learners(store, class_name))
    scores += field("Term", "term", options=TERMS, selected="Term 2") + field("Subject", "subject", options=SUBJECTS)
    scores += field("Class score out of 50", "class_score", type_="number", extra='min="0" max="50" step="1"')
    scores += field("Exam score out of 50", "exam_score", type_="number", extra='min="0" max="50" step="1"')
    return form("Record a score", "score", scores, "Save score", path)


def reports(store, params, answer):
    options = option_learners(store)
    selected = params.get("student", str(options[0][0]) if options else "")
    term = params.get("term", "Term 2")
    layout = params.get("layout", "classic")
    if layout not in ("classic", "compact", "modern"):
        layout = "classic"
    student = next((row for row in store.learners() if str(row["id"]) == selected), None)
    if term not in TERMS:
        term = "Term 2"
    controls = field("Learner", "student", options=options, selected=selected) + field("Term", "term", options=TERMS, selected=term)
    controls += field("Print design", "layout", options=("classic", "compact", "modern"), selected=layout)
    search = f'<section class="module-card"><h2>Term report</h2><form method="get" class="module-form">{controls}<button class="button subtle">Load report</button></form></section>'
    if not student:
        return score_form(store) + search
    scores = store.report_rows(student["id"], term)
    comments = store.rows("SELECT * FROM reports WHERE student_id=? AND term=?", (student["id"], term))
    saved = comments[0] if comments else {}
    report_fields = f'<input type="hidden" name="student_id" value="{student["id"]}"><input type="hidden" name="term" value="{e(term)}">'
    report_fields += field("Teacher comment", "teacher_note", value=saved.get("teacher_note", ""), type_="textarea", maxlen=450)
    report_fields += field("Head teacher comment", "head_note", value=saved.get("head_note", ""), type_="textarea", maxlen=450)
    report_fields += field("Visibility", "publish", options=(("no", "Draft"), ("yes", "Publish to portal")), selected="yes" if saved.get("published") else "no")
    published = badge("Published to portal" if saved.get("published") else "Draft")
    vals = [(e(row["subject"]), str(row["class_score"]), str(row["exam_score"]), str(row["total"])) for row in scores]
    mean = f'{sum(row["total"] for row in scores) / len(scores):.1f}%' if scores else "—"
    peers = store.rows("""
        SELECT s.id, AVG(g.class_score + g.exam_score) AS mean FROM scores g JOIN students s ON s.id=g.student_id
        WHERE s.class_name=? AND g.term=? GROUP BY s.id
    """, (student["class_name"], term))
    rank = "—" if not scores else 1 + sum(1 for row in peers if row["mean"] > sum(g["total"] for g in scores) / len(scores))
    print_report = f'<article class="print-sheet report-{layout}"><p class="print-school">Sunbird Ridge Academy</p><h2>{e(student["name"])}</h2><p>{e(student["class_name"])} · {e(term)} · Average {mean} · Class position {rank}</p>{table("Assessment results", ("Subject", "Class", "Exam", "Total"), vals)}<p>{e(saved.get("teacher_note", ""))}</p><p>{e(saved.get("head_note", ""))}</p></article>'
    return score_form(store) + search + f'<div class="report-actions">{published}<button class="button subtle" type="button" data-print>Print report</button></div>' + print_report + form("Report comments and release", "report", report_fields, "Save report")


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


def website(store, params, answer):
    settings = store.rows("SELECT * FROM school_site WHERE id=1")[0]
    fields = field("Headline", "headline", value=settings["headline"]) + field("Introduction", "intro", type_="textarea", value=settings["intro"], maxlen=600)
    fields += field("Announcement", "announcement", type_="textarea", value=settings["announcement"], maxlen=350)
    fields += field("Contact email", "email", type_="email", value=settings["email"]) + field("Contact phone", "phone", type_="tel", value=settings["phone"])
    fields += field("Visibility", "publish", options=(("no","Draft"),("yes","Published")), selected="yes" if settings["published"] else "no")
    return form("School profile", "site", fields, "Save school website") + link("View public school website", "/school")


def settings(store, params, answer):
    current = store.workspace_settings()
    profile = form("Overview display", "settings",
                   field("School display name", "display_name", value=current["display_name"], maxlen=75)
                   + field("Term shown on overview", "overview_term", options=TERMS, selected=current["overview_term"]),
                   "Save settings")
    details = """<section class="module-card"><h2>Workspace access</h2>
<p>Manage staff assignments and roles. This local demo does not manage school passwords.</p>
<div class="report-actions">""" + link("Staff and roles", "/school-admin/staff") + link("Sign-in help", "/forgot-password") + "</div></section>"
    return profile + details


def audit(store, params, answer):
    picked = params.get("category", "")
    category = picked if picked in AUDIT_CATEGORIES else ""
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
        return link(label, "/school-admin/audit?" + urlencode({"category":category,"page":number}))
    paging = '<nav class="report-actions" aria-label="Audit log pages">'
    if page > 1:
        paging += page_link("Previous", page - 1)
    paging += f'<span>Page {page} of {last} · {total} events</span>'
    if page < last:
        paging += page_link("Next", page + 1)
    return '<section class="module-card"><h2>Filter activity</h2>' + filters + '</section>' + output + paging + "</nav>"


RENDERERS = dict(settings=settings, audit=audit, admissions=admissions, reports=reports, **{"id-cards": ids}, billing=billing,
                 messages=messages, lessons=lessons, timetable=timetable, staff=staff, website=website)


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
    body = f'<main class="portal-shell"><header class="module-header">{link("Back", back)}'
    body += '<button class="button primary" type="button" data-print>Print receipt</button></header>'
    body += f'<article class="print-sheet"><p class="print-school">Sunbird Ridge Academy</p><h1>Fee receipt SR-P{payment["id"]:04d}</h1>'
    body += table("Payment details", ("Learner", "Class", "Date", "Method", "Amount received"),
                  [(e(payment["name"]), e(payment["class_name"]), e(payment["day"]), e(payment["method"]), gh(payment["amount"]))])
    if back == "/workspace#fees":
        return school_workspace("Fee receipt", body.removeprefix('<main class="portal-shell">') + "</article>", "fees")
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
        return base("Teacher portal", f'<main class="portal-shell"><header class="module-header"><div><h1>Teacher portal</h1><p>{e(teacher["name"])} · {e(group)}</p></div>{signout}</header>{alerts}{link("Attendance and offline tools","/offline-tools.html")}{body}</main>')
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
    return base("School portal", f'<main class="portal-shell"><header class="module-header"><div><h1>{e(student["name"])}</h1><p>{e(student["class_name"])} · {e(role.title())} portal</p></div>{signout}</header>{alerts}{result}</main>')
