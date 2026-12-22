#!/usr/bin/env python3
"""gen_merge.py - two invented exports of the same people that disagree: a CRM export and a mailing-list export. Seeded.
usage: python gen_merge.py --seed N --outdir DIR [--rows 2000]
writes DIR/crm.csv, DIR/list.csv, truth_crm_rows.csv, truth_list_rows.csv, truth_conflicts.csv, truth_people.csv. All names, companies and addresses are invented (example.com/.org/.net)."""
import argparse, csv, os, random

SYL = ["bar", "tel", "mon", "vin", "dor", "kel", "fan", "lur", "pes", "tam", "ros", "nid", "gal", "hov", "ket", "wex", "yar", "zul", "pom", "qua", "mar", "sil", "fen", "tor", "hal", "bren", "cal", "dun", "ell", "gor"]
CITIES = ["Ballarat", "Albury", "Wollongong", "Newcastle", "Hobart", "Cairns", "Townsville", "Bendigo", "Darwin", "Launceston", "Mackay", "Toowoomba"]
OWNERS = ["Wen Tarlo", "Sali Nomber", "Qux Perin", "Dara Velk"]
TAGS = ["trade", "retail", "newsletter", "events", "vip", "pilot"]
DOMS = ["example.com", "example.org", "example.net"]
SUF = ["Pty Ltd", "Ltd", "Pty Limited", "Group"]


def nm(rng, n=None):
    return "".join(rng.choice(SYL) for _ in range(n or rng.choice((2, 3)))).capitalize()


def fmt_phone(rng, nat, style):
    # nat: 9 digits national (AU), e.g. 412345678 or 355501234
    d = "0" + nat
    return [d[:4] + " " + d[4:7] + " " + d[7:], "+61 " + nat[0] + " " + nat[1:5] + " " + nat[5:], "+61" + nat, "(0%s) %s %s" % (nat[0], nat[1:5], nat[5:]), d][style % 5]


def fmt_date(rng, y, m, d, style):
    mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]
    return ["%04d-%02d-%02d" % (y, m, d), "%d/%d/%d" % (d, m, y), "%d %s %d" % (d, mon, y), "%02d.%02d.%04d" % (d, m, y)][style % 4]


def make_person(rng, pid, used):
    while True:
        first, last, comp = nm(rng), nm(rng, 3), nm(rng, 2) + rng.choice((" Supply", " Works", " Studio", " Foods", " Partners", " Systems"))
        if (first, last) not in used:
            used.add((first, last)); break
    dom = comp.lower().replace(" ", "") + "." + rng.choice(DOMS)
    style = rng.randint(0, 3)
    local = [first.lower() + "." + last.lower(), first[0].lower() + last.lower(), first.lower() + "_" + last.lower(), first.lower() + last[0].lower()][style]
    nat = rng.choice(("4", "4", "4", "3", "2", "7")) + "".join(str(rng.randint(0, 9)) for _ in range(8))
    return dict(pid=pid, first=first, last=last, company=comp, suffix=rng.choice(SUF), local=local, dom=dom, nat=nat, city=rng.choice(CITIES),
                status=rng.choice(("Active", "Active", "Active", "Lapsed", "Prospect")), opt=rng.choices(("yes", "no", "unsubscribed"), (80, 10, 10))[0],
                owner=rng.choice(OWNERS), tags=";".join(rng.sample(TAGS, rng.randint(0, 2))), date=(rng.randint(2019, 2026), rng.randint(1, 12), rng.randint(1, 28)))


def typo(rng, s):
    i = rng.randrange(1, max(2, len(s.split("@")[0])))
    return s[:i] + s[i + 1:] if rng.random() < .5 else s[:i] + s[i - 1] + s[i:]


def generate(seed, outdir, rows=2000):
    rng = random.Random(seed)
    os.makedirs(outdir, exist_ok=True)
    used = set()
    n_both = int(rows * 0.70)
    n_only = rows - n_both
    people = [make_person(rng, "P%04d" % i, used) for i in range(n_both + 2 * n_only)]
    both, crm_only, list_only = people[:n_both], people[n_both:n_both + n_only], people[n_both + n_only:]
    # decoys: namesakes (same name, different company and email) one in each file; siblings (same surname and company)
    n1, n2, n3 = n_only * 40 // 600, n_only * 30 // 600, n_only * 20 // 600
    for k in range(n1):
        a, b = crm_only[k], list_only[k]
        b["first"], b["last"] = a["first"], a["last"]
        b["local"] = a["local"] if rng.random() < .3 else b["local"].replace(b["local"], b["first"].lower() + "." + b["last"].lower())
    for k in range(n1, n1 + n2):
        a, b = crm_only[k], list_only[k]
        b["last"], b["company"], b["dom"], b["suffix"] = a["last"], a["company"], a["dom"], a["suffix"]
        b["local"] = b["first"].lower() + "." + b["last"].lower()
    shared = [("info", "Info"), ("accounts", "Accounts"), ("sales", "Sales")]
    for k in range(n1 + n2, n1 + n2 + n3):                 # two different people in two files who both use the company's shared mailbox
        a, b = crm_only[k], list_only[k]
        b["company"], b["dom"], b["suffix"] = a["company"], a["dom"], a["suffix"]
        box = shared[k % 3][0]
        a["email_override"] = b["email_override"] = "%s@%s" % (box, a["dom"])
    crm, lst, tc, tl, conf = [], [], [], [], []
    def email_of(p):
        return p.get("email_override") or "%s@%s" % (p["local"], p["dom"])
    def comp_text(p, style):
        return [p["company"] + " " + p["suffix"], p["company"].upper(), p["company"], p["company"] + " " + p["suffix"].replace("Pty Ltd", "Pty. Ltd.")][style % 4]
    crm_people = both + crm_only
    list_people = both + list_only
    rng.shuffle(crm_people); rng.shuffle(list_people)
    crm_rows, list_rows = {}, {}
    for p in both:
        p["c"], p["l"] = {}, {}
        p["has"] = {"cphone": rng.random() > .06, "lphone": rng.random() < .5, "lcomp": rng.random() < .6}
        p["real"] = email_of(p)
        if rng.random() < 0.08:                                  # one source holds a different, genuine address
            alt = p["first"][0].lower() + p["last"].lower() + "@" + p["dom"]
            if alt == p["real"]:
                alt = p["first"].lower() + p["last"].lower() + "@" + p["dom"]
            side = rng.choice("cl"); p[side]["email"] = alt; conf.append((p["pid"], "email"))
        elif rng.random() < 0.04:
            side = rng.choice("cl"); p[side]["email"] = typo(rng, p["real"]); conf.append((p["pid"], "email"))
        if rng.random() < 0.06:
            side = rng.choice("cl"); p[side]["nat"] = rng.choice("2347") + "".join(str(rng.randint(0, 9)) for _ in range(8))
            if p["has"]["cphone"] and p["has"]["lphone"]:
                conf.append((p["pid"], "phone"))
        if rng.random() < 0.03:
            side = rng.choice("cl"); p[side]["company"] = nm(rng, 2) + " Industries"; p[side]["suffix"] = "Pty Ltd"
            if p["has"]["lcomp"]:
                conf.append((p["pid"], "company"))
        if rng.random() < 0.05:
            side = rng.choice("cl"); p[side]["first"] = p["first"][:rng.randint(3, 4)] if len(p["first"]) > 4 else p["first"]
            if p[side]["first"] != p["first"]:
                conf.append((p["pid"], "name"))
        if rng.random() < 0.06 and p["opt"] == "yes":
            p["l"]["opt"] = "unsubscribed" ; conf.append((p["pid"], "optin"))      # list says unsubscribed, CRM still says yes
        elif rng.random() < 0.05 and p["opt"] == "yes":
            p["c"]["opt"] = "no"; conf.append((p["pid"], "optin"))
        if rng.random() < 0.05:
            p["c"]["email"] = ""                                 # CRM has no email for this person
            conf = [x for x in conf if not (x[0] == p["pid"] and x[1] == "email")]
    def pick(p, side, key):
        return p[side].get(key, p[key])
    for n, p in enumerate(crm_people, 1):
        side = "c" if "c" in p else "c"
        p.setdefault("c", {})
        em = p["c"].get("email", email_of(p)) if "c" in p else email_of(p)
        first, last = pick(p, "c", "first"), p["last"]
        nm_txt = ["%s %s" % (first, last), "%s, %s" % (last, first), "%s %s" % (first.upper(), last.upper()), "%s %s" % (first.lower(), last.lower())][rng.randint(0, 3) if rng.random() < .3 else 0]
        phone = fmt_phone(rng, p["c"].get("nat", p["nat"]), rng.randint(0, 4)) if p.get("has", {}).get("cphone", rng.random() > .06) else ""
        opt = p["c"].get("opt", p["opt"])
        crm.append(["CRM-%05d" % (1000 + n), nm_txt, em if rng.random() > 0.0 else "", phone, comp_text(dict(p, **{k: v for k, v in p["c"].items() if k in ("company", "suffix")}), rng.randint(0, 3)),
                    p["status"], p["owner"], fmt_date(rng, *p["date"], rng.randint(0, 3)), {"yes": "Y", "no": "N", "unsubscribed": "N"}[opt]])
        tc.append([n, p["pid"]])
    for n, p in enumerate(list_people, 1):
        p.setdefault("l", {})
        em = p["l"].get("email", email_of(p))
        first = pick(p, "l", "first")
        lphone = fmt_phone(rng, p["l"].get("nat", p["nat"]), rng.randint(0, 4)) if p.get("has", {}).get("lphone", rng.random() < 0.5) else ""
        opt = p["l"].get("opt", p["opt"])
        optt = {"yes": rng.choice(("yes", "Yes", "subscribed")), "no": "no", "unsubscribed": rng.choice(("unsubscribed", "Unsubscribed", "opted out"))}[opt]
        lst.append([em.upper() if rng.random() < .1 else em, first, p["last"], pick(p, "l", "company") + " " + pick(p, "l", "suffix") if p.get("has", {}).get("lcomp", rng.random() < .6) else "",
                    lphone, optt, fmt_date(rng, p["date"][0], p["date"][1], p["date"][2], rng.randint(0, 3)), p["city"], p["tags"]])
        tl.append([n, p["pid"]])
    with open(os.path.join(outdir, "crm.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n"); w.writerow(["CRM ID", "Full Name", "Email", "Phone", "Company", "Status", "Owner", "Last Contact", "Marketing OK"]); w.writerows(crm)
    with open(os.path.join(outdir, "list.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n"); w.writerow(["Email Address", "First Name", "Last Name", "Company", "Phone", "Status", "Signup Date", "City", "Tags"]); w.writerows(lst)
    for fn, hdr, rowsx in (("truth_crm_rows.csv", ["row", "person"], tc), ("truth_list_rows.csv", ["row", "person"], tl),
                           ("truth_conflicts.csv", ["person", "kind"], sorted(set(conf)))):
        with open(os.path.join(outdir, fn), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n"); w.writerow(hdr); w.writerows(rowsx)
    with open(os.path.join(outdir, "truth_people.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["person", "kind", "true_opt"])
        for p in people:
            w.writerow([p["pid"], "both" if p in both else ("crm_only" if p in crm_only else "list_only"), p["opt"]])
    return len(crm), len(lst), len(set(conf))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--outdir", required=True); ap.add_argument("--rows", type=int, default=2000)
    a = ap.parse_args()
    print("crm rows %d, list rows %d, true conflicts %d" % generate(a.seed, a.outdir, a.rows))
