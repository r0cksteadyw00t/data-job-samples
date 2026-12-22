#!/usr/bin/env python3
"""pricelist.py - turns supplier price lists pasted as plain text (4 common layouts) into one table. Standard library only, no randomness.
A line is only turned into a row when it has a part code and a price (or POA). Anything that looks like a record but cannot be read
is listed for a person, never guessed."""
import csv, os, re

OUT_COLS = ["file", "line", "supplier", "sku", "description", "unit", "price", "currency", "review"]
SKU_RE = re.compile(r"^[A-Za-z]{2,5}-?\d{3,6}$")
CUR_WORD = re.compile(r"\b(AUD|NZD|USD|GBP)\b")
NOPRICE = re.compile(r"^(poa|call|tba|tbc|enquire|n/?a|-)$", re.I)
UNIT_ABB = {"ea": "each", "each": "each", "bx": "box", "box": "box", "pk": "pack", "pack": "pack", "ctn": "carton", "carton": "carton",
            "kg": "kg", "m": "metre", "metre": "metre", "roll": "roll"}
UNIT_RE = re.compile(r"^\s*(each|ea|box|bx|pack|pk|carton|ctn|kg|metre|m|roll)\b\s*(?:of\s*|/\s*)?(\d+)?\s*$", re.I)
HDR_SKU = {"sku", "code", "partno", "itemno", "part", "item"}
HDR_DESC = {"description", "item", "product"}
HDR_UNIT = {"unit", "pack", "uom", "soldper"}
HDR_PRICE = ("price",)


def hkey(s):
    return re.sub(r"[^a-z]", "", s.lower())


def parse_unit(s):
    m = UNIT_RE.match(s or "")
    if not m:
        return None
    u = UNIT_ABB[m.group(1).lower()]
    return u if not m.group(2) else "%s of %s" % (u, m.group(2))


def parse_price(s, file_cur):
    """-> (price or '', currency or '', flag)."""
    t = (s or "").strip()
    if not t:
        return "", "", "NO_PRICE"
    m = re.search(r"\bnow\s+(.+)$", t, re.I)
    if m:
        t = m.group(1)
    if re.search(r"\b(inc|incl|including|inclusive)\.?\s*(of\s*)?GST\b", t, re.I):
        return "", "", "PRICE_INCLUDES_GST"                    # a price with GST in it is a different number from the ex-GST price: not used
    t = re.sub(r"\s*(\+|plus|ex\.?|excl\.?|excluding)\s*GST\s*$", "", t, flags=re.I)
    t = re.sub(r"\s*(ea\.?|each|per unit)\s*$", "", t, flags=re.I)
    cur = ""
    cw = CUR_WORD.search(t)
    if cw:
        cur = cw.group(1)
    elif "\u00a3" in t:
        cur = "GBP"
    t2 = CUR_WORD.sub("", t).replace("$", "").replace("\u00a3", "").strip()
    if NOPRICE.match(t2):
        return "", cur, "NO_PRICE"
    if not re.fullmatch(r"\d{1,3}(,\d{3})*(\.\d+)?|\d+(\.\d+)?", t2):
        return "", cur, "BAD_PRICE"
    return "%.2f" % float(t2.replace(",", "")), cur, ""


def file_currency(lines):
    tail = [l for l in lines[-8:] if re.search(r"\b(price|prices|currency|quoted|in)\b", l, re.I)]
    for ln in list(lines[:8]) + tail:
        m = CUR_WORD.search(ln)
        if m:
            return m.group(1), ""
    for ln in list(lines[:8]) + tail:
        if "\u00a3" in ln:
            return "GBP", ""
    return "", "UNKNOWN_CURRENCY"


def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("latin-1")


def detect_delim(lines):
    for i, ln in enumerate(lines[:10]):
        for sep in ("|", ";", "\t", ","):
            parts = [p.strip().strip('"') for p in ln.split(sep)]
            if len(parts) >= 3 and any(hkey(p) in HDR_SKU for p in parts) and any(hkey(p).startswith("price") or hkey(p) == "unitprice" for p in parts):
                return i, sep
    return None


def detect_fixed(lines):
    for i, ln in enumerate(lines[:10]):
        groups = list(re.finditer(r"\S+(?: \S+)*", ln))
        names = [hkey(g.group()) for g in groups]
        if len(groups) >= 4 and "description" in names and any(n.startswith("price") or n == "unitprice" for n in names) and not any(s in ln for s in "|;\t"):
            return i, [(g.start(), hkey(g.group())) for g in groups]
    return None


def split_delim(ln, sep):
    return next(csv.reader([ln], delimiter=sep, quotechar='"'))


def parse_text(text, fname, default_currency=""):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first = next((l.strip() for l in lines if l.strip()), "")
    cur, curflag = file_currency(lines)
    assumed = False
    if not cur and default_currency:
        cur, assumed = default_currency, True
    rows, human = [], []

    def add(n, sku, desc, unit, price_s):
        flags = []
        p, pc, pf = parse_price(price_s, cur)
        c = pc or cur
        if pf:
            flags.append(pf)
        if not c:
            flags.append("UNKNOWN_CURRENCY")
        elif assumed and not pc:
            flags.append("CURRENCY_ASSUMED")
        u = parse_unit(unit)
        if u is None:
            flags.append("BAD_UNIT"); u = ""
        rows.append(dict(file=fname, line=n, supplier=first, sku=sku.upper(), description=re.sub(r"\s+", " ", desc).strip(), unit=u, price=p, currency=c, review=";".join(flags)))

    d = detect_delim(lines)
    f = None if d else detect_fixed(lines)
    if d:
        hi, sep = d
        head = [hkey(p) for p in split_delim(lines[hi], sep)]
        ci = {}
        for j, h in enumerate(head):
            if h in ("sku", "code", "partno", "itemno") and "sku" not in ci:
                ci["sku"] = j
            elif h in ("description", "item", "product") and "desc" not in ci:
                ci["desc"] = j
            elif h in ("unit", "pack", "uom", "soldper") and "unit" not in ci:
                ci["unit"] = j
            elif h.startswith("price") or h == "unitprice":
                ci["price"] = j
        if len(ci) < 4:
            human.append((0, "header columns not recognised"))
            return rows, human
        for n, ln in enumerate(lines[hi + 1:], hi + 2):
            if not ln.strip() or ln.strip().lower().startswith("end of"):
                continue
            parts = split_delim(ln, sep)
            if len(parts) != len(head):
                human.append((n, ln.strip())); continue
            sku = parts[ci["sku"]].strip()
            if not SKU_RE.match(sku):
                human.append((n, ln.strip())); continue
            add(n, sku, parts[ci["desc"]], parts[ci["unit"]], parts[ci["price"]])
    elif f:
        hi, cols = f
        starts = [s for s, _ in cols]
        names = [nm for _, nm in cols]
        for n, ln in enumerate(lines[hi + 1:], hi + 2):
            if not ln.strip():
                continue
            if re.search(r"\bpage\s+\d+\s+of\s+\d+\b", ln, re.I) or re.fullmatch(r"[-=\s]+", ln.strip()):
                continue
            segs = [ln[a:b].strip() for a, b in zip(starts, starts[1:] + [len(ln) + 1])]
            if len(ln.rstrip().split()) and [hkey(x) for x in re.split(r"\s{2,}", ln.strip())] == names:
                continue                                    # repeated header on a new page
            if not segs[0]:
                if rows and rows[-1]["file"] == fname and segs[names.index("description")] and not any(segs[i] for i in range(len(segs)) if names[i] != "description"):
                    rows[-1]["description"] = (rows[-1]["description"] + " " + segs[names.index("description")]).strip()
                else:
                    human.append((n, ln.strip()))
                continue
            if not SKU_RE.match(segs[0]):
                if re.search(r"\d+\.\d\d\s*$", ln) or re.search(r"\bpoa\b", ln, re.I):
                    human.append((n, ln.strip()))
                continue
            gi = lambda pre: next(i for i, nm in enumerate(names) if nm.startswith(pre))
            add(n, segs[0], segs[gi("desc")], segs[gi("unit")], segs[-1])
    else:
        i = 0
        item_re = re.compile(r"^\s*(?:Item|Part|Code)\s+(\S+)\s{2,}(.+?)\s*$")
        lead_re = re.compile(r"^(.+?)\s*[\[\(\{]([A-Za-z]{2,5}-?\d{3,6})[\]\)\}]\s*\.{3,}\s*(.+?)\s*$")
        while i < len(lines):
            ln = lines[i]
            m = item_re.match(ln)
            m2 = lead_re.match(ln)
            if m and SKU_RE.match(m.group(1)):
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                pairs = re.findall(r"([A-Za-z ]+?):\s*(.+?)(?=\s{2,}[A-Za-z ]+?:|\s*$)", nxt.strip())
                kv = {hkey(k): v.strip() for k, v in pairs}
                unit = next((v for k, v in kv.items() if k in ("soldper", "unit", "pack")), None)
                pr = next((v for k, v in kv.items() if k in ("price", "unitprice", "yourprice")), None)
                if unit is None or pr is None:
                    human.append((i + 1, ln.strip())); i += 1; continue
                add(i + 1, m.group(1), m.group(2), unit, pr)
                i += 2; continue
            if m2:
                desc, sku, tail = m2.group(1), m2.group(2), m2.group(3)
                mt = re.match(r"^(.*?)(?:\s+(?:per|/)\s+(.+))?$", tail)
                pr, unit = mt.group(1), mt.group(2)
                if pr.strip().lower().startswith("poa") and unit is None:
                    add(i + 1, sku, desc, "", pr)       # a POA line often carries no unit: kept, unit left blank, flagged
                    rows[-1]["review"] = "NO_PRICE;NO_UNIT"
                    human.append((i + 1, ln.strip() + "   [no price and no unit on this line]"))
                    i += 1; continue
                if unit is None:
                    human.append((i + 1, ln.strip())); i += 1; continue
                add(i + 1, sku, desc, unit, pr)
            i += 1
    if not rows and not human and any(l.strip() for l in lines):
        human.append((0, "no layout recognised"))
    return rows, human


def parse_file(path, default_currency=""):
    return parse_text(read_text(path), os.path.basename(path), default_currency)


def parse_many(paths, default_currency=""):
    rows, human = [], []
    for p in paths:
        r, h = parse_file(p, default_currency)
        rows += r
        human += [(os.path.basename(p), n, t) for n, t in h]
    return rows, human


REASON = {"NO_PRICE": "no price on the line (POA, call or blank)", "BAD_PRICE": "price text could not be read as one number",
          "UNKNOWN_CURRENCY": "the list does not say which currency it is in", "CURRENCY_ASSUMED": "currency was not stated; the one you gave was used",
          "BAD_UNIT": "pack or unit text not recognised", "PRICE_INCLUDES_GST": "the price says it includes GST; not used", "NO_UNIT": "no unit on the line"}


def run(paths, outdir, default_currency=""):
    """Reads every price-list file and writes prices.csv, prices.xlsx, needs_human.csv and run_summary.json. -> summary dict."""
    import json
    from .xlsxw import write_xlsx
    rows, human = parse_many(paths, default_currency)
    os.makedirs(outdir, exist_ok=True)
    table = [[r[c] for c in OUT_COLS] for r in rows]
    needs = []
    for r in rows:
        for fl in [f for f in r["review"].split(";") if f]:
            needs.append([r["file"], r["line"], r["sku"], fl, REASON.get(fl, fl)])
    for fname, n, text in human:
        needs.append([fname, n, "", "LINE_NOT_READ", text])
    nh_cols = ["file", "line", "sku", "code", "what_is_wrong"]
    with open(os.path.join(outdir, "prices.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n"); w.writerow(OUT_COLS); w.writerows(table)
    with open(os.path.join(outdir, "needs_human.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, lineterminator="\r\n"); w.writerow(nh_cols); w.writerows(needs)
    write_xlsx(os.path.join(outdir, "prices.xlsx"), [("Prices", OUT_COLS, table), ("Needs a human", nh_cols, needs)], numeric=("price",))
    codes = {}
    for n in needs:
        codes[n[3]] = codes.get(n[3], 0) + 1
    summary = dict(files_read=len(paths), rows=len(rows), suppliers=len({r["supplier"] for r in rows}), rows_with_a_flag=sum(1 for r in rows if r["review"]),
                   lines_not_read=len(human), flags_by_code=codes, default_currency=default_currency)
    with open(os.path.join(outdir, "run_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)
    return summary
