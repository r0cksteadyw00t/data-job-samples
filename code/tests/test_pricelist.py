import os, sys, tempfile, unittest, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from datajob import pricelist as P, gen_prices as G

FIXED = """EXAMPLE SUPPLY PTY LTD
PRICE LIST effective 1 July 2026
All prices in AUD, excluding GST

SKU         Description               Unit          Price
BRK-1001    Zinc bolt M8              box of 50     $42.50
BRK-1002    Heavy duty angled         each          1,042.50
            bracket 40mm
BRK-1003    Brass latch M6            kg            POA

-------------------- Page 2 of 2 --------------------

SKU         Description               Unit          Price
BRK-1004    Nylon washer M10          pack 10       7.5
"""
DELIM = """Example Trade Ltd
Trade price list - 01/07/2026

Code|Item|Pack|Price (NZD)
WSH-2001|Flat clamp 25mm|bx/100|12.30
WSH-2002|Sealed gasket M6|each|POA
"""
COMMA = 'Name Co\nList\n\nItem,Code,UOM,Unit Price\n"Flat clamp, large",CLP-3001,ea,"1,200.00"\n'
TWO = """Example Parts Ltd
Valid from 2026-07-01
Prices quoted in USD

Part SPR-3001  Narrow spring M10
    Sold per: pk/10    Price: $469.10
Item SPR-3002  Round valve
    Unit: Roll    Your price: USD 12
"""
LEAD = """Example Wholesale Co
Catalogue prices as at July 2026 (GBP)

FASTENERS

Sealed bolt 40mm [CLP-7966] ... was \u00a348.14 now \u00a341.86 per each
Twin latch M6 (CLP-3239) ................. \u00a3396.66 / metre
Odd item [CLP-1111] ............ POA
"""


class T(unittest.TestCase):
    def test_price_plain(self): self.assertEqual(P.parse_price("42.5", "AUD")[0], "42.50")
    def test_price_symbol(self): self.assertEqual(P.parse_price("$42.50", "")[:2], ("42.50", ""))
    def test_price_commas(self): self.assertEqual(P.parse_price("1,042.50", "")[0], "1042.50")
    def test_price_code(self): self.assertEqual(P.parse_price("NZD 9.00", "")[:2], ("9.00", "NZD"))
    def test_price_pound(self): self.assertEqual(P.parse_price("\u00a35.00", "")[:2], ("5.00", "GBP"))
    def test_price_poa(self): self.assertEqual(P.parse_price("POA", "")[2], "NO_PRICE")
    def test_price_blank(self): self.assertEqual(P.parse_price("", "")[2], "NO_PRICE")
    def test_price_wasnow(self): self.assertEqual(P.parse_price("was $50.00 now $41.86", "")[0], "41.86")
    def test_price_bad(self): self.assertEqual(P.parse_price("12 or 14", "")[2], "BAD_PRICE")
    def test_unit_each(self): self.assertEqual(P.parse_unit("ea"), "each")
    def test_unit_box_of(self): self.assertEqual(P.parse_unit("Box of 100"), "box of 100")
    def test_unit_slash(self): self.assertEqual(P.parse_unit("bx/100"), "box of 100")
    def test_unit_space(self): self.assertEqual(P.parse_unit("pack 10"), "pack of 10")
    def test_unit_metre(self): self.assertEqual(P.parse_unit("m"), "metre")
    def test_unit_bad(self): self.assertIsNone(P.parse_unit("by the bucket"))

    def test_price_plus_gst_suffix(self): self.assertEqual(P.parse_price("42.50 + GST", "")[:3], ("42.50", "", ""))
    def test_price_ex_gst_suffix(self): self.assertEqual(P.parse_price("$42.50 ex GST", "")[0], "42.50")
    def test_price_ea_suffix(self): self.assertEqual(P.parse_price("42.50 ea", "")[0], "42.50")
    def test_price_inc_gst_not_used(self): self.assertEqual(P.parse_price("46.75 inc GST", "")[::2], ("", "PRICE_INCLUDES_GST"))
    def test_currency_in_footer(self):
        r, h = P.parse_text(DELIM.replace("Price (NZD)", "Price").replace("Trade price list - 01/07/2026", "Trade list") + "\nAll prices in NZD\n", "d.txt")
        self.assertEqual(r[0]["currency"], "NZD")
    def test_lowercase_sku_written_upper(self):
        r, h = P.parse_text(DELIM.replace("WSH-2001", "wsh-2001"), "d.txt")
        self.assertEqual(r[0]["sku"], "WSH-2001")
    def test_default_currency_flagged_when_used(self):
        r, h = P.parse_text(COMMA, "c.txt", "AUD")
        self.assertEqual((r[0]["currency"], "CURRENCY_ASSUMED" in r[0]["review"]), ("AUD", True))
    def test_default_currency_not_used_when_stated(self):
        r, h = P.parse_text(DELIM, "d.txt", "AUD")
        self.assertEqual(r[0]["currency"], "NZD")

    def test_fixed_rows(self):
        r, h = P.parse_text(FIXED, "f.txt")
        self.assertEqual([x["sku"] for x in r], ["BRK-1001", "BRK-1002", "BRK-1003", "BRK-1004"])
    def test_fixed_wrap(self):
        r, h = P.parse_text(FIXED, "f.txt")
        self.assertEqual(r[1]["description"], "Heavy duty angled bracket 40mm")
    def test_fixed_values(self):
        r, h = P.parse_text(FIXED, "f.txt")
        self.assertEqual((r[0]["price"], r[0]["unit"], r[0]["currency"], r[1]["price"]), ("42.50", "box of 50", "AUD", "1042.50"))
    def test_fixed_poa_flagged(self):
        r, h = P.parse_text(FIXED, "f.txt")
        self.assertEqual((r[2]["price"], r[2]["review"]), ("", "NO_PRICE"))
    def test_fixed_repeated_header_not_row(self):
        r, h = P.parse_text(FIXED, "f.txt")
        self.assertEqual(len(r), 4)
    def test_fixed_supplier(self):
        r, h = P.parse_text(FIXED, "f.txt")
        self.assertEqual(r[0]["supplier"], "EXAMPLE SUPPLY PTY LTD")
    def test_delim_pipe(self):
        r, h = P.parse_text(DELIM, "d.txt")
        self.assertEqual((r[0]["sku"], r[0]["description"], r[0]["unit"], r[0]["price"], r[0]["currency"]), ("WSH-2001", "Flat clamp 25mm", "box of 100", "12.30", "NZD"))
    def test_delim_poa(self):
        r, h = P.parse_text(DELIM, "d.txt")
        self.assertIn("NO_PRICE", r[1]["review"])
    def test_delim_comma_quoted(self):
        r, h = P.parse_text(COMMA, "c.txt")
        self.assertEqual((r[0]["description"], r[0]["price"], r[0]["unit"]), ("Flat clamp, large", "1200.00", "each"))
    def test_delim_no_currency_flagged(self):
        r, h = P.parse_text(COMMA, "c.txt")
        self.assertEqual((r[0]["currency"], "UNKNOWN_CURRENCY" in r[0]["review"]), ("", True))
    def test_two_line(self):
        r, h = P.parse_text(TWO, "t.txt")
        self.assertEqual([(x["sku"], x["unit"], x["price"], x["currency"]) for x in r], [("SPR-3001", "pack of 10", "469.10", "USD"), ("SPR-3002", "roll", "12.00", "USD")])
    def test_leader_wasnow(self):
        r, h = P.parse_text(LEAD, "l.txt")
        self.assertEqual((r[0]["sku"], r[0]["price"], r[0]["unit"], r[0]["currency"]), ("CLP-7966", "41.86", "each", "GBP"))
    def test_leader_slash_unit(self):
        r, h = P.parse_text(LEAD, "l.txt")
        self.assertEqual((r[1]["unit"], r[1]["price"]), ("metre", "396.66"))
    def test_leader_poa_no_unit_goes_to_human(self):
        r, h = P.parse_text(LEAD, "l.txt")
        self.assertEqual((r[2]["unit"], r[2]["review"], len(h)), ("", "NO_PRICE;NO_UNIT", 1))
    def test_crlf(self):
        r, h = P.parse_text(FIXED.replace("\n", "\r\n"), "f.txt")
        self.assertEqual(len(r), 4)
    def test_garbage_goes_to_human(self):
        r, h = P.parse_text("hello\nthis is not a price list\n", "g.txt")
        self.assertEqual((r, len(h)), ([], 1))
    def test_empty_file(self):
        self.assertEqual(P.parse_text("", "e.txt"), ([], []))
    def test_delim_short_line_to_human(self):
        r, h = P.parse_text(DELIM + "WSH-2003|only two\n", "d.txt")
        self.assertEqual((len(r), len(h)), (2, 1))
    def test_generator_same_seed_same_files(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            G.generate(5, a, 8); G.generate(5, b, 8)
            for fn in sorted(os.listdir(os.path.join(a, "lists"))):
                self.assertEqual(open(os.path.join(a, "lists", fn), "rb").read(), open(os.path.join(b, "lists", fn), "rb").read())
    def test_generator_different_seed_differs(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            G.generate(5, a, 4); G.generate(6, b, 4)
            self.assertNotEqual(open(os.path.join(a, "truth_prices.csv"), "rb").read(), open(os.path.join(b, "truth_prices.csv"), "rb").read())
    def test_generated_roundtrip_small(self):
        import csv
        with tempfile.TemporaryDirectory() as a:
            truth = G.generate(3, a, 8)
            rows, h = P.parse_many([os.path.join(a, "lists", f) for f in sorted(os.listdir(os.path.join(a, "lists")))])
            self.assertGreaterEqual(len(rows), len(truth) * 0.98)


if __name__ == "__main__":
    unittest.main()
