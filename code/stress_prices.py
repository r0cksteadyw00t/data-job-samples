#!/usr/bin/env python3
"""stress_prices.py SRC_DIR OUT_DIR - makes a harder copy of a generated folder by text edits the parser was not built for, keeps the answer table.
Mutations by file number k (1-based): k%5==1 currency moved to a footer; k%5==2 every price gets ' + GST'; k%5==3 SKUs lower-cased;
k%5==4 price column gets 'ea' after each price; k%5==0 untouched control."""
import os, re, shutil, sys
src, out = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(out, "lists"), exist_ok=True)
shutil.copy(os.path.join(src, "truth_prices.csv"), os.path.join(out, "truth_prices.csv"))
for fn in sorted(os.listdir(os.path.join(src, "lists"))):
    k = int(re.search(r"(\d+)", fn).group(1))
    t = open(os.path.join(src, "lists", fn), encoding="utf-8", newline="").read()
    m = k % 5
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
    open(os.path.join(out, "lists", fn), "w", encoding="utf-8", newline="").write(t)
