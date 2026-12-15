# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.5.0] - 2026-12-14

### Added
- **Programs in the shared catalog**: a degree program at a university with intake, deadline and its official source,
  language requirement, requirements, tuition and funding notes. Reviewed by moderators like everything public.
- `/programs <text>` to search, `/addprogram` to add, and **Program >** on a professor card to link one.
  A linked program's deadline appears on the card, in `/deadlines`, the digest and `/calendar`; a deadline you set yourself
  still wins.
- Suggest corrections to a program (a deadline correction always needs a source link) and report problems. Moderators see
  programs, corrections and reports in the queue, and can hide an outdated program.
- Migration 003.

### Fixed
- Program names are no longer normalised like people's names, which would have dropped leading words such as "PhD".

## [0.4.0] - 2026-12-13

### Added
- Persistent menu buttons (Today, My list, Find, Add, Stats, Help). `/menu` and `/hidemenu` toggle them.
- Getting-started checklist shown to new users and available as `/checklist`.
- **Undo last change** on a professor card, for the last button press within ten minutes.
- Quick actions in the daily digest: **+3d** and **Followed up** for due reminders, without leaving the message.
- `/calendar`: deadlines and reminders as an `.ics` file.
- `/catalog`: public numbers about the shared catalog (approved entries only).

## [0.3.1] - 2026-12-12

### Security
- Scholar and ORCID links found on a faculty page are now recognised by their parsed host and path
  instead of a substring match. Before, a hostile page could plant a link such as
  `https://evil.example/orcid.org/...` as a professor's ORCID or Scholar link in a suggestion. Resolves the five
  CodeQL `py/incomplete-url-substring-sanitization` alerts. Added tests with spoofed hosts.

## [0.3.0] - 2026-12-12

### Added
- OpenAlex enrichment: moderators link a professor to an OpenAlex author once (candidates are ranked by
  affiliation), after which h-index, i10-index, citations and the five most cited papers refresh
  automatically (every 30 days, in small nightly batches). Metrics show their source and date.
- Papers appear on the public professor page, and email drafts can mention a professor's top paper.
- `/fetch <link>` reads a public faculty page and prefills `/add` (name, title, email with the page as its
  source, research interests, Scholar and lab links).
- Moderators get a **Check the page** button that reports whether a submitted page mentions the person and
  the email.
- A hardened page fetcher: public hosts only, resolved address pinned, redirects re-checked, robots.txt
  honoured, size, time and rate limits.
- `python -m bot.openalex_check` to verify OpenAlex access.
- Settings: `OPENALEX_*` and `PAGEFETCH_*` (see `.env.example`). Migration 002.

### Changed
- Approved metric corrections are marked as community data (`metrics_source`).

## [0.2.0] - 2026-12-10

A new architecture: PostgreSQL instead of Google Sheets, a shared catalog with a private tracker.

### Added
- PostgreSQL storage with automatic, versioned migrations.
- Sign-up through the bot with a consent step. Every user has a private tracker.
- Shared catalog of universities and professors, reviewed before it is public.
- Moderation: roles (user, moderator, admin), `/queue`, approve or reject with reasons, email
  verification against a source, correction and report suggestions, audit log, `/promote`, `/demote`,
  `/ban`, `/unban`, `/staff`, `/adminstats`.
- Abuse limits: daily submission limit, pending cap, user cap, per-user rate limit.
- `/find`, `/uni` search over the catalog; Track buttons per degree.
- `/export` (xlsx, csv) and `/import` (xlsx, csv in the Daneshvar layout).
- `/weights` for personal score weights, `/delete_account`, `/privacy`, `/me`.
- Scores are computed in the bot, using the same formula as the workbook.
- Docker Compose with PostgreSQL; CI runs the tests against a PostgreSQL service.

### Changed
- Buttons now address private rows by tracking id; ownership is checked in SQL on every action.
- The workbook is now the import/export format rather than the data store.

### Removed
- Google Sheets and service account integration, the Apps Script, `ALLOWED`-sheet connect flow.
- The SQLite user store.

## [0.1.0] - 2026-12-09

### Added
- Telegram bot front end for the Daneshvar workbook (Google Sheets).
- `/add` guided professor entry, `/find`, `/list` with filters, `/top`, `/deadlines`, `/stats`.
- Professor cards with one-tap status changes: contacted, follow-up, reply outcome,
  reminders and snooze, selection and priority, application stage, notes.
- Email draft helper (first contact, follow-up, thank you) with placeholders to fill in.
- Daily digest per user with timezone and time settings; sent only when something needs action.
- Multi-user mode: each user connects their own sheet through a shared service account.
- Private mode with an allow-list, optional user cap, per-user rate limiting.
- Telegram proxy support, Docker image, `bot.doctor` setup checker.
- Workbook template and Apps Script in `template/`.
