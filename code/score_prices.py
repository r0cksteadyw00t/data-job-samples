#!/usr/bin/env python3
"""score_prices.py DATA_DIR - scores datajob.pricelist on one generated folder (lists/ + truth_prices.csv). Prints figures; writes score_prices.json."""
import csv, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datajob import pricelist


def score(d):
    truth = {(r["file"], r["sku"]): r for r in csv.DictReader(open(os.path.join(d, "truth_prices.csv"), encoding="utf-8"))}
    rows, human = pricelist.parse_many(sorted(glob.glob(os.path.join(d, "lists", "*.txt"))))
    got = {(r["file"], r["sku"]): r for r in rows}
    found = [k for k in truth if k in got]
    extra = [k for k in got if k not in truth]
    ok = {"description": 0, "unit": 0, "price": 0, "currency": 0, "supplier": 0}
    wrong_noflag = 0
    wrong = {k: 0 for k in ok}
    blank = {k: 0 for k in ok}
    for k in found:
        t, g = truth[k], got[k]
        bad = False
        for f in ok:
            a, b = t[f], g[f]
            if f in ("description", "supplier"):
                same = a.casefold() == b.casefold()
            else:
                same = a == b
            if same:
                ok[f] += 1
            elif b == "":
                blank[f] += 1; bad = bad or False
            else:
                wrong[f] += 1; bad = True
        if bad and not g["review"]:
            wrong_noflag += 1
    out = dict(truth_rows=len(truth), found=len(found), missed=len(truth) - len(found), extra_rows=len(extra), fields_right=ok, fields_wrong=wrong, fields_blank_where_source_unreadable=blank,
               rows_wrong_no_flag=wrong_noflag, rows_flagged=sum(1 for k in found if got[k]["review"]), lines_for_human=len(human),
               rows_all_fields_right=sum(1 for k in found if all((truth[k][f].casefold() == got[k][f].casefold()) for f in ok)))
    return out


if __name__ == "__main__":
    s = score(sys.argv[1])
    print(json.dumps(s, indent=1))
    json.dump(s, open(os.path.join(sys.argv[1], "score_prices.json"), "w"), indent=1)
