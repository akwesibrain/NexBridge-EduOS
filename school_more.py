"""Local demonstration of the additional School Admin workflows."""
from contextlib import closing
from datetime import date
from sqlite3 import IntegrityError
from school_admin import CLASSES, InputError, required_text, money_in_pesewas, require_learner
from school_operations import event_date, positive_id

MODULES = {
 "student-logins":("Student logins","Review learner portal access by class."),
 "pickup":("Pickup & drop-off","Review daily arrivals and record manual, verified handovers."),
 "bus":("School bus","Manage routes, riders and the daily boarding register."),
 "completed":("Alumni","Review completed-school records by graduation year."),
 "secretaries":("Secretaries","Maintain office staff access requests."),
 "finance-admins":("Finance admins","Prepare access for bursars and accountants."),
 "accounts":("Accounts","Track money received, recorded expenses and payroll."),
 "books":("Books","Manage textbook stock and counter sales."),
 "stock":("Stock & items","Maintain the school store and its available quantities."),
 "canteen":("Canteen","Manage the menu and sample pupil wallet transactions."),
 "payroll":("Payroll","Prepare and review monthly salary runs."),
 "payroll-summary":("Payroll summary","Review recorded salary payments."),
 "petty-cash":("Petty cash","Track funds allocated and recorded small purchases."),
 "leaves":("Leaves","Review recorded staff leave requests."),
 "announcements":("Notice board","Publish updates to the local family portal."),
 "notifications":("Staff alerts","Prepare and review local staff alerts."),
 "buy-sms":("SMS","Review messaging availability and delivery history."),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS extension_expenses(id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL, day TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0));
CREATE TABLE IF NOT EXISTS extension_items(id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, price INTEGER NOT NULL CHECK(price>0), quantity INTEGER NOT NULL CHECK(quantity>=0), UNIQUE(name,kind));
CREATE TABLE IF NOT EXISTS extension_sales(id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES extension_items(id), student_id INTEGER NOT NULL REFERENCES students(id), day TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0), amount INTEGER NOT NULL CHECK(amount>0));
CREATE TABLE IF NOT EXISTS extension_wallets(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), day TEXT NOT NULL, delta INTEGER NOT NULL, description TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS extension_petty(id INTEGER PRIMARY KEY, day TEXT NOT NULL, description TEXT NOT NULL, delta INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS extension_payruns(id INTEGER PRIMARY KEY, period TEXT NOT NULL UNIQUE, status TEXT NOT NULL DEFAULT 'Draft');
CREATE TABLE IF NOT EXISTS extension_paylines(id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES extension_payruns(id), staff_id INTEGER NOT NULL REFERENCES staff(id), amount INTEGER NOT NULL CHECK(amount>0), UNIQUE(run_id,staff_id));
CREATE TABLE IF NOT EXISTS extension_leaves(id INTEGER PRIMARY KEY, staff_id INTEGER NOT NULL REFERENCES staff(id), start TEXT NOT NULL, end TEXT NOT NULL, reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending');
CREATE TABLE IF NOT EXISTS extension_bus_routes(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, stops TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS extension_riders(student_id INTEGER PRIMARY KEY REFERENCES students(id), route_id INTEGER NOT NULL REFERENCES extension_bus_routes(id), stop TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS extension_bus_log(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), day TEXT NOT NULL, run TEXT NOT NULL, state TEXT NOT NULL, UNIQUE(student_id,day,run,state));
CREATE TABLE IF NOT EXISTS extension_gate(id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), day TEXT NOT NULL, state TEXT NOT NULL, guardian TEXT NOT NULL, UNIQUE(student_id,day,state));
CREATE TABLE IF NOT EXISTS extension_alumni(student_id INTEGER PRIMARY KEY REFERENCES students(id), year INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS extension_access(id INTEGER PRIMARY KEY, role TEXT NOT NULL, name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT NOT NULL, UNIQUE(role,email));
CREATE TABLE IF NOT EXISTS extension_logins(student_id INTEGER PRIMARY KEY REFERENCES students(id), state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS extension_alerts(id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL, day TEXT NOT NULL);
"""
def choice(raw,options):
    if raw not in options: raise InputError("Choose a valid option.")
    return raw
def money(raw):
    amount=money_in_pesewas(raw)
    if amount<=0: raise InputError("Enter an amount above zero.")
    return amount
def count(raw, maximum=10000):
    n=positive_id(raw)
    if n>maximum: raise InputError("Quantity is too large.")
    return n
def text(p,key,label=None,limit=100):
    return required_text(p.get(key),label or key,limit)
def day(p,key="day"):
    return event_date(p.get(key)).isoformat()
def one(db,sql,args=()):
    r=db.execute(sql,args).fetchone()
    if not r: raise InputError("That record is unavailable.")
    return r
def total(db,sql,args=()):
    return db.execute(sql,args).fetchone()[0] or 0

def write(store,module,p):
    a=p.get("action")
    if module=="announcements" and a=="notice":
        return store.add_notice(p)
    store.initialise()
    try:
        with closing(store.connection()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if module=="accounts" and a=="expense":
                db.execute("INSERT INTO extension_expenses(title,category,day,amount) VALUES (?,?,?,?)",(text(p,"title"),choice(p.get("category"),("Supplies","Utilities","Repairs","Transport","Other")),day(p),money(p.get("amount"))))
            elif module in ("stock","books","canteen") and a=="item":
                kind={"books":"Book","canteen":"Canteen"}.get(module,"Store")
                db.execute("INSERT INTO extension_items(name,kind,price,quantity) VALUES (?,?,?,?)",(text(p,"name"),kind,money(p.get("price")),count(p.get("quantity"))))
            elif module in ("stock","books","canteen") and a=="restock":
                item=positive_id(p.get("item"))
                kind={"books":"Book","canteen":"Canteen"}.get(module,"Store")
                if not db.execute("UPDATE extension_items SET quantity=quantity+? WHERE id=? AND kind=?",(count(p.get("quantity")),item,kind)).rowcount: raise InputError("Item unavailable.")
            elif module in ("stock","books","canteen") and a=="sale":
                kind={"books":"Book","canteen":"Canteen"}.get(module,"Store")
                student=positive_id(p.get("student_id")); require_learner(db,student)
                item=one(db,"SELECT * FROM extension_items WHERE id=? AND kind=?",(positive_id(p.get("item")),kind))
                quantity=count(p.get("quantity")); amount=item["price"]*quantity
                if item["quantity"]<quantity: raise InputError("Not enough stock.")
                today=day(p)
                if module=="canteen":
                    if total(db,"SELECT SUM(delta) FROM extension_wallets WHERE student_id=?",(student,))<amount: raise InputError("Insufficient demo wallet balance.")
                    db.execute("INSERT INTO extension_wallets(student_id,day,delta,description) VALUES (?,?,?,?)",(student,today,-amount,item["name"]))
                db.execute("UPDATE extension_items SET quantity=quantity-? WHERE id=?",(quantity,item["id"]))
                db.execute("INSERT INTO extension_sales(item_id,student_id,day,quantity,amount) VALUES (?,?,?,?,?)",(item["id"],student,today,quantity,amount))
            elif module=="canteen" and a=="top-up":
                student=positive_id(p.get("student_id")); require_learner(db,student)
                db.execute("INSERT INTO extension_wallets(student_id,day,delta,description) VALUES (?,?,?,'Recorded cash top-up')",(student,day(p),money(p.get("amount"))))
            elif module=="petty-cash" and a in ("fund","expense"):
                amount=money(p.get("amount"))
                if a=="expense":
                    if total(db,"SELECT SUM(delta) FROM extension_petty")<amount: raise InputError("Insufficient petty cash.")
                    amount=-amount
                db.execute("INSERT INTO extension_petty(day,description,delta) VALUES (?,?,?)",(day(p),text(p,"description"),amount))
            elif module=="payroll" and a=="run":
                period=text(p,"period",limit=7)
                event_date(period+"-01")
                db.execute("INSERT INTO extension_payruns(period) VALUES (?)",(period,))
            elif module=="payroll" and a=="line":
                run=positive_id(p.get("run")); staff=positive_id(p.get("staff"))
                one(db,"SELECT id FROM extension_payruns WHERE id=? AND status='Draft'",(run,))
                one(db,"SELECT id FROM staff WHERE id=?",(staff,))
                db.execute("INSERT INTO extension_paylines(run_id,staff_id,amount) VALUES (?,?,?) ON CONFLICT(run_id,staff_id) DO UPDATE SET amount=excluded.amount",(run,staff,money(p.get("amount"))))
            elif module=="payroll" and a in ("approve","paid"):
                run=positive_id(p.get("id")); before="Draft" if a=="approve" else "Approved"
                one(db,"SELECT id FROM extension_payruns WHERE id=? AND status=?",(run,before))
                lines=db.execute("SELECT * FROM extension_paylines WHERE run_id=?",(run,)).fetchall()
                if not lines: raise InputError("Add at least one salary amount.")
                if a=="paid":
                    for item in lines:
                        db.execute("INSERT INTO payroll_records(staff_id,paid_on,amount,reference) VALUES (?,?,?,?)",(item["staff_id"],date.today().isoformat(),item["amount"],f"DEMO-RUN-{run}-{item['staff_id']}"))
                db.execute("UPDATE extension_payruns SET status=? WHERE id=?",("Approved" if a=="approve" else "Recorded paid",run))
            elif module=="leaves" and a=="request":
                staff=positive_id(p.get("staff")); one(db,"SELECT id FROM staff WHERE id=?",(staff,))
                start,end=day(p,"start"),day(p,"end")
                if end<start: raise InputError("End date must follow start date.")
                db.execute("INSERT INTO extension_leaves(staff_id,start,end,reason) VALUES (?,?,?,?)",(staff,start,end,text(p,"reason",limit=300)))
            elif module=="leaves" and a in ("approve","reject"):
                if not db.execute("UPDATE extension_leaves SET status=? WHERE id=? AND status='Pending'",("Approved" if a=="approve" else "Rejected",positive_id(p.get("id")))).rowcount: raise InputError("This request is no longer pending.")
            elif module=="bus" and a=="route":
                db.execute("INSERT INTO extension_bus_routes(name,stops) VALUES (?,?)",(text(p,"name"),text(p,"stops",limit=400)))
            elif module=="bus" and a=="rider":
                student=positive_id(p.get("student_id")); require_learner(db,student)
                route=positive_id(p.get("route")); one(db,"SELECT id FROM extension_bus_routes WHERE id=?",(route,))
                db.execute("INSERT INTO extension_riders VALUES (?,?,?) ON CONFLICT(student_id) DO UPDATE SET route_id=excluded.route_id,stop=excluded.stop",(student,route,text(p,"stop")))
            elif module=="bus" and a=="mark":
                student=positive_id(p.get("student_id")); one(db,"SELECT student_id FROM extension_riders WHERE student_id=?",(student,))
                run=choice(p.get("run"),("Morning","Afternoon")); state=choice(p.get("state"),("Boarded","Alighted")); today=day(p)
                if state=="Alighted": one(db,"SELECT id FROM extension_bus_log WHERE student_id=? AND day=? AND run=? AND state='Boarded'",(student,today,run))
                db.execute("INSERT INTO extension_bus_log(student_id,day,run,state) VALUES (?,?,?,?)",(student,today,run,state))
            elif module=="pickup" and a in ("arrive","collect"):
                student=positive_id(p.get("student_id")); today=day(p)
                record=one(db,"SELECT guardian FROM students WHERE id=?",(student,))
                if a=="collect":
                    one(db,"SELECT id FROM extension_gate WHERE student_id=? AND day=? AND state='Arrived'",(student,today))
                    if p.get("verified")!="yes": raise InputError("Confirm manual guardian verification in this sample workflow.")
                db.execute("INSERT INTO extension_gate(student_id,day,state,guardian) VALUES (?,?,?,?)",(student,today,"Arrived" if a=="arrive" else "Collected",record["guardian"] if a=="collect" else ""))
            elif module=="completed" and a=="record":
                student=positive_id(p.get("student_id")); require_learner(db,student)
                year=positive_id(p.get("year"))
                if not 2000<=year<=2100: raise InputError("Enter a graduation year between 2000 and 2100.")
                db.execute("INSERT INTO extension_alumni VALUES (?,?)",(student,year))
            elif module in ("secretaries","finance-admins") and a=="draft":
                role="Secretary" if module=="secretaries" else "Finance admin"
                db.execute("INSERT INTO extension_access(role,name,phone,email) VALUES (?,?,?,?)",(role,text(p,"name"),text(p,"phone"),text(p,"email",limit=160)))
            elif module=="student-logins" and a=="plan":
                group=choice(p.get("class_name"),CLASSES)
                db.execute("INSERT OR IGNORE INTO extension_logins(student_id,state) SELECT id,'Provisioning draft' FROM students WHERE class_name=?",(group,))
            elif module=="notifications" and a=="alert":
                db.execute("INSERT INTO extension_alerts(title,body,day) VALUES (?,?,?)",(text(p,"title"),text(p,"body",limit=1000),date.today().isoformat()))
            else:
                raise InputError("Choose an available local demo action.")
            category=("Finance" if module in ("accounts","books","stock","canteen","petty-cash","payroll") else "Staff" if module in ("leaves","secretaries","finance-admins") else "Communication" if module=="notifications" else "Learners")
            db.execute("INSERT INTO audit_log(category,event,record_ref) VALUES (?,?,?)",(category,"Demo record updated",module))
    except IntegrityError:
        raise InputError("This record already exists or conflicts with another entry.") from None

def render(store,module,params):
    from school_pages import e,field,form,link,table,badge,small_action,amount_field,option_learners,gh
    def rows(sql,args=()): return store.rows(sql,args)
    def f(label,name,**kwargs): return field(label,name,**kwargs)
    def datefield(label="Date",name="day"): return f(label,name,type_="date",value=date.today().isoformat())
    def learners(): return f("Learner","student_id",options=option_learners(store))
    def staff(): return [(r["id"],r["name"]) for r in rows("SELECT id,name FROM staff ORDER BY name")]
    def opts(records,key="name"): return [(r["id"],r[key]) for r in records]
    def text_table(title,headers,data,keys): return table(title,headers,[tuple(e(r[k]) for k in keys) for r in data])
    def info(title,body): return f'<section class="module-card"><h2>{e(title)}</h2>{body}</section>'
    def stats(items): return '<div class="extension-stats">'+''.join(f'<section class="module-card"><small>{e(label)}</small><h2>{e(value)}</h2></section>' for label,value in items)+'</div>'
    demo='<p class="notice">Local demo with sample data. No money, credentials, notifications or real-world actions are transmitted.</p>'
    if module=="accounts":
        year=str(date.today().year)
        selected=params.get("year",year)
        if not selected.isdigit() or not 2000<=int(selected)<=2100: selected=year
        fees=rows("SELECT COALESCE(SUM(amount),0) total FROM payments WHERE substr(day,1,4)=?",(selected,))[0]["total"]
        sales=rows("SELECT COALESCE(SUM(amount),0) total FROM extension_sales WHERE substr(day,1,4)=?",(selected,))[0]["total"]
        pay=rows("SELECT COALESCE(SUM(amount),0) total FROM payroll_records WHERE substr(paid_on,1,4)=?",(selected,))[0]["total"]
        expenses=rows("SELECT * FROM extension_expenses WHERE substr(day,1,4)=? ORDER BY day DESC,id DESC",(selected,))
        petty=rows("SELECT COALESCE(SUM(-delta),0) total FROM extension_petty WHERE delta<0 AND substr(day,1,4)=?",(selected,))[0]["total"]
        out=pay+sum(r["amount"] for r in expenses)+petty
        body=stats((("Money in",gh(fees+sales)),("Money out",gh(out)),("Balance",gh(fees+sales-out))))+info("Year",f'<form method="get" class="module-form">{f("Year","year",type_="number",value=selected)}<button class="button subtle">View year</button></form>')+form("Record expense","expense",f("Description","title")+f("Category","category",options=("Supplies","Utilities","Repairs","Transport","Other"))+datefield()+amount_field(),"Record expense")
        body+=table("Expenses",("Date","Description","Category","Amount"),[(e(r["day"]),e(r["title"]),e(r["category"]),gh(r["amount"])) for r in expenses])+link("Payroll summary","/school-admin/payroll-summary")+link("Petty cash","/school-admin/petty-cash")
    elif module in ("stock","books","canteen"):
        kind={"books":"Book","canteen":"Canteen"}.get(module,"Store")
        items=rows("SELECT * FROM extension_items WHERE kind=? ORDER BY name",(kind,))
        sales=rows("SELECT s.*,i.name item_name,l.name learner FROM extension_sales s JOIN extension_items i ON i.id=s.item_id JOIN students l ON l.id=s.student_id WHERE i.kind=? ORDER BY s.id DESC",(kind,))
        body=stats((("Items",len(items)),("Units available",sum(r["quantity"] for r in items)),("Recorded sales",gh(sum(r["amount"] for r in sales)))))+form("Add menu item" if module=="canteen" else "Add item","item",f("Item name","name")+amount_field("Unit price","price")+f("Quantity","quantity",type_="number",extra='min="1" max="10000"'),"Add item")
        body+=table("Inventory",("Item","Unit price","In stock"),[(e(r["name"]),gh(r["price"]),e(r["quantity"])) for r in items])
        if items:
            select=f("Item","item",options=opts(items))
            quantity=f("Quantity","quantity",type_="number",extra='min="1"')
            body+=form("Restock","restock",select+quantity,"Add stock")+form("Record demo sale","sale",learners()+select+quantity+datefield(),"Record sale")
        if module=="canteen":
            wallets=rows("SELECT l.name,SUM(w.delta) balance FROM extension_wallets w JOIN students l ON l.id=w.student_id GROUP BY w.student_id")
            body+=form("Record cash top-up","top-up",learners()+amount_field()+datefield(),"Record sample top-up")+table("Wallets",("Pupil","Balance"),[(e(r["name"]),gh(r["balance"])) for r in wallets])
        body+=table("Sales history",("Date","Student","Item","Quantity","Amount"),[(e(r["day"]),e(r["learner"]),e(r["item_name"]),e(r["quantity"]),gh(r["amount"])) for r in sales])
    elif module=="petty-cash":
        entries=rows("SELECT * FROM extension_petty ORDER BY id DESC")
        fields=datefield()+f("Description","description")+amount_field()
        body=stats((("Cash available",gh(sum(r["delta"] for r in entries))),))+form("Allocate petty cash","fund",fields,"Record funds")+form("Record a purchase","expense",fields,"Record purchase")+table("Transactions",("Date","Description","Amount"),[(e(r["day"]),e(r["description"]),gh(r["delta"])) for r in entries])
    elif module=="payroll":
        runs=rows("SELECT * FROM extension_payruns ORDER BY period DESC")
        lines=rows("SELECT p.*,r.period,r.status,s.name FROM extension_paylines p JOIN extension_payruns r ON r.id=p.run_id JOIN staff s ON s.id=p.staff_id ORDER BY r.period DESC,s.name")
        body=stats((("Payruns",len(runs)),("Awaiting approval",sum(r["status"]=="Draft" for r in runs)),("Completed",sum(r["status"]=="Recorded paid" for r in runs))))+link("Summary","/school-admin/payroll-summary")+link("Leaves","/school-admin/leaves")+info("PAYE and SSNIT","<p>Tax calculations require a validated payroll engine. Enter reviewed manual amounts for this demo; no salary transfer is performed.</p>")+form("New payrun","run",f("Month","period",type_="month",value=date.today().isoformat()[:7]),"Create draft")
        body+=table("All payruns",("Month","Status","Actions"),[(e(r["period"]),badge(r["status"]),small_action("approve",r["id"],"Approve draft") if r["status"]=="Draft" else small_action("paid",r["id"],"Record as paid") if r["status"]=="Approved" else "") for r in runs])
        drafts=[r for r in runs if r["status"]=="Draft"]
        if drafts: body+=form("Add salary line","line",f("Payrun","run",options=opts(drafts,"period"))+f("Staff member","staff",options=staff())+amount_field("Reviewed salary amount"),"Save line")
        body+=table("Salary lines",("Month","Staff","Amount","State"),[(e(r["period"]),e(r["name"]),gh(r["amount"]),badge(r["status"])) for r in lines])
    elif module=="payroll-summary":
        data=rows("SELECT p.*,s.name FROM payroll_records p JOIN staff s ON s.id=p.staff_id ORDER BY p.paid_on DESC")
        body=stats((("Paid recorded",gh(sum(r["amount"] for r in data))),))+table("Payment history",("Staff","Date","Reference","Amount"),[(e(r["name"]),e(r["paid_on"]),e(r["reference"]),gh(r["amount"])) for r in data])+link("Back to payroll","/school-admin/payroll")
    elif module=="leaves":
        entries=rows("SELECT l.*,s.name FROM extension_leaves l JOIN staff s ON s.id=l.staff_id ORDER BY l.id DESC")
        body=stats(tuple((status,sum(r["status"]==status for r in entries)) for status in ("Pending","Approved","Rejected")))+form("Prepare a sample leave request","request",f("Staff member","staff",options=staff())+datefield("Start","start")+datefield("End","end")+f("Reason","reason",type_="textarea"),"Save request")+table("Requests",("Staff","Start","End","Reason","Status","Actions"),[(e(r["name"]),e(r["start"]),e(r["end"]),e(r["reason"]),badge(r["status"]),small_action("approve",r["id"],"Approve")+small_action("reject",r["id"],"Reject") if r["status"]=="Pending" else "") for r in entries])
    elif module=="pickup":
        entries=rows("SELECT g.*,s.name FROM extension_gate g JOIN students s ON s.id=g.student_id WHERE day=? ORDER BY g.id DESC",(date.today().isoformat(),))
        arrived=sum(r["state"]=="Arrived" for r in entries); collected=sum(r["state"]=="Collected" for r in entries)
        body=stats((("Arrived today",arrived),("Still at school",arrived-collected),("Collected",collected)))+info("Pickup code","<p>Parent-generated six-digit codes are unavailable until the parent authorization service is connected. Never rely on this demo to release a child.</p><input placeholder='000000' disabled aria-label='Pickup code'><button class='button subtle' disabled>Check code</button>")+form("Mark sample arrival","arrive",learners()+datefield(),"Record arrival")+form("Record sample handover","collect",learners()+datefield()+'<label><input type="checkbox" name="verified" value="yes" required> Registered guardian verified manually (simulation)</label>',"Record handover")+text_table("Latest at the gate",("Pupil","Day","Status","Guardian"),entries,("name","day","state","guardian"))
    elif module=="bus":
        routes=rows("SELECT * FROM extension_bus_routes ORDER BY name")
        riders=rows("SELECT r.*,l.name learner,b.name route FROM extension_riders r JOIN students l ON l.id=r.student_id JOIN extension_bus_routes b ON b.id=r.route_id ORDER BY l.name")
        logs=rows("SELECT b.*,s.name FROM extension_bus_log b JOIN students s ON s.id=b.student_id ORDER BY b.id DESC")
        body=form("Routes & stops","route",f("Route name","name")+f("Stops","stops",type_="textarea"),"Add route")+text_table("Routes",("Route","Stops"),routes,("name","stops"))
        if routes: body+=form("Assign rider","rider",learners()+f("Route","route",options=opts(routes))+f("Bus stop","stop"),"Save rider")
        body+=text_table("Riders",("Pupil","Route","Stop"),riders,("learner","route","stop"))
        if riders: body+=form("Register sample boarding","mark",f("Pupil","student_id",options=[(r["student_id"],r["learner"]) for r in riders])+datefield()+f("Run","run",options=("Morning","Afternoon"))+f("Status","state",options=("Boarded","Alighted")),"Record journey")
        body+=text_table("Bus register",("Pupil","Date","Run","Status"),logs,("name","day","run","state"))
    elif module=="completed":
        alumni=rows("SELECT a.*,s.name,s.class_name FROM extension_alumni a JOIN students s ON s.id=a.student_id ORDER BY a.year DESC,s.name")
        body=stats((("Alumni records",len(alumni)),("Latest year",max([r["year"] for r in alumni],default="—"))))+info("Completion records","<p>Record a sample graduation. This does not remove anyone from the current class roster; production promotion and enrolment status must be integrated.</p>")+form("Record completion","record",learners()+f("Graduation year","year",type_="number",value=date.today().year),"Save record")+text_table("Alumni",("Name","Class","Year"),alumni,("name","class_name","year"))
    elif module in ("secretaries","finance-admins"):
        role="Secretary" if module=="secretaries" else "Finance admin"
        entries=rows("SELECT * FROM extension_access WHERE role=? ORDER BY name",(role,))
        body=stats((("Access requests",len(entries)),))+info("Provisioning","<p>Access requests are drafts only. Real account creation and permissions require an identity service.</p>")+form("Add "+role.lower()+" request","draft",f("Full name","name")+f("Phone","phone",type_="tel")+f("Email","email",type_="email"),"Save access draft")+text_table("Requested accounts",("Name","Phone","Email"),entries,("name","phone","email"))
        if module=="finance-admins": body+=link("Review roles and permissions","/school-admin/staff/roles")
    elif module=="student-logins":
        entries=rows("SELECT s.name,s.class_name,COALESCE(l.state,'Not provisioned') state FROM students s LEFT JOIN extension_logins l ON l.student_id=s.id ORDER BY s.class_name,s.name")
        body=info("Learner credentials","<p>Prepare login provisioning by class. Demo login accounts are fixed; no production usernames or passwords are generated here.</p>")+form("Prepare class logins","plan",f("Class","class_name",options=CLASSES),"Create provisioning draft")+text_table("Class access",("Learner","Class","Access status"),entries,("name","class_name","state"))
    elif module=="notifications":
        body=form("Prepare staff alert","alert",f("Title","title")+f("Message","body",type_="textarea",maxlen=1000),"Save local alert")+text_table("Staff alerts",("Title","Message","Date"),rows("SELECT * FROM extension_alerts ORDER BY id DESC"),("title","body","day"))
    elif module=="buy-sms":
        body=info("SMS credits","<p>Balance and purchases require the school SMS provider. No credit purchase is available in the sample workspace.</p>")+text_table("Delivery history",("Date","Subject","Status"),rows("SELECT submitted_on,subject,state FROM deliveries WHERE channel='sms' ORDER BY id DESC"),("submitted_on","subject","state"))+link("Messages","/school-admin/messages")
    elif module=="announcements":
        body=form("Publish local notice","notice",f("Title","title")+f("Audience","class_name",options=(("","All classes"),*[(c,c) for c in CLASSES]))+f("Message","body",type_="textarea",maxlen=2000),"Publish notice")+text_table("Published notices",("Title","Message","Date"),rows("SELECT * FROM notices ORDER BY id DESC"),("title","body","published_on"))
    else:
        raise InputError("Unknown module.")
    return demo+body
