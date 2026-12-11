# Maintainer notes

## Repository settings (once)

1. **About box:** description `Telegram bot with a shared professor catalog and a private tracker for grad applications`,
   topics `telegram-bot`, `postgresql`, `grad-school`, `phd`, `python`, `psycopg`,
   `python-telegram-bot`, `application-tracker`.
2. **Social preview:** Settings > General > Social preview > Upload `assets/social-preview.png`
   (1280 x 640). GitHub cannot set this from a workflow.
3. Enable **Discussions** and **Private vulnerability reporting** (Settings > Code security).
4. **Branch protection** on `main`: require the `test` and `docker` jobs from CI, require pull
   requests.
5. Settings > Actions > General: allow actions, workflow permissions read by default (workflows
   request what they need).
6. Packages: after the first tagged release, make the `daneshvarbot` image public if you want
   anonymous pulls.

## Regenerating images

```bash
make assets
```

## Releasing

1. Update `CHANGELOG.md`: move items from Unreleased to a new version with the date.
2. Bump the version in `bot/__init__.py`, `pyproject.toml` and `CITATION.cff`. If the schema changed, add a new numbered file in `bot/migrations/`; never edit a released one.
3. Commit, then tag and push:

   ```bash
   git tag v0.1.0 && git push origin main v0.1.0
   ```

4. The **Release** workflow creates the GitHub release with notes from the changelog and attaches
   the `Daneshvar.xlsx` import template. The **Publish image** workflow pushes the Docker image to GHCR.

## First push

```bash
git init -b main
git add .
git commit -m "Initial release"
git remote add origin git@github.com:eulercodes/DaneshvarBot.git
git push -u origin main
```
