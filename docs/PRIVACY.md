# Privacy

## Private to you

Your tracking of each professor: selection, priority, scores, contact and reply dates, reminders,
follow-ups, notes, deadlines, application status, score weights, digest settings. Other users cannot
reach it. Moderators and admins have no bot command that shows it.

## Public after review

Universities and professors: name, title, department, research area and keywords, public profile, lab and
Scholar links, metrics and funding facts, and professor emails that a moderator verified against a source
page. These are public information about professors, collected once for everyone's benefit.

Before approval, an entry is visible only to the person who submitted it and anyone who tracks it.
Your Telegram id and username are never shown to other users. Moderators and admins see who submitted a
queue item so they can follow up on abuse.

## What the server stores about you

Telegram user id, chat id, username (so admins can find accounts), timezone, digest settings, consent
time, and your private tracking data. Nothing is sold, shared or sent to third parties.

## Who could technically see everything

Whoever operates the server and database can read all stored data directly in PostgreSQL. The bot does
not encrypt tracking data at rest. Therefore: only use a bot run by someone you trust, or run your own
copy. Operators should restrict database access, encrypt disks and backups, and keep backups private.

## Deleting your data

`/delete_account` removes your account and all your private tracking data immediately. Catalog entries you
submitted stay, with the link to you removed, so other applicants keep benefiting. `/export` first if you
want a copy. Backups made earlier by the operator may keep older data until they expire.

## Outbound requests

The bot talks to Telegram, to OpenAlex (author name and university when a moderator searches, an author id
when refreshing) and, only when someone asks, to the public faculty page they link. No user data is sent to any of
them. Details and safety rules: [DATA_SOURCES.md](DATA_SOURCES.md).

## Outbound requests

The bot talks to Telegram, to OpenAlex (an author name and university when a moderator searches, an author id
when refreshing) and, only when someone asks, to the public faculty page they link. No user data is sent to any
of them. Details and safety rules: [DATA_SOURCES.md](DATA_SOURCES.md).

## Logs

Logs contain event types and error messages. Telegram tokens and database passwords are redacted.
Message text and tracking contents are not logged.
