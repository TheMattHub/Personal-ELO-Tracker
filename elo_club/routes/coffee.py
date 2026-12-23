from __future__ import annotations

from flask import flash, g, redirect, render_template, request, url_for

from ..access import group_membership_or_404, login_required
from ..db import get_db
from ..definitions import TREAT_UNIT_VALUES, coffee_achievement_keys
from ..presentation import tr, treat_breakdown, treat_label
from ..routing import Routes
from ..security import is_group_admin
from ..services.achievements import (
    evaluate_group_achievements,
    get_group_achievement_icons_by_user,
)
from ..services.coffee import optimize_group_coffee_debts
from ..services.members import get_group_members

routes = Routes()


def can_settle(group, debt) -> bool:
    return is_group_admin(group) or g.user["id"] in {debt["debtor_user_id"], debt["creditor_user_id"]}


def group_debts_by_pair(group, open_items) -> list[dict]:
    """One entry per "A owes B", the user's own first, then the biggest."""
    pairs: dict[tuple[int, int], dict] = {}
    for item in open_items:
        pair = pairs.setdefault(
            (item["debtor_user_id"], item["creditor_user_id"]),
            {
                "is_mine": g.user["id"] in {item["debtor_user_id"], item["creditor_user_id"]},
                "can_settle": can_settle(group, item),
                "total": 0,
                "debts": [],
            },
        )
        pair["total"] += item["amount"]
        pair["debts"].append(item)
    for pair in pairs.values():
        pair["breakdown"] = treat_breakdown(pair["total"])
        pair["label"] = treat_label(pair["total"])
    return sorted(pairs.values(), key=lambda pair: (not pair["is_mine"], -pair["total"]))


@routes.route("/groups/<slug>/coffee", methods=("GET", "POST"))
@login_required
def group_coffee(slug: str):
    group = group_membership_or_404(slug)
    db = get_db()
    members = get_group_members(db, group["id"])
    member_ids = {member["id"] for member in members}

    if request.method == "POST":
        action = request.form["action"]
        if action == "add":
            debtor_user_id = int(request.form["debtor_user_id"])
            creditor_user_id = int(request.form["creditor_user_id"])
            raw_amount = request.form.get("amount", "").strip()
            unit = request.form.get("unit", "coffee").strip()
            unit_count = max(1, int(request.form.get("unit_count", 1) or 1))
            amount = int(raw_amount) if raw_amount else unit_count * TREAT_UNIT_VALUES.get(unit, 1)
            amount = min(max(1, amount), 1000)
            if debtor_user_id in member_ids and creditor_user_id in member_ids and debtor_user_id != creditor_user_id:
                db.execute(
                    """
                    INSERT INTO coffee_ledger
                    (group_id, debtor_user_id, creditor_user_id, amount, reason, entry_type, created_by)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        group["id"],
                        debtor_user_id,
                        creditor_user_id,
                        amount,
                        request.form.get("reason", "").strip()[:200],
                        "manual",
                        g.user["id"],
                    ),
                )
                evaluate_group_achievements(db, group["id"], mark_seen=False)
                db.commit()
                flash(tr("Coffee debt recorded."), "success")
            else:
                flash(tr("Pick two different players from this group."), "danger")
        elif action == "optimize":
            if group["membership_role"] not in {"owner", "admin"}:
                flash(tr("Only admins can optimize coffee debts."), "danger")
                return redirect(url_for("group_coffee", slug=slug))
            if optimize_group_coffee_debts(db, group["id"]):
                evaluate_group_achievements(db, group["id"], mark_seen=False)
                db.commit()
                flash(tr("Coffee debts optimized."), "success")
            else:
                flash(tr("No coffee debts needed optimization."), "info")
        elif action == "settle":
            # One pair's debts can be paid in one go, so the form may send several ids.
            ledger_ids = set(request.form.getlist("ledger_id", type=int))
            debts = [
                row
                for row in db.execute(
                    "SELECT * FROM coffee_ledger WHERE group_id = ? AND is_settled = 0", (group["id"],)
                ).fetchall()
                if row["id"] in ledger_ids
            ]
            if not debts or not all(can_settle(group, debt) for debt in debts):
                flash(tr("Only the two players or an admin can settle this debt."), "danger")
                return redirect(url_for("group_coffee", slug=slug))
            db.executemany(
                "UPDATE coffee_ledger SET is_settled = 1, settled_at = CURRENT_TIMESTAMP WHERE id = ?",
                [(debt["id"],) for debt in debts],
            )
            evaluate_group_achievements(db, group["id"], mark_seen=False)
            db.commit()
            flash(tr("Coffee debt settled."), "success")
        return redirect(url_for("group_coffee", slug=slug))

    open_items = db.execute(
        """
        SELECT c.*,
               debtor.name AS debtor_name, debtor.avatar_color AS debtor_avatar_color, debtor.avatar_icon AS debtor_avatar_icon,
               creditor.name AS creditor_name, creditor.avatar_color AS creditor_avatar_color, creditor.avatar_icon AS creditor_avatar_icon
        FROM coffee_ledger c
        JOIN users debtor ON debtor.id = c.debtor_user_id
        JOIN users creditor ON creditor.id = c.creditor_user_id
        WHERE c.group_id = ? AND c.is_settled = 0
        ORDER BY c.created_at DESC
        """,
        (group["id"],),
    ).fetchall()
    balances = db.execute(
        """
        SELECT u.id, u.name, u.avatar_color, u.avatar_icon,
               SUM(CASE WHEN c.creditor_user_id = u.id AND c.is_settled = 0 THEN c.amount ELSE 0 END) -
               SUM(CASE WHEN c.debtor_user_id = u.id AND c.is_settled = 0 THEN c.amount ELSE 0 END) AS net_coffees
        FROM memberships m
        JOIN users u ON u.id = m.user_id
        LEFT JOIN coffee_ledger c ON c.group_id = m.group_id
        WHERE m.group_id = ? AND m.is_active = 1
        GROUP BY u.id, u.name
        ORDER BY net_coffees DESC, lower(u.name)
        """,
        (group["id"],),
    ).fetchall()
    open_items = [
        {
            **dict(item),
            "amount_breakdown": treat_breakdown(item["amount"]),
            "amount_label": treat_label(item["amount"]),
        }
        for item in open_items
    ]
    balances = [
        {
            **dict(row),
            "net_coffees": int(row["net_coffees"] or 0),
            "net_breakdown": treat_breakdown(abs(int(row["net_coffees"] or 0))),
            "net_label": treat_label(abs(int(row["net_coffees"] or 0))),
        }
        for row in balances
    ]
    coffee_achievement_icons = get_group_achievement_icons_by_user(db, group["id"], coffee_achievement_keys)
    for row in balances:
        row["achievement_icons"] = coffee_achievement_icons.get(row["id"], [])
    total_outstanding = sum(item["amount"] for item in open_items)
    top_creditor = next((row for row in balances if row["net_coffees"] > 0), None)
    top_debtor = next((row for row in reversed(balances) if row["net_coffees"] < 0), None)
    coffee_summary = {
        "total_open_items": len(open_items),
        "total_outstanding": total_outstanding,
        "total_outstanding_label": treat_label(total_outstanding),
        "top_creditor": top_creditor,
        "top_debtor": top_debtor,
    }
    return render_template(
        "groups/coffee.html",
        group=group,
        members=members,
        debt_pairs=group_debts_by_pair(group, open_items),
        balances=balances,
        coffee_summary=coffee_summary,
        treat_units=TREAT_UNIT_VALUES,
        eligible_members=[member for member in members if not member["is_former_employee"]],
    )
