#!/usr/bin/env python3
"""count_words.py FILE - counts the words of the '> ' message lines; each {{slot}} counts as one word (a long filled slot can push a bid over its limit; trim it)."""
import re, sys
for p in sys.argv[1:]:
    lines = [l[1:].strip() for l in open(p, encoding="utf-8").read().splitlines() if l.startswith(">")]
    text = re.sub(r"\{\{[^}]*\}\}", "SLOT", " ".join(lines))
    print("%s: %d words" % (p, len(text.split())))
