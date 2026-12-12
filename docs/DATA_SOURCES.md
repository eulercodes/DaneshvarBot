# Data sources: OpenAlex and faculty pages

Daneshvar does not scrape Google Scholar. It gets scholarly numbers from an open API, and it can read
public faculty pages that people point it to. Nothing fetched is published without a human decision.

## OpenAlex (metrics and papers)

[OpenAlex](https://openalex.org) is a free, open index of scholarly works and authors. For a professor
who a moderator links to their OpenAlex author record, the bot stores:

- h-index, i10-index and total citations
- the five most cited papers (title, year, citations, link)

These are refreshed automatically (default every 30 days, 40 professors per night at 03:30 UTC, one
request at a time). Numbers are labelled "OpenAlex, checked <date>". They are usually lower than Google
Scholar's, because the two index different things. The h-index also feeds each user's Academic Impact
score, and email drafts can mention a professor's top paper.

**Linking** (staff only): open a professor's public page and tap **Link OpenAlex author**. The bot searches
OpenAlex by name, ranks candidates whose affiliation matches the university first, and shows each with
its affiliation, h-index, citations and a link to the OpenAlex record. A moderator checks the candidate
and picks the right person once. After that it refreshes itself. **Unlink** removes the papers and
keeps the last numbers as manually managed.

**Setup.** Nothing is required. Set `OPENALEX_MAILTO` to a contact address so requests join OpenAlex's
polite pool. Turn the feature off with `OPENALEX_ENABLED=false`. Check your connection with:

```bash
python -m bot.openalex_check "Author Name" "University"
```

**What is sent to OpenAlex:** an author name and a university name when a moderator searches, and an
OpenAlex author id when refreshing. No user data.

## Faculty pages (`/fetch` and "Check the page")

- **`/fetch <link>`**: any user can paste a professor's official page. The bot reads it and shows what it
  found (name, title, email, research interests, Scholar and lab links). Tap **Use these details in
  /add** to start the add flow with those answers filled in. The email's source is the page itself,
  which lets moderators verify it quickly. The entry still goes through review.
- **Check the page** (moderators, on a queue item): the bot reads the submitted page and reports whether
  it mentions the person's name and the email. It changes nothing.

Pages are laid out differently everywhere, so extraction is best effort. It reads JSON-LD structured
data, headings, `mailto:` links, meta tags and a few link patterns. When it finds nothing it says so.

### How it behaves

| Rule | Detail |
| --- | --- |
| Where it goes | Public web pages only. Private, loopback, link-local and reserved addresses are refused, links with IP addresses or credentials are refused, only ports 80, 443, 8080 and 8443 are allowed |
| Pinned address | The host is resolved once, all its addresses must be public, and the connection goes to that checked address, so DNS tricks cannot redirect it inside your network |
| Redirects | At most 3, each hop checked again |
| robots.txt | Honoured. If it forbids the page, the bot does not read it. If robots.txt cannot be read (server error, 401, 403) the bot also stays away |
| Politeness | One request at a time, at least one second between requests to the same host, honest user agent, no cookies |
| Limits | 10 second timeout, 1.5 MB, HTML only. Each user may look up 10 pages per hour (`PAGEFETCH_PER_HOUR`) |
| Never | Logins, CAPTCHAs, paywalls, rate-limit evasion. If a page refuses the bot, the user types the details in |

Turn the feature off with `PAGEFETCH_ENABLED=false`.

## Why not Google Scholar

Google Scholar has no public API and its terms forbid automated access. It also blocks with CAPTCHAs, so any
scraper would be fragile and would put the server's address at risk. Users can still add a Scholar link to a
professor, and the bot shows it as a link.
