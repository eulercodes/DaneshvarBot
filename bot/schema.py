"""Column names and status vocabularies of the Daneshvar workbook.

The bot talks to the sheet purely by header name, never by column position, so
users can reorder or add columns. Formula columns (scores, ranks, statuses
computed by the sheet) are only ever read, never written.
"""

from __future__ import annotations

MASTERS = "Master's"
DOCTORATE = "Doctorate's"
TRACKS = {"M": MASTERS, "D": DOCTORATE}
TRACK_LABELS = {"M": "Master's", "D": "Doctorate"}
TRACK_BY_TITLE = {v: k for k, v in TRACKS.items()}

# Columns the sheet must contain for the bot to work.
COL_COUNTRY = "Country"
COL_UNIVERSITY = "University"
COL_FACULTY = "Faculty"
COL_DEPARTMENT = "Department"
COL_DEGREE = "Degree"
COL_FIELD = "Engineering Field"
COL_NAME = "Professor Name"
COL_TITLE = "Professor Title"
COL_EMAIL = "Professor Email"
COL_PROFILE_URL = "Professor Profile URL"
COL_AREA = "Research Area"
COL_KEYWORDS = "Research Keywords"
COL_FIT = "Research Fit Score"
COL_BEST_PAPER = "Most Relevant Paper"
COL_SCHOLAR_URL = "Google Scholar URL"
COL_SELECTED = "Professor Selected"
COL_PRIORITY = "Selection Priority"
COL_CONTACTED = "Contacted"
COL_CONTACT_DATE = "Contact Date"
COL_CONTACT_METHOD = "Contact Method"
COL_RESPONSE_RECEIVED = "Response Received"
COL_RESPONSE_DATE = "Response Date"
COL_RESPONSE_STATUS = "Response Status"
COL_REMINDER_NEEDED = "Reminder Needed"
COL_REMINDER_DATE = "Reminder Date"
COL_FOLLOWUP_COUNT = "Follow-up Count"
COL_LAST_FOLLOWUP = "Last Follow-up Date"
COL_NEXT_ACTION = "Next Action"
COL_APP_STATUS = "Application Status"
COL_DEADLINE = "Application Deadline"
COL_SUBMITTED = "Application Submitted"
COL_SUBMISSION_DATE = "Submission Date"
COL_INTERVIEW = "Interview"
COL_INTERVIEW_DATE = "Interview Date"
COL_RESULT = "Offer / Result"
COL_NOTES = "Notes"
COL_SOURCE = "Source"
COL_CREATED = "Record Created"
COL_UPDATED = "Last Updated"

# Computed by the sheet (read only).
COL_OVERALL = "Overall Score"
COL_RANK = "Rank"
COL_AUTO_PRIORITY = "Priority (Auto)"

# Doctorate sheet only.
COL_PROGRAM = "Program / Major"
COL_DEADLINE_SOURCE = "Deadline source"  # read only: 'program' or 'you'
COL_PAPER_SCORE = "Paper Relevance Score"
COL_TOP_PAPER = "Top Paper (catalog)"  # read only: most cited paper from the shared catalog
COL_LAB_URL = "Lab URL"
COL_CITATIONS = "Citation Count"
COL_H_INDEX = "h-index"
COL_I10 = "i10-index"
COL_RA = "RA"
COL_TA = "TA"
COL_FELLOWSHIP = "Fellowship"
COL_POSITION = "Research Position Available"
COL_FUNDING = "Funding Available"
COL_FULLY_FUNDED = "Fully Funded"

# Minimum columns an imported file must have.
REQUIRED_COLUMNS = [COL_NAME, COL_UNIVERSITY]

ENGINEERING_FIELDS = ["CE", "EE", "CE / EE", "Other"]
PRIORITIES = ["High", "Medium", "Low"]
SELECTED_VALUES = ["Yes", "Maybe", "No"]

RESPONSE_OUTCOMES = {
    "pos": "Positive",
    "neu": "Neutral",
    "neg": "Negative",
    "nos": "Not Accepting Students",
    "ref": "Referred Elsewhere",
    "rep": "Replied",
}

APP_STATUSES = [
    "Not Started",
    "Researching",
    "Shortlisted",
    "Contacted",
    "Waiting for Reply",
    "Preparing Application",
    "Submitted",
    "Interview",
    "Accepted",
    "Rejected",
    "Withdrawn",
]

# Statuses at which the bot is allowed to advance the application status
# automatically. Anything further along is never moved backwards.
EARLY_APP_STATUSES = {
    "",
    "Not Started",
    "Researching",
    "Shortlisted",
    "Contacted",
    "Waiting for Reply",
}
CLOSED_APP_STATUSES = {"Rejected", "Withdrawn", "Accepted"}
RESULTS = ["Pending", "Accepted", "Rejected", "Waitlisted", "No Offer"]

DATE_FORMAT = "%Y-%m-%d"
