# Sheet schema

The bot expects the **Daneshvar workbook** (`template/Daneshvar.xlsx`) saved as a native Google Sheet.

## Layout

- Tabs named exactly `Master's` and `Doctorate's` (either or both)
- Row 1: category bands. Row 2: column headers. Data from row 3
- One professor per row. A row counts as a professor when **Professor Name** is not empty

The bot finds the header row by looking for `Professor Name` in the first six rows. Columns are found
by **header name**, so you can reorder them and add your own.

## Required columns

`University`, `Professor Name`, `Professor Email`, `Professor Selected`, `Selection Priority`,
`Contacted`, `Contact Date`, `Response Received`, `Response Date`, `Response Status`,
`Reminder Needed`, `Reminder Date`, `Follow-up Count`, `Last Follow-up Date`, `Application Status`,
`Application Deadline`, `Application Submitted`, `Submission Date`, `Notes`, `Last Updated`.

`/connect` checks these and names any that are missing.

## Optional columns the bot uses when present

Country, Faculty, Department, Degree, Engineering Field, Professor Title, Professor Profile URL,
Research Area, Research Keywords, Most Relevant Paper, Google Scholar URL, Contact Method,
Interview, Interview Date, Offer / Result, Source, Record Created, Funding Available and Fully Funded
(Doctorate's), and the computed Overall Score, Rank and Priority (Auto).

## Columns the bot writes

Only input cells: the ones above plus the fields filled by `/add`. It **never writes** the
computed columns (Days Until Deadline, Deadline Status, Reminder Status (Auto), Contact Age,
Follow-up Age, Academic Impact Score, Communication Status Score, Funding Potential Score,
Overall Score, Rank, Priority (Auto), Duplicate Check, Internal Record ID).

## Formats

- Dates are written as `yyyy-mm-dd`. The reader also understands `yyyy/mm/dd`, `dd.mm.yyyy`,
  `dd/mm/yyyy`. Keep date columns in one format.
- Yes/No fields use the dropdown values from the template.
- Text starting with `=`, `+`, `-` or `@` is stored as text, so nothing typed in Telegram can become
  a formula.

## Row limit and adding rows

The template has 300 pre-built formula rows per tab. `/add` fills the first row where both
Professor Name and University are empty. When none are left the bot says so.

To add rows: right click the last row number, **Insert 1 row above** (so formula ranges that end
at the last row grow with it), copy the formulas down from the row above, then repeat as needed.

## Moved rows

Buttons carry a short fingerprint of the professor (name and university). If you sort the sheet
while an old message is open, the bot detects the mismatch and asks you to open the professor again
instead of editing the wrong row.

## Keeping the template and the bot in sync

`tests/test_schema.py` checks that every column the bot references exists in
`template/Daneshvar.xlsx`. If you rename a column, update `bot/schema.py` and the template together.
