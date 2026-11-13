#!/usr/bin/env python3
"""Culinary Union Temp Staffing - POC. Python stdlib only, no installs needed.
Run:  python3 app.py     then open http://localhost:8000
Admin: http://localhost:8000/admin   (user: rep  /  pass: union  -- override with ADMIN_PASS env)
"""
import base64, hmac, html, os, random, sqlite3, urllib.parse
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "union.db")
ADMIN_USER, ADMIN_PASS = "rep", os.environ.get("ADMIN_PASS", "union")
PORT = int(os.environ.get("PORT", 8000))

FOOD_ROLES = ["Line Cook", "Prep Cook", "Sous Chef", "Pastry Cook", "Dishwasher", "Banquet Server", "Server", "Busser",
              "Food Truck Cook", "Food Truck Window", "Concession Stand"]
BAR_ROLES = ["Bartender", "Barback", "Beer Vendor"]   # Beer Vendor = serving beer at games/events
SETTINGS = ["Restaurant / Hotel", "Banquet / Catering", "Food truck", "Stadium / Arena / Game", "Festival / Outdoor event",
            "Bar / Nightclub", "Other"]
ALL_ROLES = FOOD_ROLES + BAR_ROLES
STATUSES = ["Pending rep contact", "Worker confirmed", "Worker declined", "Cancelled", "Completed"]
EXPIRING_DAYS = 30

# ---------------------------------------------------------------- database
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS workers(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, photo_url TEXT DEFAULT '',
      food_card_expires TEXT, bar_card_expires TEXT, roles TEXT DEFAULT '',
      years INTEGER DEFAULT 0, blurb TEXT DEFAULT '', area TEXT DEFAULT '',
      rate REAL DEFAULT 0, languages TEXT DEFAULT 'English',
      available INTEGER DEFAULT 1, good_standing INTEGER DEFAULT 1,
      union_id TEXT DEFAULT '', phone TEXT DEFAULT '', email TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS bookings(
      id INTEGER PRIMARY KEY, worker_id INTEGER NOT NULL, business TEXT, contact_name TEXT,
      contact_phone TEXT, contact_email TEXT, role TEXT, shift_date TEXT, start_time TEXT,
      end_time TEXT, location TEXT, setting TEXT DEFAULT '', notes TEXT, status TEXT DEFAULT 'Pending rep contact',
      rep_notes TEXT DEFAULT '', created TEXT, rating INTEGER);
    """)
    if "setting" not in [r[1] for r in c.execute("PRAGMA table_info(bookings)")]:
        c.execute("ALTER TABLE bookings ADD COLUMN setting TEXT DEFAULT ''")
    if c.execute("SELECT COUNT(*) FROM workers").fetchone()[0] == 0:
        seed(c)
    c.commit(); c.close()

def seed(c):
    random.seed(7)
    t = date.today()
    d = lambda n: (t + timedelta(days=n)).isoformat()
    people = [
     ("Maria Alvarez","Line Cook,Prep Cook,Sous Chef",12,"Twelve years on hot lines in hotel and banquet kitchens. Fast, clean, and calm during a 400-cover Saturday.","Downtown",31.50,"English,Spanish",d(200),None),
     ("James Okafor","Bartender,Barback",8,"Craft cocktail bartender with convention-center volume experience. Can run a service bar solo.","Midtown",29.00,"English",d(120),d(90)),
     ("Linh Tran","Pastry Cook,Prep Cook",6,"Pastry background in a French bakery and a hotel pastry shop. Laminated dough and plated desserts.","Eastside",28.00,"English,Vietnamese",d(15),None),
     ("Devon Brooks","Banquet Server,Server,Busser,Concession Stand",4,"Banquet captain trainee. Plated and buffet service for weddings and corporate events up to 600 guests. Also staffed arena concession stands.","Westside",24.00,"English",d(300),None),
     ("Rosa Delgado","Dishwasher,Prep Cook",3,"Reliable steward and prep cook. Knows ware-washing systems and health-code sanitation inside and out.","Downtown",23.00,"English,Spanish",d(60),None),
     ("Marcus Hale","Bartender",15,"Fifteen years behind the bar, from dive to fine dining. Excellent wine and spirits knowledge.","Downtown",32.00,"English",d(180),d(-10)),
     ("Aiko Tanaka","Sous Chef,Line Cook",10,"Sous chef experience in Japanese and modern American kitchens. Strong knife skills; can run a station or a shift.","Northside",34.00,"English,Japanese",d(240),None),
     ("Tyrell Washington","Line Cook,Dishwasher,Food Truck Cook,Concession Stand",2,"Newer to the trade but dependable and quick to learn. Strong on grill and fry stations; comfortable in tight truck and stand kitchens.","Eastside",22.00,"English",d(-5),None),
     ("Sofia Romano","Server,Bartender",7,"Fine-dining server who also bartends. Comfortable with tasting menus and wine pairings.","Midtown",27.00,"English,Italian",d(150),d(45)),
     ("Nikolai Petrov","Banquet Server,Busser,Barback",5,"Hotel banquet veteran. Punctual, well presented, and good in a team setting.","Westside",24.50,"English,Russian",d(25),d(25)),
     ("Grace Mensah","Prep Cook,Line Cook",9,"Prep lead for a catering company; scaling recipes and batch cooking for large events is her strength.","Northside",28.50,"English,Twi",d(270),None),
     ("Carlos Mendez","Barback,Bartender,Beer Vendor",3,"Barback moving up. Fast setup and restock, solid on classic cocktails. Has vended beer at stadium events.","Downtown",23.50,"English,Spanish",d(90),d(200)),
     ("Hannah Weiss","Pastry Cook",11,"Pastry chef with plated dessert and wedding cake experience. Can work independently.","Midtown",33.00,"English,German",d(330),None),
     ("Andre Dubois","Line Cook,Sous Chef",14,"Classical French training, 14 years on the line. Great for stepping in when a kitchen is short-handed.","Eastside",35.00,"English,French",d(100),None),
     ("Priya Nair","Server,Busser,Concession Stand,Food Truck Window",2,"Friendly, organized front-of-house worker. Experience in busy brunch restaurants and working a food-truck window.","Westside",22.50,"English,Hindi",d(55),None),
     ("Omar Haddad","Dishwasher,Prep Cook,Line Cook,Food Truck Cook",6,"Steward turned cook. Flexible, will cover whatever the kitchen needs. Has cooked on food trucks at festivals and game days.","Northside",25.00,"English,Arabic",d(8),None),
     ("Julie Kim","Bartender,Beer Vendor,Server",5,"High-volume stadium and event bartender. Quick pours and accurate tabs; has worked beer stands at pro games.","Downtown",27.50,"English,Korean",d(210),d(-40)),
     ("Bill Sorensen","Line Cook,Prep Cook",20,"Twenty years in institutional and hotel kitchens. Steady hand and very good with ordering and inventory.","Eastside",33.50,"English",d(140),None),
    ]
    for i,(n,r,y,b,a,rate,l,fc,bc) in enumerate(people,1):
        c.execute("""INSERT INTO workers(name,roles,years,blurb,area,rate,languages,food_card_expires,bar_card_expires,
                     union_id,phone,email,available,good_standing) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (n,r,y,b,a,rate,l,fc,bc,f"CU-{1000+i}",f"555-01{i:02d}",
           n.lower().replace(" ",".")+"@example.com", 0 if i==10 else 1, 0 if i==5 else 1))

# ---------------------------------------------------------------- helpers
e = lambda s: html.escape(str(s if s is not None else ""), quote=True)

def card_status(exp):
    """-> (label, css) ; None expiry = no card."""
    if not exp: return ("No card", "none")
    days = (date.fromisoformat(exp) - date.today()).days
    if days < 0: return (f"Expired {exp}", "bad")
    if days <= EXPIRING_DAYS: return (f"Current - expires in {days}d", "warn")
    return (f"Current until {exp}", "ok")

def card_ok(exp, on_date=None):
    if not exp: return False
    return date.fromisoformat(exp) >= (date.fromisoformat(on_date) if on_date else date.today())

ANY_FOOD, ANY_BAR, ANY_BOTH = "Any food role", "Any bar role", "Both (Food and Bar)"
GENERIC = [ANY_FOOD, ANY_BAR, ANY_BOTH]

def role_card_ok(w, role, on_date=None):
    if role == ANY_FOOD: return card_ok(w["food_card_expires"], on_date)
    if role == ANY_BAR: return card_ok(w["bar_card_expires"], on_date)
    if role == ANY_BOTH: return card_ok(w["food_card_expires"], on_date) and card_ok(w["bar_card_expires"], on_date)
    if role in BAR_ROLES: return card_ok(w["bar_card_expires"], on_date)
    return card_ok(w["food_card_expires"], on_date)

def bookable(w):
    return bool(w["good_standing"]) and bool(w["available"])

def avatar(w, size=72):
    if w["photo_url"].startswith(("http://", "https://")):
        return f'<img class="av" style="width:{size}px;height:{size}px" src="{e(w["photo_url"])}" alt="{e(w["name"])}">'
    ini = "".join(p[0] for p in w["name"].split()[:2]).upper()
    hue = sum(map(ord, w["name"])) % 360
    return (f'<div class="av" style="width:{size}px;height:{size}px;background:hsl({hue} 45% 38%);font-size:{size//2.6:.0f}px">'
            f'{e(ini)}</div>')

def badge(label, text, css):
    return f'<span class="badge {css}"><b>{e(label)}</b> {e(text)}</span>'

def dual(w, on_date=None):
    return card_ok(w["food_card_expires"], on_date) and card_ok(w["bar_card_expires"], on_date)

def cards_html(w):
    f, b = card_status(w["food_card_expires"]), card_status(w["bar_card_expires"])
    star = '<span class="badge ok"><b>&#9733; Dual-card: Food + Bar</b></span><br>' if dual(w) else ""
    return star + badge("Food Handler", *f) + badge("Bartender", *b)

CSS = """
:root{--bg:#f6f4ef;--card:#fff;--ink:#222;--mut:#6b6b6b;--acc:#8a1c1c;--line:#e2ddd2;
--ok:#1f7a3d;--okbg:#e3f4e8;--warn:#9a6700;--warnbg:#fff3d1;--bad:#a12a2a;--badbg:#fbe3e3;--nonebg:#eee}
@media(prefers-color-scheme:dark){:root{--bg:#161514;--card:#201f1d;--ink:#eee;--mut:#a8a39a;--line:#37342f;
--okbg:#163a24;--ok:#7fd49a;--warnbg:#43360f;--warn:#f0c860;--badbg:#431a1a;--bad:#f09a9a;--nonebg:#2b2a28}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,sans-serif}
header{background:var(--acc);color:#fff;padding:14px 16px}header .in{max-width:1218px;margin:auto;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
header a{color:#fff;text-decoration:none}header .logo{font-weight:700;font-size:1.15rem;margin-right:auto}
main{max-width:1250px;margin:auto;padding:16px}h1{margin:.2em 0 .6em}h2{margin-top:1.4em}
.filters,.panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin-bottom:16px}
.filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;align-items:end}
label{display:block;font-size:.85rem;color:var(--mut)}input,select,textarea{width:100%;padding:8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);font:inherit}
button,.btn{background:var(--acc);color:#fff;border:0;border-radius:6px;padding:9px 14px;font:inherit;cursor:pointer;text-decoration:none;display:inline-block}
button.sec,.btn.sec{background:transparent;color:var(--acc);border:1px solid var(--acc)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(310px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;display:flex;flex-direction:column;gap:8px}
.top{display:flex;gap:12px;align-items:center}.av{border-radius:50%;object-fit:cover;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;flex:none}
.top h3{margin:0}.mut{color:var(--mut);font-size:.9rem}
.badge{display:inline-block;font-size:.8rem;padding:2px 8px;border-radius:99px;margin:2px 4px 2px 0}
.badge.ok{background:var(--okbg);color:var(--ok)}.badge.warn{background:var(--warnbg);color:var(--warn)}
.badge.bad{background:var(--badbg);color:var(--bad)}.badge.none{background:var(--nonebg);color:var(--mut)}
.chip{display:inline-block;font-size:.78rem;border:1px solid var(--line);border-radius:6px;padding:1px 7px;margin:2px 3px 2px 0}
table{width:100%;border-collapse:collapse;background:var(--card)}th,td{text-align:left;padding:8px;border-bottom:1px solid var(--line);vertical-align:top;font-size:.92rem}
.scroll{overflow-x:auto}.row2{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px}
.flash{background:var(--okbg);color:var(--ok);padding:10px 14px;border-radius:8px;margin-bottom:14px}
.err{background:var(--badbg);color:var(--bad);padding:10px 14px;border-radius:8px;margin-bottom:14px}
.note{font-size:.85rem;color:var(--mut)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:16px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;color:var(--mut)}
.stat span{display:block;font-size:2rem;font-weight:700;color:var(--ink);line-height:1.1}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:18px}
.tab{padding:7px 14px;border:1px solid var(--line);border-radius:99px;text-decoration:none;color:var(--ink);background:var(--card)}
.tab.on{background:var(--acc);color:#fff;border-color:var(--acc)}
.bk{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--line);border-radius:10px;margin-bottom:20px;overflow:hidden}
.bk.pend{border-left-color:#d9a000}.bk.okc{border-left-color:var(--ok)}.bk.badc{border-left-color:var(--bad)}
.bk-head{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:14px 20px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.bk-id{font-size:1.15rem;font-weight:700}
.pill{padding:4px 12px;border-radius:99px;font-size:.9rem;background:var(--nonebg)}
.pill.pend{background:var(--warnbg);color:var(--warn)}.pill.okc{background:var(--okbg);color:var(--ok)}.pill.badc{background:var(--badbg);color:var(--bad)}
.bk-body{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:0}
.col{padding:18px 20px;font-size:1.02rem;line-height:1.7;border-right:1px solid var(--line)}
.col h4{margin:0 0 8px;font-size:.78rem;text-transform:uppercase;letter-spacing:.08em;color:var(--mut)}
.big{font-size:1.2rem;font-weight:700;line-height:1.3}.who{display:flex;gap:10px;align-items:center;margin-bottom:6px}
.act label{margin-top:8px}.act button{margin-top:12px;width:100%}
"""

def page(title, body, admin=False):
    nav = ('<a href="/">Find Workers</a><a href="/admin">Bookings</a><a href="/admin/workers">Workers</a>'
           if admin else '<a href="/">Find Workers</a><a href="/admin">Union Rep Login</a>')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><style>{CSS}</style></head>
<body><header><div class="in"><a class="logo" href="/">Culinary Workers Union - Temp Staffing</a>{nav}</div></header>
<main>{body}</main></body></html>""".encode()

def opts(items, sel=""):
    return "".join(f'<option value="{e(i)}"{" selected" if i==sel else ""}>{e(i)}</option>' for i in items)

# ---------------------------------------------------------------- pages
def worker_card(w, q):
    roles = "".join(f'<span class="chip">{e(r)}</span>' for r in w["roles"].split(",") if r)
    can = bookable(w)
    link = f'/worker/{w["id"]}?' + urllib.parse.urlencode({k: v for k, v in q.items() if k in ("role", "date") and v})
    btn = (f'<a class="btn" href="{e(link)}">View &amp; book</a>' if can
           else '<span class="mut">Not currently bookable</span>')
    return f"""<div class="card"><div class="top">{avatar(w)}<div><h3>{e(w["name"])}</h3>
<div class="mut">{w["years"]} yrs · {e(w["area"])} · ${w["rate"]:.2f}/hr</div></div></div>
<div>{cards_html(w)}</div><div>{roles}</div>
<div class="mut">{e(w["blurb"])}</div><div>{btn}</div></div>"""

def home(q):
    role, date_, cert, area, text = (q.get(k, "") for k in ("role", "date", "cert", "area", "q"))
    ws = db().execute("SELECT * FROM workers WHERE good_standing=1 AND available=1 ORDER BY name").fetchall()
    out = []
    for w in ws:
        if role and role not in w["roles"].split(","): continue
        if role and not role_card_ok(w, role, date_ or None): continue
        if cert == "food" and not card_ok(w["food_card_expires"], date_ or None): continue
        if cert == "bar" and not card_ok(w["bar_card_expires"], date_ or None): continue
        if cert == "both" and not (card_ok(w["food_card_expires"], date_ or None) and card_ok(w["bar_card_expires"], date_ or None)): continue
        if area and w["area"] != area: continue
        if text and text.lower() not in (w["name"] + w["blurb"]).lower(): continue
        out.append(w)
    areas = sorted({r[0] for r in db().execute("SELECT DISTINCT area FROM workers")})
    body = f"""<h1>Find temp culinary workers</h1>
<form class="filters" method="get">
<div><label>Role</label><select name="role"><option value="">Any role</option>{opts(ALL_ROLES, role)}</select></div>
<div><label>Shift date (cards must be valid)</label><input type="date" name="date" value="{e(date_)}" min="{date.today()}"></div>
<div><label>Card required</label><select name="cert"><option value="">Any</option>
<option value="food"{" selected" if cert=="food" else ""}>Food Handler current</option>
<option value="bar"{" selected" if cert=="bar" else ""}>Bartender current</option>
<option value="both"{" selected" if cert=="both" else ""}>BOTH cards current</option></select></div>
<div><label>Area</label><select name="area"><option value="">Any area</option>{opts(areas, area)}</select></div>
<div><label>Keyword</label><input name="q" value="{e(text)}" placeholder="pastry, banquet..."></div>
<div><button>Search</button></div></form>
<p class="mut">{len(out)} worker(s) shown. Only union members in good standing with current availability are listed. 
Worker contact details are private; the union rep contacts the worker for you.</p>
<div class="grid">{"".join(worker_card(w, q) for w in out) or '<p>No matches. Try widening your filters.</p>'}</div>"""
    return page("Find Workers", body)

def worker_page(wid, q, err="", form=None):
    w = db().execute("SELECT * FROM workers WHERE id=?", (wid,)).fetchone()
    if not w: return None
    form = form or {}
    roles = [r for r in w["roles"].split(",") if r]
    isdual = dual(w)
    pool = ALL_ROLES if isdual else roles          # dual-card holders: every role is offered
    choices = [r for r in pool if role_card_ok(w, r)]
    quick = [g for g in GENERIC if role_card_ok(w, g)] if isdual else []
    fr = [r for r in roles if r in FOOD_ROLES and role_card_ok(w, r)]
    br = [r for r in roles if r in BAR_ROLES and role_card_ok(w, r)]
    combos = [f"{x} + {y}" for x in fr for y in br] if isdual else []
    want = " + ".join(form.get("roles_sel") or []) or q.get("role", "")
    if want not in quick + choices + combos: want = (quick[2] if len(quick) == 3 else (choices[0] if choices else ""))
    og = lambda lab, items: (f'<optgroup label="{e(lab)}">' + "".join(
        f'<option value="{e(i)}"{" selected" if i == want else ""}>{e(i)}</option>' for i in items) + "</optgroup>") if items else ""
    rolebox = (f'<select name="role" required>{og("Quick pick (dual-card)", quick)}{og("Their listed pairings", combos)}{og("Single role", choices)}</select>'
               if choices else '<select disabled><option>No role with a current card</option></select>')
    both_note = ('<p class="note">&#9733; Dual-card worker: pick a combined option to book kitchen and bar together.</p>'
                 if dual(w) else "")
    d = form.get("shift_date") or q.get("date", "")
    book = ""
    if bookable(w):
        book = f"""<h2>Book {e(w["name"].split()[0])}</h2>{f'<div class="err">{e(err)}</div>' if err else ''}
<form method="post" action="/book" class="panel"><input type="hidden" name="worker_id" value="{w['id']}">
<div class="row2">
<div><label>Role *</label>{rolebox}{both_note}</div>
<div><label>Date *</label><input type="date" name="shift_date" required value="{e(d)}" min="{date.today()}"></div>
<div><label>Start *</label><input type="time" name="start_time" required value="{e(form.get('start_time',''))}"></div>
<div><label>End *</label><input type="time" name="end_time" required value="{e(form.get('end_time',''))}"></div>
<div><label>Type of work setting *</label><select name="setting" required><option value="">Choose...</option>{opts(SETTINGS, form.get('setting',''))}</select></div>
<div><label>Business name *</label><input name="business" required value="{e(form.get('business',''))}"></div>
<div><label>Your name *</label><input name="contact_name" required value="{e(form.get('contact_name',''))}"></div>
<div><label>Your phone *</label><input name="contact_phone" required value="{e(form.get('contact_phone',''))}"></div>
<div><label>Your email</label><input type="email" name="contact_email" value="{e(form.get('contact_email',''))}"></div></div>
<label style="margin-top:10px">Shift location * (address, venue and gate, or truck/stand location)</label><input name="location" required value="{e(form.get('location',''))}">
<label style="margin-top:10px">Notes (dress code, parking, menu, etc.)</label><textarea name="notes" rows="3">{e(form.get('notes',''))}</textarea>
<p class="note">Submitting sends a booking request. A union rep will contact {e(w["name"].split()[0])} to confirm they are willing and available, then follow up with you.</p>
<button>Submit booking request</button></form>"""
    else:
        book = '<div class="err">This worker is not currently bookable.</div>'
    done = db().execute("SELECT COUNT(*) c, AVG(rating) r FROM bookings WHERE worker_id=? AND status='Completed'", (wid,)).fetchone()
    rating = f' · {done["r"]:.1f}/5 avg rating' if done["r"] else ""
    body = f"""<p><a href="/">&larr; Back to search</a></p>
<div class="panel"><div class="top">{avatar(w, 96)}<div><h1 style="margin:0">{e(w["name"])}</h1>
<div class="mut">{w["years"]} years · {e(w["area"])} · ${w["rate"]:.2f}/hr · {e(w["languages"])}<br>
{done["c"]} completed shift(s){rating}</div></div></div>
<p>{cards_html(w)}</p><p>{"".join(f'<span class="chip">{e(r)}</span>' for r in roles)}</p><p>{e(w["blurb"])}</p></div>{book}"""
    return page(w["name"], body)

def book_post(f):
    g = lambda k: (f.get(k, [""])[0]).strip()
    c = db()
    w = c.execute("SELECT * FROM workers WHERE id=?", (g("worker_id"),)).fetchone()
    if not w: return 404, page("Not found", "<p>Worker not found.</p>")
    form = {k: g(k) for k in f}
    chosen = [r.strip() for rr in f.get("role", []) for r in rr.split(" + ") if r.strip()]
    chosen = list(dict.fromkeys(chosen))
    form["roles_sel"] = chosen
    def fail(msg): return 200, worker_page(w["id"], {}, msg, form)
    req = ["shift_date", "setting", "start_time", "end_time", "business", "contact_name", "contact_phone", "location"]
    if any(not g(k) for k in req): return fail("Please fill in all required fields.")
    try:
        sd = date.fromisoformat(g("shift_date"))
    except ValueError: return fail("Invalid date.")
    if sd < date.today(): return fail("Shift date cannot be in the past.")
    if g("end_time") <= g("start_time"): return fail("End time must be after start time (overnight shifts: split into two or note it).")
    if not chosen: return fail("Pick at least one role.")
    isdual = card_ok(w["food_card_expires"], g("shift_date")) and card_ok(w["bar_card_expires"], g("shift_date"))
    for r in chosen:
        if r in GENERIC or (isdual and r in ALL_ROLES): continue
        if r not in w["roles"].split(","): return fail(f"This worker does not list the role {r}.")
    if not bookable(w): return fail("This worker is not currently bookable.")
    for r in chosen:
        if not role_card_ok(w, r, g("shift_date")):
            return fail(f"This worker's card for {r} will not be valid on that date.")
    role_txt = " + ".join(chosen)
    clash = c.execute("""SELECT 1 FROM bookings WHERE worker_id=? AND shift_date=? AND status IN
        ('Pending rep contact','Worker confirmed') AND start_time<? AND end_time>?""",
        (w["id"], g("shift_date"), g("end_time"), g("start_time"))).fetchone()
    if clash: return fail("This worker already has a booking that overlaps that time.")
    c.execute("""INSERT INTO bookings(worker_id,business,contact_name,contact_phone,contact_email,role,shift_date,
        start_time,end_time,location,notes,created,setting) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (w["id"], g("business"), g("contact_name"), g("contact_phone"), g("contact_email"), role_txt,
         g("shift_date"), g("start_time"), g("end_time"), g("location"), g("notes"), datetime.now().isoformat(timespec="minutes"), g("setting")))
    c.commit(); bid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    return 200, page("Request sent", f"""<div class="panel"><h1>Request sent</h1>
<p>Booking request <b>#{bid}</b> for <b>{e(w['name'])}</b> ({e(role_txt)}) on {e(g('shift_date'))}, {e(g('start_time'))}-{e(g('end_time'))} was received.</p>
<p>A union rep will contact the worker to confirm they're willing to work, then reach out to you at {e(g('contact_phone'))}. 
Nothing is confirmed until you hear from the union.</p><a class="btn" href="/">Back to search</a></div>""")

# ---------------------------------------------------------------- admin
def admin_bookings(msg="", flt=""):
    rows = db().execute("""SELECT b.*, w.name wname, w.phone wphone, w.email wemail, w.union_id uid,
        w.photo_url, w.food_card_expires, w.bar_card_expires
        FROM bookings b JOIN workers w ON w.id=b.worker_id
        ORDER BY (b.status='Pending rep contact') DESC, b.shift_date, b.start_time""").fetchall()
    count = lambda st: sum(1 for b in rows if b["status"] == st)
    tabs = [("", "All", len(rows))] + [(st, st, count(st)) for st in STATUSES]
    tabhtml = "".join(f'<a class="tab{" on" if flt == k else ""}" href="/admin?status={urllib.parse.quote(k)}">{e(lab)} <b>{n}</b></a>' for k, lab, n in tabs)
    shown = [b for b in rows if not flt or b["status"] == flt]
    cards = ""
    for b in shown:
        cls = {"Pending rep contact": "pend", "Worker confirmed": "okc", "Worker declined": "badc", "Cancelled": "badc"}.get(b["status"], "")
        fs, bs = card_status(b["food_card_expires"]), card_status(b["bar_card_expires"])
        cards += f"""<section class="bk {cls}">
<div class="bk-head"><div><span class="bk-id">Request #{b['id']}</span> <span class="note">received {e(b['created'].replace('T', ' '))}</span></div>
<span class="pill {cls}">{e(b['status'])}</span></div>
<div class="bk-body">
<div class="col"><h4>Shift</h4><div class="big">{e(b['role'])}</div>
<div class="mut">{e(b['setting'])}</div><div>{e(b['shift_date'])}</div><div>{e(b['start_time'])} to {e(b['end_time'])}</div>
<div class="mut">{e(b['location'])}</div></div>
<div class="col"><h4>Worker (private)</h4><div class="who">{avatar({'name': b['wname'], 'photo_url': b['photo_url']}, 44)}<div class="big">{e(b['wname'])}</div></div>
<div>Union ID {e(b['uid'])}</div><div><b>Phone:</b> {e(b['wphone'])}</div><div><b>Email:</b> {e(b['wemail'])}</div>
<div style="margin-top:6px">{badge('Food', *fs)}{badge('Bar', *bs)}</div></div>
<div class="col"><h4>Employer</h4><div class="big">{e(b['business'])}</div>
<div>{e(b['contact_name'])}</div><div><b>Phone:</b> {e(b['contact_phone'])}</div>
<div><b>Email:</b> {e(b['contact_email']) or '<span class="mut">none given</span>'}</div>
{f'<div class="mut" style="margin-top:6px"><b>Notes:</b> {e(b["notes"])}</div>' if b['notes'] else ''}</div>
<form class="col act" method="post" action="/admin/booking"><h4>Rep actions</h4>
<input type="hidden" name="id" value="{b['id']}">
<label>Status</label><select name="status">{opts(STATUSES, b['status'])}</select>
<label>Rep notes</label><textarea name="rep_notes" rows="2" placeholder="Called worker, left voicemail...">{e(b['rep_notes'])}</textarea>
<label>Rating after shift</label><select name="rating"><option value="">Not rated</option>{"".join(f'<option value="{i}"{" selected" if b["rating"]==i else ""}>{i} / 5</option>' for i in range(1,6))}</select>
<button>Save changes</button></form></div></section>"""
    body = f"""<h1>Booking requests</h1>{f'<div class="flash">{e(msg)}</div>' if msg else ''}
<div class="stats"><div class="stat"><span>{count('Pending rep contact')}</span>Waiting for you to call</div>
<div class="stat"><span>{count('Worker confirmed')}</span>Confirmed</div>
<div class="stat"><span>{count('Completed')}</span>Completed</div>
<div class="stat"><span>{len(rows)}</span>Total requests</div></div>
<div class="tabs">{tabhtml}</div>
{cards or '<div class="panel">No requests here yet.</div>'}"""
    return page("Bookings", body, True)

def worker_form(w=None, err=""):
    w = w or {}
    g = lambda k, d="": e(w[k] if (w and k in w.keys() and w[k] is not None) else d) if w else e(d)
    roles = w["roles"].split(",") if w else []
    ck = lambda r: " checked" if r in roles else ""
    chk = "".join(f'<label style="display:inline-block;margin-right:10px"><input type="checkbox" name="roles" value="{e(r)}" style="width:auto"{ck(r)}> {e(r)}</label>' for r in ALL_ROLES)
    wid = f'<input type="hidden" name="id" value="{w["id"]}">' if w else ""
    return f"""<form method="post" action="/admin/worker" class="panel">{wid}<div class="row2">
<div><label>Name *</label><input name="name" required value="{g('name')}"></div>
<div><label>Union ID</label><input name="union_id" value="{g('union_id')}"></div>
<div><label>Phone (private)</label><input name="phone" value="{g('phone')}"></div>
<div><label>Email (private)</label><input name="email" value="{g('email')}"></div>
<div><label>Photo URL (blank = initials)</label><input name="photo_url" value="{g('photo_url')}"></div>
<div><label>Food Handler card expires</label><input type="date" name="food_card_expires" value="{g('food_card_expires')}"></div>
<div><label>Bartender card expires</label><input type="date" name="bar_card_expires" value="{g('bar_card_expires')}"></div>
<div><label>Years experience</label><input type="number" min="0" name="years" value="{g('years','0')}"></div>
<div><label>Area</label><input name="area" value="{g('area')}"></div>
<div><label>Rate $/hr</label><input type="number" step="0.25" name="rate" value="{g('rate','0')}"></div>
<div><label>Languages</label><input name="languages" value="{g('languages','English')}"></div></div>
<p><label>Roles</label>{chk}</p><label>Experience blurb</label><textarea name="blurb" rows="3">{g('blurb')}</textarea>
<p><label style="display:inline"><input type="checkbox" name="available" value="1" style="width:auto"{" checked" if (not w or w["available"]) else ""}> Available</label> &nbsp;
<label style="display:inline"><input type="checkbox" name="good_standing" value="1" style="width:auto"{" checked" if (not w or w["good_standing"]) else ""}> Good standing (dues current)</label></p>
<button>Save worker</button> <a class="btn sec" href="/admin/workers">Cancel</a></form>"""

def admin_workers(edit=None, msg=""):
    ws = db().execute("SELECT * FROM workers ORDER BY name").fetchall()
    trs = ""
    for w in ws:
        fs, bs = card_status(w["food_card_expires"]), card_status(w["bar_card_expires"])
        trs += f"""<tr><td>{avatar(w,36)}</td><td><b>{e(w['name'])}</b><br>{e(w['union_id'])}</td>
<td>{badge('Food',*fs)}<br>{badge('Bar',*bs)}</td><td>{'Yes' if w['available'] else 'No'}</td>
<td>{'Yes' if w['good_standing'] else '<b>No</b>'}</td><td><a href="/admin/workers?edit={w['id']}">Edit</a></td></tr>"""
    form = ""
    if edit == "new": form = "<h2>Add worker</h2>" + worker_form()
    elif edit:
        w = db().execute("SELECT * FROM workers WHERE id=?", (edit,)).fetchone()
        if w: form = f"<h2>Edit {e(w['name'])}</h2>" + worker_form(w)
    soon = [w for w in ws if any((card_status(w[k])[1] in ("warn", "bad")) for k in ("food_card_expires", "bar_card_expires") if w[k])]
    rep = "".join(f"<li>{e(w['name'])}: Food {e(card_status(w['food_card_expires'])[0])}; Bar {e(card_status(w['bar_card_expires'])[0])}</li>" for w in soon)
    body = f"""<h1>Workers</h1>{f'<div class="flash">{e(msg)}</div>' if msg else ''}
<p><a class="btn" href="/admin/workers?edit=new">+ Add worker</a></p>{form}
<h2>Cards expiring soon / expired</h2><ul>{rep or '<li>None</li>'}</ul>
<div class="scroll"><table><tr><th></th><th>Worker</th><th>Cards</th><th>Available</th><th>Good standing</th><th></th></tr>{trs}</table></div>"""
    return page("Workers", body, True)

def save_worker(f):
    g = lambda k: (f.get(k, [""])[0]).strip()
    if not g("name"): return "Name required."
    for k in ("food_card_expires", "bar_card_expires"):
        if g(k):
            try: date.fromisoformat(g(k))
            except ValueError: return "Bad date."
    try: years, rate = int(g("years") or 0), float(g("rate") or 0)
    except ValueError: return "Years/rate must be numbers."
    vals = (g("name"), g("union_id"), g("phone"), g("email"), g("photo_url"), g("food_card_expires") or None,
            g("bar_card_expires") or None, years, g("area"), rate, g("languages"), ",".join(f.get("roles", [])),
            g("blurb"), 1 if f.get("available") else 0, 1 if f.get("good_standing") else 0)
    c = db()
    cols = "name=?,union_id=?,phone=?,email=?,photo_url=?,food_card_expires=?,bar_card_expires=?,years=?,area=?,rate=?,languages=?,roles=?,blurb=?,available=?,good_standing=?"
    if g("id"): c.execute(f"UPDATE workers SET {cols} WHERE id=?", vals + (g("id"),))
    else: c.execute("INSERT INTO workers(name,union_id,phone,email,photo_url,food_card_expires,bar_card_expires,years,area,rate,languages,roles,blurb,available,good_standing) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", vals)
    c.commit(); return ""

# ---------------------------------------------------------------- server
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, body, ctype="text/html; charset=utf-8", extra=()):
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra: self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def redirect(self, to):
        self.send_response(303); self.send_header("Location", to); self.end_headers()

    def authed(self):
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                u, _, p = base64.b64decode(h[6:]).decode().partition(":")
                if hmac.compare_digest(u, ADMIN_USER) and hmac.compare_digest(p, ADMIN_PASS): return True
            except Exception: pass
        self.send(401, b"Union rep login required", "text/plain", [("WWW-Authenticate", 'Basic realm="Union Rep"')])
        return False

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        p = u.path.rstrip("/") or "/"
        if p == "/": return self.send(200, home(q))
        if p.startswith("/worker/") and p[8:].isdigit():
            r = worker_page(int(p[8:]), q)
            return self.send(200, r) if r else self.send(404, page("Not found", "<p>Not found.</p>"))
        if p.startswith("/admin"):
            if not self.authed(): return
            if p == "/admin": return self.send(200, admin_bookings(q.get("msg", ""), q.get("status", "")))
            if p == "/admin/workers": return self.send(200, admin_workers(q.get("edit"), q.get("msg", "")))
        self.send(404, page("Not found", "<p>Not found.</p>"))

    def do_POST(self):
        n = min(int(self.headers.get("Content-Length") or 0), 100_000)
        f = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
        p = self.path.rstrip("/")
        if p == "/book":
            code, body = book_post(f); return self.send(code, body)
        if p.startswith("/admin"):
            if not self.authed(): return
            g = lambda k: (f.get(k, [""])[0]).strip()
            if p == "/admin/booking" and g("id").isdigit():
                st = g("status") if g("status") in STATUSES else "Pending rep contact"
                rt = int(g("rating")) if g("rating") in "12345" and g("rating") else None
                c = db(); c.execute("UPDATE bookings SET status=?, rep_notes=?, rating=? WHERE id=?", (st, g("rep_notes"), rt, g("id"))); c.commit()
                return self.redirect("/admin?msg=" + urllib.parse.quote(f"Booking #{g('id')} updated"))
            if p == "/admin/worker":
                err = save_worker(f)
                return self.redirect("/admin/workers?msg=" + urllib.parse.quote(err or "Worker saved"))
        self.send(404, page("Not found", "<p>Not found.</p>"))

if __name__ == "__main__":
    init_db()
    print(f"Running on http://localhost:{PORT}   admin: /admin  (rep / {ADMIN_PASS})")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
