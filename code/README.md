# code

Standard library only. No network. Run from this folder.
- python -m datajob clean FILE.csv --outdir out      contact list: cleaned csv and xlsx, change log, list for a person, REPORT.txt
- python -m datajob prices FOLDER --outdir out       supplier price lists (text) into one table
- python -m datajob merge CRM.csv LIST.csv --outdir out
- python -m datajob xlsxcheck FILE.xlsx              structural check of a spreadsheet file without a spreadsheet program
- python -m unittest discover -s tests -t .          the tests
gen.py and datajob/gen_*.py make the invented files and their answer keys; score_*.py count a result against the key.
