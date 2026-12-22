#!/usr/bin/env python3
"""gen_prices.py - makes invented supplier price lists as plain text in 4 layouts, with an answer table. Seeded. All data invented.
usage: python gen_prices.py --seed N --outdir DIR [--files 40]
writes DIR/lists/*.txt and DIR/truth_prices.csv (file, sku, description, unit, price, currency, supplier)"""
import argparse, csv, os, random

SYL = ["bar", "tel", "mon", "vin", "dor", "kel", "fan", "lur", "pes", "tam", "ros", "nid", "gal", "hov", "ket", "wex", "yar", "zul", "pom", "qua"]
NOUNS = ["bolt", "hinge", "bracket", "washer", "clamp", "gasket", "valve", "bearing", "latch", "spring", "bushing", "coupling", "fitting", "knob", "rail"]
ADJ = ["zinc", "steel", "brass", "nylon", "heavy duty", "compact", "narrow", "twin", "flanged", "sealed", "slotted", "round", "flat", "angled"]
CATS = ["FASTENERS", "FITTINGS", "HARDWARE", "SEALS", "SPARES", "ACCESSORIES"]
UNITS = [("each", None), ("box", 50), ("box", 100), ("pack", 10), ("pack", 25), ("carton", 12), ("kg", None), ("metre", None), ("roll", None)]
PFX = ["BRK", "HNG", "FTG", "WSH", "CLP", "SPR", "VLV", "GSK"]
CUR_SYM = {"AUD": "$", "NZD": "$", "USD": "$", "GBP": "\u00a3"}


def word(rng, n=None):
    return "".join(rng.choice(SYL) for _ in range(n or rng.choice((2, 3))))


def unit_text(rng, unit, qty, style):
    if style == 0:
        return unit if qty is None else "%s %d" % (unit, qty)
    if style == 1:
        return unit if qty is None else "%s of %d" % (unit.capitalize(), qty)
    ab = {"each": "ea", "box": "bx", "pack": "pk", "carton": "ctn", "kg": "kg", "metre": "m", "roll": "roll"}[unit]
    return ab if qty is None else "%s/%d" % (ab, qty)


def unit_norm(unit, qty):
    return unit if qty is None else "%s of %d" % (unit, qty)


def price_text(rng, p, cur, style, inc_cur):
    s = "{:,.2f}".format(p) if style % 3 == 0 else ("%.2f" % p if style % 3 == 1 else ("%g" % p if p == int(p) or round(p * 10) == p * 10 else "%.2f" % p))
    if style == 2 or style == 5:
        s = "%.2f" % p
    if inc_cur == "sym":
        return CUR_SYM[cur] + s
    if inc_cur == "code":
        return "%s %s" % (cur, s)
    return s


def make_items(rng, n):
    items, used = [], set()
    pfx = rng.choice(PFX)
    while len(items) < n:
        sku = "%s-%04d" % (pfx, rng.randint(1000, 9899))
        if sku in used:
            continue
        used.add(sku)
        unit, qty = rng.choice(UNITS)
        desc = "%s %s %s" % (rng.choice(ADJ).capitalize(), rng.choice(NOUNS), rng.choice(("M6", "M8", "M10", "25mm", "40mm", "2in", "3/4in", "Type %s" % word(rng, 2).upper())))
        price = None if rng.random() < 0.05 else round(rng.uniform(0.4, 480), 2)
        items.append(dict(sku=sku, desc=desc, unit=unit, qty=qty, price=price, cat=rng.choice(CATS)))
    return items


def wrap(s, w):
    out, cur = [], ""
    for t in s.split():
        if cur and len(cur) + 1 + len(t) > w:
            out.append(cur); cur = t
        else:
            cur = (cur + " " + t).strip()
    return out + [cur]


def layout_fixed(rng, name, cur, items, date, sty):
    skuw, dw, uw = 12, rng.choice((26, 30, 34)), 14
    L = ["%s" % name.upper(), "PRICE LIST effective %s" % date, "All prices in %s, excluding GST" % cur if rng.random() < .7 else "Currency: %s" % cur, ""]
    hdr = "%-*s%-*s%-*s%s" % (skuw, rng.choice(("SKU", "Code", "Part No")), dw + 2, "Description", uw, "Unit", rng.choice(("Price", "Unit price")))
    page = 0
    for i, it in enumerate(items):
        if i % 12 == 0:
            page += 1
            if i:
                L += ["", "-" * 20 + " Page %d of %d " % (page, (len(items) + 11) // 12) + "-" * 20, ""]
            L.append(hdr)
        parts = wrap(it["desc"], dw)
        pt = "POA" if it["price"] is None else price_text(rng, it["price"], cur, sty, "sym" if sty % 2 else "none")
        L.append("%-*s%-*s%-*s%s" % (skuw, it["sku"], dw + 2, parts[0], uw, unit_text(rng, it["unit"], it["qty"], sty % 3), pt))
        for extra in parts[1:]:
            L.append("%-*s%s" % (skuw, "", extra))
    L += ["", "Prices subject to change without notice."]
    return L


def layout_delim(rng, name, cur, items, date, sty):
    sep = rng.choice(("|", ";", "\t", ","))
    order = rng.choice((("sku", "desc", "unit", "price"), ("desc", "sku", "price", "unit"), ("sku", "unit", "desc", "price")))
    nm = {"sku": rng.choice(("Code", "SKU", "Item No")), "desc": rng.choice(("Item", "Description", "Product")),
          "unit": rng.choice(("Pack", "UOM", "Sold per")), "price": rng.choice(("Price ex GST", "Price (%s)" % cur, "Unit Price"))}
    L = [name, "Trade price list - %s" % date, ""]
    def q(v):
        return '"%s"' % v if sep == "," and "," in v else v
    L.append(sep.join(nm[c] for c in order))
    for it in items:
        pt = "POA" if it["price"] is None else price_text(rng, it["price"], cur, sty, "none" if "(" in nm["price"] or "ex GST" in nm["price"] else "sym")
        if sep == "," and "," in pt:
            pt = '"%s"' % pt
        vals = {"sku": it["sku"], "desc": q(it["desc"]), "unit": unit_text(rng, it["unit"], it["qty"], sty % 3), "price": pt}
        L.append(sep.join(vals[c] for c in order))
    L += ["", "End of list"]
    return L


def layout_two_line(rng, name, cur, items, date, sty):
    lab_sku = rng.choice(("Item", "Part", "Code"))
    lab_unit = rng.choice(("Sold per", "Unit", "Pack"))
    lab_price = rng.choice(("Price", "Unit price", "Your price"))
    L = [name, "Valid from %s" % date, "Prices quoted in %s" % cur, ""]
    for it in items:
        pt = "POA" if it["price"] is None else price_text(rng, it["price"], cur, sty, rng.choice(("sym", "code", "none")))
        L.append("%s %s  %s" % (lab_sku, it["sku"], it["desc"]))
        L.append("    %s: %s    %s: %s" % (lab_unit, unit_text(rng, it["unit"], it["qty"], sty % 3), lab_price, pt))
    return L


def layout_leader(rng, name, cur, items, date, sty):
    br = rng.choice(("[]", "()", "{}"))
    L = [name, "Catalogue prices as at %s (%s)" % (date, cur), ""]
    bycat = {}
    for it in items:
        bycat.setdefault(it["cat"], []).append(it)
    for cat, its in sorted(bycat.items()):
        L += [cat, ""]
        for it in its:
            lead = "%s %s%s%s " % (it["desc"], br[0], it["sku"], br[1])
            if it["price"] is None:
                tail = " POA"
            else:
                pt = price_text(rng, it["price"], cur, sty, "sym")
                if rng.random() < 0.15:
                    pt = "was %s now %s" % (CUR_SYM[cur] + "%.2f" % (it["price"] * 1.15), CUR_SYM[cur] + "%.2f" % it["price"])
                tail = " %s per %s" % (pt, unit_text(rng, it["unit"], it["qty"], sty % 3)) if rng.random() < .5 else " %s / %s" % (pt, unit_text(rng, it["unit"], it["qty"], sty % 3))
            L.append(lead + "." * max(3, 60 - len(lead) - len(tail)) + tail)
        L.append("")
    return L


LAYOUTS = [layout_fixed, layout_delim, layout_two_line, layout_leader]
DATES = ["01/07/2026", "1 July 2026", "2026-07-01", "July 2026"]


def generate(seed, outdir, nfiles=40):
    rng = random.Random(seed)
    os.makedirs(os.path.join(outdir, "lists"), exist_ok=True)
    truth = []
    for k in range(nfiles):
        name = "%s %s %s" % (word(rng).capitalize(), rng.choice(("Supply", "Trade", "Wholesale", "Parts", "Industrial")), rng.choice(("Pty Ltd", "Ltd", "Co", "Group")))
        cur = rng.choices(["AUD", "NZD", "USD", "GBP"], [6, 1, 2, 1])[0]
        items = make_items(rng, rng.randint(10, 26))
        lay = LAYOUTS[k % 4]
        lines = lay(rng, name, cur, items, rng.choice(DATES), rng.randint(0, 5))
        fn = "list_%02d.txt" % (k + 1)
        nl = rng.choice(("\n", "\r\n"))
        with open(os.path.join(outdir, "lists", fn), "w", encoding="utf-8", newline="") as f:
            f.write(nl.join(lines) + nl)
        for it in items:
            truth.append([fn, it["sku"], it["desc"], unit_norm(it["unit"], it["qty"]), "" if it["price"] is None else "%.2f" % it["price"], cur, name])
    with open(os.path.join(outdir, "truth_prices.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["file", "sku", "description", "unit", "price", "currency", "supplier"]); w.writerows(truth)
    return truth


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--outdir", required=True); ap.add_argument("--files", type=int, default=40)
    a = ap.parse_args()
    print(len(generate(a.seed, a.outdir, a.files)), "invented price lines")
