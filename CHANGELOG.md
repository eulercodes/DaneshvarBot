# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
