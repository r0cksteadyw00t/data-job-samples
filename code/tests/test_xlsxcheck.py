import io, os, sys, tempfile, unittest, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from datajob import xlsxcheck as X, xlsxw, contacts as C


def good(path=None):
    path = path or os.path.join(tempfile.mkdtemp(), "g.xlsx")
    xlsxw.write_xlsx(path, [("Cleaned", ["id", "name", "order_value"], [["C1", "Anna", "12.50"], ["C2", "Bo <&> Dee", ""]]), ("Log", ["a"], [["x"]])], numeric=("order_value",))
    return path


def mutate(path, part, fn=None, drop=False, add=None):
    out = path + ".m.xlsx"
    with zipfile.ZipFile(path) as zi, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in zi.namelist():
            data = zi.read(n)
            if n == part:
                if drop:
                    continue
                data = fn(data.decode("utf-8")).encode("utf-8")
            zo.writestr(n, data)
        if add:
            zo.writestr(add[0], add[1])
    return out


def errs(p):
    return [m for l, m in X.check(p) if l == "ERROR"]


class T(unittest.TestCase):
    def test_good_file_is_clean(self): self.assertEqual(X.check(good()), [])
    def test_contacts_cleaner_output_is_clean(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "in.csv"); open(p, "w", encoding="utf-8").write("Name,Email\nAnna Bell,a@x.example.com\n")
        C.clean(p, os.path.join(d, "o"))
        self.assertEqual(X.check(os.path.join(d, "o", "contacts_clean.xlsx")), [])
    def test_inline_string_file_is_clean(self):
        p = good()
        def inline(s):
            return s.replace('t="s"><v>0</v>', 't="inlineStr"><is><t>x</t></is>', 1)
        self.assertEqual([m for l, m in X.check(mutate(p, "xl/worksheets/sheet1.xml", inline)) if l == "ERROR"], [])
    def test_not_a_zip(self):
        p = os.path.join(tempfile.mkdtemp(), "x.xlsx"); open(p, "wb").write(b"hello")
        self.assertIn("not a readable zip", errs(p)[0])
    def test_missing_file(self): self.assertIn("not a readable zip", errs("no_such_file.xlsx")[0])
    def test_content_types_missing(self):
        self.assertIn("[Content_Types].xml is missing", errs(mutate(good(), "[Content_Types].xml", drop=True)))
    def test_broken_xml_in_sheet(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace("</sheetData>", "")))
        self.assertTrue(any("not well-formed" in m for m in e))
    def test_sheet_without_content_type(self):
        e = errs(mutate(good(), "[Content_Types].xml", lambda s: s.replace('<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>', "")))
        self.assertTrue(any("sheet2.xml" in m and "content type" in m for m in e))
    def test_root_rels_missing_workbook(self):
        e = errs(mutate(good(), "_rels/.rels", lambda s: s.replace("officeDocument", "wrongThing")))
        self.assertTrue(any("officeDocument relationship" in m for m in e))
    def test_sheet_points_at_missing_part(self):
        e = errs(mutate(good(), "xl/_rels/workbook.xml.rels", lambda s: s.replace("worksheets/sheet2.xml", "worksheets/sheet9.xml")))
        self.assertTrue(any("sheet9.xml" in m for m in e))
    def test_sheet_name_too_long(self):
        e = errs(mutate(good(), "xl/workbook.xml", lambda s: s.replace('name="Log"', 'name="%s"' % ("L" * 32))))
        self.assertTrue(any("31 characters" in m for m in e))
    def test_sheet_name_illegal_char(self):
        e = errs(mutate(good(), "xl/workbook.xml", lambda s: s.replace('name="Log"', 'name="Log/1"')))
        self.assertTrue(any("rejects" in m for m in e))
    def test_duplicate_sheet_name(self):
        e = errs(mutate(good(), "xl/workbook.xml", lambda s: s.replace('name="Log"', 'name="cleaned"')))
        self.assertTrue(any("used twice" in m for m in e))
    def test_duplicate_sheet_id(self):
        e = errs(mutate(good(), "xl/workbook.xml", lambda s: s.replace('sheetId="2"', 'sheetId="1"')))
        self.assertTrue(any("sheetId" in m for m in e))
    def test_cells_out_of_order(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace('r="B2"', 'r="D2"').replace('r="C2"', 'r="C2"').replace('<c r="A2"', '<c r="E2"')))
        self.assertTrue(any("out of order" in m or "duplicate" in m for m in e))
    def test_rows_out_of_order(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace('<row r="3">', '<row r="1">')))
        self.assertTrue(any("not ascending" in m for m in e))
    def test_cell_in_wrong_row(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace('<c r="A3"', '<c r="A9"')))
        self.assertTrue(any("sits in row" in m for m in e))
    def test_number_cell_holds_text(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace("<v>12.50</v>", "<v>twelve</v>")))
        self.assertTrue(any("number cell" in m for m in e))
    def test_shared_string_index_beyond_table(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace('t="s"><v>0</v>', 't="s"><v>99</v>', 1)))
        self.assertTrue(any("points at shared string 99" in m for m in e))
    def test_shared_string_unique_count_wrong(self):
        e = errs(mutate(good(), "xl/sharedStrings.xml", lambda s: s.replace('uniqueCount="', 'uniqueCount="9')))
        self.assertTrue(any("uniqueCount" in m for m in e))
    def test_shared_string_count_warning(self):
        f = X.check(mutate(good(), "xl/sharedStrings.xml", lambda s: s.replace(' count="', ' count="7')))
        self.assertTrue(any(l == "WARN" and "count=" in m for l, m in f))
    def test_element_order_wrong(self):
        def swap(s):
            a = s.index("<cols>"); b = s.index("</cols>") + 7
            cols = s[a:b]
            s = s[:a] + s[b:]
            return s.replace("</sheetData>", "</sheetData>" + cols)
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", swap))
        self.assertTrue(any("wrong order" in m for m in e))
    def test_column_definitions_overlap(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace('<col min="2" max="2"', '<col min="1" max="2"')))
        self.assertTrue(any("overlap" in m for m in e))
    def test_dimension_too_small(self):
        e = errs(mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace("<sheetViews>", '<dimension ref="A1:A1"/><sheetViews>')))
        self.assertTrue(any("does not cover" in m for m in e))
    def test_unused_worksheet_part_warns(self):
        f = X.check(mutate(good(), "none", add=("xl/worksheets/sheet7.xml", "<worksheet xmlns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'><sheetData/></worksheet>")))
        self.assertTrue(any("sheet7.xml" in m for l, m in f))
    def test_unsafe_part_name(self):
        e = errs(mutate(good(), "none", add=("xl/../../evil.xml", "<a/>")))
        self.assertTrue(any("unsafe" in m for m in e))
    def test_workbook_without_sheets(self):
        e = errs(mutate(good(), "xl/workbook.xml", lambda s: s.replace("<sheets>", "<sheets x='1'>").replace("sheet name=", "zz name=")))
        self.assertTrue(e)
    def test_cli_exit_codes(self):
        import subprocess
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        r1 = subprocess.run([sys.executable, "-m", "datajob", "xlsxcheck", good()], cwd=root, capture_output=True, text=True, creationflags=flags)
        self.assertEqual((r1.returncode, "VALID" in r1.stdout), (0, True))
        r2 = subprocess.run([sys.executable, "-m", "datajob", "xlsxcheck", mutate(good(), "xl/worksheets/sheet1.xml", lambda s: s.replace("</sheetData>", ""))], cwd=root, capture_output=True, text=True, creationflags=flags)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("INVALID", r2.stdout)


if __name__ == "__main__":
    unittest.main()
