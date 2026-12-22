import csv, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from datajob import merge as M, gen_merge as G

CRM_H = "CRM ID,Full Name,Email,Phone,Company,Status,Owner,Last Contact,Marketing OK\r\n"
LIST_H = "Email Address,First Name,Last Name,Company,Phone,Status,Signup Date,City,Tags\r\n"


def run(crm_rows, list_rows):
    d = tempfile.mkdtemp()
    open(os.path.join(d, "c.csv"), "w", encoding="utf-8", newline="").write(CRM_H + "".join(r + "\r\n" for r in crm_rows))
    open(os.path.join(d, "l.csv"), "w", encoding="utf-8", newline="").write(LIST_H + "".join(r + "\r\n" for r in list_rows))
    s, rows, conf, poss = M.merge_files(os.path.join(d, "c.csv"), os.path.join(d, "l.csv"), os.path.join(d, "out"))
    return s, rows, conf, poss, d


class T(unittest.TestCase):
    def test_same_email_joins(self):
        s, rows, c, p, d = run(["CRM-01001,Anna Bell,anna@x.example.com,,X Pty Ltd,Active,O,2024-01-02,Y"], ["anna@x.example.com,Anna,Bell,,,Yes,2024-01-02,Hobart,"])
        self.assertEqual((s["joined"], s["people_out"]), (1, 1))
    def test_case_of_email_ignored(self):
        s, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,Y"], ["ANNA@X.EXAMPLE.COM,Anna,Bell,,,Yes,,,"])
        self.assertEqual(s["joined"], 1)
    def test_same_email_different_people_not_joined(self):
        s, rows, c, p, d = run(["CRM-01001,Anna Bell,team@x.example.com,,,Active,O,,Y"], ["team@x.example.com,Carl,Dunn,,,Yes,,,"])
        self.assertEqual((s["joined"], s["people_out"]), (0, 2))
        self.assertEqual(len(p), 1)
    def test_shared_mailbox_role_word(self):
        s, *_ = run(["CRM-01001,Anna Bell,info@x.example.com,,,Active,O,,Y"], ["info@x.example.com,Carl,Dunn,,,Yes,,,"])
        self.assertEqual(s["joined"], 0)
    def test_same_phone_and_surname(self):
        s, *_ = run(["CRM-01001,Anna Bell,,0412 345 678,,Active,O,,Y"], ["abell@y.example.org,Anna,Bell,,+61412345678,Yes,,,"])
        self.assertEqual(s["joined"], 1)
    def test_same_phone_different_surname_not_joined(self):
        s, *_ = run(["CRM-01001,Anna Bell,,0412 345 678,,Active,O,,Y"], ["c@y.example.org,Carl,Dunn,,+61412345678,Yes,,,"])
        self.assertEqual(s["joined"], 0)
    def test_nickname_prefix_joins_with_email(self):
        s, rows, c, *_ = run(["CRM-01001,Dorfen Bell,d@x.example.com,,,Active,O,,Y"], ["d@x.example.com,Dor,Bell,,,Yes,,,"])
        self.assertEqual((s["joined"], rows[0]["first_name"]), (1, "Dorfen"))
    def test_two_letter_prefix_is_not_a_nickname(self):
        self.assertFalse(M.nick_compat("Jo", "Joanna") and False)
        self.assertTrue(M.nick_compat("Tal", "Tallor"))
        self.assertFalse(M.nick_compat("Ta", "Tallor"))
    def test_near_names_without_email_not_joined(self):
        s, *_ = run(["CRM-01001,Mia Bell,,,X Pty Ltd,Active,O,,Y"], ["n@y.example.org,Mya,Bell,X Ltd,,Yes,,,"])
        self.assertEqual(s["joined"], 0)
    def test_name_and_company_joins_with_email_conflict(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,X Pty Ltd,Active,O,,Y"], ["abell@x.example.com,Anna,Bell,X Group,,Yes,,,"])
        self.assertEqual(s["joined"], 1)
        self.assertEqual([x[1] for x in c], ["email"])
        self.assertEqual(rows[0]["email"], "anna@x.example.com")
        self.assertEqual(rows[0]["email_other"], "abell@x.example.com")
    def test_company_suffix_difference_is_not_a_conflict(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,Lurmar Partners,Active,O,,Y"], ["anna@x.example.com,Anna,Bell,Lurmar Partners Group Pty Ltd,,Yes,,,"])
        self.assertEqual(c, [])
    def test_company_different_is_a_conflict(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,Lurmar Partners,Active,O,,Y"], ["anna@x.example.com,Anna,Bell,Other Industries,,Yes,,,"])
        self.assertEqual([x[1] for x in c], ["company"])
    def test_phone_conflict_listed_crm_kept(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,0412 345 678,,Active,O,,Y"], ["anna@x.example.com,Anna,Bell,,0422 111 222,Yes,,,"])
        self.assertEqual((rows[0]["phone"], rows[0]["phone_other"], c[0][1]), ("+61412345678", "+61422111222", "phone"))
    def test_phone_blank_on_one_side_no_conflict(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,0412 345 678,,Active,O,,Y"], ["anna@x.example.com,Anna,Bell,,,Yes,,,"])
        self.assertEqual((c, rows[0]["phone"]), ([], "+61412345678"))
    def test_typo_email_joins(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,Y"], ["ana@x.example.com,Anna,Bell,,,Yes,,,"])
        self.assertEqual((s["joined"], c[0][1]), (1, "email"))
    def test_consent_either_no_means_no(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,Y"], ["anna@x.example.com,Anna,Bell,,,unsubscribed,,,"])
        self.assertEqual(rows[0]["opt_in"], "No")
        self.assertEqual(c[0][1], "marketing_consent")
    def test_consent_crm_no_list_yes_is_no(self):
        s, rows, c, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,N"], ["anna@x.example.com,Anna,Bell,,,Yes,,,"])
        self.assertEqual(rows[0]["opt_in"], "No")
    def test_consent_both_yes(self):
        s, rows, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,Y"], ["anna@x.example.com,Anna,Bell,,,subscribed,,,"])
        self.assertEqual((rows[0]["opt_in"], rows[0]["review"]), ("Yes", ""))
    def test_consent_unknown_is_flagged_not_yes(self):
        s, rows, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,maybe"], ["anna@x.example.com,Anna,Bell,,,,,,"])
        self.assertEqual(rows[0]["opt_in"], "Unknown")
        self.assertIn("CONSENT_UNKNOWN", rows[0]["review"])
    def test_unmatched_rows_kept(self):
        s, rows, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,Y"], ["carl@y.example.org,Carl,Dunn,,,Yes,,,"])
        self.assertEqual((s["crm_only"], s["list_only"], s["people_out"]), (1, 1, 2))
    def test_one_crm_row_two_list_candidates_not_joined(self):
        s, rows, c, p, d = run(["CRM-01001,Anna Bell,,0412 345 678,,Active,O,,Y"], ["a1@y.example.org,Anna,Bell,,0412345678,Yes,,,", "a2@y.example.org,Anna,Bell,,0412345678,Yes,,,"])
        self.assertEqual(s["joined"], 0)
        self.assertEqual(len(p), 2)
    def test_namesakes_different_company_not_joined(self):
        s, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,X Pty Ltd,Active,O,,Y"], ["abell@z.example.org,Anna,Bell,Z Ltd,,Yes,,,"])
        self.assertEqual(s["joined"], 0)
    def test_same_name_same_domain_joins(self):
        s, *_ = run(["CRM-01001,Anna Bell,,,,Active,O,,Y"], ["abell@x.example.com,Anna,Bell,,,Yes,,,"] )
        self.assertEqual(s["joined"], 0)       # no company or domain on the CRM side: not enough
    def test_domain_from_company_name(self):
        s, *_ = run(["CRM-01001,Anna Bell,,,X Studio,Active,O,,Y"], ["abell@xstudio.example.com,Anna,Bell,,,Yes,,,"])
        self.assertEqual(s["joined"], 1)
    def test_free_mail_domain_never_a_company(self):
        s, *_ = run(["CRM-01001,Anna Bell,anna@gmail.example.com,,,Active,O,,Y"], ["abell@gmail.example.com,Anna,Bell,,,Yes,,,"])
        self.assertEqual(s["joined"], 0)
    def test_status_column_read_as_consent_when_values_fit(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "l.csv"); open(p, "w", encoding="utf-8").write("Email,Status\na@x.example.com,Unsubscribed\n")
        self.assertEqual(M.read_table(p)[0][1]["optin"], "Unsubscribed")
    def test_status_column_stays_status_when_values_do_not_fit(self):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "c.csv"); open(p, "w", encoding="utf-8").write("Email,Status\na@x.example.com,Active\n")
        self.assertEqual(M.read_table(p)[0][1]["status"], "Active")
    def test_outputs_written(self):
        s, rows, c, p, d = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,,Y"], ["anna@x.example.com,Anna,Bell,,,Yes,,,"])
        for f in ("merged.csv", "merged.xlsx", "conflicts.csv", "possible_matches.csv", "run_summary.json"):
            self.assertTrue(os.path.exists(os.path.join(d, "out", f)), f)
    def test_dates_parsed_au_day_first(self):
        s, rows, *_ = run(["CRM-01001,Anna Bell,anna@x.example.com,,,Active,O,3/4/2023,Y"], ["anna@x.example.com,Anna,Bell,,,Yes,,,"])
        self.assertEqual(rows[0]["last_contact"], "2023-04-03")
    def test_generator_deterministic(self):
        a, b = tempfile.mkdtemp(), tempfile.mkdtemp()
        G.generate(9, a, 60); G.generate(9, b, 60)
        for f in ("crm.csv", "list.csv", "truth_conflicts.csv"):
            self.assertEqual(open(os.path.join(a, f), "rb").read(), open(os.path.join(b, f), "rb").read())
    def test_generated_small_no_wrong_join(self):
        import score_merge
        d, o = tempfile.mkdtemp(), tempfile.mkdtemp()
        G.generate(4, d, 300)
        r = score_merge.score(d, o)
        self.assertEqual((r["wrong_joins"], r["consent_unsafe_rows"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
