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

Cloudflare and browsers cache the stylesheet for seven days. The generator
normalizes CSS line endings to LF and writes those bytes to the ZIP. Every
page requests `/static/css/style.css?v=<code>`, where `<code>` is the first
10 hexadecimal characters of the SHA-256 of those bytes. Validation rejects
missing or incorrect codes and other URL queries.

## Independent verification

Substitute the actual filename and original date. Verification regenerates the
expected files and compares the archive contents and manifest without extracting.

```powershell
uv run --locked python static_site.py --date 2026-12-26 --verify dist/standard-bearer-academy-static-2026-12-26-415e4b955cc7.zip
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

The public site is hosted on **AI OS Web Studio**. The Replit deployment is
no longer running. Building, testing and pushing to GitHub do not publish.

For an approved release, the owner follows these steps in AI OS Web Studio.

1. Keep the previous verified ZIP and manifest for rollback.
2. Select **Update from ZIP** and choose the new verified ZIP. Keep the
   separate `.sha256` manifest locally.
3. Press **Re-publish**.
4. Check the homepage, a nested lesson, quiz feedback, privacy page and sitemap.
   Confirm the versioned stylesheet loads and the updated styles appear.

If rollback is needed, repeat **Update from ZIP** with the previous verified
archive and press **Re-publish**. No Nginx edits or direct server file copies
are part of this workflow.

The ZIP contains `index.html`, extensionless routes backed by `<path>.html`,
`static/`, `robots.txt`, `sitemap.xml`, `llms.txt` and `llms-full.txt`.
For example, `/quiz/grade1/math` maps to `quiz/grade1/math.html`. Missing
paths should return 404. A file viewer cannot resolve these URLs. The grading
script and styles are inline. Check that the host allows them and confirm
there are no injected trackers or API requests.
