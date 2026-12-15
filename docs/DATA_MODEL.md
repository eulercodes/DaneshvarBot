# Data model

```mermaid
erDiagram
    users ||--o{ trackings : owns
    professors ||--o{ trackings : "tracked by many"
    universities ||--o{ professors : has
    users ||--o{ professors : "submitted (nullable)"
    professors ||--o{ change_requests : "corrections about"
    users ||--o{ change_requests : "submitted (nullable)"
```

## Public catalog (shared, reviewed)

`universities` and `professors` hold facts about the world, not about any user.

- `status`: `pending` (waiting for a moderator), `approved` (visible to all), `rejected` (hidden).
- A pending row is visible only to its creator and to users who track it. Everyone else cannot find or
  track it.
- Uniqueness: one professor per university and normalised name; one university per normalised name and
  country (rejected rows do not count). "Dr. Ada  Lovelace" and "ada lovelace" are the same person.
- `email` is shown to others only when `email_verified` is true, which a moderator sets after checking
  `email_source_url`. The creator always sees what they submitted.
- Metrics (`h_index`, `citations`, `i10_index`) and funding facts are public fields. They change through
  approved corrections or, for professors a moderator linked to OpenAlex, through the automatic refresh.
  `metrics_source` says which (`openalex` or `user`) and `metrics_checked_on` when.
- `papers` holds a linked professor's most cited papers, written only by the refresh job and visible
  wherever the professor is.
- `created_by` is nullable. Deleting a user anonymises their submissions instead of removing them.

## Programs (shared, reviewed)

`programs` holds a degree program at a university: name, degree track (`M` or `D`), intake (for example
"Fall 2027"), deadline with `deadline_source_url`, program page, language requirement, requirements, tuition and funding
notes. Same review states as the rest of the catalog. One entry per university, name, degree and intake, so a new
year's intake is a new entry. `reviewed_at` records when it was last verified.

`trackings.program_id` optionally points a user's tracking at a program of the same university and degree. The tracker's
**effective deadline** is the user's own private deadline when set, otherwise the program's. It feeds the card,
`/deadlines`, the digest and `/calendar`. A hidden or rejected program stops providing a deadline.

## Private tracker (per user)

`trackings` has one row per user, professor and degree track (`M` or `D`). It holds everything personal:
selection, priority, fit and paper scores, contact and reply history, reminders, follow-ups, deadlines,
application status, interview and result, and notes.

Every query on this table is scoped by `user_id` in SQL, and callback buttons carry only a tracking id
that is re-checked against the tapping user. Deleting a user cascades to all their trackings.

## Other tables

| Table | Purpose |
| --- | --- |
| `users` | Telegram id, chat id, username, role, ban flag, timezone, digest settings, score weights, consent time |
| `change_requests` | Suggested corrections (`field` set) and reports (`field` null) with their review state |
| `audit_log` | Moderation and account events |
| `schema_migrations` | Applied migration versions |

## Scores are computed, not stored

Overall Score, priority and rank are calculated when you view a list, from your tracking row, the public
h-index and funding facts, and your own weights. See `bot/scoring.py`. Changing `/weights` therefore
re-scores everything instantly.

## Migrations

SQL files in `bot/migrations/`, named `NNN_description.sql`, applied in order at startup under an advisory
lock so two processes cannot migrate at once. Released migrations are never edited.
