#!/usr/bin/env python3
"""run_variants.py CLEANER_FILE FAULTS_DIR OUT_DIR - runs one cleaner file on every variant folder, scores each against its truth, prints a table."""
import importlib.util, json, os, sys, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import score_contacts as S
cleaner, fdir, out = sys.argv[1:4]
if os.path.basename(os.path.dirname(os.path.abspath(cleaner))) == "datajob":
    mod = importlib.import_module("datajob." + os.path.splitext(os.path.basename(cleaner))[0])      # the package version
else:
    spec = importlib.util.spec_from_file_location("cleaner_under_test", cleaner)                      # a frozen single-file cleaner
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
VARIANTS = ["delim", "tabcr", "pipe", "titles", "repeat", "serial", "totals", "headers", "all", "mixed"]
res = {}
for v in VARIANTS:
    d = os.path.join(fdir, v)
    f = next(os.path.join(d, x) for x in os.listdir(d) if x.startswith("messy."))
    o = os.path.join(out, v)
    try:
        mod.clean(f, o)
        r = S.score(os.path.join(o, "contacts_clean.csv"), d, os.path.join(o, "needs_human.csv"))
        res[v] = dict(output_rows=r["output_rows"], true_rows_not_in_output=r["true_rows_not_in_output"], junk_output_rows=r["junk_output_rows"],
                      pairs_found="%d/%d" % (r["pairs_found"], r["true_duplicate_pairs"]), wrong_merged_rows=r["rows_wrongly_merged"],
                      fields_right=r["fields_right"], fields_blank=r["fields_blank"], fields_wrong=r["fields_wrong"], wrong_silent=r["wrong_fields_silent"],
                      fields_total=r["fields_total"], joined=r["fields"]["joined"], rows_for_human=r["rows_refused"])
    except Exception as e:
        res[v] = dict(crash="%s: %s" % (type(e).__name__, e))
for v, r in res.items():
    print(v.ljust(8), json.dumps(r))
json.dump(res, open(os.path.join(out, "variants_score.json"), "w"), indent=1)
