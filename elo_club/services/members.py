from __future__ import annotations


def get_signup_notifications(db, user_id: int):
    return db.execute(
        """
        SELECT sn.id,
               sn.created_at,
               u.name AS new_user_name,
               u.email AS new_user_email
        FROM signup_notifications sn
        JOIN users u ON u.id = sn.new_user_id
        LEFT JOIN signup_notification_reads r
               ON r.notification_id = sn.id AND r.user_id = ?
        WHERE r.id IS NULL
        ORDER BY sn.created_at DESC
        LIMIT 12
        """,
        (user_id,),
    ).fetchall()


def user_has_history(db, user_id: int) -> bool:
    checks = [
        ("SELECT 1 FROM matches WHERE white_user_id = ? OR black_user_id = ? OR white_partner_user_id = ? OR black_partner_user_id = ? OR reported_by = ? OR confirmed_by = ? LIMIT 1", (user_id, user_id, user_id, user_id, user_id, user_id)),
        ("SELECT 1 FROM rating_history WHERE user_id = ? LIMIT 1", (user_id,)),
        ("SELECT 1 FROM challenges WHERE challenger_user_id = ? OR challenged_user_id = ? LIMIT 1", (user_id, user_id)),
        ("SELECT 1 FROM coffee_ledger WHERE debtor_user_id = ? OR creditor_user_id = ? OR created_by = ? LIMIT 1", (user_id, user_id, user_id)),
        ("SELECT 1 FROM tournaments WHERE created_by = ? OR winner_user_id = ? LIMIT 1", (user_id, user_id)),
        ("SELECT 1 FROM tournament_entries WHERE user_id = ? LIMIT 1", (user_id,)),
        ("SELECT 1 FROM tournament_games WHERE white_user_id = ? OR black_user_id = ? LIMIT 1", (user_id, user_id)),
        ("SELECT 1 FROM groups_workspace WHERE created_by = ? LIMIT 1", (user_id,)),
        ("SELECT 1 FROM live_games WHERE created_by = ? OR invited_user_id = ? OR white_user_id = ? OR black_user_id = ? OR white_partner_user_id = ? OR black_partner_user_id = ? LIMIT 1", (user_id,) * 6),
    ]
    return any(db.execute(sql, params).fetchone() is not None for sql, params in checks)


def can_delete_user_fully(db, user_id: int) -> bool:
    other_memberships = db.execute(
        "SELECT COUNT(*) AS total FROM memberships WHERE user_id = ? AND is_active = 1",
        (user_id,),
    ).fetchone()["total"]
    return other_memberships == 0 and not user_has_history(db, user_id)


def delete_user_record(db, user_id: int) -> None:
    notification_ids = [
        row["id"]
        for row in db.execute("SELECT id FROM signup_notifications WHERE new_user_id = ?", (user_id,)).fetchall()
    ]
    if notification_ids:
        db.executemany(
            "DELETE FROM signup_notification_reads WHERE notification_id = ?",
            [(notification_id,) for notification_id in notification_ids],
        )
    db.execute("DELETE FROM signup_notification_reads WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM signup_notifications WHERE new_user_id = ?", (user_id,))
    db.execute("DELETE FROM user_achievements WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM memberships WHERE user_id = ?", (user_id,))
    db.execute("DELETE FROM users WHERE id = ?", (user_id,))


def get_user_groups(db, user_id: int):
    return db.execute(
        """
        SELECT g.*, m.role
        FROM memberships m
        JOIN groups_workspace g ON g.id = m.group_id
        WHERE m.user_id = ? AND m.is_active = 1
        ORDER BY lower(g.name)
        """,
        (user_id,),
    ).fetchall()


def get_group_members(db, group_id: int):
    return db.execute(
        """
        SELECT u.id, u.name, u.email, u.avatar_color, u.avatar_icon, u.selected_title,
               u.is_placeholder, u.is_guest, m.is_retired, m.role, m.created_at
        FROM memberships m
        JOIN users u ON u.id = m.user_id
        WHERE m.group_id = ? AND m.is_active = 1
        ORDER BY lower(u.name)
        """,
        (group_id,),
    ).fetchall()


def get_match_eligible_group_members(db, group_id: int):
    return [member for member in get_group_members(db, group_id) if not member["is_retired"]]


def get_group_member_profile(db, group_id: int, user_id: int):
    return db.execute(
        """
        SELECT u.id, u.name, u.bio, u.favorite_opening, u.avatar_color, u.avatar_icon,
               u.selected_title, u.tagline, u.is_placeholder, u.is_guest, m.is_retired, m.role, m.created_at AS joined_at
        FROM memberships m
        JOIN users u ON u.id = m.user_id
        WHERE m.group_id = ? AND m.user_id = ? AND m.is_active = 1
        """,
        (group_id, user_id),
    ).fetchone()


def get_rivals(db, group_id: int, user_id: int) -> dict:
    """Who this player beats most, loses to most and plays most, in 1v1 games."""
    rows = db.execute(
        """
        SELECT u.id, u.name, u.avatar_color, u.avatar_icon,
               COUNT(*) AS games,
               SUM(CASE WHEN m.result != 'draw' AND (m.result = 'white') = (m.white_user_id = ?) THEN 1 ELSE 0 END) AS wins,
               SUM(CASE WHEN m.result != 'draw' AND (m.result = 'white') != (m.white_user_id = ?) THEN 1 ELSE 0 END) AS losses
        FROM matches m
        JOIN users u ON u.id = CASE WHEN m.white_user_id = ? THEN m.black_user_id ELSE m.white_user_id END
        WHERE m.group_id = ? AND m.game_type = 'standard' AND m.deleted_at IS NULL AND m.confirmation_status = 'confirmed'
          AND (m.white_user_id = ? OR m.black_user_id = ?)
        GROUP BY u.id
        ORDER BY games DESC, lower(u.name)
        """,
        (user_id, user_id, user_id, group_id, user_id, user_id),
    ).fetchall()
    prey = max(rows, key=lambda row: (row["wins"] - row["losses"], row["wins"]), default=None)
    nemesis = max(rows, key=lambda row: (row["losses"] - row["wins"], row["losses"]), default=None)
    return {
        "prey": prey if prey and prey["wins"] > prey["losses"] else None,
        "nemesis": nemesis if nemesis and nemesis["losses"] > nemesis["wins"] else None,
        "regular": rows[0] if rows else None,
    }
