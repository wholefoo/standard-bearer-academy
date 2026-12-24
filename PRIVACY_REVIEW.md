# Children’s privacy review · December 24, 2026

**Release decision — hold public family registration.** The Phase 2B review
covers this repository and automated tests. It does not certify compliance,
inspect the deployed site or change production settings. This decision is
operational guidance. No registration switch was added. Keep registration
unavailable to the public until the items below are resolved. If any version
is already collecting visitor data, review that flow now, including guest use.

## Scope and evidence

The Academy offers Pre-K through high school material, including activities
directed to children under 13. Treat those flows as child-directed for this
review. The operator’s legal status, jurisdictions served and any exceptions
need confirmation. A parent-led homeschool product should not assume a school
can give consent on a household’s behalf.

| Flow | What this version does | Remaining risk |
|---|---|---|
| Public pages | The shared template no longer loads Google Analytics. The host still receives IP addresses and paths. | Check deployed requests, access logs, any host-injected scripts and historical analytics retention. |
| Guest quizzes | Answers are validated as choices. Attempts, feedback, identifiers and timestamps can be saved under a shared guest row. | No per-family lookup or deletion of guest attempts. Shared storage alone does not establish anonymity. Consider scoring without persistence unless a documented need exists. |
| Parent account | PostgreSQL stores family name, email, password hash, verification state, code digests and sessions. Email delivery uses a relay or private local test files. | Mailbox access alone cannot establish parental authority. Remove development files after testing. Never deploy the local outbox. |
| Learning | Nickname and grade, lesson IDs and dates, quiz choices, scores, feedback and timestamps are linked to the family. Reflection text stays on the lesson page. | Nicknames may identify a child. Avoid real names, contact details, dates of birth and unnecessary free text. |
| Parent control | Reauthentication protects JSON downloads and permanent deletion. Archiving clears selections and retains history. Student mode blocks reports and profile management. | Parents must protect downloads, saved passwords, printed copies and previously opened tabs. Downloads leave the service’s control. |
| Removal | The transaction deletes selected student rows and their quiz and lesson history. Family removal includes archived students, credentials, codes and sessions. | Provider backups, email, logs, keyed abuse counters and independent guest records are outside the deletion transaction. There is no automated inactive-account purge. |

Evidence includes accounts.py, family_data.py, db.py, app.py, account_mail.py,
templates/base.html, templates/privacy.html, tests/test_accounts.py and
tests/browser/parent_flow.py. Deletion checks use disposable data only.

## Conditions for public rollout

1. **Operator and notice.** The owner and counsel should establish applicable
   US COPPA coverage and any state or international requirements. Confirm
   operator names, mailing address, telephone, email and vendor contacts.
   Publish accurate practices and deletion timeframes. Provide direct parent
   notice before covered collection and again for material changes as needed.
2. **Consent.** Map each child-data flow to an applicable exception or an
   approved verifiable parental consent method before collection. Include
   guest paths. Where required, obtain separate consent for nonessential
   third-party disclosures. Record notice version, scope, decision and time.
   Test refusal, later withdrawal, stopping collection and deletion. Avoid
   collecting extra identity documents without a defined need and disposal plan.
3. **Providers.** Inventory hosting, database, backups, email and historic
   analytics. Obtain written assurances for safeguards, limited use, onward
   disclosure, deletion and incident response. Check actual network requests
   on public pages and while signed in with clean browser profiles.
4. **Retention.** Approve written purposes, business needs and finite deadlines
   for pending signups, inactive families, guest records, logs, backups,
   messages, authentication data and consent evidence. Implement cleanup,
   test it with expired fixtures and verify deleted data stays deleted after
   restore. Fifteen-minute code validity and eight-hour sign-in expiry concern
   access only. They do not erase those records automatically.
5. **Security and rights.** Assign a security owner, document a written
   security program, perform and record risk assessments at least annually,
   test safeguards and plan for incidents. Verify TLS, secrets, least privilege,
   staff access and backup handling. Establish a monitored process for requests
   from parents who lost access, corrections, refusal of further use and provider
   deletion. Verify the requester without asking for child details by ordinary email.
6. **Release evidence.** Record owner approval, applicable legal review,
   consent and retention tests, provider checks and production configuration.
   Reassess before introducing new trackers, vendors or data uses.

## Primary guidance

- The [FTC COPPA Rule and amendments](https://www.ftc.gov/legal-library/browse/rules/childrens-online-privacy-protection-rule-coppa)
  and [16 CFR Part 312](https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-312)
  govern the US review, particularly sections 312.2 and 312.4–312.8 and 312.10.
- The [FTC six-step compliance plan](https://www.ftc.gov/business-guidance/resources/childrens-online-privacy-protection-rule-six-step-compliance-plan-your-business)
  explains notice, consent, parent rights, security and retention.
- The [FTC amendment summary](https://www.ftc.gov/news-events/news/press-releases/2025/01/ftc-finalizes-changes-childrens-privacy-rule-limiting-companies-ability-monetize-kids-data)
  explains the separate consent and retention changes.
