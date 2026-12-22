#!/usr/bin/env python3
"""clean.py - cleans and de-duplicates a messy contact spreadsheet (CSV in). Standard library only, no network, no randomness.

usage: python clean.py --in messy.csv --outdir out [--stem contacts_clean]
writes: <stem>.csv, <stem>.xlsx (sheets: Cleaned, Change log, Needs a human), change_log.csv, needs_human.csv, run_summary.json

Rules in one paragraph: every value is normalised by a fixed rule (names split and capitalised, emails lower-cased and tidied, phones
to +country form, dates to YYYY-MM-DD, money to a number plus a currency code, mojibake repaired, columns that hold the wrong kind of
value moved back). Two rows are merged only when a strong identifier agrees and nothing disagrees: the same email and a compatible name,
or the same phone and the same surname with a compatible first name, or the same first name, surname and company. A pair that looks
alike but conflicts (two different valid emails, a shared mailbox with different people, a different country) is never merged: it is
listed on the "Needs a human" sheet. Where a value cannot be read with certainty it is left blank and listed there too.
"""
import argparse, csv, datetime, io, json, os, re, sys, unicodedata, zipfile
from xml.sax.saxutils import escape

OUT_COLS = ["contact_id", "first_name", "last_name", "company", "email", "phone", "country", "city", "joined", "order_value",
            "currency", "source_rows", "review"]
ALIASES = {"name": "name", "fullname": "name", "contact": "name", "contactname": "name", "company": "company", "organisation": "company",
           "organization": "company", "email": "email", "emailaddress": "email", "phone": "phone", "mobile": "phone", "tel": "phone",
           "telephone": "phone", "country": "country", "city": "city", "town": "city", "joined": "joined", "signupdate": "joined",
           "date": "joined", "ordervalue": "value", "value": "value", "amount": "value", "notes": "notes", "note": "notes", "comments": "notes"}
COUNTRY_KEY = {"au": "Australia", "aus": "Australia", "australia": "Australia",
               "uk": "United Kingdom", "gb": "United Kingdom", "gbr": "United Kingdom", "unitedkingdom": "United Kingdom",
               "greatbritain": "United Kingdom", "england": "United Kingdom", "britain": "United Kingdom",
               "us": "United States", "usa": "United States", "unitedstates": "United States",
               "unitedstatesofamerica": "United States", "america": "United States"}
CURRENCY = {"Australia": "AUD", "United Kingdom": "GBP", "United States": "USD"}
TITLES = {"dr", "mr", "mrs", "ms", "miss", "mx", "prof", "professor"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
EMAIL_RE = re.compile(r"^[a-z0-9._%+'-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$")
EMAIL_FIND = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE_FIND = re.compile(r"\+?\(?\d[\d\s().-]{7,}\d")
SUFFIX_RE = re.compile(r"\s+(pty\.?\s*ltd\.?|pty\.?\s*limited|ltd\.?|limited|inc\.?|incorporated|l\.?l\.?c\.?)\s*$", re.I)
SUFFIX_CANON = [(re.compile(r"^pty"), "Pty Ltd"), (re.compile(r"^(ltd|limited)"), "Ltd"), (re.compile(r"^inc"), "Inc"),
                (re.compile(r"^l"), "LLC")]


# ------------------------------------------------------------------ small helpers
def fold(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ø", "o").replace("Ø", "O")
    return re.sub(r"[^a-z0-9]", "", s.casefold())


def squash(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


def fix_mojibake(s):
    """Text that was UTF-8 but was read as Windows-1252 shows 'Ã©' for 'é'. Undo it only when the round trip is clean."""
    if not s or not re.search("[ÃÂ]", s):
        return s
    try:
        t = s.encode("cp1252").decode("utf-8")
        return t
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def proper_case(word):
    """'mcbrakin' -> 'McBrakin', "o'brakin" -> "O'Brakin", 'fen-dal' -> 'Fen-Dal'."""
    def part(p):
        p = p.lower()
        if p.startswith("mc") and len(p) > 3:
            return "Mc" + p[2:].capitalize()
        return p.capitalize()
    return "-".join("'".join(part(q) for q in h.split("'")) for h in word.split("-"))


def title_words(s):
    return " ".join(proper_case(w) for w in s.split())


def edit1(a, b):
    """True when the two strings differ by at most one insertion, deletion, substitution or adjacent swap."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        d = [i for i in range(len(a)) if a[i] != b[i]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    if len(a) > len(b):
        a, b = b, a
    return any(a == b[:i] + b[i + 1:] for i in range(len(b)))


# ------------------------------------------------------------------ field rules
def parse_name(raw):
    """-> (first, last, notes). 'Last, First' and 'First Last', any case, titles dropped."""
    s = squash(fix_mojibake(raw))
    if not s:
        return "", "", []
    if "," in s:
        last, first = [squash(x) for x in s.split(",", 1)]
    else:
        toks = s.split(" ")
        while len(toks) > 1 and toks[0].strip(".").lower() in TITLES:
            toks = toks[1:]
        if len(toks) == 1:
            return proper_case(toks[0]), "", ["MISSING_LAST_NAME"]
        first, last = " ".join(toks[:-1]), toks[-1]
    toks = first.split()
    while len(toks) > 1 and toks[0].strip(".").lower() in TITLES:
        toks = toks[1:]
    return title_words(" ".join(toks)), title_words(last), []


def company_canon(raw):
    s = squash(fix_mojibake(raw))
    if not s:
        return ""
    m = SUFFIX_RE.search(s)
    if not m:
        return title_words(s)
    base = s[:m.start()]
    suf = m.group(1).lower().replace(".", "").replace(" ", "")
    canon = next(c for rx, c in SUFFIX_CANON if rx.match(suf))
    return title_words(base) + " " + canon


def has_suffix(s):
    return bool(SUFFIX_RE.search(squash(s)))


def parse_email(raw):
    """-> (email, problem). Handles case, spaces, <>, mailto:, '(at)' and '[at]'."""
    s = squash(raw)
    if not s:
        return "", None
    s = re.sub(r"^mailto:", "", s, flags=re.I).strip("<> ")
    s = re.sub(r"\s*[\(\[\{]\s*at\s*[\)\]\}]\s*", "@", s, flags=re.I)
    s = re.sub(r"\s*[\(\[\{]\s*dot\s*[\)\]\}]\s*", ".", s, flags=re.I)
    s = s.replace(" ", "").lower().strip(".,;")
    if EMAIL_RE.match(s):
        return s, None
    return "", "BAD_EMAIL"


def parse_phone(raw, hint=None):
    """-> (e164, country_from_number, problem). AU 9 national digits, UK 10, US 10."""
    s = squash(raw)
    if not s or s.lower() in ("n/a", "na", "-", "none", "tbc"):
        return "", None, None
    plus = s.lstrip().startswith("+")
    s2 = re.sub(r"\(\s*0\s*\)", "", s)
    s2 = re.sub(r"(ext|x)\.?\s*\d+\s*$", "", s2, flags=re.I)
    d = re.sub(r"\D", "", s2)
    country = nat = None
    if plus or (d.startswith("61") and len(d) == 11) or (d.startswith("44") and len(d) == 12) or (d.startswith("1") and len(d) == 11 and not d.startswith("10")):
        for pre, c in (("61", "Australia"), ("44", "United Kingdom"), ("1", "United States")):
            if d.startswith(pre):
                country, nat = c, d[len(pre):].lstrip("0") if pre != "1" else d[1:]
                break
    elif d.startswith("0"):
        if len(d) == 10:
            country, nat = "Australia", d[1:]
        elif len(d) == 11:
            country, nat = "United Kingdom", d[1:]
    elif len(d) == 10:
        country, nat = "United States", d
    if country is None:
        return "", None, "BAD_PHONE"
    ok = {"Australia": (9, "2378 4".replace(" ", "")), "United Kingdom": (10, "127"), "United States": (10, "23456789")}[country]
    if len(nat) != ok[0] or nat[0] not in ok[1]:
        return "", None, "BAD_PHONE"
    return {"Australia": "+61", "United Kingdom": "+44", "United States": "+1"}[country] + nat, country, None


def parse_country(raw):
    k = re.sub(r"[^a-z]", "", (raw or "").lower())
    return COUNTRY_KEY.get(k, "")


def parse_date(raw, country):
    """-> (iso, problem). Day-first for Australia and the UK, month-first for the US; a number with no way to tell is refused."""
    s = squash(raw)
    if not s or s.lower() in ("n/a", "tbc", "-"):
        return "", None
    s = re.sub(r"[ T]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?$", "", s)      # a time of day after the date is dropped
    if re.fullmatch(r"\d{5}\.\d+", s):                                                  # an Excel serial with a fraction (44305.0, 44305.5)
        s = s.split(".")[0]
    try:
        if re.fullmatch(r"\d{8}", s):
            return datetime.date(int(s[:4]), int(s[4:6]), int(s[6:])).isoformat(), None
        if re.fullmatch(r"\d{5}", s):
            n = int(s)
            if 30000 <= n <= 60000:
                return (datetime.date(1899, 12, 30) + datetime.timedelta(days=n)).isoformat(), None
            return "", "BAD_DATE"
        m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
        if m:
            return datetime.date(int(m[1]), int(m[2]), int(m[3])).isoformat(), None
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})", s)
        if m:
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            y = y + 2000 if y < 100 else y
            if a > 12:
                d, mo = a, b
            elif b > 12:
                d, mo = b, a
            elif a == b:
                d, mo = a, b
            elif country == "United States":
                mo, d = a, b
            elif country in ("Australia", "United Kingdom"):
                d, mo = a, b
            else:
                return "", "AMBIGUOUS_DATE"
            return datetime.date(y, mo, d).isoformat(), None
        toks = re.findall(r"[A-Za-z]+|\d+", s)
        mon = next((MONTHS[t[:3].lower()] for t in toks if t.isalpha() and t[:3].lower() in MONTHS), None)
        nums = [int(t) for t in toks if t.isdigit()]
        if mon and len(nums) == 2:
            day, y = (nums[1], nums[0]) if nums[0] > 31 else (nums[0], nums[1])
            y = y + 2000 if y < 100 else y
            return datetime.date(y, mon, day).isoformat(), None
    except ValueError:
        return "", "BAD_DATE"
    return "", "BAD_DATE"


def parse_money(raw, country):
    """-> (number_string, currency, problem)."""
    s = squash(raw)
    if not s or s.lower() in ("tbc", "n/a", "na", "-"):
        return "", "", None
    cur = None
    low = s.lower()
    if "£" in s or "gbp" in low:
        cur = "GBP"
    elif "us$" in low or "usd" in low:
        cur = "USD"
    elif "a$" in low or "au$" in low or "aud" in low:
        cur = "AUD"
    elif "$" in s:
        cur = {"Australia": "AUD", "United States": "USD"}.get(country)
        if cur is None:
            return "", "", "AMBIGUOUS_CURRENCY"
    num = re.sub(r"[^\d.,]", "", s)
    if not num:
        return "", "", "BAD_VALUE"
    if re.search(r",\d{2}$", num) and "." in num[:-3]:       # 1.234,50
        num = num.replace(".", "").replace(",", ".")
    else:
        num = num.replace(",", "")
    try:
        val = "%.2f" % float(num)
    except ValueError:
        return "", "", "BAD_VALUE"
    if cur is None:
        cur = CURRENCY.get(country, "")
        if not cur:
            return val, "", "AMBIGUOUS_CURRENCY"
    return val, cur, None


# ------------------------------------------------------------------ one row
class Row:
    __slots__ = ("src", "first", "last", "company", "email", "phone", "country", "city", "joined", "value", "currency", "flags", "notes", "rawdate")


def normalise(src, cells):
    """cells: dict of canonical column -> raw text. Returns a Row with problems listed in .flags and moves in .notes."""
    r = Row()
    r.src, r.flags, r.notes = src, [], []
    g = lambda k: fix_mojibake(squash(cells.get(k, "")))
    name_raw, comp_raw = g("name"), g("company")
    if name_raw and has_suffix(name_raw) and not has_suffix(comp_raw):
        name_raw, comp_raw = comp_raw, name_raw
        r.notes.append("name and company columns were swapped; put back")
    r.first, r.last, fl = parse_name(name_raw)
    r.flags += fl
    r.company = company_canon(comp_raw)
    email_raw, phone_raw, note_raw = g("email"), g("phone"), cells.get("notes", "")
    country_raw, city_raw = g("country"), g("city")
    # values in the wrong column
    if "@" in phone_raw and not parse_email(email_raw)[0]:
        email_raw, phone_raw = phone_raw, (email_raw if re.search(r"\d", email_raw) else "")
        r.notes.append("email and phone columns were swapped; put back")
    if not parse_email(email_raw)[0]:
        m = EMAIL_FIND.search(note_raw or "")
        if m:
            email_raw = m.group(0)
            r.notes.append("email found in the notes column; moved")
    r.email, prob = parse_email(email_raw)
    if prob:
        r.flags.append(prob)
    if not phone_raw:
        m = PHONE_FIND.search(note_raw or "")
        if m:
            phone_raw = m.group(0)
            r.notes.append("phone found in the notes column; moved")
    country = parse_country(country_raw)
    if country_raw and not country and parse_country(city_raw):
        country_raw, city_raw = city_raw, country_raw
        country = parse_country(country_raw)
        r.notes.append("country and city columns were swapped; put back")
    elif country_raw and not country:
        if not city_raw:
            city_raw = country_raw
            r.notes.append("city was typed in the country column; moved")
        else:
            r.flags.append("BAD_COUNTRY")
    r.phone, pc, prob = parse_phone(phone_raw, country)
    if prob:
        r.flags.append(prob)
    if country and pc and country != pc:
        r.flags.append("COUNTRY_MISMATCH")
    if not country:
        if pc:
            country = pc
        elif SUFFIX_RE.search(r.company or ""):
            suf = SUFFIX_RE.search(r.company).group(1).lower()
            country = {"pty ltd": "Australia", "ltd": "United Kingdom", "inc": "United States", "llc": "United States"}.get(suf, "")
    r.country = country
    r.city = title_words(city_raw) if city_raw else ""
    r.rawdate = g("joined")
    r.joined, prob = parse_date(g("joined"), country)
    if prob:
        r.flags.append(prob)
    r.value, r.currency, prob = parse_money(g("value"), country)
    if prob:
        r.flags.append(prob)
    return r



NUMERIC_DATE = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})$")


def date_order(raw):
    """-> 'dmy' (day must come first: first number above 12), 'mdy' (second number above 12), 'amb' (both 12 or less and different) or None."""
    m = NUMERIC_DATE.match(squash(raw))
    if not m:
        return None
    a, b = int(m[1]), int(m[2])
    if a > 12 and b <= 12:
        return "dmy"
    if b > 12 and a <= 12:
        return "mdy"
    if a <= 12 and b <= 12 and a != b:
        return "amb"
    return None


def resolve_mixed_dates(rows):
    """ROUND 10. Within one country a file should use one day/month order. Count rows that PROVE day-first and rows that PROVE month-first.
    If both kinds exist for a country, no ambiguous date of that country is guessed: it is left blank and listed for a person.
    -> {country: {"day_first": n, "month_first": n, "mixed": bool, "sent_to_human": n}}"""
    ev = {}
    for r in rows:
        k = date_order(r.rawdate) if r.country else None
        if k in ("dmy", "mdy"):
            ev.setdefault(r.country, {"dmy": 0, "mdy": 0})[k] += 1
    report = {}
    for country, e in ev.items():
        mixed = e["dmy"] > 0 and e["mdy"] > 0
        sent = 0
        if mixed:
            for r in rows:
                if r.country == country and date_order(r.rawdate) == "amb":
                    r.joined = ""
                    r.flags = [f for f in r.flags if f not in ("AMBIGUOUS_DATE", "BAD_DATE")] + ["MIXED_DATE_ORDER"]
                    sent += 1
        report[country] = {"day_first": e["dmy"], "month_first": e["mdy"], "mixed": mixed, "sent_to_human": sent}
    return report


# ------------------------------------------------------------------ de-duplication
def first_compat(a, b):
    a, b = fold(a), fold(b)
    return (not a) or (not b) or a == b or (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b)) or edit1(a, b)


def last_compat(a, b):
    a, b = fold(a), fold(b)
    return (not a) or (not b) or edit1(a, b)


def near_names(a, b):
    """ROUND 9 RULE: two different first names that are one edit apart (Jon / Jan, Mia / Mya). Not an initial against a full name."""
    a, b = fold(a), fold(b)
    return bool(a) and bool(b) and a != b and len(a) > 1 and len(b) > 1 and edit1(a, b)


def email_match(a, b):
    return bool(a) and a == b


def company_key(c):
    return fold(SUFFIX_RE.sub("", c or ""))


class Cluster:
    def __init__(self, row):
        self.rows = [row]

    def vals(self, f):
        return {getattr(r, f) for r in self.rows if getattr(r, f)}


def clusters_conflict(a, b):
    if a.vals("email") and b.vals("email") and not (a.vals("email") & b.vals("email")):
        return "different emails"
    if a.vals("country") and b.vals("country") and not (a.vals("country") & b.vals("country")):
        return "different countries"
    for x in a.rows:
        for y in b.rows:
            if near_names(x.first, y.first) and not email_match(x.email, y.email):
                return "near-identical first names without an email match"
            if not last_compat(x.last, y.last) or not first_compat(x.first, y.first):
                return "names do not match"
    return None


GENERIC_BOX = {"info", "accounts", "admin", "office", "sales", "hello", "billing", "support", "contact", "enquiries", "orders", "team", "mail"}


def shared_emails(rows):
    """An address is a shared mailbox when its local part is a role word, or when the file itself shows it with two different surnames."""
    seen, shared = {}, set()
    for r in rows:
        if r.email:
            if r.email.split("@")[0] in GENERIC_BOX:
                shared.add(r.email)
            if fold(r.last):
                seen.setdefault(r.email, []).append(r.last)
    for e, lasts in seen.items():
        if any(not last_compat(x, y) for i, x in enumerate(lasts) for y in lasts[i + 1:]):
            shared.add(e)
    return shared


def pair_rule(a, b, shared=frozenset()):
    """-> (rule, blocked_reason). rule None = not a candidate."""
    same_email = a.email and a.email == b.email
    if same_email:
        if a.email in shared and not (fold(a.last) and fold(b.last) and fold(a.first) and fold(b.first)):
            return None, "shared mailbox %s and a name is missing, so not safe to merge" % a.email
        if last_compat(a.last, b.last) and first_compat(a.first, b.first):
            return "same email, compatible name", None
        return None, "shared mailbox: same email %s, different people" % a.email
    if a.phone and a.phone == b.phone and fold(a.last) and fold(b.last):
        if last_compat(a.last, b.last) and first_compat(a.first, b.first):
            if near_names(a.first, b.first):
                return None, "same phone and surname but near-identical first names (%s / %s) and no email match" % (a.first, b.first)
            if a.email and b.email:
                return None, "same phone and surname but two different emails (%s / %s)" % (a.email, b.email)
            return "same phone, same surname, compatible first name", None
        return None, None
    if fold(a.first) and fold(a.first) == fold(b.first) and fold(a.last) and fold(a.last) == fold(b.last) and company_key(a.company) and company_key(a.company) == company_key(b.company):
        if a.email and b.email:
            return None, "same name and company but two different emails (%s / %s)" % (a.email, b.email)
        return "same first name, surname and company", None
    if fold(a.last) and fold(a.last) == fold(b.last) and company_key(a.company) and company_key(a.company) == company_key(b.company) and edit1(fold(a.first), fold(b.first)) and fold(a.first) != fold(b.first) and a.email and b.email and a.email != b.email:
        return None, "near-identical first names, same surname and company, different emails (%s / %s)" % (a.email, b.email)
    return None, None


def dedupe(rows):
    """-> (clusters in first-row order, merge log, refused pairs)."""
    by = {}
    for r in rows:
        for key in (("e", r.email), ("p", r.phone), ("n", fold(r.last), company_key(r.company))):
            if key[1]:
                by.setdefault(key, []).append(r)
    pairs = {}
    for lst in by.values():
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                pairs[(lst[i].src, lst[j].src)] = (lst[i], lst[j])
    order = {"same email, compatible name": 0, "same phone, same surname, compatible first name": 1, "same first name, surname and company": 2}
    cands, refused = [], []
    shared = shared_emails(rows)
    for key in sorted(pairs):
        a, b = pairs[key]
        rule, why = pair_rule(a, b, shared)
        if rule:
            cands.append((order[rule], key, rule))
        elif why:
            refused.append((a.src, b.src, why))
    cl = {r.src: Cluster(r) for r in rows}
    log = []
    for _, (sa, sb), rule in sorted(cands):
        ca, cb = cl[sa], cl[sb]
        if ca is cb:
            continue
        why = clusters_conflict(ca, cb)
        if why:
            refused.append((sa, sb, "would join rows that conflict (%s)" % why))
            continue
        ca.rows += cb.rows
        for r in cb.rows:
            cl[r.src] = ca
        log.append((sa, sb, rule))
    seen, out = set(), []
    for r in rows:
        c = cl[r.src]
        if id(c) not in seen:
            seen.add(id(c)); out.append(c)
    return out, log, refused


def pick(values, email_local, rows_field_name=None):
    """Choose one value from several non-blank ones. -> (value, conflict list)."""
    distinct = []
    for v in values:
        if v not in distinct:
            distinct.append(v)
    if len(distinct) <= 1:
        return (distinct[0] if distinct else ""), []
    best = sorted(distinct, key=lambda v: (-values.count(v), distinct.index(v)))
    if email_local:
        for v in distinct:
            if fold(v) and fold(v) in email_local:
                return v, distinct
    return best[0], distinct


def merge(cluster):
    rows = sorted(cluster.rows, key=lambda r: r.src)
    out, conflicts, filled = {}, [], []
    email = pick([r.email for r in rows if r.email], "")[0]
    local = fold(email.split("@")[0]) if email else ""
    for f in ("first", "last", "company", "email", "phone", "country", "city", "joined", "value", "currency"):
        vals = [getattr(r, f) for r in rows if getattr(r, f)]
        v, dis = pick(vals, local if f in ("first", "last") else "")
        out[f] = v
        if dis:
            conflicts.append("%s: %s (kept %s)" % (f, " / ".join(dis), v))
        if len(rows) > 1 and v and getattr(rows[0], f) != v:
            filled.append(f)
    flags = []
    for r in rows:
        for fl in r.flags:
            # a problem on one row is moot when another row of the same contact supplies the value
            gone = {"BAD_EMAIL": out["email"], "BAD_PHONE": out["phone"], "AMBIGUOUS_DATE": out["joined"], "MIXED_DATE_ORDER": out["joined"], "BAD_DATE": out["joined"],
                    "AMBIGUOUS_CURRENCY": out["value"] and out["currency"], "BAD_VALUE": out["value"],
                    "MISSING_LAST_NAME": out["last"], "COUNTRY_MISMATCH": "", "BAD_COUNTRY": out["country"]}.get(fl, "")
            if not gone and fl not in flags:
                flags.append(fl)
    if not out["first"] and not out["last"]:
        flags.append("MISSING_NAME")
    if not out["company"]:
        flags.append("MISSING_COMPANY")
    if not out["email"] and "BAD_EMAIL" not in flags:
        flags.append("MISSING_EMAIL")
    if conflicts:
        flags.append("FIELD_CONFLICT")
    return out, flags, conflicts, filled, rows


# ------------------------------------------------------------------ io
SEPARATORS = (",", ";", "\t", "|")


def map_header(h):
    """ROUND 10: a header text -> one of name/company/email/phone/country/city/joined/value/notes, or '' for a column we do not use.
    Exact aliases first (round 9), then word rules for the many ways a system names the same column. Returns '' when unsure."""
    k = re.sub(r"[^a-z]", "", h.lower())
    if k in ALIASES:
        return ALIASES[k]
    words = set(re.findall(r"[a-z]+", re.sub(r"\(.*?\)", " ", h.lower()))) | set(re.findall(r"[a-z]+", h.lower().replace("-", "")))
    k2 = re.sub(r"[^a-z]", "", re.sub(r"\(.*?\)", "", h.lower()))
    if k2 in ALIASES:
        return ALIASES[k2]
    if "email" in k2 or "mail" in words:
        return "email"
    if words & {"phone", "mobile", "tel", "telephone", "cell"} or "phone" in k2 or "mobile" in k2:
        return "phone"
    if words & {"company", "organisation", "organization", "business", "employer", "firm"} or "organi" in k2 or "company" in k2:
        return "company"
    if words & {"country", "nation"}:
        return "country"
    if words & {"city", "town", "suburb"} or "city" in k2 or "town" in k2:
        return "city"
    if words & {"joined", "signup", "signed", "since", "registered"} or "signup" in k2 or "joined" in k2:
        return "joined"
    if words & {"value", "amount", "spend", "spent", "revenue", "total"} or "ordervalue" in k2 or "orderamount" in k2:
        return "value"
    if words & {"note", "notes", "comment", "comments", "remarks", "remark"}:
        return "notes"
    if "name" in words or k2.endswith("name"):
        return "name"
    return ""


def decode_bytes(raw):
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def find_header(text):
    """-> (separator, header_record_index, columns) or None. Tries each separator on the first 15 records; the header is the first record
    in which at least 3 columns are recognised (one of them name, email or company). Records above it (titles, blank lines) are skipped."""
    best = None
    for si, sep in enumerate(SEPARATORS):
        rdr = csv.reader(io.StringIO(text, newline=""), delimiter=sep)
        for ri, rec in enumerate(rdr):
            if ri >= 15:
                break
            cols = [map_header(h) for h in rec]
            known = [c for c in cols if c]
            if (len(known) >= 3 and set(known) & {"name", "email", "company"}) or (len(known) == 2 and "email" in known and set(known) & {"name", "company"}):
                score = (len(known), -si)
                if best is None or score > best[0]:
                    best = (score, sep, ri, cols)
                break
    return None if best is None else (best[1], best[2], best[3])


def is_repeat_header(rec, cols):
    seen = [map_header(x) for x in rec]
    return len([s for s in seen if s]) >= 3 and [s for s in seen if s] == [c for c in cols if c][:len([s for s in seen if s])]


SKIP_JUNK = True           # skip repeated header lines, total lines and single-cell lines below the data (listed in the change log)
TOTAL_RE = re.compile(r"^\s*(grand\s+|sub\s*-?)?totals?\s*:?\s*$", re.I)


def read_table(path):
    """-> (rows, info). rows: list of (record number, cells); record numbers count every record after the header line (blank lines and
    junk included). info: separator, header position, columns not used, rows skipped as repeated headers or totals."""
    text = decode_bytes(open(path, "rb").read())
    found = find_header(text)
    if found is None:
        head = next(csv.reader(io.StringIO(text, newline="")), [])
        return [], {"error": "no header row recognised", "first_record": head[:6]}
    sep, hi, cols = found
    rdr = csv.reader(io.StringIO(text, newline=""), delimiter=sep)
    raw_head = None
    rows, skipped, ndata = [], [], 0
    for ri, rec in enumerate(rdr):
        if ri < hi:
            continue
        if ri == hi:
            raw_head = rec
            continue
        i = ri - hi
        if not any(c.strip() for c in rec):
            continue
        if SKIP_JUNK and is_repeat_header(rec, cols):
            skipped.append((i, "repeated header row skipped"))
            continue
        nonempty = [c for c in rec if c.strip()]
        if SKIP_JUNK and len(nonempty) <= 2 and any(TOTAL_RE.match(x) for x in rec):
            skipped.append((i, "total row skipped"))
            continue
        if SKIP_JUNK and len(nonempty) <= 1 and len(rec) <= 1:
            skipped.append((i, "single-cell line below the data skipped"))
            continue
        cells = {}
        for c, v in zip(cols, rec):
            if c and c not in cells:
                cells[c] = v
        if SKIP_JUNK and not any(squash(cells.get(k, "")) for k in ("name", "company", "email", "phone")):
            skipped.append((i, "row with no name, company, email or phone (for example an unlabelled total) skipped"))
            continue
        rows.append((i, cells))
    unused = [h for h, c in zip(raw_head, cols) if not c]
    dup = [h for j, (h, c) in enumerate(zip(raw_head, cols)) if c and c in cols[:j]]
    return rows, {"separator": {",": "comma", ";": "semicolon", "\t": "tab", "|": "pipe"}[sep], "header_record": hi + 1, "columns_not_used": unused,
                  "duplicate_columns_ignored": dup, "skipped": skipped}


def read_rows(path):
    return read_table(path)[0]


def col_letter(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, sheets):
    """Shared writer (datajob/xlsxw.py): shared strings, numbers as numbers for order_value."""
    from .xlsxw import write_xlsx as w
    w(path, sheets, numeric=("order_value",))


REASON_TEXT = {
    "MISSING_LAST_NAME": "only one name word; surname unknown", "MISSING_NAME": "no name on any row of this contact",
    "MISSING_COMPANY": "no company", "MISSING_EMAIL": "no email on any row", "BAD_EMAIL": "email present but not a valid address",
    "BAD_PHONE": "phone number could not be read as a valid number", "AMBIGUOUS_DATE": "day/month order unknowable (no country)",
    "MIXED_DATE_ORDER": "this file writes dates both day-first and month-first for this country; day and month of this date cannot be told apart, left blank",
    "BAD_DATE": "date could not be read", "AMBIGUOUS_CURRENCY": "currency unknown ($ with no country)", "BAD_VALUE": "amount could not be read",
    "COUNTRY_MISMATCH": "country column disagrees with the phone number", "BAD_COUNTRY": "country text not recognised",
    "FIELD_CONFLICT": "rows of this contact disagree on a value; one kept, see list",
}


def clean(inp, outdir, stem="contacts_clean"):
    src_rows, info = read_table(inp)
    if not src_rows and info.get("error"):
        raise ValueError(info["error"])
    rows = [normalise(i, c) for i, c in src_rows]
    date_report = resolve_mixed_dates(rows)
    clusters, mlog, refused = dedupe(rows)
    outs, needs, changelog = [], [], []
    raw_by = {i: c for i, c in src_rows}
    for n, cl in enumerate(clusters, 1):
        o, flags, conflicts, filled, crow = merge(cl)
        o["first_name"], o["last_name"], o["order_value"] = o.pop("first"), o.pop("last"), o.pop("value")
        cid = "C%04d" % n
        srcs = [r.src for r in crow]
        o.update(contact_id=cid, source_rows=";".join(map(str, srcs)), review=";".join(flags))
        outs.append(o)
        if len(crow) > 1:
            rules = sorted({rule for a, b, rule in mlog if a in srcs and b in srcs})
            changelog.append([cid, ";".join(map(str, srcs)), " + ".join(rules), "kept %s %s / %s" % (o["first_name"], o["last_name"], o["email"] or "no email"),
                              ", ".join(filled) or "none", " | ".join(conflicts) or "none"])
        for r in crow:
            for note in r.notes:
                changelog.append([cid, str(r.src), "column fix: " + note, "", "", ""])
        for fl in flags:
            detail = "; ".join(conflicts) if fl == "FIELD_CONFLICT" else ""
            needs.append([cid, ";".join(map(str, srcs)), fl, REASON_TEXT.get(fl, fl), detail])
    cid_of = {r.src: o["contact_id"] for cl, o in zip(clusters, outs) for r in cl.rows}
    final = {r.src: id(cl) for cl in clusters for r in cl.rows}
    refused = [t for t in refused if final[t[0]] != final[t[1]]]
    for a, b, why in refused:
        needs.append([cid_of[a] + " / " + cid_of[b], "%d;%d" % (a, b), "POSSIBLE_DUPLICATE", "not merged: " + why, ""])
        for cid in (cid_of[a], cid_of[b]):
            o = next(x for x in outs if x["contact_id"] == cid)
            if "POSSIBLE_DUPLICATE" not in o["review"]:
                o["review"] = (o["review"] + ";" if o["review"] else "") + "POSSIBLE_DUPLICATE"
    for i, why in info.get("skipped", []):
        changelog.append(["", str(i), "row skipped: " + why, "", "", ""])
    os.makedirs(outdir, exist_ok=True)
    table = [[o[c] for c in OUT_COLS] for o in outs]
    with open(os.path.join(outdir, stem + ".csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n"); w.writerow(OUT_COLS); w.writerows(table)
    ch_cols = ["contact_id", "source_rows_merged", "why_merged", "kept", "blank_fields_filled_from_other_rows", "conflicts_between_rows"]
    nh_cols = ["contact_id", "source_rows", "code", "what_is_wrong", "detail"]
    for name, cols, data in (("change_log.csv", ch_cols, changelog), ("needs_human.csv", nh_cols, needs)):
        with open(os.path.join(outdir, name), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, lineterminator="\r\n"); w.writerow(cols); w.writerows(data)
    write_xlsx(os.path.join(outdir, stem + ".xlsx"), [("Cleaned", OUT_COLS, table), ("Change log", ch_cols, changelog), ("Needs a human", nh_cols, needs)])
    fixes = [c for c in changelog if c[2].startswith("column fix")]
    skipped = [c for c in changelog if c[2].startswith("row skipped")]
    review_rows = sum(1 for o in outs if o["review"])
    summary = {"source_rows": len(rows), "output_rows": len(outs), "rows_merged_away": len(rows) - len(outs),
               "merge_groups": len(changelog) - len(fixes) - len(skipped), "junk_rows_skipped": len(skipped), "rows_needing_a_human": review_rows,
               "pairs_refused_not_merged": len(refused), "wrong_column_values_moved": len(fixes),
               "date_order_by_country": date_report}
    with open(os.path.join(outdir, "run_summary.json"), "w", encoding="utf8") as f:
        json.dump(summary, f, indent=1)
    return outs, needs, changelog, summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--stem", default="contacts_clean")
    a = ap.parse_args()
    print(json.dumps(clean(a.inp, a.outdir, a.stem)[3]))
