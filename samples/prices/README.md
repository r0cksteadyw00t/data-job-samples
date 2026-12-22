# Sample 3: supplier price lists into one table

Self-set sample, not done for any client. Every supplier, part code and price is invented. 40 price lists were made as plain text in four layouts (fixed columns, separated columns, two lines per item, dotted lines), with page breaks, wrapped descriptions, POA lines, was/now prices and currencies written several ways. A parser reads all four into one table. Because the lists were made first, the right answer for every line is known (answer_key/truth_prices.csv).

## Folder
- input_lists/: the 40 lists as received.
- result/: prices.csv, prices.xlsx (sheets Prices and Needs a human), needs_human.csv, run_summary.json, REPORT.txt (the one-page report a buyer would get).
- answer_key/: the true table. score.json: the measured figures.

## Measured (a second set of lists, made after the rules were frozen, scored once)
| measure | result |
|---|---|
| true item lines / found / invented extra rows | 684 / 684 / 0 |
| description, price and supplier right | 684 of 684 each |
| unit right / left blank | 671 / 13 (POA lines that carry no unit) |
| currency right / left blank | 632 / 52 (lists that never state a currency) |
| wrong values | 0; none without a flag |
| rows carrying a flag | 82 of 684 |
A list that does not say which currency it uses is not guessed: the cell is blank and listed, or you can name the currency and the rows are marked as assumed.
Stress check: text edits the parser was not built for (a currency moved to the foot, a GST suffix, lower-case part codes, a price that says it includes GST, decimal commas) gave 0 wrong values; prices it could not use were left blank and listed (157 of 698 on that run).
The lists and the parser were made by the same person, so this shows the method on unseen draws, not on layouts nobody has thought of. A real supplier file has faults an invented one does not. Scanned images and PDFs are not read: the text must be copied out first.

## How to check ten rows yourself
1. Open result/prices.csv and pick any ten rows.
2. The columns file and line say where the row came from in input_lists/.
3. Find the line and compare part code, description, unit and price.
4. Compare with answer_key/truth_prices.csv (same file name and part code).
