# The Daneshvar workbook

`template/Daneshvar.xlsx` is the spreadsheet the bot works with. Upload it to Google Drive and save
it as a native Google Sheet (see [GOOGLE_SHEETS_SETUP.md](GOOGLE_SHEETS_SETUP.md)).

It contains four tabs: **Read Me** (workflow, rules and a Scoring Configuration box), **Dashboard**
(live counts, action list and charts), **Master's** and **Doctorate's** (the trackers). Scores are
computed from research fit, paper relevance, citations (h-index), funding and communication status,
with weights you can edit on the Read Me tab.

`template/Daneshvar.gs` is an optional Google Apps Script (menu: Extensions > Apps Script). Its
instructions are in `template/README.txt`. Sample rows in the template are labelled as sample data;
delete them before real use.
