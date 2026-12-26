# Build and verify a static release

Run from the repository root with Python 3.11+ and uv. Use the curriculum,
templates and styles in Git as the source. Keep Replit backups, database dumps,
private reviews and server files out of the release. Never use a backup ZIP as
a web root. No database, mail settings or server access are needed for export.

## Local build

```powershell
uv sync --locked
uv run --locked python static_site.py --date 2026-12-26
```

Choose the release date for the sitemap or omit `--date` for today. The build
renders every route in process using the public canonical origin. It disables
database initialization and connections for this process. Do not set
`ACADEMY_STATIC_BUILD` in the running application.

The command checks the curriculum inventory and question keys, renders pages,
follows internal links from the homepage, compares sitemap URLs and screens for
known dynamic features and external dependencies. It prints the verified ZIP
path and archive SHA-256. The filename suffix comes from the per-file manifest.
The ignored `dist/` directory contains the archive and its sibling `.sha256`
file. Keep them together outside the web root. Record the Git revision, date
and archive hash with the release. Use the same source, dependencies, line
endings and date for a repeat build. Compression versions can affect ZIP bytes.

## Independent verification

Substitute the actual filename and original date. Verification regenerates the
expected files and compares the archive contents and manifest without extracting.

```powershell
uv run --locked python static_site.py --date 2026-12-26 --verify dist/standard-bearer-academy-static-2026-12-26-b102b0d30874.zip
```

A nonzero exit blocks handoff. Fix the source and rebuild. Run the Python,
JavaScript and family suites in README.md. With Firefox and geckodriver on PATH,
the following includes a fresh ZIP served only on loopback.

```powershell
uv run --locked python -m unittest discover -s tests/browser -v
```

The static quiz includes its answer key. Use it for practice only. Scores and
lesson progress are never submitted by the static pages. Browser history and
form restoration may remain on shared devices. Review any new scripts and
the rendered privacy notice manually. The checks cannot establish what a host
logs or injects. Confirm the actual providers, retention, contact details and
hosting practices with the owner. #148 and #149 remain open for public accounts.

## Owner handoff

Only the verified ZIP contents belong in a static release. Give the owner the
archive hash separately for transfer verification. The owner manages Hostinger
and Nginx with Claude Code. Building, testing and pushing Git changes do not
authorize deployment, DNS changes, migration or retirement of Replit.

The expected web root contains `index.html`, extensionless routes backed by
`<path>.html`, `static/`, `robots.txt`, `sitemap.xml`, `llms.txt` and
`llms-full.txt`. For example, `/quiz/grade1/math` maps to
`quiz/grade1/math.html`. Missing paths should return 404. A file viewer cannot
resolve these URLs. The grading script and styles are inline. Check the host's
content security policy and confirm no injected tracking or API requests.

For an approved release the owner should retain the previous verified archive,
check a nested lesson, a quiz, feedback, privacy, stylesheet and sitemap, and
restore the previous complete static release if checks fail. Keep the separate
Flask database and its backups outside that process.
