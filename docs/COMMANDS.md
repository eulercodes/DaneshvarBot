# Commands and buttons

## For everyone

| Command | Description |
| --- | --- |
| `/start` | Sign up. Shows the rules and an "I agree" button the first time |
| `/help` | Command overview |
| `/find <text>` | Search the catalog. Each word must match the name, topic, university or country. Your own pending entries appear marked "(pending)" |
| `/programs <text>` | Search the shared programs: degree programs with their deadline, requirements and links. Try `/programs munich electrical` |
| `/addprogram` | Add a program for everyone (university, name, degree, intake, deadline with its official source, links, requirements). Goes to review |
| `/uni <text>` | List the professors of a university |
| `/fetch <link>` | Read a professor's public faculty page and offer the details as a starting point for `/add`. Limited to 10 lookups an hour per user |
| `/add` | Add a professor: degree, university, name, field, research area, profile link, email and its source. Offers existing matches first. Goes to review |
| `/list [filter]` | Your professors. Filters: `all`, `top`, `sel`, `new`, `wait`, `rem`, `pos`, `dead`. Without a filter it shows buttons |
| `/top` | Your professors by Overall Score |
| `/today` | The digest on demand |
| `/deadlines` | Future deadlines for applications not yet submitted |
| `/stats` | Counts for your pipeline |
| `/calendar` | Your upcoming deadlines and reminders as an `.ics` file for any calendar app. It is a snapshot, so send it again after your dates change |
| `/catalog` | Public numbers about the shared catalog: professors, universities, countries, recent additions |
| `/checklist` | The getting-started steps and what to do next |
| `/menu`, `/hidemenu` | Show or hide the menu buttons (Today, My list, Find, Add, Stats, Help) |
| `/export [csv]` | Download your data as xlsx (default) or csv |
| `/import` | Then send an .xlsx or .csv file. See [IMPORT_EXPORT.md](IMPORT_EXPORT.md) |
| `/weights [a b c d e]` | Show or set score weights: fit, paper, impact, funding, communication. `/weights reset` restores defaults |
| `/digest [on\|off\|HH:MM]` | Daily digest settings. A time turns it on |
| `/timezone <Region/City>` | IANA timezone name |
| `/me` | Your role and how many professors you track |
| `/privacy` | What is stored and who sees it |
| `/delete_account` | Erase your account and private data |
| `/cancel` | Stop a conversation or a pending import |

## Moderators and admins

| Command | Who | Description |
| --- | --- | --- |
| `/queue` | moderator, admin | Review the oldest pending item, then the next. See [MODERATION.md](MODERATION.md) |
| `/promote <id or @name>` | admin | Make someone a moderator |
| `/demote <id or @name>` | admin | Back to a regular user |
| `/ban <id or @name> [reason]` | admin | Suspend an account. Their private data is untouched |
| `/unban <id or @name>` | admin | Reactivate |
| `/staff` | admin | List moderators and admins |
| `/adminstats` | admin | Totals: users, professors, universities, trackings, pending |

## Public professor page buttons

| Button | Effect |
| --- | --- |
| **Track for Master's / Doctorate** | Creates your private tracking for that degree (you can track both) |
| **Open my card** | Shown instead once you track it |
| **Suggest a correction** | Pick a field and send the right value. Emails and metrics need a source link. Goes to review |
| **Report a problem** | Describe what is wrong. Goes to review |
| **Link OpenAlex author / Refresh / Unlink** | Moderators and admins only. See [DATA_SOURCES.md](DATA_SOURCES.md) |

## Tracked professor card buttons

| Button | Writes (private to you) |
| --- | --- |
| **Contacted** | Contacted = Yes, first contact date, method Email, reply status Waiting, reminder in 7 days, status to Waiting for Reply (early stages only) |
| **Sent follow-up** | Follow-up count + 1, last follow-up date, new reminder in 7 days |
| **Reply >** | Positive, Neutral, Negative, No spots, Referred, Replied. Sets reply date, clears the reminder. Positive moves an early status to Preparing Application |
| **Reminder >** | In 3, 7 or 14 days from today, or clear |
| **Priority >** | Selected (Yes, Maybe, No), priority (High, Medium, Low), fit score 5 to 10 |
| **Application >** | Submitted, Interview, Accepted, Rejected, Waitlisted, Researching, Withdrawn |
| **Add note** | Appends your next message to Notes with today's date |
| **Draft email >** | First contact, follow-up or thank-you template to copy. Fill in the `[brackets]` |
| **Public page** | Opens the shared catalog entry |
| **Program >** | Pick the program this professor belongs to from the catalog, or add one. Its deadline then appears on your card, in your digest and in `/calendar`. A deadline you set yourself always wins |
| **Stop tracking** | Removes it from your list. The catalog entry stays |
| **Undo last change** | Appears right after a button changes something. Restores exactly the values that button changed. Works for the last change only, within ten minutes |

The bot never moves an application status backwards past Preparing Application on its own.

## Digest quick actions

Under each professor in the digest whose reminder is due, **+3d** pushes the reminder three days out and **Followed up**
logs a follow-up (count, date and a new reminder in 7 days). The handled professor disappears from the message. Tap the
name to open the full card.

## Digest sections

Overdue reminders, reminders due today, deadlines within 14 days (not yet submitted), contacted with no
reply for 7+ days, selected but not contacted. Closed applications (Accepted, Rejected, Withdrawn) are
ignored. Each section shows five items plus a count of the rest.
