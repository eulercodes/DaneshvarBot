# Import and export

## Export

`/export` sends an xlsx with a `Master's` and a `Doctorate's` tab, in the same layout as the original
Daneshvar workbook (`template/Daneshvar.xlsx`). `/export csv` sends a single csv with a Track column.
The file contains your private notes. Keep it to yourself.

Cells are stored as text, so a note that starts with `=` cannot run as a formula when you open it.

## Import

1. Send `/import`.
2. Send an `.xlsx` or `.csv` file within the next message (up to 2 MB and 500 rows).

**Format.** A tab named `Master's` or `Doctorate's` (xlsx) with a header row containing at least
`Professor Name` and `University`, on row 1 or 2 (the first six rows are scanned). Other columns are optional and
matched by header name: the private ones (selection, priority, contacted, dates, reminders, application
status, notes, scores) and the public ones (country, department, research area, email, links).
For csv, a `Track` column (Master's / Doctorate) is used if present, otherwise the file name decides:
names containing `phd` or `doctor` import as Doctorate, others as Master's.

From Google Sheets use *File > Download > Microsoft Excel (.xlsx)*.

**What happens to each row.**

| Situation | Result |
| --- | --- |
| The professor already exists in the shared catalog | Linked to you. Your private columns are copied into your own tracker |
| Not in the catalog | A new pending entry is created and queued for review. It is visible only to you until approved. Your private columns are saved |
| You already track them | Your private details are refreshed |
| Missing name or university, or over the pending limit | Skipped, listed in the reply |

Invalid values (a score of 99, a date that is not a date, a status outside the allowed list) are dropped for
that cell only. Formula columns in the file (Overall Score, Rank, Deadline Status, and so on) are ignored,
because the bot recalculates them.

Public details in your file (emails, links) are submitted for review like any new entry. An email without a
source stays visible only to you until a moderator verifies it.

Imports are repeatable: importing the same file twice refreshes rather than duplicates.
