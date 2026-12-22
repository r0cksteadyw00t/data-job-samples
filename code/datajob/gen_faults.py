#!/usr/bin/env python3
"""gen_faults.py - a SECOND fault generator for the contact clean-up, by different rules from gen_contacts.py: it does not change what
is in the rows, it changes the SHAPE of the file. Seeded. All data invented (comes from gen_contacts.py).
usage: python gen_faults.py --seed N --outdir DIR
Writes DIR/<variant>/messy.<ext> plus truth_rows.csv and truth_contacts.csv in the same format gen_contacts.py writes. Row numbers in
truth_rows.csv count every record after the true header line (junk, blank and repeated-header records included), the same count the
cleaner uses.
Variants: delim (semicolon, BOM) | tabcr (tab separated, bare CR line ends) | pipe | titles (3 title lines above the header, footer line)
 | repeat (header repeated every 60 records, blank lines) | serial (Joined as Excel serials, floats and ISO date-times) | totals (Total and
 Subtotal rows) | headers (renamed, reordered headers plus unknown columns) | all (the lot at once)
 | mixed (every Joined as a number-only date; inside one country 30% are written month-first and 70% day-first, so the file mixes two conventions)."""
import argparse, csv, datetime, io, os, random, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_contacts as G

BASE_HEAD = ["Name", "Company", "Email", "Phone", "Country", "City", "Joined", "Order Value", "Notes"]
HEAD_ALT = {"Name": "Customer Name", "Company": "Organisation Name", "Email": "E-mail", "Phone": "Mobile No.", "Country": "Country", "City": "Town/City",
            "Joined": "Sign-up Date", "Order Value": "Order Value (AUD)", "Notes": "Comments"}
VARIANTS = ["delim", "tabcr", "pipe", "titles", "repeat", "serial", "totals", "headers", "all", "mixed"]


def serial(iso):
    d = datetime.date.fromisoformat(iso)
    return (d - datetime.date(1899, 12, 30)).days


def build_variant(rng, name, head, rows, truth_ids, tc):
    """rows: list of cell lists (BASE_HEAD order); truth_ids: contact id per row. -> (text, truth_rows list of (record_no, id), ext)"""
    delim, eol, ext = ",", "\r\n", "csv"
    bom = "\ufeff" if name in ("delim", "all") else ""
    if name in ("delim", "all"):
        delim = ";"
    if name == "tabcr":
        delim, eol, ext = "\t", "\r", "txt"
    if name == "pipe":
        delim = "|"
    heads, cols = list(head), list(range(len(head)))
    if name in ("headers", "all"):
        heads = [HEAD_ALT[h] for h in head]
        order = list(range(len(head)))
        rng.shuffle(order)
        cols = order
        heads = [heads[i] for i in order] + ["Region", "Internal ID"]
    data = []
    for r, cid in zip(rows, truth_ids):
        r = list(r)
        if name in ("serial", "all") and r[6].strip():
            t = tc[cid]["joined"]
            style = rng.choice(("int", "int", "float", "isotime", "isoT"))
            r[6] = {"int": str(serial(t)), "float": "%d.0" % serial(t), "isotime": t + " 00:00:00", "isoT": t + "T00:00:00"}[style]
        if name == "mixed" and tc[cid]["joined"]:
            d = datetime.date.fromisoformat(tc[cid]["joined"])
            us = tc[cid]["country"] == "United States"
            month_first = rng.random() < (0.85 if us else 0.30)
            r[6] = "%d/%d/%d" % ((d.month, d.day, d.year) if month_first else (d.day, d.month, d.year))
        row = [r[i] for i in cols]
        if name in ("headers", "all"):
            row += [rng.choice(("North", "South", "East", "West", "")), "X%05d" % rng.randint(0, 99999)]
        data.append((row, cid))
    records, truth = [], []
    n_cols = len(heads)
    value_idx = cols.index(7) if 7 in cols else 7
    total = 0.0
    for k, (row, cid) in enumerate(data, 1):
        if name in ("repeat", "all") and k > 1 and (k - 1) % 60 == 0:
            records.append(list(heads))
        if name in ("repeat", "all") and k % 25 == 0:
            records.append([])
        if name in ("totals", "all") and k > 1 and (k - 1) % 100 == 0:
            records.append(["Subtotal"] + [""] * (n_cols - 1))
        records.append(row)
        truth.append((len(records), cid))
        try:
            total += float(row[value_idx].replace(",", "").replace("$", "").replace("£", "").replace("AUD", "").strip() or 0)
        except ValueError:
            pass
    if name in ("totals", "all"):
        tot = [""] * n_cols
        tot[0] = "Total"
        tot[value_idx] = "%.2f" % total
        records.append(tot)
    foot = []
    if name in ("titles", "all"):
        foot = ["Exported by the sales system", "%d rows" % len(data)]
    out = io.StringIO(newline="")
    w = csv.writer(out, delimiter=delim, lineterminator=eol, quoting=csv.QUOTE_ALL if name in ("delim", "all") else csv.QUOTE_MINIMAL)
    pre = []
    if name in ("titles", "all"):
        pre = ["Customer export - run 3", "Filter: all customers", "", ""]
    text = bom
    for p in pre:
        text += p + eol
    w.writerow(heads)
    for rec in records:
        w.writerow(rec)
    text += out.getvalue()
    for f in foot:
        text += f + eol
    return text, truth, ext


def generate(seed, outdir):
    rng = random.Random(seed)
    tmp = tempfile.mkdtemp()
    G.write(seed, tmp)
    rows = list(csv.reader(open(os.path.join(tmp, "messy.csv"), encoding="utf-8-sig", newline="")))
    head, rows = rows[0], rows[1:]
    trow = {int(r["source_row"]): r["contact_id"] for r in csv.DictReader(open(os.path.join(tmp, "truth_rows.csv"), encoding="utf-8"))}
    tc = {r["contact_id"]: {"joined": r["joined"], "country": r["country"]} for r in csv.DictReader(open(os.path.join(tmp, "truth_contacts.csv"), encoding="utf-8"))}
    ids = [trow[i] for i in range(1, len(rows) + 1)]
    assert head == BASE_HEAD, head
    rows = [r for r in rows]
    for name in VARIANTS:
        d = os.path.join(outdir, name)
        os.makedirs(d, exist_ok=True)
        text, truth, ext = build_variant(random.Random("%s-%s" % (seed, name)), name, head, rows, ids, tc)
        with open(os.path.join(d, "messy." + ext), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        with open(os.path.join(d, "truth_rows.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\r\n"); w.writerow(["source_row", "contact_id"]); w.writerows(truth)
        shutil.copy(os.path.join(tmp, "truth_contacts.csv"), os.path.join(d, "truth_contacts.csv"))
    shutil.rmtree(tmp, ignore_errors=True)
    return len(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--outdir", required=True)
    a = ap.parse_args()
    print("base rows", generate(a.seed, a.outdir))
