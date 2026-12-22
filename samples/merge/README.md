# Sample 4: two exports of the same people that disagree

Self-set sample, not done for any client. Every person and company is invented and every address ends in example.com, example.org or example.net. crm.csv is a customer-system export of 2,000 rows and list.csv a mailing-list export of 2,000 rows. 1,400 people are in both, with the kinds of disagreement that happen in practice (a different address, a typo, a different phone, a shortened first name, a different consent answer), and look-alike decoys (namesakes, colleagues with one surname, shared mailboxes). The right answer is known (answer_key/).

## Folder
- result/: merged.csv, merged.xlsx (sheets Merged, Conflicts, Possible matches), conflicts.csv, possible_matches.csv, run_summary.json, REPORT.txt.
- answer_key/: who is who, the planted disagreements. score.json: the measured figures.

## Measured (a second pair of files, made after the rules were frozen, scored once)
| measure | result |
|---|---|
| people in both files / joined correctly | 1,400 / 1,398 |
| joins of two different people | 0 |
| planted disagreements / listed on the Conflicts sheet | 409 / 409 (0 listed that were not planted) |
| people who must be marketing No / wrongly Yes or Unknown | 646 / 0 |
| pairs not joined and listed as possible matches | 46 |
| people in the result / carrying a review note | 2,602 / 460 |
Rules: a person is joined only when a strong identifier agrees (the same email; the same phone and surname; the same name and company; an email one typo apart with the same name; the same name and the same company email domain) and the names fit. If a row could join more than one row, nothing is joined. Where the files differ, the first file's value is kept and the other beside it. If either file says no, unsubscribed or opted out, consent is No.
The two files were made and matched by the same person, so this shows the method on unseen draws, not on faults nobody has thought of.

## How to check ten rows yourself
1. Open result/merged.csv and pick ten rows.
2. crm_id and list_row give the rows in crm.csv and list.csv. Compare the names, emails and phones.
3. Read match_rule, and any lines for that person_no on the Conflicts sheet.
4. Compare with answer_key/.
