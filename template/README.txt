GRADUATE APPLICATION AND PROFESSOR TRACKER
README - Automation and Setup

This package contains three files:
  1. Daneshvar.xlsx  - the workbook itself
  2. Daneshvar.gs                 - optional Google Apps Script automation
  3. README_Daneshvar.txt               - this file

The workbook is fully usable on its own. The script is optional and only
adds convenience functions on top of Google Sheets after upload.


1. UPLOADING THE XLSX TO GOOGLE SHEETS
----------------------------------------
  1. Go to Google Drive.
  2. Click New > File upload, and choose Daneshvar.xlsx.
  3. Once uploaded, double-click the file. Google Drive opens it with
     Google Sheets automatically.
  4. Optional but recommended: click File > Save as Google Sheets so you
     get a native Sheets copy (this keeps formulas, dropdowns, and
     conditional formatting; charts are rebuilt automatically by Sheets).
  5. Check the Dashboard and the two tracker sheets to confirm the sample
     rows, dropdowns, and charts all appear as expected.


2. ADDING THE APPS SCRIPT
----------------------------------------
  1. Open the workbook in Google Sheets.
  2. Go to Extensions > Apps Script.
  3. Delete any placeholder code in the editor (e.g. an empty myFunction).
  4. Paste the entire contents of Daneshvar.gs into the editor.
  5. Click the Save icon (or Ctrl+S / Cmd+S).
  6. Reload the spreadsheet tab in your browser. A new menu called
     "Daneshvar" will appear next to Help in the menu bar.
  7. The first time you run any function from that menu, Google will ask
     you to authorize the script. This is normal for any script you add
     yourself; review the permissions before accepting.


3. WHICH FUNCTIONS ARE SAFE TO RUN IMMEDIATELY
----------------------------------------
These do not require any external API key and do not send anything to
anyone:

  - updateDashboard()          Forces the Dashboard to recalculate.
  - checkReminders()           Shows a popup list of due/overdue reminders.
  - findDuplicates()           Cross-checks Professor Name + University
                                across both sheets and reports matches.
  - normalizeProfessorUrls()   Trims whitespace and adds https:// to any
                                URL columns missing it.
  - updateTimestamps()         Fills Record Created (once) and Last Updated
                                (every run) for any row with a professor
                                name entered.
  - findGoogleScholarProfile() Returns a ready-to-use Google Scholar search
                                link for a name/university you pass in; it
                                does not scrape Google Scholar itself.
  - refreshAllData()           Runs the safe functions above in sequence.

These are all reachable from the "Daneshvar" menu, except
findGoogleScholarProfile, which is meant to be called with a name and
university from your own script or the Apps Script console.


4. WHICH FUNCTIONS REQUIRE AN EXTERNAL API (NOT ENABLED BY DEFAULT)
----------------------------------------
  - updateScholarMetrics()
      As shipped, this function only updates the "Last Citation Check"
      date; it does not fetch citation counts from anywhere, because
      Google Scholar has no official public API and unofficial scraping
      is against its terms of service and breaks without warning.
      If your institution has access to a licensed citation data
      provider (for example Semantic Scholar's public API, Crossref, or
      a paid Scopus/Web of Science feed), open the function in the
      script editor and replace the TODO block with a real
      UrlFetchApp.fetch() call to that provider's endpoint.

  - fetchProfessorProfile(url) / parseProfessorProfile(html) /
    extractProfessorPapers(html) / extractResearchAreas(html)
      These are a modular starting point for pulling publicly available
      information from a university page you already have the URL for.
      fetchProfessorProfile() will retrieve the raw page if it is public
      and returns HTTP 200; the parse/extract functions are placeholders
      because every university's HTML structure is different. Extend
      them with rules for the specific pages you plan to use, and keep
      the built-in request delay so you do not overload a university's
      server.
      These functions will never attempt to bypass a CAPTCHA, login
      wall, robots.txt restriction, or rate limit. If a page blocks
      automated access, treat that as a signal to enter the information
      manually instead.


5. HOW TO CONFIGURE AN API KEY (IF YOU ADD ONE)
----------------------------------------
  1. Open the Apps Script editor.
  2. Find the CONFIG object near the top of Daneshvar.gs.
  3. Set EXTERNAL_API_KEY to your key.
  4. Reference CONFIG.EXTERNAL_API_KEY inside the function you are
     extending (for example inside updateScholarMetrics).
  5. Never share a copy of the script with a real key filled in; remove
     it before sending the file to anyone else or before committing it
     to a shared drive.


6. HOW TO ENABLE OR DISABLE EMAIL AUTOMATION
----------------------------------------
Email automation is OFF by default:

    ENABLE_EMAIL_AUTOMATION: false

With this setting false, generateFollowUpDraft() will not run at all,
and no other function in the script sends or drafts email.

To enable it:
  1. In the CONFIG object, change the value to true.
  2. Save the script.
  3. Call generateFollowUpDraft(sheetName, row) with the sheet name
     ("Master's" or "Doctorate's") and the row number of the professor
     you want to follow up with.

Even when enabled, this function:
  - Only ever creates a Gmail DRAFT (GmailApp.createDraft). It never
    calls GmailApp.sendEmail, so nothing leaves your account without
    you personally reviewing and sending the draft.
  - Refuses to run for a row with no email address on file rather than
    guessing or inventing one.
  - Updates Follow-up Count and Last Follow-up Date on the row so your
    tracker stays in sync with what you actually sent.


7. HOW TO ADD NEW PROFESSORS
----------------------------------------
  1. Open the Master's or Doctorate's sheet, whichever fits.
  2. Find the last row that already has data in it.
  3. Select the full row of automated/computed formula cells on that
     last row (the columns under the "Automated / Computed" band, plus
     Duplicate Check and Internal Record ID under "Management").
  4. Drag the fill handle down by as many rows as you want to add. This
     copies the formulas only; it does not copy the sample data.
  5. Fill in the manual fields (Country, University, Professor Name,
     research and communication details, etc.) for each new row.
  6. Delete or overwrite the two sample rows near the top once you no
     longer need them for reference; they are shaded and labeled
     "SAMPLE DATA" in the Notes column so they are easy to find.


8. HOW TO REFRESH METRICS
----------------------------------------
  - The Dashboard already recalculates automatically as you edit data;
    there is nothing to click for normal use.
  - If you paste in a large batch of rows at once and want an immediate
    refresh, run Daneshvar > Refresh dashboard from the menu,
    or run refreshAllData() to also normalize URLs, check reminders,
    and look for duplicates in the same pass.
  - If you extend the pre-built formula rows (see section 7), the
    Dashboard's COUNTIFS ranges already cover the full pre-built range,
    so no separate change is needed there. If you add rows beyond the
    original pre-built range, widen the ranges the Dashboard formulas
    point to for those columns.


9. KNOWN LIMITATIONS
----------------------------------------
  - Google Scholar has no supported public API. Any citation, h-index,
    or i10-index figures in this workbook must come from a source you
    trust: manual lookup, a licensed provider, or a script you write
    and maintain yourself. The workbook is designed to store and score
    those numbers, not to guarantee their retrieval.
  - University faculty and lab pages differ enormously in structure.
    A single generic scraper cannot reliably extract names, emails, or
    papers across institutions; expect to write or adapt small
    extraction rules per university if you use the enrichment
    functions.
  - Automated web access can be blocked, rate-limited, or restructured
    by any site at any time. Treat scraping-based functions as a
    convenience that may need occasional maintenance, not as a
    guaranteed data source.
  - The workbook ships with 300 pre-built formula rows per tracker
    sheet so it opens quickly and calculates fast. This comfortably
    covers normal use; if you plan to track thousands of professors,
    extend the formulas as described in section 7 before you need the
    extra rows, rather than after.
  - Data validation (dropdowns) and conditional formatting were built
    to survive upload to Google Sheets, but very old spreadsheet
    software or unusual import settings can occasionally drop or alter
    them. If a dropdown or highlight rule looks missing after upload,
    reselect the affected range and reapply it from Sheets' own
    Data validation / Format > Conditional formatting menus.
