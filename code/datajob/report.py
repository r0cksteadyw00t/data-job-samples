"""report.py - the one-page buyer report. Plain text. Every figure is counted from the run itself; nothing is estimated.
Buyer-facing rules (COMMON.md rule 6): no tool or software named, no mention of AI, no claim about the sender that is not a count from this run,
no city (rule 11). Each text must pass check_replies.py --send --all."""
import re

CODE_TEXT = {
    "MISSING_LAST_NAME": "only one name word, surname unknown", "MISSING_NAME": "no name on any row of the contact", "MISSING_COMPANY": "no company",
    "MISSING_EMAIL": "no email on any row", "BAD_EMAIL": "email present but not a valid address", "BAD_PHONE": "phone number not readable as a valid number",
    "AMBIGUOUS_DATE": "day and month order unknown (no country)", "MIXED_DATE_ORDER": "the file mixes day-first and month-first dates for the country, so this date was not guessed",
    "BAD_DATE": "date not readable", "AMBIGUOUS_CURRENCY": "currency unknown", "BAD_VALUE": "amount not readable", "COUNTRY_MISMATCH": "country disagrees with the phone number",
    "BAD_COUNTRY": "country text not recognised", "FIELD_CONFLICT": "rows of one contact disagree on a value", "POSSIBLE_DUPLICATE": "looks like a repeat but was not merged",
    "NO_PRICE": "no price on the line", "BAD_PRICE": "price not readable as one number", "UNKNOWN_CURRENCY": "currency not stated in the list", "CURRENCY_ASSUMED": "currency assumed from your instruction",
    "BAD_UNIT": "pack or unit text not recognised", "PRICE_INCLUDES_GST": "the price includes GST, so it was not used", "NO_UNIT": "no unit on the line", "LINE_NOT_READ": "line looked like an item but could not be read",
    "CONFLICT_EMAIL": "the two files hold different email addresses", "CONFLICT_PHONE": "different phone numbers", "CONFLICT_COMPANY": "different company names",
    "CONFLICT_FIRST_NAME": "different forms of the first name", "CONFLICT_MARKETING_CONSENT": "the two files disagree on marketing consent", "CONSENT_UNKNOWN": "marketing consent not stated",
    "POSSIBLE_MATCH": "possible match with a row in the other file, not joined",
}


def n(x):
    return "{:,}".format(x)


def pct(a, b):
    return "0%" if not b else "%.1f%%" % (100.0 * a / b)


def reasons(codes):
    if not codes:
        return ["  (none)"]
    return ["  %s: %s (%s)" % (n(v), CODE_TEXT.get(k, k), k) for k, v in sorted(codes.items(), key=lambda kv: (-kv[1], kv[0]))]


def ten_rows(first_file, key_col, extra):
    return ["HOW TO CHECK TEN ROWS YOURSELF",
            "1. Open %s and pick any ten rows." % first_file,
            "2. %s" % key_col,
            "3. Compare each cell with the original. The change should be a tidier form of the same value: nothing new added, nothing dropped.",
            "4. %s" % extra,
            "If any of the ten is wrong, tell me which row and what it should read."]


def contacts_report(fname, info, summ, needs, checked):
    rows_in, rows_out = summ["source_rows"], summ["output_rows"]
    codes = {}
    for nrow in needs:
        codes[nrow[2]] = codes.get(nrow[2], 0) + 1
    L = ["CLEAN-UP REPORT: contact list", "",
         "File received: %s (%s rows read, below the header line)." % (fname, n(rows_in)),
         "How it was read: columns separated by %s; the header was found on line %d." % (info.get("separator", "comma"), info.get("header_record", 1))]
    if info.get("columns_not_used"):
        L.append("Columns not used (not contact fields): %s." % ", ".join(info["columns_not_used"]))
    L += ["", "WHAT WAS CHANGED",
          "- Rows delivered: %s. %s rows were repeats of another row and were merged into it, in %s groups. Every group is on the Change log sheet with the reason." % (n(rows_out), n(summ["rows_merged_away"]), n(summ["merge_groups"])),
          "- %s values sat in the wrong column (name and company swapped, email in the notes, and so on) and were moved back. Each move is on the Change log sheet." % n(summ["wrong_column_values_moved"])]
    if summ.get("junk_rows_skipped"):
        L.append("- %s rows were not contacts (repeated header lines, total lines) and were left out. Each is on the Change log sheet." % n(summ["junk_rows_skipped"]))
    L += ["- Every name, email, phone number, date and amount was written in one fixed form: names as first and last name; emails in lower case; phone numbers with the country code; dates as YYYY-MM-DD; amounts as a number plus a currency code.", "",
          "WHAT NEEDS A PERSON",
          "- %s of %s delivered rows (%s) carry a review note and are listed on the Needs a human sheet. Reasons:" % (n(summ["rows_needing_a_human"]), n(rows_out), pct(summ["rows_needing_a_human"], rows_out))]
    L += reasons(codes)
    L.append("- %s pairs of rows look alike but were not merged; both rows are kept." % n(summ["pairs_refused_not_merged"]))
    for country, d in sorted((summ.get("date_order_by_country") or {}).items()):
        if d["mixed"]:
            L.append("- Dates in %s: %s rows prove day-first and %s prove month-first, so the file mixes the two. %s ambiguous dates were left blank for you to settle." % (country, n(d["day_first"]), n(d["month_first"]), n(d["sent_to_human"])))
    L += ["Nothing marked for a person was guessed: the cell is blank or the rows are kept apart.", ""]
    L += ten_rows("the cleaned file", "The column source_rows gives the row numbers in your original file, counting the first row under the header as 1.",
                  "For a row with two or more numbers in source_rows, read the matching line of the Change log: it says why they were joined. Check that they are one person.")
    L += ["", "FILE CHECK", "The spreadsheet file was tested against the file format rules by script: %s." % checked]
    return "\n".join(L) + "\n"


def prices_report(summ, checked):
    codes = summ["flags_by_code"]
    L = ["CLEAN-UP REPORT: supplier price lists", "",
         "Files received: %s, from %s suppliers." % (n(summ["files_read"]), n(summ["suppliers"])),
         "", "WHAT WAS CHANGED",
         "- %s item lines were read into one table with the columns file, line, supplier, sku, description, unit, price, currency, review." % n(summ["rows"]),
         "- The four layouts found in price lists (fixed columns, separated columns, two lines per item, dotted lines) were all read into the same form.",
         "- Units are written one way (for example box of 100). Prices are plain numbers with two decimals; a was and now price takes the now price. Wrapped descriptions are joined to their item.",
         "- The columns file and line give the place in the original file for every row.", "",
         "WHAT NEEDS A PERSON",
         "- %s of %s rows (%s) carry a note, and %s lines that looked like items could not be read. All are on the Needs a human sheet. Reasons:" % (n(summ["rows_with_a_flag"]), n(summ["rows"]), pct(summ["rows_with_a_flag"], summ["rows"]), n(summ["lines_not_read"]))]
    L += reasons(codes)
    if summ.get("default_currency"):
        L.append("- Where a list did not state its currency, %s was used on your instruction; those rows are marked CURRENCY_ASSUMED." % summ["default_currency"])
    L += ["Nothing marked for a person was guessed: the cell is blank and the reason is listed.", ""]
    L += ten_rows("the table", "The columns file and line say where each row came from in the original lists.",
                  "Find the line in the original file and compare sku, description, unit and price.")
    L += ["", "FILE CHECK", "The spreadsheet file was tested against the file format rules by script: %s." % checked]
    return "\n".join(L) + "\n"


def merge_report(crm_name, list_name, summ, conflicts, possible, checked):
    byf = {}
    for c in conflicts:
        byf[c[1]] = byf.get(c[1], 0) + 1
    L = ["MERGE REPORT: two exports of the same people", "",
         "Files received: %s (%s rows) and %s (%s rows)." % (crm_name, n(summ["crm_rows"]), list_name, n(summ["list_rows"])), "",
         "WHAT WAS CHANGED",
         "- One table of %s people. %s people were found in both files and joined; %s are only in the first file and %s only in the second." % (n(summ["people_out"]), n(summ["joined"]), n(summ["crm_only"]), n(summ["list_only"])),
         "- A person is joined only when a strong identifier agrees (the same email, or the same phone and surname, or the same name and company) and the names fit. Each joined row says which rule joined it.",
         "- Where the two files hold different values, the first file's value is kept and the other file's value sits beside it (email_other, phone_other).",
         "- Marketing consent is never guessed. If either file says no, unsubscribed or opted out, the merged answer is No: %s people are No and %s are Unknown." % (n(summ["consent_no"]), n(summ["consent_unknown"])), "",
         "WHAT NEEDS A PERSON",
         "- %s disagreements between the two files are on the Conflicts sheet. By kind:" % n(summ["conflicts"])]
    L += ["  %s: %s" % (n(v), k) for k, v in sorted(byf.items(), key=lambda kv: (-kv[1], kv[0]))] or ["  (none)"]
    L += ["- %s pairs look possible but were not joined and are on the Possible matches sheet; both rows are kept." % n(summ["possible_matches"]),
          "- %s of %s people carry a review note." % (n(summ["rows_for_review"]), n(summ["people_out"])), ""]
    L += ten_rows("the merged file", "The columns crm_id and list_row give the row of each person in the two original files.",
                  "For a joined person, read the match_rule column and the matching lines of the Conflicts sheet.")
    L += ["", "FILE CHECK", "The spreadsheet file was tested against the file format rules by script: %s." % checked]
    return "\n".join(L) + "\n"
