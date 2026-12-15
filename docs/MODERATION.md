# Moderation

Everything public in Daneshvar passes through review: new universities, new professors, and corrections.
Private tracking never does.

## Roles

| Role | How you get it | Can |
| --- | --- | --- |
| **user** | `/start` | Search, track, submit entries (reviewed), suggest corrections, import and export |
| **moderator** | An admin runs `/promote` | Everything above, plus `/queue`. Their own submissions are approved automatically |
| **admin** | Listed in `ADMIN_USER_IDS` | Everything above, plus `/promote`, `/demote`, `/ban`, `/unban`, `/staff`, `/adminstats` |

Admins come from the environment variable on every start, so they cannot be demoted or banned from
inside the bot. To remove an admin, edit `ADMIN_USER_IDS` and restart.

Moderators and admins review through the bot. The bot gives them no way to open another user's private
tracking. (Whoever runs the database can read it directly, see [PRIVACY.md](PRIVACY.md).)

## The queue

`/queue` shows the oldest waiting item and, after each decision, the next one. Items:

- **New professor.** Shows name, university (and whether it is new too), field, research area, links,
  email with its source, who submitted it (username or id, visible to staff only), and how many colleagues
  are already listed at that university. Buttons: **Approve**, **Approve without email**, **Reject**.
- **New program.** Shows the name, degree, intake, deadline with its source, language requirement and notes. Open the
  source page and check the deadline before approving: it will appear in the digests of everyone who links the program.
  Approving a program also approves its university.
- **New university** (only appears alone, for example from an import). Approve or reject.
- **Correction** (professor or program). Shows the field, old value, new value and source. Approve applies it. Program
  deadline corrections always need a source link, and approving one records you as the last verifier.
- **Report.** Buttons: **Resolved**, **Hide professor** (removes it from the catalog), **Dismiss**.

- **Check the page** (on new professors that have a profile or email source link): the bot reads the page and
  tells you whether it mentions the name and the email. It is evidence, not a verdict.

Rejecting asks for a reason: duplicate, incorrect info, out of scope, spam, other. The submitter gets a
message with the outcome. Approving a professor also approves its university.

## What to check

1. **Is it real?** Open the profile link. The person should exist at that university.
2. **Is it a duplicate?** The bot blocks exact name and university matches, but spellings vary
   ("M. Rahimi" vs "Mohammad Rahimi"). Search before approving.
3. **Is the email public and correct?** Open the source page. If it shows the email, tap **Approve**: the
   email becomes visible to everyone and is marked verified. If you cannot confirm it, tap **Approve without
   email**: the professor is published without it.
4. **Is it in scope?** The catalog is for CE, EE and nearby fields. Reject unrelated entries as out of scope.
5. **Corrections:** metrics (h-index, citations) and emails need a source link. Check the number against it.

## OpenAlex links

After approving a professor, open their public page (`/find`) and tap **Link OpenAlex author**. Open each
candidate's OpenAlex link, check the affiliation and papers, and pick the right person, or choose *None of these*.
A wrong link would publish someone else's numbers, so take the same care as with an email. See
[DATA_SOURCES.md](DATA_SOURCES.md).

## Abuse limits

| Setting | Default | Meaning |
| --- | --- | --- |
| `SUBMISSION_DAILY_LIMIT` | 30 | New professors, universities and corrections per user per 24 hours |
| `MAX_PENDING_PER_USER` | 100 | Submissions a user may have waiting at once (applies to imports too) |
| `MAX_USERS` | 0 (off) | Stop accepting new sign-ups |
| Rate limit | 40 actions/min | Per user, built in |

Staff are exempt from submission limits. Use `/ban` for repeat abusers. Banned users cannot use the bot;
their private data stays untouched until they delete it.

## Staying on top of the queue

Set `MOD_CHAT_ID` to a moderators' group (add the bot to it, then use a bot like @RawDataBot or a
`getUpdates` call to read the group id). The bot posts "New professor waiting for review" there. The
queue is shared: whoever acts first handles the item, and a second moderator tapping the same button sees
"Already handled".

## Audit trail

Approvals, rejections, hides, role changes, bans and account deletions are written to the `audit_log`
table with the actor and time.

```sql
SELECT at, actor, action, entity, entity_id, detail FROM audit_log ORDER BY at DESC LIMIT 50;
```
