"""Explicit maintenance commands. Never run a purge on app startup."""
from contextlib import closing

import os

import click
import psycopg2

import db
import family_data
import privacy


def sweep(cur, apply=False):
    counts = {}

    def purge(label, table, condition):
        verb = "DELETE" if apply else "SELECT count(*) AS n"
        cur.execute(f"{verb} FROM {table} WHERE {condition}")
        counts[label] = cur.rowcount if apply else cur.fetchone()["n"]

    purge("expired removal markers", "privacy_removals", "removed_at <= now()-interval '90 days'")
    purge("sessions", "parent_sessions", "expires_at <= now()")
    purge("rate limits", "auth_limits", "expires_at <= now()")
    purge("legacy guest scores", "quiz_scores", """
        student_id=1 AND EXISTS (SELECT 1 FROM students WHERE id=1 AND username='default'
        AND family_id IS NULL)""")
    for name in ("reset", "verification", "consent"):
        condition = f"{name}_expires <= now()"
        if apply:
            cur.execute(f"UPDATE parents SET {name}_hash=NULL, {name}_expires=NULL WHERE {condition}")
            counts[name + " codes"] = cur.rowcount
        else:
            cur.execute(f"SELECT count(*) AS n FROM parents WHERE {condition}")
            counts[name + " codes"] = cur.fetchone()["n"]

    # Preserve unverified legacy families. Only new, never-verified signups
    # carry the pending flag. Existing families get a fresh migration grace period.
    cur.execute("""
        SELECT f.id, f.owner_id AS parent_id, p.pending_signup,
               p.last_login <= now()-interval '730 days' AS inactive
        FROM parents p JOIN families f ON f.owner_id=p.id
        WHERE (p.pending_signup AND p.email_verified_at IS NULL
               AND p.created_at <= now()-interval '7 days')
           OR p.last_login <= now()-interval '730 days'
           OR (p.withdrawn_at <= now()-interval '30 days' AND p.consent_version IS NULL
               AND EXISTS (SELECT 1 FROM students WHERE family_id=f.id))
        ORDER BY p.id
    """ + (" FOR UPDATE OF p, f" if apply else ""))
    counts.update({"pending families": 0, "inactive families": 0, "withdrawn families (students only)": 0})
    for account in cur.fetchall():
        if account["pending_signup"] or account["inactive"]:
            counts["pending families" if account["pending_signup"] else "inactive families"] += 1
            if apply:
                family_data.delete_family(cur, account)
        else:
            counts["withdrawn families (students only)"] += 1
            if apply:
                family_data.delete_students(cur, account["id"])
    purge("old decisions", "consent_events", """
        decided_at <= now()-interval '730 days' AND NOT EXISTS (
            SELECT 1 FROM parents p WHERE p.id=consent_events.parent_id
              AND p.consent_version IS NOT NULL AND consent_events.id=(
                  SELECT max(e.id) FROM consent_events e WHERE e.parent_id=p.id))""")
    if apply:
        cur.execute("""INSERT INTO privacy_maintenance DEFAULT VALUES
                       ON CONFLICT(singleton) DO UPDATE SET completed_at=now()""")
    return counts


def reconcile(cur, apply=False):
    """Replay the separately recovered removal log on an offline restore."""
    cur.execute("""SELECT f.id, p.id AS parent_id FROM parents p
                   JOIN families f ON f.owner_id=p.id
                   JOIN privacy_removals r ON r.recovery_id=p.recovery_id""")
    families = cur.fetchall()
    cur.execute("""SELECT s.id, s.family_id FROM students s
                   JOIN privacy_removals r ON r.recovery_id=s.recovery_id
                   WHERE s.family_id IS NOT NULL AND s.id<>1 AND s.role='student'""")
    students = cur.fetchall()
    if apply:
        for student in students:
            family_data.delete_students(cur, student["family_id"], student["id"])
        for family in families:
            family_data.delete_family(cur, family)
        # A backup may predate a withdrawal, reset or compromised credential.
        cur.execute("DELETE FROM privacy_maintenance")
        cur.execute("DELETE FROM parent_sessions")
        cur.execute("""UPDATE parents SET consent_version=NULL, consent_mode=NULL,
                       consent_hash=NULL, consent_expires=NULL, reset_hash=NULL, reset_expires=NULL,
                       verification_hash=NULL, verification_expires=NULL, password_hash='disabled',
                       withdrawn_at=COALESCE(withdrawn_at, now())""")
    return len(families), len(students)


def install(app):
    @app.cli.command("privacy-reconcile")
    @click.option("--apply", is_flag=True, help="Replay removals and disable restored credentials and permissions.")
    def restore(apply):
        """Only for an offline database after importing the current deletion journal."""
        if apply and os.getenv("ACADEMY_ACCESS") != "offline-restore":
            raise click.ClickException("Apply requires ACADEMY_ACCESS=offline-restore on an isolated restore.")
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            families, students = reconcile(cur, apply)
        click.echo(f"{'Applied' if apply else 'Preview only'} — {families} families, {students} students")


    @app.cli.command("privacy-cleanup")
    @click.option("--apply", is_flag=True, help="Permanently remove the eligible records.")
    def cleanup(apply):
        """Preview expired records. Schedule daily after policy approval."""
        try:
            with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
                counts = sweep(cur, apply)
        except (psycopg2.Error, ConnectionError):
            raise click.ClickException("Cleanup failed. Check the database before retrying.") from None
        click.echo("Applied" if apply else "Preview only")
        for name, count in counts.items():
            click.echo(f"{name}: {count}")

    @app.cli.command("privacy-check")
    def check():
        """Check release configuration and schema without printing secrets."""
        issues = privacy.public_issues()
        if os.getenv("ACADEMY_ACCESS") != "public":
            issues.append("public registration disabled")
        issues.extend(privacy.database_issues())
        if issues:
            raise click.ClickException("Release blocked: " + ", ".join(issues))
        click.echo("Configuration checks passed. Confirm deployment evidence and vendor review separately.")
