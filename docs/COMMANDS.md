# Commands and buttons

## Commands

| Command | Description |
| --- | --- |
| `/start` | Register and see help. Starts the connect flow if no sheet is linked |
| `/help` | Command overview |
| `/connect [link]` | Link a Google Sheet. Without a link it shows the sharing instructions |
| `/disconnect` | Delete your link and settings from the bot (the sheet is untouched) |
| `/privacy` | What the bot stores |
| `/add` | Guided entry: track, name, university, country, field, email, research area. `/skip` for optional steps, `/cancel` to stop |
| `/find <text>` | Search name, university, country, department, research area, keywords. One match opens its card |
| `/list [filter]` | Filters: `all`, `top`, `sel`, `new`, `wait`, `rem`, `pos`, `dead`. Without a filter it shows buttons |
| `/top` | Highest Overall Score first |
| `/today` | The digest on demand |
| `/deadlines` | Future deadlines for applications not yet submitted |
| `/stats` | Counts for professors, outreach and applications |
| `/digest [on\|off\|HH:MM]` | Daily digest settings. A time turns it on |
| `/timezone <Region/City>` | IANA timezone name |

## Professor card buttons

| Button | Writes |
| --- | --- |
| **Contacted** | Contacted = Yes, first Contact Date, Contact Method = Email, Response Status = Waiting, reminder in 7 days, status to Waiting for Reply (early stages only) |
| **Sent follow-up** | Follow-up Count + 1, Last Follow-up Date, new reminder in 7 days |
| **Reply >** | Positive, Neutral, Negative, No spots (Not Accepting Students), Referred, Replied. Sets Response Received and date, clears the reminder. Positive moves an early status to Preparing Application |
| **Reminder >** | In 3, 7 or 14 days from today, or clear |
| **Priority >** | Professor Selected (Yes, Maybe, No) and Selection Priority (High, Medium, Low) |
| **Application >** | Submitted, Interview, Accepted, Rejected, Waitlisted, Researching, Withdrawn |
| **Add note** | Appends your next message to Notes with today's date |
| **Draft email >** | First contact, follow-up or thank-you template to copy. Fill in the `[brackets]` |

Every write also updates **Last Updated**. The bot never moves an application status backwards past
Preparing Application on its own.

## Digest sections

Overdue reminders, reminders due today, deadlines within 14 days (not yet submitted), contacted with
no reply for 7+ days, selected but not contacted. Closed applications (Accepted, Rejected,
Withdrawn) are ignored. Each section shows five items plus a count of the rest.
