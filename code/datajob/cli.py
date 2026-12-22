"""cli.py - one command per job. python -m datajob <command> ...
  clean FILE [--outdir DIR]                 contact list: cleaned csv + xlsx, change log, needs-a-human list, run summary, REPORT.txt
  prices PATH [PATH ...] [--outdir DIR] [--currency AUD]    supplier price lists (text files or folders of them) into one table
  merge CRM_FILE LIST_FILE [--outdir DIR]   two exports of the same people into one table with Conflicts and Possible matches sheets
  xlsxcheck FILE [FILE ...]                 structural check of an .xlsx without a spreadsheet program
Every command writes only inside its output folder (default: <name>_out beside the current folder) and prints the measured counts."""
import argparse, glob, json, os, sys
from . import contacts, pricelist, merge, report, xlsxcheck


def _checked(path):
    f = xlsxcheck.check(path)
    errs = [m for l, m in f if l == "ERROR"]
    return ("passed, 0 errors and %d warnings" % (len(f) - len(errs))) if not errs else ("FAILED with %d errors" % len(errs))


def _write(outdir, text):
    with open(os.path.join(outdir, "REPORT.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def cmd_clean(a):
    out = a.outdir or os.path.splitext(os.path.basename(a.file))[0] + "_out"
    outs, needs, log, summ = contacts.clean(a.file, out)
    info = contacts.read_table(a.file)[1]
    text = report.contacts_report(os.path.basename(a.file), info, summ, needs, _checked(os.path.join(out, "contacts_clean.xlsx")))
    _write(out, text)
    print(json.dumps(summ))
    print("wrote", out)
    return 0


def cmd_prices(a):
    paths = []
    for p in a.paths:
        if os.path.isdir(p):
            paths += sorted(glob.glob(os.path.join(p, "*.txt")))
        else:
            paths.append(p)
    if not paths:
        print("no price list files found"); return 2
    out = a.outdir or "prices_out"
    summ = pricelist.run(paths, out, a.currency or "")
    _write(out, report.prices_report(summ, _checked(os.path.join(out, "prices.xlsx"))))
    print(json.dumps(summ))
    print("wrote", out)
    return 0


def cmd_merge(a):
    out = a.outdir or "merge_out"
    summ, rows, conflicts, possible = merge.merge_files(a.crm, a.list, out)
    _write(out, report.merge_report(os.path.basename(a.crm), os.path.basename(a.list), summ, conflicts, possible, _checked(os.path.join(out, "merged.xlsx"))))
    print(json.dumps(summ))
    print("wrote", out)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m datajob", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("clean"); c.add_argument("file"); c.add_argument("--outdir"); c.set_defaults(fn=cmd_clean)
    p = sub.add_parser("prices"); p.add_argument("paths", nargs="+"); p.add_argument("--outdir"); p.add_argument("--currency"); p.set_defaults(fn=cmd_prices)
    m = sub.add_parser("merge"); m.add_argument("crm"); m.add_argument("list"); m.add_argument("--outdir"); m.set_defaults(fn=cmd_merge)
    x = sub.add_parser("xlsxcheck"); x.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "xlsxcheck":
        return xlsxcheck.main(a.files)
    try:
        return a.fn(a)
    except (ValueError, OSError) as e:
        print("ERROR:", e, file=sys.stderr)
        return 2
