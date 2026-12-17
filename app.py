# -*- coding: utf-8 -*-
"""
ΧΜΟ Ι.Μ. Σιδηροκάστρου - εφαρμογή ενημέρωσης μελών (Streamlit)

Αποθήκευση:
  - Αν έχουν οριστεί τα secrets "gcp_service_account" και "SHEET_ID", όλα
    μένουν σε ένα Google Sheet (μόνιμα, και τα βλέπεις/διορθώνεις κι από εκεί).
  - Αλλιώς σε τοπικό αρχείο data.json (για δοκιμή στον υπολογιστή σου·
    στο Streamlit Cloud ΣΒΗΝΕΤΑΙ σε κάθε επανεκκίνηση).
"""
import json
import os
import random
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

# ======================================================================= ρυθμίσεις
APP_TITLE = "ΧΜΟ Ι.Μ. Σιδηροκάστρου"
SLOGAN = "Έλα όπως είσαι!"
TZ = ZoneInfo("Europe/Athens")
LOCAL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json")
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")

st.set_page_config(page_title=APP_TITLE, page_icon="✝️", layout="centered",
                   initial_sidebar_state="collapsed")

MONTHS = ["Ιανουαρίου", "Φεβρουαρίου", "Μαρτίου", "Απριλίου", "Μαΐου", "Ιουνίου", "Ιουλίου",
          "Αυγούστου", "Σεπτεμβρίου", "Οκτωβρίου", "Νοεμβρίου", "Δεκεμβρίου"]
MONTHS_SHORT = ["ΙΑΝ", "ΦΕΒ", "ΜΑΡ", "ΑΠΡ", "ΜΑΪ", "ΙΟΥΝ", "ΙΟΥΛ", "ΑΥΓ", "ΣΕΠ", "ΟΚΤ", "ΝΟΕ", "ΔΕΚ"]
DAYS = ["Δευτέρα", "Τρίτη", "Τετάρτη", "Πέμπτη", "Παρασκευή", "Σάββατο", "Κυριακή"]

# Οι «πίνακες» της εφαρμογής και οι στήλες τους
TABLES = {
    "events":   ["id", "title", "date", "time", "end_time", "place", "map", "bring", "description", "image"],
    "news":     ["id", "title", "date", "body", "image", "pinned", "until"],
    "program":  ["id", "day", "time", "activity", "note"],
    "contacts": ["id", "name", "role", "phone"],
    "groups":   ["id", "name", "description", "leader"],
    "signups":  ["id", "group_id", "member", "name", "ts"],
    "polls":    ["id", "question", "options", "active"],
    "votes":    ["id", "poll_id", "member", "option", "ts"],
    "quiz":     ["id", "question", "options", "correct", "explain", "active"],
    "albums":   ["id", "title", "date", "urls"],
    "members":  ["code", "name", "team", "active"],
    "rsvps":    ["id", "event_id", "member", "name", "ts"],
    "ideas":    ["id", "text", "name", "ts", "done"],
}


def secret(key, default=None):
    try:
        return st.secrets[key]
    except Exception:
        return default


ADMIN_PASSWORD = secret("ADMIN_PASSWORD", "admin2026")


# ======================================================================= αποθήκευση
import threading
_LOCK = threading.RLock()


class LocalStore:
    name = "τοπικό αρχείο"

    def _load(self):
        if os.path.exists(LOCAL_FILE):
            with open(LOCAL_FILE, encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _save(self, data):
        tmp = LOCAL_FILE + "." + uuid.uuid4().hex[:6] + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, LOCAL_FILE)

    def read(self, table):
        return self._load().get(table, [])

    def append(self, table, row):
        with _LOCK:
            d = self._load()
            d.setdefault(table, []).append(row)
            self._save(d)

    def replace(self, table, rows):
        with _LOCK:
            d = self._load()
            d[table] = rows
            self._save(d)


class SheetStore:
    name = "Google Sheet"

    def __init__(self):
        import gspread
        gc = gspread.service_account_from_dict(dict(st.secrets["gcp_service_account"]))
        self.sh = gc.open_by_key(st.secrets["SHEET_ID"])
        self._ws = {}

    def ws(self, table):
        if table not in self._ws:
            import gspread
            try:
                w = self.sh.worksheet(table)
            except gspread.WorksheetNotFound:
                w = self.sh.add_worksheet(title=table, rows=200, cols=len(TABLES[table]))
                w.update([TABLES[table]], "A1")
            self._ws[table] = w
        return self._ws[table]

    def read(self, table):
        vals = self.ws(table).get_all_values()
        if not vals:
            return []
        head = vals[0]
        return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in vals[1:] if any(c.strip() for c in r)]

    def append(self, table, row):
        self.ws(table).append_row([str(row.get(c, "")) for c in TABLES[table]], value_input_option="RAW")

    def replace(self, table, rows):
        w = self.ws(table)
        w.clear()
        w.update([TABLES[table]] + [[str(r.get(c, "")) for c in TABLES[table]] for r in rows], "A1",
                 value_input_option="RAW")


@st.cache_resource
def get_store():
    if secret("SHEET_ID") and secret("gcp_service_account"):
        try:
            return SheetStore()
        except Exception as e:  # noqa
            st.error("Δεν συνδέθηκε το Google Sheet: %s" % e)
    return LocalStore()


STORE = get_store()


@st.cache_data(ttl=60, show_spinner=False)
def _read_cached(table):
    rows = STORE.read(table)
    df = pd.DataFrame(rows, columns=TABLES[table]) if rows else pd.DataFrame(columns=TABLES[table])
    return df.fillna("").astype(str)


def T(table):
    return _read_cached(table).copy()


def add(table, **row):
    if "id" in TABLES[table] and not row.get("id"):
        row["id"] = uuid.uuid4().hex[:8]
    STORE.append(table, {c: row.get(c, "") for c in TABLES[table]})
    _read_cached.clear()


def save_df(table, df):
    df = df.fillna("").astype(str)
    if "id" in df.columns:
        df["id"] = [i if i.strip() else uuid.uuid4().hex[:8] for i in df["id"]]
    rows = [{c: r.get(c, "") for c in TABLES[table]} for r in df.to_dict("records")]
    STORE.replace(table, rows)
    _read_cached.clear()


def delete_where(table, **cond):
    df = T(table)
    mask = pd.Series(True, index=df.index)
    for k, v in cond.items():
        mask &= df[k] == str(v)
    save_df(table, df[~mask])


# ======================================================================= βοηθητικά
def today():
    return datetime.now(TZ).date()


def pdate(s):
    try:
        return datetime.strptime(str(s).strip()[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def nice_date(d):
    return "%s %d %s %d" % (DAYS[d.weekday()], d.day, MONTHS[d.month - 1], d.year) if d else ""


def countdown(d):
    n = (d - today()).days
    if n == 0:
        return "Σήμερα!"
    if n == 1:
        return "Αύριο"
    return "σε %d μέρες" % n


def up_noacc(s):
    s = str(s).upper()
    for a, b in zip("ΆΈΉΊΌΎΏ", "ΑΕΗΙΟΥΩ"):
        s = s.replace(a, b)
    return s


def yes(v):
    return str(v).strip().upper() in ("ΝΑΙ", "NAI", "YES", "TRUE", "1", "Ν")


def ics_for(ev):
    d = pdate(ev["date"])
    t = (ev["time"] or "10:00").strip()
    te = (ev["end_time"] or "").strip()
    start = datetime.strptime("%s %s" % (d, t), "%Y-%m-%d %H:%M")
    end = datetime.strptime("%s %s" % (d, te), "%Y-%m-%d %H:%M") if te else start + timedelta(hours=2)
    esc = lambda s: str(s).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    return "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//XMO//GR", "BEGIN:VEVENT",
        "UID:%s@xmo" % ev["id"],
        "DTSTAMP:%s" % datetime.now(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ"),
        "DTSTART;TZID=Europe/Athens:%s" % start.strftime("%Y%m%dT%H%M%S"),
        "DTEND;TZID=Europe/Athens:%s" % end.strftime("%Y%m%dT%H%M%S"),
        "SUMMARY:%s" % esc(ev["title"]),
        "LOCATION:%s" % esc(ev["place"]),
        "DESCRIPTION:%s" % esc(ev["description"] + ("\nΝα φέρεις: " + ev["bring"] if ev["bring"] else "")),
        "BEGIN:VALARM", "TRIGGER:-PT2H", "ACTION:DISPLAY", "DESCRIPTION:%s" % esc(ev["title"]), "END:VALARM",
        "END:VEVENT", "END:VCALENDAR", ""]).encode("utf-8")


def map_url(ev):
    if ev["map"].strip():
        return ev["map"].strip()
    if ev["place"].strip():
        from urllib.parse import quote
        return "https://www.google.com/maps/search/?api=1&query=" + quote(ev["place"] + " Σιδηρόκαστρο")
    return ""


def show_image(src):
    src = str(src).strip()
    if not src:
        return
    if src.startswith("http"):
        st.image(src, use_container_width=True)
    else:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), src)
        if os.path.exists(p):
            st.image(p, use_container_width=True)


# ======================================================================= μέλος / διαχειριστής
def member():
    return st.session_state.get("member")


def login_box(where):
    """Είσοδος με τον προσωπικό κωδικό μέλους."""
    if member():
        m = member()
        c1, c2 = st.columns([3, 1])
        c1.success("👤 %s" % m["name"])
        if c2.button("Έξοδος", key="out_" + where):
            st.session_state.pop("member", None)
            st.rerun()
        return True
    with st.form("login_" + where, clear_on_submit=False):
        code = st.text_input("Ο προσωπικός σου κωδικός μέλους", type="password",
                             help="Σου τον δίνει ο ομαδάρχης σου.")
        ok = st.form_submit_button("Είσοδος")
    if ok:
        mem = T("members")
        row = mem[(mem["code"].str.strip() == code.strip()) & mem["active"].map(lambda v: v == "" or yes(v))]
        if code.strip() and len(row):
            st.session_state["member"] = {"code": row.iloc[0]["code"], "name": row.iloc[0]["name"],
                                          "team": row.iloc[0]["team"]}
            st.rerun()
        else:
            st.error("Ο κωδικός δεν βρέθηκε. Ρώτα τον ομαδάρχη σου.")
    return False


def is_admin():
    return st.session_state.get("admin", False)


# ======================================================================= εμφάνιση
import base64
import html as _html


def H(x):
    return _html.escape(str(x))


def logo_html():
    if os.path.exists(LOGO):
        with open(LOGO, "rb") as f:
            return '<img src="data:image/png;base64,%s">' % base64.b64encode(f.read()).decode()
    return "<span>☦</span>"


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Commissioner:wght@400;600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, button, input, textarea {font-family:'Commissioner', -apple-system, 'Segoe UI', sans-serif !important}
header[data-testid="stHeader"]{background:transparent;height:0}
[data-testid="stToolbar"], #MainMenu, footer{visibility:hidden}
.block-container{padding-top:1.2rem;padding-bottom:3rem;max-width:780px}
/* επικεφαλίδα */
.hero{position:relative;overflow:hidden;display:flex;align-items:center;gap:16px;
  background:radial-gradient(circle at 85% 20%,rgba(255,255,255,.18) 0,transparent 40%),
             linear-gradient(135deg,#0f2f5c 0%,#1d4f91 55%,#2f7dd1 100%);
  border-radius:22px;padding:22px 22px;color:#fff;margin-bottom:18px;box-shadow:0 10px 30px rgba(0,0,0,.35)}
.hero:after{content:"";position:absolute;right:-40px;bottom:-60px;width:220px;height:220px;border-radius:50%;
  border:28px solid rgba(242,182,50,.18)}
.hero .lg{flex:0 0 64px;height:64px;border-radius:50%;background:rgba(255,255,255,.12);border:2px solid rgba(255,255,255,.35);
  display:flex;align-items:center;justify-content:center;overflow:hidden;font-size:34px;z-index:1}
.hero .lg img{width:100%;height:100%;object-fit:cover}
.hero .tx{z-index:1}
.hero h1{font-size:1.6rem;font-weight:800;margin:0;padding:0;color:#fff;line-height:1.15;letter-spacing:-.3px}
.hero p{margin:.35rem 0 0;color:#f2c14e;font-weight:600;font-size:1.05rem}
/* καρτέλες σαν «χάπια» (λειτουργεί σε παλιές και νέες εκδόσεις Streamlit) */
.stTabs [role="tablist"]{gap:6px !important;flex-wrap:nowrap;overflow-x:auto;padding:2px 2px 6px !important;
  border-bottom:none !important;box-shadow:none !important;scrollbar-width:none}
.stTabs [role="tablist"]::-webkit-scrollbar{display:none}
.stTabs [role="tablist"]::after, .stTabs [role="tablist"]::before{display:none !important}
.stTabs [role="tab"]{background:#1b2230 !important;border:1px solid #2a3344 !important;border-radius:999px !important;
  padding:6px 14px !important;height:auto !important;white-space:nowrap;margin:0 !important;box-shadow:none !important}
.stTabs [role="tab"]::after, .stTabs [role="tab"]::before{display:none !important}
.stTabs [role="tab"]:hover{border-color:#f2b632 !important}
.stTabs [role="tab"][aria-selected="true"]{background:#f2b632 !important;border-color:#f2b632 !important}
.stTabs [role="tab"][aria-selected="true"] p{color:#1a1a1a !important;font-weight:700 !important}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"]{display:none !important}
/* κάρτες */
.card{background:#171d28;border:1px solid #263042;border-radius:16px;padding:16px 18px;margin:12px 0;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.news{border-left:4px solid #2f7dd1}
.news.pin{border-left-color:#f2b632}
.news .t{font-weight:700;font-size:1.08rem}
.news .d{color:#8b96a8;font-size:.85rem;margin-top:2px}
.news .b{margin-top:8px;line-height:1.55}
.next{display:flex;gap:16px;align-items:stretch;border:2px solid #f2b632;
  background:linear-gradient(135deg,rgba(242,182,50,.12),rgba(242,182,50,.03))}
.cal{flex:0 0 74px;border-radius:14px;background:#f2b632;color:#1a1a1a;text-align:center;display:flex;flex-direction:column;
  justify-content:center;padding:6px 0;box-shadow:0 4px 12px rgba(242,182,50,.25)}
.cal .m{font-size:.72rem;font-weight:800;letter-spacing:1px}
.cal .n{font-size:2rem;font-weight:800;line-height:1}
.cal .w{font-size:.72rem;font-weight:600}
.next .info{flex:1;min-width:0}
.badge{display:inline-block;background:rgba(242,182,50,.18);color:#f2c14e;font-weight:700;border-radius:999px;
  padding:2px 10px;font-size:.78rem;letter-spacing:.5px}
.big{font-size:1.3rem;font-weight:800;margin:.35rem 0 .25rem;line-height:1.2}
.ln{color:#d6dbe3;margin:2px 0}
.muted{color:#8b96a8;font-size:.92rem}
.going{color:#9de0bd;font-weight:600;font-size:.9rem;margin:2px 0 8px}
/* πρόγραμμα σαν χρονολόγιο */
.tl{border-left:2px solid #2f7dd1;margin:8px 0 8px 8px;padding-left:18px}
.tl .it{position:relative;margin:0 0 14px}
.tl .it:before{content:"";position:absolute;left:-25px;top:5px;width:12px;height:12px;border-radius:50%;background:#f2b632;
  box-shadow:0 0 0 3px #11141a}
.tl .h{color:#f2c14e;font-weight:700;font-size:.9rem}
/* επαφές */
.ct{display:flex;align-items:center;gap:12px}
.ct .av{flex:0 0 42px;height:42px;border-radius:50%;background:#1d4f91;display:flex;align-items:center;justify-content:center;font-weight:800}
/* κουμπιά */
.stButton button, .stDownloadButton button, .stLinkButton a{border-radius:12px !important;font-weight:600 !important;min-height:44px}
.stButton button[kind="primary"], [data-testid="stBaseButton-primary"]{color:#1a1a1a !important;border:none !important}
h2, h3{font-weight:800 !important;letter-spacing:-.3px}
[data-testid="stExpander"]{border-radius:14px;border-color:#263042}
.foot{text-align:center;color:#6c778a;font-size:.85rem;margin-top:32px}
@media (max-width:640px){
  .hero{padding:18px 16px}.hero h1{font-size:1.3rem}.hero .lg{flex-basis:52px;height:52px;font-size:28px}
  .cal{flex-basis:62px}.cal .n{font-size:1.7rem}.big{font-size:1.15rem}
}
</style>""", unsafe_allow_html=True)

st.markdown('<div class="hero"><div class="lg">%s</div><div class="tx"><h1>%s</h1><p>%s</p></div></div>'
            % (logo_html(), APP_TITLE, SLOGAN), unsafe_allow_html=True)


# ======================================================================= αρχικά δεδομένα (μόνο την 1η φορά)
def seed():
    if len(T("events")) or len(T("news")) or len(T("members")):
        return
    t = today()
    sat = t + timedelta(days=(5 - t.weekday()) % 7 or 7)
    add("events", title="Σαββατιάτικη συνάντηση", date=str(sat), time="11:00", end_time="13:00",
        place="Πνευματικό Κέντρο Μητρόπολης", bring="Καλή διάθεση!", description="Παιχνίδια, κουβέντα και κέρασμα.")
    add("news", title="Καλώς ήρθατε στη νέα εφαρμογή!", date=str(t),
        body="Εδώ θα βρίσκετε όλες τις δράσεις μας. Πατήστε «Θα έρθω» στην επόμενη δράση!", pinned="ΝΑΙ")
    add("news", title="Κάλεσμα για Παρέλαση την 28η Οκτωβρίου", date="2026-10-28",
        body="Για δήλωση συμμετοχής επικοινωνήστε με τον ομαδάρχη σας. Σας περιμένουμε όλους. ΕΛΑ ΟΠΩΣ ΕΙΣΑΙ!!!!",
        until="2026-10-28")
    for d, tm, a in [("Σάββατο", "11:00", "Υποδοχή - προσευχή"), ("Σάββατο", "11:15", "Θέμα της ημέρας"),
                     ("Σάββατο", "12:00", "Παιχνίδια / υποομάδες"), ("Σάββατο", "12:45", "Κέρασμα")]:
        add("program", day=d, time=tm, activity=a)
    add("contacts", name="Ιερά Μητρόπολη Σιδηροκάστρου", role="Γραμματεία", phone="")
    add("contacts", name="Υπεύθυνος ΧΜΟ", role="Ομαδάρχης", phone="")
    for n, dsc in [("Θεατρική ομάδα", "Ετοιμάζουμε τη γιορτή των Χριστουγέννων"),
                   ("Εθελοντισμός", "Βοήθεια στο συσσίτιο και σε όποιον χρειάζεται"),
                   ("Φωτογραφία & social", "Φωτογραφίζουμε τις δράσεις (με προσοχή στα πρόσωπα)")]:
        add("groups", name=n, description=dsc)
    add("polls", question="Πού να πάμε την επόμενη εκδρομή;", options="Βουνό Μπέλες|Λίμνη Κερκίνη|Θεσσαλονίκη",
        active="ΝΑΙ")
    add("quiz", question="Ποια μέρα γιορτάζουμε τη Γέννηση του Χριστού;", options="24 Δεκεμβρίου|25 Δεκεμβρίου|6 Ιανουαρίου",
        correct="25 Δεκεμβρίου", explain="Τα Χριστούγεννα γιορτάζονται στις 25 Δεκεμβρίου.", active="ΝΑΙ")
    add("members", code="123456", name="Δοκιμαστικό Μέλος", team="Α΄", active="ΝΑΙ")


@st.cache_resource
def seed_once():
    with _LOCK:
        seed()
    return True


seed_once()
if isinstance(STORE, LocalStore) and is_admin():
    st.warning("Τα δεδομένα αποθηκεύονται σε τοπικό αρχείο. Στο Streamlit Cloud σβήνονται σε κάθε επανεκκίνηση - "
               "σύνδεσε Google Sheet (δες ΟΔΗΓΙΕΣ).")

# ======================================================================= καρτέλες
tabs = st.tabs(["🏠 Αρχική", "📅 Πρόγραμμα", "🙋 Υποομάδες", "🗳️ Ψηφοφορία", "❓ Quiz",
                "🖼️ Φωτογραφίες", "💡 Ιδέες", "📞 Τηλέφωνα", "⚙️"])

# ----------------------------------------------------------------- 🏠 Αρχική
with tabs[0]:
    ev = T("events")
    ev["_d"] = ev["date"].map(pdate)
    up = ev[ev["_d"].map(lambda d: d is not None and d >= today())].sort_values(["_d", "time"])
    if len(up):
        e = up.iloc[0]
        dd = e["_d"]
        st.markdown('<div class="card next"><div class="cal"><div class="m">%s</div><div class="n">%d</div><div class="w">%s</div></div>'
                    '<div class="info"><span class="badge">ΕΠΟΜΕΝΗ ΔΡΑΣΗ · %s</span><div class="big">%s</div>%s%s%s%s</div></div>' % (
                        MONTHS_SHORT[dd.month - 1], dd.day, DAYS[dd.weekday()], up_noacc(countdown(dd)), H(e["title"]),
                        ('<div class="ln">🕐 %s%s</div>' % (H(e["time"]), ("–" + H(e["end_time"])) if e["end_time"] else "")) if e["time"] else "",
                        ('<div class="ln">📍 %s</div>' % H(e["place"])) if e["place"] else "",
                        ('<div class="ln">🎒 Να φέρεις: %s</div>' % H(e["bring"])) if e["bring"] else "",
                        ('<div class="muted" style="margin-top:6px">%s</div>' % H(e["description"])) if e["description"] else ""),
                    unsafe_allow_html=True)
        show_image(e["image"])
        rs = T("rsvps")
        going = rs[rs["event_id"] == e["id"]]
        b1, b2, b3 = st.columns(3)
        m = member()
        if m:
            mine = going[going["member"] == m["code"]]
            if len(mine):
                if b1.button("✅ Έρχομαι · ακύρωση", use_container_width=True):
                    delete_where("rsvps", event_id=e["id"], member=m["code"])
                    st.rerun()
            elif b1.button("✋ Θα έρθω!", type="primary", use_container_width=True):
                add("rsvps", event_id=e["id"], member=m["code"], name=m["name"], ts=datetime.now(TZ).isoformat()[:16])
                st.balloons()
                st.rerun()
        else:
            b1.button("✋ Θα έρθω!", disabled=True, use_container_width=True,
                      help="Κάνε είσοδο με τον κωδικό σου (πιο κάτω)")
        b2.download_button("📆 Στο ημερολόγιο", ics_for(e), file_name="xmo_drasi.ics", mime="text/calendar",
                           use_container_width=True)
        if map_url(e):
            b3.link_button("🗺️ Χάρτης", map_url(e), use_container_width=True)
        st.markdown('<div class="going">👥 %s</div>' % (
            "Γίνε ο πρώτος που λέει «θα έρθω»!" if not len(going) else
            ("1 έχει πει «θα έρθω»" if len(going) == 1 else "%d έχουν πει «θα έρθω»" % len(going))), unsafe_allow_html=True)
        if not m:
            with st.expander("👤 Είσοδος μέλους (για «Θα έρθω», ψηφοφορία, φωτογραφίες)"):
                login_box("home")
    else:
        st.info("Δεν έχει ανακοινωθεί ακόμα η επόμενη δράση.")

    st.subheader("📢 Ανακοινώσεις")
    nw = T("news")
    nw["_d"] = nw["date"].map(pdate)
    nw["_u"] = nw["until"].map(pdate)

    def is_current(r):
        if yes(r["pinned"]):
            return True
        if r["_u"]:
            return r["_u"] >= today()
        return r["_d"] is None or (today() - r["_d"]).days <= 30

    nw["_cur"] = nw.apply(is_current, axis=1) if len(nw) else []
    cur = nw[nw["_cur"] == True].sort_values(["pinned", "date"], ascending=[False, False]) if len(nw) else nw  # noqa
    old = nw[nw["_cur"] == False].sort_values("date", ascending=False) if len(nw) else nw  # noqa
    if not len(cur):
        st.caption("Καμία νέα ανακοίνωση.")
    for _, n in cur.iterrows():
        st.markdown('<div class="card news%s"><div class="t">%s%s</div><div class="d">%s</div><div class="b">%s</div></div>' % (
            " pin" if yes(n["pinned"]) else "", "📌 " if yes(n["pinned"]) else "", H(n["title"]), nice_date(n["_d"]),
            H(n["body"]).replace("\n", "<br>")), unsafe_allow_html=True)
        if n["image"]:
            with st.expander("🖼️ Φωτογραφία"):
                show_image(n["image"])
    if len(old):
        with st.expander("🗂️ Παλιότερες ανακοινώσεις (%d)" % len(old)):
            for _, n in old.iterrows():
                st.markdown("**%s** · %s  \n%s" % (n["title"], nice_date(n["_d"]), n["body"]))

# ----------------------------------------------------------------- 📅 Πρόγραμμα
with tabs[1]:
    st.subheader("Επόμενες δράσεις")
    if len(up):
        for _, e in up.iterrows():
            with st.container(border=True):
                st.markdown("**%s** · %s  \n📅 %s %s  %s" % (
                    e["title"], countdown(e["_d"]), nice_date(e["_d"]), ("· 🕐 " + e["time"]) if e["time"] else "",
                    ("  \n📍 " + e["place"]) if e["place"] else ""))
                st.download_button("📆 Στο ημερολόγιο", ics_for(e), file_name="xmo_%s.ics" % e["id"],
                                   mime="text/calendar", key="ics_" + e["id"])
    else:
        st.caption("Δεν υπάρχουν προγραμματισμένες δράσεις.")
    st.subheader("Πρόγραμμα Σαββάτου")
    pr = T("program")
    if len(pr):
        for day in pr["day"].unique():
            if len(pr["day"].unique()) > 1:
                st.markdown("**%s**" % day)
            items = "".join('<div class="it"><div class="h">%s</div><div>%s</div>%s</div>' % (
                H(r["time"]), H(r["activity"]), ('<div class="muted">%s</div>' % H(r["note"])) if r["note"] else "")
                for _, r in pr[pr["day"] == day].sort_values("time").iterrows())
            st.markdown('<div class="tl">%s</div>' % items, unsafe_allow_html=True)
    else:
        st.caption("Δεν έχει οριστεί πρόγραμμα.")

# ----------------------------------------------------------------- 🙋 Υποομάδες
with tabs[2]:
    st.subheader("Υποομάδες εργασιών")
    gr, su = T("groups"), T("signups")
    m = member()
    for _, g in gr.iterrows():
        mem_in = su[su["group_id"] == g["id"]]
        with st.container(border=True):
            st.markdown("**%s**  \n%s%s" % (g["name"], g["description"],
                                            ("  \n👤 Υπεύθυνος: " + g["leader"]) if g["leader"] else ""))
            st.caption("👥 %d μέλη" % len(mem_in))
            if m:
                if len(mem_in[mem_in["member"] == m["code"]]):
                    if st.button("✅ Είμαι μέσα · αποχώρηση", key="gout" + g["id"]):
                        delete_where("signups", group_id=g["id"], member=m["code"])
                        st.rerun()
                elif st.button("🙋 Θέλω να συμμετέχω", key="gin" + g["id"]):
                    add("signups", group_id=g["id"], member=m["code"], name=m["name"], ts=datetime.now(TZ).isoformat()[:16])
                    st.rerun()
    if not m:
        st.info("Για να δηλώσεις συμμετοχή, κάνε είσοδο με τον κωδικό σου.")
        login_box("groups")

# ----------------------------------------------------------------- 🗳️ Ψηφοφορία
with tabs[3]:
    st.subheader("Ψηφοφορία")
    polls = T("polls")
    polls = polls[polls["active"].map(yes)]
    if not len(polls):
        st.caption("Δεν υπάρχει ενεργή ψηφοφορία.")
    elif not login_box("poll"):
        st.info("Ψηφίζουν μόνο τα μέλη (μία ψήφος ο καθένας).")
    else:
        m = member()
        votes = T("votes")
        for _, p in polls.iterrows():
            opts = [o.strip() for o in p["options"].split("|") if o.strip()]
            pv = votes[votes["poll_id"] == p["id"]]
            with st.container(border=True):
                st.markdown("**%s**" % p["question"])
                mine = pv[pv["member"] == m["code"]]
                if len(mine):
                    st.success("Ψήφισες: %s" % mine.iloc[0]["option"])
                    tot = max(1, len(pv))
                    for o in opts:
                        n = int((pv["option"] == o).sum())
                        st.progress(n / tot, text="%s — %d ψήφοι" % (o, n))
                else:
                    ch = st.radio("Διάλεξε:", opts, key="pv" + p["id"], index=None)
                    if st.button("Ψήφισε", key="pb" + p["id"], disabled=ch is None, type="primary"):
                        add("votes", poll_id=p["id"], member=m["code"], option=ch, ts=datetime.now(TZ).isoformat()[:16])
                        st.rerun()

# ----------------------------------------------------------------- ❓ Quiz
with tabs[4]:
    st.subheader("Ερώτηση της εβδομάδας")
    qz = T("quiz")
    qz = qz[qz["active"].map(yes)]
    if not len(qz):
        st.caption("Δεν υπάρχει ερώτηση αυτή τη στιγμή.")
    for _, q in qz.iterrows():
        opts = [o.strip() for o in q["options"].split("|") if o.strip()]
        with st.container(border=True):
            st.markdown("**%s**" % q["question"])
            a = st.radio("Η απάντησή σου:", opts, key="qa" + q["id"], index=None)
            if st.button("Έλεγχος", key="qb" + q["id"], disabled=a is None):
                if a == q["correct"].strip():
                    st.success("Σωστά! 🎉 " + q["explain"])
                    st.balloons()
                else:
                    st.error("Όχι ακριβώς. " + q["explain"])

# ----------------------------------------------------------------- 🖼️ Φωτογραφίες
with tabs[5]:
    st.subheader("Φωτογραφίες")
    if login_box("photos"):
        al = T("albums")
        al["_d"] = al["date"].map(pdate)
        if not len(al):
            st.caption("Δεν υπάρχουν άλμπουμ ακόμα.")
        for _, a in al.sort_values("date", ascending=False).iterrows():
            urls = [u.strip() for u in a["urls"].replace(",", "\n").split("\n") if u.strip()]
            with st.expander("📁 %s · %s (%d)" % (a["title"], nice_date(a["_d"]), len(urls))):
                cols = st.columns(3)
                for i, u in enumerate(urls):
                    with cols[i % 3]:
                        show_image(u)
        st.caption("Οι φωτογραφίες φαίνονται μόνο στα μέλη. Μην τις μοιράζεσαι έξω από την ομάδα.")
    else:
        st.info("Οι φωτογραφίες φαίνονται μόνο στα μέλη.")

# ----------------------------------------------------------------- 💡 Ιδέες
with tabs[6]:
    st.subheader("Κουτί ιδεών")
    st.write("Έχεις ιδέα για δράση, εκδρομή ή θέμα συζήτησης; Γράψ' την εδώ - και ανώνυμα.")
    with st.form("idea", clear_on_submit=True):
        txt = st.text_area("Η ιδέα σου", max_chars=600)
        nm = st.text_input("Όνομα (προαιρετικό)")
        if st.form_submit_button("Στείλε 💡") and txt.strip():
            add("ideas", text=txt.strip(), name=nm.strip(), ts=datetime.now(TZ).isoformat()[:16])
            st.success("Ευχαριστούμε! Η ιδέα σου στάλθηκε στους ομαδάρχες.")

# ----------------------------------------------------------------- 📞 Τηλέφωνα
with tabs[7]:
    st.subheader("Χρήσιμα τηλέφωνα")
    for _, c in T("contacts").iterrows():
        cc1, cc2 = st.columns([3, 1])
        cc1.markdown('<div class="ct"><div class="av">%s</div><div><b>%s</b><div class="muted">%s</div></div></div>' % (
            H((c["name"].strip()[:1] or "?").upper()), H(c["name"]), H(c["role"])), unsafe_allow_html=True)
        ph = c["phone"].replace(" ", "")
        if ph:
            cc2.link_button("📞 " + c["phone"], "tel:" + ph, use_container_width=True)
    st.caption("Σε έκτακτη ανάγκη: 112")

# ----------------------------------------------------------------- ⚙️ Διαχείριση
with tabs[8]:
    if not is_admin():
        st.subheader("Διαχείριση")
        with st.form("adm"):
            pw = st.text_input("Κωδικός διαχειριστή", type="password")
            if st.form_submit_button("Είσοδος"):
                if pw == ADMIN_PASSWORD:
                    st.session_state["admin"] = True
                    st.rerun()
                else:
                    st.error("Λάθος κωδικός.")
        if ADMIN_PASSWORD == "admin2026":
            st.caption("⚠️ Ο κωδικός είναι ακόμα ο προεπιλεγμένος - άλλαξέ τον στα Secrets (ADMIN_PASSWORD).")
    else:
        top1, top2 = st.columns([3, 1])
        top1.subheader("Διαχείριση")
        if top2.button("Έξοδος διαχειριστή"):
            st.session_state["admin"] = False
            st.rerun()
        st.caption("Αποθήκευση σε: %s" % STORE.name)

        sec = st.radio("Τι θέλεις να κάνεις;", ["Νέα δράση", "Νέα ανακοίνωση", "Ποιοι έρχονται", "Ιδέες",
                                                "Ψηφοφορίες / Quiz", "Μέλη & κωδικοί", "Επεξεργασία όλων"],
                       horizontal=True)

        if sec == "Νέα δράση":
            with st.form("nev", clear_on_submit=True):
                t1 = st.text_input("Τίτλος *")
                c1, c2, c3 = st.columns(3)
                d1 = c1.date_input("Ημερομηνία", value=today(), format="DD/MM/YYYY")
                h1 = c2.text_input("Ώρα (π.χ. 11:00)", "11:00")
                h2 = c3.text_input("Λήξη (προαιρετικό)", "")
                pl = st.text_input("Τόπος")
                br = st.text_input("Να φέρουν (προαιρετικό)")
                ds = st.text_area("Περιγραφή")
                im = st.text_input("Φωτογραφία (link, προαιρετικό)")
                if st.form_submit_button("Δημοσίευση", type="primary") and t1.strip():
                    add("events", title=t1.strip(), date=str(d1), time=h1.strip(), end_time=h2.strip(),
                        place=pl.strip(), bring=br.strip(), description=ds.strip(), image=im.strip())
                    st.success("Δημοσιεύτηκε! Στείλε τώρα το link στην ομάδα Viber/WhatsApp.")

        elif sec == "Νέα ανακοίνωση":
            with st.form("nnw", clear_on_submit=True):
                t1 = st.text_input("Τίτλος *")
                bd = st.text_area("Κείμενο *")
                c1, c2 = st.columns(2)
                un = c1.date_input("Να φαίνεται μέχρι (προαιρετικό)", value=None, format="DD/MM/YYYY")
                pn = c2.checkbox("📌 Καρφιτσωμένη (πάντα πρώτη)")
                im = st.text_input("Φωτογραφία (link, προαιρετικό)")
                if st.form_submit_button("Δημοσίευση", type="primary") and t1.strip() and bd.strip():
                    add("news", title=t1.strip(), body=bd.strip(), date=str(today()), until=str(un) if un else "",
                        pinned="ΝΑΙ" if pn else "", image=im.strip())
                    st.success("Δημοσιεύτηκε!")

        elif sec == "Ποιοι έρχονται":
            ev_all = T("events")
            ev_all["_d"] = ev_all["date"].map(pdate)
            ev_all = ev_all.sort_values("date", ascending=False)
            rs = T("rsvps")
            for _, e in ev_all.iterrows():
                who = rs[rs["event_id"] == e["id"]]
                with st.expander("%s · %s · 👥 %d" % (e["title"], nice_date(e["_d"]), len(who))):
                    st.write(", ".join(who["name"]) or "Κανείς ακόμα.")
            st.markdown("**Υποομάδες**")
            su, gr = T("signups"), T("groups")
            for _, g in gr.iterrows():
                who = su[su["group_id"] == g["id"]]
                st.write("• %s (%d): %s" % (g["name"], len(who), ", ".join(who["name"]) or "-"))

        elif sec == "Ιδέες":
            idf = T("ideas")
            if not len(idf):
                st.caption("Καμία ιδέα ακόμα.")
            for _, r in idf.iloc[::-1].iterrows():
                st.markdown("💡 %s  \n_%s · %s_" % (r["text"], r["name"] or "ανώνυμα", r["ts"]))

        elif sec == "Ψηφοφορίες / Quiz":
            st.markdown("Οι επιλογές γράφονται χωρισμένες με **|** (π.χ. `Βουνό|Θάλασσα|Πόλη`). "
                        "Στη στήλη *active* γράψε **ΝΑΙ** για να φαίνεται.")
            pdf = st.data_editor(T("polls"), num_rows="dynamic", use_container_width=True, key="ed_polls",
                                 column_config={"id": None})
            if st.button("Αποθήκευση ψηφοφοριών"):
                save_df("polls", pdf)
                st.success("Αποθηκεύτηκε.")
            votes = T("votes")
            for _, p in T("polls").iterrows():
                pv = votes[votes["poll_id"] == p["id"]]
                if len(pv):
                    st.write("**%s** - %s" % (p["question"], ", ".join("%s: %d" % (o, n) for o, n in pv["option"].value_counts().items())))
            st.markdown("**Quiz** (στη στήλη *correct* γράψε τη σωστή απάντηση ακριβώς όπως στις επιλογές)")
            qdf = st.data_editor(T("quiz"), num_rows="dynamic", use_container_width=True, key="ed_quiz",
                                 column_config={"id": None})
            if st.button("Αποθήκευση quiz"):
                save_df("quiz", qdf)
                st.success("Αποθηκεύτηκε.")

        elif sec == "Μέλη & κωδικοί":
            st.markdown("Κάθε μέλος έχει **προσωπικό κωδικό** (για «Θα έρθω», ψηφοφορία, φωτογραφίες). "
                        "Για να κλείσεις έναν κωδικό, γράψε **ΟΧΙ** στο *active*.")
            with st.form("nmem", clear_on_submit=True):
                c1, c2 = st.columns([3, 1])
                nm = c1.text_input("Όνομα (π.χ. Γιώργος Π.)")
                tm = c2.text_input("Ομάδα")
                if st.form_submit_button("Νέο μέλος με κωδικό") and nm.strip():
                    existing = set(T("members")["code"])
                    code = str(random.randint(100000, 999999))
                    while code in existing:
                        code = str(random.randint(100000, 999999))
                    add("members", code=code, name=nm.strip(), team=tm.strip(), active="ΝΑΙ")
                    st.success("Ο κωδικός του/της %s είναι: **%s**" % (nm.strip(), code))
            mdf = st.data_editor(T("members"), num_rows="dynamic", use_container_width=True, key="ed_members")
            if st.button("Αποθήκευση μελών"):
                save_df("members", mdf)
                st.success("Αποθηκεύτηκε.")

        elif sec == "Επεξεργασία όλων":
            names = {"events": "Δράσεις", "news": "Ανακοινώσεις", "program": "Πρόγραμμα Σαββάτου",
                     "groups": "Υποομάδες", "albums": "Άλμπουμ φωτογραφιών", "contacts": "Τηλέφωνα"}
            tb = st.selectbox("Πίνακας", list(names), format_func=lambda k: names[k])
            hints = {"events": "Ημερομηνία σε μορφή 2026-12-20, ώρα 11:00.",
                     "news": "pinned = ΝΑΙ για καρφιτσωμένη · until = μέχρι πότε φαίνεται (2026-12-31).",
                     "albums": "Στο urls βάλε ένα link φωτογραφίας ανά γραμμή (ή χωρισμένα με κόμμα). "
                               "Μόνο φωτογραφίες με συγκατάθεση γονέων!",
                     "contacts": "Μόνο επίσημα τηλέφωνα (Μητρόπολη, ομαδάρχες) - ποτέ τηλέφωνα παιδιών."}
            if tb in hints:
                st.caption(hints[tb])
            edf = st.data_editor(T(tb), num_rows="dynamic", use_container_width=True, key="ed_" + tb,
                                 column_config={"id": None})
            if st.button("Αποθήκευση", type="primary"):
                save_df(tb, edf)
                st.success("Αποθηκεύτηκε.")

st.markdown('<div class="foot">☦ %s · %s</div>' % (APP_TITLE, SLOGAN), unsafe_allow_html=True)
