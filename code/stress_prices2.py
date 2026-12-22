#!/usr/bin/env python3
"""stress_prices.py SRC_DIR OUT_DIR - makes a harder copy of a generated folder by text edits the parser was not built for, keeps the answer table.
Mutations by file number k (1-based): k%7==1 currency moved to a footer; k%7==2 every price gets ' + GST'; k%7==3 SKUs lower-cased;
k%7==4 price column gets 'ea' after each price; k%7==5 every price says 'inc GST' with a different (higher) number, so the right answer is blank and flagged; k%7==6 decimal commas (42,50); k%7==0 untouched control."""
import os, re, shutil, sys
src, out = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(out, "lists"), exist_ok=True)
shutil.copy(os.path.join(src, "truth_prices.csv"), os.path.join(out, "truth_prices.csv"))
for fn in sorted(os.listdir(os.path.join(src, "lists"))):
    k = int(re.search(r"(\d+)", fn).group(1))
    t = open(os.path.join(src, "lists", fn), encoding="utf-8", newline="").read()
    m = k % 7
    if m == 1:
        lines = t.split("\n")
        cur = None
        for i, l in enumerate(lines[:6]):
            mm = re.search(r"\b(AUD|NZD|USD|GBP)\b", l)
            if mm:
                cur = mm.group(1); lines[i] = re.sub(r"[,(]?\s*\b(AUD|NZD|USD|GBP)\b\)?", "", l) if "Currency" not in l else "Currency: see foot"
        t = "\n".join(lines) + "\nAll prices in %s\n" % cur if cur else t
    elif m == 2:
        t = re.sub(r"(\d+\.\d\d)(?=\s*(\r?\n|per |/|$))", r"\1 + GST", t)
    elif m == 3:
        t = re.sub(r"\b([A-Z]{3})-(\d{4})\b", lambda x: x.group(0).lower(), t)
    elif m == 4:
        t = re.sub(r"(\d+\.\d\d)(?=\s*(\r?\n))", r"\1 ea", t)
    if m == 5:
        t = re.sub(r"(\d+\.\d\d)(?=\s*(\r?\n))", lambda x: "%.2f inc GST" % (float(x.group(1)) * 1.1), t)
    elif m == 6:
        t = re.sub(r"(?<![\d.,])(\d{1,3}),?(\d{0,3})\.(\d\d)(?![\d])", lambda x: x.group(0).replace(".", "#").replace(",", "").replace("#", ","), t)
    open(os.path.join(out, "lists", fn), "w", encoding="utf-8", newline="").write(t)
