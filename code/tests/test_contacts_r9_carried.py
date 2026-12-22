"""Offline tests: python -m unittest discover -s tests   (from the code folder). Hand-made fixtures only; the scoring files are never used here."""
import csv, os, sys, tempfile, unittest, zipfile, io
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from datajob import contacts as C
from datajob import gen_contacts as G

HEAD = "Name,Company,Email,Phone,Country,City,Joined,Order Value,Notes\r\n"


def run_csv(lines):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "in.csv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(HEAD + "".join(l + "\r\n" for l in lines))
    outs, needs, log, summary = C.clean(p, d)
    return outs, needs, log, summary, d


class TestNames(unittest.TestCase):
    def test_first_last(self): self.assertEqual(C.parse_name("jon bralin")[:2], ("Jon", "Bralin"))
    def test_comma_form(self): self.assertEqual(C.parse_name("BRALIN, JON")[:2], ("Jon", "Bralin"))
    def test_title_dropped(self): self.assertEqual(C.parse_name("Dr Jon Bralin")[:2], ("Jon", "Bralin"))
    def test_mc_and_apostrophe(self):
        self.assertEqual(C.parse_name("jon mcbralin")[1], "McBralin")
        self.assertEqual(C.parse_name("JON O'BRALIN")[1], "O'Bralin")
    def test_hyphen(self): self.assertEqual(C.parse_name("jon bralin-kerton")[1], "Bralin-Kerton")
    def test_one_word_flagged(self): self.assertEqual(C.parse_name("Cher")[2], ["MISSING_LAST_NAME"])
    def test_mojibake(self): self.assertEqual(C.fix_mojibake("JosÃ© MÃ¼ller"), "José Müller")
    def test_mojibake_leaves_clean_text(self): self.assertEqual(C.fix_mojibake("José"), "José")
    def test_company_suffix(self):
        self.assertEqual(C.company_canon("TELVEN SUPPLY PTY. LTD."), "Telven Supply Pty Ltd")
        self.assertEqual(C.company_canon("kenfir foods l.l.c."), "Kenfir Foods LLC")


class TestFields(unittest.TestCase):
    def test_email_forms(self):
        for raw in (" A.B@Dom.Example.COM ", "<a.b@dom.example.com>", "mailto:a.b@dom.example.com", "a.b (at) dom.example.com", "a.b[at]dom.example.com"):
            self.assertEqual(C.parse_email(raw), ("a.b@dom.example.com", None), raw)
    def test_bad_email(self): self.assertEqual(C.parse_email("not an email")[1], "BAD_EMAIL")
    def test_phone_au(self):
        for raw in ("0412 345 678", "04-1234-5678", "+61 412 345 678", "61412345678", "+61 (0)412 345 678"):
            self.assertEqual(C.parse_phone(raw)[0], "+61412345678", raw)
        self.assertEqual(C.parse_phone("(02) 5550 1234")[0], "+61255501234")
    def test_phone_uk(self):
        for raw in ("07700 900123", "+44 (0)7700 900123", "447700900123"):
            self.assertEqual(C.parse_phone(raw)[0], "+447700900123", raw)
        self.assertEqual(C.parse_phone("020 7946 0123")[0], "+442079460123")
    def test_phone_us(self):
        for raw in ("(415) 555-0132", "415.555.0132", "1-415-555-0132", "+1 415 555 0132", "4155550132"):
            self.assertEqual(C.parse_phone(raw)[0], "+14155550132", raw)
    def test_bad_phone_blank_not_guessed(self):
        self.assertEqual(C.parse_phone("12345"), ("", None, "BAD_PHONE"))
        self.assertEqual(C.parse_phone("N/A"), ("", None, None))
    def test_dates_by_country(self):
        self.assertEqual(C.parse_date("03/04/2022", "Australia")[0], "2022-04-03")
        self.assertEqual(C.parse_date("03/04/2022", "United States")[0], "2022-03-04")
        self.assertEqual(C.parse_date("13/04/2022", "United States")[0], "2022-04-13")
    def test_date_unknowable_is_refused(self): self.assertEqual(C.parse_date("03/04/2022", ""), ("", "AMBIGUOUS_DATE"))
    def test_date_other_forms(self):
        for raw in ("2022-04-03", "3 Apr 2022", "April 3, 2022", "03-Apr-22", "20220403", "44654", "3/4/22"):
            self.assertEqual(C.parse_date(raw, "Australia")[0], "2022-04-03", raw)
    def test_money(self):
        self.assertEqual(C.parse_money("$1,234.5", "Australia"), ("1234.50", "AUD", None))
        self.assertEqual(C.parse_money("US$ 1,234.50", "Australia"), ("1234.50", "USD", None))
        self.assertEqual(C.parse_money("1,234.50 GBP", "United Kingdom"), ("1234.50", "GBP", None))
        self.assertEqual(C.parse_money("1.234,50", "United States")[0], "1234.50")
    def test_dollar_with_no_country_not_guessed(self): self.assertEqual(C.parse_money("$10", "United Kingdom")[2], "AMBIGUOUS_CURRENCY")


class TestPipeline(unittest.TestCase):
    A = "Jon Bralin,Telven Supply Pty Ltd,jon.bralin@telven.example.com,0412 345 678,AU,Sydney,03/04/2022,$100.00,"
    A2 = '"BRALIN, JON",Telven Supply Pty. Ltd.,JON.BRALIN@TELVEN.EXAMPLE.COM,+61 412 345 678,Australia,sydney,2022-04-03,A$100,'

    def test_duplicate_merged_and_logged(self):
        outs, needs, log, s, d = run_csv([self.A, self.A2])
        self.assertEqual(len(outs), 1)
        self.assertEqual(outs[0]["source_rows"], "1;2")
        self.assertEqual(log[0][2], "same email, compatible name")
    def test_blank_filled_from_duplicate(self):
        outs, *_ = run_csv([self.A.replace("Sydney", ""), self.A2])
        self.assertEqual(outs[0]["city"], "Sydney")
    def test_shared_mailbox_not_merged(self):
        a = "Jon Bralin,Telven Pty Ltd,accounts@telven.example.com,,AU,,,,"
        b = "Mia Corlan,Telven Pty Ltd,accounts@telven.example.com,,AU,,,,"
        outs, needs, *_ = run_csv([a, b])
        self.assertEqual(len(outs), 2)
        self.assertTrue(any(n[2] == "POSSIBLE_DUPLICATE" for n in needs))
    def test_shared_mailbox_with_blank_name_not_merged(self):
        outs, *_ = run_csv(["Jon Bralin,Telven Pty Ltd,accounts@telven.example.com,,AU,,,,", ",Telven Pty Ltd,accounts@telven.example.com,,AU,,,,"])
        self.assertEqual(len(outs), 2)
    def test_namesakes_at_other_companies_not_merged(self):
        outs, *_ = run_csv([self.A, "Jon Bralin,Other Works Ltd,jon.bralin@other.example.org,07700 900123,UK,Leeds,,,"])
        self.assertEqual(len(outs), 2)
    def test_siblings_not_merged(self):
        outs, *_ = run_csv([self.A, "Mia Bralin,Telven Supply Pty Ltd,mia.bralin@telven.example.com,0412 345 678,AU,Sydney,,,"])
        self.assertEqual(len(outs), 2)
    def test_near_identical_first_names_with_two_emails_not_merged_and_listed(self):
        outs, needs, *_ = run_csv([self.A, "Jan Bralin,Telven Supply Pty Ltd,jan.bralin@telven.example.com,0412 345 678,AU,Sydney,,,"])
        self.assertEqual(len(outs), 2)
        self.assertTrue(any(n[2] == "POSSIBLE_DUPLICATE" for n in needs))
        self.assertTrue(all("POSSIBLE_DUPLICATE" in o["review"] for o in outs))
    # ---- round 9 rule: near-identical first names with the same phone never merge without an email match
    def test_r9_near_names_same_phone_one_email_blank_not_merged(self):
        outs, needs, *_ = run_csv([self.A, "Jan Bralin,Telven Supply Pty Ltd,,0412 345 678,AU,Sydney,,,"])
        self.assertEqual(len(outs), 2)
        self.assertTrue(any(n[2] == "POSSIBLE_DUPLICATE" for n in needs))
    def test_r9_near_names_same_phone_both_blank_email_not_merged(self):
        a = self.A.replace("jon.bralin@telven.example.com", "")
        outs, *_ = run_csv([a, "Jan Bralin,Telven Supply Pty Ltd,,0412 345 678,AU,Sydney,,,"])
        self.assertEqual(len(outs), 2)
    def test_r9_near_names_same_email_still_merged(self):
        outs, *_ = run_csv([self.A, self.A.replace("Jon Bralin", "Jno Bralin")])
        self.assertEqual(len(outs), 1)
    def test_r9_same_first_name_same_phone_no_email_still_merged(self):
        outs, *_ = run_csv([self.A, self.A.replace("jon.bralin@telven.example.com", "")])
        self.assertEqual(len(outs), 1)
    def test_r9_initial_against_full_name_still_merged(self):
        outs, *_ = run_csv([self.A, "J Bralin,Telven Supply Pty Ltd,,0412 345 678,AU,Sydney,,,"])
        self.assertEqual(len(outs), 1)
    def test_r9_chain_through_a_third_row_not_merged(self):
        # A (Jon, email) and C (Jan, no email, same phone) must stay apart even when a row B links to both by phone
        b = "Jon Bralin,Telven Supply Pty Ltd,,0412 345 678,AU,Sydney,,,"
        c = "Jan Bralin,Telven Supply Pty Ltd,,0412 345 678,AU,Sydney,,,"
        outs, *_ = run_csv([self.A, b, c])
        self.assertTrue(all(not ("1" in o["source_rows"].split(";") and "3" in o["source_rows"].split(";")) for o in outs))
    def test_same_name_company_one_email_blank_merged(self):
        outs, *_ = run_csv([self.A, self.A.replace("jon.bralin@telven.example.com", "")])
        self.assertEqual(len(outs), 1)
    def test_swapped_name_company_put_back(self):
        outs, needs, log, *_ = run_csv(["Telven Supply Pty Ltd,Jon Bralin,jon.bralin@telven.example.com,,AU,,,,"])
        self.assertEqual((outs[0]["first_name"], outs[0]["company"]), ("Jon", "Telven Supply Pty Ltd"))
        self.assertTrue(any("swapped" in l[2] for l in log))
    def test_email_in_notes_moved(self):
        outs, *_ = run_csv(["Jon Bralin,Telven Pty Ltd,,,AU,,,,reach me at jon@telven.example.com"])
        self.assertEqual(outs[0]["email"], "jon@telven.example.com")
    def test_city_in_country_column_moved(self):
        outs, *_ = run_csv(["Jon Bralin,Telven Pty Ltd,jon@telven.example.com,0412 345 678,Perth,,,,"])
        self.assertEqual((outs[0]["city"], outs[0]["country"]), ("Perth", "Australia"))
    def test_country_inferred_from_phone(self):
        outs, *_ = run_csv(["Jon Bralin,Telven Pty Ltd,jon@telven.example.com,+44 7700 900123,,,,,"])
        self.assertEqual(outs[0]["country"], "United Kingdom")
    def test_missing_required_is_listed_not_invented(self):
        outs, needs, *_ = run_csv([",Telven Pty Ltd,,0412 345 678,AU,,,,"])
        self.assertEqual((outs[0]["first_name"], outs[0]["email"]), ("", ""))
        codes = {n[2] for n in needs}
        self.assertTrue({"MISSING_NAME", "MISSING_EMAIL"} <= codes)
    def test_every_source_row_once(self):
        outs, *_ = run_csv([self.A, self.A2, "Mia Corlan,Other Ltd,mia@o.example.org,07700 900123,UK,,,,"])
        rows = sorted(int(x) for o in outs for x in o["source_rows"].split(";"))
        self.assertEqual(rows, [1, 2, 3])
    def test_deterministic_and_xlsx_has_three_sheets(self):
        o1 = run_csv([self.A, self.A2])[4]; o2 = run_csv([self.A, self.A2])[4]
        rd = lambda d: open(os.path.join(d, "contacts_clean.csv"), "rb").read()
        self.assertEqual(rd(o1), rd(o2))
        z = zipfile.ZipFile(os.path.join(o1, "contacts_clean.xlsx"))
        self.assertIsNone(z.testzip())
        wb = z.read("xl/workbook.xml").decode()
        self.assertEqual(wb.count("<sheet "), 3)
        self.assertIn("Needs a human", wb)
    def test_column_aliases_and_reordered_columns(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "in.csv")
        with open(p, "w", encoding="utf-8") as f:
            f.write("Email Address,Full Name,Telephone,Company\njon@telven.example.com,Jon Bralin,0412 345 678,Telven Pty Ltd\n")
        outs = C.clean(p, d)[0]
        self.assertEqual((outs[0]["first_name"], outs[0]["phone"]), ("Jon", "+61412345678"))


class TestGenerator(unittest.TestCase):
    def test_same_seed_same_file(self):
        a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
        G.write(5, a); G.write(5, b)
        for n in ("messy.csv", "truth_rows.csv", "truth_contacts.csv"):
            self.assertEqual(open(os.path.join(a, n), "rb").read(), open(os.path.join(b, n), "rb").read())
    def test_only_invented_domains(self):
        a = tempfile.mkdtemp(); G.write(6, a)
        for r in csv.DictReader(open(os.path.join(a, "truth_contacts.csv"), encoding="utf-8")):
            self.assertRegex(r["email"], r"@([a-z0-9]+\.)?[a-z0-9]*\.?example\.(com|org|net)$")


if __name__ == "__main__":
    unittest.main()
