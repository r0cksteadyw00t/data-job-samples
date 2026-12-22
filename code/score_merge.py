#!/usr/bin/env python3
"""score_merge.py DATA_DIR OUT_DIR - runs datajob.merge on DATA_DIR/crm.csv + list.csv and scores against the truth files."""
import csv, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datajob import merge


def rd(p):
    return list(csv.DictReader(open(p, encoding="utf-8")))


def score(d, out):
    summ, rows, conflicts, possible = merge.merge_files(os.path.join(d, "crm.csv"), os.path.join(d, "list.csv"), out)
    tc = {int(r["row"]): r["person"] for r in rd(os.path.join(d, "truth_crm_rows.csv"))}
    tl = {int(r["row"]): r["person"] for r in rd(os.path.join(d, "truth_list_rows.csv"))}
    people = {r["person"]: r for r in rd(os.path.join(d, "truth_people.csv"))}
    tconf = {}
    for r in rd(os.path.join(d, "truth_conflicts.csv")):
        tconf.setdefault(r["person"], set()).add(r["kind"])
    true_pairs = {(a, b) for a, p in tc.items() for b, q in tl.items() if p == q} if False else None
    inv_l = {p: b for b, p in tl.items()}
    true_both = {a: inv_l[p] for a, p in tc.items() if p in inv_l}
    got = {}
    wrong_merge = 0
    for r in rows:
        if r["crm_id"] and r["list_row"] != "":
            ai = int(r["crm_id"].split("-")[1]) - 1000
            bi = int(r["list_row"])
            got[ai] = bi
            if tc[ai] != tl[bi]:
                wrong_merge += 1
    found = sum(1 for a, b in true_both.items() if got.get(a) == b)
    # decoys: crm-only and list-only rows that share a name but are different people; merged wrongly counted above
    # consent safety: every person truly unsubscribed/no in either export must come out as No
    unsafe = 0
    must_no = 0
    for r in rows:
        pids = set()
        if r["crm_id"]:
            pids.add(tc[int(r["crm_id"].split("-")[1]) - 1000])
        if r["list_row"] != "":
            pids.add(tl[int(r["list_row"])])
        if len(pids) != 1:
            continue
        p = next(iter(pids))
        truth_opt = people[p]["true_opt"]
        if truth_opt in ("no", "unsubscribed") or "optin" in tconf.get(p, ()):
            must_no += 1
            if r["opt_in"] != "No":
                unsafe += 1
    # conflicts: per (person, kind)
    got_c = set()
    pn_to_person = {}
    for r in rows:
        if r["crm_id"] and r["list_row"] != "":
            pn_to_person[r["person_no"]] = tc[int(r["crm_id"].split("-")[1]) - 1000]
    kindmap = {"email": "email", "phone": "phone", "company": "company", "first_name": "name", "marketing_consent": "optin"}
    for c in conflicts:
        p = pn_to_person.get(c[0])
        if p:
            got_c.add((p, kindmap[c[1]]))
    true_c = {(p, k) for p, ks in tconf.items() for k in ks}
    surfaced = len(true_c & got_c)
    spurious = len(got_c - true_c)
    # the join is a "wrong merge" unit; merged pairs that were not a true pair
    res = dict(crm_rows=summ["crm_rows"], list_rows=summ["list_rows"], true_pairs=len(true_both), pairs_joined_correctly=found, pairs_joined_total=len(got),
               wrong_joins=wrong_merge, missed_pairs=len(true_both) - found, true_conflicts=len(true_c), conflicts_listed=surfaced,
               spurious_conflicts=spurious, consent_rows_that_must_be_no=must_no, consent_unsafe_rows=unsafe, possible_matches=summ["possible_matches"],
               rows_for_review=summ["rows_for_review"], people_out=summ["people_out"])
    return res


if __name__ == "__main__":
    r = score(sys.argv[1], sys.argv[2])
    print(json.dumps(r, indent=1))
    json.dump(r, open(os.path.join(sys.argv[2], "score_merge.json"), "w"), indent=1)
