#!/usr/bin/env python3
"""score.py - scores a cleaned file against the truth table. usage: python score.py --clean out/x/contacts_clean.csv --truth data/x [--md SCORE_x.md]
Counts (all from the truth, which the cleaner never sees):
 - fields: for each output row, matched to its majority true contact, each of 10 fields where the truth has a value is RIGHT, BLANK (cleaner left it empty
   or flagged it) or WRONG. A wrong field in a row with no review flag is SILENT.
 - duplicates: true duplicate pairs (two source rows of one contact) found together / missed; a missed pair also on the human list is SURFACED.
 - wrongly merged: output rows holding source rows of more than one true contact; and the number of pairs of different people joined.
"""
import argparse, csv, itertools, json, os, sys
FIELDS = ["first_name", "last_name", "company", "email", "phone", "country", "city", "joined", "order_value", "currency"]


def load(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig", newline="")))


def score(clean_csv, truth_dir, needs_csv=None):
    out = load(clean_csv)
    trow = {int(r["source_row"]): r["contact_id"] for r in load(os.path.join(truth_dir, "truth_rows.csv"))}
    tc = {r["contact_id"]: r for r in load(os.path.join(truth_dir, "truth_contacts.csv"))}
    needs = load(needs_csv) if needs_csv else []
    surfaced = set()
    for n in needs:
        if n["code"] == "POSSIBLE_DUPLICATE":
            a, b = map(int, n["source_rows"].split(";")); surfaced.add((min(a, b), max(a, b)))
    cluster_of, seen = {}, []
    for k, o in enumerate(out):
        for s in map(int, o["source_rows"].split(";") if o["source_rows"] else []):
            cluster_of[s] = k; seen.append(s)
    junk_out = [o for o in out if not any(int(x) in trow for x in (o["source_rows"].split(";") if o["source_rows"] else []))]
    out = [o for o in out if o not in junk_out]
    missing = [s for s in trow if s not in cluster_of]
    for k, o in enumerate(out):                  # re-index clusters after junk rows are set aside
        for s in map(int, o["source_rows"].split(";")):
            cluster_of[s] = k
    res = {"source_rows": len(trow), "true_rows_not_in_output": len(missing), "junk_output_rows": len(junk_out), "output_rows": len(out), "true_contacts": len(set(trow.values()))}
    # duplicates
    by_id = {}
    for r, c in trow.items():
        by_id.setdefault(c, []).append(r)
    true_pairs = [(a, b) for rows in by_id.values() for a, b in itertools.combinations(sorted(rows), 2)]
    found = [p for p in true_pairs if p[0] in cluster_of and p[1] in cluster_of and cluster_of[p[0]] == cluster_of[p[1]]]
    missed = [p for p in true_pairs if p not in found]
    res.update(true_duplicate_pairs=len(true_pairs), pairs_found=len(found), pairs_missed=len(missed),
               pairs_missed_but_on_human_list=sum(1 for p in missed if p in surfaced), pairs_missed_silently=sum(1 for p in missed if p not in surfaced))
    # extra rows = source rows minus true contacts (the duplicates to remove)
    res["duplicate_rows_to_remove"] = len(trow) - res["true_contacts"]
    res["duplicate_rows_removed"] = len(trow) - len(missing) - len(out)
    # wrong merges
    wrong_rows, wrong_pairs, examples = 0, 0, []
    fields = {f: {"right": 0, "blank": 0, "wrong": 0} for f in FIELDS}
    silent = flagged_wrong = 0
    wrong_detail = []
    for k, o in enumerate(out):
        srcs = list(map(int, o["source_rows"].split(";")))
        srcs = [x for x in srcs if x in trow]
        ids = [trow[s] for s in srcs]
        distinct = sorted(set(ids))
        if len(distinct) > 1:
            wrong_rows += 1
            wrong_pairs += sum(1 for a, b in itertools.combinations(ids, 2) if a != b)
            examples.append((o["contact_id"], srcs, distinct))
        maj = max(distinct, key=lambda i: (ids.count(i), i))
        t = tc[maj]
        for f in FIELDS:
            if not t[f]:
                continue
            v = o[f]
            if v == t[f]:
                fields[f]["right"] += 1
            elif v == "":
                fields[f]["blank"] += 1
            else:
                fields[f]["wrong"] += 1
                if o["review"]:
                    flagged_wrong += 1
                else:
                    silent += 1
                wrong_detail.append((o["contact_id"], f, v, t[f], bool(o["review"])))
    lost = {trow[m] for m in missing} - {trow[x] for o in out for x in map(int, o["source_rows"].split(";")) if x in trow}
    for cid in lost:
        for f in FIELDS:
            if tc[cid][f]:
                fields[f]["blank"] += 1
    tot = {k: sum(v[k] for v in fields.values()) for k in ("right", "blank", "wrong")}
    res.update(fields=fields, fields_total=sum(tot.values()), fields_right=tot["right"], fields_blank=tot["blank"], fields_wrong=tot["wrong"],
               wrong_fields_silent=silent, wrong_fields_in_flagged_rows=flagged_wrong,
               rows_wrongly_merged=wrong_rows, pairs_of_different_people_joined=wrong_pairs, wrong_merge_examples=examples[:20],
               rows_refused=sum(1 for o in out if o["review"]), refused_pairs=len({p for p in surfaced}),
               wrong_detail=wrong_detail)
    # of the rows flagged, how many really had a problem (a blank or wrong field, or a missed duplicate)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True); ap.add_argument("--truth", required=True); ap.add_argument("--needs")
    ap.add_argument("--json")
    a = ap.parse_args()
    r = score(a.clean, a.truth, a.needs or os.path.join(os.path.dirname(a.clean), "needs_human.csv"))
    d = {k: v for k, v in r.items() if k not in ("wrong_detail",)}
    print(json.dumps(d, indent=1, ensure_ascii=False))
    print("WRONG FIELD DETAIL (first 40):")
    for w in r["wrong_detail"][:40]:
        print(" ", w)
    if a.json:
        json.dump(r, open(a.json, "w", encoding="utf8"), indent=1, ensure_ascii=False)
