# Sample 1: a public hiring thread turned into a table

This is a self-set sample. It was not done for any client and no client is named or implied.

## Why the real table is not published here
The table was made from a real public thread of job posts written by real people. Publishing it again would republish their words, company names and contact details. So this folder holds only the method, the column list, the measured error figures, and ten rows made from invented posts that have the same shapes as real ones.

## What the work was (written as a client brief)
"I have a public page with several hundred free-text job posts. Collect every post into a spreadsheet: company, job titles, location, remote or on-site, pay if stated as numbers with a currency, the technologies mentioned, how to apply (not the address), when it was posted, and a link back to the post. Remove repeats and junk. Tell me how accurate it is."

## Method
1. Collect every top-level post from the page through its official public data feed, slowly, with its robots rules respected.
2. Read each post with fixed written rules. The header line is read first, then the opening of the body. A value is left empty when the post does not say. Nothing is guessed.
3. Drop deleted posts, dead posts, and replies that are not job posts (people seeking work, closed-position notices, chat). Remove exact repeats.
4. Standardise: cities and countries to one spelling, pay to a yearly number with a currency code (hourly times 2,080, monthly times 12), technologies to one spelling.
5. Email addresses are never stored; the contact column says only what kind of contact it is.
6. The same input always gives the same file.

Size of the real run: 318 posts listed, 318 collected, 52 deleted, 39 dead, 20 not job posts, 207 rows of 21 columns. Columns are listed in COLUMNS.md.

## Measured accuracy of the real table
Method: 20 rows drawn at random from the finished table, each compared with the post's own text on nine fields (company, role titles, location, remote, employment type, pay, technologies, contact type, posted time), which is 180 checks. A field counts as wrong if the value is false, or if the header line states it and the table leaves it blank.

| draw | rules at the time | rows with a wrong field | fields wrong (main) | fields wrong (strict, every borderline call counted wrong) |
|---|---|---|---|---|
| 1 | before five fixes | 5 of 20 | 7 of 180 (3.9%) | not recorded |
| 2 | after those fixes | 5 of 20 | 5 of 180 (2.8%) | 9 of 180 (5.0%) |
| 3 | after six more fixes, rules frozen, new random draw | 2 of 20 | 2 of 180 (1.1%) | 9 of 180 (5.0%), 7 rows of 20 |

Draw 3 is the figure for the final table. Twenty rows read by one person is a small check: 2 wrong in 180 is roughly 0.3% to 4%. The strict figure did not move between draws 2 and 3, and each draw found new causes, so a tail of uncommon cases remains. Expect about 1 to 3 fields in 100 wrong, up to about 5 in 100 on the strict count, with blanks where a post says nothing.

Fill rates in the real table: company 97%, role titles 82%, cities 52%, countries 81%, pay stated 31%, technologies 62%, contact type 100%.

## How to check ten rows yourself
1. Open invented_posts.md and example_rows.csv side by side. Post N is row N.
2. For each row, read the post and decide, field by field, whether the row is right. The rules are in COLUMNS.md.
3. Compare your count with the one below.

My own check of these ten rows, made after the rules were finished (90 checks): 3 wrong fields.
- Row 2, company: reads "Quindal Freight (W22)". The accelerator tag stayed in the name because it was written without the letters "YC", and the batch column is empty.
- Row 2, contact type: "none". The post says to send a portfolio to an address written with the word "at" instead of the symbol. That form is not recognised. The forms "[at]" and "(at)" are.
- Row 8, technologies: "Go" is missing. The name is also an ordinary word, so the rule reads it only when it sits inside a list with a comma or slash after it; here it ends the sentence.
- Post 11 produced no row. Its header is separated by spaced dashes, and the rules do not treat that as a job post. A buyer's pages would be tested for this on a sample before any promise.

These ten rows are a demonstration built after the rules existed. They do not replace the 20-row draw above and are not a measurement of the rules.

## Limits
One source, one month. A post that starts with a sentence rather than a header line yields little. A bare "$" is read as US dollars and marked as assumed. No currency conversion is done. Cities outside a fixed list of about 190 are blank. The technology list has about 60 names. Hourly pay is converted to a yearly figure with a fixed factor of 2,080 per year, which overstates it for part-time work; the period column shows the original unit.
