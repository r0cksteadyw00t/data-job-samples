#!/usr/bin/env python3
"""xlsxcheck.py - checks an .xlsx file WITHOUT a spreadsheet program, by script, against the minimal rules of the spreadsheet file format
(ECMA-376 / ISO 29500, SpreadsheetML). Standard library only. It cannot say a program will open the file; it says the structural rules that
make programs refuse a file are all met. Findings are ERROR (a program would likely refuse or repair the file) or WARN.

Checks: zip integrity and CRC, no duplicate or unsafe part names; every part that is XML is well-formed; [Content_Types].xml present and
covers every part; the package root relationship points at a workbook part that exists; workbook sheets have unique legal names (31 characters
at most, none of the characters [ ] : * ? / or a backslash), distinct ids, and a relationship that points at a worksheet part that exists with the worksheet content type;
element order inside each worksheet follows the schema sequence; rows ascend, cells ascend inside a row, no cell twice, every reference
fits its row; number cells hold numbers; shared-string cells point at an existing string and the table's counts match; columns do not overlap;
the sheet dimension (if present) covers the data."""
import posixpath, re, sys, zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships", "ct": "http://schemas.openxmlformats.org/package/2006/content-types"}
CT_WORKBOOK = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
CT_SHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
CT_SST = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
REL_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
REL_SHEET = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"
REL_SST = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings"
SHEET_ORDER = ["sheetPr", "dimension", "sheetViews", "sheetFormatPr", "cols", "sheetData", "sheetCalcPr", "sheetProtection", "protectedRanges", "scenarios",
               "autoFilter", "sortState", "dataConsolidate", "customSheetViews", "mergeCells", "phoneticPr", "conditionalFormatting", "dataValidations",
               "hyperlinks", "printOptions", "pageMargins", "pageSetup", "headerFooter", "rowBreaks", "colBreaks", "customProperties", "cellWatches",
               "ignoredErrors", "smartTags", "drawing", "legacyDrawing", "legacyDrawingHF", "picture", "oleObjects", "controls", "webPublishItems", "tableParts", "extLst"]
BAD_SHEET_CHARS = set("[]:*?/" + chr(92))


def col_num(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


def local(tag):
    return tag.split("}")[-1]


def check(path):
    """-> list of (level, message). Empty list = no findings."""
    F = []
    err = lambda m: F.append(("ERROR", m))
    warn = lambda m: F.append(("WARN", m))
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, FileNotFoundError, OSError) as e:
        return [("ERROR", "not a readable zip file: %s" % e)]
    with z:
        bad = z.testzip()
        if bad:
            err("zip CRC failure in part %s" % bad)
        names = z.namelist()
        if len(names) != len(set(names)):
            err("a part name appears twice in the zip")
        for n in names:
            if n.startswith("/") or ".." in n.split("/") or chr(92) in n:
                err("unsafe part name %r" % n)
        parsed = {}
        for n in names:
            if n.endswith("/"):
                continue
            if n.endswith(".xml") or n.endswith(".rels"):
                try:
                    parsed[n] = ET.fromstring(z.read(n))
                except ET.ParseError as e:
                    err("part %s is not well-formed XML: %s" % (n, e))
        # content types
        if "[Content_Types].xml" not in names:
            err("[Content_Types].xml is missing")
            return F
        if "[Content_Types].xml" not in parsed:
            return F
        ct = parsed["[Content_Types].xml"]
        defaults = {d.get("Extension", "").lower(): d.get("ContentType") for d in ct.findall("ct:Default", NS)}
        overrides = {o.get("PartName"): o.get("ContentType") for o in ct.findall("ct:Override", NS)}
        for o in overrides:
            if o.lstrip("/") not in names:
                err("content type override for a part that is not in the file: %s" % o)
        ctype = {}
        for n in names:
            if n.endswith("/") or n == "[Content_Types].xml":
                continue
            c = overrides.get("/" + n) or defaults.get(n.rsplit(".", 1)[-1].lower() if "." in n else "")
            if c is None:
                err("part %s has no content type (no Default for its extension and no Override)" % n)
            ctype[n] = c
        # package relationships
        if "_rels/.rels" not in parsed:
            err("_rels/.rels is missing or unreadable")
            return F
        root_rels = parsed["_rels/.rels"].findall("rel:Relationship", NS)
        docs = [r for r in root_rels if r.get("Type") == REL_DOC]
        if len(docs) != 1:
            err("the package must have exactly one officeDocument relationship, found %d" % len(docs))
            return F
        wb_path = docs[0].get("Target").lstrip("/")
        if wb_path not in names:
            err("workbook part %s does not exist" % wb_path)
            return F
        if ctype.get(wb_path) != CT_WORKBOOK:
            err("workbook part has content type %r, expected the spreadsheet main type" % ctype.get(wb_path))
        wb = parsed.get(wb_path)
        if wb is None:
            return F
        rels_path = posixpath.join(posixpath.dirname(wb_path), "_rels", posixpath.basename(wb_path) + ".rels")
        rel_by_id = {}
        if rels_path in parsed:
            for r in parsed[rels_path].findall("rel:Relationship", NS):
                if r.get("Id") in rel_by_id:
                    err("duplicate relationship id %s in the workbook relationships" % r.get("Id"))
                rel_by_id[r.get("Id")] = r
        else:
            err("workbook relationships part %s is missing" % rels_path)
        sheets = wb.findall("m:sheets/m:sheet", NS)
        if not sheets:
            err("workbook has no sheets")
        seen_names, seen_ids = set(), set()
        sst_path = None
        for r in rel_by_id.values():
            if r.get("Type") == REL_SST:
                sst_path = posixpath.normpath(posixpath.join(posixpath.dirname(wb_path), r.get("Target"))) if not r.get("Target").startswith("/") else r.get("Target").lstrip("/")
        sst_count = None
        if sst_path:
            if sst_path not in names:
                err("shared strings part %s is listed but missing" % sst_path)
            elif sst_path in parsed:
                sst = parsed[sst_path]
                si = sst.findall("m:si", NS)
                sst_count = len(si)
                if sst.get("uniqueCount") is not None and int(sst.get("uniqueCount")) != len(si):
                    err("shared strings uniqueCount=%s but the table holds %d strings" % (sst.get("uniqueCount"), len(si)))
                if ctype.get(sst_path) != CT_SST:
                    err("shared strings part has the wrong content type")
        total_s_refs = 0
        for s in sheets:
            nm, sid, rid = s.get("name"), s.get("sheetId"), s.get("{%s}id" % NS["r"])
            if not nm or len(nm) > 31:
                err("sheet name %r is empty or longer than 31 characters" % nm)
            elif BAD_SHEET_CHARS & set(nm) or nm.startswith("'") or nm.endswith("'"):
                err("sheet name %r has a character a spreadsheet program rejects" % nm)
            if nm and nm.lower() in seen_names:
                err("sheet name %r used twice (names are not case sensitive)" % nm)
            seen_names.add((nm or "").lower())
            if sid in seen_ids:
                err("sheetId %s used twice" % sid)
            seen_ids.add(sid)
            rel = rel_by_id.get(rid)
            if rel is None:
                err("sheet %r points at relationship %s which does not exist" % (nm, rid)); continue
            if rel.get("Type") != REL_SHEET:
                err("sheet %r relationship is not a worksheet relationship" % nm)
            target = rel.get("Target")
            sp = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(wb_path), target))
            if sp not in names:
                err("sheet %r points at part %s which does not exist" % (nm, sp)); continue
            if ctype.get(sp) != CT_SHEET:
                err("sheet part %s has content type %r, expected the worksheet type" % (sp, ctype.get(sp)))
            ws = parsed.get(sp)
            if ws is None:
                continue
            total_s_refs += check_sheet(ws, nm, sst_count, err, warn)
        for n in names:
            if n.startswith("xl/worksheets/") and n.endswith(".xml") and not any(posixpath.normpath(posixpath.join(posixpath.dirname(wb_path), r.get("Target"))) == n for r in rel_by_id.values()):
                warn("worksheet part %s is in the file but no sheet uses it" % n)
        if sst_path and sst_path in parsed and parsed[sst_path].get("count") is not None and int(parsed[sst_path].get("count")) != total_s_refs:
            warn("shared strings count=%s but %d cells use shared strings" % (parsed[sst_path].get("count"), total_s_refs))
    return F


def check_sheet(ws, name, sst_count, err, warn):
    order = [local(c.tag) for c in ws]
    idx = []
    for t in order:
        if t not in SHEET_ORDER:
            warn("sheet %r has an element %s this check does not know" % (name, t))
        else:
            idx.append(SHEET_ORDER.index(t))
    if idx != sorted(idx):
        err("sheet %r: elements are in the wrong order (%s); a program may refuse the file" % (name, ", ".join(order)))
    if order.count("sheetData") != 1:
        err("sheet %r must have exactly one sheetData, has %d" % (name, order.count("sheetData")))
    cols = ws.findall("m:cols/m:col", NS)
    last = 0
    for c in cols:
        mn, mx = int(c.get("min", 0)), int(c.get("max", 0))
        if mn < 1 or mx < mn:
            err("sheet %r: a column definition has min=%s max=%s" % (name, mn, mx))
        if mn <= last:
            err("sheet %r: column definitions overlap or are out of order" % name)
        last = max(last, mx)
    sd = ws.find("m:sheetData", NS)
    if sd is None:
        return 0
    prev_r, max_row, max_col, s_refs = 0, 0, 0, 0
    for row in sd.findall("m:row", NS):
        rn = row.get("r")
        if rn is None or not rn.isdigit() or int(rn) <= prev_r:
            err("sheet %r: row number %r is missing, not a number or not ascending (after %d)" % (name, rn, prev_r)); prev_r = int(rn) if rn and rn.isdigit() else prev_r
        else:
            prev_r = int(rn)
        max_row = max(max_row, prev_r)
        prev_c = 0
        for c in row.findall("m:c", NS):
            ref = c.get("r", "")
            m = re.fullmatch(r"([A-Z]{1,3})(\d+)", ref)
            if not m:
                err("sheet %r: cell reference %r is not valid" % (name, ref)); continue
            if int(m.group(2)) != prev_r:
                err("sheet %r: cell %s sits in row %d" % (name, ref, prev_r))
            cn = col_num(m.group(1))
            if cn > 16384:
                err("sheet %r: column in %s is beyond XFD" % (name, ref))
            if cn <= prev_c:
                err("sheet %r: cell %s is a duplicate or out of order in its row" % (name, ref))
            prev_c = cn
            max_col = max(max_col, cn)
            t = c.get("t")
            v = c.find("m:v", NS)
            if t == "s":
                s_refs += 1
                if v is None or not (v.text or "").strip().isdigit():
                    err("sheet %r: cell %s is a shared-string cell without a valid index" % (name, ref))
                elif sst_count is None:
                    err("sheet %r: cell %s uses a shared string but the file has no shared strings part" % (name, ref))
                elif int(v.text) >= sst_count:
                    err("sheet %r: cell %s points at shared string %s but only %d exist" % (name, ref, v.text, sst_count))
            elif t in (None, "n"):
                if v is not None:
                    try:
                        float(v.text)
                    except (TypeError, ValueError):
                        err("sheet %r: cell %s is a number cell holding %r" % (name, ref, v.text))
            elif t == "inlineStr":
                if c.find("m:is", NS) is None:
                    err("sheet %r: cell %s is inlineStr without an <is> element" % (name, ref))
            elif t == "b":
                if v is None or (v.text or "") not in ("0", "1"):
                    err("sheet %r: boolean cell %s must hold 0 or 1" % (name, ref))
            elif t not in ("str", "e", "d"):
                err("sheet %r: cell %s has unknown type %r" % (name, ref, t))
    dim = ws.find("m:dimension", NS)
    if dim is not None:
        m = re.fullmatch(r"[A-Z]+\d+(?::([A-Z]+)(\d+))?", dim.get("ref", ""))
        if not m:
            err("sheet %r: dimension %r is not valid" % (name, dim.get("ref")))
        elif m.group(1) and (col_num(m.group(1)) < max_col or int(m.group(2)) < max_row):
            err("sheet %r: dimension %s does not cover the data (to column %d, row %d)" % (name, dim.get("ref"), max_col, max_row))
    return s_refs


def main(argv):
    if not argv:
        print("usage: python -m datajob xlsxcheck FILE.xlsx [FILE.xlsx ...]")
        return 2
    code = 0
    for p in argv:
        f = check(p)
        errs = [m for l, m in f if l == "ERROR"]
        print("%s: %s (%d errors, %d warnings)" % (p, "VALID" if not errs else "INVALID", len(errs), len(f) - len(errs)))
        for l, m in f:
            print("  %s %s" % (l, m))
        code = code or (1 if errs else 0)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
