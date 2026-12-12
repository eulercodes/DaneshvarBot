# Roadmap

Ideas in rough priority order. Contributions welcome. Open an issue to discuss before starting.

## Next

- **Fill corrections from a page** (use `/fetch` inside *Suggest a correction*)
- **Suggest an OpenAlex author** as a regular user, for moderators to confirm
- **ORCID** as a second identity check when linking authors
- **Persian (fa) interface** and a lightweight translation layer
- **Edit your own submissions** while they are pending
- **Merge duplicates** in the moderator queue (move trackings from a duplicate to the original)
- **Fuzzy search** (PostgreSQL trigram) so spelling variants are found
- **Weekly summary** in addition to the daily digest

## Later

- **Programs and deadlines in the catalog**, so a deadline is entered once for everyone
- **Papers in the catalog**, with moderated links per professor
- **Optional LLM assist**, off by default: paste a faculty page or a reply and get fields or a reply
  classification suggested for you to confirm
- **Trusted contributors**, whose reliable submissions skip the queue
- **Webhook mode** for hosts that prefer it
- **Group boards** for study groups applying to the same universities
- **Row-level security** in PostgreSQL as a second layer behind the application checks

## Not planned

- Scraping Google Scholar or bypassing site protections
- Sending email on your behalf
