from __future__ import annotations

import json
from pathlib import Path

from flask import Response, current_app, flash, g, redirect, render_template, request, url_for

from ..access import (
    login_required,
    owner_group_or_none,
    system_data_admin_required,
    user_can_manage_app_data,
)
from ..db import export_data_snapshot, get_db, import_data_snapshot
from ..definitions import ACHIEVEMENT_DEFINITIONS
from ..invites import get_host_access_urls, invite_urls_for_group
from ..mail import send_account_deletion_email, send_group_removal_email
from ..presentation import tr
from ..routing import Routes
from ..services.members import can_delete_user_fully, delete_user_record, get_signup_notifications

routes = Routes()


@routes.route("/system/data", methods=("GET", "POST"))
@login_required
def system_data():
    try:
        system_data_admin_required()
    except PermissionError:
        flash(tr("Only group owners or admins can manage app data."), "danger")
        return redirect(url_for("index"))

    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "import_snapshot")
        if action == "remove_member":
            group_id = int(request.form["group_id"])
            member_id = int(request.form["member_id"])
            owned_group = owner_group_or_none(group_id)
            if owned_group is None:
                flash(tr("Only group owners can remove members."), "danger")
                return redirect(url_for("system_data"))
            if member_id == g.user["id"]:
                flash(tr("You cannot remove yourself from this page."), "danger")
                return redirect(url_for("system_data"))
            target_member = db.execute(
                """
                SELECT u.id, u.name, u.email, m.role
                FROM memberships m
                JOIN users u ON u.id = m.user_id
                WHERE m.group_id = ? AND m.user_id = ? AND m.is_active = 1
                """,
                (group_id, member_id),
            ).fetchone()
            if target_member is None:
                flash(tr("Member not found in this group."), "danger")
                return redirect(url_for("system_data"))
            if target_member["role"] == "owner":
                flash(tr("Owners cannot be removed from their group."), "danger")
                return redirect(url_for("system_data"))
            db.execute(
                """
                UPDATE memberships
                SET is_active = 0, team_id = NULL
                WHERE group_id = ? AND user_id = ?
                """,
                (group_id, member_id),
            )
            removed_from_db = False
            if can_delete_user_fully(db, member_id):
                delete_user_record(db, member_id)
                removed_from_db = True
            db.commit()
            email_status = send_group_removal_email(
                target_member["name"],
                target_member["email"],
                owned_group["name"],
                g.user["name"],
                g.user["email"],
            )
            if removed_from_db:
                flash(tr("Member removed from the group and deleted from the database."), "success")
            else:
                flash(tr("Member removed from the group. Account kept in the database to preserve history."), "success")
            if email_status == "sent":
                flash(tr("Removal email sent."), "success")
            elif email_status == "logged":
                flash(tr("Removal email saved to the local outbox."), "info")
            return redirect(url_for("system_data"))
        if action == "delete_orphan_account":
            user_id = int(request.form["user_id"])
            target_user = db.execute(
                """
                SELECT id, name, email
                FROM users
                WHERE id = ?
                """,
                (user_id,),
            ).fetchone()
            if target_user is None:
                flash(tr("Account not found."), "danger")
                return redirect(url_for("system_data"))
            active_memberships = db.execute(
                "SELECT COUNT(*) AS total FROM memberships WHERE user_id = ? AND is_active = 1",
                (user_id,),
            ).fetchone()["total"]
            if active_memberships > 0:
                flash(tr("This account still belongs to an active group."), "danger")
                return redirect(url_for("system_data"))
            if not can_delete_user_fully(db, user_id):
                flash(tr("This account cannot be deleted because it has historical records."), "danger")
                return redirect(url_for("system_data"))
            email_status = send_account_deletion_email(
                target_user["name"],
                target_user["email"],
                g.user["name"],
                g.user["email"],
            )
            delete_user_record(db, user_id)
            db.commit()
            flash(tr("Orphan account deleted from the database."), "success")
            if email_status == "sent":
                flash(tr("Removal email sent."), "success")
            elif email_status == "logged":
                flash(tr("Removal email saved to the local outbox."), "info")
            return redirect(url_for("system_data"))

        uploaded = request.files.get("snapshot_file")
        if uploaded and uploaded.filename:
            payload = json.load(uploaded.stream)
            import_data_snapshot(db, payload)
            flash(tr("Snapshot imported."), "success")
            return redirect(url_for("system_data"))
        flash(tr("Choose a snapshot JSON file to import."), "danger")
    snapshot = export_data_snapshot(db)
    lookup_email = request.args.get("email", "").strip().lower()
    lookup_user = None
    lookup_memberships = []
    if lookup_email:
        lookup_user = db.execute(
            "SELECT id, name, email, created_at FROM users WHERE lower(email) = ?",
            (lookup_email,),
        ).fetchone()
        if lookup_user:
            lookup_memberships = db.execute(
                """
                SELECT g.name, g.slug, m.role, m.is_active, m.created_at
                FROM memberships m
                JOIN groups_workspace g ON g.id = m.group_id
                WHERE m.user_id = ?
                ORDER BY lower(g.name)
                """,
                (lookup_user["id"],),
            ).fetchall()
    recent_signups = db.execute(
        """
        SELECT u.id, u.name, u.email, u.created_at
        FROM users u
        ORDER BY u.created_at DESC, u.id DESC
        LIMIT 20
        """
    ).fetchall()
    groups = db.execute(
        """
        SELECT g.id, g.name, g.slug, g.created_at, owner.name AS owner_name
        FROM groups_workspace g
        LEFT JOIN users owner ON owner.id = g.created_by
        ORDER BY lower(g.name)
        """
    ).fetchall()
    totals = {
        "users": db.execute("SELECT COUNT(*) AS total FROM users").fetchone()["total"],
        "groups": db.execute("SELECT COUNT(*) AS total FROM groups_workspace").fetchone()["total"],
        "memberships": db.execute("SELECT COUNT(*) AS total FROM memberships WHERE is_active = 1").fetchone()["total"],
        "matches": db.execute("SELECT COUNT(*) AS total FROM matches WHERE deleted_at IS NULL").fetchone()["total"],
    }
    owned_groups = db.execute(
        """
        SELECT g.id, g.name, g.slug
        FROM groups_workspace g
        JOIN memberships m ON m.group_id = g.id
        WHERE m.user_id = ? AND m.role = 'owner' AND m.is_active = 1
        ORDER BY lower(g.name)
        """,
        (g.user["id"],),
    ).fetchall()
    groups_with_members = []
    for group_row in owned_groups:
        members = db.execute(
            """
            SELECT u.id, u.name, u.email, m.role, m.created_at
            FROM memberships m
            JOIN users u ON u.id = m.user_id
            WHERE m.group_id = ? AND m.is_active = 1
            ORDER BY CASE WHEN m.role = 'owner' THEN 0 ELSE 1 END, lower(u.name)
            """,
            (group_row["id"],),
        ).fetchall()
        groups_with_members.append({"group": group_row, "members": members})
    orphan_rows = db.execute(
        """
        SELECT u.id, u.name, u.email, u.created_at
        FROM users u
        LEFT JOIN memberships m ON m.user_id = u.id AND m.is_active = 1
        WHERE m.id IS NULL
        ORDER BY u.created_at DESC, lower(u.name)
        """
    ).fetchall()
    orphan_accounts = [
        {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "created_at": row["created_at"],
            "can_delete": can_delete_user_fully(db, row["id"]),
        }
        for row in orphan_rows
    ]
    achievement_unlock_counts = {
        row["achievement_key"]: row["total"]
        for row in db.execute(
            """
            SELECT achievement_key, COUNT(*) AS total
            FROM user_achievements
            GROUP BY achievement_key
            """
        ).fetchall()
    }
    achievement_catalog = [
        {
            **item,
            "unlock_count": achievement_unlock_counts.get(item["key"], 0),
        }
        for item in ACHIEVEMENT_DEFINITIONS
    ]
    db_path = Path(current_app.config["DATABASE"]).resolve()
    snapshot_dir = Path(current_app.config["SNAPSHOT_DIR"]).resolve()
    return render_template(
        "system_data.html",
        snapshot=snapshot,
        db_path=str(db_path),
        snapshot_dir=str(snapshot_dir),
        recent_signups=recent_signups,
        groups=groups,
        totals=totals,
        lookup_email=lookup_email,
        lookup_user=lookup_user,
        lookup_memberships=lookup_memberships,
        groups_with_members=groups_with_members,
        orphan_accounts=orphan_accounts,
        achievement_catalog=achievement_catalog,
    )


@routes.route("/system/data/export.json")
@login_required
def export_system_data():
    try:
        system_data_admin_required()
    except PermissionError:
        flash(tr("Only group owners or admins can download app data."), "danger")
        return redirect(url_for("index"))
    payload = json.dumps(export_data_snapshot(get_db()), indent=2, sort_keys=True)
    return Response(
        payload,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=lunchbreak-elo-data.json"},
    )


@routes.route("/system/network")
@login_required
def system_network():
    manageable_groups = get_db().execute(
        """
        SELECT g.*
        FROM groups_workspace g
        JOIN memberships m ON m.group_id = g.id
        WHERE m.user_id = ? AND m.is_active = 1 AND m.role IN ('owner', 'admin')
        ORDER BY lower(g.name)
        """,
        (g.user["id"],),
    ).fetchall()
    group_invites = [
        {"group": group_row, "invite_urls": invite_urls_for_group(group_row)}
        for group_row in manageable_groups
    ]
    return render_template("system_network.html", access_urls=get_host_access_urls(), group_invites=group_invites)


@routes.route("/system/diagnostics")
@login_required
def system_diagnostics():
    return redirect(url_for("system_data", **request.args))


@routes.post("/notifications/signups/read")
@login_required
def mark_signup_notifications_read():
    if not user_can_manage_app_data(g.user["id"]):
        flash(tr("Only group owners or admins can manage app data."), "danger")
        return redirect(url_for("index"))
    db = get_db()
    unread = get_signup_notifications(db, g.user["id"])
    for item in unread:
        db.execute(
            """
            INSERT OR IGNORE INTO signup_notification_reads (notification_id, user_id)
            VALUES (?, ?)
            """,
            (item["id"], g.user["id"]),
        )
    db.commit()
    flash(tr("Signup notifications marked as read."), "success")
    return redirect(url_for("index"))
