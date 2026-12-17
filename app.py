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
def _find_logo():
    """Βρίσκει το σήμα ό,τι όνομα κι αν έχει (logo.png, Logo.PNG, logo (1).png, logo.jpg...),
    στον ίδιο φάκελο με το app.py ή σε υποφάκελο images/static/assets."""
    base = os.path.dirname(os.path.abspath(__file__))
    for folder in (base, os.path.join(base, "images"), os.path.join(base, "static"), os.path.join(base, "assets")):
        try:
            names = sorted(os.listdir(folder))
        except Exception:
            continue
        for n in names:
            low = n.lower()
            if low.startswith("logo") and low.rsplit(".", 1)[-1] in ("png", "jpg", "jpeg", "webp"):
                return os.path.join(folder, n)
    return os.path.join(base, "logo.png")


LOGO = _find_logo()

st.set_page_config(page_title=APP_TITLE, page_icon=(LOGO if os.path.exists(LOGO) else "✝️"), layout="centered",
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
    "attendance": ["id", "event_id", "member", "name"],
    "answers":  ["id", "quiz_id", "member", "correct", "ts"],
    "words":    ["id", "date", "text", "source"],
    "feasts":   ["id", "day", "text"],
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
        gc = gspread.service_account_from_dict(gcp_credentials())
        self.sh = gc.open_by_key(sheet_id())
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


def sheet_id():
    """Δέχεται είτε σκέτο το ID είτε ολόκληρο το link του Google Sheet."""
    import re
    raw = str(secret("SHEET_ID", "")).strip().strip('"').strip("'")
    m = re.search(r"/d/([A-Za-z0-9_-]{20,})", raw)
    if m:
        return m.group(1)
    m = re.search(r"[A-Za-z0-9_-]{25,}", raw)
    return m.group(0) if m else raw


def gcp_credentials():
    """Το κλειδί του Google: είτε ολόκληρο το JSON όπως είναι (GCP_JSON = '''...'''),
    είτε σε μορφή [gcp_service_account]."""
    raw = secret("GCP_JSON")
    if raw:
        return json.loads(str(raw).strip())
    return dict(st.secrets["gcp_service_account"])


# ======================================================================= Google Drive (φωτογραφίες / βίντεο)
# Οι φωτογραφίες μένουν ΙΔΙΩΤΙΚΕΣ στο Drive σου: ο φάκελος κοινοποιείται ΜΟΝΟ στο email της εφαρμογής
# και η εφαρμογή τις δείχνει μόνο σε συνδεδεμένα μέλη.
IMG_EXT = ("jpg", "jpeg", "png", "webp", "gif", "heic")
VID_EXT = ("mp4", "mov", "m4v", "webm")
MAX_VIDEO_MB = 60


def has_google():
    return bool(secret("GCP_JSON") or secret("gcp_service_account"))


@st.cache_resource
def drive_session():
    from google.oauth2 import service_account
    from google.auth.transport.requests import AuthorizedSession
    cr = service_account.Credentials.from_service_account_info(
        gcp_credentials(), scopes=["https://www.googleapis.com/auth/drive.readonly"])
    return AuthorizedSession(cr)


def drive_id(link):
    import re
    m = re.search(r"/folders/([A-Za-z0-9_-]{10,})", link) or re.search(r"/d/([A-Za-z0-9_-]{10,})", link) \
        or re.search(r"[?&]id=([A-Za-z0-9_-]{10,})", link)
    return m.group(1) if m else ""


@st.cache_data(ttl=300, show_spinner=False)
def drive_list(folder_id):
    out, token = [], None
    while True:
        params = {"q": "'%s' in parents and trashed=false" % folder_id, "pageSize": 200,
                  "fields": "nextPageToken,files(id,name,mimeType,size)", "orderBy": "name",
                  "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}
        if token:
            params["pageToken"] = token
        r = drive_session().get("https://www.googleapis.com/drive/v3/files", params=params, timeout=30)
        r.raise_for_status()
        j = r.json()
        out += j.get("files", [])
        token = j.get("nextPageToken")
        if not token:
            return out


@st.cache_data(ttl=300, show_spinner=False)
def drive_meta(file_id):
    r = drive_session().get("https://www.googleapis.com/drive/v3/files/" + file_id,
                            params={"fields": "id,name,mimeType,size", "supportsAllDrives": "true"}, timeout=30)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=3600, max_entries=400, show_spinner=False)
def drive_image(file_id):
    """Κατεβάζει τη φωτογραφία και τη μικραίνει (για να φορτώνει γρήγορα στο κινητό)."""
    import io
    from PIL import Image, ImageOps
    try:                                   # φωτογραφίες iPhone (.HEIC)
        from pillow_heif import register_heif_opener
        register_heif_opener()
    except Exception:
        pass
    r = drive_session().get("https://www.googleapis.com/drive/v3/files/%s" % file_id,
                            params={"alt": "media", "supportsAllDrives": "true"}, timeout=60)
    r.raise_for_status()
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert("RGB")
        im.thumbnail((1400, 1400))
        b = io.BytesIO()
        im.save(b, format="JPEG", quality=82)
        return b.getvalue()
    except Exception:
        return r.content


@st.cache_data(ttl=3600, max_entries=8, show_spinner=False)
def drive_video(file_id):
    r = drive_session().get("https://www.googleapis.com/drive/v3/files/%s" % file_id,
                            params={"alt": "media", "supportsAllDrives": "true"}, timeout=180)
    r.raise_for_status()
    return r.content


def media_items(links):
    """Από τα links ενός άλμπουμ φτιάχνει λίστα (είδος, πηγή, όνομα)."""
    items, errs = [], []
    for u in links:
        low = u.lower()
        try:
            if "youtube.com" in low or "youtu.be" in low or "vimeo.com" in low:
                items.append(("video_url", u, ""))
            elif "drive.google.com" in low and "/folders/" in low:
                for f in drive_list(drive_id(u)):
                    ext = f["name"].lower().rsplit(".", 1)[-1]
                    if f["mimeType"].startswith("image/") or ext in IMG_EXT:
                        items.append(("drive_img", f["id"], f["name"]))
                    elif f["mimeType"].startswith("video/") or ext in VID_EXT:
                        items.append(("drive_vid", f["id"], f["name"] + "|" + str(f.get("size", "0"))))
            elif "drive.google.com" in low or "docs.google.com" in low:
                f = drive_meta(drive_id(u))
                if f["mimeType"].startswith("video/"):
                    items.append(("drive_vid", f["id"], f["name"] + "|" + str(f.get("size", "0"))))
                else:
                    items.append(("drive_img", f["id"], f["name"]))
            elif low.startswith("http"):
                ext = low.split("?")[0].rsplit(".", 1)[-1]
                items.append(("video_url" if ext in VID_EXT else "img_url", u, ""))
        except Exception as e:  # noqa
            msg = str(e)
            if "404" in msg or "403" in msg:
                msg = "δεν έχει κοινοποιηθεί στο email της εφαρμογής"
            errs.append("%s → %s" % (u[:60], msg[:120]))
    return items, errs


def sa_email():
    try:
        return gcp_credentials().get("client_email", "")
    except Exception:
        return ""


@st.cache_resource
def get_store():
    """Επιστρέφει (αποθήκευση, μήνυμα σφάλματος σύνδεσης)."""
    if secret("SHEET_ID") and (secret("GCP_JSON") or secret("gcp_service_account")):
        try:
            s_ = SheetStore()
            s_.ws("members")            # δοκιμή ότι έχει πρόσβαση
            return s_, ""
        except Exception as e:  # noqa
            return LocalStore(), "%s: %s" % (type(e).__name__, e)
    return LocalStore(), ""



STORE, STORE_ERR = get_store()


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
        row = mem[(mem["code"].str.strip() == code.strip()) & mem["active"].map(lambda v: v == "" or yes(v)).astype(bool)]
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


LOGO_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>
<defs><radialGradient id='g' cx='50%' cy='40%' r='60%'><stop offset='0' stop-color='#ffe29a'/><stop offset='1' stop-color='#f2b632'/></radialGradient></defs>
<circle cx='50' cy='50' r='48' fill='#0f2f5c' stroke='url(#g)' stroke-width='4'/>
<g stroke='#f2b632' stroke-width='2' opacity='.55'>
<line x1='50' y1='10' x2='50' y2='20'/><line x1='22' y1='22' x2='29' y2='29'/><line x1='78' y1='22' x2='71' y2='29'/>
<line x1='12' y1='48' x2='22' y2='48'/><line x1='88' y1='48' x2='78' y2='48'/></g>
<g fill='url(#g)'><rect x='46' y='22' width='8' height='44' rx='2'/><rect x='33' y='33' width='34' height='8' rx='2'/>
<rect x='38' y='25' width='24' height='5' rx='2'/><rect x='37' y='52' width='26' height='5' rx='2' transform='rotate(-18 50 54)'/></g>
<text x='50' y='86' text-anchor='middle' font-family='Arial' font-weight='800' font-size='14' fill='#ffffff' letter-spacing='2'>ΧΜΟ</text></svg>"""

HERO_BG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 800 220' preserveAspectRatio='xMidYMax slice'>
<circle cx='640' cy='150' r='70' fill='#f2b632' opacity='.22'/><circle cx='640' cy='150' r='42' fill='#f2b632' opacity='.30'/>
<path d='M0 190 L90 120 L150 160 L250 70 L330 140 L400 100 L470 150 L560 80 L650 150 L720 110 L800 150 L800 220 L0 220Z' fill='#0b2447' opacity='.55'/>
<path d='M0 205 L120 160 L210 190 L320 140 L430 185 L540 150 L640 190 L740 160 L800 180 L800 220 L0 220Z' fill='#081a33' opacity='.7'/></svg>"""


def svg_uri(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()


def logo_html():
    if os.path.exists(LOGO):
        with open(LOGO, "rb") as f:
            ext = LOGO.lower().rsplit(".", 1)[-1]
            mime = {"jpg": "jpeg", "jpeg": "jpeg", "webp": "webp"}.get(ext, "png")
            return '<img src="data:image/%s;base64,%s">' % (mime, base64.b64encode(f.read()).decode())
    return '<img src="%s">' % svg_uri(LOGO_SVG)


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
@keyframes up{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.card,.hero{animation:up .45s ease both}
.hero{background-size:cover !important}
.hero .lg{background:transparent;border:none;flex-basis:84px;height:84px}
.hero .lg img{border-radius:50%;box-shadow:0 6px 18px rgba(0,0,0,.35)}
.today{display:flex;gap:12px;align-items:flex-start}
.today .ic{font-size:1.6rem}
.verse{font-style:italic;font-size:1.05rem;line-height:1.5}
.verse .src{font-style:normal;color:#f2c14e;font-size:.85rem;margin-top:4px}
.calg{width:100%;border-collapse:separate;border-spacing:4px;table-layout:fixed}
.calg, .calg tr, .calg td, .calg th{border:none !important}
.calg th{color:#8b96a8;font-size:.75rem;font-weight:700;padding:2px 0}
.calg td{background:#171d28;border-radius:10px;height:52px;vertical-align:top;padding:5px 6px;font-size:.85rem;position:relative}
.calg td.o{background:transparent}
.calg td.t{outline:2px solid #2f7dd1}
.calg td.e{background:rgba(242,182,50,.16)}
.calg td .dot{display:block;margin-top:4px;font-size:.65rem;line-height:1.1;color:#f2c14e;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.calg td .fe{display:block;font-size:.6rem;color:#9de0bd;line-height:1.1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.st-key-calnav [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:8px}
.st-key-calnav [data-testid="stColumn"], .st-key-calnav [data-testid="column"]{min-width:0 !important;width:auto !important}
.stat{display:flex;gap:10px;flex-wrap:wrap}
.stat div{flex:1;min-width:110px;background:#171d28;border:1px solid #263042;border-radius:14px;padding:12px;text-align:center}
.stat b{display:block;font-size:1.6rem;color:#f2c14e}
.bdg{display:inline-flex;flex-direction:column;align-items:center;width:84px;margin:6px;padding:10px 4px;border-radius:14px;
  background:#171d28;border:1px solid #263042;font-size:.75rem;text-align:center}
.bdg span{font-size:1.8rem}
.bdg.off{opacity:.3;filter:grayscale(1)}
.lb{display:flex;align-items:center;gap:10px;padding:8px 12px;border-radius:12px;background:#171d28;margin:5px 0}
.lb .r{width:26px;font-weight:800;color:#f2c14e}
.lb .p{margin-left:auto;font-weight:700}
.lb.me{outline:2px solid #f2b632}
@media (max-width:640px){.calg td{height:44px;padding:3px}.calg td .dot{font-size:0}.calg td .dot:before{content:"●";font-size:.7rem}.calg td .fe{display:none}}
@media (max-width:640px){
  .hero{padding:18px 16px}.hero h1{font-size:1.3rem}.hero .lg{flex-basis:68px !important;height:68px !important;font-size:28px}
  .cal{flex-basis:62px}.cal .n{font-size:1.7rem}.big{font-size:1.15rem}
}
</style>""", unsafe_allow_html=True)

st.markdown('<div class="hero" style="background:url(%s) bottom/cover no-repeat,'
            'linear-gradient(135deg,#0f2f5c 0%%,#1d4f91 55%%,#2f7dd1 100%%)"><div class="lg">%s</div>'
            '<div class="tx"><h1>%s</h1><p>%s</p></div></div>'
            % (svg_uri(HERO_BG), logo_html(), APP_TITLE, SLOGAN), unsafe_allow_html=True)


# ======================================================================= αρχικά δεδομένα (μόνο την 1η φορά)
# ======================================================================= εορτολόγιο
FIXED_FEASTS = {
    "01-01": "Περιτομή του Κυρίου · Αγ. Βασίλειος (Βασίλης, Βασιλική)",
    "01-06": "Θεοφάνεια (Φώτης, Φωτεινή)", "01-07": "Ιωάννης ο Πρόδρομος (Γιάννης, Ιωάννα)",
    "01-17": "Αγ. Αντώνιος (Αντώνης, Αντωνία)", "01-18": "Αγ. Αθανάσιος (Θανάσης, Αθανασία)",
    "01-25": "Γρηγόριος ο Θεολόγος (Γρηγόρης)", "01-30": "Τριών Ιεραρχών · γιορτή των γραμμάτων",
    "02-02": "Υπαπαντή του Κυρίου", "02-10": "Αγ. Χαράλαμπος (Χαράλαμπος, Μπάμπης)",
    "03-25": "Ευαγγελισμός της Θεοτόκου (Βαγγέλης, Ευαγγελία) · Εθνική επέτειος",
    "05-21": "Κωνσταντίνος και Ελένη", "06-29": "Απόστολοι Πέτρος και Παύλος",
    "06-30": "Σύναξη των Αγίων Αποστόλων", "07-20": "Προφήτης Ηλίας (Ηλίας)",
    "07-26": "Αγ. Παρασκευή (Παρασκευή, Βούλα)", "07-27": "Αγ. Παντελεήμων (Παντελής)",
    "08-06": "Μεταμόρφωση του Σωτήρος", "08-15": "Κοίμηση της Θεοτόκου (Μαρία, Παναγιώτης, Δέσποινα)",
    "09-14": "Ύψωση του Τιμίου Σταυρού (Σταύρος, Σταυρούλα)", "10-18": "Απόστολος Λουκάς",
    "10-26": "Αγ. Δημήτριος (Δημήτρης, Δήμητρα)", "10-28": "Εθνική επέτειος - «ΟΧΙ»",
    "11-08": "Σύναξη των Ταξιαρχών (Μιχάλης, Γαβριήλ, Αγγελική)", "11-11": "Αγ. Μηνάς",
    "11-21": "Εισόδια της Θεοτόκου (Μαρία, Παναγιώτα)", "11-25": "Αγ. Αικατερίνη (Κατερίνα)",
    "11-30": "Απόστολος Ανδρέας (Ανδρέας)", "12-04": "Αγ. Βαρβάρα", "12-06": "Αγ. Νικόλαος (Νίκος, Νικολέτα)",
    "12-09": "Σύλληψη της Αγ. Άννης (Άννα)", "12-12": "Αγ. Σπυρίδων (Σπύρος)", "12-15": "Αγ. Ελευθέριος (Λευτέρης)",
    "12-25": "Χριστούγεννα (Χρήστος, Χριστίνα)", "12-26": "Σύναξη της Θεοτόκου (Μανώλης, Εμμανουέλα)",
    "12-27": "Αγ. Στέφανος (Στέφανος, Στεφανία)",
}


def orthodox_easter(y):
    a, b, c = y % 4, y % 7, y % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    mo = (d + e + 114) // 31
    da = (d + e + 114) % 31 + 1
    return date(y, mo, da) + timedelta(days=13)


def feasts_on(d):
    out = []
    E = orthodox_easter(d.year)
    mov = {E - timedelta(days=48): "Καθαρά Δευτέρα", E - timedelta(days=2): "Μεγάλη Παρασκευή",
           E: "ΠΑΣΧΑ - Χριστός Ανέστη!", E + timedelta(days=1): "Δευτέρα του Πάσχα",
           E + timedelta(days=39): "Ανάληψη του Κυρίου", E + timedelta(days=49): "Πεντηκοστή",
           E + timedelta(days=50): "Αγίου Πνεύματος"}
    if d in mov:
        out.append(mov[d])
    geo = date(d.year, 4, 23)
    if (geo > E and d == geo) or (geo <= E and d == E + timedelta(days=1)):
        out.append("Αγ. Γεώργιος (Γιώργος, Γεωργία)")
    k = d.strftime("%m-%d")
    if k in FIXED_FEASTS:
        out.append(FIXED_FEASTS[k])
    try:
        for _, r in T("feasts").iterrows():
            if r["day"].strip() in (k, d.isoformat()):
                out.append(r["text"])
    except Exception:
        pass
    return out


# ======================================================================= πόντοι & παράσημα
BADGES = [(1, "🌱", "Πρώτη παρουσία"), (5, "⭐", "5 συναντήσεις"), (10, "🏅", "10 συναντήσεις"),
          (20, "🏆", "20 συναντήσεις"), (40, "👑", "40 συναντήσεις")]
QUIZ_BADGES = [(1, "🧠", "Πρώτη σωστή απάντηση"), (5, "📚", "5 σωστές"), (15, "🎓", "15 σωστές")]


def scores():
    """Πόντοι: 10 για κάθε παρουσία, 5 για κάθε σωστή απάντηση στο quiz."""
    mem = T("members")
    at = T("attendance")
    an = T("answers")
    rows = []
    for _, m in mem.iterrows():
        if m["active"] and not yes(m["active"]):
            continue
        na = int((at["member"] == m["code"]).sum())
        nq = int(((an["member"] == m["code"]) & (an["correct"] == "1")).sum())
        rows.append({"code": m["code"], "name": m["name"], "att": na, "quiz": nq, "pts": na * 10 + nq * 5})
    return sorted(rows, key=lambda r: -r["pts"])


# ======================================================================= μοίρασμα
def app_url():
    u = secret("APP_URL", "")
    if not u:
        try:
            u = st.context.url or ""
        except Exception:
            u = ""
    return u.split("?")[0]


def share_text(ev):
    return "📣 %s\n📅 %s%s%s\n\n%s" % (
        ev["title"], nice_date(pdate(ev["date"])), (" · 🕐 " + ev["time"]) if ev["time"] else "",
        ("\n📍 " + ev["place"]) if ev["place"] else "", (SLOGAN + " " + app_url()).strip())


def share_buttons(ev, key):
    from urllib.parse import quote
    t = quote(share_text(ev))
    c1, c2 = st.columns(2)
    for col, lab, url in ((c1, "💬 Viber", "viber://forward?text=" + t), (c2, "🟢 WhatsApp", "https://wa.me/?text=" + t)):
        try:
            col.link_button(lab, url, use_container_width=True, key="sh_%s_%s" % (key, lab[-2:]))
        except TypeError:
            col.markdown("[%s](%s)" % (lab, url))


def qr_png(url):
    import io
    import qrcode
    q = qrcode.QRCode(box_size=12, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    q.add_data(url)
    q.make(fit=True)
    img = q.make_image(fill_color="#0f2f5c", back_color="white")
    b = io.BytesIO()
    img.save(b, format="PNG")
    return b.getvalue()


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
    add("words", date=str(t), text="Ἀγαπήσεις τὸν πλησίον σου ὡς σεαυτόν.", source="Ματθ. 22, 39")


@st.cache_resource
def seed_once():
    with _LOCK:
        seed()
    return True


seed_once()
if (STORE.name == LocalStore.name) and is_admin():
    st.warning("Τα δεδομένα αποθηκεύονται σε τοπικό αρχείο. Στο Streamlit Cloud σβήνονται σε κάθε επανεκκίνηση - "
               "σύνδεσε Google Sheet (δες ΟΔΗΓΙΕΣ).")

# ======================================================================= καρτέλες
tabs = st.tabs(["🏠 Αρχική", "📅 Ημερολόγιο", "🙋 Υποομάδες", "🗳️ Ψηφοφορία", "❓ Quiz",
                "🏅 Εγώ", "🖼️ Φωτογραφίες", "💡 Ιδέες", "📞 Τηλέφωνα", "⚙️"])

# ----------------------------------------------------------------- 🏠 Αρχική
with tabs[0]:
    ev = T("events")
    ev["_d"] = ev["date"].map(pdate)
    up = ev[ev["_d"].map(lambda d: d is not None and d >= today()).astype(bool)].sort_values(["_d", "time"])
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
        with st.expander("📤 Μοίρασέ το στην παρέα"):
            share_buttons(e, "home")
        if not m:
            with st.expander("👤 Είσοδος μέλους (για «Θα έρθω», ψηφοφορία, πόντους, φωτογραφίες)"):
                login_box("home")
    else:
        st.info("Δεν έχει ανακοινωθεί ακόμα η επόμενη δράση.")

    # ☦ Σήμερα: γιορτή + λόγος της εβδομάδας
    fe = feasts_on(today())
    wd = T("words")
    wd["_d"] = wd["date"].map(pdate)
    wd = wd[wd["_d"].map(lambda d: d is not None and d <= today()).astype(bool)].sort_values("date", ascending=False)
    if fe or len(wd):
        html_ = '<div class="card">'
        if fe:
            html_ += '<div class="today"><div class="ic">🕯️</div><div><b>Σήμερα</b><div class="muted">%s</div></div></div>' % H(" · ".join(fe))
        if len(wd):
            w = wd.iloc[0]
            html_ += ('<div class="today" style="margin-top:%s"><div class="ic">📖</div><div class="verse">«%s»'
                      '<div class="src">%s</div></div></div>') % ("10px" if fe else "0", H(w["text"]), H(w["source"]))
        st.markdown(html_ + "</div>", unsafe_allow_html=True)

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
    import calendar as _cal
    if "cal_ym" not in st.session_state:
        st.session_state["cal_ym"] = (today().year, today().month)
    yy, mm = st.session_state["cal_ym"]
    try:
        _nav = st.container(key="calnav")
    except TypeError:
        _nav = st.container()
    n1, n2, n3 = _nav.columns([1, 3, 1], vertical_alignment="center")
    if n1.button("◀", key="calp", use_container_width=True):
        st.session_state["cal_ym"] = (yy - 1, 12) if mm == 1 else (yy, mm - 1)
        st.rerun()
    MONTHS_NOM = ["Ιανουάριος", "Φεβρουάριος", "Μάρτιος", "Απρίλιος", "Μάιος", "Ιούνιος", "Ιούλιος",
                  "Αύγουστος", "Σεπτέμβριος", "Οκτώβριος", "Νοέμβριος", "Δεκέμβριος"]
    n2.markdown("<h3 style='text-align:center;margin:0'>%s %d</h3>" % (MONTHS_NOM[mm - 1], yy), unsafe_allow_html=True)
    if n3.button("▶", key="caln", use_container_width=True):
        st.session_state["cal_ym"] = (yy + 1, 1) if mm == 12 else (yy, mm + 1)
        st.rerun()
    evm = ev[ev["_d"].map(lambda d: d is not None and d.year == yy and d.month == mm).astype(bool)].sort_values("date")
    byday = {}
    for _, e_ in evm.iterrows():
        byday.setdefault(e_["_d"].day, []).append(e_["title"])
    rows_ = ["<tr>" + "".join("<th>%s</th>" % d for d in ["Δε", "Τρ", "Τε", "Πε", "Πα", "Σα", "Κυ"]) + "</tr>"]
    for wk in _cal.Calendar(0).monthdayscalendar(yy, mm):
        cells = []
        for dn in wk:
            if not dn:
                cells.append('<td class="o"></td>')
                continue
            dd_ = date(yy, mm, dn)
            cls = ("t " if dd_ == today() else "") + ("e" if dn in byday else "")
            fe_ = feasts_on(dd_)
            cells.append('<td class="%s"><b>%d</b>%s%s</td>' % (
                cls, dn, "".join('<span class="dot">%s</span>' % H(x) for x in byday.get(dn, [])),
                ('<span class="fe">%s</span>' % H(fe_[0].split(" (")[0])) if fe_ else ""))
        rows_.append("<tr>" + "".join(cells) + "</tr>")
    st.markdown('<table class="calg">%s</table>' % "".join(rows_), unsafe_allow_html=True)
    st.caption("🟨 δράση · 🟦 σήμερα · με πράσινο οι γιορτές")
    st.subheader("Επόμενες δράσεις")
    if len(up):
        for _, e in up.iterrows():
            with st.container(border=True):
                st.markdown("**%s** · %s  \n📅 %s %s  %s" % (
                    e["title"], countdown(e["_d"]), nice_date(e["_d"]), ("· 🕐 " + e["time"]) if e["time"] else "",
                    ("  \n📍 " + e["place"]) if e["place"] else ""))
                st.download_button("📆 Στο ημερολόγιο", ics_for(e), file_name="xmo_%s.ics" % e["id"],
                                   mime="text/calendar", key="ics_" + e["id"])
                share_buttons(e, "pr" + e["id"])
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
    polls = polls[polls["active"].map(yes).astype(bool)]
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
    qz = qz[qz["active"].map(yes).astype(bool)]
    if not len(qz):
        st.caption("Δεν υπάρχει ερώτηση αυτή τη στιγμή.")
    for _, q in qz.iterrows():
        opts = [o.strip() for o in q["options"].split("|") if o.strip()]
        with st.container(border=True):
            st.markdown("**%s**" % q["question"])
            m = member()
            prev = None
            if m:
                an = T("answers")
                pa = an[(an["quiz_id"] == q["id"]) & (an["member"] == m["code"])]
                prev = pa.iloc[0] if len(pa) else None
            if prev is not None:
                if prev["correct"] == "1":
                    st.success("Το βρήκες! +5 πόντοι 🎉 " + q["explain"])
                else:
                    st.info("Έχεις απαντήσει. Σωστή απάντηση: %s. %s" % (q["correct"], q["explain"]))
                continue
            a = st.radio("Η απάντησή σου:", opts, key="qa" + q["id"], index=None)
            if st.button("Έλεγχος", key="qb" + q["id"], disabled=a is None):
                ok_ = a == q["correct"].strip()
                if m:
                    add("answers", quiz_id=q["id"], member=m["code"], correct="1" if ok_ else "0",
                        ts=datetime.now(TZ).isoformat()[:16])
                if ok_:
                    st.success("Σωστά! 🎉 " + q["explain"] + (" (+5 πόντοι)" if m else ""))
                    st.balloons()
                else:
                    st.error("Όχι ακριβώς. " + q["explain"])
    if not member():
        st.caption("💡 Κάνε είσοδο με τον κωδικό σου για να μαζεύεις πόντους από το quiz.")

# ----------------------------------------------------------------- 🏅 Εγώ
with tabs[5]:
    st.subheader("Η πρόοδός μου")
    if login_box("me"):
        m = member()
        sc = scores()
        mine = next((r for r in sc if r["code"] == m["code"]), {"att": 0, "quiz": 0, "pts": 0})
        rank = next((i + 1 for i, r in enumerate(sc) if r["code"] == m["code"]), "-")
        st.markdown('<div class="stat"><div><b>%d</b>πόντοι</div><div><b>%d</b>παρουσίες</div>'
                    '<div><b>%d</b>σωστά στο quiz</div><div><b>%s</b>θέση</div></div>' % (
                        mine["pts"], mine["att"], mine["quiz"], rank), unsafe_allow_html=True)
        st.markdown("#### Τα παράσημά μου")
        bd = "".join('<div class="bdg%s"><span>%s</span>%s</div>' % ("" if mine["att"] >= n else " off", ic, H(t))
                     for n, ic, t in BADGES)
        bd += "".join('<div class="bdg%s"><span>%s</span>%s</div>' % ("" if mine["quiz"] >= n else " off", ic, H(t))
                      for n, ic, t in QUIZ_BADGES)
        st.markdown(bd, unsafe_allow_html=True)
        nxt = next(((n, t) for n, _, t in BADGES if mine["att"] < n), None)
        if nxt:
            st.progress(min(1.0, mine["att"] / nxt[0]), text="Ακόμα %d παρουσίες για «%s»" % (nxt[0] - mine["att"], nxt[1]))
        st.markdown("#### 🏆 Κατάταξη")
        st.caption("10 πόντοι για κάθε παρουσία · 5 για κάθε σωστή απάντηση στο quiz")
        for i, r in enumerate(sc[:10]):
            if r["pts"] <= 0:
                break
            medal = {0: "🥇", 1: "🥈", 2: "🥉"}.get(i, str(i + 1))
            st.markdown('<div class="lb%s"><span class="r">%s</span>%s<span class="p">%d</span></div>' % (
                " me" if r["code"] == m["code"] else "", medal, H(r["name"]), r["pts"]), unsafe_allow_html=True)
        if not any(r["pts"] > 0 for r in sc):
            st.caption("Η κατάταξη ξεκινά με την πρώτη παρουσία!")
    else:
        st.info("Κάνε είσοδο για να δεις τους πόντους και τα παράσημά σου.")

# ----------------------------------------------------------------- 🖼️ Φωτογραφίες
with tabs[6]:
    st.subheader("Φωτογραφίες & βίντεο")
    if login_box("photos"):
        al = T("albums")
        al["_d"] = al["date"].map(pdate)
        if not len(al):
            st.caption("Δεν υπάρχουν άλμπουμ ακόμα.")
        else:
            al = al.sort_values("date", ascending=False)
            labels = {r["id"]: "📁 %s · %s" % (r["title"], nice_date(r["_d"])) for _, r in al.iterrows()}
            aid = st.selectbox("Άλμπουμ", list(labels), format_func=lambda k: labels[k])
            a_ = al[al["id"] == aid].iloc[0]
            links = [u.strip() for u in a_["urls"].replace(",", "\n").split("\n") if u.strip()]
            with st.spinner("Φόρτωση..."):
                items, errs = media_items(links)
            imgs = [i for i in items if i[0] in ("drive_img", "img_url")]
            vids = [i for i in items if i[0] in ("drive_vid", "video_url")]
            st.caption("%d φωτογραφίες · %d βίντεο" % (len(imgs), len(vids)))
            show_n = st.session_state.get("ph_n_" + aid, 24)
            cols = st.columns(3)
            for i, (kind, src, nm) in enumerate(imgs[:show_n]):
                with cols[i % 3]:
                    try:
                        st.image(drive_image(src) if kind == "drive_img" else src, use_container_width=True)
                    except Exception:
                        st.caption("⚠️ " + (nm or "φωτογραφία"))
            if len(imgs) > show_n:
                if st.button("Περισσότερες φωτογραφίες (%d ακόμα)" % (len(imgs) - show_n), key="more_" + aid):
                    st.session_state["ph_n_" + aid] = show_n + 24
                    st.rerun()
            for kind, src, nm in vids:
                if kind == "video_url":
                    st.video(src)
                    continue
                name, size = (nm.split("|") + ["0"])[:2]
                mb = int(size or 0) / 1048576
                st.markdown("🎬 **%s**%s" % (H(name), (" · %.0f MB" % mb) if mb else ""))
                if mb > MAX_VIDEO_MB:
                    st.caption("Πολύ μεγάλο για προβολή εδώ (πάνω από %d MB). Ανέβασέ το καλύτερα στο YouTube ως «Μη καταχωρημένο»." % MAX_VIDEO_MB)
                elif st.button("▶️ Προβολή", key="pv_" + src):
                    with st.spinner("Φόρτωση βίντεο..."):
                        st.video(drive_video(src))
            if errs and is_admin():
                st.warning("Δεν άνοιξαν:\n\n" + "\n\n".join(errs))
        st.caption("🔒 Οι φωτογραφίες φαίνονται μόνο στα μέλη. Μην τις μοιράζεσαι έξω από την ομάδα.")
    else:
        st.info("Οι φωτογραφίες φαίνονται μόνο στα μέλη.")

# ----------------------------------------------------------------- 💡 Ιδέες
with tabs[7]:
    st.subheader("Κουτί ιδεών")
    st.write("Έχεις ιδέα για δράση, εκδρομή ή θέμα συζήτησης; Γράψ' την εδώ - και ανώνυμα.")
    with st.form("idea", clear_on_submit=True):
        txt = st.text_area("Η ιδέα σου", max_chars=600)
        nm = st.text_input("Όνομα (προαιρετικό)")
        if st.form_submit_button("Στείλε 💡") and txt.strip():
            add("ideas", text=txt.strip(), name=nm.strip(), ts=datetime.now(TZ).isoformat()[:16])
            st.success("Ευχαριστούμε! Η ιδέα σου στάλθηκε στους ομαδάρχες.")

# ----------------------------------------------------------------- 📞 Τηλέφωνα
with tabs[8]:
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
with tabs[9]:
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
        if (STORE.name == LocalStore.name):
            with st.expander("⚠️ Γιατί δεν συνδέθηκε το Google Sheet; (έλεγχος)", expanded=True):
                def _ok(v):
                    return "✅ βρέθηκε" if v else "❌ δεν βρέθηκε"
                gj = secret("GCP_JSON")
                st.markdown("- **SHEET_ID** στα Secrets: %s\n- **GCP_JSON** στα Secrets: %s\n- **[gcp_service_account]**: %s" % (
                    _ok(secret("SHEET_ID")), _ok(gj), _ok(secret("gcp_service_account"))))
                if gj:
                    try:
                        cj = json.loads(str(gj).strip())
                        st.markdown("- Το JSON διαβάζεται: ✅  \n- Email για κοινοποίηση του Sheet (ως **Συντάκτης**):")
                        st.code(cj.get("client_email", "(λείπει το client_email)"), language=None)
                    except Exception as ex:
                        st.markdown("- Το JSON **δεν** διαβάζεται: ❌ `%s`  \n  (έλεγξε ότι επικόλλησες ολόκληρο το αρχείο, από το `{` ως το `}`, ανάμεσα σε `'''`)" % ex)
                sid = sheet_id()
                st.markdown("- SHEET_ID που χρησιμοποιείται: `%s…%s` (%d χαρακτήρες)" % (sid[:6], sid[-4:], len(sid)))
                if STORE_ERR:
                    st.error("Μήνυμα σύνδεσης: " + STORE_ERR[:300])
                    if "<!DOCTYPE" in STORE_ERR or "[-1]" in STORE_ERR:
                        st.info("Η Google απάντησε με σελίδα αντί για δεδομένα. Συνήθως σημαίνει: (1) δεν έχει ενεργοποιηθεί "
                                "το **Google Sheets API** στο έργο του Google Cloud, ή (2) το αρχείο είναι **Excel (.xlsx)** "
                                "ανεβασμένο στο Drive και όχι κανονικό Google Sheet - φτιάξε νέο κενό από το sheets.google.com.")
                    if "not supported for this document" in STORE_ERR:
                        st.info("Το αρχείο είναι Excel (.xlsx) στο Drive. Φτιάξε νέο κενό Google Sheet από το sheets.google.com.")
                    if "PermissionError" in STORE_ERR or "403" in STORE_ERR:
                        st.info("Το Sheet δεν έχει κοινοποιηθεί στο email παραπάνω, ή δεν ενεργοποιήθηκε το Google Sheets API.")
                    if "SpreadsheetNotFound" in STORE_ERR or "404" in STORE_ERR:
                        st.info("Λάθος SHEET_ID, ή το Sheet δεν έχει κοινοποιηθεί στο email παραπάνω.")
                if st.button("🔄 Δοκίμασε ξανά τη σύνδεση"):
                    get_store.clear()
                    _read_cached.clear()
                    st.rerun()

        sec = st.radio("Τι θέλεις να κάνεις;", ["Νέα δράση", "Νέα ανακοίνωση", "Ποιοι έρχονται", "Παρουσίες",
                                                "Ιδέες", "Ψηφοφορίες / Quiz", "Λόγος & γιορτές", "Μέλη & κωδικοί",
                                                "Φωτογραφίες", "QR & μοίρασμα", "Επεξεργασία όλων"],
                       horizontal=True)

        if sec == "Παρουσίες":
            st.caption("Σημείωσε ποιοι ήρθαν. Κάθε παρουσία δίνει 10 πόντους στο μέλος.")
            ev_all = T("events")
            ev_all["_d"] = ev_all["date"].map(pdate)
            ev_all = ev_all[ev_all["_d"].map(lambda d: d is not None and d <= today() + timedelta(days=1)).astype(bool)]
            ev_all = ev_all.sort_values("date", ascending=False)
            if not len(ev_all):
                st.info("Δεν υπάρχουν δράσεις που έγιναν.")
            else:
                labels = {r["id"]: "%s · %s" % (r["title"], nice_date(r["_d"])) for _, r in ev_all.iterrows()}
                eid = st.selectbox("Δράση", list(labels), format_func=lambda k: labels[k])
                mem = T("members")
                mem = mem[mem["active"].map(lambda v: v == "" or yes(v)).astype(bool)]
                names = {r["code"]: r["name"] for _, r in mem.iterrows()}
                at = T("attendance")
                cur_ = list(at[at["event_id"] == eid]["member"])
                if not cur_:
                    rs_ = T("rsvps")
                    cur_ = list(rs_[rs_["event_id"] == eid]["member"])
                    if cur_:
                        st.caption("Προσυμπληρώθηκε με όσους είχαν πει «θα έρθω».")
                sel_ = st.multiselect("Ήρθαν", list(names), default=[c for c in cur_ if c in names],
                                      format_func=lambda c: names[c], key="att_" + eid)
                if st.button("Αποθήκευση παρουσιών", type="primary"):
                    keep = at[at["event_id"] != eid]
                    new = pd.DataFrame([{"id": "", "event_id": eid, "member": c, "name": names[c]} for c in sel_],
                                       columns=TABLES["attendance"])
                    save_df("attendance", pd.concat([keep, new], ignore_index=True))
                    st.success("Αποθηκεύτηκαν %d παρουσίες." % len(sel_))

        if sec == "Λόγος & γιορτές":
            st.markdown("**Λόγος της εβδομάδας** - φαίνεται στην Αρχική από την ημερομηνία του και μετά "
                        "(μένει ο πιο πρόσφατος).")
            with st.form("nword", clear_on_submit=True):
                tx = st.text_area("Κείμενο (π.χ. ρητό από το Ευαγγέλιο)")
                c1, c2 = st.columns(2)
                so = c1.text_input("Πηγή (π.χ. Ματθ. 5, 9)")
                dt = c2.date_input("Από", value=today(), format="DD/MM/YYYY")
                if st.form_submit_button("Δημοσίευση", type="primary") and tx.strip():
                    add("words", date=str(dt), text=tx.strip(), source=so.strip())
                    st.success("Δημοσιεύτηκε.")
            st.markdown("**Δικές σας γιορτές / επέτειοι** (π.χ. ο πολιούχος). Ημέρα σε μορφή `12-06` "
                        "(κάθε χρόνο) ή `2027-03-14` (μία φορά). Οι μεγάλες γιορτές και το Πάσχα υπάρχουν ήδη.")
            fdf = st.data_editor(T("feasts"), num_rows="dynamic", use_container_width=True, key="ed_feasts",
                                 column_config={"id": None})
            if st.button("Αποθήκευση γιορτών"):
                save_df("feasts", fdf)
                st.success("Αποθηκεύτηκε.")

        if sec == "Φωτογραφίες":
            em = sa_email()
            st.markdown("""**Πώς ανεβάζεις φωτογραφίες και βίντεο**
1. Στο **Google Drive** (με τον Gmail της εφαρμογής ή τον δικό σου) φτιάξε έναν φάκελο, π.χ. *ΧΜΟ Φωτογραφίες*.
2. Κοινοποίησέ τον **μία φορά** στο παρακάτω email ως **Θεατή** - ΟΧΙ «Οποιοσδήποτε έχει τον σύνδεσμο».
3. Μέσα του φτιάχνεις υποφάκελο για κάθε δράση και ανεβάζεις εκεί φωτογραφίες/βίντεο (και από το κινητό, με την εφαρμογή Drive).
4. Εδώ φτιάχνεις άλμπουμ και βάζεις το link του υποφακέλου. Ό,τι προσθέτεις μετά στον φάκελο εμφανίζεται μόνο του.""")
            if em:
                st.code(em, language=None)
            else:
                st.warning("Δεν έχει συνδεθεί λογαριασμός Google - δουλεύουν μόνο links YouTube / δημόσιες εικόνες.")
            st.caption("Βίντεο: μικρά (έως %d MB) παίζουν από το Drive. Για μεγαλύτερα, ανέβασέ τα στο YouTube ως "
                       "«Μη καταχωρημένο» και βάλε το link." % MAX_VIDEO_MB)
            with st.form("nalb", clear_on_submit=True):
                t1 = st.text_input("Τίτλος άλμπουμ *", placeholder="π.χ. Εκδρομή στην Κερκίνη")
                d1 = st.date_input("Ημερομηνία", value=today(), format="DD/MM/YYYY")
                lk = st.text_area("Link φακέλου Drive (ή links YouTube / φωτογραφιών, ένα ανά γραμμή) *")
                st.checkbox("Βεβαιώνω ότι για τα παιδιά που φαίνονται υπάρχει συγκατάθεση γονέων", key="consent")
                if st.form_submit_button("Δημιουργία άλμπουμ", type="primary"):
                    if not st.session_state.get("consent"):
                        st.error("Τσέκαρε πρώτα τη συγκατάθεση γονέων.")
                    elif t1.strip() and lk.strip():
                        add("albums", title=t1.strip(), date=str(d1), urls=lk.strip())
                        st.success("Το άλμπουμ δημιουργήθηκε. Δες το στην καρτέλα 🖼️.")
            if st.button("🔄 Ανανέωση (αν πρόσθεσες φωτογραφίες στο Drive)"):
                drive_list.clear()
                st.success("Έγινε.")

        if sec == "QR & μοίρασμα":
            url = st.text_input("Διεύθυνση της εφαρμογής", value=app_url(),
                                help="Για να μπαίνει μόνη της, βάλε στα Secrets: APP_URL = \"https://....streamlit.app\"")
            if url.strip():
                try:
                    png = qr_png(url.strip())
                    c1, c2 = st.columns([1, 2])
                    c1.image(png, use_container_width=True)
                    c2.markdown("Τύπωσέ το σε αφίσα ή κόλλησέ το στην πόρτα της αίθουσας. "
                                "Με την κάμερα του κινητού ανοίγει κατευθείαν η εφαρμογή.")
                    c2.download_button("⬇️ Κατέβασμα QR (PNG)", png, file_name="xmo_qr.png", mime="image/png")
                except Exception as ex:
                    st.error("Δεν φτιάχτηκε το QR: %s (λείπει το qrcode από το requirements.txt;)" % ex)
            st.markdown("**Μήνυμα για την ομάδα Viber / WhatsApp** (για την επόμενη δράση):")
            if len(up):
                st.code(share_text(up.iloc[0]), language=None)
                share_buttons(up.iloc[0], "adm")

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
