#!/usr/bin/env python3
"""career-coach helper CLI. Stdlib only.

Subcommands:
  doctor          check vault paths, Fact Sheet, data files, search phase, config values still copied from
                  config.example.toml (--net also probes ATS APIs)
  facts           print usable (verified) facts from the Fact Sheet; --all shows blocked rows too
  check           lint a draft: em dashes, length, old template frames, verdicts, weak asks, hedges, stock
                  phrases, long or comma-heavy sentences, and every number against the Fact Sheet; --batch also
                  compares drafts with each other (same opening, same ask, asks or subjects that start alike,
                  shared phrases). WARN lines must be fixed; STYLE lines are a judgment call
  jobs            list open roles for a company from Greenhouse, Lever, Ashby or BambooHR with posted dates
  sweep           every board in Data/ats.tsv at once: business roles posted in the last N days
  questions       the application form questions for one Greenhouse, Lever, Ashby or BambooHR posting
  warm            find warm paths into a company from the vault, LinkedIn export and sponsor notes
  known           list company notes already in the vault with last update and status
  upsert-company  create or update a company note from JSON (keeps human-owned fields and Notes)
  upsert-person   create or update a person note from JSON (refuses rows without a source URL)
  log-run         write a run log note from a markdown body
  status          pipeline summary: stages, home-region share, due actions, follow-ups
  mark            record what the user did: --person X --outreach sent, or --company X --status talking
  applied         record an application on the company note (status, follow-up date, Applications block)
  due             one list of company next_date, person next_touch and application follow-ups due within N days
  brief           one screen to start a session: live loops, replies, ranked next steps, pipeline
  stale           people with outreach sent, no reply and no touch in 21+ days; --apply marks them dormant
  reach           fill email and linkedin_degree on People notes from Data/reach.tsv and Connections.csv
  loop            the Apply Loop: per person, note sent, application, follow-up email, reply and the next step
  metrics         reply, accept and screen rates by week, channel, person kind, warm path, tier, proof, style,
                  ask type and variant
  lint            scan skill-written notes for em dashes, missing sources, broken markers and bad enum values
  import-tracker  --dry-run: print the `applied` calls the Application Tracker table implies
  init            write a starter config file (never overwrites one that exists)

Config: --config, else $JOB_KIT_CONFIG, else ~/.config/job-search-kit/config.toml.
Vault root: --vault, else $CAREER_VAULT, else [paths] vault in the config.
Every write goes through this file so formats stay identical across runs.
"""
import argparse
import csv
import datetime as dt
import glob
import html
import json
import os
import re
import stat
import statistics
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request

TODAY = dt.date.fromisoformat(os.environ["CAREER_TODAY"]) if os.environ.get("CAREER_TODAY") else dt.date.today()
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) job-search-kit/1.0"
DEFAULT_CONFIG = "~/.config/job-search-kit/config.toml"


# ---------------------------------------------------------------- config

def _toml_value(raw, where):
    """One TOML value from the subset the kit uses: strings, ints, floats, bools, flat arrays."""
    v = raw.strip()
    if v.startswith('"'):
        m = re.match(r'"((?:[^"\\]|\\.)*)"', v)
        if not m:
            raise ValueError(f"{where}: unterminated string")
        return json.loads('"' + m.group(1) + '"')
    if v.startswith("'"):
        end = v.find("'", 1)
        if end == -1:
            raise ValueError(f"{where}: unterminated string")
        return v[1:end]
    if v.startswith("["):
        inner, items, buf, q = v[1:], [], "", None
        depth_close = None
        for i, ch in enumerate(inner):
            if q:
                buf += ch
                if ch == q and (q == "'" or buf[-2:-1] != "\\"):
                    q = None
                continue
            if ch in "\"'":
                q = ch
                buf += ch
            elif ch == ",":
                if buf.strip():
                    items.append(_toml_value(buf, where))
                buf = ""
            elif ch == "]":
                depth_close = i
                break
            elif ch == "#":
                break
            else:
                buf += ch
        if depth_close is None:
            raise ValueError(f"{where}: arrays must open and close on one line")
        if buf.strip():
            items.append(_toml_value(buf, where))
        return items
    v = v.split("#", 1)[0].strip()
    if v in ("true", "false"):
        return v == "true"
    if re.fullmatch(r"[+-]?\d+", v.replace("_", "")):
        return int(v.replace("_", ""))
    if re.fullmatch(r"[+-]?\d+\.\d+", v):
        return float(v)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return dt.date.fromisoformat(v)
    raise ValueError(f"{where}: cannot read value '{v}' (quote strings)")


def parse_toml_subset(text):
    """Fallback for Python < 3.11 (no tomllib). Supports [table], [a.b], [[array-of-tables]],
    key = value with the values above, and # comments. That is all config.example.toml uses."""
    data = {}
    cur = data
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.fullmatch(r"\[\[\s*([A-Za-z0-9_.\-]+)\s*\]\](\s*#.*)?", s)
        if m:
            *parents, last = m.group(1).split(".")
            node = data
            for p in parents:
                node = node.setdefault(p, {})
            node.setdefault(last, []).append({})
            cur = node[last][-1]
            continue
        m = re.fullmatch(r"\[\s*([A-Za-z0-9_.\-]+)\s*\](\s*#.*)?", s)
        if m:
            node = data
            for p in m.group(1).split("."):
                node = node.setdefault(p, {})
                if isinstance(node, list):
                    node = node[-1]
            cur = node
            continue
        m = re.match(r'^([A-Za-z0-9_\-]+|"[^"]+")\s*=\s*(.+)$', s)
        if not m:
            raise ValueError(f"line {n}: expected key = value, got '{s[:60]}'")
        cur[m.group(1).strip('"')] = _toml_value(m.group(2), f"line {n}")
    return data


def load_toml(path):
    text = open(path, encoding="utf-8").read()
    try:
        import tomllib  # Python 3.11+
        return tomllib.loads(text)
    except ImportError:
        return parse_toml_subset(text)


CONFIG_DEFAULTS = {
    "profile": {"name": "", "first_name": "", "school": "", "school_short": "", "degrees": [],
                "graduation": "", "start_date": "", "home_city": "", "voice_samples": []},
    "paths": {
        "vault": "",
        "fact_sheet": "Career/Resume/Fact Sheet.md",
        "job_search": "Career/Job Search",
        "people": "People",
        "resume_dir": "Career/Resume/Ready to Send",
        "standard_answers": "Career/Job Search/Standard Answers.md",
        "next_session": "Career/Job Search/Next Session.md",
        "protected": [],
    },
    "search": {
        "home_region": "", "home_region_share": 0.25, "home_region_pattern": "",
        "fun_cities": [], "stage_band": "Series A to C", "signal_days": 60,
        "max_years": 2, "families": ["ops", "bd", "fin", "pm", "gtm"],
    },
    "linkedin": {"premium": False, "note_limit": 0},
    "writing": {"burned_phrases": []},
    "warm": {"people_dirs": {}, "org_contact_globs": [], "prenamed_glob": "", "alumni": []},
    "lanes": [],
    "phases": [],
    "proofs": [],
}


def config_path(args=None):
    return os.path.expanduser(getattr(args, "config", None) or os.environ.get("JOB_KIT_CONFIG") or DEFAULT_CONFIG)


def load_config(args=None, required=True):
    """Config dict with defaults filled in. Exits with a fix line when the file is missing or unreadable."""
    path = config_path(args)
    raw = {}
    if os.path.exists(path):
        try:
            raw = load_toml(path)
        except Exception as e:
            die(f"config {path} could not be read: {e}. Fix the line, or compare with config.example.toml.")
    elif required and not (getattr(args, "vault", None) or os.environ.get("CAREER_VAULT")):
        die(f"no config at {path}. Fix: run `cc.py init` and edit it, or set JOB_KIT_CONFIG.")
    cfg = {}
    for k, default in CONFIG_DEFAULTS.items():
        if isinstance(default, dict):
            cfg[k] = dict(default, **(raw.get(k) or {}))
        else:
            cfg[k] = raw.get(k, default)
    cfg["_path"] = path
    cfg["_exists"] = os.path.exists(path)
    return cfg


CFG = None  # set in main(); tests that import cc call configure() themselves


def configure(cfg):
    """Derive every path, pattern and label the commands use from one config dict."""
    global CFG, PATHS, PEOPLE_DIRS, PEOPLE_LABELS, ORG_GLOBS, PRENAMED_GLOB, HOME_RE, HOME_NAME, HOME_SHARE
    CFG = cfg
    p, js = cfg["paths"], cfg["paths"]["job_search"].rstrip("/")
    PATHS = {
        "fact_sheet": p["fact_sheet"],
        "companies": f"{js}/Companies",
        "runs": f"{js}/Runs",
        "data": f"{js}/Data",
        "people": p["people"].rstrip("/"),
        "target_companies": f"{js}/Target Companies.md",
        "connectors": f"{js}/Connectors.md",
        "story_bank": f"{js}/Story Bank.md",
        "tracker": f"{js}/Application Tracker.md",
        "standard_answers": p["standard_answers"],
        "next_session": p["next_session"],
        "resume_dir": p["resume_dir"],
    }
    labels = dict(cfg["warm"].get("people_dirs") or {})
    PATHS["people"] = os.path.normpath(PATHS["people"])
    PEOPLE_LABELS = {os.path.normpath(v): k for k, v in labels.items()}
    PEOPLE_DIRS = [PATHS["people"]] + [d for d in PEOPLE_LABELS if d != PATHS["people"]]
    ORG_GLOBS = list(cfg["warm"].get("org_contact_globs") or [])
    PRENAMED_GLOB = os.path.expanduser(os.environ.get("CAREER_PRENAMED_GLOB") or cfg["warm"].get("prenamed_glob") or "")
    s = cfg["search"]
    HOME_NAME = s.get("home_region") or "home region"
    HOME_SHARE = float(s.get("home_region_share") or 0)
    HOME_RE = s.get("home_region_pattern") or (re.escape(s["home_region"].lower()) if s.get("home_region") else r"(?!x)x")
    return cfg


PATHS, PEOPLE_DIRS, PEOPLE_LABELS, ORG_GLOBS, PRENAMED_GLOB = {}, [], {}, [], ""
HOME_RE, HOME_NAME, HOME_SHARE = r"(?!x)x", "home region", 0.25


def profile(key, fallback=""):
    return (CFG or {}).get("profile", {}).get(key) or fallback

COMPANY_STATUSES = ["research", "reach-out", "contacted", "applied", "talking",
                    "interviewing", "offer", "closed", "parked"]
OUTREACH_STATUSES = ["not-contacted", "drafted", "sent", "replied", "meeting", "dormant", "closed"]
HUMAN_COMPANY_KEYS = ["status", "next_action", "next_date", "priority"]
HUMAN_PERSON_KEYS = ["outreach", "last_contact", "next_touch"]

# One follow-up cadence (references/rules.md, section 2), read by mark, applied, loop, due, brief and stale.
# event: (days after the event, what to do then). BUSINESS_DAYS events count weekdays only.
CADENCE = {
    "applied-no-human": (3, "applied with no named human: find and stage one person"),
    "note-sent": (3, "no accept or reply: send the pair's email (a sourced address only); no address: an InMail or "
                     "Open Profile message"),
    "note-accepted": (1, "accepted: send the LinkedIn message (the take and the proof); the email waits a week"),
    "message-sent": (7, "no reply to the message: send the pair's email"),
    "accepted-emailed": (7, "send the LinkedIn message if there is still no reply"),
    "application": (10, "no response: follow up with the contact, naming the req"),
    "interview": (0, "send the thank-you note"),
    "applied-email": (3, "applied and LinkedIn touch sent, no reply: send the follow-up email naming the role"),
    "email-sent": (14, "no reply to the email: one follow-up in the same thread, with one new thing"),
    "email-followup": (7, "no reply after the follow-up: a second person at the company if a good one is found, "
                          "or let it go"),
    "replied": (7, "they replied: answer right away; if no call is booked by this date, nudge once in the thread"),
    "nudged": (14, "no answer to your one nudge: set a date or close the thread"),
}
BUSINESS_DAYS = {"note-sent", "applied-email"}  # the pair's email: 3 business days after the note
EVENTS = ["interview"]  # `mark --event`: only the call. Any other reminder is a date the user sets (--next-touch)
HOLD_QUIET_DAYS = 21  # a colleague's thread with no touch this long no longer holds the others

# The Apply Loop (references/apply-loop.md): optional person fields that make the loop measurable.
CHANNELS = ["note", "inmail", "open-profile", "email", "text", "intro"]
REPLY_VIA = ["linkedin", "email", "text", "phone"]
ROUND_FIELDS = ("sent_on", "accepted_on", "message_on", "email_drafted", "email_on", "email_followup_on", "replied_on",
                "replied_via", "last_reply_on", "met_on", "thanked_on", "dormant_on", "closed_on", "variant")
LOOP_KEYS = ["channel", "sent_on", "accepted_on", "email_drafted", "email_on", "replied_on", "replied_via",
             "proof", "tier", "variant", "earlier_rounds"]


def in_year_end(d):
    return (d.month == 12 and d.day >= 24) or (d.month == 1 and d.day == 1)


def send_day(d):
    """d, moved to the next weekday when it falls on a weekend or from Dec 24 to Jan 1 (people are away, and a
    follow-up that lands then gets lost: rules.md, "Dates")."""
    while True:
        if in_year_end(d):
            d = dt.date(d.year + (1 if d.month == 12 else 0), 1, 2)
        elif d.weekday() >= 5:
            d += dt.timedelta(days=1)
        else:
            return d


def add_business_days(d, n):
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def cadence_date(event, day):
    """ISO date when the next step after `event` on `day` (date or YYYY-MM-DD) is due: calendar days (business
    days for the pair's email), moved off weekends and Dec 24 to Jan 1. The same-day thank-you never moves."""
    d = day if isinstance(day, dt.date) else dt.date.fromisoformat(str(day))
    n = CADENCE[event][0]
    if event == "interview":
        return (d + dt.timedelta(days=n)).isoformat()
    out = add_business_days(d, n) if event in BUSINESS_DAYS else d + dt.timedelta(days=n)
    return send_day(out).isoformat()


def due_after(day, event):
    """cadence_date as a date: the one rule `mark` and `loop` both use, so they never disagree."""
    return dt.date.fromisoformat(cadence_date(event, day))

EM_DASH_RE = re.compile("[\u2014\u2015]|\\s\u2013\\s")


def die(msg, code=2):
    print(f"[career-coach] {msg}", file=sys.stderr)
    sys.exit(code)


def vault_root(args, create=False):
    root = getattr(args, "vault", None) or os.environ.get("CAREER_VAULT") or (CFG or {}).get("paths", {}).get("vault")
    if not root:
        die("no vault set. Fix: set [paths] vault in the config (an Obsidian vault or any plain folder), "
            "or pass --vault.")
    root = os.path.expanduser(root)
    if create and not os.path.exists(root):
        os.makedirs(root)
        print(f"created the vault folder {root}")
    if not os.path.isdir(root):
        die(f"vault not found at {root}. Fix: run `cc.py setup` to create it, or correct [paths] vault in "
            f"{config_path()}.")
    global VAULT_REAL, PROTECTED_REAL
    VAULT_REAL = os.path.realpath(root)
    PROTECTED_REAL = [os.path.realpath(os.path.join(root, os.path.expanduser(str(d))))
                      for d in (CFG or {}).get("paths", {}).get("protected") or [] if str(d).strip()]
    return root


VAULT_REAL, PROTECTED_REAL = "", []


def vp(root, key):
    return os.path.join(root, PATHS[key])


DEFAULT_PHASE_ADVICE = {
    "relationship": "Build relationships. Ask for 10 minutes about their work, a call they made or their path; "
                    "learn on the call when reqs for your start date open. A role you applied to gets the "
                    "application ask instead.",
    "application": "The application window. For a role you applied to, name the req, ask for a referral or a "
                   "conversation with the hiring manager, and say when you can start.",
    "close": "Closing offers. Outreach is follow-up, thank-yous and negotiation, not new prospecting.",
}


def search_phase(day=None):
    """(name, advice) from the config's [[phases]] list: the first phase whose `until` date is on or after
    `day`; a phase with no `until` is the last one. With no phases configured, every day is 'application'."""
    day = day or TODAY
    phases = (CFG or {}).get("phases") or []
    for ph in phases:
        until = ph.get("until")
        if isinstance(until, str) and until:
            until = dt.date.fromisoformat(until)
        if not until or day <= until:
            name = ph.get("name", "application")
            return name, ph.get("advice") or DEFAULT_PHASE_ADVICE.get(name, "")
    if phases:
        name = phases[-1].get("name", "close")
        return name, phases[-1].get("advice") or DEFAULT_PHASE_ADVICE.get(name, "")
    return "application", DEFAULT_PHASE_ADVICE["application"]


# ---------------------------------------------------------------- frontmatter

def split_frontmatter(text):
    """(frontmatter text, body). Accepts LF or CRLF line ends and a UTF-8 byte order mark."""
    t = text[1:] if text.startswith("\ufeff") else text
    m = re.match(r"---[ \t]*\r?\n", t)
    if m:
        close = re.search(r"^---[ \t]*\r?$", t[m.end():], re.M)
        if close:
            fm = t[m.end():m.end() + close.start()]
            body = t[m.end() + close.end():]
            body = body[2:] if body.startswith("\r\n") else body[1:] if body.startswith("\n") else body
            return fm, body
    return None, text


def read_raw(path):
    """A note's exact text, or None when it is not valid UTF-8. Writers use this: a note is never written back
    from a guessed decoding."""
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8")
    except UnicodeDecodeError:
        return None


class NoteRefused(Exception):
    """A note the script must not write: read-only, or inside a [paths] protected folder."""

    def __init__(self, path, reason):
        super().__init__(reason)
        self.path, self.reason = path, reason


def eol_style(text):
    """The note's line ending, from its first line: CRLF or LF."""
    i = text.find("\n")
    return "\r\n" if i > 0 and text[i - 1] == "\r" else "\n"


def to_lf(text):
    return text.replace("\r\n", "\n")


def protected_reason(path):
    real = os.path.realpath(path)
    for d in PROTECTED_REAL:
        if real == d or real.startswith(d + os.sep):
            shown = os.path.relpath(d, VAULT_REAL) if VAULT_REAL else d
            return f"it is in a protected folder ({shown}, [paths] protected)"
    return None


def write_text_atomic(path, text, match_eol=False):
    """Write through a temp file next to the real file (a symlinked note stays a symlink), fsync it, then
    os.replace, so a crash never leaves half a note. Keeps the file's permissions. Refuses a read-only note and
    anything in a [paths] protected folder (NoteRefused). match_eol=True: the text is LF and is written back
    with the file's own line ending."""
    real = os.path.realpath(path)
    why = protected_reason(real)
    if why:
        raise NoteRefused(path, why)
    exists = os.path.exists(real)
    if exists and not os.access(real, os.W_OK):
        raise NoteRefused(path, "it is read-only")
    if match_eol and exists and eol_style(read_raw(real) or "") == "\r\n":
        text = to_lf(text).replace("\n", "\r\n")
    if exists:
        mode = stat.S_IMODE(os.stat(real).st_mode)
    else:
        mask = os.umask(0)
        os.umask(mask)
        mode = 0o666 & ~mask
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(real), prefix=".cc-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, real)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


UNSAFE_FM = "its frontmatter cannot be edited line by line (a repeated key, or a list or block where one value goes)"


def edit_frontmatter(text, updates=None, remove=(), create=False):
    """Set or remove top-level keys by editing only their own lines in the raw frontmatter. Every other byte
    (odd keys, comments, block values, nested maps, line ends, the body) stays as it was. Returns the new text,
    or None when that cannot be done safely: no closing ---, a target key that appears twice, or a target whose
    value is a list, a map or a block. With create=True a note without frontmatter gets a new block on top."""
    updates = dict(updates or {})
    if any(isinstance(v, (list, dict)) for v in updates.values()):
        return None  # only one-line values are written this way
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    text = text[len(bom):]
    lines = text.splitlines(keepends=True)
    nl = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"

    def fmt(key, value):
        val = yaml_value(value)
        return (f"{key}: {val}" if val != "" else f"{key}:") + nl

    if not lines or lines[0].rstrip("\r\n").rstrip() != "---":
        if not create:
            return None
        return bom + "---" + nl + "".join(fmt(k, v) for k, v in updates.items()) + "---" + nl + text
    close = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r\n").rstrip() == "---"), None)
    if close is None:
        return None
    fm = lines[1:close]

    def where(key):
        return [i for i, line in enumerate(fm) if re.match(re.escape(key) + r":(?:[ \t]|\r?$)", line)]

    for key in list(updates) + list(remove):
        idx = where(key)
        if len(idx) > 1:
            return None
        if idx:
            value = fm[idx[0]].split(":", 1)[1].strip()
            j = idx[0] + 1
            while j < len(fm) and (not fm[j].strip() or fm[j].lstrip().startswith("#")):
                j += 1  # a comment or a blank line can sit between a key and its list items
            nxt = fm[j] if j < len(fm) else ""
            if value[:1] in ("|", ">", "[", "{") or nxt[:1] in (" ", "\t", "-"):
                return None
    for key in remove:
        idx = where(key)
        if idx:
            del fm[idx[0]]
    for key, value in updates.items():
        idx = where(key)
        if idx:
            fm[idx[0]] = fmt(key, value)
        else:
            fm.append(fmt(key, value))
    return bom + "".join([lines[0]] + fm + lines[close:])


def frontmatter_problem(text):
    t = text.lstrip("\ufeff")
    if not re.match(r"---[ \t]*\r?\n", t):
        return "it has no frontmatter (no --- block at the top). Run mark on it once, or add the block by hand"
    if split_frontmatter(t)[0] is None:
        return "its frontmatter has no closing --- line"
    return UNSAFE_FM


def update_note(path, updates, remove=(), create=False, body_fn=None):
    """Edit only the given frontmatter lines of one note (and its body through body_fn), then write it
    atomically. Returns None when done, else the reason the note was left alone. Other write errors raise."""
    text = read_raw(path)
    if text is None:
        return "it is not valid UTF-8"
    new = edit_frontmatter(text, updates, remove, create)
    if new is None:
        return frontmatter_problem(text)
    if body_fn:
        fm, body = split_frontmatter(new)
        head = new[:len(new) - len(body)] if fm is not None else ""
        edited = body_fn(to_lf(body))  # managed blocks are matched on LF; the file keeps its own line ending
        new = head + (edited.replace("\n", "\r\n") if eol_style(text) == "\r\n" else edited)
    if new != text:
        try:
            write_text_atomic(path, new)
        except NoteRefused as e:
            return e.reason
    return None


def parse_scalar(v):
    v = v.strip()
    if v == "" or v == "null" or v == "~":
        return ""
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        inner = v[1:-1]
        if v[0] == "'":
            return inner.replace("''", "'")
        return re.sub(r'\\(["\\])', r"\1", inner)  # undo exactly what yaml_value escapes: \" and \\
    if v in ("true", "false"):
        return v == "true"
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v):
        return float(v)
    if v.startswith("[") and v.endswith("]"):
        return [parse_scalar(x) for x in v[1:-1].split(",") if x.strip()]
    return v


def parse_frontmatter(fm):
    """Small YAML subset: key: scalar, key: [a, b], and key:\\n  - item lists."""
    data, key = {}, None
    for line in (fm or "").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^\s+-\s*(.*)$", line)
        if m and key is not None:
            if not isinstance(data.get(key), list):
                data[key] = []
            item = parse_scalar(m.group(1))
            if item != "":
                data[key].append(item)
            continue
        m = re.match(r"^([A-Za-z0-9_\-]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            data[key] = parse_scalar(m.group(2)) if m.group(2).strip() else []
    for k, v in list(data.items()):
        if v == []:
            data[k] = ""
    return data


def yaml_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if s == "":
        return ""
    if re.search(r"[:#\[\]{},&*!|>'\"%@`]|^[-?\s]|\s$", s) or s.lower() in ("true", "false", "null", "yes", "no") \
            or re.fullmatch(r"-?\d+(\.\d+)?", s):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return s


def dump_frontmatter(data, order):
    lines = ["---"]
    keys = [k for k in order if k in data] + [k for k in data if k not in order]
    for k in keys:
        v = data[k]
        if isinstance(v, list):
            if not v:
                lines.append(f"{k}: []")
                continue
            lines.append(f"{k}:")
            for item in v:
                lines.append(f"  - {yaml_value(item)}")
        else:
            val = yaml_value(v)
            lines.append(f"{k}: {val}" if val != "" else f"{k}:")
    lines.append("---")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- managed blocks

def block(name, content):
    return f"<!-- cc:{name} -->\n{content.rstrip()}\n<!-- /cc:{name} -->"


def get_block(body, name):
    m = re.search(rf"<!-- cc:{re.escape(name)} -->\n(.*?)\n?<!-- /cc:{re.escape(name)} -->", body, re.S)
    return m.group(1) if m else None


def set_block(body, name, content):
    pat = re.compile(rf"<!-- cc:{re.escape(name)} -->\n.*?<!-- /cc:{re.escape(name)} -->", re.S)
    new = block(name, content)
    if pat.search(body):
        return pat.sub(lambda _: new, body, count=1)
    return None


# ---------------------------------------------------------------- names

SUFFIXES = {"inc", "llc", "ltd", "corp", "corporation", "co", "company", "the", "technologies",
            "technology", "industries", "labs", "systems", "group", "holdings", "hq"}


def company_name(value):
    """'[[Companies/Acme Inc|Acme]]' or '"[[Acme]]"' -> the company's own name."""
    s = str(value or "").strip().strip('"').strip("'").strip()
    m = re.fullmatch(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]", s)
    return m.group(1).rsplit("/", 1)[-1].strip() if m else s


def fold_accents(text):
    """Casefolded, with accents removed (NFKD, combining marks dropped): 'Jos\u00e9' and 'Jose' compare equal.
    Letters in other scripts stay; if dropping marks would empty a word, the marks stay."""
    s = unicodedata.normalize("NFKD", str(text or "")).casefold()
    bare = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return unicodedata.normalize("NFKC", bare if re.search(r"[^\W_]", bare) or not re.search(r"[^\W_]", s) else s)


def norm_company(name):
    s = fold_accents(company_name(name)).replace("&", " and ")
    s = re.sub(r"[^\w ]+|_", " ", s)
    toks = [t for t in s.split() if t not in SUFFIXES]
    return " ".join(toks)


DESCRIPTORS = {"technologies", "technology", "industries", "labs", "systems", "group", "holdings"}


def descriptors_clash(a, b):
    """True when both names carry a descriptive suffix and they differ: 'Nova Labs' and 'Nova Systems' are two
    companies, while 'Acme' and 'Acme Labs', or 'Acme Inc' and 'Acme', are one."""
    da, db = ({t for t in re.sub(r"[^\w ]+|_", " ", fold_accents(company_name(x))).split() if t in DESCRIPTORS}
              for x in (a, b))
    return bool(da and db and da != db)


def company_matches(target, candidate):
    a, b = norm_company(target), norm_company(candidate)
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 4 and re.search(rf"(^| ){re.escape(short)}( |$)", long_) is not None


def text_mentions(text, company):
    core = norm_company(company)
    if not core:
        return False
    variants = {company.strip()}
    if core:
        variants.add(core)
    for v in variants:
        if len(v) <= 5:
            # short names like "Acme" or "Zeta": case sensitive, capitalized, whole word
            cap = v[:1].upper() + v[1:]
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(cap)}(?![A-Za-z0-9])", text):
                return True
        elif re.search(rf"(?<![a-z0-9]){re.escape(v.lower())}(?![a-z0-9])", text.lower()):
            return True
    return False


def safe_filename(name):
    s = re.sub(r'[\\/:*?"<>|#^\[\]]', " ", name).strip()
    return re.sub(r"\s+", " ", s)


# ---------------------------------------------------------------- facts

def read_fact_sheet(root):
    path = os.environ.get("CAREER_FACT_SHEET") or vp(root, "fact_sheet")
    if not os.path.exists(path):
        die(f"Fact Sheet not found at {path}.")
    rows, section, header = [], "", None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("## "):
            section, header = line[3:].strip(), None
            continue
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        if header is None:
            header = [c.lower() for c in cells]
            continue
        rec = dict(zip(header, cells))
        status_raw = rec.get("status", "")
        status = re.sub(r"\*", "", status_raw).strip()
        sl = status.lower()
        usable = (sl.startswith("verified") or sl == "decided") and "unconfirmed" not in sl and "conflict" not in sl
        kind = "usable" if usable else ("conflict" if "conflict" in sl else
                                        "estimate" if "estimate" in sl else
                                        "blocked" if re.search(r"blocked|retired|do not print", sl) else "unconfirmed")
        rows.append({
            "section": section,
            "fact": rec.get("fact", ""),
            "value": rec.get("value to use", rec.get("value", "")),
            "status": status,
            "note": rec.get("source / note", rec.get("source", "")),
            "kind": kind,
        })
    return rows


NUM_RE = re.compile(r"(€|\$)?(?<![A-Za-z0-9.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(k|K|m|M|B|%|x|st|nd|rd|th|\+)?(?![A-Za-z0-9])")


def date_at(full, m):
    """True when the number m in outreach is part of a date: a day after a month word that is not followed by a
    count noun ("Nov 18th", not "March 25 people"), or either half of a month/day with a date word before it or a
    time after it ("on 12/8", "Tue 12/8", "12/8 at 11", "the 12/8 demo"; never "9/10 sponsors" or "the 9/10
    sponsors"), or a time ("at 11", "11:30 am";
    never "at 11 schools")."""
    disp = m.group(0).strip()
    day_like = re.fullmatch(r"\d{1,2}(?:st|nd|rd|th)?", disp) and int(re.match(r"\d+", disp).group(0)) <= 31
    if day_like and MONTH_BEFORE_RE.search(full[max(0, m.start() - 12):m.start()]) and \
            not COUNT_NOUN_RE.match(full, m.end()):
        return True
    after_month = day_like and MONTH_AFTER_RE.match(full, m.end())
    if after_month and not re.fullmatch(r"(?:st|nd|rd|th)?[ \t]+may", after_month.group(0)):
        return True  # day first: "the 3 Dec launch", "18 November"; never "our 12 may look small"
    if any(d.start() <= m.start() and m.end() <= d.end() for d in SLASH_FULL_DATE_RE.finditer(full)):
        return True  # "12/3/2026", "12/3/26"
    before, after = full[max(0, m.start() - 12):m.start()], full[m.end():]
    if re.fullmatch(r"\d{1,2}", disp) and int(disp) <= 12 and not COUNT_NOUN_RE.match(full, m.end()) and (
            (re.search(r"\b(?:at|around)\s*$|@\s*$", before) and not NOT_TIME_TAIL_RE.match(after))
            or re.match(r"(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)(?!\w)", after, re.I)):
        return True  # a time: "at 11", "at 11:30", "at 11 MT", "11:30 am"; never "at 12 million" or "at 3 of"
    if re.fullmatch(r"\d{2}", disp) and re.search(r"(?<!\d)\d{1,2}:$", before):
        return True  # the minutes of "11:30"
    for d in SLASH_DATE_RE.finditer(full[max(0, m.start() - 3):m.end() + 3]):
        a, b = d.start() + max(0, m.start() - 3), d.end() + max(0, m.start() - 3)
        if a <= m.start() and m.end() <= b:
            lead = full[max(0, a - 12):a]
            if DATE_LEAD_RE.search(lead) or DATE_TAIL_RE.match(full, b):
                return True
            # "the 12/8 demo" is a date; "the 9/10 sponsors" and "the 4/5 of us" are counts
            return bool(DATE_DET_RE.search(lead) and re.match(r"\s+[a-z]", full[b:], re.I)
                        and not COUNT_NOUN_RE.match(full, b) and not re.match(r"\s+of\b", full[b:], re.I))
    return False


def exact_date(text):
    """The first exact date in outreach ("Nov 18", "nov 18th", "18 Nov", "on 12/8", "the 12/8 demo"), or None.
    A count is not a date ("March 25 people", "9/10 sponsors")."""
    for m in EXACT_DATE_RE.finditer(text):
        if not COUNT_NOUN_RE.match(text, m.end()):
            return m.group(0)
    full = SLASH_FULL_DATE_RE.search(text)
    if full:
        return full.group(0)
    for m in SLASH_DATE_RE.finditer(text):
        n = NUM_RE.match(text, m.start())
        if n and date_at(text, n):
            return m.group(0)
    return None


def number_keys(text):
    """Return (display, key) for each number. key normalizes $180K -> 180000, 4th -> 4, 4x -> 4x, 20% -> 20%."""
    out = []
    for m in NUM_RE.finditer(text or ""):
        cur, num, suf = m.group(1), m.group(2), m.group(3) or ""
        try:
            val = float(num.replace(",", ""))
        except ValueError:
            continue
        mult = {"k": 1e3, "K": 1e3, "m": 1e6, "M": 1e6, "B": 1e9}.get(suf, 1)
        val *= mult
        if val != val or val in (float("inf"), float("-inf")):
            key = num.replace(",", "")  # too big for a float: compare the digits as written
        else:
            key = str(int(val)) if val == int(val) else str(val)
        if suf in ("%", "x"):
            key += suf
        out.append((m.group(0).strip(), key))
    return out


STOP = {"the", "and", "for", "with", "before", "after", "took", "value", "total", "dates", "title", "titles",
        "count", "result", "share", "used", "note", "from", "that", "this", "your", "their"}
# When a blocked row's fact names one of these words, a draft that uses any of the listed words near the
# same number is treated as talking about that row. Extend it for your own Fact Sheet if a blocked number
# slips through.
SYNONYMS = {"size": ["person", "people", "members", "engineers", "students", "team"],
            "raised": ["raise", "raised", "funding", "brought in"],
            "budget": ["budget", "grew", "growth"],
            "revenue": ["revenue", "sales", "arr", "bookings"],
            "events": ["events", "shows", "attendees"],
            "tests": ["tests", "trials", "experiments"],
            "users": ["users", "customers", "people"],
            "clients": ["clients", "customers", "accounts"]}


def row_keywords(r):
    words = [w for w in re.findall(r"[a-z][a-z\-]{3,}", r["fact"].lower()) if w not in STOP]
    extra = []
    for w in words + re.findall(r"[a-z]+", r["fact"].lower()):
        extra += SYNONYMS.get(w, [])
    return set(words + extra)


def fact_number_sets(rows):
    """usable: number keys found in verified values. blocked: per non-usable row, its number keys
    (value and note columns) with the words that signal a draft is talking about that fact."""
    usable, blocked = set(), []
    for r in rows:
        keys = {k for _, k in number_keys(r["value"])}
        if r["kind"] == "usable":
            usable |= keys
        else:
            keys |= {k for _, k in number_keys(r["note"])}
            keys = {k for k in keys if not (k.isdigit() and 1990 <= int(k) <= 2035)}
            blocked.append((keys, row_keywords(r), f"{r['kind']}: {r['section']} / {r['fact']}"))
    return usable, blocked


def cmd_facts(args):
    rows = read_fact_sheet(vault_root(args))
    show = rows if args.all else [r for r in rows if r["kind"] == "usable"]
    if args.json:
        print(json.dumps(show, indent=2))
        return
    section = None
    for r in show:
        if r["section"] != section:
            section = r["section"]
            print(f"\n## {section}")
        flag = "" if r["kind"] == "usable" else f"  [BLOCKED: {r['kind']}]"
        print(f"- {r['fact']}: {r['value']}{flag}")
    usable = sum(1 for r in rows if r["kind"] == "usable")
    print(f"\n{usable} usable facts, {len(rows) - usable} blocked (conflict, estimate, unconfirmed or blocked).")


# ---------------------------------------------------------------- check

# Stock phrases: (what the warning shows, the pattern). Patterns match word forms too ("synergies").
SLOP = [("hope this finds you well", r"hope this (?:message |email |note )?finds you"),
        ("passionate", r"passionate\w*"), ("delve", r"delv(?:e|es|ed|ing)"), ("game-changer", r"game[- ]chang\w*"),
        ("synergy", r"synerg\w*"), ("pick your brain", r"pick your brain"), ("came across", r"came across"),
        ("thrilled", r"thrilled"), ("leverage my", r"leverag\w* my"), ("esteemed", r"esteemed"),
        ("touch base", r"touch(?:ing)? base"),
        ("circle back", r"circl\w* back"), ("fast-paced environment", r"fast[- ]paced environment"),
        ("rockstar", r"rock ?stars?"), ("ninja", r"ninjas?"), ("excited to connect", r"excited to connect"),
        ("just following up", r"just following up"), ("just checking in", r"just checking in"),
        ("bumping this", r"bumping this"), ("my name is", r"my name is"), ("spearheaded", r"spearhead\w*"),
        ("I am confident", r"i(?: am|'m) confident"), ("valuable addition", r"valuable addition"),
        ("business acumen", r"business acumen"), ("caught my eye", r"caught my eye"),
        ("resonated with", r"resonat(?:e|ed|es|ing) with"),
        ("I'd love to learn more", r"i(?:'d| would) love to learn more"),
        ("great news on", r"great news on"), ("love the momentum", r"love the momentum")]
HEDGES = ["i'd guess", "i would guess", "seems like", "looks like", "reads like", "i'm not sure but", "i think",
          "must be", "i was wondering if", "just wanted to", "sorry to bother"]
# Template frames that recipients called out as AI-written in Dec 2026 (writing-rules.md, "What changed
# in December 2026").
# Add your own burned lines in the config: [writing] burned_phrases.
OLD_FRAMES = ["what i find interesting about", "what i find interesting is", "to me the", "to me, the", "gets real",
              "is the kind of", "is exactly the kind", "is the seat i want", "is the work i want", "the stretch of",
              "sits between", "is the move i want to understand", "what i can't figure out from the outside"]
# Verdicts on the recipient's own company. The user's take, if any, comes from the user (writing-rules.md).
VERDICTS = ["bold call", "bold move", "my bet is", "the right call", "the right move", "smart move", "smart bet"]
# Asks that read as filler. The ask is one sentence: "Would you have 10 min to <tell me X>?", or on a cold email
# or note, one question about their thing that can be answered in a sentence.
OLD_ASKS = ["open to a call", "open to a quick call", "open to a quick chat", "open to chatting", "open to connecting",
            "10 min sometime", "10 minutes sometime", "got 10 min", "happy to hop on", "hop on a call",
            "hop on a quick call", "works for me", "would love to connect", "love to connect",
            "let me know if you'd like to chat", "let me know if you're open", "happy to meet", "grab coffee",
            "grab a coffee", "for a call on", "for a quick call on", "any advice", "could we chat",
            "would i be a fit", "would i be a good fit", "am i a fit", "am i a good fit"]
ASK_HINT = "'Would you have 10 min to <tell me X>?', or on a cold email or note, one question about their thing"
TIME_WORD = r"\b(?:\d+|a few|five|ten|fifteen|twenty|thirty)[ -]?(?:min|mins|minute|minutes)\b"
# "Would you have 10 min?" with no X, and "10 min to chat" (a meeting request, not a question about their thing)
TIME_ONLY_RE = re.compile(TIME_WORD + r"(?:\s+(?:this|next)\s+week|\s+sometime|\s+today|\s+tomorrow|\s+soon)?\s*\?\s*$")
TIME_TO_MEET_RE = re.compile(TIME_WORD + r"[^.?!\n]{0,20}?\bto (chat|talk(?! (?:me )?through)|connect|meet|catch up)\b")
DO_YOU_HAVE_TIME_RE = re.compile(r"^do you have time\b|\bdo you have time to (?:chat|talk|meet|connect)\b")
JOB_ASKS = ["are you hiring"]
# An ask about hiring or staffing ("how your team hires", "how you plan to staff it") is dull to answer and reads as a
# job ask in disguise. STYLE: fine for a recruiter, otherwise ask about their work, a call they made or their path.
MONTHS = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
          r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")  # whole month words: never "decreased" or "marketing"
MONTH_BEFORE_RE = re.compile(r"\b" + MONTHS + r"\s*$", re.I)
EXACT_DATE_RE = re.compile(r"\b" + MONTHS + r" \d{1,2}(?:st|nd|rd|th)?\b|\b\d{1,2}(?:st|nd|rd|th)? " + MONTHS + r"(?![a-z])",
                           re.I)  # "Nov 18", "nov 18th", "18 Nov": reads scraped in outreach
AVAILABILITY_RE = re.compile(r"\s*(?:-|\s)?(?:days?|hours?)\s+(?:a|per|each)\s+week\b|\s*(?:-|\s)?weeks?['\u2019]?\s+notice\b|"
                             r"-day (?:work)?week\b", re.I)
# A number counts as a date in outreach only when it reads as one: "Nov 18", "Tue 12/8", "on 12/8", "12/8 at 11".
# "9/10 sponsors renewed" and "since March 25 people joined" are counts, and get checked like any number.
SLASH_DATE_RE = re.compile(r"(?<![\d/.])(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])(?![\d/])")
SLASH_FULL_DATE_RE = re.compile(r"(?<![\d/.])(?:0?[1-9]|1[0-2])/(?:0?[1-9]|[12]\d|3[01])/(?:\d{4}|\d{2})(?![\d/])")
MONTH_AFTER_RE = re.compile(r"(?:st|nd|rd|th)?[ \t]+" + MONTHS + r"(?![a-z])", re.I)  # "3 Dec", "18th November"
# what follows "at N" when N is a time: "at 11", "at 11.", "at 11:30", "at 11 MT", "at 2 or 3", "at 11 tomorrow";
# never "at 12 million", "at 2 national events" or "at 3 of your competitors"
NOT_TIME_TAIL_RE = re.compile(r"\s*(?:%|percent\b|(?:million|billion|thousand|hundred|[kmbx])\b|of\b|"
                              r"[a-z]+\s+(?!(?:works|sounds|suits|fits|is|was|has|does|makes|gives)\b)"
                              r"(?:people|folks|staff|[a-z]{3,}s)\b)", re.I)
DATE_LEAD_RE = re.compile(r"\b(?:on|by|before|after|until|till|from|through|thru|to|or|between|due|free|see you|"
                          r"mon|tues?|wed|thu(?:rs?)?|fri|sat|sun|(?:mon|tues|wednes|thurs|fri|satur|sun)day)"
                          r"\.?,?\s*$", re.I)
DATE_TAIL_RE = re.compile(r"\s*(?:at\b|@|or\b|to\b|[-\u2013]\s*\d|\d{1,2}(?::\d{2})?\s*(?:am|pm)\b)", re.I)
DATE_DET_RE = re.compile(r"\b(?:the|your|our|their|this|that|next|last)\s*$", re.I)  # "the 12/8 demo"
COUNT_NOUN_RE = re.compile(r"\s+(?!(?:works|sounds|suits|fits|is|was|has|does|makes|gives)\b)"
                           r"(?:people|folks|staff|[a-z]{3,}s)\b", re.I)
HIRING_ASK_RE = re.compile(r"\b(?:hire|hires|hired|hiring|staff|staffs|staffed|staffing|recruit\w*)\b")
SUBJECT_ABOUT_ME = ["seeking", "opportunit", "introduction", "inquiry", "resume", "from a "]
LIMITS = {"note": ("chars", 200), "message": ("words", 120), "email": ("words", 160), "answer": ("words", 300)}
SOFT_WORDS = {"message": (100, "60 to 100 words"), "email": (120, "50 to 120 words, 2 to 4 short lines")}
OUTREACH_KINDS = ("note", "message", "email")
# Human touches (writing-rules.md, "Human touches"): outreach reads as AI when every line is perfect, so compounds
# go without hyphens (the second use of the same compound may keep it), month names are lowercase, and exactly one
# unimportant sentence starts lowercase. All STYLE: a thank-you or a scheduling reply keeps its capitals.
HYPHEN_WORD_RE = re.compile(r"(?<![\w@/.-])([A-Za-z]{2,})((?:-[A-Za-z]{2,})+)(?![\w@/-])")
URL_OR_EMAIL_RE = re.compile(r"https?://\S+|\bwww\.\S+|\S+@\S+|\b[\w-]+\.(?:com|io|ai|co|org|net|dev|app|us|edu)\b")
CLOSE_UP_PREFIXES = {"co", "re", "pre", "non", "ex", "anti", "multi", "semi", "sub", "un", "mid", "self"}
CAP_MONTH_RE = re.compile(r"\b(January|February|March|April|June|July|August|September|October|November|December|"
                          r"Jan|Feb|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\b\.?")
CAP_MAY_RE = re.compile(r"(?:\b(?:in|since|by|until|till|this|last|next|early|mid|late|of|from|through)\s+)May\b|"
                        r"\bMay\b(?=\s+(?:\d|19\d\d|20\d\d))")
FUNDING_RE = re.compile(r"\bseries [a-f]\b|\bseed round\b|\bpre-?seed\b|\bfunding round\b|\braised \$|"
                        r"\$\d[\d.,]*\s*(?:[kmb]|million|billion)\b[^.?!\n]{0,15}\b(?:round|raise|funding)\b|"
                        r"\b(?:the|your|their|its|new) (?:new )?(?:round|raise|funding)\b|"
                        r"\braised (?:a |an |its |their )?(?:new |fresh )?(?:\$|\d|series|seed|round)|"
                        r"\b(?:closed|announced|secured|landed) (?:a|an|its|their) "
                        r"(?:\$|series|seed|round|raise)", re.I)
MAX_COMMAS = 2           # a sentence with more commas than this reads as written, not typed
MAX_SENTENCE_WORDS = 27  # and so does a sentence longer than this
# Two tiers (SKILL.md, "Review before handing over"). A STYLE line is Claude's call: fix it, or keep it and say why
# in one line of the handoff. Every other warning prints as WARN and is a must-fix rewrite. "ok" means no ERROR
# and no WARN; STYLE lines may sit above it.
class Style(str):
    """A STYLE warning: the tier is set where the warning is made, never read back from its wording."""


def is_style(msg):
    return isinstance(msg, Style)


def must_fix(warns):
    return [w for w in warns if not is_style(w)]


def print_findings(errors, warns, ok_line="ok"):
    """ERROR lines, then WARN (must fix) and STYLE (Claude's call) lines, then ok_line when nothing must be fixed."""
    for e in errors:
        print(f"ERROR {e}")
    for w in warns:
        print(f"{'STYLE' if is_style(w) else 'WARN '} {w}")
    if not errors and not must_fix(warns) and ok_line:
        print(ok_line)
SENT_SPLIT_RE = re.compile(r"(?<=[.?!])\s+|\n+")
WORD_RE = re.compile(r"\b\w[\w'’-]*\b")
GREETING_RE = re.compile(r"^\s*(?:hi|hey|hello|dear|good (?:morning|afternoon|evening))\b"
                         r"[^\n,!.?]{0,40}(?:[,!.]|\n)\s*", re.I)
NO_NAME_RE = re.compile(r"^\s*(?:(?:dear|hi|hello|hey|greetings)[ ,]+(?:hiring (?:team|managers?)|recruit\w*(?: team)?|"
                        r"(?:the )?team|sirs?(?: or madam)?|madam|there|all|everyone|friend)\b|"
                        r"to whom it may concern)", re.I)
LINK_RE = re.compile(r"https?://|\bwww\.|linkedin\.com/", re.I)
ATTACH_RE = re.compile(r"\battach\w*|\benclos(?:ed|ing)\b", re.I)
LINE_BREAK_RE = re.compile("[\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029]")  # what str.splitlines splits on
MIN_RE = re.compile(r"\s*-?\s*(?:min|mins|minute|minutes)\b", re.I)
ASK_SPAN_RE = re.compile(r"\s*-?\s*(?:days?|weeks?|months?)\b", re.I)  # "in its first 90 days?" inside the ask
SPAN_LEAD_RE = re.compile(r"\b(?:first|next|last|past|in|within)\s*$", re.I)
NOT_ASK_TIME_RE = re.compile(r"\b(?:to|from|by|under|over|than)\s*$", re.I)  # "from 45 to 20 minutes" is a claim
ASSIGNMENT_RE = re.compile(r"\b(?:suggested|recommended) (?:that )?i\b|\btold me to (?:reach out|contact|talk|email)|"
                           r"\breferred me to you\b", re.I)


def ask_time(full, m):
    """True when the number m in an ask is the ask's own time ("10 min", "15 minutes") or a span after first, next,
    last or past ("first 90 days"). "From 10 days to 4 days" and "from 45 to 20 minutes" are claims."""
    before, after = full[max(0, m.start() - 20):m.start()], full[m.end():]
    if re.match(r"\s*(?:to|or)\s*\d{1,2}" + MIN_RE.pattern, after, re.I):
        return not NOT_ASK_TIME_RE.search(before)  # the first half of "10 to 15 min"
    if MIN_RE.match(after):
        return not NOT_ASK_TIME_RE.search(before) or bool(re.search(r"\d\s*(?:to|or)\s*$", before)
                                                          and not re.search(r"\bfrom\s+\d+\s*(?:to|or)\s*$", before))
    return bool(ASK_SPAN_RE.match(after) and SPAN_LEAD_RE.search(before))


def note_limit():
    """LinkedIn connection-note limit: 200 characters on a free account, 300 with Premium ([linkedin] in config)."""
    li = (CFG or {}).get("linkedin") or {}
    return int(li.get("note_limit") or (300 if li.get("premium") else 200))


COLD_ASKS = ("call", "question")


def burned_phrases():
    """The user's own retired template lines, from [writing] burned_phrases in the config (a list, or one string)."""
    raw = ((CFG or {}).get("writing") or {}).get("burned_phrases") or []
    if isinstance(raw, str):
        raw = [raw]
    return [str(p).lower().replace("’", "'") for p in raw if str(p).strip()]


def split_subject(text):
    """('subject', body) when the draft starts with a 'Subject:' (or '**Subject:**') line, else ('', text)."""
    m = re.match(r"\s*(?:\*\*)?subject:(?:\*\*)?[ \t]*(.*?)[ \t]*(?:\r?\n|$)", text, re.I)
    return (m.group(1).strip(), text[m.end():].strip()) if m else ("", text.strip())


def sentence_at(text, pos):
    """The sentence (or line) of text that contains position pos."""
    for m in re.finditer(r"[^.?!\n]+[.?!]*", text):
        if m.start() <= pos < m.end():
            return m.group(0)
    return ""


def sentences(body):
    return [s.strip() for s in SENT_SPLIT_RE.split(body) if s.strip()]


def has(low, phrase):
    """Phrase match on word edges, so 'i think' does not fire inside 'hi thinkers'."""
    return re.search(r"(?<![\w'])" + re.escape(phrase) + (r"(?![\w'])" if phrase[-1:].isalnum() else ""), low)


def is_hedge(low, phrase):
    """A hedge phrase used as a hedge: 'it looks like the plant is late' is one, 'what a normal week looks
    like?' is not, nor 'what a normal week on the backend team looks like?' (what or how within 8 words before it,
    in a sentence that ends on a question mark)."""
    for m in re.finditer(r"(?<![\w'])" + re.escape(phrase) + r"(?![\w'])", low):
        if phrase == "looks like" and re.search(r"\b(?:what|how)\b(?:[^\w'.?!\n]+[\w']+){0,8}[^\w'.?!\n]*$",
                                                 low[max(0, m.start() - 200):m.start()]) \
                and re.match(r"[^.?!\n]*\?", low[m.end():m.end() + 400]):
            continue
        return True
    return False


def real_sentences(text):
    """The sentences of a draft body that start a sentence: the text after a same-line greeting ("Hi Mira, saw
    ...") continues the greeting and is left out, and so is a sign-off name on its own line."""
    body = text.strip()
    g = GREETING_RE.match(body)
    rest = body[g.end():] if g else body
    sents = []
    for x in sentences(rest):
        if sents and re.search(r"(?:\b[A-Za-z]|\bvs|\be\.g|\bi\.e|\betc)\.$", sents[-1]):
            sents[-1] += " " + x  # "the first U.S. plant", "vs. last year", "11 a.m. works"
        else:
            sents.append(x)
    if g and sents and "\n" not in body[:g.end()]:
        sents = sents[1:]  # "Hi Mira, saw ..." : the first clause is part of the greeting line (and is the hook)
    for i in range(len(sents) - 1, max(-1, len(sents) - 3), -1):
        if re.fullmatch(r"(?:thanks|thank you|best|cheers|regards|best regards|talk soon|all the best)[,.!]?", sents[i],
                        re.I):
            sents = sents[:i]  # a sign-off ("Thanks,\nKai") is not a sentence
            break
    return [x for x in sents if re.search(r"[A-Za-z]", x)]


def hook_on_greeting_line(text):
    """True when the hook rides on the greeting line ("Hi Mira, saw ..."), so it is not among real_sentences."""
    body = text.strip()
    g = GREETING_RE.match(body)
    return bool(g and "\n" not in body[:g.end()] and sentences(body[g.end():]))


def human_touch_warnings(text, subject=""):
    """STYLE lines for the human touches: hyphenated compounds on first use, capitalized months, and exactly one
    sentence starting lowercase (never the hook or the ask)."""
    warns = []
    full = URL_OR_EMAIL_RE.sub(" ", f"{subject}\n{text}" if subject else text)
    seen = set()
    for m in HYPHEN_WORD_RE.finditer(full):
        parts = [m.group(1)] + m.group(2).split("-")[1:]
        if any(x[:1].isupper() for x in parts[1:]):
            continue  # a name: Mercedes-Benz, Coca-Cola, Wi-Fi
        key = " ".join(x.lower() for x in parts)
        if key in seen:
            continue
        seen.add(key)
        plain = re.compile(r"\b" + r"\s*".join(re.escape(x) for x in parts) + r"\b", re.I)
        if not any(p.start() < m.start() for p in plain.finditer(full)):
            fix = ("".join(parts) if parts[0].lower() in CLOSE_UP_PREFIXES and len(parts) == 2 else " ".join(parts))
            warns.append(Style(f"hyphen in '{m.group(0)}'. Write '{fix}' the first time it shows up (a compound used "
                               "twice keeps the hyphen on its second use only)."))
    g = GREETING_RE.match(text.strip())
    greet_end = (len(subject) + 1 if subject else 0) + (g.end() if g else 0) + (len(text) - len(text.lstrip()))
    months = [m.group(1) for m in CAP_MONTH_RE.finditer(full)
              if m.start() >= greet_end and not re.search(r"(?:^|[.?!\n]\s*|^\s*)$", full[:m.start()])
              and not re.match(r"\.?\s+[A-Z][a-z]", full[m.end():])] + \
             ["May" for m in CAP_MAY_RE.finditer(full) if m.start() >= greet_end]
    if months:
        warns.append(Style(f"capitalized month ('{months[0]}'). Write month names in lowercase ('in "
                           f"{months[0].lower()}'): a small human touch."))
    sents = real_sentences(text)
    if not sents or not re.search(r"[A-Z]", text):
        return warns  # all lowercase has its own line
    lower = [i for i, x in enumerate(sents) if re.match(r"[\"'(\[*_]*[a-z]", x)]
    hook = None if hook_on_greeting_line(text) else 0
    ask = len(sents) - 1
    others = [i for i in range(len(sents)) if i not in (hook, ask)]
    if not lower:
        if others:
            warns.append(Style("no sentence starts lowercase. Start one unimportant sentence (usually the who and "
                               "why line) with a lowercase letter: 'i'm a ...'."))
    elif len(lower) > 1:
        warns.append(Style(f"{len(lower)} sentences start lowercase. Keep it to one, the least important."))
    elif lower[0] in (hook, ask) and others:
        warns.append(Style("the lowercase sentence is the " + ("hook" if lower[0] == hook else "ask") + ". Move "
                           "it to a less important line, usually the who and why."))
    return warns


def voice_warnings(text, subject="", kind="message"):
    """The 'write it like a text' checks for notes, messages and emails (references/writing-rules.md)."""
    warns = []
    low = text.lower().replace("’", "'")
    for p in OLD_FRAMES:
        if has(low, p):
            warns.append(f"old template frame '{p}'. Recipients spot it as AI. Say it plainly, like a text.")
    for p in burned_phrases():
        if has(low, p):
            warns.append(f"burned phrase '{p}' (from [writing] burned_phrases). Write this line fresh.")
    low_subject = subject.lower().replace("’", "'")
    for p in VERDICTS:
        if has(low, p) or has(low_subject, p):
            warns.append(f"verdict on their company '{p}'. Cut it: a take says what their thing means, not whether "
                         "it is good.")
    for p in OLD_ASKS:
        if has(low, p):
            warns.append(f"weak ask '{p}'. Use one clean sentence: {ASK_HINT}.")
    ask_sents = sentences(GREETING_RE.sub("", text, count=1))
    if any(DO_YOU_HAVE_TIME_RE.search(s.lower()) for s in ask_sents):
        warns.append(f"weak ask 'do you have time'. Use one clean sentence: {ASK_HINT}.")
    last = (ask_sents or [""])[-1].lower().replace("’", "'")
    m = TIME_TO_MEET_RE.search(last)
    if m:
        warns.append(f"weak ask '... to {m.group(1)}'. Say what for: {ASK_HINT}.")
    elif TIME_ONLY_RE.search(last):
        warns.append(f"the ask stops at the time. Say what for: {ASK_HINT}.")
    if re.search(r"\bi(?:'m| am) (?:writing (?:because|about|to|with|in|as)|reaching out)\b", low):
        warns.append(Style("form-letter opener 'I'm writing because' or 'I'm reaching out'. Say the reason plainly, or open "
                     "on their thing."))
    date = exact_date(text)
    if date:
        warns.append(Style(f"exact date ('{date}'). Say 'last month' or leave it out: an exact date reads scraped. "
                           "The date stays in the person note."))
    if last.endswith("?") and HIRING_ASK_RE.search(last) and not re.search(r"\brefer", last):
        warns.append(Style("ask about hiring or staffing. Ask about something they would enjoy answering: what they "
                           "are building, a call they made, their path (fine for a recruiter)."))
    for p in JOB_ASKS:
        if has(low, p):
            warns.append(f"job ask '{p}'. " + ("No job ask in a cold note or email: ask about their thing instead."
                                                if kind in ("note", "email") else
                                                "No job ask before the application phase unless there is an open "
                                                "req."))
    sents = sentences(text)
    for s in sents:
        if s.count(",") > MAX_COMMAS:
            warns.append(Style(f"{s.count(',')} commas in one sentence ('{s[:40]}...'). One comma per sentence at most."))
        n = len(WORD_RE.findall(s))
        if n > MAX_SENTENCE_WORDS:
            warns.append(Style(f"a {n}-word sentence ('{s[:40]}...'). Split it: short sentences read as a person."))
    if re.search(r"[A-Za-z]\s?:[ \t]+\S", text):
        warns.append(Style("colon setup ('X: Y'). Say it as two plain sentences."))
    if re.search(r"[a-z]", text) and not re.search(r"[A-Z]", text):
        warns.append(Style("all lowercase. Use normal capitals: casual, not careless."))
    warns += human_touch_warnings(text, subject)
    opening = (sentences(GREETING_RE.sub("", text, count=1)) or [""])[0]
    if FUNDING_RE.search(opening):
        warns.append(Style("opens on their funding round, a fact they already know. The round is the reason to "
                           "write; open on what you noticed or wondered about what it pays for."))
    if ASSIGNMENT_RE.search(opening):
        warns.append("opens with who sent you. Lead with your own reason; credit a referrer briefly, later.")
    if NO_NAME_RE.search(text):
        warns.append("no-name greeting. Use their first name: 'Hi Jordan,'.")
    if kind in ("note", "email"):
        if LINK_RE.search(text):
            warns.append("link in a first email or note. Leave links out until they reply (fine in a reply or a "
                         "thank-you).")
        if ATTACH_RE.search(text):
            warns.append("attachment mention. Leave the resume out of a first email; send it when they reply.")
    if subject:
        if len(WORD_RE.findall(subject)) > 8:
            warns.append(Style(f"subject is {len(WORD_RE.findall(subject))} words. Use a short phrase about their "
                               "thing."))
        hit = next((w for w in SUBJECT_ABOUT_ME if w in subject.lower()), None)
        if hit:
            warns.append(f"subject is about you ('{hit.strip()}'). Make it a short phrase about their thing.")
    return warns


def lint_text(text, kind, rows, allow=(), strict=False):
    """Errors and warnings for one draft. strict=True (resume bullets, form answers, essays) turns every
    number that is not on a usable Fact Sheet row, not --allow'ed and not a year or the ask's own '10 min' into
    an ERROR. A first line 'Subject: ...' is left out of the length but checked like the rest."""
    errors, warns = [], []
    outreach = kind in OUTREACH_KINDS
    subject, body = split_subject(text) if outreach else ("", text)
    full = f"{subject}\n{body}" if subject else body
    if EM_DASH_RE.search(full):
        errors.append("contains an em dash (or a spaced en dash). Rewrite with a comma or a period."
                      if outreach else "contains an em dash (or a spaced en dash). Rewrite with a comma, period "
                                       "or colon.")
    unit, limit = LIMITS.get(kind, ("words", 160))
    if kind == "note":
        limit = note_limit()
    size = len(body) if unit == "chars" else len(WORD_RE.findall(body))
    if size > limit:
        errors.append(f"{kind} is {size} {unit}; limit is {limit}.")
    elif kind in SOFT_WORDS and size > SOFT_WORDS[kind][0]:
        warns.append(Style(f"{kind} is {size} words; aim for {SOFT_WORDS[kind][1]}. Limits are ceilings, not targets."))
    if outreach and not body.rstrip().endswith("?"):
        warns.append(f"does not end on a question. End with one ask: {ASK_HINT}.")
    low = full.lower().replace("’", "'")
    if outreach:
        for h in HEDGES:
            if is_hedge(low, h):
                warns.append(f"hedge '{h}'. State the observation plainly.")
    usable, blocked = fact_number_sets(rows)
    allow_keys = set()
    for a in allow:
        allow_keys |= {k for _, k in number_keys(a)} or {a}
    for m in NUM_RE.finditer(full):
        disp = m.group(0).strip()
        key = number_keys(disp)[0][1] if number_keys(disp) else disp
        bare = key.rstrip("%x")
        if key in allow_keys:
            continue
        if bare.isdigit() and 1990 <= int(bare) <= 2035:
            continue  # years
        if outreach and date_at(full, m):
            continue  # a date in outreach ("Nov 18th", "Tue 12/8"), not a claim; strict answers check every number
        if outreach:
            if sentence_at(full, m.start()).rstrip().endswith("?") and ask_time(full, m):
                continue  # the ask's "10 min" or "first 90 days"; "cut it from 45 to 20 minutes." gets checked
        elif AVAILABILITY_RE.match(full[m.end():]):
            continue  # answers: "3 days a week", "2 weeks' notice", "a 4-day week" are availability, not claims
        ctx = full[max(0, m.start() - 45): m.end() + 45].lower()
        hit = next((label for keys, kws, label in blocked
                    if key in keys and any(re.search(rf"\b{re.escape(w)}", ctx) for w in kws)), None)
        if hit:
            errors.append(f"'{disp}' reads as the {hit} row on the Fact Sheet. Use a verified number or drop it "
                          f"(--allow '{disp}' only if it is about something else).")
            continue
        if key in usable:
            continue
        only_blocked = next((label for keys, _, label in blocked if key in keys), None)
        if only_blocked:
            errors.append(f"'{disp}' only appears in a {only_blocked} row on the Fact Sheet. Drop it.")
            continue
        msg = (f"'{disp}' is not on the Fact Sheet. Fine only if it is a sourced fact about the "
               f"company, or comes from a line the user wrote themselves (pass --allow '{disp}'); otherwise "
               "remove it.")
        (errors if strict else warns).append(msg)
    for label, pat in SLOP:
        if re.search(r"(?<![\w'])" + pat + r"(?![\w'])", low):
            warns.append(f"stock phrase '{label}'. Say it the way you would say it out loud.")
    if outreach:
        warns += voice_warnings(body, subject, kind)
    return errors, warns, size


# ---------------------------------------------------------------- check --batch: no shared skeleton

BATCH_MARK_RE = re.compile(r"^={3,}[ \t]*(.*?)[ \t=]*$")
OPEN_WORDS = 3     # drafts whose first sentence starts with the same 3 words share an opening move
PHRASE_WORDS = 5   # a 5-word run that appears in two drafts is a shared skeleton line
ASK_WORDS = 4      # most asks starting with the same 4 words (after "would you have ... to tell me") is a template
BATCH_MIN = 4      # the "most of the batch" checks (asks or subjects that start alike) need at least this many drafts
SUBJECT_FILLER = {"the", "your", "a", "an", "our", "my"}  # a subject's first real word is compared, not these
# Lines a batch may repeat word for word (writing-rules.md, "Each message has its own angle"): one self-intro, one
# "I applied" line and one first-person proof sentence per draft. Each recipient sees only their own message.
FIRST_PERSON_RE = re.compile(r"(?<![\w'])(?:i|i'm|i've|i'd|we|my|our)(?![\w'])")
APPLIED_RE = re.compile(r"\bapplied\b|\bmy application\b|\b(?:sent|left|wrote|messaged) you\b|\bmy (?:note|message) "
                        r"on linkedin\b")  # the "I applied" or "I sent you a note on LinkedIn" line
CLAIM_VERB_RE = re.compile(r"\b(?:closed|built|ran|led|managed|grew|started|launched|sold|raised|worked|won|cut|"
                           r"shipped|wrote|created|founded|co-founded|taught|moved|brought|tracked|designed|organized|"
                           r"broke|fixed|saved|handled|owned|debugged|migrated|locked|lost)\b")
# The half-line who and why ("I'm a State CS senior graduating in May, looking at ops roles"). It is meant to read
# alike across a batch, so the shared-phrase check leaves out one such sentence per draft, in one of these shapes.
INTRO_MONTH = (r"(?:january|february|march|april|may|june|july|august|september|october|november|december|"
               r"the spring|the fall|spring|fall|summer|winter)")
INTRO_SHAPES = [
    re.compile(r"^i(?:'m| am) an? [^.?!]*?\b(?:senior|junior|sophomore|freshman|student|new grad)\b"),
    re.compile(r"^i(?:'m| am)? (?:majoring|major) in\b"),
    re.compile(r"^i(?:'m| am| will|'ll)? (?:graduat\w*|finish\w*)\b[^.?!]{0,60}?\bin " + INTRO_MONTH + r"\b"),
]
INTRO_YEAR_RE = re.compile(r"\b(?:senior|junior|sophomore|freshman|student|new grad|class of|graduat\w*|majoring|"
                           r"major in|20\d\d)\b")
PROOF_VERB_RE = re.compile(r"\b(?:closed|built|ran|led|managed|grew|started|launched|sold|raised|worked|won|cut)\b")
KIND_LABEL_RE = re.compile(r"[ \t]*\[(note|message|email|answer)\][ \t]*$", re.I)
KIND_NAME_RE = re.compile(r"(?:^|[-_ ])(note|message|email|answer)$", re.I)  # a file name like 5-desmond-message
I_FORMS = {"I", "I'm", "I've", "I'd", "I'll"}
FILLER = {"i", "i'm", "a", "an", "the", "to", "and", "of", "in", "on", "for", "at", "is", "it", "you", "your", "my",
          "me", "we", "our", "that", "this", "with", "be", "was", "are", "so", "but", "or", "as", "about", "how",
          "what", "_"}


HEADING_DRAFT_RE = re.compile(r"^#{2,4}[ \t]+\d+[.)][ \t]+(.*?)[ \t#]*$")


def read_batch(path):
    """[(label, text)]: every .md or .txt file in a folder, or one file split into drafts by lines that start with
    '===' ('=== Jane Doe, Acme' labels the draft below it) or by numbered headings ('### 1. Jane Doe, Acme', the
    Apply Loop Batch note). With numbered headings, any other heading ends a draft and text outside the drafts is
    ignored. Frontmatter and '> ' quote marks are dropped."""
    if os.path.isdir(path):
        out = []
        for f in sorted(os.listdir(path)):
            if f.lower().endswith((".md", ".txt")):
                _, body = split_frontmatter(open(os.path.join(path, f), encoding="utf-8").read())
                body = re.sub(r"(?m)^> ?", "", body).strip()
                if body:
                    out.append((os.path.splitext(f)[0], body))
        return out
    if not os.path.isfile(path):
        die(f"--batch needs a folder of drafts or a file with drafts split by '===' lines; {path} is neither.")
    _, text = split_frontmatter(open(path, encoding="utf-8").read())
    lines = text.splitlines()
    headings = any(HEADING_DRAFT_RE.match(line) for line in lines)
    out, label, buf, active = [], None, [], not headings

    def flush():
        draft = "\n".join(buf).strip()
        if active and draft:
            out.append((label or f"draft {len(out) + 1}", draft))

    for line in lines:
        m = BATCH_MARK_RE.match(line) or HEADING_DRAFT_RE.match(line)
        if m:
            flush()
            label, buf, active = m.group(1).strip() or None, [], True
        elif headings and re.match(r"#{1,3}\s", line):
            flush()
            label, buf, active = None, [], False
        elif re.match(r"#{4,6}\s", line):
            continue  # a sub-heading inside a draft ("#### Email") is a label, not part of the text
        else:
            buf.append(re.sub(r"^> ?", "", line))
    flush()
    return out


def masked_tokens(sentence):
    """Lowercase words with names masked: a capitalized word that does not start the sentence becomes '_', so
    'Saw Acme raised' and 'Saw Globex Power raised' compare equal."""
    out = []
    for i, w in enumerate(re.findall(r"[\w'’$%]+", sentence)):
        w = w.replace("’", "'")
        tok = "_" if i > 0 and w[:1].isupper() and w not in I_FORMS else w.lower()
        if not (tok == "_" and out and out[-1] == "_"):
            out.append(tok)
    return out


def is_self_intro(sentence):
    """True for the half-line who and why: 'I'm a State CS senior ...', 'I'm majoring in ...', 'I graduate (or
    finish) ... in May', or a line naming the config's school with a year word ('State CS senior here'). Never a
    line with a proof verb ('I led a team of 40 student engineers'): that is a claim, and claims get compared."""
    low = sentence.lower().replace("’", "'").strip()
    if PROOF_VERB_RE.search(low):
        return False
    if any(rx.search(low) for rx in INTRO_SHAPES):
        return True
    return bool(INTRO_YEAR_RE.search(low)) and any(has(low, s.lower()) for s in
                                                   (profile("school"), profile("school_short")) if s.strip())


def intro_index(sents):
    """Index of the first self-intro sentence, or None. Only one per draft is left out of the phrase check."""
    return next((i for i, s in enumerate(sents) if is_self_intro(s)), None)


def ask_tokens(sentence):
    """An ask's words, names masked, after 'would you have ... to' and 'tell me' ('10 min to tell me', 'ten
    minutes this week to': the default ask starts that way, so it says nothing about variety)."""
    t = masked_tokens(sentence)
    if t[:3] == ["would", "you", "have"] and "to" in t[3:]:
        t = t[t.index("to", 3) + 1:]
    if t[:2] == ["tell", "me"]:
        t = t[2:]
    return t


def ask_key(sentence):
    """The first ASK_WORDS words of an ask (ask_tokens), or '' when it is shorter than ASK_WORDS."""
    t = ask_tokens(sentence)
    return " ".join(t[:ASK_WORDS]) if len(t) >= ASK_WORDS else ""


def subject_key(subject):
    """A subject's first word that is not 'the', 'your', 'a', 'an', 'our' or 'my' ('The Dayton pilot' -> 'dayton')."""
    return next((w for w in re.findall(r"[\w'$%]+", subject.lower().replace("’", "'")) if w not in SUBJECT_FILLER), "")


def is_applied_line(sentence):
    low = sentence.lower().replace("’", "'")
    return bool(APPLIED_RE.search(low) and FIRST_PERSON_RE.search(low))


def is_claim(sentence):
    low = sentence.lower().replace("’", "'")
    return bool(FIRST_PERSON_RE.search(low) and CLAIM_VERB_RE.search(low))


def reusable_lines(sents):
    """(applied, skip) for the sentences before the ask: the index of the 'I applied' line (or None), and the indexes
    a batch may repeat word for word: that line, one self-intro, and one first-person proof sentence that is not the
    opening (a hook like 'I saw Acme launched a site' opens the message and still gets compared)."""
    intro = intro_index(sents)
    applied = next((k for k, s in enumerate(sents) if k != intro and is_applied_line(s)), None)
    skip = {k for k in (intro, applied) if k is not None}
    opening = next((k for k in range(len(sents)) if k != applied), None)
    claim = next((k for k, s in enumerate(sents) if k not in skip and k != opening and is_claim(s)), None)
    if claim is not None:
        skip.add(claim)
    return applied, skip


def draft_kind(label, text, default):
    """(label, kind) for one draft in a batch: a '[note]', '[message]', '[email]' or '[answer]' at the end of the
    label wins (and is cut from the label), then a 'Subject:' first line means email, else the --kind given."""
    m = KIND_LABEL_RE.search(label or "")
    if m:
        return KIND_LABEL_RE.sub("", label), m.group(1).lower()
    if split_subject(text)[0]:
        return label, "email"
    # a file name like 5-desmond-message sets the kind; a '=== Name, Company' label never does
    m = None if "," in (label or "") else KIND_NAME_RE.search(re.sub(r"\.(?:md|txt)$", "", label or "", flags=re.I))
    return label, (m.group(1).lower() if m else default)


def draft_parts(text):
    """(subject, sentences, index of the ask) for one draft, greeting removed. The ask is the last sentence that
    ends with '?', else the last sentence; anything after it (a sign-off) is left out of the comparison."""
    subject, body = split_subject(text)
    body = GREETING_RE.sub("", body, count=1)
    sents = sentences(body)
    ask_i = max((i for i, s in enumerate(sents) if s.endswith("?")), default=len(sents) - 1)
    return subject, sents, ask_i


def batch_findings(drafts):
    """(errors, warnings) across drafts: the same ask, the same opening sentence, the same opening words, the same
    subject, more than half the asks or subjects starting the same way (BATCH_MIN+ drafts), and phrases of
    PHRASE_WORDS+ words that appear in more than one draft. The lines a batch may repeat (reusable_lines) are left
    out: the 'I applied' line is skipped when finding the opening, and all of them in the phrase check."""
    errors, warns = [], []
    parts = [draft_parts(t) for _, t in drafts]
    info = [reusable_lines(p[1][:p[2]]) for p in parts]

    def who(ids):
        return ", ".join(f"{i + 1} ({drafts[i][0]})" for i in sorted(ids))

    def groups(keyf):
        g = {}
        for i in range(len(parts)):
            k = keyf(i)
            if k:
                g.setdefault(k, []).append(i)
        return [ids for ids in g.values() if len(ids) > 1]

    def ask(i):
        return parts[i][1][parts[i][2]] if parts[i][1] else ""

    def opening(i):
        """The first sentence before the ask that is not the 'I applied' line, or ''."""
        pre = parts[i][1][:parts[i][2]]
        return next((s for k, s in enumerate(pre) if k != info[i][0]), "")

    same_ask = groups(lambda i: " ".join(masked_tokens(ask(i))))
    for ids in same_ask:
        errors.append(f"same ask in drafts {who(ids)}: '{ask(ids[0])[:70]}'. Each person gets their own question.")
    for ids in groups(lambda i: ask_key(ask(i))):
        if len(parts) < BATCH_MIN or 2 * len(ids) <= len(parts) or any(set(ids) <= set(g) for g in same_ask):
            continue
        words = ask_key(ask(ids[0])).replace("_", "<name>")
        warns.append(Style(f"{len(ids)} of {len(parts)} asks start with '{words}' (drafts {who(ids)}). Ask each "
                           "person their own question."))
    same_first = set()
    for ids in groups(lambda i: " ".join(masked_tokens(opening(i)))):
        same_first |= set(ids)
        errors.append(f"same first sentence in drafts {who(ids)}: '{opening(ids[0])[:70]}'. Write each opening "
                      "for that person.")
    for ids in groups(lambda i: " ".join(masked_tokens(opening(i))[:OPEN_WORDS])
                      if len(masked_tokens(opening(i))) >= OPEN_WORDS else ""):
        if set(ids) <= same_first:
            continue
        words = " ".join(masked_tokens(opening(ids[0]))[:OPEN_WORDS]).replace("_", "<name>")
        warns.append(Style(f"drafts {who(ids)} open with the same words '{words}'. Vary the opening move: a "
                           "question, your reason for writing, a plain observation, a shared link."))
    same_subject = groups(lambda i: " ".join(masked_tokens(parts[i][0])) if parts[i][0] else "")
    for ids in same_subject:
        warns.append(Style(f"same subject line in drafts {who(ids)}: '{parts[ids[0]][0]}'. Make each one about their "
                           "thing."))
    n_subjects = sum(1 for p in parts if subject_key(p[0]))
    for ids in groups(lambda i: subject_key(parts[i][0])):
        if n_subjects < BATCH_MIN or 2 * len(ids) <= n_subjects or any(set(ids) <= set(g) for g in same_subject):
            continue
        warns.append(Style(f"{len(ids)} of {n_subjects} subjects start with '{subject_key(parts[ids[0]][0])}' "
                           f"(drafts {who(ids)}). Start each one differently."))
    # the reusable lines may repeat across companies, not between two people at one company (they compare notes):
    # there any shared line is a must-fix WARN, the ask included (after its "would you have 10 min to tell me"),
    # and the phrase check below does not repeat it
    def lines_for_co(i):
        pre = [masked_tokens(s) for s in parts[i][1][:parts[i][2]]]
        return pre + ([ask_tokens(ask(i))] if parts[i][1] else [])

    def who_co(label):
        name, _, co = (label or "").partition(",")
        return name.strip().casefold(), co.strip(), norm_company(co) or co.strip().casefold()
    co_warns, co_lines = [], {}
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            (ni, ci, ki), (nj, cj, kj) = who_co(drafts[i][0]), who_co(drafts[j][0])
            if not ci or ki != kj or ni == nj or descriptors_clash(ci, cj):
                continue  # different companies, or a note and an email to the same person
            if any(i in g and j in g for g in same_ask):
                continue  # the same ask word for word: already an error above
            # any shared PHRASE_WORDS-word run counts here, so a line with a word added still matches
            gj = {tuple(t[x:x + PHRASE_WORDS]) for t in lines_for_co(j) for x in range(len(t) - PHRASE_WORDS + 1)}
            for t in lines_for_co(i):
                hit = any(tuple(t[x:x + PHRASE_WORDS]) in gj and not all(w in FILLER for w in t[x:x + PHRASE_WORDS])
                          for x in range(len(t) - PHRASE_WORDS + 1))
                if not hit:
                    continue
                line = " ".join(t)
                co_lines.setdefault(frozenset((i, j)), []).append(line)
                co_warns.append(f"drafts {who([i, j])} go to two people at {ci} and share the line "
                                f"'{line.replace('_', '<name>')[:60]}'. Two people at one company never get the same text.")
    # shared phrases: PHRASE_WORDS-word runs inside sentences before the ask, the reusable lines left out
    toks = []
    for p, (_, skip) in zip(parts, info):
        toks.append([masked_tokens(s) for k, s in enumerate(p[1][:p[2]]) if k not in skip])
    seen = {}
    for i, sents in enumerate(toks):
        for s in sents:
            for j in range(len(s) - PHRASE_WORDS + 1):
                gram = tuple(s[j:j + PHRASE_WORDS])
                if all(w in FILLER for w in gram):
                    continue
                seen.setdefault(gram, set()).add(i)
    shared = {g: ids for g, ids in seen.items() if len(ids) > 1}
    found = {}
    for i, sents in enumerate(toks):
        for s in sents:
            j = 0
            while j <= len(s) - PHRASE_WORDS:
                ids = shared.get(tuple(s[j:j + PHRASE_WORDS]))
                if not ids:
                    j += 1
                    continue
                k = j
                while k + 1 <= len(s) - PHRASE_WORDS and shared.get(tuple(s[k + 1:k + 1 + PHRASE_WORDS])) == ids:
                    k += 1
                phrase = " ".join(s[j:k + PHRASE_WORDS])
                found.setdefault((phrase, frozenset(ids)), None)
                j = k + 1
    reported = []
    for phrase, ids in found:
        if any(phrase in p and ids <= q for p, q in reported) or \
                any(phrase in x for key, lines in co_lines.items() if ids <= key for x in lines):
            continue
        reported.append((phrase, ids))
    for phrase, ids in reported[:10]:
        warns.append(Style(f"drafts {who(ids)} share the phrase '{phrase.replace('_', '<name>')}'. A shared line is "
                           "a template; say it differently for each person."))
    if len(reported) > 10:
        warns.append(Style(f"...and {len(reported) - 10} more shared phrases. These drafts share a skeleton: "
                           "rewrite them."))
    warns += co_warns
    return errors, warns


def cmd_check(args):
    rows = read_fact_sheet(vault_root(args))
    if args.batch:
        if args.file:
            die("use --file for one draft or --batch for many, not both.")
        return check_batch(args, rows)
    text = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
    text = text.strip()
    errors, warns, size = lint_text(text, args.kind, rows, args.allow or [], strict=args.strict)
    unit = LIMITS.get(args.kind, ("words",))[0]
    print(f"{args.kind}: {size} {unit}")
    print_findings(errors, warns)
    sys.exit(1 if errors else 0)


def check_batch(args, rows):
    """Every draft through lint_text, then the cross-draft checks. Exit 1 on any ERROR."""
    drafts = read_batch(args.batch)
    if not drafts:
        die(f"no drafts found in {args.batch}. Put one draft per .md or .txt file, or split one file with '===' lines.")
    kinds = []
    for i, (label, text) in enumerate(drafts):
        label, kind = draft_kind(label, text, args.kind)
        drafts[i] = (label, text)
        kinds.append(kind)
    print(f"# check --batch: {len(drafts)} drafts, kind {args.kind}, from {args.batch}")
    if len(drafts) > 1 and not all("," in (label or "") for label, _ in drafts):
        print("note: label each draft '=== Name, Company' (or '### 1. Name, Company') so the batch can tell when two "
              "drafts go to people at one company; unlabeled drafts are only compared for shared text.")
    if len(drafts) == 1 and not os.path.isdir(args.batch):
        _, _, size = lint_text(drafts[0][1], kinds[0], rows)
        limit = note_limit() if kinds[0] == "note" else LIMITS.get(kinds[0], ("words", 160))[1]
        if size > limit:
            print(f"WARN  found one draft and it is over the {kinds[0]} limit ({size} "
                  f"{LIMITS.get(kinds[0], ('words',))[0]}). Split the drafts with '=== Name, Company' lines or "
                  "'### 1. Name, Company' headings.")
    n_err = n_warn = n_style = 0
    for i, (label, text) in enumerate(drafts, 1):
        kind = kinds[i - 1]
        errors, warns, size = lint_text(text, kind, rows, args.allow or [], strict=args.strict)
        print(f"\n## {i}. {label}\n{kind}: {size} {LIMITS.get(kind, ('words',))[0]}")
        print_findings(errors, warns)
        n_err += bool(errors)
        n_warn += bool(must_fix(warns))
        n_style += len(warns) > len(must_fix(warns))
    b_err, b_warn = batch_findings(drafts) if len(drafts) > 1 else ([], [])
    print("\n## Across the batch")
    print_findings(b_err, b_warn, ok_line="" if len(drafts) == 1 else
                   "ok: nothing across the batch must be fixed." if b_warn else "ok: no shared opening, ask, subject or phrase.")
    if len(drafts) == 1:
        print("one draft: nothing to compare.")
    b_must = must_fix(b_warn)
    print(f"\n{len(drafts)} drafts: {n_err} with errors, {n_warn} with must-fix warnings, {n_style} with style notes. "
          f"Batch: {len(b_err)} errors, {len(b_must)} must-fix warnings, {len(b_warn) - len(b_must)} style notes. "
          "WARN must be fixed; STYLE is your call (fix it or keep it and say why).")
    sys.exit(1 if n_err or b_err else 0)


# ---------------------------------------------------------------- jobs

FAMILIES = [
    ("ops", r"business operations|bizops|biz ops|strategy (and|&) operations|strategy & ops|special projects|"
            r"chief of staff|founder'?s associate|strategic (initiatives|projects)|operations (associate|analyst|"
            r"manager|lead|generalist)|program manag|technical program|production planner|supply chain|"
            r"\bprocurement\b|sourcing|business analyst|strategy associate|corporate development|"
            r"deployment strategist|operations\b"),
    ("bd", r"business development|partnerships?\b|alliances|commercial (manager|lead|associate)|"
           r"government relations|capture manager|strategic sales|growth (associate|lead|manager)"),
    ("fin", r"strategic finance|fp&a|finance (and|&) strategy|finance associate|bizfin|investment associate"),
    ("pm", r"product manag|\bapm\b|associate product|product operations|product owner|technical product"),
    ("gtm", r"account executive|\bae\b|sales development|\bsdr\b|\bbdr\b|go[- ]to[- ]market|\bgtm\b|"
            r"solutions (engineer|consultant|architect)|forward[- ]deployed|customer success|sales\b|"
            r"deployment (engineer|lead)"),
]
EXCLUDE = r"software engineer|swe\b|firmware|electrical engineer|mechanical engineer|technician|machinist|" \
          r"scientist|researcher|attorney|counsel|accountant|nurse|recruiter|designer|welder|intern\b|" \
          r"internship|co-?op\b|data engineer|devops|security engineer|test engineer|field engineer|workplace|" \
          r"facilities|\bit operations|security operations|people operations|payroll|\bhr\b|janitor|custodian"
SENIOR = r"\bsenior\b|\bsr\.?\b|\bstaff\b|\bprincipal\b|\bdirector\b|\bhead of\b|\bvp\b|vice president|" \
         r"\blead\b|\bchief\b(?! of staff)|\bii\b|\biii\b|\biv\b|manager,? (senior|sr)"
ENTRY = r"new grad|university grad|early career|entry|associate|analyst|\bjunior\b|\bjr\b|\bi\b|" \
        r"rotational|generalist|fellow|\b20[2-3]\d\b|graduate"


def classify_title(title, location=""):
    t = title.lower()
    family = None
    for name, pat in FAMILIES:
        if re.search(pat, t):
            family = name
            break
    if family is None or (re.search(EXCLUDE, t) and family not in ("pm",)
                          and not re.search(r"program manag|product manag|business|partner", t)):
        family = None
    seniority = "senior" if re.search(SENIOR, t) else ("entry" if re.search(ENTRY, t) else "mid")
    home = bool(re.search(HOME_RE, (location or "").lower()))
    return family, seniority, home


def http_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def http_post_json(url, payload, timeout=15):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                 headers={"User-Agent": UA, "Accept": "application/json",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def http_text(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def iso_date(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).date()
    except ValueError:
        return None


def strip_html(s):
    s = re.sub(r"<(br|/p|/li|/h\d)[^>]*>", "\n", s or "", flags=re.I)
    return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:(?:-|to|\u2013)\s*\d{1,2}\s*\+?\s*)?years?(?:'|’)?(?!\s+(?:ago|old))"
                      r"(?=[^.\n]{0,80}?\b(?:experience|exp|in|of|working|as|managing|leading|building|owning|at)\b)",
                      re.I)


def min_years(text):
    """Smallest 'N years of experience' requirement in a posting, or None."""
    vals = [int(m.group(1)) for m in YEARS_RE.finditer(text or "") if int(m.group(1)) <= 20]
    return min(vals) if vals else None


def fetch_board(ats, slug):
    jobs = []
    if ats == "greenhouse":
        d = http_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
        for j in d.get("jobs", []):
            jobs.append({"title": j.get("title", "").strip(), "location": (j.get("location") or {}).get("name", ""),
                         "posted": iso_date(j.get("first_published") or j.get("updated_at")),
                         "url": j.get("absolute_url", ""), "board_company": j.get("company_name", ""),
                         "id": str(j.get("id", "")),
                         "text": strip_html(html.unescape(j.get("content") or ""))})
    elif ats == "lever":
        d = http_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
        for j in d if isinstance(d, list) else []:
            cats = j.get("categories") or {}
            created = j.get("createdAt")
            jobs.append({"title": j.get("text", "").strip(),
                         "location": ", ".join(cats.get("allLocations") or [cats.get("location", "")]),
                         "posted": dt.date.fromtimestamp(created / 1000) if created else None,
                         "url": j.get("hostedUrl", ""), "id": j.get("id", ""),
                         "text": (j.get("descriptionPlain") or "") + "\n" + "\n".join(
                             strip_html(x.get("content", "")) for x in j.get("lists") or [])})
    elif ats == "ashby":
        d = http_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true")
        for j in d.get("jobs", []):
            if j.get("isListed") is False:
                continue
            locs = [j.get("location", "")] + [x.get("location", "") for x in j.get("secondaryLocations") or []]
            comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
            jobs.append({"title": j.get("title", "").strip(), "location": "; ".join(l for l in locs if l),
                         "posted": iso_date(j.get("publishedAt")), "url": j.get("jobUrl", ""), "id": j.get("id", ""),
                         "comp": comp, "remote": j.get("isRemote"),
                         "text": j.get("descriptionPlain") or strip_html(j.get("descriptionHtml") or "")})
    elif ats == "bamboohr":
        d = http_json(f"https://{slug}.bamboohr.com/careers/list")
        for j in d.get("result", []):
            jid = str(j.get("id", ""))
            try:
                det = (http_json(f"https://{slug}.bamboohr.com/careers/{jid}/detail").get("result") or {}).get(
                    "jobOpening") or {}
            except Exception:
                det = {}
            jobs.append(bamboo_job(slug, j, det))
    else:
        die(f"unknown ATS '{ats}'. Use greenhouse, lever, ashby or bamboohr.")
    return jobs


def bamboo_job(slug, j, det):
    """One BambooHR list row plus its detail record -> the common job dict."""
    loc = det.get("location") or j.get("location") or {}
    where = ", ".join(x for x in (loc.get("city"), loc.get("state")) if x)
    if j.get("isRemote"):
        where = (where + "; Remote").strip("; ")
    jid = str(j.get("id", ""))
    text = strip_html(html.unescape(det.get("description") or ""))
    if det.get("minimumExperience"):
        text = f"Minimum experience: {det['minimumExperience']}\n" + text
    return {"title": (det.get("jobOpeningName") or j.get("jobOpeningName") or "").strip(), "location": where,
            "posted": iso_date(det.get("datePosted")), "url": f"https://{slug}.bamboohr.com/careers/{jid}",
            "id": jid, "comp": det.get("compensation") or "", "text": text}


ATS_LINK_RE = re.compile(
    r"(?:boards|job-boards)\.greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)|"
    r"boards-api\.greenhouse\.io/v1/boards/([A-Za-z0-9_-]+)|"
    r"jobs\.lever\.co/([A-Za-z0-9_.-]+)|"
    r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)")


def discover_from_page(url):
    try:
        page = html.unescape(http_text(url))
    except Exception:
        return None
    for m in ATS_LINK_RE.finditer(page):
        gh, gh2, lv, ab = m.groups()
        slug = gh or gh2 or lv or ab
        if not slug or slug.lower() in ("embed", "v1", "api", "jobs"):
            continue
        ats = "greenhouse" if (gh or gh2) else ("lever" if lv else "ashby")
        return ats, slug.split("?")[0]
    return None


def slug_guesses(name):
    core = norm_company(name)
    parts = core.split()
    cands = ["".join(parts), "-".join(parts), re.sub(r"[^a-z0-9]", "", name.lower())]
    seen, out = set(), []
    for c in cands:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


def ats_cache_path(root):
    return os.path.join(vp(root, "data"), "ats.tsv")


def load_ats_cache(root):
    p, cache = ats_cache_path(root), {}
    if os.path.exists(p):
        for row in csv.reader(open(p, encoding="utf-8-sig"), delimiter="\t"):
            if len(row) >= 3 and norm_header(row[0]) != "company":
                cache[norm_company(row[0])] = (row[1].strip(), row[2].strip())
    return cache


def save_ats_cache(root, company, ats, slug):
    p = ats_cache_path(root)
    if protected_reason(p):
        print(f"WARN  not caching the {company} board: {protected_reason(p)}.")
        return
    os.makedirs(os.path.dirname(p), exist_ok=True)
    new = not os.path.exists(p)
    with open(p, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        if new:
            w.writerow(["company", "ats", "slug", "found"])
        w.writerow([company, ats, slug, TODAY.isoformat()])


def cmd_jobs(args):
    root = vault_root(args)
    found, how = None, ""
    if args.ats:
        ats, _, slug = args.ats.partition(":")
        found, how = (ats, slug), "--ats"
    if not found:
        hit = load_ats_cache(root).get(norm_company(args.company))
        if hit:
            found, how = hit, "cache"
    if not found and args.careers_url:
        found = discover_from_page(args.careers_url)
        how = "careers page"
    if not found:
        for slug in slug_guesses(args.company):
            for ats in ("ashby", "greenhouse", "lever"):
                try:
                    jobs = fetch_board(ats, slug)
                except Exception:
                    continue
                if jobs:
                    found, how = (ats, slug), "slug guess"
                    break
            if found:
                break
    if not found:
        print(f"no public board found for {args.company}. Fix: pass --careers-url <their careers page> "
              f"or --ats ashby:<slug>. Some companies use Workday or Rippling; check those by hand.")
        sys.exit(3)
    ats, slug = found
    try:
        jobs = fetch_board(ats, slug)
    except urllib.error.HTTPError as e:
        die(f"{ats}:{slug} returned HTTP {e.code}. Fix: check the slug on the careers page.")
    except Exception as e:
        die(f"{ats}:{slug} failed: {e}")
    verified = how in ("--ats", "cache", "careers page")
    board_names = {j.get("board_company") for j in jobs if j.get("board_company")}
    if how == "slug guess" and board_names:
        verified = any(company_matches(args.company, b) for b in board_names)
        if not verified:
            print(f"[career-coach] {ats}:{slug} belongs to {', '.join(board_names)}, not {args.company}. "
                  f"Fix: pass --careers-url or --ats.", file=sys.stderr)
            sys.exit(3)
    if verified and how in ("careers page", "slug guess") and jobs:
        save_ats_cache(root, args.company, ats, slug)
    if args.describe:
        hit = [j for j in jobs if args.describe in j.get("url", "") or args.describe.lower() in j["title"].lower()]
        if not hit:
            die(f"no posting matching '{args.describe}' on {ats}:{slug}.")
        for j in hit[:2]:
            print(f"# {j['title']} ({j['location']}), posted {j['posted']}\n{j['url']}\n"
                  f"min years: {min_years(j.get('text'))}\n{j.get('comp','')}\n\n{(j.get('text') or '')[:6000]}\n")
        return
    rows = []
    for j in jobs:
        fam, sen, co = classify_title(j["title"], j["location"])
        yrs = min_years(j.get("text"))
        if yrs is not None:
            sen = "entry" if yrs <= 1 else ("mid" if yrs <= 3 else "senior")
        age = (TODAY - j["posted"]).days if j["posted"] else None
        j.update(family=fam, seniority=sen, home_region=co, age_days=age, years=yrs,
                 posted=j["posted"].isoformat() if j["posted"] else "")
        j.pop("text", None)
        if not args.all and (fam is None or (age is not None and age > args.days)
                             or (sen == "senior" and not args.include_senior)):
            continue
        rows.append(j)
    rows.sort(key=lambda r: (r["family"] is None, r["seniority"] == "senior", r["age_days"] or 9999))
    if not verified:
        print(f"WARNING: {ats}:{slug} came from a name guess and the board does not say whose it is. Open one "
              f"URL below and confirm it is {args.company} before using these roles.")
    if args.json:
        print(json.dumps({"company": args.company, "ats": ats, "slug": slug, "how": how, "verified": verified,
                          "total_open": len(jobs), "matches": rows}, indent=2))
        return
    print(f"{args.company}: {ats}:{slug} (found via {how}). {len(jobs)} open roles, "
          f"{len(rows)} shown (family match{'' if args.all else f', posted within {args.days} days'}"
          f"{'' if args.all or args.include_senior else ', senior hidden'}).")
    print("Level comes from the posting's years of experience when it states them (Yrs), else from the title.")
    print("| Title | Family | Level | Yrs | Location | Posted | Days | URL |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['title']} | {r['family'] or '-'} | {r['seniority']} | "
              f"{r['years'] if r['years'] is not None else '?'} | {r['location'][:60]} | "
              f"{r['posted']} | {r['age_days'] if r['age_days'] is not None else '?'} | {r['url']} |")


# ---------------------------------------------------------------- sweep / questions

def load_ats_rows(root):
    p, rows = ats_cache_path(root), {}
    if os.path.exists(p):
        for row in csv.reader(open(p, encoding="utf-8-sig"), delimiter="\t"):
            row = [x.strip() for x in row]
            if len(row) >= 3 and norm_header(row[0]) != "company" and row[1].lower() in ("greenhouse", "lever",
                                                                                         "ashby", "bamboohr"):
                rows[norm_company(row[0])] = (row[0], row[1].lower(), row[2])
    return list(rows.values())


NON_US_RE = (r"\b(uk|united kingdom|england|germany|munich|berlin|london|paris|france|india|canada|toronto|"
             r"vancouver|japan|tokyo|singapore|australia|netherlands|benelux|ireland|dublin|mexico|brazil|"
             r"poland|spain|italy|israel|hungary|budapest|new zealand|nz|abu dhabi|uae|dubai|korea|taiwan|"
             r"sweden|denmark|norway|switzerland|emea|apac)\b")
SWEEP_NOISE_RE = (r"talent|recruit|legal|people operations|people partner|marketing|communications|social media|"
                  r"launch|test (specialist|engineer)|mission operations|vehicle operator|spaceport|supervisor|"
                  r"production (manager|planner)|compliance|operations engineer|technical program|"
                  r"\bmba\b|customer success specialist")


def cmd_sweep(args):
    import concurrent.futures as cf
    root = vault_root(args)
    boards = load_ats_rows(root)
    if args.only:
        want = {norm_company(x) for x in args.only.split(",")}
        boards = [b for b in boards if norm_company(b[0]) in want]
    if not boards:
        die("no boards in Data/ats.tsv. Fix: run `jobs --company X --careers-url ...` to add some.")
    families = set(args.families.split(","))
    us_only = bool(CFG["search"].get("us_only", True)) and not args.any_country
    out, failed = [], []

    def one(b):
        try:
            return b, fetch_board(b[1], b[2]), None
        except Exception as e:
            return b, [], str(e)[:80]

    with cf.ThreadPoolExecutor(10) as ex:
        for (name, ats, slug), jobs, err in ex.map(one, boards):
            if err:
                failed.append(f"{name} ({ats}:{slug}): {err}")
                continue
            for j in jobs:
                fam, sen, co = classify_title(j["title"], j["location"])
                if fam not in families or not j["posted"]:
                    continue
                age = (TODAY - j["posted"]).days
                if age > args.days:
                    continue
                yrs = min_years(j.get("text"))
                if yrs is not None:
                    sen = "entry" if yrs <= 1 else ("mid" if yrs <= 3 else "senior")
                if (sen == "senior" and not args.include_senior) or (yrs is not None and yrs > args.max_years):
                    continue
                loc = j["location"].lower()
                if us_only and re.search(NON_US_RE, loc) and not re.search(r"\bus\b|\busa\b|united states", loc):
                    continue
                if not args.loose and re.search(SWEEP_NOISE_RE, j["title"].lower()):
                    continue
                out.append({"company": name, "ats": ats, "slug": slug, "id": j.get("id", ""),
                            "title": j["title"], "family": fam, "level": sen, "years": yrs,
                            "location": j["location"], "home_region": co, "posted": j["posted"].isoformat(),
                            "age_days": age, "url": j["url"], "comp": j.get("comp", "")})
    out.sort(key=lambda r: ({"entry": 0, "mid": 1, "senior": 2}[r["level"]], not r["home_region"], r["age_days"]))
    if args.json:
        print(json.dumps({"boards": len(boards), "failed": failed, "days": args.days, "matches": out}, indent=2))
        return
    lines = [f"Swept {len(boards)} boards ({len(failed)} failed): {len(out)} {'/'.join(sorted(families))} roles "
             f"posted in the last {args.days} days, at most {args.max_years} years required"
             f"{'' if args.include_senior else ', senior hidden'}.", "",
             "| Company | Title | Fam | Level | Yrs | Location | Posted | Link |", "|---|---|---|---|---|---|---|---|"]
    for r in out:
        loc = ("HOME: " if r["home_region"] else "") + r["location"][:50]
        lines.append(f"| {r['company']} | {r['title']} | {r['family']} | {r['level']} | "
                     f"{r['years'] if r['years'] is not None else '?'} | {loc} | {r['posted']} | [apply]({r['url']}) |")
    if failed:
        lines += ["", "Failed boards: " + "; ".join(failed)]
    print("\n".join(lines))


def transcript_flag(form_text):
    """A one-line warning when a form asks for a transcript: required means skip the role, optional means leave
    it blank. Reads question lines only ("- ..."), so a job title or an answer option never trips it."""
    lines = [l.split("  (options:")[0] for l in form_text.splitlines() if l.startswith("- ")]
    lines = [l for l in lines if re.search(r"\btranscripts?\b", l, re.I)]
    if not lines:
        return ""
    if any(not re.search(r"\[optional\]|\(optional\)", l, re.I) for l in lines):
        return "FLAG transcript required: skip this role unless the user says otherwise (references/apply-loop.md)."
    return "FLAG transcript optional: leave the upload blank."


def cmd_questions(args):
    lines = questions_lines(args)
    print("\n".join(lines))
    flag = transcript_flag("\n".join(lines))
    if flag:
        print(flag)


def questions_lines(args):
    """The posting's title, URL and one "- [required|optional] label" line per non-standard question."""
    out = []
    questions_print(args, out.append)
    return out


def questions_print(args, print):  # `print` collects lines, so the transcript flag can read them
    ats, _, slug = args.ats.partition(":")
    if ats == "greenhouse":
        d = http_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{args.id}?questions=true")
        print(f"# {d.get('title')} ({(d.get('location') or {}).get('name','')})\n{d.get('absolute_url')}\n")
        standard = {"first_name", "last_name", "email", "phone", "resume", "resume_text", "cover_letter",
                    "cover_letter_text"}
        for q in d.get("questions", []) + [q for q in d.get("location_questions", []) or []]:
            fields = q.get("fields") or [{}]
            if fields[0].get("name") in standard:
                continue
            opts = [v.get("label") for f in fields for v in (f.get("values") or [])]
            req = "required" if q.get("required") else "optional"
            print(f"- [{req}] {q.get('label')}" + (f"  (options: {', '.join(opts[:12])})" if opts else ""))
        for c in d.get("compliance") or []:
            for q in c.get("questions") or []:
                print(f"- [compliance] {q.get('label')}")
    elif ats == "lever":
        page = html.unescape(http_text(f"https://jobs.lever.co/{slug}/{args.id}/apply"))
        labels = re.findall(r'<div class="application-label[^"]*">(.*?)</div>', page, flags=re.S)
        print(f"# https://jobs.lever.co/{slug}/{args.id}/apply\n")
        for l in labels:
            t = re.sub(r"\s+", " ", strip_html(l)).replace("\u2731", "").strip()
            req = "required" if re.search(r'class="required"|\u2731', l) else "optional"
            if t and not re.match(r"(resume|full name|email|phone|current company|linkedin url|github url|"
                                  r"portfolio url|other website|twitter url)", t, re.I):
                print(f"- [{req}] {t}")
    elif ats == "ashby":
        q = ("query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) { "
             "jobPosting(organizationHostedJobsPageName: $organizationHostedJobsPageName, jobPostingId: $jobPostingId) "
             "{ title applicationForm { sections { fieldEntries { field isRequired } } } } }")
        d = http_post_json("https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting",
                           {"operationName": "ApiJobPosting", "query": q,
                            "variables": {"organizationHostedJobsPageName": slug, "jobPostingId": args.id}})
        jp = (d.get("data") or {}).get("jobPosting") or {}
        if not jp:
            die("Ashby returned no posting; check the slug and the posting id (the UUID at the end of the job URL).")
        print(f"# {jp.get('title')}\nhttps://jobs.ashbyhq.com/{slug}/{args.id}\n")
        for line in ashby_form_lines(jp):
            print(line)
    elif ats == "bamboohr":
        d = http_json(f"https://{slug}.bamboohr.com/careers/{args.id}/detail").get("result") or {}
        jo = d.get("jobOpening") or {}
        print(f"# {jo.get('jobOpeningName')} ({', '.join(x for x in ((jo.get('location') or {}).get('city'), (jo.get('location') or {}).get('state')) if x)})\n"
              f"https://{slug}.bamboohr.com/careers/{args.id}\n")
        for line in bamboo_form_lines(d.get("formFields") or {}):
            print(line)
    else:
        die("questions works for greenhouse, lever, ashby and bamboohr.")


ASHBY_STANDARD = {"_systemfield_name", "_systemfield_email", "_systemfield_resume"}
BAMBOO_STANDARD = {"firstName", "lastName", "email", "phone", "resumeFileId", "genderId", "ethnicityId"}


def ashby_form_lines(jp):
    out = []
    for sec in ((jp.get("applicationForm") or {}).get("sections") or []):
        for e in sec.get("fieldEntries") or []:
            f = e.get("field") or {}
            if f.get("path") in ASHBY_STANDARD or f.get("title") in ("Name", "Email", "Resume"):
                continue
            opts = [o.get("label") for o in (f.get("selectableValues") or [])]
            out.append(f"- [{'required' if e.get('isRequired') else 'optional'}] {f.get('title')}"
                       + (f"  (options: {', '.join(opts[:12])})" if opts else ""))
    return out or ["- (only name, email and resume)"]


def bamboo_form_lines(ff):
    out = []
    for k, v in ff.items():
        if k == "customQuestions":
            for q in v or []:
                opts = [str(o.get("option", "")).strip() for o in (q.get("options") or [])]
                label = re.sub(r"\s+", " ", q.get("question") or "").strip()
                if label.lower().startswith("i understand the following voluntary"):
                    continue
                out.append(f"- [{'required' if q.get('isRequired') else 'optional'}] {label[:300]}"
                           + (f"  (options: {', '.join(opts[:12])})" if opts else ""))
        elif isinstance(v, dict) and k not in BAMBOO_STANDARD:
            opts = [o.get("text") for o in (v.get("options") or [])]
            out.append(f"- [{'required' if v.get('isRequired') else 'optional'}] {v.get('label')}"
                       + (f"  (options: {', '.join(opts[:12])})" if opts else ""))
    return out


# ---------------------------------------------------------------- warm

def norm_header(h):
    return re.sub(r"[\s-]+", "_", str(h or "").replace("\ufeff", "").strip().lower())


def read_table(path, delimiter="\t"):
    """Rows of a TSV or CSV as dicts keyed by normalized header names ('LinkedIn Degree' -> linkedin_degree).
    UTF-8 with or without a byte order mark; extra columns are kept, missing cells read as empty."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, delimiter=delimiter)
        header = next(reader, None)
        if not header:
            return []
        cols = [norm_header(h) for h in header]
        return [{c: (r[i].strip() if i < len(r) else "") for i, c in enumerate(cols)}
                for r in reader if any(x.strip() for x in r)]


CONNECTION_COLS = {"first_name": "First Name", "last_name": "Last Name", "url": "URL", "email_address": "Email Address",
                   "company": "Company", "position": "Position", "connected_on": "Connected On"}


def read_note(path):
    """(frontmatter dict, body) for reading only: undecodable bytes become U+FFFD. Never write this body back;
    commands that rewrite a note use read_note_to_rewrite."""
    text = to_lf(open(path, encoding="utf-8", errors="replace").read())
    fm, body = split_frontmatter(text)
    return parse_frontmatter(fm) if fm is not None else {}, body


def read_note_to_rewrite(path, root):
    """Like read_note, but strict: a note that is not valid UTF-8 stops the command instead of being written
    back with replacement characters."""
    text = read_raw(path)
    if text is None:
        die(f"{os.path.relpath(path, root)} is not valid UTF-8. Save it as UTF-8, then run this again.")
    fm, body = split_frontmatter(to_lf(text))  # written back with match_eol, so CRLF notes stay CRLF
    return parse_frontmatter(fm) if fm is not None else {}, body


def connections_path(root):
    data = vp(root, "data")
    for name in ("Connections.csv", "connections.csv"):
        p = os.path.join(data, name)
        if os.path.exists(p):
            return p
    return None


def load_connections(root):
    p = connections_path(root)
    if not p:
        return []
    lines = open(p, encoding="utf-8-sig", errors="replace").read().splitlines()
    start = next((i for i, l in enumerate(lines) if norm_header(l.split(",")[0]) == "first_name"), None)
    if start is None:
        return []
    return [{CONNECTION_COLS.get(norm_header(k), k): (v or "").strip() for k, v in row.items() if k is not None}
            for row in csv.DictReader(lines[start:])]


def load_messaged(root):
    """Names the user has exchanged LinkedIn messages with (Data/messaged.tsv: name, messages, last; no content)."""
    p = os.path.join(vp(root, "data"), "messaged.tsv")
    if not os.path.exists(p):
        return {}
    return {r["name"].lower(): r for r in read_table(p) if r.get("name")}


def cmd_warm(args):
    root = vault_root(args)
    company = args.company
    hits = []
    messaged = load_messaged(root)
    for c in load_connections(root):
        if company_matches(company, c.get("Company", "")):
            name = f"{c.get('First Name','')} {c.get('Last Name','')}".strip()
            detail = f"connected {c.get('Connected On','')}"
            m = messaged.get(name.lower())
            if m:
                detail += f"; you have messaged ({m.get('messages') or '?'} messages, last {m.get('last') or '?'})"
            hits.append(("1st-degree", name, c.get("Position", ""), c.get("URL", ""), detail))
    for pattern in ORG_GLOBS:
        for path in glob.glob(os.path.join(root, pattern), recursive=True):
            fm, _ = read_note(path)
            if company_matches(company, str(fm.get("company", ""))) or \
                    company_matches(company, os.path.splitext(os.path.basename(path))[0]):
                hits.append(("org-contact", str(fm.get("contact_name", "")), str(fm.get("relationship", "")),
                             os.path.relpath(path, root), str(fm.get("contact_email", ""))))
    for d in PEOPLE_DIRS:
        for path in glob.glob(os.path.join(root, d, "**", "*.md"), recursive=True):
            if "/Conversations/" in path:
                continue
            fm, body = read_note(path)
            name = os.path.splitext(os.path.basename(path))[0]
            if company_matches(company, str(fm.get("company", "")).strip("[]")) or text_mentions(body, company):
                label = PEOPLE_LABELS.get(d)
                if label and d != PATHS["people"]:
                    kind = label  # e.g. coworker, club, family: the label you gave this folder in the config
                elif fm.get("warm"):
                    kind = f"already-named ({fm['warm']})"  # a contact this skill wrote earlier
                else:
                    kind = "vault-person"
                line = next((l.strip() for l in body.splitlines() if text_mentions(l, company)), "")
                hits.append((kind, name, str(fm.get("title", "")), os.path.relpath(path, root), line[:160]))
    for key in ("target_companies", "connectors"):
        p = vp(root, key)
        if os.path.exists(p):
            for line in open(p, encoding="utf-8"):
                if line.startswith("|") and text_mentions(line, company):
                    hits.append(("note-row", os.path.basename(p), "", PATHS[key], line.strip()[:200]))
    for path in sorted(glob.glob(PRENAMED_GLOB)) if PRENAMED_GLOB else []:
        for row in read_table(path):
            if company_matches(company, row.get("company", "")):
                hits.append(("prenamed-cold", row.get("name", ""), row.get("title", ""), row.get("source", ""),
                             f"{os.path.basename(path)}; {row.get('why','')}"))
    if args.json:
        print(json.dumps([dict(zip(["type", "name", "title", "source", "detail"], h)) for h in hits], indent=2))
        return
    if not connections_path(root):
        print("note: no LinkedIn Connections.csv in Data/, so 1st-degree matches are not checked.")
    if not hits:
        alumni = ", ".join(CFG["warm"].get("alumni") or []) or "your school and clubs"
        print(f"no warm paths found for {company} in the vault. Next: alumni search ({alumni}), "
              f"then ask a connector (see Connectors.md).")
        return
    order = {"1st-degree": 0, "org-contact": 2, "already-named (connector-intro)": 3, "vault-person": 3,
             "note-row": 4, "prenamed-cold": 5}
    order.update({label: 1 for label in PEOPLE_LABELS.values()})
    for h in sorted(hits, key=lambda h: order.get(h[0], 9)):
        print(f"- [{h[0]}] {h[1]} | {h[2]} | {h[3]} | {h[4]}")


# ---------------------------------------------------------------- companies

COMPANY_ORDER = ["created", "updated", "tags", "company", "domain", "lane", "sector", "stage", "last_round",
                 "hq", "home_region", "fit", "best_role", "roles_open", "signal", "signal_date", "warm",
                 "status", "priority", "next_action", "next_date", "seeded"]


def company_path(root, name):
    return os.path.join(vp(root, "companies"), safe_filename(name) + ".md")


def render_signals(signals):
    if not signals:
        return "_None recorded yet._"
    lines = ["| Date | Kind | What happened | Source |", "|---|---|---|---|"]
    for s in sorted(signals, key=lambda s: s.get("date", ""), reverse=True):
        kind = (s.get("kind") or "") + (" (headline)" if s.get("headline") else "")
        lines.append(f"| {s.get('date','')} | {kind} | {s.get('what','').replace('|','/')} | [link]({s.get('url','')}) |")
    return "\n".join(lines)


def parse_signals(md):
    out = []
    for line in (md or "").splitlines():
        m = re.match(r"^\| (\d{4}-\d{2}-\d{2}) \| ([a-z]*)( \(headline\))? \| (.*) \| \[link\]\((.*)\) \|$", line)
        if m:
            out.append({"date": m.group(1), "kind": m.group(2), "headline": bool(m.group(3)),
                        "what": m.group(4), "url": m.group(5)})
            continue
        m = re.match(r"^\| (\d{4}-\d{2}-\d{2}) \| (.*) \| \[link\]\((.*)\) \|$", line)
        if m:
            out.append({"date": m.group(1), "what": m.group(2), "url": m.group(3)})
    return out


def render_roles(roles, checked):
    if not roles:
        start = profile("start_date", "your start date")
        return f"_No matching open roles as of {checked}. The company may still hire for a {start} start; ask._"
    lines = [f"Checked {checked}.", "", "| Role | Family | Level | Location | Posted | Fit | Resume | Why |",
             "|---|---|---|---|---|---|---|---|"]
    for r in sorted(roles, key=lambda r: -(r.get("fit") or 0)):
        title = f"[{r.get('title','')}]({r['url']})" if r.get("url") else r.get("title", "")
        lines.append(f"| {title} | {r.get('family','')} | {r.get('seniority','')} | {r.get('location','')} | "
                     f"{r.get('posted','')} | {r.get('fit','')} | {r.get('resume','')} | "
                     f"{str(r.get('why','')).replace('|','/')} |")
    return "\n".join(lines)


def validate_no_dashes(obj, where):
    blob = json.dumps(obj, ensure_ascii=False)
    if EM_DASH_RE.search(blob):
        die(f"{where} contains an em dash. Rewrite before writing to the vault.")


def headline_signal(signals):
    """The signal shown in the dashboard: one marked headline, else the newest funding, launch or contract
    inside 60 days (postings are the weakest hook), else the newest of anything."""
    marked = [s for s in signals if s.get("headline")]
    if marked:
        top = max(marked, key=lambda s: s.get("date", ""))
        return top["what"], top["date"]
    cutoff = (TODAY - dt.timedelta(days=60)).isoformat()
    strong = [s for s in signals if s.get("date", "") >= cutoff and
              (s.get("kind") or "") not in ("posting", "") or
              (s.get("date", "") >= cutoff and not s.get("kind") and
               not re.search(r"\bpost(ed|ing|s)?\b|\bhiring\b|\brole", s.get("what", ""), re.I))]
    top = max(strong or signals, key=lambda s: s.get("date", ""))
    return top["what"], top["date"]


def cmd_upsert_company(args):
    root = vault_root(args)
    spec = json.load(open(args.json_file, encoding="utf-8"))
    upsert_company(root, spec, args.force_human)


def upsert_company(root, spec, force_human=False):
    """Create or merge a company note from a spec dict. Returns the note path."""
    name = spec.get("name") or die("company JSON needs 'name'.")
    validate_no_dashes(spec, f"company JSON for {name}")
    for s in spec.get("signals", []):
        if not s.get("url") or not s.get("date"):
            die(f"signal '{s.get('what','')}' needs a date and a url. Every signal is sourced.")
    path = company_path(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    exists = os.path.exists(path)
    if exists:
        fm, body = read_note_to_rewrite(path, root)
    else:
        fm, body = {}, ""
    now = TODAY.isoformat()
    fm.setdefault("created", now)
    fm["updated"] = now
    fm["tags"] = ["career/research", "type/tracker"]
    fm["company"] = name
    for k in ("domain", "lane", "sector", "stage", "last_round", "hq", "best_role", "warm"):
        if spec.get(k) not in (None, ""):
            fm[k] = spec[k]
    if "home_region" in spec:
        fm["home_region"] = bool(spec["home_region"])
    if spec.get("fit") is not None:
        fm["fit"] = int(spec["fit"])
    if "roles" in spec:
        fm["roles_open"] = len(spec["roles"])
    old_signals = parse_signals(get_block(body, "signals"))
    by_url = {s["url"]: s for s in old_signals}
    for s in spec.get("signals", []):
        by_url[s["url"]] = s
    signals = list(by_url.values())
    if signals:
        fm["signal"], fm["signal_date"] = headline_signal(signals)
    for k in HUMAN_COMPANY_KEYS:
        if k not in fm or fm[k] in ("", None):
            if spec.get(k) not in (None, ""):
                fm[k] = spec[k]
            elif k == "status":
                fm[k] = "research"
            else:
                fm.setdefault(k, "")
        elif force_human and spec.get(k) not in (None, ""):
            fm[k] = spec[k]
    if fm.get("status") not in COMPANY_STATUSES:
        print(f"warn: status '{fm.get('status')}' is not one of {COMPANY_STATUSES}", file=sys.stderr)
    if spec.get("seeded"):
        fm["seeded"] = True
    elif "seeded" in fm and spec.get("fit") is not None:
        fm.pop("seeded")

    sections = {}
    if spec.get("why") is not None:
        sections["snapshot"] = spec["why"]
    sections["signals"] = render_signals(signals)
    if "roles" in spec:
        sections["roles"] = render_roles(spec["roles"], spec.get("roles_checked", now))
    people = list(dict.fromkeys(spec.get("people", [])))
    old_people = re.findall(r"\[\[([^\]|]+)", get_block(body, "people") or "")
    merged_people = list(dict.fromkeys(old_people + people))
    if merged_people:
        sections["people"] = "\n".join(f"- [[{p}]]" for p in merged_people)
    if spec.get("openers"):
        sections["openers"] = spec["openers"]
    log_line = f"- {now}: {spec.get('log', 'updated by career-coach')}"

    if not exists or not body.strip():
        body = (f"# {name}\n\n"
                f"## Snapshot\n{block('snapshot', sections.get('snapshot', '_Not researched yet._'))}\n\n"
                f"## Signals (last 60 days first)\n{block('signals', sections['signals'])}\n\n"
                f"## Open roles\n{block('roles', sections.get('roles', '_Not checked yet._'))}\n\n"
                f"## People\n{block('people', sections.get('people', '_None named yet._'))}\n\n"
                f"## Openers (drafts, never sent by Claude)\n"
                f"{block('openers', sections.get('openers', '_None drafted yet._'))}\n\n"
                f"## Log\n{block('log', log_line)}\n\n"
                f"## Notes\n\n\n---\n[[Job Search Hub]] | [[Pipeline.base|Pipeline]] | [[Target Companies]]\n")
    else:
        for key, content in sections.items():
            new_body = set_block(body, key, content)
            if new_body is None:
                body = body.rstrip() + f"\n\n{block(key, content)}\n"
            else:
                body = new_body
        old_log = get_block(body, "log") or ""
        body = set_block(body, "log", (old_log.rstrip() + "\n" + log_line).strip()) or \
            body.rstrip() + f"\n\n{block('log', log_line)}\n"
    write_text_atomic(path, dump_frontmatter(fm, COMPANY_ORDER) + body, match_eol=True)
    print(f"{'updated' if exists else 'created'} {os.path.relpath(path, root)}")
    return path


# ---------------------------------------------------------------- people

PERSON_ORDER = ["created", "updated", "tags", "company", "title", "kind", "warm", "via", "source", "linkedin",
                "linkedin_degree", "degree_source", "email", "email_source", "verify", "outreach", "last_contact",
                "next_touch"] + LOOP_KEYS + ["dormant_on"]
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def find_person_note(root, name):
    """The one note for a name: the exact file name first, else the one note named '<name> (something)'.
    Two or more fits stop the command with the list, so a namesake is never written by mistake."""
    target = safe_filename(name).lower()
    exact, loose, seen = [], [], set()
    for d in PEOPLE_DIRS:
        for path in glob.glob(os.path.join(root, d, "**", "*.md"), recursive=True):
            real = os.path.realpath(path)
            if "/Conversations/" in path or real in seen:
                continue
            seen.add(real)
            base = os.path.splitext(os.path.basename(path))[0].lower()
            if base == target:
                exact.append(path)
            elif re.sub(r"\s*\(.*\)$", "", base) == target:
                loose.append(path)
    found = exact or loose
    if len(found) > 1:
        die(f"{len(found)} people notes fit '{name}': " + ", ".join(os.path.relpath(f, root) for f in found)
            + ". Use the exact note name.")
    return found[0] if found else None


def render_person_block(spec, rows, phase):
    lines = [f"**Company:** [[{spec['company']}]]  ", f"**Role:** {spec.get('title','')}  ",
             f"**Why this person:** {spec.get('why','')}  ",
             f"**Source:** {spec['source']}" + (" (title unverified, confirm before sending)" if spec.get("verify") else "")]
    if spec.get("via"):
        lines.append(f"**Warm path:** via [[{spec['via']}]]")
    op = spec.get("opener") or {}
    if op:
        lines += ["", f"### Opener drafts ({TODAY.isoformat()}, phase: {phase})"]
        if op.get("hook"):
            lines.append(f"Hook: {op['hook']} ({op.get('hook_date','')}, {op.get('hook_url','')})")
        for kind in ("note", "message", "email"):
            if op.get(kind):
                errors, warns, size = lint_text(op[kind], kind, rows, op.get("allow", []))
                if errors:
                    die(f"{spec['name']} {kind} opener fails check: " + " | ".join(errors))
                unit = LIMITS[kind][0]
                label = {"note": "LinkedIn connection note", "message": "LinkedIn message",
                         "email": "Email"}[kind]
                lines += ["", f"**{label}** ({size} {unit}):", "", "> " + op[kind].replace("\n", "\n> ")]
                for w in must_fix(warns):
                    lines.append(f"- check: {w}")
    return "\n".join(lines)


def cmd_upsert_person(args):
    root = vault_root(args)
    spec = json.load(open(args.json_file, encoding="utf-8"))
    for k in ("name", "company", "source"):
        if not spec.get(k):
            die(f"person JSON needs '{k}'. No person is written without a source URL.")
    if not re.match(r"^(https?://|linkedin\.com/|www\.)", spec["source"]) and "/" not in spec["source"]:
        die(f"source for {spec['name']} must be a URL or vault path, got '{spec['source']}'.")
    validate_no_dashes(spec, f"person JSON for {spec['name']}")
    blob = json.dumps({k: v for k, v in spec.items() if k not in ("email_source",)})
    if EMAIL_RE.search(blob) and not spec.get("email_source"):
        die(f"{spec['name']} has an email address with no email_source. Never guess an address.")
    if spec.get("via") and not spec.get("warm"):
        spec["warm"] = "connector-intro"
    rows = read_fact_sheet(root)
    phase = search_phase()[0]
    content = render_person_block(spec, rows, phase)
    existing = find_person_note(root, spec["name"])
    now = TODAY.isoformat()
    raw = read_raw(existing) if existing else ""
    if raw is None:
        die(f"{os.path.relpath(existing, root)} is not valid UTF-8. Save it as UTF-8, then run this again.")
    if existing and not existing.startswith(vp(root, "people")) or \
            (existing and get_block(to_lf(raw), "career") is None):
        # a note in another people folder, or one the user wrote by hand: add a block, leave the rest alone
        text = to_lf(raw)
        new = set_block(text, "career", content)
        if new is None:
            new = text.rstrip() + f"\n\n## Career outreach\n{block('career', content)}\n"
        write_text_atomic(existing, new, match_eol=True)
        print(f"updated existing note {os.path.relpath(existing, root)} (career block only)")
        return
    path = existing or os.path.join(vp(root, "people"), safe_filename(spec["name"]) + ".md")
    if existing:
        fm, body = read_note_to_rewrite(path, root)
    else:
        fm, body = {}, ""
    fm.setdefault("created", now)
    fm["updated"] = now
    fm["tags"] = ["career/research", "type/reference"]
    fm["company"] = f"[[{spec['company']}]]"
    for k in ("title", "kind", "warm", "via", "linkedin"):
        if spec.get(k):
            fm[k] = f"[[{spec[k]}]]" if k == "via" else spec[k]
    fm["source"] = spec["source"]
    fm["verify"] = bool(spec.get("verify"))
    if spec.get("email") and spec.get("email_source") and not fm.get("email"):
        fm["email"], fm["email_source"] = spec["email"], spec["email_source"]  # a sourced address; never overwritten
    for k in HUMAN_PERSON_KEYS:
        if not fm.get(k):
            fm[k] = spec.get(k) or ("drafted" if k == "outreach" and spec.get("opener") else
                                    "not-contacted" if k == "outreach" else "")
    if not body.strip():
        body = (f"# {spec['name']}\n\n## Career outreach\n{block('career', content)}\n\n"
                f"## Notes\n\n\n---\n[[{spec['company']}]] | [[Job Search Hub]]\n")
    else:
        body = set_block(body, "career", content) or body.rstrip() + f"\n\n{block('career', content)}\n"
    write_text_atomic(path, dump_frontmatter(fm, PERSON_ORDER) + body, match_eol=True)
    print(f"{'updated' if existing else 'created'} {os.path.relpath(path, root)}")


# ---------------------------------------------------------------- runs, known, status, lint

def cmd_log_run(args):
    root = vault_root(args)
    body = open(args.body_file, encoding="utf-8").read()
    if EM_DASH_RE.search(body):
        die("run log contains an em dash.")
    os.makedirs(vp(root, "runs"), exist_ok=True)
    base = f"Run, {TODAY.isoformat()} {args.mode}"
    path = os.path.join(vp(root, "runs"), base + ".md")
    n = 2
    while os.path.exists(path):
        path = os.path.join(vp(root, "runs"), f"{base} {n}.md")
        n += 1
    fm = {"created": TODAY.isoformat(), "tags": ["career/research", "type/log"], "mode": args.mode,
          "credits_spent": 0}
    write_text_atomic(path, dump_frontmatter(fm, ["created", "tags", "mode", "credits_spent"]) +
                      f"# {base}\n\n{body.strip()}\n\n---\n[[Job Search Hub]] | [[Pipeline.base|Pipeline]]\n")
    print(f"wrote {os.path.relpath(path, root)}")


def load_companies(root):
    out = []
    for path in sorted(glob.glob(os.path.join(vp(root, "companies"), "*.md"))):
        fm, body = read_note(path)
        fm["_name"] = os.path.splitext(os.path.basename(path))[0]
        fm["_path"] = path
        fm["_apps"] = parse_apps(get_block(body, "applications"))
        fm["_people"] = re.findall(r"\[\[([^\]|]+)", get_block(body, "people") or "")
        out.append(fm)
    return out


def load_people(root):
    """Career contacts: notes tagged career/research in the people folder, plus any note in a people folder
    (including the [warm.people_dirs] folders) that carries a career block written by upsert-person."""
    out, seen = [], set()
    for d in PEOPLE_DIRS:
        for path in sorted(glob.glob(os.path.join(root, d, "*.md"))):
            real = os.path.realpath(path)
            if real in seen:
                continue
            seen.add(real)
            fm, body = read_note(path)
            career = get_block(body, "career")
            if "career/research" in (fm.get("tags") or []) or career is not None:
                fm["_name"] = os.path.splitext(os.path.basename(path))[0]
                fm["_path"] = path
                fm["_career"] = career or ""
                out.append(fm)
    return out


def cmd_known(args):
    rows = load_companies(vault_root(args))
    if args.json:
        print(json.dumps([{k: v for k, v in r.items() if k != "_path"} for r in rows], indent=2, default=str))
        return
    for r in rows:
        print(f"- {r['_name']} | updated {r.get('updated','')} | status {r.get('status','')} | fit {r.get('fit','')} "
              f"| home {r.get('home_region','')}{' | seeded' if r.get('seeded') else ''}")
    print(f"{len(rows)} company notes.")


def as_date(v):
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def cmd_status(args):
    root = vault_root(args)
    comps, people = load_companies(root), load_people(root)
    active = [c for c in comps if c.get("status") not in ("closed", "parked")]
    co = [c for c in active if c.get("home_region") is True]
    phase, advice = search_phase()
    print(f"# Career pipeline, {TODAY.isoformat()}\n\nPhase: **{phase}**. {advice}\n")
    print(f"{len(comps)} companies, {len(active)} active, pipeline {HOME_NAME} share (all active notes) "
          f"{(100 * len(co) // len(active)) if active else 0}% (target {round(HOME_SHARE * 100)}%+).")
    by = {}
    for c in comps:
        by.setdefault(c.get("status") or "research", []).append(c["_name"])
    for s in COMPANY_STATUSES:
        if s in by:
            print(f"- {s}: {len(by[s])} ({', '.join(by[s][:8])}{'...' if len(by[s]) > 8 else ''})")
    print("\n## Top by fit")
    for c in sorted([c for c in active if isinstance(c.get("fit"), int)], key=lambda c: -c["fit"])[:10]:
        print(f"- {c['_name']}: {c['fit']} | {c.get('best_role','')} | {HOME_NAME if c.get('home_region') else c.get('hq','')}")
    seeded = [c["_name"] for c in active if c.get("seeded")]
    if seeded:
        print(f"\nSeeded but not researched ({len(seeded)}): {', '.join(seeded)}")
    print("\n## Due (company next_date, person next_touch, application follow_up_on; `due --days 7` looks ahead)")
    due = collect_due(comps, people, 0)
    for i in due:
        print(format_due(i))
    stale = [c for c in active if as_date(c.get("signal_date")) and (TODAY - as_date(c.get("signal_date"))).days > 60]
    if stale:
        print(f"- refresh signals (older than 60 days): {', '.join(c['_name'] for c in stale)}")
    if not due and not stale:
        print("- nothing due")
    counts = {}
    for p in people:
        counts[p.get("outreach") or "not-contacted"] = counts.get(p.get("outreach") or "not-contacted", 0) + 1
    print("\n## People\n" + (", ".join(f"{k}: {v}" for k, v in counts.items()) or "none yet"))
    if not connections_path(root):
        print("\nLinkedIn Connections.csv is not in Data/ yet, so 1st-degree warm paths are unchecked.")


def cmd_lint(args):
    root = vault_root(args)
    problems = 0
    files = glob.glob(os.path.join(vp(root, "companies"), "*.md")) + \
        glob.glob(os.path.join(vp(root, "runs"), "*.md")) + \
        [p for p in glob.glob(os.path.join(root, "**", "*.md"), recursive=True)
         if "<!-- cc:career -->" in open(p, encoding="utf-8", errors="replace").read()]
    for path in sorted(set(files)):
        text = open(path, encoding="utf-8").read()
        rel = os.path.relpath(path, root)
        if EM_DASH_RE.search(text):
            print(f"em dash: {rel}")
            problems += 1
        opens = re.findall(r"<!-- cc:([a-z]+) -->", text)
        closes = re.findall(r"<!-- /cc:([a-z]+) -->", text)
        if sorted(opens) != sorted(closes):
            print(f"broken managed markers: {rel}")
            problems += 1
        fm, _ = split_frontmatter(text)
        if fm is None:
            print(f"no frontmatter: {rel}")
            problems += 1
        if "<!-- cc:career -->" in text and "**Source:**" not in text:
            print(f"person block without a source: {rel}")
            problems += 1
    companies_dir = vp(root, "companies")
    enum_files = set(files) | set(glob.glob(os.path.join(vp(root, "people"), "*.md")))
    for path in sorted(enum_files):
        fm, _ = read_note(path)
        rel = os.path.relpath(path, root)
        status = fm.get("status")
        if os.path.dirname(path) == companies_dir and status not in ("", None) and status not in COMPANY_STATUSES:
            print(f"status '{status}' is not one of {', '.join(COMPANY_STATUSES)}: {rel}")
            problems += 1
        outreach = fm.get("outreach")
        if outreach not in ("", None) and outreach not in OUTREACH_STATUSES:
            print(f"outreach '{outreach}' is not one of {', '.join(OUTREACH_STATUSES)}: {rel}")
            problems += 1
        channel = fm.get("channel")
        if channel not in ("", None) and channel not in CHANNELS and "career/research" in (fm.get("tags") or []):
            print(f"channel '{channel}' is not one of {', '.join(CHANNELS)}: {rel}")
            problems += 1
    print(f"{len(enum_files)} files checked, {problems} problems.")
    sys.exit(1 if problems else 0)


def cmd_mark(args):
    """Record what the user did: outreach on a person, status on a company. Only on their say-so."""
    root = vault_root(args)
    day = args.date or TODAY.isoformat()
    for flag in ("date", "next_touch", "next_date"):
        v = getattr(args, flag, None)
        if v and not as_date(v):
            die(f"--{flag.replace('_', '-')} must be YYYY-MM-DD, got '{v}'.")
    for flag in ("person", "outreach", "company", "status", "next_action", "proof", "variant"):
        if LINE_BREAK_RE.search(getattr(args, flag, None) or ""):
            die(f"--{flag.replace('_', '-')} must be one line.")
    person_only = [f for f in ("outreach", "next_touch", "event", "channel", "accepted", "message", "email",
                               "replied_via", "proof", "tier", "variant") if getattr(args, f, None) not in (None, False)]
    if person_only and not args.person:
        die(f"--{person_only[0].replace('_', '-')} records something about a person: add --person \"Name\".")
    if not args.person and not (args.company and args.status):
        die("nothing to mark. Use --person \"Name\" with --outreach, --email, --accepted ..., "
            "or --company \"Name\" with --status.")
    if args.person:
        path = find_person_note(root, args.person) or die(f"no person note named {args.person}.")
        rel = os.path.relpath(path, root)
        text = read_raw(path)
        if text is None:
            die(f"{rel} is not valid UTF-8. Save it as UTF-8, then mark again.")
        fm_raw, _ = split_frontmatter(text)
        old = parse_frontmatter(fm_raw) if fm_raw is not None else {}
        fm = dict(old)
        if args.outreach and args.outreach not in OUTREACH_STATUSES:
            die(f"outreach must be one of {OUTREACH_STATUSES}")
        prev = fm.get("outreach") or "not-contacted"
        prev_met = str(fm.get("met_on") or "")
        if prev == "sent" and not fm.get("sent_on") and as_date(fm.get("last_contact")):
            fm["sent_on"] = str(fm["last_contact"])  # keep the first-touch date before last_contact moves
        if args.email == "sent" and not args.outreach and prev in ("not-contacted", "drafted"):
            args.outreach = "sent"  # the email was the first touch
            args.channel = args.channel or "email"
        if args.message == "sent" and not args.outreach and prev in ("not-contacted", "drafted"):
            args.outreach = "sent"  # a message to a 1st-degree connection was the first touch
        if args.accepted and not args.outreach and prev in ("not-contacted", "drafted"):
            args.outreach = "sent"  # they accepted a request (often a blank one): the request was the first touch
            args.channel = args.channel or "note"
        if args.outreach == "sent" and args.channel == "email" and not args.email:
            args.email = "sent"  # a cold email is the first touch and the email at once: never ask for another
        new_round = args.outreach == "sent" and prev in ("replied", "meeting", "dormant", "closed")
        if new_round:
            # a new round of outreach: every date of the old round, and its variant, moves to earlier_rounds
            old_round = ", ".join(f"{k} {fm[k]}" for k in ROUND_FIELDS if fm.get(k))
            for k in ROUND_FIELDS:
                fm.pop(k, None)
            if old_round:
                fm["earlier_rounds"] = "; ".join(x for x in (str(fm.get("earlier_rounds") or ""), old_round) if x)
        met_d = as_date(fm.get("met_on"))
        thanked_old = bool(met_d) and any(d and d >= met_d for d in (as_date(fm.get("thanked_on")),
                                                                     as_date(fm.get("email_on")), as_date(fm.get("message_on"))))
        if args.outreach == "meeting" and met_d and thanked_old and args.event != "interview":
            met = f"met_on {fm.pop('met_on')}"  # a new call is booked: the earlier, thanked call is history
            fm["earlier_rounds"] = "; ".join(x for x in (str(fm.get("earlier_rounds") or ""), met) if x)
        if args.outreach:
            fm["outreach"] = args.outreach
            if args.outreach in ("sent", "replied", "meeting"):
                fm["last_contact"] = day
            if args.outreach == "dormant" and not fm.get("dormant_on"):
                fm["dormant_on"] = day
            if args.outreach == "closed" and not fm.get("closed_on"):
                fm["closed_on"] = day  # the day a hold on their colleagues lifts
        if args.outreach == "sent" and not fm.get("sent_on"):
            fm["sent_on"] = day
        reply_now = bool(args.replied_via) or args.outreach == "replied"
        if reply_now and prev in ("dormant", "closed") and fm.get("replied_on"):
            # they went quiet and came back: the old reply belongs to the old round
            old_reply = ", ".join(f"{k} {fm.pop(k)}" for k in ("replied_on", "replied_via") if fm.get(k))
            fm["earlier_rounds"] = "; ".join(x for x in (str(fm.get("earlier_rounds") or ""), old_reply) if x)
        if reply_now:
            fm["last_reply_on"] = day  # the latest reply, for `brief` and for telling a reply check from a wait date
            fm["last_contact"] = day
        if args.outreach in ("replied", "meeting") and not fm.get("replied_on"):
            fm["replied_on"] = day
        if args.channel:
            fm["channel"] = args.channel
        if args.replied_via:
            fm["replied_via"] = args.replied_via
            fm["replied_on"] = fm.get("replied_on") or day
        if args.accepted:
            fm["accepted_on"] = day
        if args.replied_via and fm.get("outreach") in ("sent", "drafted", "not-contacted", "dormant", "closed"):
            fm["outreach"] = "replied"
            fm["last_contact"] = day
        if args.event == "interview" and not prev_met and f"met_on {day}" in str(fm.get("earlier_rounds") or ""):
            print(f"the call on {day} is already recorded in earlier_rounds: nothing changed for it.")
            args.event = None
        if args.event == "interview" and prev in ENDED and as_date(prev_met) == as_date(day):
            print(f"the call on {day} is already recorded on this {prev} thread: nothing changed for it.")
            args.event = None
        if args.event == "interview" and prev_met and not thanked_old and as_date(day) > as_date(prev_met):
            ov_now, by_now = touch_override(old)
            if ov_now and by_now == "user" and as_date(prev_met) < ov_now <= as_date(day):
                # a later call after the next one was booked (rules.md 2.3): the first call is history, and the
                # one thank-you after this call covers both
                met = f"met_on {fm.pop('met_on')} (no thank-you logged)"
                fm["earlier_rounds"] = "; ".join(x for x in (str(fm.get("earlier_rounds") or ""), met) if x)
                prev_met = ""
        if args.event == "interview":
            # a new call only when none is on the note (booking the next one with --outreach meeting moves the
            # old met_on to earlier_rounds); logging it again corrects its date and keeps its thank-you
            if not prev_met and not (as_date(fm.get("thanked_on")) and as_date(fm.get("thanked_on")) >= as_date(day)):
                fm.pop("thanked_on", None)
            fm["met_on"] = day  # the call happened: the loop shows the thank-you, then a check-in
            fm["last_contact"] = day
            if fm.get("outreach") != "meeting" and args.outreach != "closed":
                fm["outreach"] = "meeting"
                fm["replied_on"] = fm.get("replied_on") or day
        if fm.get("outreach") in ("replied", "meeting") and (fm.get("dormant_on") or fm.get("closed_on")):
            # a reply after `stale --apply` or a close: the person is back, and that date belongs to the old round
            dormant = ", ".join(f"{k} {fm.pop(k)}" for k in ("dormant_on", "closed_on") if fm.get(k))
            fm["earlier_rounds"] = "; ".join(x for x in (str(fm.get("earlier_rounds") or ""), dormant) if x)
        if args.proof:
            fm["proof"] = args.proof
        if args.tier is not None:
            fm["tier"] = args.tier
        if args.variant:
            if fm.get("variant") and fm["variant"] != args.variant and args.outreach != "sent":
                print(f"variant {fm['variant']} kept: --variant tags the first-touch send of a round.")
            else:
                fm["variant"] = args.variant
        after_reply = prev in ("replied", "meeting") and fm.get("outreach") in ("replied", "meeting") and \
            (args.email in ("sent", "followup") or args.message == "sent")
        if args.email == "drafted":
            fm["email_drafted"] = day
        elif after_reply:
            # a reply in their thread (a thank-you after the call): the cold round's email and message dates stay
            fm["last_contact"] = day
            met = as_date(fm.get("met_on"))
            if met and as_date(day) >= met:
                fm["thanked_on"] = day
        elif args.email == "sent":
            fm["email_on"] = day
            fm["last_contact"] = day
        elif args.email == "followup":
            fm["email_followup_on"] = day
            fm["last_contact"] = day
        if args.message == "sent" and not after_reply:
            fm["message_on"] = day
            fm["last_contact"] = day
        reply_logged = bool(args.replied_via) or args.outreach == "replied"
        pname = os.path.splitext(os.path.basename(path))[0]  # the note's own name, whatever case --person used
        if args.next_touch:
            fm["next_touch"], fm["next_touch_by"] = args.next_touch, "user"
            rep = last_reply(fm)
            if rep and as_date(args.next_touch) < rep:
                print(f"WARN  next touch is before the reply date ({rep.isoformat()}); pass --date <reply day> if "
                      "the reply came earlier.")
        else:
            ov, by = touch_override(fm)
            # a date is served when its moment came: a new round; a new call (the booked date was for it, whether
            # it was held early or late; the same call logged again keeps a check-in set after it); a reply after
            # the date passed (it restarts the 7-day check)
            served = ov and (new_round or (args.event == "interview" and not prev_met) or ov < max(as_date(day), TODAY)
                             or (reply_logged and fm.get("outreach") in ("replied", "meeting") and ov <= as_date(day))
                             or (fm.get("outreach") == "replied" and (args.email in ("sent", "followup")
                                                                       or args.message == "sent")
                                 and ov <= as_date(day)))  # the nudge on the date set for them
            if served:  # the date came (the booked call happened, a new reply restarts the clock, a new round)
                fm.pop("next_touch", None)
                fm.pop("next_touch_by", None)
            elif ov and not fm.get("next_touch_by"):
                fm["next_touch_by"] = by  # an older note's own date: say so, so no later mark replaces it
            if not touch_override(fm)[0]:
                # the cadence's date: the same rule loop, due and brief use (person_step), written for reading
                me = dict(fm, _name=pname, _path=path, _career="")
                comps = load_companies(root)
                others = [q for q in load_people(root) if os.path.realpath(q["_path"]) != os.path.realpath(path)]
                r = person_step(me, pipeline_context(comps, others + [me]))
                if r and r["due"]:
                    fm["next_touch"], fm["next_touch_by"] = r["due"].isoformat(), "cadence"
                elif "next_touch" in fm:
                    fm.pop("next_touch", None)  # no step with a date (closed, a call with no date, a live loop)
                    fm.pop("next_touch_by", None)
        fm["updated"] = TODAY.isoformat()
        changed = {k: v for k, v in fm.items() if k not in old or old[k] != v}
        why = update_note(path, changed, [k for k in old if k not in fm], create=True)
        if why:
            die(f"left {rel} alone: {why}. Fix that key by hand, then mark again.")
        print(f"marked {rel}: outreach {fm.get('outreach')}, last_contact "
              f"{fm.get('last_contact','')}, next_touch {fm.get('next_touch','')}")
        company = args.company or company_name(fm.get("company", ""))
        met = args.event == "interview"
        # a call date logged with --next-touch on a booked call (no call held yet) moves the company's "Call with"
        call_date = fm.get("next_touch") if fm.get("next_touch_by") == "user" else ""
        logs_call_date = bool(args.next_touch) and fm.get("outreach") == "meeting" and not fm.get("met_on")
        if (args.outreach in ("sent", "meeting") or met or logs_call_date) and company \
                and os.path.exists(company_path(root, company)) and not args.status:
            args.status = "contacted" if args.outreach == "sent" else "talking"  # a call, booked or held, is live
            args.company = company
            args.only_if_earlier = True
            if args.next_action is None and args.next_date is None:
                cfm = parse_frontmatter(split_frontmatter(read_raw(company_path(root, company)) or "")[0] or "")
                cur_action = str(cfm.get("next_action") or "")
                call_with = f"Call with {pname}"
                if args.outreach == "meeting" and not met and cur_action.startswith("Follow up on the "):
                    args.next_action = call_with  # replaces the one `applied` set
                    args.next_date = call_date
                elif (args.outreach == "meeting" or logs_call_date) and not met and \
                        cur_action.casefold() == call_with.casefold():
                    args.next_date = call_date  # the call moved (or its date is logged now): its date follows
                elif met and cur_action.casefold() == call_with.casefold():
                    args.next_action, args.next_date = "", ""  # the call happened: the person's loop has the rest
        if args.outreach in ("closed", "dormant") and company and not args.status \
                and os.path.exists(company_path(root, company)):
            cpath = company_path(root, company)
            cfm = parse_frontmatter(split_frontmatter(read_raw(cpath) or "")[0] or "")
            if str(cfm.get("next_action") or "").casefold() == f"Call with {pname}".casefold():
                why = update_note(cpath, {"next_action": "", "next_date": "", "updated": TODAY.isoformat()}, [])
                print(f"left the company note alone: {why}" if why else
                      f"cleared 'Call with {pname}' on {os.path.relpath(cpath, root)}: the thread is {args.outreach}")
    if args.company and args.status:
        path = company_path(root, args.company)
        if not os.path.exists(path):
            die(f"no company note for {args.company}.")
        rel = os.path.relpath(path, root)
        text = read_raw(path)
        if text is None:
            die(f"{rel} is not valid UTF-8. Save it as UTF-8, then mark again.")
        fm_raw, _ = split_frontmatter(text)
        fm = parse_frontmatter(fm_raw) if fm_raw is not None else {}
        if args.status not in COMPANY_STATUSES:
            die(f"status must be one of {COMPANY_STATUSES}")
        cur = fm.get("status") or "research"
        keep_status = getattr(args, "only_if_earlier", False) and \
            STATUS_RANK.get(cur, len(STATUS_RANK)) >= STATUS_RANK[args.status]
        if keep_status and args.next_action is None and args.next_date is None:
            return
        changed = {"updated": TODAY.isoformat()} if keep_status else {"status": args.status, "updated": TODAY.isoformat()}
        if args.next_action is not None:
            changed["next_action"] = args.next_action
        if args.next_date is not None:
            changed["next_date"] = args.next_date

        def add_log(body):
            log = (get_block(body, "log") or "").rstrip() + f"\n- {day}: status {cur} -> {args.status}"
            return set_block(body, "log", log.strip()) or body

        why = update_note(path, changed, create=True, body_fn=None if keep_status else add_log)
        if why:
            die(f"left {rel} alone: {why}. Fix that key by hand, then mark again.")
        print(f"marked {rel}: " + (f"status {cur} (kept), next action updated" if keep_status else
                                   f"status {cur} -> {args.status}"))


# ---------------------------------------------------------------- applications, due, tracker import

APP_COLS = ["role", "applied", "resume", "referral", "follow_up_on", "url"]
APP_HEADER = "| Role | Applied | Resume | Referral | Follow up | Link |\n|---|---|---|---|---|---|"
STATUS_RANK = {s: i for i, s in enumerate(COMPANY_STATUSES)}


def parse_apps(md):
    out = []
    for line in (md or "").splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != len(APP_COLS) or cells[0] == "Role" or all(re.fullmatch(r":?-+:?", c) for c in cells):
            continue
        out.append({k: ("" if v == "-" else v) for k, v in zip(APP_COLS, cells)})
    return out


def render_apps(apps):
    lines = [APP_HEADER]
    for a in apps:
        lines.append("| " + " | ".join((str(a.get(k) or "").replace("|", "/") or "-") for k in APP_COLS) + " |")
    return "\n".join(lines)


def find_company_note(root, name):
    p = company_path(root, name)
    if os.path.exists(p):
        return p
    want = norm_company(name)
    for path in sorted(glob.glob(os.path.join(vp(root, "companies"), "*.md"))):
        if want and norm_company(os.path.splitext(os.path.basename(path))[0]) == want:
            return path
    return None


def insert_section(body, heading, content, before=("## Log", "## Notes")):
    """Put a new '## heading' plus its cc block before the first of `before` headings, else at the end."""
    section = f"## {heading}\n{content}\n\n"
    for h in before:
        m = re.search(rf"^{re.escape(h)}\s*$", body, re.M)
        if m:
            return body[:m.start()] + section + body[m.start():]
    return body.rstrip() + "\n\n" + section


def cmd_applied(args):
    """Record an application the user submitted. Idempotent; never moves a company status backward."""
    root = vault_root(args)
    role = args.role.strip()
    validate_no_dashes([role, args.company, args.resume, args.referral], "applied arguments")
    day = args.date or TODAY.isoformat()
    if not as_date(day):
        die(f"--date must be YYYY-MM-DD, got '{day}'.")
    path = find_company_note(root, args.company)
    if not path:
        path = upsert_company(root, {"name": args.company, "seeded": True,
                                     "log": "created by cc.py applied (stub, not researched yet)"})
    fm, body = read_note_to_rewrite(path, root)
    rel = os.path.relpath(path, root)
    apps = parse_apps(get_block(body, "applications"))
    follow = cadence_date("application", day)
    new_rows, filled = [], False
    for url in dict.fromkeys([args.url.strip()] + [u.strip() for u in args.also_url if u.strip()]):
        old = next((a for a in apps if a["role"].lower() == role.lower() and a["url"] == url), None)
        if old:
            for k, v in (("resume", args.resume), ("referral", args.referral)):
                if v and not old[k]:
                    old[k], filled = v, True
            continue
        row = {"role": role, "applied": day, "resume": args.resume, "referral": args.referral,
               "follow_up_on": follow, "url": url}
        apps.append(row)
        new_rows.append(row)
    if not new_rows and not filled:
        print(f"already recorded in {rel}: {role}. Nothing changed.")
        return
    cur = fm.get("status") or "research"
    log = (get_block(body, "log") or "").rstrip()
    lines = []
    if new_rows:
        rank = STATUS_RANK.get(cur)
        if rank is None:
            print(f"warn: status '{cur}' is not a known value; left as is.", file=sys.stderr)
        elif rank < STATUS_RANK["applied"]:
            fm["status"] = "applied"
            lines.append(f"- {day}: status {cur} -> applied")
        if rank is not None and rank <= STATUS_RANK["applied"]:
            fm["next_action"] = f"Follow up on the {role} application, naming the req"
            fm["next_date"] = follow
        entry = f"applied: {role}" + (f" ({args.resume})" if args.resume else "")
        if len(new_rows) > 1:
            entry += f", {len(new_rows)} locations"
        if entry not in log:
            lines.append(f"- {day}: {entry}")
    fm["updated"] = TODAY.isoformat()
    table = render_apps(apps)
    body = set_block(body, "applications", table) or insert_section(body, "Applications", block("applications", table))
    if lines:
        body = set_block(body, "log", (log + "\n" + "\n".join(lines)).strip()) or \
            body.rstrip() + f"\n\n{block('log', chr(10).join(lines))}\n"
    write_text_atomic(path, dump_frontmatter(fm, COMPANY_ORDER) + body, match_eol=True)
    moved = f"status {cur} -> {fm.get('status')}" if fm.get("status") != cur else f"status stays {cur}"
    print(f"applied {rel}: {role}, {len(new_rows)} new location(s){', filled blanks' if filled else ''}; "
          f"{moved}; follow up on {follow}")


LOOP_FLAGS = ("EMAIL DUE", "NOTE FIRST", "MESSAGE DUE", "FOLLOW-UP DUE", "THANK-YOU DUE")


def collect_due(comps, people, days):
    """Everything dated on or before today + days, from pipeline(): each person's step (once, on loop's date),
    each company's own dates and applications, and anyone with no step but a date the user set."""
    cutoff = TODAY + dt.timedelta(days=days)
    rows, items = pipeline(comps, people)
    in_rows = set()
    for r in rows:
        if not r.get("path"):
            continue  # company rows: their items came from company_items
        in_rows.add(os.path.realpath(r["path"]))
        if r["step"] in ENDED or not r["due"]:
            continue  # no date: a hold with no end, a live interview loop, or a thread waiting on a check-in date
        items.append({"date": r["due"], "kind": "person", "name": r["person"], "company": r["company"],
                      "what": (f"{r['flag']}: " if r["flag"] else "") + r["step"], "keep": r.get("keep", False)})
    for p in people:  # someone with no step (drafted, no application) but a date the user set
        ov, _ = touch_override(p)
        if ov and os.path.realpath(p.get("_path") or "") not in in_rows and (p.get("outreach") or "") not in ENDED:
            items.append({"date": ov, "kind": "person", "name": p["_name"], "company": person_company(p),
                          "what": f"the date set for them (outreach {p.get('outreach') or 'not-contacted'})"})
    # a company's "Call with X" on the day X's own row shows the same call: list it once, on the person
    person_days = {(i["name"].casefold(), i["date"]) for i in items if i["kind"] == "person"}
    items = [i for i in items if not (i["kind"] == "company" and i["what"].casefold().startswith("call with ")
                                      and (i["what"][10:].strip().casefold(), i["date"]) in person_days)]
    items = [i for i in items if i["date"] <= cutoff]
    items.sort(key=lambda i: (i["date"], i["kind"], i["name"]))
    return items


def format_due(i):
    late = (TODAY - i["date"]).days
    when = (f"{late} day{'s' * (late != 1)} overdue" if late > 0 else
            "today" if late == 0 else f"in {-late} day{'s' * (late != -1)}")
    return f"- {i['date'].isoformat()} ({when}) | {i['kind']} | {i['name']} | {i['what']}"


STALE_DAYS = 7
LIVE_STATUSES = ("talking", "interviewing", "offer")
DORMANT_HOLD = ("applied",) + LIVE_STATUSES  # people at these companies are never folded away or marked dormant


def companies_by_key(comps):
    """norm_company key -> the company notes with that key (two when names collide: Nova Systems, Nova Labs)."""
    groups = {}
    for c in comps:
        k = norm_company(c["_name"])
        if k:
            groups.setdefault(k, []).append(c)
    return groups


def company_for(name, by_key):
    """The company note for a name or link ('Acme', '[[Companies/Acme Inc]]'), or None. Never matches on an
    empty name. When two notes share a key, only the exact note name matches."""
    k = norm_company(name)
    group = by_key.get(k) if k else None
    if not group:
        return None
    if len(group) == 1:
        return None if descriptors_clash(name, group[0]["_name"]) else group[0]
    want = unicodedata.normalize("NFC", company_name(name)).casefold()
    return next((c for c in group if unicodedata.normalize("NFC", c["_name"]).casefold() == want), None)


def company_identity(p, by_key):
    """Which company a person is at, for holds and coverage: the company note it resolves to, else the exact name
    (case and spacing ignored, suffixes kept, so Nova Labs and Nova Systems stay apart), else None."""
    c = company_for(person_company(p), by_key)
    if c:
        return ("note", c["_name"])
    name = " ".join(unicodedata.normalize("NFC", company_name(person_company(p) or "")).split()).casefold()
    return ("name", name) if name else None


def is_live(c):
    return bool(c) and (c.get("status") in LIVE_STATUSES or c.get("focus") is True)


def is_held(c):
    return bool(c) and (c.get("status") in DORMANT_HOLD or c.get("focus") is True)


def keeps_warm(p):
    """Replied (outreach replied or meeting, or a replied_on date) and not closed or dormant by choice."""
    return is_replied(p) and (p.get("outreach") or "") not in ("closed", "dormant")


def fold_due(items, comps, people):
    """Split due items into (keep, stale). Only plain items fold, and only when more than STALE_DAYS overdue: a
    person with outreach sent who has not replied and whose company is not held (so `stale` can reach them),
    or a company note's own next_date at a company that is not held. Loop items (EMAIL DUE, NOTE FIRST) and
    application follow-ups never fold."""
    by_key = companies_by_key(comps)
    by_person = {p["_name"]: p for p in people}
    keep, stale = [], []
    for i in items:
        fold = False
        if (TODAY - i["date"]).days > STALE_DAYS:
            c = company_for(i.get("company"), by_key)
            if i["kind"] == "person" and not i.get("keep"):
                p = by_person.get(i["name"]) or {}
                fold = p.get("outreach") == "sent" and not is_replied(p) and not is_held(c)
            elif i["kind"] == "company":
                fold = not is_held(c)
        (stale if fold else keep).append(i)
    return keep, stale


def rank_due(items, comps, people):
    """Order for 'do next': live loops, then replies, then applications, then everything else; oldest first."""
    by_key = companies_by_key(comps)
    by_person = {p["_name"]: p for p in people}

    def tier(i):
        if is_live(company_for(i.get("company"), by_key)):
            return 0
        if i["kind"] in ("person", "loop") and keeps_warm(by_person.get(i["name"]) or {}):
            return 1
        if i["kind"] == "application":
            return 2
        return 3
    return sorted(items, key=lambda i: (tier(i), i["date"], i["name"]))


def print_stale_line(stale):
    if stale:
        print(f"- stale: {len(stale)} items more than {STALE_DAYS} days overdue (not a live loop or a reply). "
              "`cc.py due --all` lists them; `cc.py stale` marks people dormant.")


def cmd_due(args):
    if args.days < 0:
        die("--days must be 0 or more.")
    root = vault_root(args)
    comps, people = load_companies(root), load_people(root)
    items = collect_due(comps, people, args.days)
    if args.json:
        print(json.dumps([dict(i, date=i["date"].isoformat()) for i in items], indent=2))
        return
    keep, stale = (items, []) if args.all else fold_due(items, comps, people)
    cutoff = TODAY + dt.timedelta(days=args.days)
    print(f"# Due by {cutoff.isoformat()} ({'today or overdue' if args.days == 0 else f'next {args.days} days'}):"
          f" {len(keep)} items")
    for i in keep:
        print(format_due(i))
    print_stale_line(stale)


def cmd_brief(args):
    """One screen to start a session: live loops, replies, ranked next steps, pipeline line."""
    if args.limit < 1:
        die("--limit must be 1 or more.")
    if args.days < 0:
        die("--days must be 0 or more.")
    root = vault_root(args)
    comps, people = load_companies(root), load_people(root)
    phase, _ = search_phase()
    active = [c for c in comps if c.get("status") not in ("closed", "parked")]
    home = [c for c in active if c.get("home_region") is True]
    print(f"# Brief, {TODAY.isoformat()} (phase: {phase})\n")
    print("## Live loops")
    loops = [c for c in comps if is_live(c)]
    loops.sort(key=lambda c: (as_date(c.get("next_date")) or dt.date.max, c["_name"]))
    for c in loops:
        nd = as_date(c.get("next_date"))
        tag = c.get("status") or "research"
        tag += ", focus" if c.get("focus") is True else ""
        print(f"- {c['_name']} ({tag}): {c.get('next_action') or 'no next action set'}"
              + (f" | {nd.isoformat()}" if nd else ""))
    if not loops:
        print("- none")
    print("\n## Replied: keep warm")
    rep_people = [p for p in people if keeps_warm(p)]
    row_due = {os.path.realpath(r["path"]): r["due"] for r in loop_rows(comps, people) if r.get("path")}
    rep_people.sort(key=lambda p: (row_due.get(os.path.realpath(p["_path"])) or dt.date.max, p["_name"]))
    for p in rep_people[:args.limit]:
        nt = row_due.get(os.path.realpath(p["_path"]))
        print(f"- {p['_name']} ({person_company(p) or '?'}), {p.get('outreach')}, last contact "
              f"{p.get('last_contact') or '-'}" + (f", next touch {nt.isoformat()}" if nt else ""))
    if len(rep_people) > args.limit:
        print(f"- ...and {len(rep_people) - args.limit} more")
    if not rep_people:
        print("- none")
    print(f"\n## Do next (due within {args.days} days, ranked)")
    fresh = [p for p in people if p.get("outreach") in ("replied", "meeting") and as_date(p.get("last_reply_on") or
             p.get("replied_on")) and 0 <= (TODAY - last_reply(p)).days <= 1]
    for p in sorted(fresh, key=lambda p: p["_name"]):
        ov, rep_on = touch_override(p)[0], last_reply(p)
        then = f"then check back on {ov.isoformat()}, the date set" if ov and ov > rep_on else "then book the call"
        print(f"- {rep_on.isoformat()} | reply | {p['_name']} | {person_company(p) or '?'} replied: answer now in one or "
              f"two short lines, {then}")
    keep, stale = fold_due(collect_due(comps, people, args.days), comps, people)
    ranked = rank_due(keep, comps, people)
    for i in ranked[:args.limit]:
        print(format_due(i))
    if len(ranked) > args.limit:
        print(f"- ...and {len(ranked) - args.limit} more (`cc.py due`)")
    if not ranked:
        print("- nothing due")
    print_stale_line(stale)
    by = {}
    for c in comps:
        by[c.get("status") or "research"] = by.get(c.get("status") or "research", 0) + 1
    line = ", ".join(f"{s} {by[s]}" for s in COMPANY_STATUSES if s in by) or "no company notes yet"
    if HOME_NAME != "home region" and HOME_SHARE > 0:
        line += f" | {HOME_NAME} {(100 * len(home) // len(active)) if active else 0}% of active"
    print("\n## Pipeline\n" + line)


DORMANT_DAYS = 21


def last_touch(p):
    ds = [as_date(p.get(k)) for k in ("last_contact", "sent_on", "email_on", "email_followup_on", "message_on",
                                      "accepted_on", "replied_on")]
    ds = [d for d in ds if d]
    return max(ds) if ds else None


def stale_people(comps, people, days=DORMANT_DAYS):
    """People with outreach sent, no reply and no touch in `days` days. Held back: anyone who replied (a
    replied_on date counts), anyone at a company that is talking, interviewing or has an offer, a `focus: true`
    company, anyone with no dated touch, and anyone whose next_touch is today or later (a date they gave you
    counts: respect their timeline). At an applied company a person's own thread can end; the application stays
    on the company note."""
    by_key = companies_by_key(comps)
    cut = TODAY - dt.timedelta(days=days)
    ctx = pipeline_context(comps, people)
    out = []
    for p in people:
        if p.get("outreach") != "sent" or is_replied(p):
            continue
        open_, future, lifted = holders_for(p, ctx)
        if open_ or future or (lifted and (TODAY - lifted).days < days):
            continue  # held for a colleague, or the hold lifted too recently to call the thread stale
        lt = last_touch(p)
        if not lt or lt > cut:
            continue
        if is_live(company_for(person_company(p), by_key)):
            continue
        r = person_step(p, ctx)
        if r and r["due"] and r["due"] >= TODAY:
            continue
        out.append((p, lt))
    return sorted(out, key=lambda x: (x[1], x[0]["_name"]))


def apply_updates(root, items, label):
    """Write each (note, changes) with update_note. Prints what was written and what was skipped, and exits 1
    when anything was skipped. A write error midway names the notes already written, then stops."""
    written, skipped = [], []
    for p, changes in items:
        rel = os.path.relpath(p["_path"], root)
        try:
            why = update_note(p["_path"], changes)
        except OSError as e:
            print(f"# {label}: already written: {', '.join(written) or 'none'}")
            die(f"could not write {rel}: {e}. The notes listed above were written; the rest were not.", code=1)
        if why:
            print(f"WARN  skipped {rel}: {why}.")
            skipped.append(rel)
        else:
            written.append(rel)
    print(f"# {label}: wrote {len(written)}, skipped {len(skipped)}")
    if skipped:
        sys.exit(1)


def cmd_stale(args):
    """List (default) or, with --apply, mark dormant everyone stale_people() returns. Edits only the outreach,
    dormant_on, updated (and a missing sent_on) lines of each note."""
    if args.days < 1:
        die("--days must be 1 or more.")
    root = vault_root(args)
    comps, people = load_companies(root), load_people(root)
    rows = stale_people(comps, people, args.days)
    if args.person:
        want = {os.path.realpath(find_person_note(root, n) or die(f"no person note named {n}.")) for n in args.person}
        listed = {os.path.realpath(p["_path"]) for p, _ in rows}
        for n in args.person:
            if os.path.realpath(find_person_note(root, n)) not in listed:
                print(f"- {n}: not stale (a reply, a hold, a live company, or a touch or date in the last {args.days} days)")
        rows = [(p, lt) for p, lt in rows if os.path.realpath(p["_path"]) in want]
    verb = "to mark dormant" if args.apply else "would mark dormant (dry run; --apply to write)"
    print(f"# {len(rows)} people {verb}: outreach sent, no reply, no touch in {args.days}+ days")
    for p, lt in rows:
        print(f"- {p['_name']} | {person_company(p) or '-'} | last touch {lt.isoformat()}")
    if not args.apply:
        return
    items = []
    for p, _ in rows:
        changes = {"outreach": "dormant", "dormant_on": TODAY.isoformat(), "updated": TODAY.isoformat()}
        if not p.get("sent_on") and as_date(p.get("last_contact")):
            changes["sent_on"] = str(p["last_contact"])[:10]  # keeps the person dated in metrics
        items.append((p, changes))
    apply_updates(root, items, "stale")


DEGREE_RANK = {"": 0, "pending": 1, "1st": 2}


def li_slug(url):
    m = re.search(r"linkedin\.com/in/([^/?#\s]+)", str(url or ""))
    return m.group(1).lower().rstrip("/") if m else ""


REACH_HEADER = "name\temail\tlinkedin_degree\tsource\n"


def reach_key(name):
    """Comparable form of a name in any script: NFKC, casefolded, punctuation dropped. Parentheticals stay, so
    'Jane Doe (Acme)' and 'Jane Doe (Globex)' never compare equal. May be empty: never match on that."""
    return " ".join(re.findall(r"[^\W_]+", fold_accents(name)))


def same_name(a, b):
    return unicodedata.normalize("NFC", str(a).strip()) == unicodedata.normalize("NFC", str(b).strip())


def reach_rows(root):
    """Rows of Data/reach.tsv (kept by hand: name, email, linkedin_degree, source), each with its line number.
    Refuses a guessed or malformed address, a multi-line value and an em dash, naming the line."""
    sheet = os.path.join(vp(root, "data"), "reach.tsv")
    if not os.path.exists(sheet):
        return []
    rows = []
    with open(sheet, encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        header = next(reader, None)
        if not header:
            return []
        cols = [norm_header(h) for h in header]
        if "name" not in cols:
            die(f"reach.tsv has no name column (header: {', '.join(h.strip() for h in header)}). The first line "
                "must be: name, email, linkedin_degree, source, separated by tabs.")
        for rec in reader:
            n = reader.line_num
            row = {c: (rec[i] if i < len(rec) else "") for i, c in enumerate(cols)}
            name, email = row.get("name", "").strip(), row.get("email", "").strip()
            degree, source = row.get("linkedin_degree", "").strip(), row.get("source", "").strip()
            if not name:
                continue
            for field, value in (("name", name), ("email", email), ("source", source)):
                if LINE_BREAK_RE.search(value):
                    die(f"reach.tsv line {n}: the {field} for {name.splitlines()[0]} must be one line.")
                if EM_DASH_RE.search(value):
                    die(f"reach.tsv line {n}: the {field} for {name} has an em dash. Use a comma or a period.")
            if email and not EMAIL_RE.fullmatch(email):
                die(f"reach.tsv line {n}: '{email}' for {name} is not an email address.")
            if email and not source:
                die(f"reach.tsv line {n}: {name}'s email has no source. Say where it was published or who gave "
                    "it to you; never a guessed address.")
            if degree not in DEGREE_RANK:
                die(f"reach.tsv line {n}: linkedin_degree must be 1st, pending or empty, got '{degree}'.")
            rows.append({"name": name, "key": reach_key(name), "email": email, "degree": degree,
                         "source": source, "line": n})
    return rows


def cmd_reach(args):
    """Fill email, email_source, linkedin_degree, degree_source on People notes. Dry run unless --apply.
    A row matches the note with exactly its name first, else the one note with the same normalized name; an
    empty normalized name never matches. Anything ambiguous (a row that fits two notes, two rows that fit one
    note, two connections that fit one note) is reported and left alone. Never replaces an email already on a
    note; a degree only moves up (pending -> 1st). Writes only those lines."""
    root = vault_root(args)
    rows, people, conns = reach_rows(root), load_people(root), load_connections(root)
    notes = []
    for p in people:
        notes.append((p, reach_key(p["_name"])))
    ambiguous, unmatched, rows_for = [], [], {}
    for r in rows:
        exact = [p for p, _ in notes if same_name(p["_name"], r["name"])]
        cands = exact or [p for p, k in notes if r["key"] and k == r["key"]]
        if len(cands) > 1:
            ambiguous.append(f"reach.tsv line {r['line']} ({r['name']}) fits {len(cands)} People notes: "
                             + ", ".join(p["_name"] for p in cands))
        elif cands:
            rows_for.setdefault(cands[0]["_path"], []).append(r)
        else:
            unmatched.append(r["name"] if r["key"] else f"{r['name']} (line {r['line']}: no letters to match on)")
    slugs = {li_slug(c.get("URL")) for c in conns if li_slug(c.get("URL"))}
    conn_keys = [(i, reach_key(f"{c.get('First Name', '')} {c.get('Last Name', '')}"), c) for i, c in enumerate(conns)]
    conn_hits, notes_for_conn = {}, {}
    for p, k in notes:
        if li_slug(p.get("linkedin")) in slugs:
            conn_hits[p["_path"]] = ("Connections.csv (profile URL match)", None)
            continue
        hits = [(i, c) for i, ck, c in conn_keys if k and ck == k and person_company(p)
                and company_matches(person_company(p), c.get("Company", ""))]
        if len(hits) > 1:
            ambiguous.append(f"{p['_name']}: {len(hits)} connections with this name at {person_company(p)}; "
                             "degree left alone")
            conn_hits[p["_path"]] = None
        elif hits:
            i, c = hits[0]
            conn_hits[p["_path"]] = (f"Connections.csv (name and company {c.get('Company', '')})", i)
            notes_for_conn.setdefault(i, []).append(p)
    for i, ps in notes_for_conn.items():
        if len(ps) > 1:
            ambiguous.append(f"one connection fits {len(ps)} People notes: " + ", ".join(p["_name"] for p in ps)
                             + "; degree left alone")
            for p in ps:
                conn_hits[p["_path"]] = None
    changes, conflicts = [], []
    for p, _ in notes:
        rs = rows_for.get(p["_path"], [])
        emails = {}
        for r in rs:
            if r["email"]:
                emails.setdefault(r["email"].lower(), r)
        if len(emails) > 1:
            ambiguous.append(f"{p['_name']}: reach.tsv lines {', '.join(str(r['line']) for r in rs)} give "
                             f"different emails ({', '.join(r['email'] for r in emails.values())}); left alone")
            continue
        f = {}
        if emails:  # rows for one person merge: the email from the row that has one, the highest degree
            r = next(iter(emails.values()))
            f["email"], f["email_source"] = r["email"], f"reach.tsv: {r['source']}"
        best = max((r for r in rs if r["degree"]), key=lambda r: DEGREE_RANK[r["degree"]], default=None)
        if best:
            f["linkedin_degree"] = best["degree"]
            f["degree_source"] = f"reach.tsv: {best['source'] or 'no source given'}"
        hit = conn_hits.get(p["_path"])
        if hit and DEGREE_RANK.get(f.get("linkedin_degree", ""), 0) < 2:
            f["linkedin_degree"], f["degree_source"] = "1st", hit[0]
        new = {}
        if f.get("email"):
            cur = str(p.get("email") or "").strip()
            if not cur:
                new["email"], new["email_source"] = f["email"], f["email_source"]
            elif cur.lower() != f["email"].lower():
                conflicts.append(f"{p['_name']}: note has {cur}, reach.tsv has {f['email']} ({f['email_source']})")
        if DEGREE_RANK.get(f.get("linkedin_degree", ""), 0) > DEGREE_RANK.get(str(p.get("linkedin_degree") or ""), 0):
            new["linkedin_degree"], new["degree_source"] = f["linkedin_degree"], f["degree_source"]
        if new:
            changes.append((p, new))
    verb = "to update" if args.apply else "would update (dry run; --apply to write)"
    print(f"# reach: {len(changes)} People notes {verb}")
    for p, new in changes:
        print(f"- {p['_name']}: " + ", ".join(f"{k} {v}" for k, v in new.items() if not k.endswith("source")))
    for a in ambiguous:
        print(f"! ambiguous, nothing written: {a}")
    for c in conflicts:
        print(f"! conflict, left alone: {c}")
    if unmatched:
        print(f"# no People note for {len(unmatched)} names in reach.tsv: " + ", ".join(unmatched))
    if not args.apply:
        return
    apply_updates(root, [(p, dict(new, updated=TODAY.isoformat())) for p, new in changes], "reach")


# ---------------------------------------------------------------- the apply loop: touch, apply, email, measure

LIVE_OUTREACH = ("sent", "replied", "meeting", "dormant", "closed")
MEETING_STEP = ("meeting booked: prep for the call (log its date with --next-touch); after it, --event interview "
                "for the thank-you")


def is_replied(p):
    return (p.get("outreach") or "") in ("replied", "meeting") or bool(as_date(p.get("replied_on")))


def last_reply(p):
    """The latest reply date: last_reply_on (set on every logged reply), else replied_on."""
    ds = [d for d in (as_date(p.get("last_reply_on")), as_date(p.get("replied_on"))) if d]
    return max(ds) if ds else None


def first_touch_date(p):
    """When the current round of outreach went out. last_contact counts only while outreach is still `sent`:
    after a reply or a meeting it holds that later date instead."""
    return as_date(p.get("sent_on")) or (as_date(p.get("last_contact")) if p.get("outreach") == "sent" else None)


def proof_patterns():
    """(tag, regex) pairs from the config's [[proofs]] tables, used to tag which proof point a sent draft used."""
    out = []
    for p in (CFG or {}).get("proofs") or []:
        tag, pat = str(p.get("tag") or "").strip(), str(p.get("pattern") or "")
        if tag and pat:
            try:
                out.append((tag, re.compile(pat, re.I)))
            except re.error as e:
                die(f"[[proofs]] tag '{tag}': bad pattern ({e}). Fix the regex in {config_path()}.")
    return out


def sent_text(p):
    """The draft that most likely went out: the one matching the channel (note, message or email), else the
    message, else the note. Multi-paragraph drafts are read in full."""
    blk = p.get("_career") or ""

    def draft(label):
        m = re.search(r"\*\*" + label + r"\*\*[^\n]*\n\n((?:> ?[^\n]*(?:\n|$))+)", blk)
        return re.sub(r"^> ?", "", m.group(1), flags=re.M).strip() if m else ""

    note, msg, email = draft("LinkedIn connection note"), draft("LinkedIn message"), draft("Email")
    if p.get("replied_via") == "email" and email:
        return email  # the reply came to the email: that is the draft that worked
    first = {"note": note, "email": email}.get(p.get("channel") or "", "")
    return first or msg or note or email


def all_drafts(p):
    """The saved drafts that went out (the note on a note touch, the message once message_on is set, the email
    once email_on is set), for the proof: a note has no room for one, so the email's proof often counts."""
    blk = p.get("_career") or ""
    went = {"LinkedIn connection note": p.get("channel") in ("note", None, ""),
            "LinkedIn message": bool(as_date(p.get("message_on"))) or p.get("channel") == "inmail",
            "Email": bool(as_date(p.get("email_on"))) or p.get("replied_via") == "email"}
    return "\n".join(re.sub(r"^> ?", "", m.group(2), flags=re.M) for m in
                     re.finditer(r"\*\*(LinkedIn connection note|LinkedIn message|Email)\*\*[^\n]*\n\n((?:> ?[^\n]*(?:\n|$))+)", blk)
                     if went.get(m.group(1)))


def infer_proof(text):
    hits = [(m.start(), tag) for tag, rx in proof_patterns() for m in [rx.search(text)] if m]
    return min(hits)[1] if hits else "none"


def infer_style(text):
    """The opening move of a sent draft, guessed from its first sentence: question, reason, shared-link,
    observation, or old-frame (a retired template frame). Tag sends with --variant for an exact comparison."""
    _, sents, ask_i = draft_parts(text)
    if not sents or ask_i == 0:
        return "ask-only"
    first = sents[0].lower().replace("’", "'")
    if any(has(first, p) for p in OLD_FRAMES + burned_phrases()):
        return "old-frame"
    if first.endswith("?"):
        return "question"
    if re.search(r"\b(?:i'm|i am) writing\b|\breaching out\b|\bthe reason i\b", first):
        return "reason"
    if re.search(r"\bwe both\b|\bfellow\b|\bwe met\b|\bwe (?:also )?(?:went|worked|studied)\b|"
                 r"\bsame (?:school|club|team|class)\b", first):
        return "shared-link"
    return "observation"


def infer_ask(text):
    """The ask of a sent draft: 'call' (a time ask, 'Would you have 10 min to ...'), 'question' (ends on another
    question), 'none' (no closing question) or 'unknown' (no saved draft)."""
    if not (text or "").strip():
        return "unknown"
    _, sents, ask_i = draft_parts(text)
    last = (sents[ask_i] if sents else "").lower().replace("’", "'")
    if not last.endswith("?"):
        return "none"
    return "call" if re.search(TIME_WORD, last) else "question"


def person_company(p):
    return company_name(p.get("company"))


# Every date an older `mark` wrote on its own, as (cadence event, the field it counted from), plus the 7-day
# cadence before 12/6. A note with no next_touch_by whose next_touch is one of these is the cadence's date.
LEGACY_TOUCH = [("note-sent", "sent_on"), ("email-sent", "email_on"), ("accepted-emailed", "email_on"),
                ("note-accepted", "accepted_on"), ("message-sent", "message_on"), ("email-sent", "email_on"),
                ("email-followup", "email_followup_on"), ("replied", "replied_on"), ("replied", "last_reply_on"),
                ("interview", "met_on")]
LEGACY_TOUCH_DAYS = {"sent_on": 7, "email_on": 7, "replied_on": 7, "last_reply_on": 7, "accepted_on": 1,
                     "met_on": 0, "last_contact": 7}  # last_contact + 7: the old 7-day check after a later reply


def touch_override(p):
    """A follow-up date that beats the cadence: (date, by), where by is 'user' (--next-touch) or 'event:<name>'
    (--event). (None, '') when next_touch is the cadence's own date (next_touch_by: cadence) or missing. A note
    written before next_touch_by existed: a date the old cadence wrote (sent_on, email_on or the reply plus 7,
    the accept plus 1, or a date before the reply) is the cadence's; any other date counts as the user's."""
    nt = as_date(p.get("next_touch"))
    if not nt:
        return None, ""
    by = str(p.get("next_touch_by") or "")
    if by == "user" or by.startswith("event:"):
        return nt, "user"  # an old --event reminder is a date the user set: shown, never lost
    if by:
        return None, ""
    rep = last_reply(p)
    if rep and nt < rep:
        return None, ""
    legacy = {d + dt.timedelta(days=n) for f, n in LEGACY_TOUCH_DAYS.items() for d in [as_date(p.get(f))] if d}
    legacy |= {due_after(d, ev) for ev, f in LEGACY_TOUCH for d in [as_date(p.get(f))] if d}
    legacy |= {d + dt.timedelta(days=CADENCE[ev][0]) for ev, f in LEGACY_TOUCH for d in [as_date(p.get(f))] if d}
    return (None, "") if nt in legacy else (nt, "user")


ENDED = ("dormant", "closed")
ACTIVE_CONTACT = ("sent", "replied", "meeting")


def talker_hold(p):
    """How a person who replied holds their colleagues' cold steps (rules.md 2.7): ("open", None) while their thread
    is active with no date, ("wait", date) until a date they asked to wait for, ("lifted", day) from the day it
    ended (closed, dormant, the date they asked for, or HOLD_QUIET_DAYS with no touch), or None (never held)."""
    if not is_replied(p):
        if "replied_on" in str(p.get("earlier_rounds") or ""):
            return ("lifted", first_touch_date(p))  # they replied in an earlier round; a new round ended that hold
        return None
    o = p.get("outreach") or ""
    lt = last_touch(p)
    if o in ENDED:
        return ("lifted", as_date(p.get("closed_on")) or as_date(p.get("dormant_on")) or lt or TODAY)
    ov, by = touch_override(p)
    wait = ov if (o == "replied" and ov and by == "user") else None
    if wait and wait > TODAY:
        return ("wait", wait)
    if wait:
        return ("lifted", wait)
    quiet = lt + dt.timedelta(days=HOLD_QUIET_DAYS) if lt else None
    if quiet and quiet <= TODAY and not (ov and ov >= TODAY):  # a date ahead keeps the thread active
        return ("lifted", max(quiet, ov) if ov else quiet)
    return ("open", None)


def pipeline_context(comps, people):
    """The one view of every company that loop, due, brief, stale and mark read (rules.md sections 2 and 3): who is
    staged there (an open person note: not dormant or closed), who is contacted (an ended thread counts), the latest
    email or reply that covers an application, who holds the others (talker_hold), and when each person first went
    out."""
    by_key = companies_by_key(comps)
    ctx = {"by_key": by_key, "staged": set(), "contacted": set(), "covered": {}, "talkers": {}, "first": {}}
    for p in people:
        k = company_identity(p, by_key)
        if not k:
            continue
        mine = os.path.realpath(p.get("_path") or "")
        h = talker_hold(p)
        if h:
            ctx["talkers"].setdefault(k, []).append((p["_name"], h, mine))
        sent = first_touch_date(p)
        if sent:
            ctx["first"].setdefault(k, []).append((sent, p["_name"], mine))
        o = p.get("outreach") or "not-contacted"
        if o in ACTIVE_CONTACT or (o in ENDED and (sent or last_touch(p))):
            ctx["contacted"].add(k)  # someone there was written to, even if that thread has ended (rules.md 2.5)
        if o in ENDED:
            continue
        ctx["staged"].add(k)
        ds = [d for d in (as_date(p.get("email_on")), as_date(p.get("email_followup_on")), as_date(p.get("replied_on")),
                          last_reply(p)) if d]
        if ds:
            ctx["covered"][k] = max([ctx["covered"].get(k) or ds[0]] + ds)
    return ctx


def holders_for(p, ctx):
    """The colleagues holding this person's cold steps: (open names, (latest future wait, name) or None, the latest
    day a hold lifted or None)."""
    mine = os.path.realpath(p.get("_path") or "")
    hs = [(n, h) for n, h, path in ctx["talkers"].get(company_identity(p, ctx["by_key"]), []) if path != mine]
    open_ = [n for n, (kind, _) in hs if kind == "open"]
    future = max(((d, n) for n, (kind, d) in hs if kind == "wait"), default=None)
    lifted = max((d for n, (kind, d) in hs if kind == "lifted" and d), default=None)
    return open_, future, lifted


def person_step(p, ctx):
    """The one rule for a person's next step and its date (rules.md section 2). `mark` writes this date as
    next_touch, and `loop`, `due`, `brief` and `stale` read it, so they never disagree. None for someone with no
    step to show (drafted with no application, or at a closed or parked company)."""
    by_key = ctx["by_key"]
    o = p.get("outreach") or "not-contacted"
    c = company_for(person_company(p), by_key)
    k = company_identity(p, by_key)
    live = o in LIVE_OUTREACH
    if c and c.get("status") in ("closed", "parked") and not live:
        return None
    apps = [a for a in (c or {}).get("_apps", []) if as_date(a.get("applied"))]
    app = max(apps, key=lambda a: a["applied"]) if apps else None
    if not live and not (app and o in ("drafted", "not-contacted") and k not in ctx["contacted"]):
        return None
    sent = first_touch_date(p)
    replied = is_replied(p)
    email_on = as_date(p.get("email_on"))
    followup_on = as_date(p.get("email_followup_on"))
    message_on = as_date(p.get("message_on"))
    accepted_on = as_date(p.get("accepted_on"))
    linkedin_first = p.get("channel") not in ("text", "intro", "email")
    applied = as_date(app["applied"]) if app else None
    role = f" naming {app['role']}" if app else ""
    ov, by = touch_override(p)
    step, due, base, names_role = "", None, "", False
    if o in ENDED:
        step = o
    elif o == "meeting":
        met = as_date(p.get("met_on"))
        thanked_days = [d for d in (as_date(p.get("thanked_on")), email_on, message_on) if d and met and d >= met]
        if met and not thanked_days:
            step, due, base = ("call held {}: send the thank-you today, then set a check-in (--next-touch) or close "
                               "the thread (--outreach closed)".format(met), met, "THANK-YOU DUE")
        elif met and ov and ov > met:
            step, due = f"after the call on {met}: check in", ov
        elif met:
            step = f"after the call on {met}: thank-you sent; set a check-in (--next-touch) or close it"
            due = due_after(max(thanked_days), "replied")
        else:
            # a call with no date logged: check a week after the reply that a date got set
            since = last_reply(p) or last_touch(p)
            step, due = MEETING_STEP, ov or (due_after(since, "replied") if since else None)
    elif replied:
        rep = last_reply(p)
        if ov:
            step, due = f"replied {rep or '-'}: check back on {ov}, the date set for them (respect their timeline)", ov
        else:
            due = due_after(rep, "replied") if rep else None
            # the one nudge: a touch on or after the check day (a touch before it is the answer to their reply)
            # (a touch after a reply moves only last_contact; the cold round's dates stay)
            nudge = max((d for d in (message_on, email_on, followup_on, as_date(p.get("last_contact")))
                         if d and due and d >= due), default=None)
            if nudge:
                due = due_after(nudge, "nudged")
                step = (f"replied {rep}: nudged {nudge}, no answer yet; on {due} set a date (--next-touch) or close the "
                        "thread (--outreach closed), no more nudges")
            else:
                step = (f"replied {rep or '-'}: answer now if you have not; on {due} check a call got booked"
                        if due and due > TODAY
                        else f"replied {rep or '-'}: check a call got booked; if not, one nudge in the thread")
    elif not live:
        step, due, base = f"applied {app['applied']}: send the LinkedIn note first", ov or send_day(applied), "NOTE FIRST"
        if ov:
            step += " (on the date you set)"
    else:
        if followup_on:
            mine = os.path.realpath(p.get("_path") or "")
            others = sorted((d, n) for d, n, path in ctx["first"].get(k, []) if path != mine)
            if others and sent and others[0][0] <= sent:
                step = (f"follow-up sent {followup_on}: no reply after the follow-up: let it go (you already wrote "
                        f"{others[0][1]} first; the company's cold path ends here)")
            elif others:
                step = f"follow-up sent {followup_on}: no reply after the follow-up: let it go ({others[0][1]} is the second person)"
            else:
                step = f"follow-up sent {followup_on}: {CADENCE['email-followup'][1]}"
            due = due_after(followup_on, "email-followup")
        elif email_on and accepted_on and not message_on and linkedin_first:
            step = f"email sent {email_on}, accepted {accepted_on}: {CADENCE['accepted-emailed'][1]}"
            due, base = max(due_after(email_on, "accepted-emailed"), due_after(accepted_on, "note-accepted")), "MESSAGE DUE"
        elif email_on:
            step = f"email sent {email_on}: {CADENCE['email-sent'][1]}"
            due, base = due_after(email_on, "email-sent"), "FOLLOW-UP DUE"
            if message_on and message_on > email_on:  # the message came after the email: give it its week
                due = max(due, due_after(message_on, "message-sent"))
        elif message_on:
            step = f"message sent {message_on}: {CADENCE['message-sent'][1]}{role}"
            due, base, names_role = due_after(message_on, "message-sent"), "EMAIL DUE", bool(role)
        elif accepted_on and linkedin_first:
            step = (f"accepted {accepted_on}: send the LinkedIn message{role}; the email waits a week (or send the "
                    "email first, either order works)")
            due, base = due_after(accepted_on, "note-accepted"), "MESSAGE DUE"
        elif p.get("channel") in ("text", "intro"):
            step = f"reached by {p['channel']}: follow up the same way, not with a cold email"
        elif sent:
            due = due_after(max(applied, sent) if applied else sent, "applied-email" if applied else "note-sent")
            step = ("no accept or reply: send the pair's email" + role
                    + ("" if p.get("email") else " once you have a sourced address (cc.py reach), or an InMail or "
                                                 "Open Profile message"))
            base, names_role = "EMAIL DUE", bool(role)
        if ov:  # a date the user set beats the cadence's date for the same step
            step, due = f"{step} (on the date you set)", ov
    if c and c.get("status") in ("interviewing", "offer") and not replied and o not in ENDED:
        step, due, base = f"{c['status']}: the loop is live, no cold follow-up", None, ""
        if ov:  # a date the user set stands: a live loop suppresses the cadence's dates only (rules.md 2.6)
            step, due = f"{step}; check in on the date you set", ov
    elif ov and not replied and o not in ENDED:
        pass  # a date the user set stands: holds suppress the cadence's dates only
    elif live and not replied and o not in ENDED:
        open_, future, lifted = holders_for(p, ctx)
        if open_:
            step, due, base = f"hold: {open_[0]} at this company is talking to you; no cold follow-up here for now", None, ""
        elif future:
            step, due, base = f"hold until {future[0]}: {future[1]} at this company is talking to you", send_day(future[0]), ""
        elif lifted and due and due < lifted:
            due = send_day(lifted)  # the hold lifted: the step comes due from that day, not weeks overdue
    flag = base if (base and due and due <= TODAY) else ""
    return {"person": p["_name"], "path": p.get("_path"), "company": person_company(p),
            "channel": p.get("channel") or "", "sent": sent, "accepted": accepted_on,
            "applied": f"{app['role']} {app['applied']} ({app.get('resume') or '-'})" if app else "",
            "email": email_on or (f"drafted {p.get('email_drafted')}" if p.get("email_drafted") else ""),
            "replied": as_date(p.get("replied_on")) or (o if replied else ""),
            "step": step, "due": due, "flag": flag, "_co": c["_name"] if c else None,
            # never folded into the stale line (rules.md section 5): set here, never read back from the wording
            "keep": flag in ("MESSAGE DUE", "THANK-YOU DUE", "NOTE FIRST") or (flag == "EMAIL DUE" and names_role)}


def latest_apps(c):
    """The company's applications, one per role (its latest filing), newest first."""
    seen, out = set(), []
    for a in sorted(c.get("_apps", []), key=lambda a: str(a.get("applied") or ""), reverse=True):
        key = (a.get("role") or "").strip().lower()
        if key not in seen and as_date(a.get("applied")):
            seen.add(key)
            out.append(a)
    return out


def company_items(c, ctx):
    """(loop rows, due items) for one company's own dates and applications, from one place (rules.md section 3).
    An interviewing or offer company shows no application item; the follow-up `applied` wrote as next_date is
    the application's item, not a second company item; one "find a person" per company."""
    k = ("note", c["_name"])
    if c.get("status") in ("closed", "parked"):
        return [], []
    rows, items = [], []
    apps = latest_apps(c)
    nd, action = as_date(c.get("next_date")), str(c.get("next_action") or "")
    app_followups = {as_date(a.get("follow_up_on")) for a in apps}
    if nd and not (nd in app_followups and action.startswith("Follow up on the ")):
        items.append({"date": nd, "kind": "company", "name": c["_name"], "company": c["_name"],
                      "what": action or "next action"})
    if c.get("status") in ("interviewing", "offer"):
        return rows, items
    cov = ctx["covered"].get(k)
    for a in apps:
        fu, applied = as_date(a.get("follow_up_on")), as_date(a.get("applied"))
        if fu and not (cov and cov >= applied):
            items.append({"date": fu, "kind": "application", "name": c["_name"], "company": c["_name"],
                          "what": f"{a['role']} (applied {a['applied']}): {CADENCE['application'][1]}"})
    if k in ctx["staged"] or c.get("status") in LIVE_STATUSES:
        return rows, items  # someone is staged, or the company is already talking to the user
    cold = [a for a in apps if not a.get("referral")]
    for a in apps:
        if a.get("referral"):
            rows.append({"person": a["referral"], "path": None, "company": c["_name"], "channel": "referral",
                         "sent": None, "accepted": None,
                         "applied": f"{a['role']} {a['applied']} ({a.get('resume') or '-'})", "email": "",
                         "replied": "", "step": "referral: thank them, tell them it is in", "due": None, "flag": "",
                         "_co": c["_name"]})
    if cold:
        due = due_after(min(as_date(a["applied"]) for a in cold), "applied-no-human")
        roles = "; ".join(f"{a['role']} {a['applied']} ({a.get('resume') or '-'})" for a in cold)
        named = c.get("_people") or []
        step = CADENCE["applied-no-human"][1] + (f" (named on the company note: {', '.join(named[:3])})" if named else "")
        rows.append({"person": "(nobody)", "path": None, "company": c["_name"], "channel": "", "sent": None,
                     "accepted": None, "applied": roles, "email": "", "replied": "",
                     "step": step, "due": due,
                     "flag": "APPLIED COLD" if due <= TODAY else "", "_co": c["_name"]})
        items.append({"date": due, "kind": "application", "name": c["_name"], "company": c["_name"],
                      "what": f"{', '.join(a['role'] for a in cold)}: {step}"})
    return rows, items


def pipeline(comps, people):
    """(loop rows, due items) for everything: one row per person with a step (person_step), plus each company's
    own rows and items (company_items). Every list reads this, so they agree."""
    ctx = pipeline_context(comps, people)
    rows, items = [], []
    for p in people:
        r = person_step(p, ctx)
        if r:
            rows.append(r)
    for c in comps:
        crows, citems = company_items(c, ctx)
        rows += crows
        items += citems
    rows.sort(key=lambda r: (r["due"] or dt.date.max, r["company"], r["person"]))
    return rows, items


def loop_rows(comps, people):
    """One row per person with a step and one per company application with nobody staged (pipeline)."""
    return pipeline(comps, people)[0]


def cmd_loop(args):
    root = vault_root(args)
    rows = loop_rows(load_companies(root), load_people(root))
    if args.due:
        cutoff = TODAY + dt.timedelta(days=args.days)
        rows = [r for r in rows if r["due"] and r["due"] <= cutoff and r["step"] not in ("dormant", "closed")]
    if args.applied_only:
        rows = [r for r in rows if r["applied"]]
    if args.json:
        print(json.dumps(rows, indent=2, default=str))
        return
    print(f"# Apply Loop, {TODAY.isoformat()}: {len(rows)} rows "
          f"({sum(1 for r in rows if r['flag'] == 'EMAIL DUE')} emails due, "
          f"{sum(1 for r in rows if r['flag'] == 'NOTE FIRST')} notes to send first, "
          f"{sum(1 for r in rows if r['flag'] == 'APPLIED COLD')} applied cold, "
          f"{sum(1 for r in rows if r['flag'] == 'MESSAGE DUE')} messages due, "
          f"{sum(1 for r in rows if r['flag'] == 'FOLLOW-UP DUE')} follow-ups due)")
    print("| Person | Company | Channel | Sent | Applied | Email | Replied | Next step | Due | Flag |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        cells = [r["person"], r["company"], r["channel"], r["sent"], r["applied"], r["email"], r["replied"],
                 r["step"], r["due"], r["flag"]]
        print("| " + " | ".join(str(x or "-").replace("|", "/") for x in cells) + " |")


def rate(k, n):
    return f"{k}/{n} ({round(100 * k / n)}%)" if n else "0/0"


def cmd_metrics(args):
    """Reply, accept and screen rates from person frontmatter and Applications blocks."""
    root = vault_root(args)
    comps, people = load_companies(root), load_people(root)
    since = as_date(args.since) if args.since else None
    if args.since and not since:
        die(f"--since must be YYYY-MM-DD, got '{args.since}'.")
    sent, undated = [], 0
    for p in people:
        if (p.get("outreach") or "") not in LIVE_OUTREACH:
            continue
        d = first_touch_date(p)
        if not d:
            undated += 1  # contacted before sent_on existed and already past `sent`: no reliable send date
            if since:
                continue
        elif since and d < since:
            continue
        text = sent_text(p)
        replied = is_replied(p)
        sent.append({"name": p["_name"], "co": norm_company(person_company(p)), "sent": d, "replied": replied,
                     "replied_on": as_date(p.get("replied_on")), "via": p.get("replied_via") or "",
                     "channel": p.get("channel") or "unknown", "accepted": bool(as_date(p.get("accepted_on"))),
                     "email": bool(as_date(p.get("email_on"))),
                     "proof": p.get("proof") or (lambda t: t if t != "none" else infer_proof(all_drafts(p)))(infer_proof(text)),
                     "style": infer_style(text), "ask": infer_ask(text), "kind": p.get("kind") or "unknown",
                     "warm": p.get("warm") or "unknown", "tier": str(p.get("tier") or "unset"),
                     "variant": str(p.get("variant") or "unset"),
                     "week": (d - dt.timedelta(days=d.weekday())).isoformat() if d else "undated"})
    n = len(sent)
    # one application per company and role, however many locations it was filed under
    apps = {}
    for c in comps:
        for a in c.get("_apps", []):
            d = as_date(a.get("applied"))
            if d and not (since and d < since):
                key = (norm_company(c["_name"]), a.get("role", "").strip().lower())
                apps.setdefault(key, (c, a))
    print(f"# Outreach metrics, {TODAY.isoformat()}{' since ' + since.isoformat() if since else ''}")
    if not n and not apps:
        if since:
            print(f"Nothing logged since {since.isoformat()}"
                  + (f" ({undated} contacted people have no send date and are left out)." if undated else "."))
        else:
            print("Nothing logged yet. Record each send with `cc.py mark --person \"Name\" --outreach sent "
                  "--channel note` and each application with `cc.py applied`, then run metrics again.")
        return
    print(f"People contacted: {n}. Replied: {rate(sum(s['replied'] for s in sent), n)}.")
    if undated:
        print(f"{undated} contacted people have no send date (logged before sent_on existed): "
              + ("left out of this window." if since else "counted, shown as week 'undated'."))
    days = sorted((s["replied_on"] - s["sent"]).days for s in sent if s["replied_on"] and s["sent"])
    if days:
        print(f"Median days to reply: {statistics.median(days):g} (n={len(days)}).")
    notes = [s for s in sent if s["channel"] == "note"]
    print(f"Connection notes accepted: {rate(sum(s['accepted'] for s in notes), len(notes))} "
          f"(only counts accepts recorded with mark --accepted).")
    emails = [s for s in sent if s["email"]]
    print(f"Follow-up emails sent: {len(emails)}. Replies by email: "
          f"{rate(sum(1 for s in emails if s['via'] == 'email'), len(emails))}.")
    for key, label in (("week", "week sent (newer weeks have had less time to reply)"),
                       ("channel", "first-touch channel"), ("kind", "person kind"), ("warm", "warm path"),
                       ("tier", "tier"), ("proof", "proof point"),
                       ("style", "opening move (guessed from the sent draft)"),
                       ("ask", "ask type (guessed from the sent draft: call or question)"),
                       ("variant", "variant (change one thing at a time)")):
        groups = {}
        for s in sent:
            groups.setdefault(s[key], []).append(s)
        print(f"\n## By {label}\n| {label} | contacted | replied |\n|---|---|---|")
        for g, ss in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            print(f"| {g} | {len(ss)} | {rate(sum(x['replied'] for x in ss), len(ss))} |")
    contacted = {s["co"] for s in sent}
    apps = list(apps.values())
    screened = lambda c: c.get("status") in ("interviewing", "offer")  # noqa: E731
    warm, cold = [], []
    for c, a in apps:
        (warm if norm_company(c["_name"]) in contacted or a.get("referral") else cold).append((c, a))
    print(f"\n## Applications\nApplications: {len(apps)}. Reached a screen (company status interviewing or offer "
          f"today; a screen that ended in closed is not counted): {rate(sum(screened(c) for c, _ in apps), len(apps))}.")
    print(f"| applied | apps | screen |\n|---|---|---|\n| with a contact or referral | {len(warm)} | "
          f"{rate(sum(screened(c) for c, _ in warm), len(warm))} |\n| cold | {len(cold)} | "
          f"{rate(sum(screened(c) for c, _ in cold), len(cold))} |")
    if n < 30:
        print(f"\nSmall sample ({n} contacted): read these as direction, not proof. Revisit after 30+.")


def split_md_row(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def parse_tracker(text):
    """Rows of every table whose header is Company | Role | Lane | Status | Resume sent | Next action | Date.
    Returns (rows as dicts, unparsable lines)."""
    want = ["company", "role", "lane", "status", "resume sent", "next action", "date"]
    rows, bad, header = [], [], None
    for n, line in enumerate(text.splitlines(), 1):
        if not line.startswith("|"):
            header = None
            continue
        cells = split_md_row(line)
        if [c.lower() for c in cells] == want:
            header = want
            continue
        if header is None or all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        if len(cells) != len(want):
            bad.append((n, f"{len(cells)} cells, expected {len(want)}", line.strip()[:120]))
            continue
        rows.append(dict(zip(want, cells), line=n))
    return rows, bad


def md_plain(s):
    """Drop bold markers and turn [[Note|alias]] into Note."""
    return re.sub(r"\[\[([^\]|]+)(\|[^\]]*)?\]\]", r"\1", s.replace("*", "")).strip()


def tracker_applied_calls(rows):
    """Rows whose Status starts with 'Applied' -> `applied` arguments; rows missing a date go to bad."""
    calls, bad = [], []
    for r in rows:
        status = re.sub(r"\*", "", r["status"]).strip()
        if not status.lower().startswith("applied"):
            continue
        m = re.search(r"\d{4}-\d{2}-\d{2}", status) or re.search(r"\d{4}-\d{2}-\d{2}", r["date"])
        if not m:
            bad.append((r["line"], "applied row with no date", r["company"]))
            continue
        url = re.search(r"https?://[^\s)\]|]+", r["next action"] + " " + r["role"])
        resume = md_plain(r["resume sent"])
        calls.append({"line": r["line"], "company": md_plain(r["company"]), "role": md_plain(r["role"]),
                      "date": m.group(0), "resume": "" if resume in ("-", "") else resume,
                      "url": url.group(0) if url else ""})
    return calls, bad


def cmd_import_tracker(args):
    root = vault_root(args)
    if not args.dry_run:
        die("import-tracker only supports --dry-run in this milestone. Run each printed `applied` call instead.")
    path = args.file or vp(root, "tracker")
    if not os.path.exists(path):
        die(f"tracker not found at {path}.")
    rows, bad = parse_tracker(open(path, encoding="utf-8").read())
    calls, bad_calls = tracker_applied_calls(rows)
    print(f"# import-tracker --dry-run: {os.path.relpath(path, root) if path.startswith(root) else path}")
    print(f"{len(rows)} rows parsed, {len(calls)} applied, {len(bad) + len(bad_calls)} could not be parsed. "
          f"Nothing written.\n")
    q = lambda s: '"' + s.replace('"', '\\"') + '"'
    for c in calls:
        note = "company note exists" if find_company_note(root, c["company"]) else "would create a stub company note"
        cmd = f"cc.py applied --company {q(c['company'])} --role {q(c['role'])} --date {c['date']}"
        if c["resume"]:
            cmd += f" --resume {q(c['resume'])}"
        if c["url"]:
            cmd += f" --url {q(c['url'])}"
        print(f"- line {c['line']} ({note}):\n  {cmd}")
    if bad or bad_calls:
        print("\n## Could not parse")
        for n, why, what in sorted(bad + bad_calls):
            print(f"- line {n}: {why}: {what}")


SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_TARGETS = {  # template file -> PATHS key it is copied to by `setup` (others go to <job_search>/Templates/)
    "Fact Sheet.md": "fact_sheet",
    "Standard Answers.md": "standard_answers",
    "Next Session.md": "next_session",
    "Application Tracker.md": "tracker",
    "Connectors.md": "connectors",
    "Story Bank.md": "story_bank",
}


EXAMPLE_KEYS = [("profile", "name"), ("profile", "first_name"), ("profile", "school"), ("profile", "school_short"),
                ("profile", "voice_samples"), ("warm", "alumni")]
HOME_KEYS = [("profile", "home_city"), ("search", "home_region"), ("search", "home_region_pattern")]


def example_leftovers(cfg):
    """Config values still equal to config.example.toml (read now, so a new example never needs a code change):
    name, first name, school and its short form, voice samples, alumni, proofs, lanes, and the home city, home
    region and its pattern. Phases are left out: many users really do start when the example does. None when the
    example file is missing or unreadable (doctor then falls back to its old name check)."""
    try:
        ex = load_toml(os.path.join(SKILL_DIR, "config.example.toml"))
    except Exception:
        return None
    out = []
    for sect, key in EXAMPLE_KEYS + HOME_KEYS:
        theirs = (ex.get(sect) or {}).get(key)
        if theirs and (cfg.get(sect) or {}).get(key) == theirs:
            out.append(f"[{sect}] {key}")
    for table in ("proofs", "lanes"):
        if ex.get(table) and cfg.get(table) == ex.get(table):
            out.append(f"[[{table}]]")
    return out


def cmd_doctor(args):
    ok = True
    lines = []

    def out(line):
        lines.append(line)
        print(line)

    cfg = CFG
    out(f"{'ok ' if cfg['_exists'] else 'MISSING'} config: {cfg['_path']}")
    example = example_leftovers(cfg)
    name = profile("name")
    if not name or (name == "Alex Example" if example is None else "[profile] name" in example):
        out("todo profile: set [profile] name, school, degrees, graduation and start_date in the config")
    else:
        out(f"ok  profile: {name}, {profile('school', '?')}, graduating {profile('graduation', '?')}, "
              f"start {profile('start_date', '?')}")
    for what in example or []:
        if what != "[profile] name":
            out(f"todo example value: {what} is still the one from config.example.toml. Replace it with yours.")
    root = vault_root(args)
    out(f"ok  vault: {root}")
    for key in ("fact_sheet", "standard_answers", "companies", "people", "data", "runs", "resume_dir"):
        p = vp(root, key)
        exists = os.path.exists(p)
        ok &= exists or key in ("runs", "resume_dir", "standard_answers")
        out(f"{'ok ' if exists else 'MISSING'} {key}: {PATHS[key]}")
    if os.path.exists(vp(root, "fact_sheet")):
        rows = read_fact_sheet(root)
        usable = sum(r["kind"] == "usable" for r in rows)
        out(f"{'ok ' if usable else 'todo'} Fact Sheet: {usable} usable facts, {len(rows) - usable} blocked")
    else:
        out("todo Fact Sheet: run `cc.py setup` to copy the template, then fill it in")
    boards = load_ats_rows(root)
    out(f"{'ok ' if boards else 'todo'} job boards for sweep: {len(boards)} in {PATHS['data']}/ats.tsv")
    c = connections_path(root)
    out(f"{'ok ' if c else 'todo'} LinkedIn export: {c or 'drop Connections.csv into ' + PATHS['data']}"
          + (f" ({len(load_connections(root))} connections)" if c else ""))
    if PRENAMED_GLOB:
        pre = glob.glob(PRENAMED_GLOB)
        out(f"{'ok ' if pre else 'todo'} pre-named people files: {len(pre)} ({PRENAMED_GLOB})")
    if HOME_NAME == "home region":
        out("todo home region: set [search] home_region and home_region_pattern (or set the share to 0)")
    elif not any(f"[{sect}] {key}" in (example or []) for sect, key in HOME_KEYS):  # else a todo line is above
        out(f"ok  home region: {HOME_NAME}, target share {round(HOME_SHARE * 100)}% of every shortlist")
    out(f"ok  LinkedIn note limit: {note_limit()} characters")
    raw_ask = ((CFG or {}).get("writing") or {}).get("cold_ask")
    ask = str("call" if raw_ask is None else raw_ask).strip().lower()
    if ask not in COLD_ASKS:
        out(f"todo cold ask: [writing] cold_ask is '{raw_ask}'; use \"call\" or \"question\" (read as call for now)")
    elif ask == "call":
        out("ok  cold ask: call ('Would you have 10 min to <tell me X>?'; the handoff offers a question ending to swap in)")
    else:
        out("ok  cold ask: question (cold notes and emails end on one question about their thing; the handoff offers "
            "the 10 min ask to swap in)")
    stale_advice = [w for w in ("how the team hires", "Name the open req")
                    if any(w in str(ph.get("advice") or "") for ph in (CFG or {}).get("phases") or [])]
    if stale_advice:
        out(f"todo phase advice: a [[phases]] advice line still says '{stale_advice[0]}'; copy the advice lines from "
            "config.example.toml (ask about their work, a call they made or their path; the application ask is for "
            "a role you applied to)")
    for prot in CFG["paths"].get("protected") or []:
        out(f"ok  protected (never edited): {prot}")
    if os.path.isdir(vp(root, "companies")):
        comps = load_companies(root)
        out(f"ok  companies in vault: {len(comps)}; career contacts: {len(load_people(root))}")
        for group in companies_by_key(comps).values():
            if len(group) > 1:
                out("todo company notes share a matching name: " + ", ".join(c["_name"] for c in group)
                    + ". People notes must link them by the exact note name.")
    phase, advice = search_phase()
    out(f"phase: {phase}. {advice}")
    if args.net:
        for ats, slug in (("ashby", "hadrian-automation"), ("lever", "palantir"), ("greenhouse", "anthropic")):
            try:
                n = len(fetch_board(ats, slug))
                out(f"ok  {ats} API reachable ({n} jobs at {slug})")
            except Exception as e:
                ok = False
                out(f"FAIL {ats} API: {e}")
    todo = sum(1 for l in lines if l.startswith("todo"))
    if not ok:
        out("Some checks need attention (see the MISSING or FAIL lines above).")
    else:
        out("Required checks passed." + (f" {todo} todo items above are optional or still to fill in." if todo else ""))


def cmd_init(args):
    """Write a starter config from config.example.toml. Never overwrites."""
    path = config_path(args)
    if os.path.exists(path):
        print(f"config already exists at {path}; nothing written. Edit it by hand.")
        return
    src = os.path.join(SKILL_DIR, "config.example.toml")
    if not os.path.exists(src):
        die(f"config.example.toml not found next to the skill ({src}). Reinstall the skill folder.")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = open(src, encoding="utf-8").read()
    if args.vault_path:
        text = re.sub(r'^vault = ".*"$', 'vault = ' + json.dumps(os.path.expanduser(args.vault_path)), text, count=1,
                      flags=re.M)
    open(path, "w", encoding="utf-8").write(text)
    print(f"wrote {path}. Next: edit [profile], [paths] and [search], then run `cc.py setup` and `cc.py doctor`.")


def cmd_setup(args):
    """Create the vault (if missing), its folder layout, the templates and the seed job boards. Never overwrites."""
    root = vault_root(args, create=True)
    made, kept_out = [], []

    def write_new(dest, text):
        why = protected_reason(dest)
        if why:
            kept_out.append(f"{os.path.relpath(dest, root)} ({why})")
            return
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        write_text_atomic(dest, text)
        made.append(os.path.relpath(dest, root))

    for key in ("companies", "runs", "data", "people", "resume_dir"):
        p = vp(root, key)
        if not os.path.isdir(p):
            os.makedirs(p)
            made.append(PATHS[key] + "/")
    tdir = os.path.join(SKILL_DIR, "templates")
    for fname in sorted(os.listdir(tdir)) if os.path.isdir(tdir) else []:
        if not fname.endswith((".md", ".tex")):  # .tex: the cover-letter template
            continue
        key = TEMPLATE_TARGETS.get(fname)
        dest = vp(root, key) if key else os.path.join(root, CFG["paths"]["job_search"], "Templates", fname)
        if os.path.exists(dest):
            continue
        write_new(dest, open(os.path.join(tdir, fname), encoding="utf-8").read().replace("{{date}}", TODAY.isoformat()))
    seed = os.path.join(SKILL_DIR, "data", "ats.tsv")
    dest = ats_cache_path(root)
    if os.path.exists(seed) and not os.path.exists(dest):
        write_new(dest, open(seed, encoding="utf-8").read())
    reach = os.path.join(vp(root, "data"), "reach.tsv")
    if not os.path.exists(reach):
        write_new(reach, REACH_HEADER)  # verified addresses go here (cc.py reach)
    for k in kept_out:
        print(f"WARN  not created, protected: {k}")
    if made:
        print("created:\n" + "\n".join(f"- {m}" for m in made))
    else:
        print("everything already exists; nothing written.")
    print("Next: fill in the Fact Sheet, Standard Answers and Story Bank, put upload-ready resume PDFs in "
          f"{PATHS['resume_dir']}/, then run `cc.py doctor`.")


def main():
    p = argparse.ArgumentParser(prog="cc.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", help=f"config file (default $JOB_KIT_CONFIG or {DEFAULT_CONFIG})")
    p.add_argument("--vault", help="vault root (default $CAREER_VAULT or [paths] vault in the config)")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init", help="write a starter config file (never overwrites)")
    s.add_argument("--vault-path", help="folder to use as the vault (an Obsidian vault or any plain folder)")
    s.set_defaults(fn=cmd_init)
    s = sub.add_parser("setup", help="create the vault folders, copy templates and the seed job boards (never overwrites)")
    s.set_defaults(fn=cmd_setup)
    s = sub.add_parser("doctor"); s.add_argument("--net", action="store_true"); s.set_defaults(fn=cmd_doctor)
    s = sub.add_parser("facts"); s.add_argument("--all", action="store_true"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_facts)
    s = sub.add_parser("check", help="lint an opener; text from --file or stdin")
    s.add_argument("--kind", choices=list(LIMITS), default="message"); s.add_argument("--file")
    s.add_argument("--allow", action="append", help="a sourced company number, e.g. '$140M'")
    s.add_argument("--strict", action="store_true",
                   help="any number not on a usable Fact Sheet row is an ERROR (resume bullets, form answers, essays)")
    s.add_argument("--batch", metavar="PATH",
                   help="a folder of drafts (one per .md or .txt file) or one file split by lines starting '===': "
                        "checks each draft, then flags a shared opening, ask, subject or phrase across them (WARN: must fix, "
                        "STYLE: a judgment call)")
    s.set_defaults(fn=cmd_check)
    s = sub.add_parser("jobs"); s.add_argument("--company", required=True); s.add_argument("--careers-url")
    s.add_argument("--ats", help="greenhouse:<slug> | lever:<slug> | ashby:<slug> | bamboohr:<slug>")
    s.add_argument("--days", type=int, default=60); s.add_argument("--all", action="store_true")
    s.add_argument("--include-senior", action="store_true", help="also show senior, director and head-of roles")
    s.add_argument("--describe", help="print the full text of the posting whose URL or title contains this")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_jobs)
    s = sub.add_parser("sweep", help="every board in Data/ats.tsv: business roles posted in the last N days")
    s.add_argument("--days", type=int, default=7)
    s.add_argument("--families", help="comma list of ops,bd,fin,pm,gtm (default [search] families in the config)")
    s.add_argument("--max-years", type=int,
                   help="drop roles asking for more years than this (default [search] max_years, 2)")
    s.add_argument("--include-senior", action="store_true")
    s.add_argument("--any-country", action="store_true", help="keep non-US roles (default: [search] us_only)")
    s.add_argument("--only", help="comma list of companies")
    s.add_argument("--loose", action="store_true", help="keep talent, legal, launch and other non-business ops titles")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_sweep)
    s = sub.add_parser("questions", help="application questions for one Greenhouse, Lever, Ashby or BambooHR posting")
    s.add_argument("--ats", required=True, help="greenhouse:<slug> | lever:<slug> | ashby:<slug> | bamboohr:<slug>"); s.add_argument("--id", required=True)
    s.set_defaults(fn=cmd_questions)
    s = sub.add_parser("warm"); s.add_argument("--company", required=True); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_warm)
    s = sub.add_parser("known"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_known)
    s = sub.add_parser("upsert-company"); s.add_argument("json_file")
    s.add_argument("--force-human", action="store_true", help="also overwrite status/next_action (only when the user asked)")
    s.set_defaults(fn=cmd_upsert_company)
    s = sub.add_parser("upsert-person"); s.add_argument("json_file"); s.set_defaults(fn=cmd_upsert_person)
    s = sub.add_parser("log-run"); s.add_argument("--mode", required=True); s.add_argument("--body-file", required=True); s.set_defaults(fn=cmd_log_run)
    s = sub.add_parser("status"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("mark", help="record what the user did (only when they say so)")
    s.add_argument("--person"); s.add_argument("--outreach"); s.add_argument("--next-touch")
    s.add_argument("--company"); s.add_argument("--status"); s.add_argument("--next-action")
    s.add_argument("--next-date"); s.add_argument("--date", help="YYYY-MM-DD, default today")
    s.add_argument("--event", choices=EVENTS,
                   help="interview: the call happened (met_on); the thank-you is due that day. For any other "
                        "reminder, set your own date with --next-touch")
    s.add_argument("--channel", choices=CHANNELS, help="first-touch channel")
    s.add_argument("--accepted", action="store_true", help="the connection request was accepted (accepted_on)")
    s.add_argument("--message", choices=["sent"], help="the LinkedIn message after an accept was sent (message_on)")
    s.add_argument("--email", choices=["drafted", "sent", "followup"],
                   help="the email was drafted or sent, or its one follow-up in the same thread was sent")
    s.add_argument("--replied-via", choices=REPLY_VIA, help="where the reply came (also sets outreach replied)")
    s.add_argument("--proof", help="proof-point tag used (a [[proofs]] tag in the config; else inferred)")
    s.add_argument("--tier", type=int, choices=[1, 2, 3], help="send-list tier")
    s.add_argument("--variant", help="which message variant went out (a short tag you pick); metrics groups by it")
    s.set_defaults(fn=cmd_mark)
    s = sub.add_parser("applied", help="record an application the user submitted (only when they say so)")
    s.add_argument("--company", required=True); s.add_argument("--role", required=True)
    s.add_argument("--url", default=""); s.add_argument("--resume", default="", help="exact PDF filename sent")
    s.add_argument("--date", help="YYYY-MM-DD, default today"); s.add_argument("--referral", default="")
    s.add_argument("--also-url", action="append", default=[], help="same role at another location; repeatable")
    s.set_defaults(fn=cmd_applied)
    s = sub.add_parser("due", help="everything due within N days, one list sorted by date")
    s.add_argument("--days", type=int, default=0, help="0 = today or overdue (default)")
    s.add_argument("--all", action="store_true", help="also list items folded into the stale line")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_due)
    s = sub.add_parser("brief", help="one screen to start a session: live loops, replies, ranked next steps")
    s.add_argument("--days", type=int, default=3, help="look-ahead for 'do next' (default 3)")
    s.add_argument("--limit", type=int, default=10, help="rows per section (default 10)")
    s.set_defaults(fn=cmd_brief)
    s = sub.add_parser("stale", help="people with no reply and no touch in N days: list, or --apply to mark dormant")
    s.add_argument("--days", type=int, default=DORMANT_DAYS); s.add_argument("--apply", action="store_true")
    s.add_argument("--person", action="append", help="only this person (repeatable); else everyone listed")
    s.set_defaults(fn=cmd_stale)
    s = sub.add_parser("reach", help="fill email and linkedin_degree on People notes from Data/reach.tsv and "
                                     "Connections.csv (dry run unless --apply)")
    s.add_argument("--apply", action="store_true"); s.set_defaults(fn=cmd_reach)
    s = sub.add_parser("loop", help="the Apply Loop: per person, note, application, email, reply, next step")
    s.add_argument("--due", action="store_true", help="only rows due within --days")
    s.add_argument("--days", type=int, default=0); s.add_argument("--applied-only", action="store_true")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_loop)
    s = sub.add_parser("metrics", help="reply, accept and screen rates by channel, proof, style, tier")
    s.add_argument("--since", help="YYYY-MM-DD: only outreach and applications on or after")
    s.set_defaults(fn=cmd_metrics)
    s = sub.add_parser("lint"); s.set_defaults(fn=cmd_lint)
    s = sub.add_parser("import-tracker", help="read Application Tracker.md; --dry-run prints the applied calls")
    s.add_argument("--dry-run", action="store_true"); s.add_argument("--file", help="tracker path (default: vault)")
    s.set_defaults(fn=cmd_import_tracker)
    args = p.parse_args()
    configure(load_config(args, required=args.cmd not in ("init",)))
    if args.cmd == "sweep":
        if not args.families:
            args.families = ",".join(CFG["search"].get("families") or ["ops", "bd", "fin", "pm", "gtm"])
        if args.max_years is None:
            args.max_years = int(CFG["search"].get("max_years", 2))
    try:
        args.fn(args)
    except NoteRefused as e:
        die(f"left {e.path} alone: {e.reason}. Nothing was written to it.")


if __name__ == "__main__":
    main()
