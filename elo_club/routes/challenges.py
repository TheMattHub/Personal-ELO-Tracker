from __future__ import annotations

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..mail import default_challenge_message, send_challenge_email
from ..presentation import challenge_age_label, tr
from ..routing import Routes
from ..services.achievements import evaluate_group_achievements
from ..services.members import get_group_members

routes = Routes()


@routes.route("/groups/<slug>/challenges", methods=("GET", "POST"))
@login_required
def group_challenges(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    members = get_group_members(db, group["id"])
    member_ids = {member["id"] for member in members}
    if request.method == "POST":
        action = request.form["action"]
        if action == "create":
            challenged_user_id = int(request.form["challenged_user_id"])
            if challenged_user_id in member_ids and challenged_user_id != g.user["id"]:
                existing_challenge = db.execute(
                    """
                    SELECT id
                    FROM challenges
                    WHERE group_id = ? AND status IN ('open', 'accepted')
                      AND (
                        (challenger_user_id = ? AND challenged_user_id = ?)
                        OR (challenger_user_id = ? AND challenged_user_id = ?)
                      )
                    """,
                    (group["id"], g.user["id"], challenged_user_id, challenged_user_id, g.user["id"]),
                ).fetchone()
                if existing_challenge:
                    flash(tr("You already have an active challenge with that opponent."), "warning")
                else:
                    opponent = db.execute("SELECT * FROM users WHERE id = ?", (challenged_user_id,)).fetchone()
                    message = request.form.get("message", "").strip()[:1000]
                    if not message:
                        message = default_challenge_message(g.user["name"], opponent["name"])
                    challenge_source = request.form.get("challenge_source", "manual").strip()
                    if challenge_source not in {"manual", "suggestion"}:
                        challenge_source = "manual"
                    db.execute(
                        """
                        INSERT INTO challenges (group_id, challenger_user_id, challenged_user_id, source, message)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (group["id"], g.user["id"], challenged_user_id, challenge_source, message),
                    )
                    email_status = send_challenge_email(group, g.user, opponent, message)
                    evaluate_group_achievements(db, group["id"])
                    db.commit()
                    flash(tr("Challenge sent."), "success")
                    if email_status == "sent":
                        flash(tr("Challenge email sent."), "success")
                    elif email_status == "logged":
                        flash(tr("Challenge email saved to the local outbox."), "success")
        elif action in {"accept", "decline"}:
            status = "accepted" if action == "accept" else "declined"
            db.execute(
                """
                UPDATE challenges
                SET status = ?, responded_at = CURRENT_TIMESTAMP
                WHERE id = ? AND group_id = ? AND challenged_user_id = ? AND status = 'open'
                """,
                (status, int(request.form["challenge_id"]), group["id"], g.user["id"]),
            )
            db.commit()
            flash(tr("Challenge {status}.", status=tr(status)), "success")
        return redirect(url_for("group_challenges", slug=slug))

    challenges = db.execute(
        """
        SELECT c.*, challenger.name AS challenger_name, challenged.name AS challenged_name
        FROM challenges c
        JOIN users challenger ON challenger.id = c.challenger_user_id
        JOIN users challenged ON challenged.id = c.challenged_user_id
        WHERE c.group_id = ?
        ORDER BY c.created_at DESC, c.id DESC
        """,
        (group["id"],),
    ).fetchall()
    return render_template(
        "groups/challenges.html",
        group=group,
        members=members,
        challenges=challenges,
        challenge_age_label=challenge_age_label,
    )
