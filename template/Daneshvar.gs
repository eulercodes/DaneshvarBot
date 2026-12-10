/**
 * Daneshvar.gs
 *
 * Optional automation for the Daneshvar: Graduate Application and Professor Tracker.
 * Paste this file into: Google Sheets -> Extensions -> Apps Script
 *
 * Nothing in this script sends email, makes external network calls, or
 * modifies your data unless you explicitly run a function. Read the
 * README_Automation.txt file before enabling anything.
 */

// ============================================================
// CONFIGURATION
// Edit these values directly. Nothing else in the file needs
// to change for normal use.
// ============================================================

var CONFIG = {
  MASTERS_SHEET: "Master's",
  DOCTORATE_SHEET: "Doctorate's",
  DASHBOARD_SHEET: "Dashboard",
  HEADER_ROW: 2,
  FIRST_DATA_ROW: 3,

  // Email automation is OFF by default. Do not flip this to true unless
  // you understand it will send real email from your Google account.
  ENABLE_EMAIL_AUTOMATION: false,

  // Optional external API key(s), only needed if you wire up a real
  // citation or search API inside the functions marked below.
  // Never commit real keys to a shared or public copy of this script.
  EXTERNAL_API_KEY: ""
};

// ============================================================
// MENU
// ============================================================

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu("Daneshvar")
    .addItem("Refresh dashboard", "updateDashboard")
    .addItem("Check reminders", "checkReminders")
    .addItem("Find duplicate professors", "findDuplicates")
    .addItem("Normalize professor URLs", "normalizeProfessorUrls")
    .addItem("Update timestamps for edited rows", "updateTimestamps")
    .addItem("Refresh all data", "refreshAllData")
    .addToUi();
}

// ============================================================
// 1. updateDashboard()
// The Dashboard sheet already uses live formulas (COUNTIFS/COUNTIF),
// so it recalculates automatically as data changes. This function
// simply forces a recalculation, useful after a bulk paste.
// ============================================================

function updateDashboard() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  SpreadsheetApp.flush();
  var dash = ss.getSheetByName(CONFIG.DASHBOARD_SHEET);
  if (!dash) {
    Logger.log("Dashboard sheet not found.");
    return;
  }
  Logger.log("Dashboard formulas recalculated.");
}

// ============================================================
// 2. findGoogleScholarProfile(professorName, university)
// SAFE STUB: Google Scholar does not offer a stable, public,
// terms-of-service-compliant scraping API. This function does not
// scrape Google Scholar. Instead it returns a ready-to-use search
// URL so the user can find and paste the correct profile link
// themselves into the "Google Scholar URL" column.
//
// If your institution has access to a licensed citation API
// (for example Semantic Scholar's public API, or a paid provider),
// replace the body of this function with a real call, using
// CONFIG.EXTERNAL_API_KEY for authentication.
// ============================================================

function findGoogleScholarProfile(professorName, university) {
  var query = encodeURIComponent(professorName + " " + (university || ""));
  var searchUrl = "https://scholar.google.com/scholar?q=" + query;
  return {
    method: "manual_search_link",
    suggestedUrl: searchUrl,
    note: "Open this link, confirm the correct profile, then paste its URL " +
          "into the Google Scholar URL column yourself."
  };
}

// ============================================================
// 3. updateScholarMetrics()
// SAFE STUB: does not scrape any website. It only recalculates the
// derived Academic Impact Score already present in the workbook,
// which is driven by the h-index value you enter manually or via
// a licensed API you wire up here.
//
// To integrate a real citation API:
//   1. Get an API key from the provider.
//   2. Store it in CONFIG.EXTERNAL_API_KEY.
//   3. Replace the TODO block below with a UrlFetchApp.fetch() call
//      to that provider, respecting its own rate limits and terms.
// ============================================================

function updateScholarMetrics() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  [CONFIG.MASTERS_SHEET, CONFIG.DOCTORATE_SHEET].forEach(function (sheetName) {
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) return;
    var headers = getHeaderMap(sheet);
    if (!headers["Google Scholar URL"]) return;

    var lastRow = sheet.getLastRow();
    for (var r = CONFIG.FIRST_DATA_ROW; r <= lastRow; r++) {
      var scholarUrl = sheet.getRange(r, headers["Google Scholar URL"]).getValue();
      if (!scholarUrl) continue;

      // TODO: replace with a real API call if you have access to one.
      // Example (pseudocode, disabled by default):
      // var response = UrlFetchApp.fetch(apiEndpoint + "?key=" + CONFIG.EXTERNAL_API_KEY);
      // var data = JSON.parse(response.getContentText());
      // sheet.getRange(r, headers["Citation Count"]).setValue(data.citationCount);

      var checkCol = headers["Last Citation Check"];
      if (checkCol) {
        sheet.getRange(r, checkCol).setValue(new Date());
      }
    }
  });
  Logger.log("updateScholarMetrics finished. No external network calls were made " +
             "(no API is configured). Only the Last Citation Check timestamp was touched.");
}

// ============================================================
// 4. checkReminders()
// Builds a list of professors whose reminder is due or overdue,
// based on the existing "Reminder Status (Auto)" column, and shows
// it in a dialog. Does not send anything anywhere.
// ============================================================

function checkReminders() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var due = [];

  [CONFIG.MASTERS_SHEET, CONFIG.DOCTORATE_SHEET].forEach(function (sheetName) {
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) return;
    var headers = getHeaderMap(sheet);
    var nameCol = headers["Professor Name"];
    var statusCol = headers["Reminder Status (Auto)"];
    var univCol = headers["University"];
    if (!nameCol || !statusCol) return;

    var lastRow = sheet.getLastRow();
    for (var r = CONFIG.FIRST_DATA_ROW; r <= lastRow; r++) {
      var status = sheet.getRange(r, statusCol).getValue();
      if (status === "Due" || status === "Overdue") {
        due.push(sheetName + " row " + r + ": " +
          sheet.getRange(r, nameCol).getValue() + " (" +
          sheet.getRange(r, univCol).getValue() + ") - " + status);
      }
    }
  });

  var message = due.length ? due.join("\n") : "No reminders are due right now.";
  SpreadsheetApp.getUi().alert("Reminders (" + due.length + ")", message,
    SpreadsheetApp.getUi().ButtonSet.OK);
  return due;
}

// ============================================================
// 5. findDuplicates()
// Cross-checks Professor Name + University across both sheets and
// flags matches. This is in addition to the in-sheet Duplicate Check
// formula, which only checks within a single sheet.
// ============================================================

function findDuplicates() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var seen = {};
  var duplicates = [];

  [CONFIG.MASTERS_SHEET, CONFIG.DOCTORATE_SHEET].forEach(function (sheetName) {
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) return;
    var headers = getHeaderMap(sheet);
    var nameCol = headers["Professor Name"];
    var univCol = headers["University"];
    if (!nameCol || !univCol) return;

    var lastRow = sheet.getLastRow();
    for (var r = CONFIG.FIRST_DATA_ROW; r <= lastRow; r++) {
      var name = normalizeText(sheet.getRange(r, nameCol).getValue());
      var univ = normalizeText(sheet.getRange(r, univCol).getValue());
      if (!name || !univ) continue;
      var key = name + "|" + univ;
      if (seen[key]) {
        duplicates.push(seen[key] + "  <->  " + sheetName + " row " + r);
      } else {
        seen[key] = sheetName + " row " + r;
      }
    }
  });

  var message = duplicates.length ? duplicates.join("\n") : "No duplicates found.";
  SpreadsheetApp.getUi().alert("Duplicate professors (" + duplicates.length + ")", message,
    SpreadsheetApp.getUi().ButtonSet.OK);
  return duplicates;
}

// ============================================================
// 6. normalizeProfessorUrls()
// Trims whitespace and adds a missing https:// scheme to URL columns
// so links behave consistently. Does not follow or validate the links.
// ============================================================

function normalizeProfessorUrls() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var urlColumns = ["Professor Profile URL", "University URL", "Lab URL",
                     "Paper URLs", "Google Scholar URL"];

  [CONFIG.MASTERS_SHEET, CONFIG.DOCTORATE_SHEET].forEach(function (sheetName) {
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) return;
    var headers = getHeaderMap(sheet);
    var lastRow = sheet.getLastRow();

    urlColumns.forEach(function (colName) {
      var col = headers[colName];
      if (!col) return;
      for (var r = CONFIG.FIRST_DATA_ROW; r <= lastRow; r++) {
        var cell = sheet.getRange(r, col);
        var value = String(cell.getValue() || "").trim();
        if (!value) continue;
        if (!/^https?:\/\//i.test(value)) {
          value = "https://" + value;
        }
        cell.setValue(value);
      }
    });
  });
  Logger.log("normalizeProfessorUrls finished.");
}

// ============================================================
// 7. updateTimestamps()
// Sets "Last Updated" to today for any row that has a Professor Name
// but no Record Created date yet, and stamps Record Created once.
// Run this manually after entering new rows; it is not installed as
// an automatic onEdit trigger so that bulk imports are not slowed down.
// ============================================================

function updateTimestamps() {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var today = new Date();

  [CONFIG.MASTERS_SHEET, CONFIG.DOCTORATE_SHEET].forEach(function (sheetName) {
    var sheet = ss.getSheetByName(sheetName);
    if (!sheet) return;
    var headers = getHeaderMap(sheet);
    var nameCol = headers["Professor Name"];
    var createdCol = headers["Record Created"];
    var updatedCol = headers["Last Updated"];
    if (!nameCol) return;

    var lastRow = sheet.getLastRow();
    for (var r = CONFIG.FIRST_DATA_ROW; r <= lastRow; r++) {
      var name = sheet.getRange(r, nameCol).getValue();
      if (!name) continue;
      if (createdCol && !sheet.getRange(r, createdCol).getValue()) {
        sheet.getRange(r, createdCol).setValue(today);
      }
      if (updatedCol) {
        sheet.getRange(r, updatedCol).setValue(today);
      }
    }
  });
  Logger.log("updateTimestamps finished.");
}

// ============================================================
// 8. refreshAllData()
// Convenience wrapper that runs the safe maintenance functions in
// a sensible order. Does not send email and does not scrape any
// external site, regardless of ENABLE_EMAIL_AUTOMATION.
// ============================================================

function refreshAllData() {
  normalizeProfessorUrls();
  updateScholarMetrics();
  updateTimestamps();
  updateDashboard();
  checkReminders();
  findDuplicates();
  Logger.log("refreshAllData finished.");
}

// ============================================================
// OPTIONAL: follow-up email draft generator
// Only ever called manually, and only ever creates a Gmail DRAFT.
// It will refuse to run unless ENABLE_EMAIL_AUTOMATION is true, and
// even then it never calls GmailApp.sendEmail - only createDraft.
// It never invents a professor's email address; if the row has no
// email on file, it skips that row.
// ============================================================

function generateFollowUpDraft(sheetName, row) {
  if (!CONFIG.ENABLE_EMAIL_AUTOMATION) {
    Logger.log("Email automation is disabled. Set CONFIG.ENABLE_EMAIL_AUTOMATION " +
               "to true to use this function.");
    return null;
  }

  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sheet = ss.getSheetByName(sheetName);
  if (!sheet) return null;
  var headers = getHeaderMap(sheet);

  var email = sheet.getRange(row, headers["Professor Email"]).getValue();
  var name = sheet.getRange(row, headers["Professor Name"]).getValue();
  if (!email) {
    Logger.log("No email on file for row " + row + "; skipping.");
    return null;
  }

  var subject = "Following up - graduate application inquiry";
  var body = "Dear " + name + ",\n\n" +
    "I wanted to follow up on my previous message regarding graduate study " +
    "opportunities in your research group. I remain very interested and " +
    "would welcome any update when you have a moment.\n\n" +
    "Thank you for your time.\n\nBest regards,";

  var draft = GmailApp.createDraft(email, subject, body);

  var followupCountCol = headers["Follow-up Count"];
  var lastFollowupCol = headers["Last Follow-up Date"];
  if (followupCountCol) {
    var current = sheet.getRange(row, followupCountCol).getValue() || 0;
    sheet.getRange(row, followupCountCol).setValue(current + 1);
  }
  if (lastFollowupCol) {
    sheet.getRange(row, lastFollowupCol).setValue(new Date());
  }

  Logger.log("Draft created for " + name + " (" + email + "). Nothing was sent.");
  return draft.getId();
}

// ============================================================
// PUBLIC WEB DATA ENRICHMENT (modular, optional, manual)
// These functions never bypass CAPTCHAs, logins, robots rules, or
// rate limits. fetchProfessorProfile only fetches a page the user
// supplies; it does not crawl a site or guess URLs.
// ============================================================

function fetchProfessorProfile(url) {
  if (!url) return null;
  try {
    // A conservative delay avoids hammering university servers when
    // this is called in a loop from a sheet menu.
    Utilities.sleep(500);
    var response = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
    if (response.getResponseCode() !== 200) {
      Logger.log("Could not fetch " + url + " (HTTP " + response.getResponseCode() + ")");
      return null;
    }
    return response.getContentText();
  } catch (e) {
    Logger.log("fetchProfessorProfile error for " + url + ": " + e);
    return null;
  }
}

function parseProfessorProfile(html) {
  // University pages vary too much for one generic parser to be
  // reliable. This placeholder returns the raw HTML length only, as
  // a smoke test that the page was retrieved; extend with rules
  // specific to the universities you actually target.
  if (!html) return null;
  return { htmlLength: html.length };
}

function extractProfessorPapers(html) {
  if (!html) return [];
  // Placeholder: real extraction should target the specific markup
  // of each faculty page template rather than guessing generically.
  return [];
}

function extractResearchAreas(html) {
  if (!html) return [];
  return [];
}

// ============================================================
// HELPERS
// ============================================================

function getHeaderMap(sheet) {
  var lastCol = sheet.getLastColumn();
  var headerRow = sheet.getRange(CONFIG.HEADER_ROW, 1, 1, lastCol).getValues()[0];
  var map = {};
  for (var i = 0; i < headerRow.length; i++) {
    if (headerRow[i]) map[headerRow[i]] = i + 1;
  }
  return map;
}

function normalizeText(value) {
  return String(value || "").trim().toLowerCase().replace(/\s+/g, " ");
}
