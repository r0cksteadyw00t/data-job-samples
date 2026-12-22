"""xlsxw.py - writes a plain .xlsx with the standard library only (zip of XML). Used by every job in this package."""
import zipfile
from xml.sax.saxutils import escape


def col_letter(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, sheets, numeric=()):
    """sheets: list of (name, columns, rows as lists). Columns named in `numeric` are written as numbers, the rest as text.
    Text is written as shared strings (the form every spreadsheet program writes)."""
    shared, index, refs = [], {}, [0]

    def sst(v):
        v = str(v)
        if v not in index:
            index[v] = len(shared); shared.append(v)
        return index[v]

    def cell(r, c, v, num):
        ref = "%s%d" % (col_letter(c), r)
        if v == "" or v is None:
            return ""
        if num:
            try:
                float(v)
                return '<c r="%s"><v>%s</v></c>' % (ref, v)
            except ValueError:
                pass
        refs[0] += 1
        return '<c r="%s" t="s"><v>%d</v></c>' % (ref, sst(v))
    parts = {}
    for n, (name, cols, rows) in enumerate(sheets, 1):
        nums = {i for i, c in enumerate(cols) if c in numeric}
        widths = "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i + 1, i + 1, w)
                         for i, w in enumerate(max([len(str(c))] + [min(len(str(r[i])), 60) for r in rows[:200]]) + 2 for i, c in enumerate(cols)))
        x = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
             '<cols>%s</cols><sheetData>' % widths]
        x.append('<row r="1">' + "".join(cell(1, i, c, False) for i, c in enumerate(cols)) + "</row>")
        for k, row in enumerate(rows, 2):
            x.append('<row r="%d">' % k + "".join(cell(k, i, v, i in nums) for i, v in enumerate(row)) + "</row>")
        x.append("</sheetData></worksheet>")
        parts["xl/worksheets/sheet%d.xml" % n] = "".join(x)
    parts["xl/sharedStrings.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="%d" uniqueCount="%d">'
                                     % (refs[0], len(shared)) + "".join('<si><t xml:space="preserve">%s</t></si>' % escape(s) for s in shared) + "</sst>")
    ct = "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % n for n in range(1, len(sheets) + 1))
    parts["[Content_Types].xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                                    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                                    '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>' + ct + '</Types>')
    parts["_rels/.rels"] = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'
    parts["xl/workbook.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                                + "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(s[0]), n, n) for n, s in enumerate(sheets, 1)) + "</sheets></workbook>")
    k = len(sheets) + 1
    parts["xl/_rels/workbook.xml.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                           + "".join('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet%d.xml"/>' % (n, n) for n in range(1, len(sheets) + 1))
                                           + '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>' % k
                                           + "</Relationships>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(parts, key=lambda p: (p != "[Content_Types].xml", p)):
            z.writestr(zipfile.ZipInfo(name, (2026, 12, 22, 0, 0, 0)), parts[name])
