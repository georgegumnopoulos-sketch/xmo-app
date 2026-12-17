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
import time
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
    "joinreq":  ["id", "code", "name", "team", "note", "ts"],
    "rsvps":    ["id", "event_id", "member", "name", "ts"],
    "ideas":    ["id", "text", "name", "ts", "done"],
    "attendance": ["id", "event_id", "member", "name", "ts"],
    "answers":  ["id", "quiz_id", "member", "correct", "ts"],
    "words":    ["id", "date", "text", "source"],
    "feasts":   ["id", "day", "text"],
    "bonus":    ["id", "member", "name", "points", "reason", "ref", "ts"],
    "checkin":  ["id", "event_id", "token", "date"],
    "questions": ["id", "text", "ts", "status"],
    "reactions": ["id", "news_id", "member", "emoji"],
    "challenges": ["id", "title", "text", "start", "end", "points"],
    "challdone": ["id", "ch_id", "member", "name", "ts"],
    "wall":     ["id", "text", "name", "ts", "approved"],
    "ratings":  ["id", "event_id", "member", "stars", "comment", "ts"],
    "shifts":   ["id", "title", "date", "time", "slots", "note"],
    "shiftsign": ["id", "shift_id", "member", "name", "ts", "noshow"],
    "bring":    ["id", "event_id", "item", "member", "name", "ts"],
    "livequiz": ["id", "set", "question", "options", "correct"],
    "puzzles":  ["id", "kind", "answer", "hint1", "hint2", "hint3", "explain", "active"],
    "mission":  ["id", "title", "unit", "goal", "start", "end", "reward", "reset"],
    "milestones": ["id", "at", "title"],
    "roles":    ["id", "role", "name", "until"],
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


def _retry(fn, *a, **k):
    """Το Google Sheets επιτρέπει ~60 αιτήματα το λεπτό: αν τα ξεπεράσουμε, περιμένουμε λίγο και ξαναδοκιμάζουμε."""
    import time
    for i in range(5):
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa
            msg = str(e)
            if i < 4 and any(x in msg for x in ("429", "Quota", "quota", "RATE_LIMIT", "500", "502", "503")):
                time.sleep(1.5 * (2 ** i))
                continue
            raise


class SheetStore:
    name = "Google Sheet"

    def __init__(self):
        import gspread
        gc = gspread.service_account_from_dict(gcp_credentials())
        self.sh = gc.open_by_key(sheet_id())
        self._ws = {}
        try:  # μία κλήση για όλες τις σελίδες, αντί για μία ανά πίνακα (λιγότερα αιτήματα στο Google)
            for w in _retry(self.sh.worksheets):
                self._ws[w.title] = w
        except Exception:  # noqa
            pass

    def ws(self, table):
        if table not in self._ws:
            import gspread
            w = None
            for i in range(4):
                try:
                    w = self.sh.worksheet(table)
                    break
                except gspread.WorksheetNotFound:
                    try:
                        w = self.sh.add_worksheet(title=table, rows=200, cols=max(26, len(TABLES[table])))
                        _retry(w.update, [TABLES[table]], "A1")
                        break
                    except Exception:  # noqa – π.χ. το δημιούργησε ταυτόχρονα άλλος χρήστης ή όριο Google
                        time.sleep(1.5 * (i + 1))
                except Exception:  # noqa
                    time.sleep(1.5 * (i + 1))
            if w is None:
                raise RuntimeError("Δεν μπόρεσα να ανοίξω/φτιάξω τη σελίδα «%s» στο Google Sheet" % table)
            self._ws[table] = w
        return self._ws[table]

    def read(self, table):
        w = self.ws(table)
        vals = _retry(w.get_all_values)
        cols = TABLES[table]
        if not vals:
            try:  # κενή σελίδα (π.χ. φτιάχτηκε με το χέρι) → βάζω τις επικεφαλίδες
                _retry(w.update, [cols], "A1")
            except Exception:  # noqa
                pass
            return []
        if "id" in cols and "id" not in vals[0]:
            # λείπει η γραμμή επικεφαλίδων → τη βάζω πάνω-πάνω και κρατάω όλες τις γραμμές ως δεδομένα
            try:
                _retry(w.insert_row, cols, 1)
            except Exception:  # noqa
                pass
            vals = [cols] + vals
        elif vals[0] != cols and vals[0] == cols[:len(vals[0])]:
            # νέες στήλες στο τέλος (νέα έκδοση) → συμπληρώνω την επικεφαλίδα
            try:
                _retry(w.update, [cols], "A1")
            except Exception:  # noqa
                pass
            vals = [cols] + vals[1:]
        head = vals[0]
        return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in vals[1:] if any(c.strip() for c in r)]

    def append(self, table, row):
        _retry(self.ws(table).append_row, [str(row.get(c, "")) for c in TABLES[table]], value_input_option="RAW")

    def replace(self, table, rows):
        w = self.ws(table)
        data = [TABLES[table]] + [[str(r.get(c, "")) for c in TABLES[table]] for r in rows]
        _retry(w.clear)
        _retry(w.update, data, "A1", value_input_option="RAW")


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


@st.cache_resource
def _versions():
    return {}


def _bump(table):
    v = _versions()
    v[table] = v.get(table, 0) + 1


@st.cache_data(ttl=180, show_spinner=False, max_entries=300)
def _read_cached(table, ver=0):
    rows = STORE.read(table)
    df = pd.DataFrame(rows, columns=TABLES[table]) if rows else pd.DataFrame(columns=TABLES[table])
    for c in TABLES[table]:
        if c not in df.columns:
            df[c] = ""
    return df[TABLES[table]].fillna("").astype(str)


def T(table):
    return _read_cached(table, _versions().get(table, 0)).copy()


def add(table, **row):
    if "id" in TABLES[table] and not row.get("id"):
        row["id"] = uuid.uuid4().hex[:8]
    STORE.append(table, {c: row.get(c, "") for c in TABLES[table]})
    _bump(table)


def save_df(table, df):
    df = df.fillna("").astype(str)
    if "id" in df.columns:
        df["id"] = [i if i.strip() else uuid.uuid4().hex[:8] for i in df["id"]]
    rows = [{c: r.get(c, "") for c in TABLES[table]} for r in df.to_dict("records")]
    STORE.replace(table, rows)
    _bump(table)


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
    if not isinstance(d, date):  # κενή/λάθος ημερομηνία (π.χ. άλμπουμ χωρίς ημερομηνία) → τίποτα
        d = pdate(d) if isinstance(d, str) else None
        if d is None:
            return ""
    return "%s %d %s %d" % (DAYS[d.weekday()], d.day, MONTHS[d.month - 1], d.year)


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


def now_ts():
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


@st.cache_resource
def _guard():
    """Μνήμη κατά του κλεψίματος (κοινή για όλους, αντέχει και ανανέωση σελίδας)."""
    return {"lock": threading.RLock(), "fails": {}, "hint": {}}


def client_key():
    """Ταυτότητα «συσκευής» όσο γίνεται: IP (αν δίνεται) + συνεδρία."""
    ip = ""
    try:
        ip = st.context.ip_address or ""
    except Exception:  # noqa
        pass
    sid = st.session_state.setdefault("_sid", uuid.uuid4().hex[:10])
    return (ip or "?") + "|" + sid, ip


def too_many(key, limit, window):
    g = _guard()
    with g["lock"]:
        lst = [t for t in g["fails"].get(key, []) if time.time() - t < window]
        g["fails"][key] = lst
        return len(lst) >= limit


def add_fail(*keys):
    g = _guard()
    with g["lock"]:
        for k in keys:
            g["fails"].setdefault(k, []).append(time.time())


def clear_fails(key):
    g = _guard()
    with g["lock"]:
        g["fails"].pop(key, None)


def do_login(code):
    mem = T("members")
    row = mem[(mem["code"].str.strip() == str(code).strip()) & mem["active"].map(lambda v: v == "" or yes(v)).astype(bool)]
    if str(code).strip() and len(row):
        st.session_state["member"] = {"code": row.iloc[0]["code"], "name": row.iloc[0]["name"],
                                      "team": row.iloc[0]["team"]}
        try:
            st.query_params["m"] = row.iloc[0]["code"]
        except Exception:
            pass
        return True
    return False


def login_box(where):
    """Είσοδος με τον προσωπικό κωδικό μέλους."""
    if member():
        m = member()
        c1, c2 = st.columns([3, 1])
        c1.success("👤 %s" % m["name"])
        if c2.button("Έξοδος", key="out_" + where):
            st.session_state.pop("member", None)
            try:
                del st.query_params["m"]
            except Exception:
                pass
            st.rerun()
        return True
    with st.form("login_" + where, clear_on_submit=False):
        code = st.text_input("Ο προσωπικός σου κωδικός μέλους", type="password",
                             help="Σου τον δίνει ο ομαδάρχης σου.")
        ok = st.form_submit_button("Είσοδος")
    if ok:
        ck, ip = client_key()
        kip = "login:" + (ip or ck)
        if too_many(kip, 6, 600) or too_many("login:ALL", 60, 600):
            st.error("🔒 Πολλές λάθος προσπάθειες. Περίμενε 10 λεπτά ή ρώτα τον ομαδάρχη σου.")
        elif do_login(code):
            clear_fails(kip)
            st.rerun()
        elif is_pending(code):
            st.info("⏳ Η αίτησή σου περιμένει έγκριση από τον υπεύθυνο. Δοκίμασε ξανά σε λίγο!")
        else:
            add_fail(kip, "login:ALL")
            st.error("Ο κωδικός δεν βρέθηκε. Ρώτα τον ομαδάρχη σου.")
    join_box(where)
    return False


PENDING = "ΑΝΑΜΟΝΗ"


def is_pending(code):
    mem = T("members")
    return bool(str(code).strip()) and bool(((mem["code"].str.strip() == str(code).strip()) &
                                             (mem["active"].str.strip().str.upper() == PENDING)).any())


def name_key(x):
    """Όνομα χωρίς τόνους/κενά/τελείες, για εύρεση διπλών (π.χ. «Γιώργος Π.» = «γιωργος π»)."""
    return "".join(ch for ch in up_noacc(x) if ch.isalnum())


def similar_members(name, exclude_code=""):
    """Μέλη με ίδιο ή σχεδόν ίδιο όνομα (ίδιο μικρό όνομα + ίδιο αρχικό επωνύμου)."""
    k = name_key(name)
    parts = up_noacc(name).replace(".", " ").split()
    out = []
    for _, r in T("members").iterrows():
        if r["code"] == exclude_code:
            continue
        p2 = up_noacc(r["name"]).replace(".", " ").split()
        same = name_key(r["name"]) == k
        close = (len(parts) >= 2 and len(p2) >= 2 and parts[0] == p2[0] and parts[1][:1] == p2[1][:1])
        if same or close:
            out.append(r)
    return out


def join_box(where):
    """Αίτηση εγγραφής νέου μέλους - ενεργοποιείται μόνο όταν την εγκρίνει ο διαχειριστής."""
    my = st.session_state.get("join_code")
    if not my:  # ίδιο κινητό, νέα επίσκεψη: ο κωδικός είναι στο link (?m=…) και περιμένει έγκριση
        _qm = str(st.query_params.get("m", "") or "")
        if _qm and is_pending(_qm):
            my = _qm
    if my:
        if do_login(my):
            st.session_state.pop("join_code", None)
            st.rerun()
        st.info("⏳ Η αίτησή σου στάλθηκε! Ο κωδικός σου είναι **%s** - κράτα τον (βγάλε μια φωτογραφία την οθόνη). "
                "Μόλις σε εγκρίνει ο υπεύθυνος, μπαίνεις με αυτόν." % my)
        return
    with st.expander("🙋 Είμαι καινούργιος/α - θέλω να γίνω μέλος"):
        with st.form("join_" + where, clear_on_submit=False):
            nm = st.text_input("Όνομα και αρχικό επωνύμου (π.χ. Γιώργος Π.)", max_chars=40)
            teams = sorted({t for t in T("members")["team"] if t.strip()})
            tm = st.selectbox("Ομάδα", ["Δεν ξέρω ακόμα"] + teams) if teams else "Δεν ξέρω ακόμα"
            nt = st.text_input("Ποιος σε ξέρει από την ομάδα; (π.χ. ομαδάρχης, φίλος, ενορία)", max_chars=80)
            st.caption("🔒 Μη γράψεις τηλέφωνο, διεύθυνση ή email.")
            par = st.checkbox("Οι γονείς μου ξέρουν ότι γράφομαι και συμφωνούν")
            go = st.form_submit_button("Στείλε αίτηση", type="primary")
        if go:
            nm_ = " ".join(nm.split())
            if len(nm_) < 3:
                st.warning("Γράψε το όνομά σου.")
            elif not par:
                st.warning("Χρειάζεται να το ξέρουν οι γονείς σου - τσέκαρε το κουτάκι.")
            elif any(name_key(r["name"]) == name_key(nm_) for r in similar_members(nm_)):
                hit = [r for r in similar_members(nm_) if name_key(r["name"]) == name_key(nm_)][0]
                if str(hit["active"]).strip().upper() == PENDING:
                    st.info("⏳ Υπάρχει ήδη αίτηση με αυτό το όνομα και περιμένει έγκριση. Δεν χρειάζεται να ξαναστείλεις!")
                else:
                    st.info("👋 Υπάρχει ήδη μέλος με αυτό το όνομα. Αν είσαι εσύ, ζήτα τον κωδικό σου από τον ομαδάρχη. "
                            "Αν είσαι άλλο παιδί με το ίδιο όνομα, γράψε και 2ο γράμμα επωνύμου (π.χ. «Γιώργος Πα.»).")
            elif len(T("joinreq")) >= 40:
                st.warning("Υπάρχουν πολλές αιτήσεις σε αναμονή. Δοκίμασε αργότερα ή μίλα στον ομαδάρχη.")
            else:
                existing = set(T("members")["code"])
                code = str(random.randint(100000, 999999))
                while code in existing:
                    code = str(random.randint(100000, 999999))
                add("members", code=code, name=nm_, team="" if tm == "Δεν ξέρω ακόμα" else tm, active=PENDING)
                add("joinreq", code=code, name=nm_, team="" if tm == "Δεν ξέρω ακόμα" else tm,
                    note=" ".join(nt.split()), ts=datetime.now(TZ).strftime("%Y-%m-%d %H:%M"))
                st.session_state["join_code"] = code
                try:
                    st.query_params["m"] = code   # αν το κρατήσει στα αγαπημένα, θα μπει αυτόματα μετά την έγκριση
                except Exception:
                    pass
                st.rerun()


ADMIN_IDLE = 30 * 60   # αυτόματη έξοδος διαχειριστή μετά από 30′ χωρίς κίνηση


def is_admin():
    if not st.session_state.get("admin", False):
        return False
    t = st.session_state.get("admin_t", 0)
    if time.time() - t > ADMIN_IDLE:   # π.χ. ξεχάστηκε ανοιχτό στο laptop του προβολέα
        st.session_state["admin"] = False
        return False
    if not st.session_state.get("_admin_seen_run"):
        st.session_state["admin_t"] = time.time()
        st.session_state["_admin_seen_run"] = True
    return True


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
/* ζωντανό quiz */
.lvq{font-size:1.45rem;font-weight:800;line-height:1.3;margin:6px 0 10px}
.lvt{display:inline-block;background:#f2b632;color:#1a1a1a;font-weight:800;border-radius:999px;padding:2px 12px}
.proj{background:#0d1726;border:2px solid #2f7dd1;border-radius:20px;padding:24px;text-align:center}
.proj .q{font-size:2rem;font-weight:800;margin:10px 0 16px}
.proj .t{font-size:3rem;font-weight:800;color:#f2c14e}
.bar{display:flex;align-items:center;gap:10px;margin:6px 0;text-align:left}
.bar .l{flex:0 0 40%;font-weight:600}
.bar .b{height:26px;border-radius:8px;background:#2f7dd1}
.bar.ok .b{background:#4cbf8a}
.bar .n{font-weight:800}
.tiles{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}
.tiles span{width:40px;height:46px;border-radius:10px;background:#f2b632;color:#1a1a1a;font-weight:800;font-size:1.4rem;
  display:flex;align-items:center;justify-content:center;box-shadow:0 3px 0 #b8861b}
.wall{background:#1b2230;border-radius:14px;padding:12px 14px;margin:8px 0;border:1px solid #263042}
.wall .w{color:#8b96a8;font-size:.8rem;margin-top:4px}
[class*="st-key-rx"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:6px}
[class*="st-key-rx"] [data-testid="stColumn"], [class*="st-key-rx"] [data-testid="column"]{min-width:0 !important;width:auto !important;flex:0 0 auto !important}
[class*="st-key-rx"] button{min-height:34px !important;padding:2px 12px !important;border-radius:999px !important}
.mis{background:linear-gradient(135deg,#1a2a45,#0f1b2e);border:2px solid #f2b632;border-radius:20px;padding:18px 18px 14px;margin:6px 0 14px;
  box-shadow:0 8px 24px rgba(242,182,50,.12)}
.mis .h{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
.mis .tt{font-size:1.35rem;font-weight:800;color:#fff}
.mis .tt span{color:#f2c14e}
.mis .dl{color:#8b96a8;font-size:.85rem}
.mis .num{font-size:2.1rem;font-weight:800;color:#f2c14e;line-height:1;margin:10px 0 2px}
.mis .num small{font-size:1rem;color:#cfd6e2;font-weight:600}
.track{position:relative;height:22px;border-radius:999px;background:#0b1320;border:1px solid #2a3344;margin:22px 0 30px}
.track .fill{position:absolute;left:0;top:0;bottom:0;border-radius:999px;background:linear-gradient(90deg,#2f7dd1,#4cbf8a,#f2b632);
  transition:width 1s ease;min-width:22px}
.track .bus{position:absolute;top:-24px;font-size:1.5rem;transform:translateX(-60%)}
.track .goal{position:absolute;right:-6px;top:-26px;font-size:1.5rem}
.track .ms{position:absolute;top:-6px;bottom:-6px;width:2px;background:#f2c14e}
.track .ms.done{background:#4cbf8a}
.track .ms i{position:absolute;top:30px;left:50%;transform:translateX(-50%);font-style:normal;font-size:.68rem;color:#cfd6e2;white-space:nowrap}
.mis .nx{color:#9de0bd;font-weight:600;margin-top:2px}
.teams{margin-top:10px}
.team{display:flex;align-items:center;gap:8px;margin:5px 0;font-size:.88rem}
.team .n{flex:0 0 34%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.team .b{flex:1;height:10px;border-radius:99px;background:#0b1320;overflow:hidden}
.team .b i{display:block;height:100%;background:#2f7dd1;border-radius:99px}
.team .v{flex:0 0 40px;text-align:right;font-weight:700;color:#f2c14e}
.roles{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.roles span{background:#1b2230;border:1px solid #2a3344;border-radius:999px;padding:3px 10px;font-size:.82rem}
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
EXTRA_BADGES = [("chall", 1, "🤝", "Πρώτη καλή πράξη"), ("chall", 5, "💛", "5 προκλήσεις"),
                ("games", 1, "🧩", "Πρώτο παιχνίδι"), ("games", 10, "🦉", "10 παιχνίδια"),
                ("live", 1, "🎮", "Live quiz"), ("live", 5, "🚀", "5 live quiz")]


def scores():
    """Πόντοι: 10/παρουσία · 5/σωστή απάντηση quiz · πρόκληση εβδομάδας · μπόνους (live quiz, παιχνίδια)."""
    mem = T("members")
    mem = mem[(mem["active"].str.strip().str.upper() != PENDING).astype(bool)]
    at = T("attendance")
    an = T("answers")
    bo = T("bonus")
    ch = T("challenges")
    cd = T("challdone")
    chp = {r["id"]: int(r["points"]) if str(r["points"]).strip().isdigit() else 10 for _, r in ch.iterrows()}
    # μία φορά το καθένα, ό,τι κι αν γίνει (διπλό κλικ, δύο καρτέλες κ.λπ.)
    at = at.drop_duplicates(["event_id", "member"])
    an = an.drop_duplicates(["quiz_id", "member"], keep="first")
    cd = cd.drop_duplicates(["ch_id", "member"])
    bo = pd.concat([bo[bo["ref"] == ""], bo[bo["ref"] != ""].drop_duplicates(["ref", "member"], keep="first")])
    rows = []
    for _, m in mem.iterrows():
        if m["active"] and not yes(m["active"]):
            continue
        c = m["code"]
        na = int((at["member"] == c).sum())
        nq = int(((an["member"] == c) & (an["correct"] == "1")).sum())
        mb = bo[bo["member"] == c]
        nb, wk = 0, {}
        for _, x in mb.iterrows():
            v = int(x["points"]) if str(x["points"]).strip().lstrip("-").isdigit() else 0
            if x["reason"] in GAME_REASONS:   # παιχνίδια: έως GAME_WEEK_CAP πόντους την εβδομάδα
                d_ = pdate(x["ts"])
                k_ = d_.isocalendar()[:2] if d_ else ("?",)
                v = max(0, min(v, GAME_WEEK_CAP - wk.get(k_, 0)))
                wk[k_] = wk.get(k_, 0) + v
            nb += v
        mine_ch = cd[cd["member"] == c]
        nc = len(mine_ch)
        pc = sum(chp.get(x, 10) for x in mine_ch["ch_id"])
        ng = int(mb["reason"].isin(["κρυπτόλεξο", "Άγιος"]).sum())
        nl = int((mb["reason"] == "live").sum())
        rows.append({"code": c, "name": m["name"], "att": na, "quiz": nq, "chall": nc, "games": ng, "live": nl,
                     "pts": na * 10 + nq * 5 + nb + pc})
    return sorted(rows, key=lambda r: -r["pts"])


GAME_REASONS = ("κρυπτόλεξο", "Άγιος", "ημερήσιο quiz")
GAME_WEEK_CAP = 50   # μέγιστοι πόντοι από παιχνίδια την εβδομάδα (για να μη «νικάει» το κινητό την παρουσία)


def give_bonus(m, pts, reason, ref):
    add("bonus", member=m["code"], name=m["name"], points=str(int(pts)), reason=reason, ref=ref,
        ts=datetime.now(TZ).isoformat()[:16])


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


@st.cache_resource
def seed_extras_once():
    with _LOCK:
        if not (len(T("livequiz")) or len(T("puzzles")) or len(T("challenges")) or len(T("shifts"))):
            for q, o, c in [("Σε ποια πόλη γεννήθηκε ο Χριστός;", "Ναζαρέτ|Βηθλεέμ|Ιερουσαλήμ|Καπερναούμ", "Βηθλεέμ"),
                            ("Πόσοι ήταν οι Μάγοι που προσκύνησαν τον Χριστό (κατά την παράδοση);", "2|3|5|12", "3"),
                            ("Ποιος Άγιος γιορτάζει την Πρωτοχρονιά;", "Αγ. Νικόλαος|Αγ. Βασίλειος|Αγ. Γεώργιος|Αγ. Δημήτριος",
                             "Αγ. Βασίλειος")]:
                add("livequiz", set="Χριστούγεννα", question=q, options=o, correct=c)
            add("puzzles", kind="anagram", answer="ΑΓΑΠΗ", hint1="Η μεγαλύτερη από τις αρετές (Α΄ Κορ. 13)",
                explain="«Νυνὶ δὲ μένει πίστις, ἐλπίς, ἀγάπη, τὰ τρία ταῦτα· μείζων δὲ τούτων ἡ ἀγάπη.»", active="ΝΑΙ")
            add("puzzles", kind="saint", answer="Άγιος Νικόλαος", hint1="Ήταν επίσκοπος στα Μύρα της Λυκίας.",
                hint2="Είναι προστάτης των ναυτικών.", hint3="Γιορτάζει στις 6 Δεκεμβρίου.",
                explain="Ο Άγιος Νικόλαος, ο θαυματουργός.", active="ΝΑΙ")
            t0 = today()
            add("challenges", title="Μια καλή πράξη κρυφά", text="Κάνε κάτι καλό για κάποιον χωρίς να το πεις σε κανέναν.",
                start=str(t0), end=str(t0 + timedelta(days=6)), points="10")
            add("shifts", title="Βοήθεια στο συσσίτιο", date=str(t0 + timedelta(days=(5 - t0.weekday()) % 7 or 7)),
                time="10:00", slots="5", note="Φορέστε άνετα ρούχα.")
    return True


seed_extras_once()


@st.cache_resource
def seed_mission_once():
    with _LOCK:
        if not len(T("mission")):
            t0 = today()
            end = date(t0.year + (1 if t0.month >= 7 else 0), 6, 30)
            add("mission", title="Πάμε μαζί!", unit="βήματα", goal="1000", start=str(t0), end=str(end),
                reward="Εκδρομή! 🚌")
    return True


try:
    seed_mission_once()
except Exception:  # noqa – αν το Google αργεί, θα ξαναδοκιμάσει στην επόμενη φόρτωση
    seed_mission_once.clear() if hasattr(seed_mission_once, "clear") else None


def mission():
    ms = T("mission")
    if len(ms):
        r = ms.iloc[-1].to_dict()
    else:  # δεν έχει αποθηκευτεί ακόμα → προεπιλογή, ώστε η κάρτα να φαίνεται πάντα
        t0 = today()
        r = {"id": "", "title": "Πάμε μαζί!", "unit": "βήματα", "goal": "1000",
             "start": "%d-09-01" % (t0.year - (0 if t0.month >= 7 else 1)),
             "end": "%d-06-30" % (t0.year + (1 if t0.month >= 7 else 0)), "reward": "Εκδρομή! 🚌"}
    r = {k: (v if str(v).strip() else "") for k, v in r.items()}
    r["title"] = r.get("title") or "Πάμε μαζί!"
    r["unit"] = r.get("unit") or "βήματα"
    r["reward"] = r.get("reward") or "Εκδρομή! 🚌"
    r["_s"] = pdate(r["start"]) or date(2000, 1, 1)
    r["_e"] = pdate(r["end"]) or date(2100, 1, 1)
    r["_g"] = int(r["goal"]) if str(r["goal"]).strip().isdigit() else 1000
    return r


def mission_acts(ms):
    """Τα «βήματα»: κάθε παρουσία, πρόκληση, βάρδια και «το φέρνω εγώ» (μέσα στην περίοδο της αποστολής).
    Επιστρέφει {κωδικός μέλους: πλήθος} και ανάλυση ανά είδος."""
    s_, e_ = ms["_s"], min(ms["_e"], today())
    rst = str(ms.get("reset", "") or "").strip()          # «μηδενισμός»: μετράει μόνο ό,τι έγινε μετά από αυτό
    per, kinds = {}, {"παρουσίες": 0, "καλές πράξεις": 0, "βάρδιες εθελοντισμού": 0, "«το φέρνω εγώ»": 0}
    ev_ = T("events")
    evd = {r["id"]: pdate(r["date"]) for _, r in ev_.iterrows()}
    mem = T("members")
    ok_mem = set(mem[mem["active"].map(lambda v: v == "" or yes(v)).astype(bool)]["code"])  # όχι ανενεργά / σε αναμονή

    def inside(d, ts=""):
        if d is None or not (s_ <= d <= e_):
            return False
        if rst:
            if ts:
                return ts > rst
            return str(d) > rst[:10]
        return True

    def bump(code, kind):
        if code not in ok_mem:
            return
        per[code] = per.get(code, 0) + 1
        kinds[kind] += 1
    att = T("attendance").drop_duplicates(["event_id", "member"])
    came = set(zip(att["event_id"], att["member"]))
    for _, r in att.iterrows():
        if inside(evd.get(r["event_id"]), r["ts"]):
            bump(r["member"], "παρουσίες")
    for _, r in T("challdone").drop_duplicates(["ch_id", "member"]).iterrows():
        if inside(pdate(r["ts"]), r["ts"]):
            bump(r["member"], "καλές πράξεις")
    shd = {r["id"]: pdate(r["date"]) for _, r in T("shifts").iterrows()}
    for _, r in T("shiftsign").drop_duplicates(["shift_id", "member"]).iterrows():
        if not yes(r["noshow"]) and inside(shd.get(r["shift_id"]), r["ts"]):
            bump(r["member"], "βάρδιες εθελοντισμού")
    br = T("bring")
    br = br[(br["member"] != "").astype(bool)].drop_duplicates(["event_id", "member"])   # 1 βήμα ανά δράση
    for _, r in br.iterrows():
        # μετράει μόνο αν ήρθε κιόλας (έχει παρουσία σε εκείνη τη δράση)
        if (r["event_id"], r["member"]) in came and inside(evd.get(r["event_id"]), r["ts"]):
            bump(r["member"], "«το φέρνω εγώ»")
    return per, kinds


def fmt_n(n):
    return "{:,}".format(int(n)).replace(",", ".")


def mission_card():
    ms = mission()
    if not ms:
        return
    per, kinds = mission_acts(ms)
    total = sum(per.values())
    goal = max(1, ms["_g"])
    pct = min(100.0, 100.0 * total / goal)
    mls = []
    for _, r in T("milestones").iterrows():
        if str(r["at"]).strip().isdigit() and 0 < int(r["at"]) < goal:
            mls.append((int(r["at"]), r["title"]))
    mls.sort()
    ticks = "".join('<span class="ms%s" style="left:%.1f%%"><i>%s</i></span>' % (
        " done" if total >= a else "", 100.0 * a / goal, H(fmt_n(a))) for a, _ in mls)
    nxt = next(((a, t) for a, t in mls if total < a), None)
    if total >= goal:
        nx = "🎉 ΤΑ ΚΑΤΑΦΕΡΑΜΕ! %s" % H(ms["reward"])
    elif nxt:
        nx = "Ακόμα <b>%s</b> %s για: %s" % (fmt_n(nxt[0] - total), H(ms["unit"]), H(nxt[1]))
    else:
        nx = "Ακόμα <b>%s</b> %s για: %s" % (fmt_n(goal - total), H(ms["unit"]), H(ms["reward"]))
    days = (ms["_e"] - today()).days
    # ομάδες
    mem = T("members")
    team_of = {r["code"]: (r["team"].strip() or "") for _, r in mem.iterrows()}
    tt = {}
    for c, n in per.items():
        t = team_of.get(c, "")
        if t:
            tt[t] = tt.get(t, 0) + n
    teams = ""
    if len(tt) >= 2:
        mx = max(tt.values()) or 1
        teams = '<div class="teams">' + "".join(
            '<div class="team"><span class="n">%s</span><span class="b"><i style="width:%d%%"></i></span><span class="v">%s</span></div>' % (
                H(t), int(100 * v / mx), fmt_n(v)) for t, v in sorted(tt.items(), key=lambda kv: -kv[1])) + "</div>"
    # ρόλοι του μήνα
    ro = T("roles")
    ro = ro[ro["until"].map(lambda u: pdate(u) is None or pdate(u) >= today()).astype(bool)] if len(ro) else ro
    roles = ""
    if len(ro):
        roles = '<div class="roles">' + "".join("<span>%s: <b>%s</b></span>" % (H(r["role"]), H(r["name"]))
                                                for _, r in ro.iterrows()) + "</div>"
    st.markdown(
        '<div class="mis"><div class="h"><div class="tt">🎯 %s <span>%s</span></div><div class="dl">%s</div></div>'
        '<div class="num">%s <small>/ %s %s</small></div><div class="dl">🏁 Στο τέλος: %s</div>'
        '<div class="track"><div class="fill" style="width:%.1f%%"></div><span class="bus" style="left:%.1f%%">🚌</span>'
        '%s<span class="goal">🏁</span></div><div class="nx">%s</div>%s%s</div>' % (
            H(ms["title"]), "", ("έως %s · %d μέρες ακόμα" % (nice_date(ms["_e"]).split(" ", 1)[1], days)) if days >= 0 else "",
            fmt_n(total), fmt_n(goal), H(ms["unit"]), H(ms["reward"]),
            pct, max(2.0, pct), ticks, nx, teams, roles), unsafe_allow_html=True)
    # γιορτή όταν περνάμε ένα σκαλοπάτι (μία φορά ανά επίσκεψη)
    passed = sum(1 for a, _ in mls if total >= a) + (1 if total >= goal else 0)
    if passed > st.session_state.get("mis_seen", passed):
        st.balloons()
        st.toast("🎉 Νέο σκαλοπάτι στην αποστολή!")
    st.session_state["mis_seen"] = passed
    with st.expander("📣 Τι κάναμε μαζί μέχρι τώρα"):
        st.markdown("".join("- **%s** %s\n" % (fmt_n(v), k) for k, v in kinds.items()))
        st.caption("Κάθε παρουσία, καλή πράξη, βάρδια και «το φέρνω εγώ» είναι ένα βήμα πιο κοντά.")

# αυτόματη είσοδος από τη διεύθυνση (?m=κωδικός) - π.χ. όταν ανοίγει από το εικονίδιο της αρχικής οθόνης
if not member():
    try:
        _m = st.query_params.get("m")
        if _m:
            do_login(_m)
    except Exception:
        pass


CI_STEP = 60          # ο κωδικός check-in αλλάζει κάθε 60″
CI_GRACE = 2          # δεκτοί και οι 2 προηγούμενοι (≈ 3 λεπτά για να τον πληκτρολογήσουν)


def ci_code(seed, offset=0):
    import hashlib
    w = int(time.time() // CI_STEP) + offset
    return str(int(hashlib.sha256(("%s:%d" % (seed, w)).encode()).hexdigest(), 16) % 9000 + 1000)


def ci_open_rows():
    ci = T("checkin")
    return ci[(ci["date"] == str(today())) & ~ci["token"].str.startswith("X:").astype(bool)]


def do_checkin(token):
    """Check-in με τον κωδικό που αλλάζει κάθε λεπτό στην οθόνη: γράφει παρουσία (+10 πόντοι)."""
    m = member()
    tok = "".join(ch for ch in str(token) if ch.isdigit())
    kf = "ci:" + m["code"]
    if too_many(kf, 5, 600):
        return "locked", ""
    eid = ""
    for _, r in ci_open_rows().iterrows():
        if tok and any(tok == ci_code(r["token"], -k) for k in range(CI_GRACE + 1)):
            eid = r["event_id"]
            break
    if not eid:
        add_fail(kf)
        return "bad", ""
    at = T("attendance")
    if len(at[(at["event_id"] == eid) & (at["member"] == m["code"])]):
        return "again", eid
    dev = st.session_state.setdefault("ci_dev", {})
    if dev.get(eid) and dev[eid] != m["code"]:
        return "device", eid   # από αυτό το κινητό έγινε ήδη check-in για άλλο παιδί
    dev[eid] = m["code"]
    add("attendance", event_id=eid, member=m["code"], name=m["name"], ts=now_ts())
    return "ok", eid


CI_MSG = {"bad": "Λάθος ή ληγμένος κωδικός. Γράψε αυτόν που δείχνει τώρα η οθόνη (αλλάζει κάθε λεπτό).",
          "locked": "🔒 Πολλές λάθος προσπάθειες - περίμενε 10 λεπτά ή πες στον ομαδάρχη να σου περάσει παρουσία.",
          "device": "Από αυτό το κινητό έγινε ήδη check-in για άλλο παιδί. Κάθε παιδί κάνει check-in από το δικό του "
                    "κινητό - αν δεν έχεις, πες στον ομαδάρχη να σου περάσει παρουσία."}


def event_title(eid):
    ev_ = T("events")
    r = ev_[ev_["id"] == eid]
    return r.iloc[0]["title"] if len(r) else "συνάντηση"


try:
    _ck = st.query_params.get("checkin")
except Exception:
    _ck = None
if _ck:
    if member():
        res_, eid_ = do_checkin(_ck)
        if res_ == "ok":
            st.success("📍 Καλώς ήρθες, %s! Check-in στη «%s» · +10 πόντοι 🎉" % (member()["name"], event_title(eid_)))
            st.balloons()
        elif res_ == "again":
            st.info("Έχεις ήδη κάνει check-in σήμερα 👍")
        else:
            st.warning(CI_MSG.get(res_, CI_MSG["bad"]))
        try:
            del st.query_params["checkin"]
        except Exception:
            pass
    else:
        st.info("📍 Για το check-in, κάνε είσοδο με τον κωδικό σου:")
        login_box("checkin")
if (STORE.name == LocalStore.name) and is_admin():
    st.warning("Τα δεδομένα αποθηκεύονται σε τοπικό αρχείο. Στο Streamlit Cloud σβήνονται σε κάθε επανεκκίνηση - "
               "σύνδεσε Google Sheet (δες ΟΔΗΓΙΕΣ).")

# ======================================================================= διαδραστικά: βοηθητικά
EMOJIS = ["👍", "❤️", "🙏", "😂"]


def reactions_row(nid):
    rx = T("reactions")
    rx = rx[rx["news_id"] == nid]
    m = member()
    try:
        box = st.container(key="rx" + nid)
    except TypeError:
        box = st.container()
    cols = box.columns(len(EMOJIS) + 1)
    for i, em in enumerate(EMOJIS):
        n = int((rx["emoji"] == em).sum())
        mine = bool(m) and bool(len(rx[(rx["emoji"] == em) & (rx["member"] == m["code"])]))
        if cols[i].button("%s %d" % (em, n) if n else em, key="rx_%s_%d" % (nid, i), disabled=not m,
                          type="primary" if mine else "secondary",
                          help=None if m else "Κάνε είσοδο για να αντιδράσεις"):
            if mine:
                delete_where("reactions", news_id=nid, member=m["code"], emoji=em)
            else:
                add("reactions", news_id=nid, member=m["code"], emoji=em)
            st.rerun()


def active_challenges():
    ch = T("challenges")
    ch["_s"] = ch["start"].map(pdate)
    ch["_e"] = ch["end"].map(pdate)
    return ch[ch.apply(lambda r: (r["_s"] is None or r["_s"] <= today()) and (r["_e"] is None or r["_e"] >= today()),
                       axis=1).astype(bool)] if len(ch) else ch


def challenge_card(ch_, where):
    cd = T("challdone")
    done = cd[cd["ch_id"] == ch_["id"]]
    m = member()
    pts = ch_["points"] if str(ch_["points"]).strip().isdigit() else "10"
    st.markdown('<div class="card"><span class="badge">🤝 ΠΡΟΚΛΗΣΗ ΤΗΣ ΕΒΔΟΜΑΔΑΣ · +%s</span><div class="big">%s</div>'
                '<div class="muted">%s</div><div class="going" style="margin-top:8px">💪 %d μέλη το έκαναν</div></div>' % (
                    H(pts), H(ch_["title"]), H(ch_["text"]), len(done)), unsafe_allow_html=True)
    if m:
        if len(done[done["member"] == m["code"]]):
            st.caption("✅ Το έκανες! Μπράβο σου.")
        elif st.button("✅ Το έκανα!", key="chd_%s_%s" % (where, ch_["id"]), type="primary"):
            add("challdone", ch_id=ch_["id"], member=m["code"], name=m["name"], ts=datetime.now(TZ).isoformat()[:16])
            st.balloons()
            st.rerun()


def rate_card():
    ev_ = T("events")
    ev_["_d"] = ev_["date"].map(pdate)
    past = ev_[ev_["_d"].map(lambda d: d is not None and 0 < (today() - d).days <= 7).astype(bool)]
    if not len(past):
        return
    e_ = past.sort_values("date").iloc[-1]
    m = member()
    rt = T("ratings")
    if len(rt[(rt["event_id"] == e_["id"]) & (rt["member"] == m["code"])]):
        return
    with st.container(border=True):
        st.markdown("**⭐ Πώς σου φάνηκε η «%s»;**" % H(e_["title"]))
        try:
            stars = st.feedback("stars", key="rt_" + e_["id"])
            stars = None if stars is None else stars + 1
        except Exception:
            stars = st.radio("Αστέρια", [1, 2, 3, 4, 5], index=None, horizontal=True, key="rt_" + e_["id"])
        com = st.text_input("Τι σου άρεσε ή τι να αλλάξουμε; (προαιρετικό)", key="rtc_" + e_["id"], max_chars=300)
        if st.button("Στείλε", key="rtb_" + e_["id"], disabled=stars is None):
            add("ratings", event_id=e_["id"], member=m["code"], stars=str(stars), comment=com.strip(),
                ts=datetime.now(TZ).isoformat()[:16])
            st.success("Ευχαριστούμε! 🙏")
            st.rerun()


# ----- ζωντανό quiz: η κατάσταση κρατιέται στη μνήμη (γρήγορο, χωρίς αιτήματα στο Google)
LIVE_LIMIT = 20
SHAPES = ["🔺", "🔷", "🟡", "🟩", "🟣", "🟠"]


@st.cache_resource
def live_state():
    return {"on": False, "set": "", "qs": [], "i": -1, "phase": "idle", "t0": 0.0, "ans": {}, "score": {},
            "names": {}, "last": {}, "saved": False, "lock": threading.Lock()}


def live_q(L):
    return L["qs"][L["i"]] if 0 <= L["i"] < len(L["qs"]) else None


def live_rank(L):
    return sorted(L["score"].items(), key=lambda kv: -kv[1])


def live_reveal(L):
    q = live_q(L)
    with L["lock"]:
        if L["phase"] != "question" or not q:
            return
        L["last"] = {}
        for code, (k, el) in L["ans"].get(L["i"], {}).items():
            pts = 500 + int(500 * max(0.0, 1 - el / LIVE_LIMIT)) if k == q["correct"] else 0
            L["score"][code] = L["score"].get(code, 0) + pts
            L["last"][code] = pts
        L["phase"] = "reveal"


def live_finish(L):
    """Τέλος: πόντοι στην εφαρμογή = 5 ανά σωστή + 15/10/5 στους 3 πρώτους."""
    with L["lock"]:
        if L["saved"]:
            L["phase"] = "end"
            return
        L["phase"] = "end"
        L["saved"] = True
        correct = {}
        for i, q in enumerate(L["qs"]):
            for code, (k, el) in L["ans"].get(i, {}).items():
                if k == q["correct"]:
                    correct[code] = correct.get(code, 0) + 1
        rank = [c for c, sc in live_rank(L) if sc > 0]
        extra = {c: b for c, b in zip(rank[:3], [15, 10, 5])}
        rows = []
        for code in set(list(correct) + list(extra)):
            pts = correct.get(code, 0) * 5 + extra.get(code, 0)
            if pts > 0:
                rows.append({"id": "", "member": code, "name": L["names"].get(code, ""), "points": str(pts),
                             "reason": "live", "ref": L["set"], "ts": datetime.now(TZ).isoformat()[:16]})
    if rows:
        save_df("bonus", pd.concat([T("bonus"), pd.DataFrame(rows, columns=TABLES["bonus"])], ignore_index=True))


def norm_ans(x):
    x = up_noacc(x)
    for w in ("ΑΓΙΟΣ ", "ΑΓΙΑ ", "ΑΓ. ", "ΑΓ "):
        x = x.replace(w, "")
    return "".join(ch for ch in x if ch.isalnum())


def scramble(word, seed):
    letters = [c for c in up_noacc(word) if c != " "]
    rnd = random.Random(seed)
    for _ in range(20):
        rnd.shuffle(letters)
        if "".join(letters) != up_noacc(word).replace(" ", ""):
            break
    return letters


def already_played(pid):
    m = member()
    if not m:
        return None
    bo = T("bonus")
    r = bo[(bo["member"] == m["code"]) & (bo["ref"] == pid)]
    return r.iloc[0] if len(r) else None


# ======================================================================= ημερήσια παιχνίδια (αυτόματα)
# Κάθε μέρα (ώρα Ελλάδας) αλλάζουν μόνα τους: 1 κρυπτόλεξο, 1 «Ποιος Άγιος», 3 ερωτήσεις.
# Δεν επαναλαμβάνονται μέχρι να «περάσουν» όλα.
BANK_ANAGRAMS = [
    ("ΕΚΚΛΗΣΙΑ", "Εκεί μαζευόμαστε κάθε Κυριακή.", "Η λέξη σημαίνει «σύναξη» των πιστών."),
    ("ΠΡΟΣΕΥΧΗ", "Η κουβέντα μας με τον Θεό.", "Μπορεί να γίνει παντού, όχι μόνο στο σπίτι ή στον ναό."),
    ("ΕΥΧΑΡΙΣΤΙΑ", "Θεία ... - το κέντρο της Λειτουργίας.", "Σημαίνει «ευχαριστώ»."),
    ("ΛΕΙΤΟΥΡΓΙΑ", "Θεία ... κάθε Κυριακή πρωί.", "Αρχικά σήμαινε «έργο του λαού»."),
    ("ΑΓΑΠΗ", "Η μεγαλύτερη από τις τρεις: πίστη, ελπίδα, ...", "«Μείζων δὲ τούτων ἡ ἀγάπη» (Α΄ Κορ. 13)."),
    ("ΕΛΠΙΔΑ", "Πίστη, ..., αγάπη.", "Η μία από τις τρεις μεγάλες αρετές."),
    ("ΕΙΡΗΝΗ", "«... πᾶσι» λέει ο ιερέας.", "Ο Χριστός είπε «Μακάριοι οἱ εἰρηνοποιοί»."),
    ("ΣΥΓΧΩΡΕΣΗ", "Το δίνουμε σε όποιον μας πλήγωσε.", "«Ἄφες ἡμῖν… ὡς καὶ ἡμεῖς ἀφίεμεν»."),
    ("ΕΥΑΓΓΕΛΙΟ", "Σημαίνει «καλή είδηση».", "Τέσσερα: Ματθαίος, Μάρκος, Λουκάς, Ιωάννης."),
    ("ΚΑΝΤΗΛΙ", "Ένα μικρό φως μπροστά στην εικόνα.", "Καίει με λάδι."),
    ("ΕΙΚΟΝΑ", "Τη φιλάμε μπαίνοντας στον ναό.", "Τιμούμε το πρόσωπο που εικονίζει."),
    ("ΠΡΟΣΦΟΡΟ", "Ψωμί με σφραγίδα που πάμε στην εκκλησία.", "Από αυτό γίνεται και το αντίδωρο."),
    ("ΑΝΤΙΔΩΡΟ", "Το παίρνουμε στο τέλος της Λειτουργίας.", "Σημαίνει «αντί του δώρου»."),
    ("ΘΥΜΙΑΜΑ", "Μυρωδάτος καπνός από το θυμιατό.", "Συμβολίζει την προσευχή που ανεβαίνει στον Θεό."),
    ("ΚΑΜΠΑΝΑ", "Μας φωνάζει για τη Λειτουργία.", "Χτυπά χαρμόσυνα το Πάσχα."),
    ("ΤΕΜΠΛΟ", "Χωρίζει το Ιερό από τον κυρίως ναό.", "Λέγεται και εικονοστάσι."),
    ("ΑΓΙΑΣΜΑ", "Νερό που ευλογείται.", "Ο μεγάλος αγιασμός γίνεται στα Θεοφάνεια."),
    ("ΒΑΠΤΙΣΗ", "Το πρώτο μυστήριο που κάνουμε.", "Με αυτό γινόμαστε μέλη της Εκκλησίας."),
    ("ΧΡΙΣΤΟΥΓΕΝΝΑ", "25 Δεκεμβρίου.", "Η γέννηση του Χριστού στη Βηθλεέμ."),
    ("ΑΝΑΣΤΑΣΗ", "«Χριστός ...!» - «Αληθώς ...!»", "Η μεγαλύτερη γιορτή της Ορθοδοξίας."),
    ("ΘΕΟΦΑΝΕΙΑ", "6 Ιανουαρίου.", "Η Βάπτιση του Χριστού στον Ιορδάνη."),
    ("ΜΕΤΑΝΟΙΑ", "Αλλάζω τρόπο σκέψης και διορθώνομαι.", "Κυριολεκτικά: «αλλαγή του νου»."),
    ("ΥΠΟΜΟΝΗ", "Τη χρειάζεσαι όταν περιμένεις.", "Ο Απ. Παύλος τη συνδέει με την αγάπη: «ἡ ἀγάπη μακροθυμεῖ»."),
    ("ΚΑΛΟΣΥΝΗ", "Όταν είσαι καλός με τους άλλους.", "Είναι ένας από τους «καρπούς του Πνεύματος»."),
    ("ΦΙΛΙΑ", "Αυτό που έχουμε στην παρέα!", "«Φίλος πιστός, σκέπη κραταιά» (Σοφ. Σειράχ)."),
    ("ΝΗΣΤΕΙΑ", "Την κάνουμε πριν από μεγάλες γιορτές.", "Δεν είναι μόνο τροφή - είναι και εγκράτεια στα λόγια."),
    ("ΑΓΓΕΛΟΣ", "Ο Γαβριήλ ήταν ένας από αυτούς.", "Σημαίνει «αγγελιοφόρος»."),
    ("ΑΠΟΣΤΟΛΟΣ", "Ήταν δώδεκα.", "Σημαίνει «αυτός που στάλθηκε»."),
    ("ΜΟΝΑΣΤΗΡΙ", "Εκεί ζουν μοναχοί ή μοναχές.", "Πολλά βρίσκονται στο Άγιον Όρος και στα Μετέωρα."),
    ("ΠΑΝΑΓΙΑ", "Η Μητέρα του Χριστού.", "Τη γιορτάζουμε στις 15 Αυγούστου."),
    ("ΣΤΑΥΡΟΣ", "Τον κάνουμε με το δεξί χέρι.", "Σύμβολο της θυσίας και της νίκης του Χριστού."),
    ("ΨΑΛΤΗΣ", "Ψέλνει στο αναλόγιο.", "Η βυζαντινή μουσική γράφεται με ειδικά σημάδια, τα «νεύματα»."),
    ("ΕΥΛΟΓΙΑ", "Ζητάμε την ... του παππού ή του ιερέα.", "Σημαίνει «καλός λόγος»."),
    ("ΕΣΠΕΡΙΝΟΣ", "Ακολουθία το απόγευμα.", "Από το «εσπέρα» = βράδυ."),
    ("ΠΑΡΑΚΛΗΣΗ", "Τη λέμε στην Παναγία τον Αύγουστο.", "Ψάλλεται 1-14 Αυγούστου."),
    ("ΚΑΤΗΧΗΣΗ", "Μαθαίνουμε για την πίστη μας.", "Από το «κατηχώ» = διδάσκω."),
    ("ΚΟΛΛΥΒΑ", "Βράζουμε σιτάρι για τα μνημόσυνα.", "Το σιτάρι θυμίζει την ανάσταση: σπέρνεται και ξαναφυτρώνει."),
    ("ΧΑΡΑ", "Το αντίθετο της λύπης.", "«Χαίρετε ἐν Κυρίῳ πάντοτε» (Φιλιπ. 4,4)."),
]

BANK_SAINTS = [
    ("Νικόλαος", ["Προστάτης των ναυτικών.", "Επίσκοπος στα Μύρα της Λυκίας.", "Γιορτάζει 6 Δεκεμβρίου."],
     "Ο Άγιος Νικόλαος, γνωστός για την κρυφή ελεημοσύνη του."),
    ("Γεώργιος", ["Ήταν στρατιωτικός και έγινε μάρτυρας.", "Τον λέμε «Τροπαιοφόρο».", "Εικονίζεται έφιππος να σκοτώνει τον δράκο."],
     "Ο Άγιος Γεώργιος γιορτάζει 23 Απριλίου (ή μετά το Πάσχα)."),
    ("Δημήτριος", ["Στρατιωτικός μάρτυρας.", "Τον λέμε «Μυροβλύτη».", "Πολιούχος της Θεσσαλονίκης."],
     "Ο Άγιος Δημήτριος γιορτάζει 26 Οκτωβρίου."),
    ("Σπυρίδων", ["Πριν γίνει επίσκοπος ήταν βοσκός.", "Επίσκοπος Τριμυθούντος στην Κύπρο.", "Πολιούχος της Κέρκυρας."],
     "Ο Άγιος Σπυρίδων γιορτάζει 12 Δεκεμβρίου."),
    ("Βασίλειος", ["Ένας από τους Τρεις Ιεράρχες.", "Αρχιεπίσκοπος Καισαρείας, έφτιαξε νοσοκομείο για φτωχούς.", "Κόβουμε την πίτα του την Πρωτοχρονιά."],
     "Ο Μέγας Βασίλειος γιορτάζει 1 Ιανουαρίου."),
    ("Ιωάννης ο Χρυσόστομος", ["Ένας από τους Τρεις Ιεράρχες.", "Η Θεία Λειτουργία των περισσότερων Κυριακών έχει το όνομά του.", "Το προσωνύμιό του σημαίνει «χρυσό στόμα»."],
     "Ο Άγιος Ιωάννης ο Χρυσόστομος, αρχιεπίσκοπος Κωνσταντινουπόλεως."),
    ("Παύλος", ["Στην αρχή καταδίωκε τους χριστιανούς.", "Είδε τον Χριστό στον δρόμο για τη Δαμασκό.", "Κήρυξε στη Βέροια, στη Θεσσαλονίκη και στην Αθήνα."],
     "Ο Απόστολος Παύλος γιορτάζει 29 Ιουνίου μαζί με τον Πέτρο."),
    ("Πέτρος", ["Ήταν ψαράς.", "Αρνήθηκε τον Χριστό τρεις φορές και μετά μετάνιωσε.", "Αδελφός του Ανδρέα."],
     "Ο Απόστολος Πέτρος γιορτάζει 29 Ιουνίου."),
    ("Ανδρέας", ["Ήταν ψαράς.", "Τον λέμε «Πρωτόκλητο».", "Πολιούχος της Πάτρας."],
     "Ο Απόστολος Ανδρέας γιορτάζει 30 Νοεμβρίου."),
    ("Ιωάννης ο Πρόδρομος", ["Έζησε στην έρημο.", "Έτρωγε ακρίδες και άγριο μέλι.", "Βάπτισε τον Χριστό στον Ιορδάνη."],
     "Ο Τίμιος Πρόδρομος - τον γιορτάζουμε στις 7 Ιανουαρίου."),
    ("Παρασκευή", ["Αγία μάρτυρας.", "Το όνομά της είναι και μέρα της εβδομάδας.", "Την παρακαλούμε για τα μάτια."],
     "Η Αγία Παρασκευή γιορτάζει 26 Ιουλίου."),
    ("Αικατερίνη", ["Πολύ μορφωμένη, από την Αλεξάνδρεια.", "Νίκησε στη συζήτηση σοφούς φιλοσόφους.", "Η μονή της βρίσκεται στο Σινά."],
     "Η Αγία Αικατερίνη γιορτάζει 25 Νοεμβρίου."),
    ("Βαρβάρα", ["Αγία μάρτυρας.", "Ο πατέρας της την έκλεισε σε πύργο.", "Προστάτιδα του Πυροβολικού."],
     "Η Αγία Βαρβάρα γιορτάζει 4 Δεκεμβρίου."),
    ("Μαρίνα", ["Αγία μάρτυρας, πολύ νέα.", "Γιορτάζει στην καρδιά του καλοκαιριού, 17 Ιουλίου.", "Εικονίζεται να χτυπά τον διάβολο με σφυρί."],
     "Η Αγία Μαρίνα."),
    ("Νεκτάριος", ["Έζησε πριν από περίπου 100 χρόνια.", "Μητροπολίτης Πενταπόλεως.", "Το μοναστήρι του είναι στην Αίγινα."],
     "Ο Άγιος Νεκτάριος γιορτάζει 9 Νοεμβρίου."),
    ("Παΐσιος", ["Σύγχρονος μοναχός του Αγίου Όρους.", "Γεννήθηκε στα Φάρασα της Καππαδοκίας.", "Ο τάφος του είναι στη Σουρωτή Θεσσαλονίκης."],
     "Ο Άγιος Παΐσιος ο Αγιορείτης γιορτάζει 12 Ιουλίου."),
    ("Πορφύριος", ["Σύγχρονος Άγιος, ιερομόναχος.", "Υπηρέτησε πολλά χρόνια σε νοσοκομείο της Αθήνας.", "Τον λέμε «Καυσοκαλυβίτη»."],
     "Ο Άγιος Πορφύριος γιορτάζει 2 Δεκεμβρίου."),
    ("Λουκάς", ["Ήταν γιατρός.", "Έγραψε ένα Ευαγγέλιο και τις Πράξεις των Αποστόλων.", "Κατά την παράδοση ζωγράφισε την πρώτη εικόνα της Παναγίας."],
     "Ο Ευαγγελιστής Λουκάς γιορτάζει 18 Οκτωβρίου."),
    ("Στέφανος", ["Ήταν διάκονος.", "Τον λιθοβόλησαν, ενώ προσευχόταν για όσους τον χτυπούσαν.", "Τον λέμε «Πρωτομάρτυρα»."],
     "Ο Άγιος Στέφανος γιορτάζει 27 Δεκεμβρίου."),
    ("Φανούριος", ["Η εικόνα του βρέθηκε στη Ρόδο.", "Τον παρακαλούμε να «φανερώσει» κάτι χαμένο.", "Του φτιάχνουμε πίτα."],
     "Ο Άγιος Φανούριος γιορτάζει 27 Αυγούστου."),
    ("Κωνσταντίνος", ["Αυτοκράτορας.", "Έδωσε ελευθερία στους χριστιανούς.", "Γιορτάζει με τη μητέρα του Ελένη, 21 Μαΐου."],
     "Ο Άγιος Κωνσταντίνος - η Αγία Ελένη βρήκε τον Τίμιο Σταυρό."),
    ("Χαράλαμπος", ["Ιερέας, μαρτύρησε σε πολύ μεγάλη ηλικία.", "Τον παρακαλούσαν σε επιδημίες.", "Γιορτάζει 10 Φεβρουαρίου."],
     "Ο Άγιος Χαράλαμπος."),
    ("Γρηγόριος ο Παλαμάς", ["Αρχιεπίσκοπος Θεσσαλονίκης.", "Δίδαξε για την προσευχή της καρδιάς (ησυχασμός).", "Τον τιμάμε τη Β΄ Κυριακή των Νηστειών."],
     "Ο Άγιος Γρηγόριος ο Παλαμάς γιορτάζει και 14 Νοεμβρίου."),
    ("Αθανάσιος", ["Πατριάρχης Αλεξανδρείας.", "Υπερασπίστηκε την πίστη απέναντι στον Άρειο.", "Τον λέμε «Μέγα», γιορτάζει 18 Ιανουαρίου."],
     "Ο Μέγας Αθανάσιος."),
    ("Φωτεινή", ["Ήταν από τη Σαμάρεια.", "Συνάντησε τον Χριστό σε ένα πηγάδι.", "Ο Χριστός της μίλησε για το «ζωντανό νερό»."],
     "Η Αγία Φωτεινή η Σαμαρείτιδα."),
]

BANK_QUIZ = [
    ("Πόσοι ήταν οι Απόστολοι;", ["12", "10", "7"]),
    ("Πού γεννήθηκε ο Χριστός;", ["Στη Βηθλεέμ", "Στη Ναζαρέτ", "Στην Ιερουσαλήμ"]),
    ("Σε ποιο ποτάμι βαπτίστηκε ο Χριστός;", ["Στον Ιορδάνη", "Στον Νείλο", "Στον Ευφράτη"]),
    ("Ποιο θαύμα έγινε στον γάμο της Κανά;", ["Το νερό έγινε κρασί", "Ο πολλαπλασιασμός των άρτων", "Το περπάτημα στη θάλασσα"]),
    ("Πόσα είναι τα Ευαγγέλια;", ["4", "3", "12"]),
    ("Ποιος μαθητής ήθελε να αγγίξει τις πληγές για να πιστέψει;", ["Ο Θωμάς", "Ο Ιωάννης", "Ο Ματθαίος"]),
    ("Τι γιορτάζουμε στις 6 Ιανουαρίου;", ["Τα Θεοφάνεια", "Τον Ευαγγελισμό", "Τη Μεταμόρφωση"]),
    ("Τι γιορτάζουμε στις 15 Αυγούστου;", ["Την Κοίμηση της Θεοτόκου", "Τη Γέννηση της Θεοτόκου", "Την Υπαπαντή"]),
    ("Ποια εκκλησιαστική γιορτή είναι στις 25 Μαρτίου;", ["Ο Ευαγγελισμός", "Η Ανάληψη", "Η Πεντηκοστή"]),
    ("Πόσες μέρες μετά το Πάσχα γιορτάζουμε την Πεντηκοστή;", ["50", "40", "7"]),
    ("Πόσες μέρες μετά το Πάσχα γιορτάζουμε την Ανάληψη;", ["40", "50", "12"]),
    ("Με τι χόρτασε ο Χριστός τους 5.000;", ["Με 5 ψωμιά και 2 ψάρια", "Με 12 ψωμιά", "Με 7 ψάρια"]),
    ("Ποια προσευχή δίδαξε ο ίδιος ο Χριστός;", ["Το «Πάτερ ημών»", "Το «Πιστεύω»", "Το «Θεοτόκε Παρθένε»"]),
    ("Σε ποιο όρος έγινε η Μεταμόρφωση, κατά την παράδοση;", ["Στο Θαβώρ", "Στο Σινά", "Στον Άθω"]),
    ("Ποιος πήρε τις Δέκα Εντολές;", ["Ο Μωυσής", "Ο Αβραάμ", "Ο Δαβίδ"]),
    ("Ποιος έφτιαξε την κιβωτό;", ["Ο Νώε", "Ο Μωυσής", "Ο Ιωνάς"]),
    ("Ποιος νίκησε τον γίγαντα Γολιάθ;", ["Ο Δαβίδ", "Ο Σαμψών", "Ο Σολομών"]),
    ("Ποιος προφήτης βρέθηκε στην κοιλιά του κήτους;", ["Ο Ιωνάς", "Ο Ηλίας", "Ο Δανιήλ"]),
    ("Ποιος ρίχτηκε στον λάκκο με τα λιοντάρια;", ["Ο Δανιήλ", "Ο Ιωνάς", "Ο Ιωσήφ"]),
    ("Ποιος προφήτης ανέβηκε στον ουρανό με πύρινο άρμα;", ["Ο Ηλίας", "Ο Μωυσής", "Ο Ησαΐας"]),
    ("Ποιο είναι το πρώτο βιβλίο της Αγίας Γραφής;", ["Η Γένεση", "Η Έξοδος", "Οι Ψαλμοί"]),
    ("Ποιο είναι το τελευταίο βιβλίο της Καινής Διαθήκης;", ["Η Αποκάλυψη", "Οι Πράξεις", "Η Προς Ρωμαίους"]),
    ("Ποιον ανέστησε ο Χριστός μετά από τέσσερις μέρες στον τάφο;", ["Τον Λάζαρο", "Τον Ζακχαίο", "Τον Νικόδημο"]),
    ("Ποιος ανέβηκε σε μια συκομουριά για να δει τον Χριστό;", ["Ο Ζακχαίος", "Ο Νικόδημος", "Ο Λάζαρος"]),
    ("Στην παραβολή, ποιος βοήθησε τον τραυματισμένο στον δρόμο;", ["Ο Σαμαρείτης", "Ο ιερέας", "Ο λευίτης"]),
    ("Πότε είναι η Κυριακή των Βαΐων;", ["Την Κυριακή πριν από το Πάσχα", "Την Κυριακή μετά το Πάσχα", "Πριν από τα Χριστούγεννα"]),
    ("Τι σημαίνει η λέξη «Ευαγγέλιο»;", ["Καλή είδηση", "Προσευχή", "Βιβλίο νόμων"]),
    ("Ποιος είναι ο πρώτος μάρτυρας της Εκκλησίας;", ["Ο Άγιος Στέφανος", "Ο Άγιος Γεώργιος", "Ο Άγιος Δημήτριος"]),
    ("Σε ποιο νησί έγραψε ο Ιωάννης την Αποκάλυψη;", ["Στην Πάτμο", "Στην Κρήτη", "Στη Ρόδο"]),
    ("Ποιος Απόστολος είναι πολιούχος της Πάτρας;", ["Ο Ανδρέας", "Ο Παύλος", "Ο Πέτρος"]),
    ("Ποιος Άγιος είναι πολιούχος της Θεσσαλονίκης;", ["Ο Δημήτριος", "Ο Νικόλαος", "Ο Γεώργιος"]),
    ("Πώς λέγεται το ψωμί που πάμε στην εκκλησία για τη Λειτουργία;", ["Πρόσφορο", "Αντίδωρο", "Κόλλυβα"]),
    ("Τι μας δίνει ο ιερέας στο τέλος της Λειτουργίας;", ["Αντίδωρο", "Κόλλυβα", "Αγιασμό"]),
    ("Πού ζουν μόνο μοναχοί, στη Χαλκιδική;", ["Στο Άγιον Όρος", "Στα Μετέωρα", "Στην Πάτμο"]),
    ("Ποιος μαθητής πρόδωσε τον Χριστό;", ["Ο Ιούδας", "Ο Πέτρος", "Ο Θωμάς"]),
    ("Ποιος άγγελος έφερε στην Παναγία το χαρμόσυνο μήνυμα;", ["Ο Γαβριήλ", "Ο Μιχαήλ", "Ο Ραφαήλ"]),
    ("Ποια είναι η μεγαλύτερη γιορτή της Ορθοδοξίας;", ["Το Πάσχα", "Τα Χριστούγεννα", "Τα Θεοφάνεια"]),
    ("Ποιος Απόστολος κήρυξε στη Βέροια;", ["Ο Παύλος", "Ο Ανδρέας", "Ο Θωμάς"]),
    ("Πώς λέγεται η εβδομάδα πριν από το Πάσχα;", ["Μεγάλη Εβδομάδα", "Διακαινήσιμος", "Τυρινή"]),
    ("Πόσες είναι οι εντολές που έλαβε ο Μωυσής;", ["10", "12", "7"]),
]


def _rot(n_items, day_ix, salt):
    """Δείκτης της ημέρας: ανακατεμένη σειρά χωρίς επαναλήψεις μέχρι να «περάσουν» όλα."""
    cyc, pos = divmod(day_ix, n_items)
    order = list(range(n_items))
    random.Random("%s:%d" % (salt, cyc)).shuffle(order)
    return order[pos]


def daily_games(d=None):
    """Τα σημερινά παιχνίδια: λίστα από dicts με τις στήλες του πίνακα puzzles (+ ημερήσιο quiz)."""
    d = d or today()
    ix = (d - date(2026, 1, 1)).days
    pz = T("puzzles")
    st_ = pz["active"].str.strip().str.upper()
    forced = pz[(pz["active"].str.strip() == str(d)).astype(bool)]
    pool = pz[st_.isin(["ΝΑΙ", "NAI", "YES", "1", "Ν"]).astype(bool)]
    out = []
    for kind, bank in (("anagram", BANK_ANAGRAMS), ("saint", BANK_SAINTS)):
        f = forced[forced["kind"] == kind]
        if len(f):
            out += [r.to_dict() for _, r in f.iterrows()]
            continue
        items = []
        for b in bank:
            if kind == "anagram":
                items.append({"kind": kind, "answer": b[0], "hint1": b[1], "hint2": "", "hint3": "", "explain": b[2]})
            else:
                items.append({"kind": kind, "answer": b[0], "hint1": b[1][0], "hint2": b[1][1], "hint3": b[1][2],
                              "explain": b[2]})
        items += [r.to_dict() for _, r in pool[pool["kind"] == kind].iterrows()]
        it = dict(items[_rot(len(items), ix, kind)])
        it["id"] = "d%s%s" % (d.strftime("%Y%m%d"), "a" if kind == "anagram" else "s")
        it["active"] = "ΝΑΙ"
        out.append(it)
    return pd.DataFrame(out, columns=TABLES["puzzles"]) if out else pd.DataFrame(columns=TABLES["puzzles"])


def daily_quiz(d=None, n=3):
    d = d or today()
    ix = (d - date(2026, 1, 1)).days
    k = len(BANK_QUIZ)
    picks = [_rot(k, ix * n + j, "quiz") for j in range(n)]
    seen, res = set(), []
    for p in picks:                      # χωρίς διπλή ερώτηση την ίδια μέρα
        while p in seen:
            p = (p + 1) % k
        seen.add(p)
        q, opts = BANK_QUIZ[p]
        sh = list(opts)
        random.Random("%s:%d" % (d, p)).shuffle(sh)
        res.append({"id": "q%s%02d" % (d.strftime("%Y%m%d"), p), "question": q, "options": sh, "correct": opts[0]})
    return res


def game_streak(code):
    """Πόσες μέρες στη σειρά έπαιξε τα ημερήσια παιχνίδια (μέχρι σήμερα ή χθες)."""
    bo = T("bonus")
    days = set()
    for ref in bo[bo["member"] == code]["ref"]:
        if len(ref) >= 9 and ref[0] in "dq" and ref[1:9].isdigit():
            try:
                days.add(datetime.strptime(ref[1:9], "%Y%m%d").date())
            except ValueError:
                pass
    d, n = today(), 0
    if d not in days:
        d -= timedelta(days=1)
    while d in days:
        n += 1
        d -= timedelta(days=1)
    return n


def saint_norm(x):
    x = " " + up_noacc(x) + " "
    for w in ("ΑΓΙΟΣ ", "ΑΓΙΑ ", "ΑΓ. ", "ΑΠΟΣΤΟΛΟΣ ", "ΑΠ. ", "ΕΥΑΓΓΕΛΙΣΤΗΣ ", "ΟΣΙΟΣ ", "ΜΕΓΑΣ ", "Ο ΜΕΓΑΣ"):
        x = x.replace(" " + w, " ")
    return "".join(ch for ch in x if ch.isalnum())


# ======================================================================= καρτέλες
st.session_state["_admin_seen_run"] = False   # κάθε πλήρες «τρέξιμο» (=κίνηση χρήστη) ανανεώνει τον χρόνο διαχειριστή
tabs = st.tabs(["🏠 Αρχική", "📅 Ημερολόγιο", "🎮 Live", "🧩 Παιχνίδια", "💬 Παρέα", "🙋 Ομάδες",
                "🗳️ Ψηφοφορία", "🏅 Εγώ", "🖼️ Φωτογραφίες", "📞 Τηλέφωνα", "⚙️"])
(T_HOME, T_CAL, T_LIVE, T_GAMES, T_PAREA, T_GROUPS, T_POLLS, T_ME, T_PHOTOS, T_PHONES, T_ADMIN) = tabs

# ----------------------------------------------------------------- 🏠 Αρχική
with T_HOME:
    try:
        mission_card()
    except Exception:  # noqa – η αποστολή δεν πρέπει ποτέ να «ρίχνει» την Αρχική
        st.info("🎯 Η αποστολή φορτώνει… ανανέωσε σε λίγο.")
    # 📍 check-in με τον κωδικό της οθόνης
    if member():
        _ci = ci_open_rows()
        if len(_ci):
            _at = T("attendance")
            _done = len(_at[(_at["member"] == member()["code"]) & _at["event_id"].isin(list(_ci["event_id"]))])
            if not _done:
                with st.container(border=True):
                    st.markdown("**📍 Είσαι στη συνάντηση; Κάνε check-in!**  \nΓράψε τον κωδικό που δείχνει η οθόνη (+10 πόντοι).")
                    c1_, c2_ = st.columns([2, 1])
                    tok_ = c1_.text_input("Κωδικός", key="ck_in", label_visibility="collapsed", placeholder="π.χ. 4821")
                    if c2_.button("Check-in", type="primary", use_container_width=True):
                        r_, e_ = do_checkin(tok_)
                        if r_ == "ok":
                            st.balloons()
                            st.success("Καλώς ήρθες! +10 πόντοι 🎉")
                        elif r_ == "again":
                            st.info("Έχεις ήδη κάνει check-in.")
                        else:
                            st.error(CI_MSG.get(r_, CI_MSG["bad"]))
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
        br_ = T("bring")
        items_ = br_[br_["event_id"] == e["id"]]
        if len(items_):
            taken_ = int((items_["member"] != "").sum())
            with st.expander("🎒 Τι φέρνω; (%d από %d έχουν αναλάβει)" % (taken_, len(items_))):
                for idx_, it_ in items_.iterrows():
                    c1_, c2_ = st.columns([3, 2])
                    c1_.markdown("**%s**" % H(it_["item"]))
                    if not it_["member"]:
                        if c2_.button("🙋 Το φέρνω εγώ", key="br_" + it_["id"], disabled=not m, use_container_width=True):
                            full_ = T("bring")
                            full_.loc[full_["id"] == it_["id"], ["member", "name", "ts"]] = [m["code"], m["name"], now_ts()]
                            save_df("bring", full_)
                            st.rerun()
                    elif m and it_["member"] == m["code"]:
                        if c2_.button("✅ Εγώ · ακύρωση", key="br_" + it_["id"], use_container_width=True):
                            full_ = T("bring")
                            full_.loc[full_["id"] == it_["id"], ["member", "name", "ts"]] = ["", "", ""]
                            save_df("bring", full_)
                            st.rerun()
                    else:
                        c2_.caption("✔ %s" % H(it_["name"]))
                if not m:
                    st.caption("Κάνε είσοδο για να αναλάβεις κάτι.")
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

    # 🤝 πρόκληση της εβδομάδας
    for _, ch_ in active_challenges().iterrows():
        challenge_card(ch_, "home")

    # ⭐ αξιολόγηση της τελευταίας δράσης
    if member():
        rate_card()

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
        reactions_row(n["id"])
        if n["image"]:
            with st.expander("🖼️ Φωτογραφία"):
                show_image(n["image"])
    if len(old):
        with st.expander("🗂️ Παλιότερες ανακοινώσεις (%d)" % len(old)):
            for _, n in old.iterrows():
                st.markdown("**%s** · %s  \n%s" % (n["title"], nice_date(n["_d"]), n["body"]))

# ----------------------------------------------------------------- 📅 Πρόγραμμα
with T_CAL:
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

# ----------------------------------------------------------------- 🎮 Live
@st.fragment(run_every=2)
def live_member_view():
    L = live_state()
    m = member()
    if not L["on"]:
        st.info("Δεν τρέχει ζωντανό παιχνίδι αυτή τη στιγμή. Όταν το ξεκινήσει ο ομαδάρχης, θα εμφανιστεί εδώ μόνο του. ⏳")
        return
    _open = ci_open_rows()
    if len(_open):
        _at = T("attendance")
        if not len(_at[(_at["member"] == m["code"]) & _at["event_id"].isin(list(_open["event_id"]))]):
            st.warning("📍 Για να παίξεις, κάνε πρώτα **check-in** στην Αρχική με τον κωδικό της οθόνης.")
            return
    q = live_q(L)
    L["names"][m["code"]] = m["name"]
    if L["phase"] == "question" and q:
        left = max(0, LIVE_LIMIT - int(time.time() - L["t0"]))
        st.markdown('<span class="lvt">Ερώτηση %d/%d · ⏱ %d″</span><div class="lvq">%s</div>' % (
            L["i"] + 1, len(L["qs"]), left, H(q["question"])), unsafe_allow_html=True)
        mine = L["ans"].get(L["i"], {}).get(m["code"])
        if mine:
            st.success("✅ Η απάντησή σου καταχωρίστηκε! Περίμενε τα αποτελέσματα...")
        elif left <= 0:
            st.warning("⏰ Τέλος χρόνου!")
        else:
            for k, opt in enumerate(q["options"]):
                if st.button("%s  %s" % (SHAPES[k % len(SHAPES)], opt), key="lv_%d_%d" % (L["i"], k),
                             use_container_width=True):
                    with L["lock"]:
                        if L["phase"] == "question" and m["code"] not in L["ans"].setdefault(L["i"], {}):
                            L["ans"][L["i"]][m["code"]] = (k, time.time() - L["t0"])
                    st.rerun(scope="fragment")
    elif L["phase"] == "reveal" and q:
        st.markdown('<div class="lvq">%s</div>' % H(q["question"]), unsafe_allow_html=True)
        st.markdown("Σωστή απάντηση: **%s %s**" % (SHAPES[q["correct"] % len(SHAPES)] if q["correct"] >= 0 else "",
                                                   H(q["options"][q["correct"]]) if q["correct"] >= 0 else "-"))
        got = L["last"].get(m["code"])
        if got:
            st.success("🎉 Σωστά! +%d" % got)
        elif m["code"] in L["ans"].get(L["i"], {}):
            st.error("Όχι αυτή τη φορά 😅")
        else:
            st.caption("Δεν απάντησες σε αυτή.")
        rk = [c for c, _ in live_rank(L)]
        st.markdown("**Σύνολο: %d** · θέση **%s** από %d" % (
            L["score"].get(m["code"], 0), (rk.index(m["code"]) + 1) if m["code"] in rk else "-", max(1, len(rk))))
    elif L["phase"] == "end":
        st.markdown("### 🏁 Τέλος παιχνιδιού!")
        for i, (c, sc) in enumerate(live_rank(L)[:5]):
            st.markdown('<div class="lb%s"><span class="r">%s</span>%s<span class="p">%d</span></div>' % (
                " me" if c == m["code"] else "", {0: "🥇", 1: "🥈", 2: "🥉"}.get(i, str(i + 1)),
                H(L["names"].get(c, "")), sc), unsafe_allow_html=True)
        st.caption("Οι πόντοι πέρασαν στο 🏅 Εγώ (5 για κάθε σωστή + μπόνους στους 3 πρώτους).")


with T_LIVE:
    st.subheader("🎮 Ζωντανό παιχνίδι")
    if login_box("live"):
        live_member_view()
    else:
        st.info("Κάνε είσοδο για να παίξεις.")

# ----------------------------------------------------------------- 🙋 Υποομάδες
with T_GROUPS:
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

with T_GROUPS:
    st.subheader("🤝 Βάρδιες εθελοντισμού")
    shf = T("shifts")
    shf["_d"] = shf["date"].map(pdate)
    shf = shf[shf["_d"].map(lambda d: d is not None and d >= today()).astype(bool)].sort_values("date")
    ss_ = T("shiftsign")
    m = member()
    if not len(shf):
        st.caption("Δεν υπάρχουν βάρδιες αυτή τη στιγμή.")
    for _, sh_ in shf.iterrows():
        signed = ss_[ss_["shift_id"] == sh_["id"]]
        slots = int(sh_["slots"]) if str(sh_["slots"]).strip().isdigit() else 0
        with st.container(border=True):
            st.markdown("**%s**  \n📅 %s%s%s" % (
                H(sh_["title"]), nice_date(sh_["_d"]), (" · 🕐 " + H(sh_["time"])) if sh_["time"] else "",
                ("  \n_%s_" % H(sh_["note"])) if sh_["note"] else ""))
            st.progress(min(1.0, len(signed) / slots) if slots else 0.0,
                        text="👥 %d από %d θέσεις" % (len(signed), slots) if slots else "👥 %d" % len(signed))
            if m:
                if len(signed[signed["member"] == m["code"]]):
                    if st.button("✅ Είμαι μέσα · ακύρωση", key="sho_" + sh_["id"]):
                        delete_where("shiftsign", shift_id=sh_["id"], member=m["code"])
                        st.rerun()
                elif slots and len(signed) >= slots:
                    st.button("Γέμισε 🙌", key="shf_" + sh_["id"], disabled=True)
                elif st.button("🙋 Δηλώνω συμμετοχή", key="shi_" + sh_["id"], type="primary"):
                    add("shiftsign", shift_id=sh_["id"], member=m["code"], name=m["name"], ts=now_ts())
                    st.rerun()

# ----------------------------------------------------------------- 🗳️ Ψηφοφορία
with T_POLLS:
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
with T_GAMES:
    m = member()
    _left = datetime.combine(today() + timedelta(days=1), datetime.min.time(), TZ) - datetime.now(TZ)
    _h, _mn = divmod(int(_left.total_seconds()) // 60, 60)
    st.markdown('<div class="card"><span class="badge">🎲 ΠΑΙΧΝΙΔΙΑ ΤΗΣ ΗΜΕΡΑΣ</span>'
                '<div class="muted">Κάθε μέρα καινούργια! Τα επόμενα σε <b>%d ώρ. %d λεπτά</b>.%s</div></div>' % (
                    _h, _mn, ("<br>🔥 <b>%d μέρες στη σειρά!</b>" % game_streak(m["code"])) if m and game_streak(m["code"]) >= 2 else ""),
                unsafe_allow_html=True)

    st.subheader("❓ 3 ερωτήσεις της ημέρας")
    for i_, dq in enumerate(daily_quiz()):
        with st.container(border=True):
            st.markdown("**%d. %s**" % (i_ + 1, H(dq["question"])))
            if not m:
                st.caption("🔒 Κάνε είσοδο για να παίξεις.")
                continue
            prev = already_played(dq["id"])
            if prev is not None:
                if str(prev["points"]) not in ("0", ""):
                    st.success("✅ Σωστά: %s (+5)" % dq["correct"])
                else:
                    st.info("Η σωστή ήταν: **%s**" % dq["correct"])
                continue
            a = st.radio("Απάντηση", dq["options"], key="dq_" + dq["id"], index=None, label_visibility="collapsed")
            if st.button("Απάντηση", key="dqb_" + dq["id"], disabled=a is None):
                if a == dq["correct"]:
                    give_bonus(m, 5, "ημερήσιο quiz", dq["id"])
                    st.balloons()
                else:
                    give_bonus(m, 0, "ημερήσιο quiz", dq["id"])
                st.rerun()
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
            if not m:
                st.caption("🔒 Κάνε είσοδο για να απαντήσεις.")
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

with T_GAMES:
    pz = daily_games()
    m = member()

    for _, p_ in pz[pz["kind"] == "anagram"].iterrows():
        st.subheader("🔤 Κρυπτόλεξο")
        with st.container(border=True):
            st.markdown("Βάλε τα γράμματα στη σωστή σειρά!")
            st.markdown('<div class="tiles">%s</div>' % "".join("<span>%s</span>" % H(c) for c in scramble(p_["answer"], p_["id"])),
                        unsafe_allow_html=True)
            if p_["hint1"]:
                st.caption("💡 " + p_["hint1"])
            prev = already_played(p_["id"])
            if prev is not None:
                st.success("Το βρήκες! «%s» %s" % (p_["answer"], p_["explain"]))
            else:
                g = st.text_input("Η λέξη είναι:", key="an_" + p_["id"])
                _ka = "pz:%s:%s" % (m["code"] if m else client_key()[0], p_["id"])
                if too_many(_ka, 8, 3600):
                    st.warning("🔒 Πολλές προσπάθειες - ξαναδοκίμασε σε μια ώρα.")
                elif st.button("Έλεγχος", key="anb_" + p_["id"]) and g.strip():
                    if len(norm_ans(g)) > len(norm_ans(p_["answer"])) + 2:
                        add_fail(_ka)
                        st.error("Μία λέξη μόνο 😉")
                    elif norm_ans(g) == norm_ans(p_["answer"]):
                        st.balloons()
                        st.success("Σωστά! 🎉 %s%s" % (p_["explain"], " (+5 πόντοι)" if m else ""))
                        if m:
                            give_bonus(m, 5, "κρυπτόλεξο", p_["id"])
                    else:
                        add_fail(_ka)
                        st.error("Όχι ακόμα - ξαναπροσπάθησε!")
    for _, p_ in pz[pz["kind"] == "saint"].iterrows():
        st.subheader("😇 Ποιος Άγιος είναι;")
        with st.container(border=True):
            hints = [h for h in (p_["hint1"], p_["hint2"], p_["hint3"]) if h.strip()]
            prev = already_played(p_["id"])
            if prev is not None:
                st.success("✔ Το έπαιξες: %s. %s" % (p_["answer"], p_["explain"]))
                continue
            # το επίπεδο στοιχείων κρατιέται στον server (όχι στο κινητό), για να μη «μηδενίζει» με ανανέωση
            k_ = "%s:%s" % (m["code"] if m else client_key()[0], p_["id"])
            _hg = _guard()["hint"]
            n_ = _hg.get(k_, 1)
            for i, h in enumerate(hints[:n_]):
                st.markdown("**Στοιχείο %d:** %s" % (i + 1, H(h)))
            st.caption("Βρες τον με %d στοιχείο/α → %d πόντοι" % (n_, {1: 15, 2: 10}.get(n_, 5)))
            g = st.text_input("Ποιος είναι;", key="sg_" + p_["id"])
            c1_, c2_, c3_ = st.columns(3)
            _ks = "sg:" + k_
            if c1_.button("Έλεγχος", key="sgb_" + p_["id"], type="primary") and g.strip():
                a_, b_ = saint_norm(g), saint_norm(p_["answer"])
                if too_many(_ks + str(n_), 2, 86400):
                    st.warning("Έκανες 2 λάθη με αυτά τα στοιχεία - πάρε άλλο στοιχείο.")
                elif a_ and (a_ == b_ or (len(a_) >= 4 and a_ in b_)
                             or (b_ in a_ and len(a_) <= len(b_) + 6)):
                    pts = {1: 15, 2: 10}.get(n_, 5)
                    st.balloons()
                    st.success("Σωστά! Είναι ο/η %s. %s%s" % (p_["answer"], p_["explain"], (" (+%d πόντοι)" % pts) if m else ""))
                    if m:
                        give_bonus(m, pts, "Άγιος", p_["id"])
                else:
                    add_fail(_ks + str(n_))
                    st.error("Όχι... δοκίμασε ξανά ή πάρε άλλο στοιχείο.")
            if n_ < len(hints) and c2_.button("➕ Άλλο στοιχείο", key="sgn_" + p_["id"]):
                _hg[k_] = n_ + 1
                st.rerun()
            if c3_.button("🏳️ Πες μου", key="sgg_" + p_["id"]):
                st.info("Είναι ο/η **%s**. %s" % (p_["answer"], p_["explain"]))
                if m:
                    give_bonus(m, 0, "παράλειψη", p_["id"])
    if not m:
        st.caption("💡 Κάνε είσοδο για να μαζεύεις πόντους από τα παιχνίδια.")

# ----------------------------------------------------------------- 🏅 Εγώ
with T_ME:
    st.subheader("Η πρόοδός μου")
    if login_box("me"):
        m = member()
        sc = scores()
        mine = next((r for r in sc if r["code"] == m["code"]),
                    {"att": 0, "quiz": 0, "pts": 0, "chall": 0, "games": 0, "live": 0})
        rank = next((i + 1 for i, r in enumerate(sc) if r["code"] == m["code"]), "-")
        st.markdown('<div class="stat"><div><b>%d</b>πόντοι</div><div><b>%d</b>παρουσίες</div>'
                    '<div><b>%d</b>σωστά στο quiz</div><div><b>%s</b>θέση</div></div>' % (
                        mine["pts"], mine["att"], mine["quiz"], rank), unsafe_allow_html=True)
        st.markdown("#### Τα παράσημά μου")
        bd = "".join('<div class="bdg%s"><span>%s</span>%s</div>' % ("" if mine["att"] >= n else " off", ic, H(t))
                     for n, ic, t in BADGES)
        bd += "".join('<div class="bdg%s"><span>%s</span>%s</div>' % ("" if mine["quiz"] >= n else " off", ic, H(t))
                      for n, ic, t in QUIZ_BADGES)
        bd += "".join('<div class="bdg%s"><span>%s</span>%s</div>' % ("" if mine.get(k, 0) >= n else " off", ic, H(t))
                      for k, n, ic, t in EXTRA_BADGES)
        st.markdown(bd, unsafe_allow_html=True)
        nxt = next(((n, t) for n, _, t in BADGES if mine["att"] < n), None)
        if nxt:
            st.progress(min(1.0, mine["att"] / nxt[0]), text="Ακόμα %d παρουσίες για «%s»" % (nxt[0] - mine["att"], nxt[1]))
        st.markdown("#### 🏆 Κατάταξη")
        st.caption("10 για κάθε παρουσία · 5 για σωστή απάντηση quiz · πόντοι από προκλήσεις, live quiz και παιχνίδια")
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
with T_PHOTOS:
    st.subheader("Φωτογραφίες & βίντεο")
    if login_box("photos"):
        al = T("albums")
        al["_d"] = al["date"].map(pdate)
        if not len(al):
            st.caption("Δεν υπάρχουν άλμπουμ ακόμα.")
        else:
            al = al.sort_values("date", ascending=False)
            labels = {r["id"]: "📁 %s" % r["title"] + (" · %s" % nice_date(r["_d"]) if nice_date(r["_d"]) else "")
                      for _, r in al.iterrows()}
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

# ----------------------------------------------------------------- 💬 Παρέα
with T_PAREA:
    m = member()
    chs = active_challenges()
    if len(chs):
        for _, ch_ in chs.iterrows():
            challenge_card(ch_, "parea")
    st.subheader("🧱 Τοίχος μηνυμάτων")
    wl = T("wall")
    wl = wl[wl["approved"].map(yes).astype(bool)].sort_values("ts", ascending=False).head(30)
    if not len(wl):
        st.caption("Ακόμα άδειος - γράψε πρώτος!")
    for _, w_ in wl.iterrows():
        st.markdown('<div class="wall">%s<div class="w">— %s · %s</div></div>' % (
            H(w_["text"]).replace("\n", "<br>"), H(w_["name"] or "ανώνυμα"), H(w_["ts"][:10])), unsafe_allow_html=True)
    if m:
        with st.form("wallf", clear_on_submit=True):
            wt = st.text_area("Γράψε κάτι στον τοίχο (ευχή, ευχαριστώ, σκέψη...)", max_chars=300)
            an_ = st.checkbox("Ανώνυμα")
            if st.form_submit_button("Στείλε ✍️") and wt.strip():
                add("wall", text=wt.strip(), name="" if an_ else m["name"], ts=datetime.now(TZ).isoformat()[:16], approved="")
                st.success("Στάλθηκε! Θα εμφανιστεί μόλις το δει ο ομαδάρχης.")
    else:
        st.caption("Κάνε είσοδο για να γράψεις στον τοίχο.")
    st.subheader("❓ Ρώτα ανώνυμα")
    st.write("Μια απορία για την πίστη, τη ζωή ή το θέμα της συνάντησης; Ρώτα χωρίς όνομα - θα απαντηθεί στη συνάντηση.")
    with st.form("qf", clear_on_submit=True):
        qt = st.text_area("Η ερώτησή σου", max_chars=500)
        if st.form_submit_button("Στείλε ❓") and qt.strip():
            add("questions", text=qt.strip(), ts=datetime.now(TZ).isoformat()[:16], status="νέα")
            st.success("Στάλθηκε ανώνυμα. Ευχαριστούμε!")

# ----------------------------------------------------------------- 💡 Ιδέες
with T_PAREA:
    st.subheader("Κουτί ιδεών")
    st.write("Έχεις ιδέα για δράση, εκδρομή ή θέμα συζήτησης; Γράψ' την εδώ - και ανώνυμα.")
    with st.form("idea", clear_on_submit=True):
        txt = st.text_area("Η ιδέα σου", max_chars=600)
        nm = st.text_input("Όνομα (προαιρετικό)")
        if st.form_submit_button("Στείλε 💡") and txt.strip():
            add("ideas", text=txt.strip(), name=nm.strip(), ts=datetime.now(TZ).isoformat()[:16])
            st.success("Ευχαριστούμε! Η ιδέα σου στάλθηκε στους ομαδάρχες.")

# ----------------------------------------------------------------- 📞 Τηλέφωνα
with T_PHONES:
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
with T_ADMIN:
    if not is_admin():
        st.subheader("Διαχείριση")
        with st.form("adm"):
            pw = st.text_input("Κωδικός διαχειριστή", type="password")
            if st.form_submit_button("Είσοδος"):
                ck, ip = client_key()
                kad = "admin:" + (ip or ck)
                if too_many(kad, 5, 900) or too_many("admin:ALL", 30, 3600):
                    st.error("🔒 Πολλές λάθος προσπάθειες. Η είσοδος διαχειριστή κλείδωσε για λίγα λεπτά.")
                elif pw == ADMIN_PASSWORD:
                    clear_fails(kad)
                    st.session_state["admin"] = True
                    st.session_state["admin_t"] = time.time()
                    st.rerun()
                else:
                    add_fail(kad, "admin:ALL")
                    time.sleep(1.5)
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

        _jreq = int((T("members")["active"].str.strip().str.upper() == PENDING).sum())
        _pend = int((~T("wall")["approved"].map(yes).astype(bool)).sum()) + int((T("questions")["status"] == "νέα").sum())
        sec = st.radio("Τι θέλεις να κάνεις;", ["🆕 Νέα μέλη", "🎯 Αποστολή", "Νέα δράση", "Νέα ανακοίνωση", "🎮 Ζωντανό quiz", "📍 Check-in",
                                                "Ποιοι έρχονται", "Παρουσίες",
                                                "💬 Έγκριση",
                                                "🧩 Προκλήσεις & παιχνίδια", "🤝 Βάρδιες & Τι φέρνω", "⭐ Αξιολογήσεις",
                                                "Ιδέες", "Ψηφοφορίες / Quiz", "Λόγος & γιορτές", "Μέλη & κωδικοί",
                                                "Φωτογραφίες", "QR & μοίρασμα", "Επεξεργασία όλων"],
                       horizontal=True, key="adm_sec",
                       format_func=lambda o: o + (" (%d)" % _pend if o == "💬 Έγκριση" and _pend else "")
                                               + (" (%d)" % _jreq if o == "🆕 Νέα μέλη" and _jreq else ""))
        if _jreq and sec != "🆕 Νέα μέλη":
            st.warning("🆕 %d νέα αίτηση/εις μέλους περιμένουν έγκριση." % _jreq)

        if sec == "🆕 Νέα μέλη":
            mem_ = T("members")
            pend_ = mem_[(mem_["active"].str.strip().str.upper() == PENDING).astype(bool)]
            rq_ = {r["code"]: r for _, r in T("joinreq").iterrows()}
            if not len(pend_):
                st.success("Καμία αίτηση σε αναμονή. 👌")
                st.caption("Τα παιδιά κάνουν αίτηση από το «🙋 Είμαι καινούργιος/α» κάτω από την είσοδο μέλους.")
            teams_ = sorted({t for t in mem_["team"] if t.strip()})
            for _, r in pend_.iterrows():
                q = rq_.get(r["code"], {})
                with st.container(border=True):
                    st.markdown("**%s** · κωδικός `%s`" % (H(r["name"]), r["code"]))
                    st.caption("🕒 %s · 👥 %s" % (q.get("ts", "") if len(q) else "", (q.get("note", "") if len(q) else "") or "-"))
                    _sim = similar_members(r["name"], exclude_code=r["code"])
                    if _sim:
                        st.warning("⚠️ Μήπως είναι διπλή εγγραφή; Μοιάζει με: " + ", ".join(
                            "**%s** (%s%s)" % (H(x["name"]), x["team"] or "χωρίς ομάδα",
                                               ", σε αναμονή" if str(x["active"]).strip().upper() == PENDING else "")
                            for x in _sim) + ". Αν είναι το ίδιο παιδί, πάτα Απόρριψη.")
                    c1, c2, c3, c4 = st.columns([3, 2, 1, 1])
                    nn = c1.text_input("Όνομα", r["name"], key="jn_" + r["code"])
                    tt = c2.selectbox("Ομάδα", [""] + teams_ + ([r["team"]] if r["team"] and r["team"] not in teams_ else []),
                                      index=0 if not r["team"] else ([""] + teams_ + [r["team"]]).index(r["team"]),
                                      key="jt_" + r["code"])
                    if c3.button("✅ Έγκριση", key="ja_" + r["code"], type="primary"):
                        m2 = T("members")
                        ix = m2["code"] == r["code"]
                        m2.loc[ix, "active"] = "ΝΑΙ"
                        m2.loc[ix, "name"] = " ".join(nn.split()) or r["name"]
                        m2.loc[ix, "team"] = tt
                        save_df("members", m2)
                        delete_where("joinreq", code=r["code"])
                        st.toast("Εγκρίθηκε: %s ✅" % nn)
                        st.rerun()
                    if c4.button("✖️ Απόρριψη", key="jr_" + r["code"]):
                        delete_where("members", code=r["code"])
                        delete_where("joinreq", code=r["code"])
                        st.toast("Η αίτηση διαγράφηκε.")
                        st.rerun()
            st.caption("Εγκρίνεις μόνο παιδιά που ξέρεις ή που σου επιβεβαιώνει ομαδάρχης. "
                       "Μετά την έγκριση, το παιδί μπαίνει με τον κωδικό που είδε στην οθόνη του.")

        elif sec == "🎯 Αποστολή":
            ms = mission() or {}
            st.markdown("Ο **κοινός στόχος** της χρονιάς. Κάθε παρουσία, καλή πράξη (πρόκληση), βάρδια και «το φέρνω εγώ» "
                        "μετράει ένα βήμα. Τα σκαλοπάτια φαίνονται πάνω στη μπάρα στην Αρχική.")
            with st.form("misf"):
                c1_, c2_ = st.columns(2)
                t1 = c1_.text_input("Όνομα αποστολής", ms.get("title", "Πάμε μαζί!"))
                un = c2_.text_input("Μονάδα", ms.get("unit", "βήματα"))
                c1_, c2_, c3_ = st.columns(3)
                gl = c1_.number_input("Στόχος", 10, 100000, int(ms.get("_g", 1000)), step=50)
                d1 = c2_.date_input("Από", value=ms.get("_s", today()), format="DD/MM/YYYY")
                d2 = c3_.date_input("Μέχρι", value=ms.get("_e", today() + timedelta(days=180)), format="DD/MM/YYYY")
                rw = st.text_input("Το μεγάλο δώρο στο τέλος", ms.get("reward", "Εκδρομή! 🚌"))
                if st.form_submit_button("Αποθήκευση", type="primary"):
                    save_df("mission", pd.DataFrame([{"id": ms.get("id", ""), "title": t1.strip(), "unit": un.strip(),
                                                      "goal": str(int(gl)), "start": str(d1), "end": str(d2),
                                                      "reward": rw.strip(), "reset": ms.get("reset", "")}],
                                                    columns=TABLES["mission"]))
                    st.success("Αποθηκεύτηκε.")

            with st.expander("🗑️ Μηδενισμός βημάτων"):
                if str(ms.get("reset", "")).strip():
                    st.caption("Τελευταίος μηδενισμός: %s" % ms["reset"][:16])
                how = st.radio("Πώς;", ["🔄 Από την αρχή - κρατάω το ιστορικό",
                                        "🧨 Οριστική διαγραφή των εγγραφών"], key="rst_how")
                if how.startswith("🔄"):
                    st.caption("Η μπάρα γυρνά στο **0** και μετράει μόνο ό,τι γίνει από τώρα και πέρα. Οι παρουσίες και "
                               "οι προσωπικοί πόντοι των παιδιών **μένουν**.")
                    if st.checkbox("Ναι, θέλω μηδενισμό", key="rst_ok1") and st.button("🔄 Μηδενισμός τώρα", type="primary"):
                        rr = dict(ms)
                        save_df("mission", pd.DataFrame([{c: str(rr.get(c, "")) for c in TABLES["mission"] if c != "reset"} |
                                                         {"reset": now_ts()}], columns=TABLES["mission"]))
                        st.session_state.pop("mis_seen", None)
                        st.success("Έγινε! Τα βήματα ξεκινούν από το 0.")
                        st.rerun()
                else:
                    st.warning("Σβήνει **για πάντα** όλες τις παρουσίες, προκλήσεις, δηλώσεις σε βάρδιες και «το φέρνω εγώ» "
                               "μέσα στις ημερομηνίες της αποστολής. **Χάνονται και οι πόντοι** τους. Κατάλληλο μόνο "
                               "για να καθαρίσεις δοκιμές.")
                    cf = st.text_input("Γράψε ΔΙΑΓΡΑΦΗ για επιβεβαίωση", key="rst_cf")
                    if st.button("🧨 Οριστική διαγραφή", key="rst_go"):
                        if cf.strip().upper() != "ΔΙΑΓΡΑΦΗ":
                            st.error("Γράψε ΔΙΑΓΡΑΦΗ στο κουτί.")
                        else:
                            s0, e0 = ms.get("_s", today()), ms.get("_e", today())
                            ins = lambda d: d is not None and s0 <= d <= e0  # noqa
                            evd_ = {r["id"]: pdate(r["date"]) for _, r in T("events").iterrows()}
                            shd_ = {r["id"]: pdate(r["date"]) for _, r in T("shifts").iterrows()}
                            a_ = T("attendance")
                            save_df("attendance", a_[~a_["event_id"].map(lambda x: ins(evd_.get(x))).astype(bool)])
                            c_ = T("challdone")
                            save_df("challdone", c_[~c_["ts"].map(lambda x: ins(pdate(x))).astype(bool)])
                            h_ = T("shiftsign")
                            save_df("shiftsign", h_[~h_["shift_id"].map(lambda x: ins(shd_.get(x))).astype(bool)])
                            b_ = T("bring")
                            hit = b_["event_id"].map(lambda x: ins(evd_.get(x))).astype(bool)
                            b_.loc[hit, ["member", "name", "ts"]] = ["", "", ""]
                            save_df("bring", b_)
                            st.session_state.pop("mis_seen", None)
                            st.success("Διαγράφηκαν. Τα βήματα είναι 0.")
                            st.rerun()

            with st.expander("🕵️ Έλεγχος βημάτων (ποιος έκανε τι)"):
                per_, kinds_ = mission_acts(mission())
                st.caption("Αν κάτι μοιάζει περίεργο (π.χ. κάποιος με πολλές «καλές πράξεις» σε μία μέρα), "
                           "σβήσε τη γραμμή από ⚙️ → Επεξεργασία όλων.")
                mm_ = {r["code"]: r["name"] for _, r in T("members").iterrows()}
                if per_:
                    st.dataframe(pd.DataFrame(sorted(([mm_.get(c, c), n] for c, n in per_.items()), key=lambda x: -x[1]),
                                              columns=["Μέλος", "Βήματα"]), hide_index=True, use_container_width=True)
                cd_ = T("challdone")
                cd_["_day"] = cd_["ts"].str[:10]
                sus = cd_.groupby(["member", "_day"]).size()
                sus = sus[sus >= 3]
                for (c, d), n in sus.items():
                    st.warning("⚠️ %s: %d «καλές πράξεις» στις %s" % (mm_.get(c, c), n, d))
                at_ = T("attendance")
                rs_ = T("rsvps")
                for eid_, grp in at_.groupby("event_id"):
                    nr = int((rs_["event_id"] == eid_).sum())
                    if nr and len(grp) > nr + 5:
                        st.info("ℹ️ «%s»: %d check-in αλλά μόνο %d είχαν πει «θα έρθω» - μέτρησε κεφάλια!" % (
                            event_title(eid_), len(grp), nr))
            if ms:
                per_, kinds_ = mission_acts(mission())
                st.info("Μέχρι τώρα: **%s** %s (%s)." % (fmt_n(sum(per_.values())), ms.get("unit", ""),
                                                          ", ".join("%s %s" % (fmt_n(v), k) for k, v in kinds_.items())))
                st.caption("Μέσος ρυθμός που χρειάζεται: περίπου %d %s την εβδομάδα για να φτάσετε τον στόχο στην ώρα του." % (
                    max(0, int((mission()["_g"] - sum(per_.values())) / max(1, ((mission()["_e"] - today()).days / 7)))),
                    ms.get("unit", "")))
            st.markdown("**🪜 Σκαλοπάτια** (στη στήλη *at* ο αριθμός, στο *title* τι ξεκλειδώνει - π.χ. `250` · `Βραδιά ταινίας με πίτσα`)")
            mle = st.data_editor(T("milestones"), num_rows="dynamic", use_container_width=True, key="ed_ml",
                                 column_config={"id": None})
            if st.button("Αποθήκευση σκαλοπατιών"):
                save_df("milestones", mle)
                st.success("Αποθηκεύτηκε.")
            st.markdown("**🙋 Ρόλοι του μήνα** (φαίνονται στην Αρχική · *until* = μέχρι πότε, π.χ. 2027-01-31)")
            st.caption("Ιδέες: 📸 Φωτογράφος του μήνα · 🧩 Γράφει το quiz · 📰 Ρεπόρτερ · 🎵 Υπεύθυνος μουσικής · 🤝 Υποδοχή νέων μελών")
            roe = st.data_editor(T("roles"), num_rows="dynamic", use_container_width=True, key="ed_roles",
                                 column_config={"id": None})
            if st.button("Αποθήκευση ρόλων"):
                save_df("roles", roe)
                st.success("Αποθηκεύτηκε.")
            st.caption("Οι μπάρες ανά ομάδα εμφανίζονται όταν τα μέλη έχουν συμπληρωμένη «Ομάδα» (⚙️ → Μέλη & κωδικοί) "
                       "και υπάρχουν τουλάχιστον 2 ομάδες.")

        if sec == "🎮 Ζωντανό quiz":
            L = live_state()
            if not L["on"]:
                st.markdown("Γράψε τις ερωτήσεις σε **σετ** (π.χ. «Χριστούγεννα»). Επιλογές χωρισμένες με **|** "
                            "(2 έως 6) και στο *correct* η σωστή, ακριβώς όπως στις επιλογές.")
                lq = st.data_editor(T("livequiz"), num_rows="dynamic", use_container_width=True, key="ed_lq",
                                    column_config={"id": None})
                if st.button("Αποθήκευση ερωτήσεων"):
                    save_df("livequiz", lq)
                    st.success("Αποθηκεύτηκε.")
                sets = sorted(x for x in set(T("livequiz")["set"]) if x.strip())
                if sets:
                    c1_, c2_ = st.columns([2, 1])
                    sset = c1_.selectbox("Σετ ερωτήσεων", sets)
                    if c2_.button("▶️ Έναρξη παιχνιδιού", type="primary", use_container_width=True):
                        qs = []
                        for _, r in T("livequiz")[T("livequiz")["set"] == sset].iterrows():
                            opts = [o.strip() for o in r["options"].split("|") if o.strip()][:6]
                            if len(opts) >= 2:
                                qs.append({"question": r["question"], "options": opts,
                                           "correct": opts.index(r["correct"].strip()) if r["correct"].strip() in opts else -1})
                        if qs:
                            with L["lock"]:
                                L.update({"on": True, "set": sset, "qs": qs, "i": 0, "phase": "question", "t0": time.time(),
                                          "ans": {}, "score": {}, "names": {}, "last": {}, "saved": False})
                            st.rerun()
                        else:
                            st.error("Το σετ δεν έχει έγκυρες ερωτήσεις.")
                st.caption("Τα παιδιά παίζουν από την καρτέλα 🎮 Live στο κινητό τους. Αυτή τη σελίδα άνοιξέ τη "
                           "στον υπολογιστή του προβολέα (F11 για πλήρη οθόνη).")
            else:
                @st.fragment(run_every=1)
                def live_admin_panel():
                    L = live_state()
                    q = live_q(L)
                    nans = len(L["ans"].get(L["i"], {}))
                    players = len(L["names"])
                    if L["phase"] == "question" and q:
                        left = max(0, LIVE_LIMIT - int(time.time() - L["t0"]))
                        opts_html = "".join('<div class="bar"><span class="l">%s %s</span></div>' % (
                            SHAPES[k % len(SHAPES)], H(o)) for k, o in enumerate(q["options"]))
                        st.markdown('<div class="proj"><span class="lvt">Ερώτηση %d/%d</span><div class="q">%s</div>%s'
                                    '<div class="t">%d″</div><div>✋ %d απαντήσεις · 👥 %d παίκτες</div></div>' % (
                                        L["i"] + 1, len(L["qs"]), H(q["question"]), opts_html, left, nans, players),
                                    unsafe_allow_html=True)
                        if st.button("✅ Δείξε τη σωστή απάντηση", type="primary", use_container_width=True):
                            live_reveal(L)
                            st.rerun(scope="fragment")
                    elif L["phase"] == "reveal" and q:
                        cnt = {}
                        for _, (k, _el) in L["ans"].get(L["i"], {}).items():
                            cnt[k] = cnt.get(k, 0) + 1
                        mx = max([1] + list(cnt.values()))
                        bars = "".join('<div class="bar%s"><span class="l">%s %s%s</span><span class="b" style="width:%d%%"></span>'
                                       '<span class="n">%d</span></div>' % (
                                           " ok" if k == q["correct"] else "", SHAPES[k % len(SHAPES)], H(o),
                                           " ✅" if k == q["correct"] else "", int(50 * cnt.get(k, 0) / mx) + 2, cnt.get(k, 0))
                                       for k, o in enumerate(q["options"]))
                        lead = "".join('<div class="lb"><span class="r">%s</span>%s<span class="p">%d</span></div>' % (
                            {0: "🥇", 1: "🥈", 2: "🥉"}.get(i, str(i + 1)), H(L["names"].get(c, "")), sc)
                            for i, (c, sc) in enumerate(live_rank(L)[:5]))
                        st.markdown('<div class="proj"><div class="q">%s</div>%s<h3>🏆 Κατάταξη</h3>%s</div>' % (
                            H(q["question"]), bars, lead), unsafe_allow_html=True)
                        if L["i"] + 1 < len(L["qs"]):
                            if st.button("➡️ Επόμενη ερώτηση", type="primary", use_container_width=True):
                                with L["lock"]:
                                    L["i"] += 1
                                    L["phase"] = "question"
                                    L["t0"] = time.time()
                                st.rerun(scope="fragment")
                        elif st.button("🏁 Τέλος & πόντοι", type="primary", use_container_width=True):
                            live_finish(L)
                            st.rerun(scope="fragment")
                    elif L["phase"] == "end":
                        lead = "".join('<div class="lb"><span class="r">%s</span>%s<span class="p">%d</span></div>' % (
                            {0: "🥇", 1: "🥈", 2: "🥉"}.get(i, str(i + 1)), H(L["names"].get(c, "")), sc)
                            for i, (c, sc) in enumerate(live_rank(L)[:10]))
                        st.markdown('<div class="proj"><div class="q">🏁 Συγχαρητήρια!</div>%s</div>' % lead,
                                    unsafe_allow_html=True)
                        st.caption("Οι πόντοι πέρασαν στα μέλη.")
                    if st.button("⏹ Κλείσιμο παιχνιδιού"):
                        if L["phase"] != "end" and any(L["ans"].values()):
                            live_finish(L)
                        with L["lock"]:
                            L["on"] = False
                            L["phase"] = "idle"
                        st.rerun()

                live_admin_panel()

        if sec == "📍 Check-in":
            st.caption("Δείξε τον κωδικό (ή το QR) στην οθόνη/προβολέα. Τα παιδιά κάνουν check-in από την Αρχική (ή σκανάροντας) "
                       "και παίρνουν παρουσία + 10 πόντους. 🔐 Ο κωδικός **αλλάζει κάθε λεπτό**, οπότε μια φωτογραφία "
                       "που στέλνεται σε όποιον λείπει δεν ισχύει μετά από ~3 λεπτά. Κλείσ' το όταν τελειώσει το check-in.")
            ev_all = T("events")
            ev_all["_d"] = ev_all["date"].map(pdate)
            near = ev_all[ev_all["_d"].map(lambda d: d is not None and abs((d - today()).days) <= 1).astype(bool)]
            pool = near if len(near) else ev_all.sort_values("date", ascending=False).head(10)
            if not len(pool):
                st.info("Φτιάξε πρώτα μια δράση.")
            else:
                labels = {r["id"]: "%s · %s" % (r["title"], nice_date(r["_d"])) for _, r in pool.iterrows()}
                eid = st.selectbox("Δράση", list(labels), format_func=lambda k: labels[k])
                ci = T("checkin")
                cur_ci = ci[(ci["event_id"] == eid) & (ci["date"] == str(today()))]
                tok = cur_ci.iloc[-1]["token"] if len(cur_ci) else ""
                if not tok or tok.startswith("X:"):
                    tok = ""
                    if len(cur_ci):
                        st.info("⛔ Το check-in για σήμερα είναι κλειστό.")
                    if st.button("🔑 Άνοιγμα check-in", type="primary"):
                        add("checkin", event_id=eid, token=uuid.uuid4().hex[:12], date=str(today()))
                        st.rerun()
                if tok:
                    @st.fragment(run_every=5)
                    def _ci_live(seed=tok):
                        code_ = ci_code(seed)
                        left_ = CI_STEP - int(time.time()) % CI_STEP
                        c1_, c2_ = st.columns([1, 1])
                        c1_.markdown('<div class="proj"><div>Κωδικός check-in</div><div class="t" style="font-size:4rem">%s</div>'
                                     '<div class="muted">αλλάζει σε %d″ · Αρχική → «Κάνε check-in»</div></div>' % (code_, left_),
                                     unsafe_allow_html=True)
                        url = app_url()
                        if url:
                            try:
                                c2_.image(qr_png(url + "?checkin=" + code_), use_container_width=True)
                            except Exception:
                                c2_.caption("(Για QR βάλε APP_URL στα Secrets)")
                    _ci_live()
                    if st.button("⛔ Κλείσιμο check-in"):
                        full_ = T("checkin")
                        full_.loc[full_["token"] == tok, "token"] = "X:" + tok
                        save_df("checkin", full_)
                        st.rerun()
                    at_ = T("attendance")
                    who = at_[at_["event_id"] == eid].drop_duplicates("member")
                    rs_ = T("rsvps")
                    said = set(rs_[rs_["event_id"] == eid]["member"])
                    c1_, c2_ = st.columns([2, 1])
                    c1_.markdown("**👥 Έχουν κάνει check-in: %d**" % len(who))
                    heads = c2_.number_input("🧮 Μέτρησα παιδιά", 0, 500, 0, key="heads_" + eid,
                                             help="Μέτρησε κεφάλια στην αίθουσα. Αν τα check-in είναι περισσότερα, κάποιος κλέβει.")
                    if heads and len(who) > heads:
                        st.error("⚠️ %d check-in αλλά μετρήθηκαν %d παιδιά - %d παραπάνω! Δες ποιος λείπει από την αίθουσα "
                                 "και σβήσ' τον με το 🗑." % (len(who), heads, len(who) - heads))
                    st.caption("⚠️ = δεν είχε πει «θα έρθω» (δεν σημαίνει απαραίτητα κάτι - απλώς ρίξε μια ματιά).")
                    for _, w_ in who.sort_values("ts").iterrows():
                        c1_, c2_ = st.columns([5, 1])
                        c1_.write("%s %s · %s" % ("✅" if w_["member"] in said else "⚠️", w_["name"], str(w_["ts"])[11:16] or "-"))
                        if c2_.button("🗑", key="cidel_" + w_["id"], help="Δεν είναι εδώ - σβήσε το check-in"):
                            delete_where("attendance", id=w_["id"])
                            st.rerun()
                    if st.button("🔄 Ανανέωση λίστας"):
                        _bump("attendance")
                        st.rerun()

        if sec.startswith("💬 Έγκριση"):
            st.markdown("**🧱 Τοίχος - περιμένουν έγκριση**")
            wl_all = T("wall")
            pend = wl_all[~wl_all["approved"].map(yes).astype(bool)]
            if not len(pend):
                st.caption("Τίποτα για έγκριση.")
            for _, w_ in pend.iterrows():
                with st.container(border=True):
                    st.write(w_["text"])
                    st.caption("— %s · %s" % (w_["name"] or "ανώνυμα", w_["ts"]))
                    c1_, c2_ = st.columns(2)
                    if c1_.button("✅ Έγκριση", key="wa_" + w_["id"], use_container_width=True):
                        wl_all.loc[wl_all["id"] == w_["id"], "approved"] = "ΝΑΙ"
                        save_df("wall", wl_all)
                        st.rerun()
                    if c2_.button("🗑 Διαγραφή", key="wd_" + w_["id"], use_container_width=True):
                        delete_where("wall", id=w_["id"])
                        st.rerun()
            appr = wl_all[wl_all["approved"].map(yes).astype(bool)]
            if len(appr):
                with st.expander("Εγκεκριμένα (%d)" % len(appr)):
                    for _, w_ in appr.iterrows():
                        c1_, c2_ = st.columns([5, 1])
                        c1_.write("%s — _%s_" % (w_["text"], w_["name"] or "ανώνυμα"))
                        if c2_.button("🗑", key="wdx_" + w_["id"]):
                            delete_where("wall", id=w_["id"])
                            st.rerun()
            st.markdown("**❓ Ανώνυμες ερωτήσεις**")
            qq = T("questions")
            if not len(qq):
                st.caption("Καμία ερώτηση.")
            for _, q_ in qq.iloc[::-1].iterrows():
                with st.container(border=True):
                    st.write(("🆕 " if q_["status"] == "νέα" else "✔ ") + q_["text"])
                    st.caption(q_["ts"])
                    c1_, c2_ = st.columns(2)
                    if q_["status"] == "νέα" and c1_.button("✔ Απαντήθηκε", key="qa_" + q_["id"], use_container_width=True):
                        qq.loc[qq["id"] == q_["id"], "status"] = "απαντήθηκε"
                        save_df("questions", qq)
                        st.rerun()
                    if c2_.button("🗑 Διαγραφή", key="qd_" + q_["id"], use_container_width=True):
                        delete_where("questions", id=q_["id"])
                        st.rerun()

        if sec == "🧩 Προκλήσεις & παιχνίδια":
            st.markdown("**🤝 Νέα πρόκληση της εβδομάδας**")
            with st.form("nch", clear_on_submit=True):
                t1 = st.text_input("Τίτλος *", placeholder="π.χ. Τηλεφώνησε σε έναν παππού ή γιαγιά")
                tx = st.text_area("Περιγραφή")
                c1_, c2_, c3_ = st.columns(3)
                d1 = c1_.date_input("Από", value=today(), format="DD/MM/YYYY")
                d2 = c2_.date_input("Μέχρι", value=today() + timedelta(days=6), format="DD/MM/YYYY")
                pt = c3_.number_input("Πόντοι", 1, 50, 10)
                if st.form_submit_button("Δημοσίευση", type="primary") and t1.strip():
                    add("challenges", title=t1.strip(), text=tx.strip(), start=str(d1), end=str(d2), points=str(int(pt)))
                    st.success("Δημοσιεύτηκε.")
            cd_ = T("challdone")
            for _, c_ in T("challenges").iloc[::-1].head(8).iterrows():
                st.write("• **%s** (%s → %s): %d μέλη" % (c_["title"], c_["start"], c_["end"], int((cd_["ch_id"] == c_["id"]).sum())))
            st.markdown("**🧩 Νέο παιχνίδι**")
            st.caption("🎲 Τα παιχνίδια αλλάζουν **μόνα τους κάθε μέρα** (κρυπτόλεξο, «Ποιος Άγιος», 3 ερωτήσεις) από "
                       "έτοιμη συλλογή. Όσα φτιάχνεις εδώ **μπαίνουν στη σειρά** με τα υπόλοιπα - ή, αν διαλέξεις "
                       "ημερομηνία, εμφανίζονται **εκείνη τη μέρα**.")
            with st.form("npz", clear_on_submit=True):
                kind = st.radio("Είδος", ["anagram", "saint"], horizontal=True,
                                format_func=lambda k: {"anagram": "🔤 Κρυπτόλεξο", "saint": "😇 Ποιος Άγιος"}[k])
                ans_ = st.text_input("Απάντηση * (λέξη για κρυπτόλεξο / όνομα Αγίου)")
                h1 = st.text_input("Βοήθεια / 1ο στοιχείο")
                h2 = st.text_input("2ο στοιχείο (μόνο για Άγιο)")
                h3 = st.text_input("3ο στοιχείο (μόνο για Άγιο)")
                ex = st.text_input("Εξήγηση που φαίνεται στο τέλος")
                on_day = st.checkbox("Σε συγκεκριμένη μέρα")
                dd_ = st.date_input("Μέρα", value=today(), format="DD/MM/YYYY")
                if st.form_submit_button("Δημοσίευση", type="primary") and ans_.strip():
                    add("puzzles", kind=kind, answer=ans_.strip(), hint1=h1.strip(), hint2=h2.strip(), hint3=h3.strip(),
                        explain=ex.strip(), active=str(dd_) if on_day else "ΝΑΙ")
                    st.success("Δημοσιεύτηκε στην καρτέλα 🧩.")
            st.caption("active: **ΝΑΙ** = μπαίνει στη σειρά · **2026-12-24** = εκείνη τη μέρα · **ΟΧΙ** = κρυμμένο")
            pz_ = st.data_editor(T("puzzles"), num_rows="dynamic", use_container_width=True, key="ed_pz",
                                 column_config={"id": None})
            if st.button("Αποθήκευση παιχνιδιών"):
                save_df("puzzles", pz_)
                st.success("Αποθηκεύτηκε.")

        if sec == "🤝 Βάρδιες & Τι φέρνω":
            st.markdown("**🤝 Νέα βάρδια εθελοντισμού**")
            with st.form("nsh", clear_on_submit=True):
                t1 = st.text_input("Τίτλος *", placeholder="π.χ. Συσσίτιο")
                c1_, c2_, c3_ = st.columns(3)
                d1 = c1_.date_input("Ημερομηνία", value=today(), format="DD/MM/YYYY")
                h1 = c2_.text_input("Ώρα", "10:00")
                sl = c3_.number_input("Θέσεις", 1, 100, 5)
                nt = st.text_input("Σημείωση")
                if st.form_submit_button("Δημοσίευση", type="primary") and t1.strip():
                    add("shifts", title=t1.strip(), date=str(d1), time=h1.strip(), slots=str(int(sl)), note=nt.strip())
                    st.success("Δημοσιεύτηκε στην καρτέλα 🙋 Ομάδες.")
            ss_ = T("shiftsign")
            for _, sh_ in T("shifts").sort_values("date", ascending=False).head(8).iterrows():
                who = ss_[ss_["shift_id"] == sh_["id"]]
                st.write("• **%s** %s: %s" % (sh_["title"], sh_["date"], ", ".join(who["name"]) or "-"))
                _sd = pdate(sh_["date"])
                if len(who) and _sd is not None and _sd <= today():
                    nm_ = {r["id"]: r["name"] for _, r in who.iterrows()}
                    cur_ns = [r["id"] for _, r in who.iterrows() if yes(r["noshow"])]
                    ns_ = st.multiselect("❌ Δεν ήρθαν (δεν μετράει βήμα)", list(nm_), default=cur_ns,
                                         format_func=lambda k, d=nm_: d[k], key="ns_" + sh_["id"])
                    if sorted(ns_) != sorted(cur_ns):
                        full_ = T("shiftsign")
                        full_["noshow"] = [("ΝΑΙ" if i in ns_ else "") if i in nm_ else v
                                           for i, v in zip(full_["id"], full_["noshow"])]
                        save_df("shiftsign", full_)
                        st.rerun()
            st.markdown("**🎒 Τι φέρνω (για μια δράση)**")
            ev_all = T("events")
            ev_all["_d"] = ev_all["date"].map(pdate)
            ev_up = ev_all[ev_all["_d"].map(lambda d: d is not None and d >= today()).astype(bool)].sort_values("date")
            if len(ev_up):
                labels = {r["id"]: "%s · %s" % (r["title"], nice_date(r["_d"])) for _, r in ev_up.iterrows()}
                eid = st.selectbox("Δράση ", list(labels), format_func=lambda k: labels[k])
                with st.form("nbr", clear_on_submit=True):
                    its = st.text_area("Τι χρειάζεται (ένα ανά γραμμή)", placeholder="Αναψυκτικά\nΠοτήρια\nΜπάλα")
                    if st.form_submit_button("Προσθήκη") and its.strip():
                        for line in its.splitlines():
                            if line.strip():
                                add("bring", event_id=eid, item=line.strip())
                        st.success("Προστέθηκαν. Φαίνονται στην Αρχική, κάτω από τη δράση.")
                br_ = T("bring")
                for _, b_ in br_[br_["event_id"] == eid].iterrows():
                    c1_, c2_ = st.columns([5, 1])
                    c1_.write("• %s → %s" % (b_["item"], b_["name"] or "—"))
                    if c2_.button("🗑", key="brd_" + b_["id"]):
                        delete_where("bring", id=b_["id"])
                        st.rerun()
            else:
                st.caption("Δεν υπάρχουν επόμενες δράσεις.")

        if sec == "⭐ Αξιολογήσεις":
            rt = T("ratings")
            ev_all = T("events")
            if not len(rt):
                st.caption("Καμία αξιολόγηση ακόμα. Τα μέλη τις βλέπουν στην Αρχική έως 7 μέρες μετά από κάθε δράση.")
            for eid_, grp in rt.groupby("event_id"):
                stars = [int(x) for x in grp["stars"] if str(x).isdigit()]
                avg = sum(stars) / len(stars) if stars else 0
                with st.expander("%s · ⭐ %.1f (%d)" % (event_title(eid_), avg, len(stars))):
                    for _, r in grp.iterrows():
                        if r["comment"]:
                            st.write("%s %s" % ("⭐" * int(r["stars"] or 0), r["comment"]))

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
                    old_ = {r["member"]: r for _, r in at[at["event_id"] == eid].iterrows()}
                    new = pd.DataFrame([{"id": old_[c]["id"] if c in old_ else "", "event_id": eid, "member": c,
                                         "name": names[c], "ts": old_[c]["ts"] if c in old_ else now_ts()} for c in sel_],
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
                _sub = st.form_submit_button("Νέο μέλος με κωδικό")
                if _sub and nm.strip() and any(name_key(x["name"]) == name_key(nm) for x in similar_members(nm)):
                    st.warning("Υπάρχει ήδη μέλος με αυτό το όνομα - δες τον πίνακα παρακάτω. Αν είναι άλλο παιδί, "
                               "πρόσθεσε 2ο γράμμα επωνύμου.")
                elif _sub and nm.strip():
                    existing = set(T("members")["code"])
                    code = str(random.randint(100000, 999999))
                    while code in existing:
                        code = str(random.randint(100000, 999999))
                    add("members", code=code, name=nm.strip(), team=tm.strip(), active="ΝΑΙ")
                    st.success("Ο κωδικός του/της %s είναι: **%s**" % (nm.strip(), code))
            _mm = T("members")
            _grp = {}
            for _, r in _mm.iterrows():
                _grp.setdefault(name_key(r["name"]), []).append(r)
            _dups = [g for g in _grp.values() if len(g) > 1 and name_key(g[0]["name"])]
            if _dups:
                st.warning("⚠️ Πιθανές διπλοεγγραφές (ίδιο όνομα): " + " · ".join(
                    "%s → κωδικοί %s" % (H(g[0]["name"]), ", ".join(x["code"] for x in g)) for g in _dups)
                    + ". Κράτα έναν και στους άλλους γράψε **ΟΧΙ** στο active (ή σβήσε τη γραμμή).")
            mdf = st.data_editor(T("members"), num_rows="dynamic", use_container_width=True, key="ed_members")
            if st.button("Αποθήκευση μελών"):
                save_df("members", mdf)
                st.success("Αποθηκεύτηκε.")

        elif sec == "Επεξεργασία όλων":
            names = {"events": "Δράσεις", "news": "Ανακοινώσεις", "program": "Πρόγραμμα Σαββάτου",
                     "groups": "Υποομάδες", "albums": "Άλμπουμ φωτογραφιών", "contacts": "Τηλέφωνα",
                     "shifts": "Βάρδιες", "challenges": "Προκλήσεις", "puzzles": "Παιχνίδια",
                     "livequiz": "Ερωτήσεις live quiz", "bring": "Τι φέρνω", "bonus": "Μπόνους πόντοι",
                     "attendance": "Παρουσίες (όλες)", "challdone": "Προκλήσεις που έγιναν",
                     "shiftsign": "Δηλώσεις σε βάρδιες", "answers": "Απαντήσεις quiz"}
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
