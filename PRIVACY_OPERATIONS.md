# Privacy operations and release record

**Status on December 24, 2026 — public release on hold.** This is the proposed
operating plan for [the review](PRIVACY_REVIEW.md). Production owner approval,
legal review, staff assignments and provider evidence are outstanding. Tests
use fictional families. No production email, schedule, backup or contract is
verified here.

## Family permissions

The app defaults to closed enrollment and closed student collection. Existing
parents can still sign in over HTTPS, review, export, delete and withdraw.
Guest lessons and quizzes remain available without an account. Quiz answers
are processed to return feedback. Avoid body logging at every proxy.

For local testing use ACADEMY_ACCESS=local, an explicit private outbox and
127.0.0.1. The app rejects forwarded requests and Replit deployments in this
mode. Use only synthetic data. Delete local messages and downloads after tests.
Never use that outbox on a shared service. Anyone with file access could reset
accounts.

For household learning only, the parent receives a direct email notice with
a 15-minute code. A separate decision requires that code and the password.
A confirmation email explains withdrawal. A failed confirmation leaves saving
off. Record version, scope, decision, time and environment. A version change
requires a fresh grant. Bump privacy.VERSION before material changes to data
uses, providers or notice text. Withdrawal clears selections on every device.
Declined families may practice without saving. Export before deleting profiles.

This flow assumes no nonessential sharing. It must be reviewed for the
actual operator and data flows under [16 CFR 312.5](https://www.law.cornell.edu/cfr/text/16/312.5)
and [FTC guidance](https://www.ftc.gov/business-guidance/resources/childrens-online-privacy-protection-rule-six-step-compliance-plan-your-business).
If that method is unsuitable, leave collection closed and implement an approved
alternative. Do not add optional disclosures without reviewing separate consent.

## Deployment checklist

1. Keep ACADEMY_ACCESS unset during preparation. Use an offline deployment
   role for schema migration on PostgreSQL 13+. Back up and test first. With
   the intended DATABASE_URL set, run **uv run flask --app app routes** in a
   private migration process to initialize the schema. Check migration logs.
   Public workers skip startup DDL. Use a separate runtime role with only
   required table and sequence permissions. Deny role creation, database
   creation, superuser, schema ownership and unnecessary network access.
2. Configure HTTPS, trusted proxy boundaries, secure transport to PostgreSQL
   with sslmode=verify-full and trusted roots, a randomly generated shared
   SECRET_KEY or SESSION_SECRET of at least 32 characters, and the STARTTLS
   relay in README.md. Keep development settings off. Verify that Flask sees
   HTTPS from the trusted ingress. Test using an authorized mailbox. Keep
   secrets in the deployment secret store and rotate them on exposure.
3. Publish accurate ACADEMY_OPERATOR, ACADEMY_ADDRESS, ACADEMY_PHONE,
   ACADEMY_CONTACT and ACADEMY_PROVIDERS values. Include names, functions,
   contacts and retention practices for relevant providers. These values are
   public. Do not put internal documents, secrets or child information here.
4. After owner approval of the deadlines below, schedule daily maintenance
   with an authorized database role and monitor it. Check the separate backup
   journal and perform an isolated restore drill before enrollment.
5. Complete the evidence register below. Set ACADEMY_SECURITY_OWNER to the
   assigned role, ACADEMY_RELEASE_RECORD to the secure evidence reference,
   ACADEMY_REVIEW_DATE to the actual ISO review date, ACADEMY_APPROVED_NOTICE
   to the approved privacy.VERSION and ACADEMY_CONSENT_METHOD to
   internal-email-plus only after explicit approval of this method.
6. In isolated staging, set ACADEMY_ACCESS=public and run
   **uv run flask --app app privacy-check**. Require a successful exit. Check
   HTTPS, mail acceptance and delivery, no third-party browser requests,
   cookie flags, permissions, refusal, withdrawal, deletion and alerts with
   synthetic data. Repeat on approved deployment. Never treat configuration
   strings as proof of consent, vendor assurances or legal approval.

The server blocks public registration and new student saving for missing
settings, expired annual review, insecure requests, invalid TLS or excessive
database role flags, and when the last successful cleanup is over 48 hours old.
Existing records stay accessible to authorized parents. Remove public access
and restart all workers to pause collection. Bump the notice version if new
permission is required before resuming. A public release needs independent
monitoring of existing account access as well.

## Proposed retention schedule

The operator must approve these defaults and review existing rows before
activation. The first dry run may flag old data. Parents should receive
advance notice and time to export before switching on automatic deletion.

| Records | Purpose | Eligible for removal |
|---|---|---|
| Newly pending registrations | Complete signup | 7 days from creation, excluding pre-migration accounts |
| Family and learning history | Multi-year instruction | 730 days since parent login or migration grace date |
| Withdrawn or declined student records | Allow export and correction | 30 days after stopping unless renewed, or earlier account deletion |
| Old permission decisions | Resolve permission disputes | 730 days or family deletion, active grant retained for its lifetime |
| Sessions, codes, abuse counters | Access control | 8 hours, 15 minutes, 10 minutes respectively |
| Old shared guest quiz rows | No ongoing need | First approved sweep, only unassigned default student 1 |
| Random removal identifiers | Prevent recovery of erased records | 90 days, longer than the proposed backup window |
| Host and mail service logs | Delivery, incident investigation | Proposed maximum 30 days. Confirm and configure with each vendor |
| Encrypted backups | Recovery | Proposed maximum 30 days. Confirm deletion and restoration procedures |
| Test messages and downloaded test exports | Local testing | Delete after each test, before sharing the device |

Preview with **uv run flask --app app privacy-cleanup**. Review aggregate
counts. The command without --apply does not purge data. After approval use
**uv run flask --app app privacy-cleanup --apply** daily against the intended
database. This permanently erases eligible data. Monitor exit status and counts
without logging identities. Alert the security owner on failures or missed
daily runs. A failed transaction rolls back. Recheck counts before retrying.
Provider logs, email, paper reports and personal downloads require separate
handling. Neither job runs automatically on web requests.

## Backup and recovery

Replicate the privacy_removals table independently from database snapshots
to encrypted, access-controlled storage. It contains only random identifiers
and dates. Monitor replication lag. The operator must arrange this externally.
Retire backups before markers expire. Never serve an older backup without a
current complete journal. For pre-migration snapshots, missing journals or
incomplete replication, isolate and manually reconcile against independently
verified deletion records before any release.

Restore offline. Disable external mail and public traffic. Merge the newest
trusted journal by recovery_id into the isolated database using a restricted
database tool, preserving removal dates. Run **uv run flask --app app
privacy-reconcile** to preview matches. Verify the target and completeness
independently. Only on the isolated restore, set ACADEMY_ACCESS=offline-restore
and run **uv run flask --app app privacy-reconcile --apply**. This replays
deletions, disables restored passwords and sessions, clears codes and pauses
student permissions for all restored families. Notify affected parents to
recover passwords and renew permission or export before the 30-day withdrawal
window closes. Review cleanup preview before applying it. Check deleted
records, surviving siblings, restored roles and normal parent rights using
test identities. Record the drill and require owner clearance before reopening.

## Security and rights procedures

- The assigned security owner maintains the asset and processor inventory,
  limits staff access by job role, requires MFA for privileged systems,
  reviews access quarterly and removes access on departure. Assess risks at
  least annually and after material changes. Test session isolation, abuse
  controls, dependency updates, restore and erasure. Record findings, severity,
  accountable owner, due date, mitigation and retest date in restricted storage.
- Monitor the published parent inbox every business day. Acknowledge requests,
  record a minimal case ID, request type and deadline, and route to the privacy
  lead. Never solicit student records, passwords or codes by email. Direct
  authenticated parents to My family. For lost access, use password recovery
  or an approved identity check with escalation for disputed authority.
  Freeze further collection when appropriate. Fulfill verified access,
  correction, withdrawal or erasure, follow through with providers, give a
  secure response and close the case. Confirm legal deadlines and dispose of
  case evidence according to the approved schedule.
- On suspected exposure, pause collection, isolate the affected service,
  preserve minimal restricted evidence, notify the security owner, contain
  access, rotate affected credentials and revoke sessions. Assess scope with
  providers and counsel, meet applicable notification obligations, verify the
  fix and document a post-incident review before reopening.

## Evidence register — all entries pending

| Responsible party | Required evidence before approval |
|---|---|
| Operator and counsel | Legal scope, jurisdictions, approved method and notice version, signed retention schedule, actual contacts |
| Security owner | Risk assessment, role grants, access review, staff training, response exercise, scheduler and restore results |
| Hosting and PostgreSQL administrators | AI OS Web Studio hosting, historical Replit records and applicable database/backup provider agreements, subprocessors, TLS, log configuration, retention and erasure proof |
| Mail administrator | Relay identity, confidentiality and deletion commitments, test delivery and restricted logs |
| Analytics owner | Historical Google Analytics settings, deletion or justified retention, clean public and authenticated network captures |
| Release owner | Dated approval, deployment revision, privacy-check result, tested rollback, named approvers and next review date |

Keep signed evidence outside the public repository. The readiness command
checks configuration and observed database state. It cannot verify contracts,
staff practices, inbox delivery or the contents of external backups.
