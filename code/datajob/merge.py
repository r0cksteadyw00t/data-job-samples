#!/usr/bin/env python3
"""merge.py - merges two exports of the same people that disagree (a CRM export and a mailing-list export) into one table,
with a Conflicts sheet and a Possible matches sheet. Standard library only, no randomness.

Rules: a CRM row and a list row are joined only when a strong identifier agrees and the names fit: the same email, or the same phone
and surname, or the same first name, surname and company, or an email one typo apart with the same name. If two rows could be joined to
the same other row, nothing is joined and the group goes to Possible matches. Where the two exports disagree about a value, the CRM
value is kept, the list value is shown beside it, and the disagreement is listed. Marketing consent is never guessed: if either
export says no, unsubscribed or opted out, the merged answer is No."""
import csv, io, os, re
from . import contacts as C
from .xlsxw import write_xlsx

fold, edit1 = C.fold, C.edit1
_SUFFIX_WORDS = re.compile(r"\b(pty|ltd|limited|group|co|company|inc|incorporated|llc|holdings)\b\.?", re.I)


def company_key(c):
    """The company name without legal-form words, so 'Lurmar Partners' and 'Lurmar Partners Group Pty Ltd' are the same company."""
    return fold(_SUFFIX_WORDS.sub(" ", c or ""))
CRM_ALIAS = {"crmid": "id", "id": "id", "fullname": "name", "name": "name", "email": "email", "emailaddress": "email", "phone": "phone", "mobile": "phone",
             "company": "company", "organisation": "company", "owner": "owner", "lastcontact": "date", "signupdate": "date", "city": "city", "tags": "tags",
             "marketingok": "optin", "optin": "optin", "status": "status", "firstname": "first", "lastname": "last"}
OPT_YES = {"y", "yes", "subscribed", "true", "1", "opted in", "optin"}
OPT_NO = {"n", "no", "unsubscribed", "opted out", "optout", "false", "0", "bounced", "cleaned"}
GENERIC_BOX = C.GENERIC_BOX
OUT_COLS = ["person_no", "crm_id", "list_row", "first_name", "last_name", "company", "email", "email_other", "phone", "phone_other", "opt_in",
            "crm_status", "owner", "city", "tags", "last_contact", "match_rule", "review"]


def read_table(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(enc); break
        except UnicodeDecodeError:
            continue
    rdr = csv.reader(io.StringIO(text, newline=""))
    head = next(rdr)
    rows = [r for r in rdr if any(c.strip() for c in r)]
    cols = [CRM_ALIAS.get(re.sub(r"[^a-z]", "", h.lower()), "") for h in head]
    # a column called Status holds either account status or consent: decide by its values
    for j, c in enumerate(cols):
        if c == "status":
            vals = {r[j].strip().lower() for r in rows if j < len(r) and r[j].strip()}
            if vals and vals <= (OPT_YES | OPT_NO):
                cols[j] = "optin"
    out = []
    for i, r in enumerate(rows, 1):
        d = {}
        for c, v in zip(cols, r):
            if c and c not in d:
                d[c] = v
        out.append((i, d))
    return out


class Rec:
    pass


def make_rec(side, i, d):
    r = Rec()
    r.side, r.i = side, i
    r.id = d.get("id", "") if side == "crm" else ""
    if d.get("first") or d.get("last"):
        r.first, r.last = C.title_words(C.squash(d.get("first", ""))), C.title_words(C.squash(d.get("last", "")))
    else:
        r.first, r.last, _ = C.parse_name(d.get("name", ""))
    r.company = C.company_canon(d.get("company", ""))
    r.email, _ = C.parse_email(d.get("email", ""))
    r.phone, _, _ = C.parse_phone(d.get("phone", ""))
    o = C.squash(d.get("optin", "")).lower()
    r.opt = "yes" if o in OPT_YES else ("no" if o in OPT_NO else "")
    r.opt_raw = d.get("optin", "")
    r.status, r.owner, r.city, r.tags = (C.squash(d.get(k, "")) for k in ("status", "owner", "city", "tags"))
    r.date = d.get("date", "")
    return r


def nick_compat(a, b):
    a, b = fold(a), fold(b)
    if not a or not b:
        return True
    if a == b or (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b)):
        return True
    s, l = sorted((a, b), key=len)
    return len(s) >= 3 and l.startswith(s)


def surname_same(a, b):
    a, b = fold(a), fold(b)
    return bool(a) and bool(b) and (a == b)


FREE_MAIL = {"gmail", "googlemail", "outlook", "hotmail", "live", "yahoo", "icloud", "me", "bigpond", "msn", "aol", "proton", "protonmail", "tpg", "iinet"}


def dom_label(email):
    return fold(email.split("@")[1].split(".")[0]) if email else ""


def domain_company(a, b):
    """True when the two rows point to the same company by an email domain (a company domain, not a free mailbox provider)."""
    da, db = dom_label(a.email), dom_label(b.email)
    if da and da in FREE_MAIL or db and db in FREE_MAIL:
        return False
    if da and db:
        return da == db
    d = da or db
    other = b if da else a
    return bool(d) and d == company_key(other.company)


def near_email(a, b):
    if not a or not b or a == b:
        return False
    la, da = a.split("@"); lb, db = b.split("@")
    return (da == db and edit1(la, lb)) or (la == lb and edit1(da, db))


def shared_boxes(recs):
    seen, shared = {}, set()
    for r in recs:
        if r.email:
            if r.email.split("@")[0] in GENERIC_BOX:
                shared.add(r.email)
            if fold(r.last):
                seen.setdefault(r.email, set()).add(fold(r.last))
    shared |= {e for e, s in seen.items() if len(s) > 1}
    return shared


def rule_for(a, b, shared):
    """a = CRM record, b = list record -> (rank, rule name) or (None, reason or None)."""
    if a.email and a.email == b.email:
        if a.email in shared and not (fold(a.last) and fold(b.last) and surname_same(a.last, b.last) and nick_compat(a.first, b.first)):
            return None, "shared mailbox %s used by different people" % a.email
        if surname_same(a.last, b.last) and nick_compat(a.first, b.first):
            return 0, "same email"
        return None, "same email %s but the names do not fit (%s %s / %s %s)" % (a.email, a.first, a.last, b.first, b.last)
    if a.phone and a.phone == b.phone and surname_same(a.last, b.last):
        if nick_compat(a.first, b.first):
            return 1, "same phone and surname"
        return None, "same phone and surname but different first names (%s / %s)" % (a.first, b.first)
    if surname_same(a.last, b.last) and fold(a.first) and fold(b.first) and nick_compat(a.first, b.first):
        if company_key(a.company) and company_key(a.company) == company_key(b.company):
            return 2, "same name and company"
        if near_email(a.email, b.email):
            return 3, "email one typo apart, same name"
        if domain_company(a, b) and fold(a.first) and fold(b.first):
            return 4, "same name and company email domain"
        if a.email and b.email and company_key(a.company) and company_key(b.company) and company_key(a.company) != company_key(b.company):
            return None, "same name, different company and different email (%s / %s)" % (a.company, b.company)
        if not a.company or not b.company:
            if not a.email or not b.email:
                return None, "same name, but company or email missing on one side; not enough to join"
    return None, None


def match(crm, lst):
    shared = shared_boxes(crm) | shared_boxes(lst)
    # a mailbox that one export shows with a person and the other shows with someone else is shared too
    by_e, by_p, by_l = {}, {}, {}
    for b in lst:
        for key, idx in ((b.email, by_e), (b.phone, by_p), (fold(b.last), by_l)):
            if key:
                idx.setdefault(key, []).append(b)
    cand, refused = {}, []
    for a in crm:
        seen = {}
        for key, idx in ((a.email, by_e), (a.phone, by_p), (fold(a.last), by_l)):
            for b in idx.get(key, []) if key else []:
                seen[b.i] = b
        for b in seen.values():
            rank, what = rule_for(a, b, shared)
            if rank is not None:
                cand.setdefault(a.i, []).append((rank, b.i, what))
            elif what:
                refused.append((a, b, what))
    best_a, best_b = {}, {}
    for ai, lst_ in cand.items():
        m = min(r for r, _, _ in lst_)
        best_a[ai] = {(bi, w) for r, bi, w in lst_ if r == m}
        for r, bi, w in lst_:
            best_b.setdefault(bi, []).append((r, ai, w))
    pairs, ambiguous = [], []
    for ai, s in best_a.items():
        if len(s) == 1:
            (bi, w), = s
            bl = best_b[bi]; m = min(r for r, _, _ in bl)
            if len([1 for r, a2, _ in bl if r == m]) == 1:
                pairs.append((ai, bi, w))
                continue
        for bi, w in s:
            ambiguous.append((ai, bi, "more than one possible partner (%s)" % w))
    return pairs, ambiguous, refused


def opt_merge(a, b):
    vals = [x.opt for x in (a, b) if x is not None and x.opt]
    if "no" in vals:
        return "No"
    if vals and all(v == "yes" for v in vals):
        return "Yes"
    return "Unknown"


def merge_files(crm_path, list_path, outdir):
    crm = [make_rec("crm", i, d) for i, d in read_table(crm_path)]
    lst = [make_rec("list", i, d) for i, d in read_table(list_path)]
    cby, lby = {r.i: r for r in crm}, {r.i: r for r in lst}
    pairs, ambiguous, refused = match(crm, lst)
    pairs.sort()
    out, conflicts, possible = [], [], []
    used_l = {b for _, b, _ in pairs}
    def row_of(a, b, rule, review):
        s = a or b
        r = {"crm_id": a.id if a else "", "list_row": b.i if b else "", "match_rule": rule, "review": review}
        pr = lambda f: (getattr(a, f) if a and getattr(a, f) else (getattr(b, f) if b and getattr(b, f) else ""))
        fa, fb = (a.first if a else ""), (b.first if b else "")
        r["first_name"] = fa if len(fold(fa)) >= len(fold(fb)) else fb
        r["last_name"] = pr("last")
        ca, cb = (a.company if a else ""), (b.company if b else "")
        r["company"] = ca if (ca and (C.has_suffix(ca) or not cb)) else (cb or ca)
        r["email"], r["phone"] = pr("email"), pr("phone")
        r["email_other"] = b.email if (a and b and a.email and b.email and a.email != b.email) else ""
        r["phone_other"] = b.phone if (a and b and a.phone and b.phone and a.phone != b.phone) else ""
        r["opt_in"] = opt_merge(a, b)
        r["crm_status"] = a.status if a else ""
        r["owner"] = a.owner if a else ""
        r["city"] = b.city if b else ""
        r["tags"] = b.tags if b else ""
        dt = (a.date if a else "") or (b.date if b else "")
        iso, prob = C.parse_date(dt, "Australia") if dt else ("", None)
        r["last_contact"] = iso if not prob else dt
        return r
    pn = 0
    for ai, bi, why in pairs:
        a, b = cby[ai], lby[bi]
        pn += 1
        flags = []
        def con(field, av, bv, kept, reason):
            conflicts.append([pn, field, av, bv, kept, reason]); flags.append("CONFLICT_" + field.upper())
        if a.email and b.email and a.email != b.email:
            con("email", a.email, b.email, a.email, "the two exports hold different addresses; CRM kept, list address shown as email_other")
        if a.phone and b.phone and a.phone != b.phone:
            con("phone", a.phone, b.phone, a.phone, "different numbers; CRM kept, list number shown as phone_other")
        if a.company and b.company and company_key(a.company) != company_key(b.company):
            con("company", a.company, b.company, a.company, "different company names; CRM kept")
        if fold(a.first) != fold(b.first) and fold(a.first) and fold(b.first):
            con("first_name", a.first, b.first, a.first if len(fold(a.first)) >= len(fold(b.first)) else b.first, "different form of the first name; the longer kept")
        if a.opt and b.opt and a.opt != b.opt:
            con("marketing_consent", a.opt_raw, b.opt_raw, "No", "exports disagree; treated as No until a person confirms")
        elif not a.opt and not b.opt:
            flags.append("CONSENT_UNKNOWN")
        elif (a.opt or b.opt) and not (a.opt and b.opt):
            pass
        r = row_of(a, b, why, ";".join(sorted(set(flags))))
        r["person_no"] = pn
        out.append(r)
    for a in crm:
        if a.i in {p[0] for p in pairs}:
            continue
        pn += 1
        r = row_of(a, None, "CRM only", "" if a.opt else "CONSENT_UNKNOWN"); r["person_no"] = pn; r["_a"], r["_b"] = a.i, None
        out.append(r)
    for b in lst:
        if b.i in used_l:
            continue
        pn += 1
        r = row_of(None, b, "list only", "" if b.opt else "CONSENT_UNKNOWN"); r["person_no"] = pn; r["_a"], r["_b"] = None, b.i
        out.append(r)
    for r, (ai, bi, _) in zip(out, pairs):
        r["_a"], r["_b"] = ai, bi
    # possible matches: ambiguous groups and refused look-alikes (not merged), each listed once
    seen = set()
    row_for_crm = {r["_a"]: r["person_no"] for r in out if r["_a"] is not None}
    row_for_list = {r["_b"]: r["person_no"] for r in out if r["_b"] is not None}
    for ai, bi, why in ambiguous:
        possible.append([row_for_crm[ai], row_for_list[bi], cby[ai].id, bi, "NOT MERGED", why]); seen.add((ai, bi))
    for a, b, why in refused:
        if (a.i, b.i) in seen or row_for_crm[a.i] == row_for_list[b.i]:
            continue
        seen.add((a.i, b.i))
        possible.append([row_for_crm[a.i], row_for_list[b.i], a.id, b.i, "NOT MERGED", why])
    flagged = {}
    for p in possible:
        for k in (p[0], p[1]):
            flagged[k] = True
    for r in out:
        if flagged.get(r["person_no"]):
            r["review"] = (r["review"] + ";" if r["review"] else "") + "POSSIBLE_MATCH"
    out.sort(key=lambda r: r["person_no"])
    os.makedirs(outdir, exist_ok=True)
    table = [[r.get(c, "") for c in OUT_COLS] for r in out]
    cc = ["person_no", "field", "crm_value", "list_value", "kept", "why"]
    pc = ["person_no_a", "person_no_b", "crm_id", "list_row", "decision", "why"]
    for name, cols, data in (("merged.csv", OUT_COLS, table), ("conflicts.csv", cc, conflicts), ("possible_matches.csv", pc, possible)):
        with open(os.path.join(outdir, name), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, lineterminator="\r\n"); w.writerow(cols); w.writerows(data)
    write_xlsx(os.path.join(outdir, "merged.xlsx"), [("Merged", OUT_COLS, table), ("Conflicts", cc, conflicts), ("Possible matches", pc, possible)])
    summary = dict(crm_rows=len(crm), list_rows=len(lst), people_out=len(out), joined=len(pairs), crm_only=sum(1 for r in out if r["match_rule"] == "CRM only"),
                   list_only=sum(1 for r in out if r["match_rule"] == "list only"), conflicts=len(conflicts), possible_matches=len(possible),
                   rows_for_review=sum(1 for r in out if r["review"]), consent_no=sum(1 for r in out if r["opt_in"] == "No"),
                   consent_unknown=sum(1 for r in out if r["opt_in"] == "Unknown"))
    import json
    json.dump(summary, open(os.path.join(outdir, "run_summary.json"), "w"), indent=1)
    return summary, out, conflicts, possible
