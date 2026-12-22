# Two finished samples of small data jobs

Based in Australia. I do small fixed-price data jobs: turning messy public or supplied material into a clean table, and cleaning and de-duplicating contact lists. This page shows two finished samples with their accuracy measured on material the rules had not been tuned on, and how to check them yourself. Both are self-set samples. Neither was done for a client, and no client is named or implied.

## What is here
| folder | what it is |
|---|---|
| samples/hiring/ | A public hiring thread of 318 posts turned into a 207-row table. The real table is not published because it holds real people's posts. This folder has the method, the column list, the measured error figures and ten rows made from invented posts. |
| samples/contacts/ | A made-up contact file of 1,497 rows (mixed dates, phone formats of three countries, misplaced values, repeated people), the cleaned result, the change log of every merge, and the list of rows left for a person to decide. Every person and company is invented. |
| code/ | The cleaner for the contact sample, the generator that made the messy file and its answer key, the scoring script, and 44 tests. |

## Measured figures
### Sample 1, hiring thread (real posts, table not published)
20 rows drawn at random from the finished 207-row table and compared field by field with the original posts (180 checks): 2 wrong (1.1%), or 9 wrong (5.0%) if every borderline call is counted wrong. Rows with a wrong field: 2 of 20 (7 of 20 on the strict count). The draw was made after the rules were frozen. Earlier draws, taken before fixes, gave 3.9% and 2.8%. Twenty rows is a small check; 1.1% is roughly 0.3% to 4%. Details, the method and a ten-row example you can check are in samples/hiring/README.md.

### Sample 2, contact clean-up (invented file, answer key published)
The rules were written on one invented file, then frozen. One rule was changed after an earlier unseen file showed a mistake (near-identical first names with the same phone number are never merged unless the email also matches). A third file, made from a new random seed after that change, was cleaned and scored once, and nothing was changed afterwards.

| measure | result |
|---|---|
| source rows / true contacts / output rows | 1,497 / 1,210 / 1,225 |
| repeated pairs found and merged | 296 of 315 (94.0%) |
| repeated pairs not merged | 19: 14 are on the list for a person, 5 were missed with no flag |
| output rows that join two different people | 0 (80 look-alike pairs were planted: siblings, namesakes, a shared mailbox, near-identical first names) |
| fields right / blank / wrong | 11,889 (97.1%) / 349 (2.8%) / 12 (0.10%) of 12,250 |
| wrong fields in a row with no review flag | 0 (all 12 sit in rows marked for review) |
| output rows with no wrong field | 1,214 of 1,225 (99.1%) |
| rows listed for a person to decide | 166 of 1,225 (13.6%) |

The blank fields are cells that were empty in every source row of that contact. The 12 wrong fields are 7 first names (a letter pair swapped in one copy) and 5 email addresses (a copy with a changed address), each where two copies of one contact disagreed and the disagreement was flagged.
For comparison, the cleaner before the one rule change, run on this same file afterwards, merged one pair of different people and found 301 of 315 repeated pairs. The rule trades 5 fewer merges for no wrong merge on this file. It is one file, so read it as a direction, not a guarantee.

## How to check ten rows yourself
Contacts:
1. Open samples/contacts/contacts_clean.csv and pick any ten rows.
2. The column source_rows gives the row numbers in samples/contacts/messy_input.csv, counting the first row under the header as 1.
3. Compare each field with the original. Names are split into first and last, dates are YYYY-MM-DD, phones are in +country form, amounts are a number and a currency code.
4. For a row with two or more numbers in source_rows, read the matching line of change_log.csv. It says why they were joined. Check that they are one person.
5. Check the answer for yourself: samples/contacts/answer_key/ holds the true contact behind every source row, and code/score.py counts the result against it.

Hiring: follow samples/hiring/README.md, which sets ten invented posts next to the ten rows made from them.

## Rules that decide a merge
Two rows are merged only when a strong identifier agrees and nothing disagrees: the same email and a compatible name; or the same phone, the same surname and a compatible first name; or the same first name, surname and company. Two different valid emails, a shared mailbox (an accounts or info address used by several people), different countries, or two first names one letter apart with no matching email stop a merge, and the pair goes on the list for a person instead.

## What is not promised
- These figures describe these two samples. They are not a promise about your file or your pages. A real file has faults an invented one does not. The contact figures also flatter the cleaner, because the test files and their faults were made by the same hand that wrote the rules.
- Nothing here sets a price, a delivery date or a result. Nothing is agreed until both sides have confirmed it in writing.
- No turnaround is stated here. The scope, the number of rows and columns, and the source decide it, and I would say so after seeing a sample of your material.
- Dates written as numbers (03/04/2022) are read day-first for Australian and UK rows and month-first for US rows. A row with no country and an unclear date is left blank and listed.
- Names are read as first name plus one surname. Two-word surnames need a rule or a person.
- A value typed wrongly in a way that still looks valid cannot be known to be wrong when only one row exists for that person.
- Some material cannot be used: pages whose terms bar automated reading, and anything that needs a login I have not been given. The source terms are read before anything is collected.
- Personal data: I handle supplied files only for the job and do not publish them.

## Contact
Write to clearcutpodhq@gmail.com. Say what the material is, roughly how many rows or pages, and which columns you want. I will answer with whether the job fits and what a fixed price would be.
