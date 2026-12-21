"""Local, independently implemented settings panels. No live provider actions."""
from contextlib import closing
from datetime import date
import json
import re

from school_admin import InputError, required_text

SCHEMA = """
CREATE TABLE IF NOT EXISTS school_preferences (
  panel TEXT PRIMARY KEY, values_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS support_requests (
  id INTEGER PRIMARY KEY, urgency TEXT NOT NULL, description TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""
TABS = (("profile","Profile"),("password","Password"),("school","School Info"),
        ("subscription","Subscription"),("term","Academic Term"),("reminders","Fee Reminders"),
        ("report","Report Card"),("receipt","Receipt Design"),("security","Security (2FA)"),
        ("portal","Portal Access"),("phone","Phone app"),("help","Help & support"))
RECEIPT = {"name":"","address":"","contact":"","title":"OFFICIAL RECEIPT","motto":"",
           "position":"Left","logo":"yes","watermark":"yes","opacity":"8","size":"55",
           "paper":"A5","copies":"yes","labels":"yes","scale":"100","margin":"10",
           "qr":"yes","parent":"yes","number":"yes","received":"yes","balance":"yes",
           "accent":"#1d4ed8","ink":"#111111","lines":"#d1d5db",
           "footer":"Keep your receipt as proof of payment."}
DEFAULTS = {"profile":{"name":"Admin User","email":"","phone":""},
            "school":{"address":"","phone":"","absent":"no","welcome":"no"},
            "term":{"year":f"{date.today().year}/{date.today().year+1}"},
            "reminders":{"enabled":"no"},"report":{"layout":"classic"},
            "receipt":RECEIPT,
            "portal":{f"{role}_{feature}":"no" for role in ("teacher","parent","secretary","finance") for feature in ("attendance","results","fees","notices")}}
def values(store, panel):
    rows = store.rows("SELECT values_json FROM school_preferences WHERE panel=?", (panel,))
    return {**DEFAULTS.get(panel, {}), **(json.loads(rows[0]["values_json"]) if rows else {})}

def valid_choice(value, choices):
    if value not in choices:
        raise InputError("Choose a valid option.")
    return value

def bounded(value, min_, max_):
    if not str(value).isascii() or not str(value).isdigit() or not min_ <= int(value) <= max_:
        raise InputError("Enter a value in the displayed range.")
    return str(int(value))

def save_panel(store, p):
    panel = p.get("panel")
    if panel == "help":
        urgency=valid_choice(p.get("urgency"), ("Soon","Urgent","Routine"))
        description=required_text(p.get("description"), "a description", 1000)
        store.initialise()
        with closing(store.connection()) as db, db:
            db.execute("INSERT INTO support_requests(urgency,description) VALUES (?,?)", (urgency,description))
        return panel
    if panel not in DEFAULTS:
        raise InputError("This setting requires the live service.")
    old=values(store,panel)
    new={}
    for key, current in old.items():
        raw=p.get(key,"").strip()
        if current in ("yes","no"):
            new[key]=valid_choice(raw or "no",("yes","no"))
        elif len(raw)>250:
            raise InputError("Keep each setting below 250 characters.")
        else:
            new[key]=raw
    if panel=="profile":
        required_text(new["name"],"a full name",100)
        if new["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",new["email"]):
            raise InputError("Enter a valid email address.")
    if panel=="term":
        match=re.fullmatch(r"(20\d\d)/(20\d\d)",new["year"])
        if not match or int(match[2])!=int(match[1])+1:
            raise InputError("Enter the academic year as consecutive years, e.g. 2026/2027.")
        term=valid_choice(p.get("overview_term"),("Term 1","Term 2","Term 3"))
    if panel=="school":
        name=required_text(p.get("display_name"),"a school name",75)
    if panel=="report":
        new["layout"]=valid_choice(new["layout"],("classic","compact","modern"))
    if panel=="receipt":
        if p.get("reset")=="yes":
            new=dict(RECEIPT)
        else:
            new["position"]=valid_choice(new["position"],("Left","Right"))
            new["paper"]=valid_choice(new["paper"],("A4","A5","80mm"))
            for k,a,b in (("opacity",0,35),("size",20,100),("scale",75,125),("margin",0,25)):
                new[k]=bounded(new[k],a,b)
            for k in ("accent","ink","lines"):
                if not re.fullmatch(r"#[0-9a-fA-F]{6}",new[k]): raise InputError("Choose a valid colour.")
            required_text(new["title"],"a receipt title",100)
    store.initialise()
    with closing(store.connection()) as db, db:
        if panel=="school": db.execute("UPDATE workspace_settings SET display_name=? WHERE id=1",(name,))
        if panel=="term": db.execute("UPDATE workspace_settings SET overview_term=? WHERE id=1",(term,))
        if new!=old:
            db.execute("INSERT INTO school_preferences VALUES (?,?) ON CONFLICT(panel) DO UPDATE SET values_json=excluded.values_json",(panel,json.dumps(new)))
            db.execute("INSERT INTO audit_log(category,event,record_ref) VALUES ('Settings','Configuration updated',?)",(panel,))
    return panel

def render_settings(store,params):
    from school_pages import e,field,form,link,table
    panel=params.get("tab","profile")
    if panel not in dict(TABS): panel="profile"
    v=values(store,panel)
    current=store.workspace_settings()
    nav='<nav class="setting-nav" aria-label="Settings pages">'+''.join(
        f'<a href="/school-admin/settings?tab={key}"'+(' aria-current="page"' if key==panel else '')+f'>{e(label)}</a>' for key,label in TABS)+'</nav>'
    action="/school-admin/settings?tab="+panel
    def f(label,key,**kwargs):
        return field(label,key,value=v.get(key,""),**kwargs)
    def check(label,key,help_=""):
        return f'<label class="setting-check"><input name="{e(key)}" type="checkbox" value="yes"'+(' checked' if v.get(key)=="yes" else '')+f'><span><strong>{e(label)}</strong>'+ (f'<small>{e(help_)}</small>' if help_ else '')+'</span></label>'
    def save(title,fields,label):
        return form(title,"panel",f'<input type="hidden" name="panel" value="{panel}">'+fields,label,path=action)
    def block(title,body):
        return f'<section class="module-card"><h2>{e(title)}</h2>{body}</section>'
    pending='<p class="notice">Local demo — this screen is not connected to a live service.</p>'
    if panel=="profile":
        body=save("Personal information",f("Full name","name")+f("Email address","email",type_="email",required=False)+f("Phone number","phone",type_="tel",required=False),"Save profile")
    elif panel=="password":
        body=block("Change password",pending+'<fieldset disabled>'+field("Current password","current",type_="password")+field("New password","new",type_="password")+field("Confirm new password","confirm",type_="password")+'<button class="button primary" disabled>Update password</button></fieldset><p>Live identity provider required. Existing demo credentials have not changed.</p>')
    elif panel=="school":
        body=save("School information",'<p>School details for the workspace. SMS choices are stored as draft preferences only.</p>'+field("School name","display_name",value=current["display_name"])+f("Address","address",required=False)+f("Phone","phone",required=False)+check("Text parents when a child is absent","absent","Requires a connected SMS service; avoid a duplicate message for the same child and day.")+check("Welcome a family when a child is admitted","welcome","Never send welcome messages on bulk import."),"Save school information")
    elif panel=="subscription":
        body=block("Subscription",pending+'<p>Plan, billing history and renewal status require the NexBridge billing service. No payment or subscription is initiated here.</p>')
    elif panel=="term":
        body=save("Active academic term",f'<p>Current overview term: <b>{e(current["overview_term"])}</b></p>'+f("Academic year","year")+field("Term","overview_term",options=("Term 1","Term 2","Term 3"),selected=current["overview_term"]),"Set as active term")+block("Term dates",link("Manage school opening and closing dates","/school-admin/events"))
    elif panel=="reminders":
        body=save("Fee reminders",'<p>Plan reminders for families with balances. No messages are sent by this demo.</p>'+check("Send fee reminders","enabled","The backend must stop reminders once the fee balance is paid."),"Save reminder settings")
    elif panel=="report":
        body=save("Report card design",field("Layout","layout",options=("classic","compact","modern"),selected=v["layout"]),"Save design")+block("Preview report card",link("Preview saved layout","/school-admin/reports?layout="+v["layout"]))
    elif panel=="receipt":
        def range_(label,key,lo,hi):
            return f(label,key,type_="range",extra=f'min="{lo}" max="{hi}"')
        fields='<h3>School logo</h3><p>Current EduOS logo. Custom upload requires an asset-storage service.</p><img src="/assets/nexbridge-mark.png" alt="NexBridge mark" width="56" height="56">'
        fields+='<h3>Heading</h3>'+f("School name on receipt","name",required=False)+f("Address line","address",required=False)+f("Contact line","contact",required=False)+f("Receipt title","title")+f("Sub-line (motto)","motto",required=False)
        fields+='<h3>Logo placement &amp; watermark</h3>'+field("Logo position","position",options=("Left","Right"),selected=v["position"])+check("Show logo in heading","logo")+check("Watermark","watermark")+range_("Faintness (%)","opacity",0,35)+range_("Size (% of width)","size",20,100)
        fields+='<h3>Paper &amp; copies</h3>'+field("Paper size","paper",options=("A4","A5","80mm"),selected=v["paper"])+check("Print two copies","copies")+check("Label each copy","labels")+range_("Text size (%)","scale",75,125)+range_("Margin (mm)","margin",0,25)
        fields+='<h3>Sections &amp; colour</h3>'+check("QR code","qr")+check("Parent name","parent")+check("Student number","number")+check("Received by","received")+check("Fees balance reminder","balance")
        fields+=f("Accent","accent",type_="color")+f("Text","ink",type_="color")+f("Lines","lines",type_="color")+f("Footer note","footer",required=False)
        fields+='<button class="button subtle" type="submit" name="reset" value="yes">Reset design</button>'
        def receipt(copy):
            return f'<article class="sample-receipt" data-copy="{copy}"><div class="receipt-title"><img data-show="logo" src="/assets/nexbridge-mark.png" alt="" width="35"><div><b data-receipt="name">{e(v["name"] or current["display_name"])}</b><h3 data-receipt="title">{e(v["title"])}</h3></div></div><p data-receipt="address">{e(v["address"])}</p><p data-receipt="contact">{e(v["contact"])}</p><p data-receipt="motto">{e(v["motto"])}</p><hr><b>RCP-DEMO-0001</b><p data-show="qr">QR · sample only</p><dl><dt>Student</dt><dd>Sample learner</dd><dt data-show="number">Student number</dt><dd data-show="number">NX-001</dd><dt>Class</dt><dd>Basic 4</dd><dt data-show="parent">Parent</dt><dd data-show="parent">Sample guardian</dd><dt>Method</dt><dd>Cash</dd></dl><hr><p>School books · 2 × GH₵30.00</p><strong>Amount paid · GH₵60.00</strong><p data-show="received">Received by: Demo cashier</p><p data-show="balance">Fee balance · GH₵140.00</p><p data-receipt="footer">{e(v["footer"])}</p><small data-show="labels">{e(copy)}</small></article>'
        body='<p class="notice">Design preview only. Saved designs are not applied to historical receipts; production printing requires integration.</p><div class="receipt-settings-grid">'+save("Receipt design",fields,"Save design")+'<section class="module-card receipt-preview" id="receipt-preview"><h2>Preview</h2><p>Illustrative sample, not a real transaction.</p>'+receipt("Original — school copy")+receipt("Duplicate — parent copy")+'</section></div>'
    elif panel=="security":
        body=block("Two-factor authentication",pending+'<p>Require a six-digit code from an authenticator app on each login. This demo does not enrol authenticators or alter account security.</p><button class="button subtle" disabled>Set up two-factor authentication</button>')
    elif panel=="portal":
        fields='<p>Prepare role-specific visibility preferences for backend review. Saving does not expand or revoke actual access; server-side authorization remains unchanged.</p>'
        for role in ("teacher","parent","secretary","finance"):
            fields+=f'<h3>{role.title()}</h3>'+''.join(check(feature.title(),f"{role}_{feature}") for feature in ("attendance","results","fees","notices"))
        body=save("Portal access",fields,"Save draft access preferences")
    elif panel=="phone":
        body=block("Phone app",'<h3>Home screen</h3><p>On a phone, open the live EduOS site in the browser and use Add to Home Screen when available.</p><h3>Notifications</h3>'+pending+'<button class="button subtle" disabled>Turn on notifications</button>'+link("Open offline classroom tools","/offline-tools.html"))
    else:
        rows=store.rows("SELECT * FROM support_requests ORDER BY id DESC")
        body=save("Help & support",'<p>Record a local support request. No ticket is sent to an external provider.</p>'+field("How urgent?","urgency",options=("Soon","Urgent","Routine"))+field("What do you need help with?","description",type_="textarea",maxlen=1000),"Save support request")+table("Local requests",("Date","Urgency","Description"),[(e(r["created_at"]),e(r["urgency"]),e(r["description"])) for r in rows])
    return '<div class="school-settings-layout">'+nav+'<div class="setting-content">'+body+'</div></div>'
