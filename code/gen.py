#!/usr/bin/env python3
"""gen.py - builds a messy contact spreadsheet AND its truth table from a fixed seed. Standard library only, no network.

Every person and company is invented from syllables; every email uses an example.com/.org/.net address; phone numbers are
made-up digits (UK and US follow the ranges reserved for fiction). The file is messy on purpose: duplicate rows with small
differences, three date conventions, phones of three countries, stray whitespace and case, merged name fields, currency as text,
values in the wrong column, mojibake, blank required cells. Decoy pairs that look like duplicates but are different people are
planted too (siblings, namesakes, a shared mailbox, near-identical first names), because wrongly merging them is the costly error.

usage: python gen.py --seed 101 --outdir data/dev
writes: messy.csv (what a buyer would send), truth_rows.csv (source row -> true contact), truth_contacts.csv (the right answer)
"""
import argparse, csv, datetime, os, random, unicodedata

SA = ["bra", "ken", "tal", "mor", "vel", "sar", "den", "lio", "qui", "fen", "hal", "ros", "tem", "gar", "nol", "pir", "wex",
      "jun", "cal", "dor", "bel", "mar", "vin", "kor", "sel", "tor", "lan", "fio", "ber", "ash"]
SB = ["den", "lin", "vor", "sha", "mer", "ton", "ley", "ran", "dis", "bor", "kin", "wen", "tas", "rol", "fir", "nex", "gan",
      "lor", "pel", "sim", "ver", "dal", "mon", "tis"]
ACC = {"e": ["é", "è"], "u": ["ü"], "o": ["ö", "ø"], "n": ["ñ"], "c": ["ç"], "a": ["å"]}
WORDS = ["Works", "Labs", "Supply", "Partners", "Group", "Foods", "Logistics", "Studio", "Freight", "Print", "Trading", "Systems", ""]
CITIES = {
    "Australia": ["Sydney", "Brisbane", "Perth", "Adelaide", "Hobart", "Darwin", "Canberra", "Newcastle", "Wollongong", "Cairns"],
    "United Kingdom": ["Leeds", "Bristol", "Manchester", "Sheffield", "Cardiff", "Glasgow", "Nottingham", "Norwich", "York", "Leicester"],
    "United States": ["Denver", "Austin", "Portland", "Columbus", "Tucson", "Raleigh", "Omaha", "Boise", "Salt Lake City", "Kansas City"],
}
CUR = {"Australia": "AUD", "United Kingdom": "GBP", "United States": "USD"}
SUFFIX = {"Australia": ["Pty Ltd"], "United Kingdom": ["Ltd"], "United States": ["Inc", "LLC"]}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FULLM = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
HEADER = ["Name", "Company", "Email", "Phone", "Country", "City", "Joined", "Order Value", "Notes"]
TRUTH_COLS = ["contact_id", "first_name", "last_name", "company", "email", "phone", "country", "city", "joined", "order_value", "currency"]


def cap(s):
    return s[:1].upper() + s[1:]


def fold(s):
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).replace("ø", "o")


def word(rng, accent_p=0.0, three=False):
    w = rng.choice(SA) + rng.choice(SB) + (rng.choice(SB) if three else "")
    if rng.random() < accent_p:
        spots = [i for i, ch in enumerate(w) if i > 0 and ch in ACC]
        if spots:
            i = rng.choice(spots)
            w = w[:i] + rng.choice(ACC[w[i]]) + w[i + 1:]
    return cap(w)


def surname(rng):
    r = rng.random()
    w = word(rng, 0.06)
    if r < 0.05:
        return "Mc" + w
    if r < 0.10:
        return "O'" + w
    if r < 0.16:
        return w + "-" + word(rng)
    return w


def slug(s):
    return "".join(ch for ch in fold(s).lower() if ch.isalnum())


class Phones:
    def __init__(self, rng):
        self.rng, self.used = rng, set()

    def new(self, country):
        r = self.rng
        while True:
            if country == "Australia":
                if r.random() < 0.6:
                    p = "+614" + "9" + "".join(r.choice("0123456789") for _ in range(7))
                else:
                    p = "+61" + r.choice("2378") + "5550" + "".join(r.choice("0123456789") for _ in range(4))
            elif country == "United Kingdom":
                if r.random() < 0.5:
                    p = "+447700900" + "".join(r.choice("0123456789") for _ in range(3))
                else:
                    p = "+44207946" + "0" + "".join(r.choice("0123456789") for _ in range(3))
            else:
                p = "+1" + r.choice(["415", "212", "303", "512", "206", "617", "312", "404", "602", "503", "801", "913"]) + "55501" + "".join(r.choice("0123456789") for _ in range(2))
            if p not in self.used:
                self.used.add(p)
                return p


def build_contacts(rng, n_base):
    ph = Phones(rng)
    cons = []

    def make(country=None):
        country = country or rng.choices(["Australia", "United Kingdom", "United States"], [45, 25, 30])[0]
        first, last = word(rng, 0.08), surname(rng)
        cw = word(rng, 0.0, rng.random() < 0.3)
        extra = rng.choice(WORDS)
        company = cw + (" " + extra if extra else "") + " " + rng.choice(SUFFIX[country])
        d0 = datetime.date(2019, 1, 1) + datetime.timedelta(days=rng.randrange(0, 365 * 7))
        val = round(rng.lognormvariate(6.2, 1.0), 2)
        val = min(max(val, 15.0), 9800.0)
        if rng.random() < 0.25:
            val = float(round(val))
        c = {"first": first, "last": last, "company": company, "country": country, "city": rng.choice(CITIES[country]),
             "phone": ph.new(country), "joined": d0, "value": "%.2f" % val, "currency": CUR[country]}
        c["email"] = make_email(rng, c)
        return c

    for _ in range(n_base):
        cons.append(make())
    # decoys: look like duplicates, are different people
    for _ in range(25):  # siblings: same company and last name, different first name
        a = rng.choice(cons)
        b = dict(a); b["first"] = word(rng, 0.05)
        b["phone"] = a["phone"] if rng.random() < 0.5 else ph.new(a["country"])
        b["email"] = make_email(rng, b); b["value"] = "%.2f" % rng.uniform(20, 3000)
        b["joined"] = datetime.date(2019, 1, 1) + datetime.timedelta(days=rng.randrange(0, 365 * 7)); cons.append(b)
    for _ in range(25):  # namesakes: same first and last name, another company
        a = rng.choice(cons)
        b = make(); b["first"], b["last"] = a["first"], a["last"]; b["email"] = make_email(rng, b); cons.append(b)
    for _ in range(20):  # shared mailbox: two people, one address
        a = rng.choice(cons)
        b = dict(a); b["first"], b["last"] = word(rng), surname(rng); b["phone"] = ph.new(a["country"])
        addr = "accounts@%s.example.com" % slug(a["company"])
        a["email"] = b["email"] = addr; b["value"] = "%.2f" % rng.uniform(20, 3000); cons.append(b)
    for _ in range(10):  # twins: first names one letter apart, same company, same switchboard number, own emails
        a = rng.choice(cons)
        b = dict(a); b["first"] = a["first"][:-1] + rng.choice([x for x in "aeiouy" if x != a["first"][-1]])
        b["email"] = make_email(rng, b); b["value"] = "%.2f" % rng.uniform(20, 3000); cons.append(b)
    rng.shuffle(cons)
    for i, c in enumerate(cons, 1):
        c["id"] = "T%04d" % i
    return cons


def make_email(rng, c):
    f, l, s = slug(c["first"]), slug(c["last"]), slug(c["company"].rsplit(" ", 2)[0] if c["company"].endswith("Pty Ltd") else c["company"].rsplit(" ", 1)[0])
    local = rng.choice(["%s.%s" % (f, l), "%s.%s" % (f, l), "%s%s" % (f[0], l), "%s_%s" % (f, l), "%s%s" % (f, l)])
    return "%s@%s.%s" % (local, s, rng.choice(["example.com", "example.com", "example.org", "example.net"]))


# ------------------------------------------------------------------ messy rendering
def mojibake(s):
    return s.encode("utf-8").decode("cp1252", errors="replace")


def ws(rng, s, p=0.07):
    if s and rng.random() < p:
        return rng.choice([" ", "  ", "\t"]) * 1 + s + rng.choice([" ", "  ", ""])
    return s


def r_name(rng, c, moji):
    f, l = c["first"], c["last"]
    r = rng.random()
    if r < 0.55:
        s = f + " " + l
    elif r < 0.70:
        s = l + ", " + f
    elif r < 0.78:
        s = (f + " " + l).upper()
    elif r < 0.85:
        s = (f + " " + l).lower()
    elif r < 0.89:
        s = rng.choice(["Dr", "Mr", "Ms", "Mrs", "Prof"]) + " " + f + " " + l
    else:
        s = f + "  " + l if rng.random() < 0.5 else f + " " + l
    if moji:
        s = mojibake(s)
    return ws(rng, s)


def r_company(rng, c, moji):
    s = c["company"]
    r = rng.random()
    suf = "Pty Ltd" if s.endswith("Pty Ltd") else s.rsplit(" ", 1)[1]
    base = s[: -len(suf) - 1]
    if r < 0.60:
        out = s
    elif r < 0.72:
        out = s.upper()
    elif r < 0.80:
        out = s.lower()
    elif r < 0.90:
        v = {"Pty Ltd": ["Pty. Ltd.", "PTY LTD", "pty ltd", "Pty Limited"], "Ltd": ["Ltd.", "Limited", "LTD"],
             "Inc": ["Inc.", "INC", "Incorporated"], "LLC": ["L.L.C.", "LLC.", "Llc"]}[suf]
        out = base + " " + rng.choice(v)
    else:
        out = s.replace(" ", "  ", 1) if " " in s else s
    return ws(rng, mojibake(out) if moji else out)


def r_email(rng, e):
    r = rng.random()
    if r < 0.60:
        s = e
    elif r < 0.68:
        s = e.upper()
    elif r < 0.75:
        s = e.title()
    elif r < 0.79:
        s = " " + e + " "
    elif r < 0.82:
        s = "<" + e + ">"
    elif r < 0.86:
        s = "mailto:" + e
    elif r < 0.90:
        s = e.replace("@", " (at) ")
    else:
        s = e
    return s


def r_phone(rng, p, country):
    d = p[1:]
    if p.startswith("+61"):
        n = p[3:]
        mob = n[0] == "4"
        opts = (["0%s %s %s" % (n[:3], n[3:6], n[6:]), "0%s-%s-%s" % (n[:3], n[3:6], n[6:]), "0" + n, "+61 %s %s %s" % (n[:3], n[3:6], n[6:]),
                 "61" + n, "+61 (0)%s %s %s" % (n[:3], n[3:6], n[6:])] if mob else
                ["(0%s) %s %s" % (n[0], n[1:5], n[5:]), "0%s %s %s" % (n[0], n[1:5], n[5:]), "0" + n, "+61 %s %s %s" % (n[0], n[1:5], n[5:]),
                 "+61%s" % n, "0%s-%s-%s" % (n[0], n[1:5], n[5:])])
    elif p.startswith("+44"):
        n = p[3:]
        mob = n[0] == "7"
        opts = (["0%s %s" % (n[:4], n[4:]), "0" + n, "+44 %s %s" % (n[:4], n[4:]), "+44 (0)%s %s" % (n[:4], n[4:]), "44" + n] if mob else
                ["0%s %s %s" % (n[:2], n[2:6], n[6:]), "(0%s) %s %s" % (n[:2], n[2:6], n[6:]), "+44 %s %s %s" % (n[:2], n[2:6], n[6:]), "0" + n, "+44%s" % n])
    else:
        n = p[2:]
        opts = ["(%s) %s-%s" % (n[:3], n[3:6], n[6:]), "%s-%s-%s" % (n[:3], n[3:6], n[6:]), "%s.%s.%s" % (n[:3], n[3:6], n[6:]),
                "%s %s %s" % (n[:3], n[3:6], n[6:]), "+1 %s %s %s" % (n[:3], n[3:6], n[6:]), "1-%s-%s-%s" % (n[:3], n[3:6], n[6:]), n]
    return rng.choice(opts)


def r_country(rng, country):
    v = {"Australia": ["Australia", "Australia", "AU", "Aus", "australia"],
         "United Kingdom": ["United Kingdom", "UK", "U.K.", "GB", "Great Britain", "united kingdom", "England"],
         "United States": ["United States", "USA", "US", "U.S.A.", "United States", "usa"]}[country]
    return rng.choice(v)


def r_city(rng, city):
    r = rng.random()
    s = city.upper() if r < 0.12 else city.lower() if r < 0.25 else city
    return ws(rng, s)


def r_date(rng, d, country):
    r = rng.random()
    if r < 0.20:
        return d.isoformat()
    if r < 0.50:
        return "%02d/%02d/%04d" % ((d.day, d.month, d.year) if country != "United States" else (d.month, d.day, d.year))
    if r < 0.62:
        return "%d %s %d" % (d.day, MONTHS[d.month - 1], d.year)
    if r < 0.70:
        return "%s %d, %d" % (FULLM[d.month - 1], d.day, d.year)
    if r < 0.78:
        return "%02d-%s-%02d" % (d.day, MONTHS[d.month - 1], d.year % 100)
    if r < 0.83:
        return d.strftime("%Y%m%d")
    if r < 0.88:
        return str((d - datetime.date(1899, 12, 30)).days)
    d2 = (d.day, d.month, d.year % 100) if country != "United States" else (d.month, d.day, d.year % 100)
    return "%d/%d/%02d" % d2


def r_value(rng, v, cur, country):
    f = float(v)
    r = rng.random()
    num = "{:,.2f}".format(f)
    sym = {"AUD": "$", "USD": "$", "GBP": "£"}[cur]
    if r < 0.15:
        return v
    if r < 0.40:
        return sym + num
    if r < 0.50:
        return sym + " " + num
    if r < 0.62:
        return {"AUD": "A$", "USD": "US$", "GBP": "£"}[cur] + num
    if r < 0.74:
        return "%s %s" % (cur, num)
    if r < 0.86:
        return "%s %s" % (num, cur)
    if r < 0.93:
        return num
    return ("%d" % f if f == int(f) else v)


NOTES = ["", "", "", "", "", "", "VIP", "called back", "net 30", "newsletter yes", "check address", "met at expo", "left voicemail"]


def render(rng, c, country_for_dates=None):
    """One messy source row for contact c (a dict). Returns the 9 cells."""
    accent = any(ch in "éèüöøñçå" for ch in c["first"] + c["last"])
    moji = accent and rng.random() < 0.6
    name, company = r_name(rng, c, moji), r_company(rng, c, moji)
    email, phone = r_email(rng, c["email"]), r_phone(rng, c["phone"], c["country"])
    country, city = r_country(rng, c["country"]), r_city(rng, c["city"])
    joined, value = r_date(rng, c["joined"], c["country"]), r_value(rng, c["value"], c["currency"], c["country"])
    notes = rng.choice(NOTES)
    r = rng.random()
    if r < 0.015:
        name = ""
    elif r < 0.025:
        name, company = company, name           # swapped columns
    if rng.random() < 0.02:
        company = ""
    r = rng.random()
    if r < 0.04:
        email = ""
    elif r < 0.05:
        notes, email = email, ""                 # address sits in the notes column
    elif r < 0.055:
        email, phone = phone, email              # phone and email swapped
    if rng.random() < 0.05:
        phone = rng.choice(["", "", "N/A", "-"]) if phone and "@" not in phone else phone
    if rng.random() < 0.05:
        country = ""
    if rng.random() < 0.012 and country:
        country, city = city, country           # city typed in the country column
    if rng.random() < 0.06:
        city = ""
    if rng.random() < 0.05:
        joined = ""
    if rng.random() < 0.04:
        value = rng.choice(["", "", "TBC", "n/a"])
    return [name, company, email, phone, country, city, joined, value, notes]


def vary_copy(rng, c):
    """A duplicate row's small differences from the original: blanks, a typo in the first name, a changed email address."""
    d = dict(c)
    d["_blank"] = [k for k in ("phone", "city", "joined", "value", "company", "email") if rng.random() < 0.10]
    if rng.random() < 0.04 and len(d["first"]) > 4:
        i = rng.randrange(1, len(d["first"]) - 2)
        d["first"] = d["first"][:i] + d["first"][i + 1] + d["first"][i] + d["first"][i + 2:]  # two letters swapped
    d["_newmail"] = rng.random() < 0.03
    return d


def build(seed, n_base=1130):
    rng = random.Random(seed)
    cons = build_contacts(rng, n_base)
    rows = []  # (cells, contact id)
    for c in cons:
        copies = 1
        r = rng.random()
        if r < 0.19:
            copies = 2
        elif r < 0.22:
            copies = 3
        for k in range(copies):
            if k == 0:
                cells = render(rng, c)
            else:
                v = vary_copy(rng, c)
                cc = dict(v)
                if v["_newmail"]:
                    cc["email"] = c["email"].replace("@", "2@", 1)
                cells = render(rng, cc)
                idx = {"company": 1, "email": 2, "phone": 3, "city": 5, "joined": 6, "value": 7}
                for key in v["_blank"]:
                    cells[idx[key]] = ""
            rows.append((cells, c["id"]))
    rng.shuffle(rows)
    return cons, rows


def write(seed, outdir):
    cons, rows = build(seed)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "messy.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(HEADER)
        for cells, _ in rows:
            w.writerow(cells)
    with open(os.path.join(outdir, "truth_rows.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(["source_row", "contact_id"])
        for i, (_, cid) in enumerate(rows, 1):
            w.writerow([i, cid])
    with open(os.path.join(outdir, "truth_contacts.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(TRUTH_COLS)
        for c in sorted(cons, key=lambda x: x["id"]):
            w.writerow([c["id"], c["first"], c["last"], c["company"], c["email"], c["phone"], c["country"], c["city"],
                        c["joined"].isoformat(), c["value"], c["currency"]])
    return len(rows), len(cons)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--outdir", required=True)
    a = ap.parse_args()
    print("rows %d, true contacts %d" % write(a.seed, a.outdir))
