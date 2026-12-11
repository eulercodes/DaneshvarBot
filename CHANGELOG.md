# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
