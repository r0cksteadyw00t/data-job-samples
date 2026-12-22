import csv, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from datajob import contacts as C, gen_faults as GF

H = "Name,Company,Email,Phone,Country,City,Joined,Order Value,Notes"


def write(text, name="in.csv", enc="utf-8"):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name)
    with open(p, "w", encoding=enc, newline="") as f:
        f.write(text)
    return p, d


class Header(unittest.TestCase):
    def test_exact_alias(self): self.assertEqual(C.map_header("Email"), "email")
    def test_hyphen_email(self): self.assertEqual(C.map_header("E-mail"), "email")
    def test_mobile_no(self): self.assertEqual(C.map_header("Mobile No."), "phone")
    def test_organisation_name_is_company(self): self.assertEqual(C.map_header("Organisation Name"), "company")
    def test_customer_name(self): self.assertEqual(C.map_header("Customer Name"), "name")
    def test_town_city(self): self.assertEqual(C.map_header("Town/City"), "city")
    def test_signup_hyphen(self): self.assertEqual(C.map_header("Sign-up Date"), "joined")
    def test_order_value_aud(self): self.assertEqual(C.map_header("Order Value (AUD)"), "value")
    def test_unknown_column_unused(self): self.assertEqual(C.map_header("Internal ID"), "")
    def test_region_unused(self): self.assertEqual(C.map_header("Region"), "")


class Shape(unittest.TestCase):
    ROW = "Anna Bell,X Pty Ltd,anna@x.example.com,0412 345 678,Australia,Hobart,14/08/2019,100.00,"
    def rows(self, text, **k):
        p, d = write(text, **k)
        return C.read_table(p)
    def test_comma(self):
        r, info = self.rows(H + "\r\n" + self.ROW + "\r\n")
        self.assertEqual((len(r), info["separator"]), (1, "comma"))
    def test_semicolon_bom(self):
        r, info = self.rows("\ufeff" + (H + "\n" + self.ROW + "\n").replace(",", ";"))
        self.assertEqual((len(r), info["separator"]), (1, "semicolon"))
    def test_tab_cr_only(self):
        r, info = self.rows((H + "\r" + self.ROW + "\r").replace(",", "\t"))
        self.assertEqual((len(r), info["separator"]), (1, "tab"))
    def test_pipe(self):
        r, info = self.rows((H + "\n" + self.ROW + "\n").replace(",", "|"))
        self.assertEqual(info["separator"], "pipe")
    def test_title_lines_above_header(self):
        r, info = self.rows("Customer export - run 3\nFilter: all\n\n\n" + H + "\n" + self.ROW + "\n")
        self.assertEqual((len(r), info["header_record"]), (1, 5))
    def test_record_numbers_count_after_header(self):
        r, info = self.rows(H + "\n" + self.ROW + "\n\n" + self.ROW + "\n")
        self.assertEqual([x[0] for x in r], [1, 3])
    def test_quoted_newline_in_cell(self):
        r, info = self.rows(H + '\nAnna Bell,X,a@x.example.com,,,,,,"line one\nline two"\n')
        self.assertEqual(len(r), 1)
    def test_no_header_is_an_error_not_a_guess(self):
        r, info = self.rows("hello,there\n1,2\n")
        self.assertEqual((r, "error" in info), ([], True))
    def test_clean_raises_on_no_header(self):
        p, d = write("hello,there\n1,2\n")
        with self.assertRaises(ValueError):
            C.clean(p, os.path.join(d, "o"))
    def test_unused_columns_listed(self):
        r, info = self.rows(H + ",Region\n" + self.ROW + ",North\n")
        self.assertEqual(info["columns_not_used"], ["Region"])
    def test_cp1252_file(self):
        p, d = write(H + "\nJos\u00e9 Bell,X,a@x.example.com,,,,,,\n", enc="cp1252")
        r, info = C.read_table(p)
        self.assertEqual(r[0][1]["name"], "Jos\u00e9 Bell")
    def test_clean_end_to_end_semicolon(self):
        p, d = write((H + "\n" + self.ROW + "\n").replace(",", ";"))
        outs, needs, log, summ = C.clean(p, os.path.join(d, "o"))
        self.assertEqual((outs[0]["email"], outs[0]["joined"]), ("anna@x.example.com", "2019-08-14"))


class Dates(unittest.TestCase):
    def test_order_dmy(self): self.assertEqual(C.date_order("25/8/2023"), "dmy")
    def test_order_mdy(self): self.assertEqual(C.date_order("8/25/2023"), "mdy")
    def test_order_amb(self): self.assertEqual(C.date_order("3/4/2023"), "amb")
    def test_order_same_numbers_not_ambiguous(self): self.assertIsNone(C.date_order("4/4/2023"))
    def test_order_text_date_none(self): self.assertIsNone(C.date_order("4 Apr 2023"))
    def run_rows(self, cells):
        text = H + "\n" + "".join("P%d Bell,X Pty Ltd,p%d@x.example.com,,Australia,Hobart,%s,1,\n" % (i, i, d) for i, d in enumerate(cells))
        p, d = write(text)
        outs, needs, log, summ = C.clean(p, os.path.join(d, "o"))
        return outs, needs, summ
    def test_one_convention_keeps_default(self):
        outs, needs, summ = self.run_rows(["25/8/2023", "3/4/2023"])
        self.assertEqual([o["joined"] for o in outs], ["2023-08-25", "2023-04-03"])
    def test_mixed_convention_blanks_ambiguous(self):
        outs, needs, summ = self.run_rows(["25/8/2023", "8/25/2023", "3/4/2023"])
        self.assertEqual([o["joined"] for o in outs], ["2023-08-25", "2023-08-25", ""])
    def test_mixed_flag_on_human_list(self):
        outs, needs, summ = self.run_rows(["25/8/2023", "8/25/2023", "3/4/2023"])
        self.assertIn("MIXED_DATE_ORDER", [n[2] for n in needs])
    def test_mixed_summary_reports_counts(self):
        outs, needs, summ = self.run_rows(["25/8/2023", "8/25/2023", "3/4/2023"])
        self.assertEqual(summ["date_order_by_country"]["Australia"], {"day_first": 1, "month_first": 1, "mixed": True, "sent_to_human": 1})
    def test_unambiguous_dates_survive_in_mixed_file(self):
        outs, needs, summ = self.run_rows(["25/8/2023", "8/25/2023", "2023-03-04", "4 Mar 2023"])
        self.assertEqual([o["joined"] for o in outs][2:], ["2023-03-04", "2023-03-04"])
    def test_mixed_is_per_country(self):
        text = H + "\nA Bell,X Pty Ltd,a@x.example.com,,Australia,,25/8/2023,1,\nB Bell,Y Inc,b@y.example.com,,United States,,8/25/2023,1,\nC Bell,Z Inc,c@z.example.com,,United States,,3/4/2023,1,\n"
        p, d = write(text)
        outs, needs, log, summ = C.clean(p, os.path.join(d, "o"))
        self.assertEqual(outs[2]["joined"], "2023-03-04")        # US only month-first evidence: month-first kept
        self.assertFalse(summ["date_order_by_country"]["United States"]["mixed"])


class Faults(unittest.TestCase):
    def test_generator_deterministic(self):
        a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
        GF.generate(5, a); GF.generate(5, b)
        for v in GF.VARIANTS:
            fa = [f for f in os.listdir(os.path.join(a, v)) if f.startswith("messy")][0]
            self.assertEqual(open(os.path.join(a, v, fa), "rb").read(), open(os.path.join(b, v, fa), "rb").read())
    def test_every_variant_has_truth(self):
        a = tempfile.mkdtemp()
        GF.generate(6, a)
        for v in GF.VARIANTS:
            self.assertTrue(os.path.exists(os.path.join(a, v, "truth_rows.csv")))


class Junk(unittest.TestCase):
    ROW = "Anna Bell,X Pty Ltd,anna@x.example.com,0412 345 678,Australia,Hobart,14/08/2019,100.00,"
    def rows(self, text):
        p, d = write(text)
        return C.read_table(p)
    def test_repeated_header_skipped(self):
        r, info = self.rows(H + "\n" + self.ROW + "\n" + H + "\n" + self.ROW.replace("Anna", "Bo") + "\n")
        self.assertEqual((len(r), info["skipped"]), (2, [(2, "repeated header row skipped")]))
    def test_total_row_skipped(self):
        r, info = self.rows(H + "\n" + self.ROW + "\nTotal,,,,,,,100.00,\n")
        self.assertEqual(len(r), 1)
    def test_subtotal_row_skipped(self):
        r, info = self.rows(H + "\n" + self.ROW + "\nSubtotal,,,,,,,100.00,\n")
        self.assertEqual(len(r), 1)
    def test_company_called_total_is_not_skipped(self):
        r, info = self.rows(H + "\nAnna Bell,Total Fitness Pty Ltd,,,,,,,\n")
        self.assertEqual(len(r), 1)
    def test_person_named_total_with_details_kept(self):
        r, info = self.rows(H + "\nTotal,X Pty Ltd,t@x.example.com,,,,,,\n")
        self.assertEqual(len(r), 1)                       # three details: not a total line
    def test_unlabelled_total_skipped(self):
        r, info = self.rows(H + "\n" + self.ROW + "\n,,,,,,,931640.35,\n")
        self.assertEqual(len(r), 1)
        self.assertIn("no name, company, email or phone", info["skipped"][0][1])
    def test_footer_single_cell_lines_skipped(self):
        r, info = self.rows(H + "\n" + self.ROW + "\nExported by the sales system\n12 rows\n")
        self.assertEqual((len(r), len(info["skipped"])), (1, 2))
    def test_skipped_rows_listed_in_change_log(self):
        p, d = write(H + "\n" + self.ROW + "\nTotal,,,,,,,100.00,\n")
        outs, needs, log, summ = C.clean(p, os.path.join(d, "o"))
        self.assertEqual(summ["junk_rows_skipped"], 1)
        self.assertTrue(any(x[2].startswith("row skipped") for x in log))
    def test_summary_group_count_ignores_skipped(self):
        p, d = write(H + "\n" + self.ROW + "\nTotal,,,,,,,100.00,\n")
        outs, needs, log, summ = C.clean(p, os.path.join(d, "o"))
        self.assertEqual(summ["merge_groups"], 0)


class SerialDates(unittest.TestCase):
    def test_serial_int(self): self.assertEqual(C.parse_date("44305", "Australia"), ("2021-04-19", None))
    def test_serial_float(self): self.assertEqual(C.parse_date("44305.0", "Australia"), ("2021-04-19", None))
    def test_serial_with_time_fraction(self): self.assertEqual(C.parse_date("44305.5", "Australia"), ("2021-04-19", None))
    def test_iso_with_time(self): self.assertEqual(C.parse_date("2023-08-25 00:00:00", "Australia"), ("2023-08-25", None))
    def test_iso_t(self): self.assertEqual(C.parse_date("2023-08-25T00:00:00", "Australia"), ("2023-08-25", None))
    def test_iso_t_zulu(self): self.assertEqual(C.parse_date("2023-08-25T10:30:00Z", "Australia"), ("2023-08-25", None))
    def test_day_first_with_time(self): self.assertEqual(C.parse_date("25/08/2023 14:30", "Australia"), ("2023-08-25", None))
    def test_small_number_still_refused(self): self.assertEqual(C.parse_date("1234", "Australia")[1], "BAD_DATE")


if __name__ == "__main__":
    unittest.main()
