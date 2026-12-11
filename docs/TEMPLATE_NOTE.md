# The workbook template

`template/Daneshvar.xlsx` is the original Daneshvar spreadsheet. The bot no longer reads or writes Google
Sheets, but the workbook is still useful as the **import format** and as a reference for the field
names. Fill it in offline, then `/import` it. See [IMPORT_EXPORT.md](IMPORT_EXPORT.md).

Its dashboard, scores and Apps Script belonged to the spreadsheet workflow. In the bot, `/stats`,
`/top` and `/today` replace the dashboard, and `bot/scoring.py` reproduces the score formula.
