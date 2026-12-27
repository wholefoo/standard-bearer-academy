# Standard Bearer Academy: working locally

Flask app serving a K-12 Christian homeschool curriculum. Read `replit.md` for the
architecture, content format and worldview guidelines for lessons, and `README.md`
for more detail on tests. Unfinished work is listed in `BACKLOG.md`.

Ask the owner for approval before changing question wording, answer choices,
answer keys or the site's description. Present the old and proposed text
side by side and wait for approval before editing.

For curriculum changes, read CURRICULUM_REVIEW.md, update the inventory with
`uv run --locked python curriculum_audit.py --write` and inspect changes to
coverage and correct choices. Preserve the source revision with historical
reports. Answer indices describe the quiz version used for that attempt.

When changing Grade 1 content, update the weekly mappings in `grade1_plan.py`.
See SCOPE_SEQUENCE.md for the unit quiz format and the distinction between
proposed activities and published resources.

## Setup

Needs Git, Python 3.11 or newer, [uv](https://docs.astral.sh/uv/) and PostgreSQL.

1. Create an empty database, for example `createdb academy`.
2. Set two environment variables in your terminal. The app does not read `.env` files.

   macOS or Linux:

   ```bash
   export DATABASE_URL="postgresql://USER:PASSWORD@localhost:5432/academy"
   export SESSION_SECRET="any-long-random-text"
   ```

   Windows PowerShell:

   ```powershell
   $env:DATABASE_URL="postgresql://USER:PASSWORD@localhost:5432/academy"
   $env:SESSION_SECRET="any-long-random-text"
   ```

3. Install and run:

   ```bash
   uv sync
   uv run python app.py
   ```

4. Open http://localhost:5000. Tables are created automatically on startup.

On macOS, AirPlay Receiver can occupy port 5000. Turn it off in System Settings.

## Tests

```bash
uv run python -m unittest discover -s tests -v
node --test tests/quiz_retry.test.js                 # needs Node.js
uv run python -m unittest discover -s tests/browser -v   # needs Firefox and geckodriver
```

The database tests (`tests/test_quiz_persistence.py`) start their own temporary
PostgreSQL server, so `initdb` and `pg_ctl` must be on PATH. They are often in a
separate folder, such as `/usr/lib/postgresql/16/bin`. `initdb` refuses to run as
root, so run the tests as a normal user.

The database tests and `tests/test_gunicorn.py` use Unix sockets, so they do not
run on native Windows. Use WSL there.

## Publishing

The public static site is hosted on AI OS Web Studio. Follow STATIC_RELEASE.md
to build and verify the ZIP locally. The owner selects **Update from ZIP**,
chooses the verified ZIP, then presses **Re-publish**. Releases require no
Nginx edits or direct file copies to the server. A GitHub push does not publish.

The Replit deployment is no longer running. Keep the historical .replit
configuration for tests. Leave publishing, server access, DNS and migration
to the owner. Keep public registration closed pending #148 and #149.
