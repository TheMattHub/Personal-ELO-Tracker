from __future__ import annotations

from collections import defaultdict

from flask import g

from ..presentation import match_side_player_ids, tr


def sync_match_coffee_debts(db, group_id: int, match_id: int) -> None:
    """Make the ledger match the result. Debts that still fit stay as they are, paid ones included."""
    wanted = match_coffee_debts(db, group_id, match_id)
    existing = db.execute(
        "SELECT debtor_user_id, creditor_user_id FROM coffee_ledger WHERE group_id = ? AND source_match_id = ?",
        (group_id, match_id),
    ).fetchall()
    if sorted((row["debtor_user_id"], row["creditor_user_id"]) for row in existing) == sorted(row[1:3] for row in wanted):
        return
    db.execute(
        "DELETE FROM coffee_ledger WHERE group_id = ? AND source_match_id = ?",
        (group_id, match_id),
    )
    db.executemany(
        """
        INSERT INTO coffee_ledger
        (group_id, debtor_user_id, creditor_user_id, amount, reason, entry_type, source_match_id, created_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        wanted,
    )


def match_coffee_debts(db, group_id: int, match_id: int) -> list[tuple]:
    match_row = db.execute(
        """
        SELECT *
        FROM matches
        WHERE id = ? AND group_id = ? AND deleted_at IS NULL AND confirmation_status = 'confirmed'
        """,
        (match_id, group_id),
    ).fetchone()
    if match_row is None or match_row["result"] == "draw":
        return []

    winner_side = "white" if match_row["result"] == "white" else "black"
    loser_side = "black" if winner_side == "white" else "white"
    creditor_ids = match_side_player_ids(match_row, winner_side)
    debtor_ids = match_side_player_ids(match_row, loser_side)
    if len(creditor_ids) != len(debtor_ids):
        return []

    reason = tr("Match result coffee")
    return [
        (group_id, debtor_user_id, creditor_user_id, 1, reason, "match_auto", match_id, match_row["confirmed_by"] or match_row["reported_by"])
        for debtor_user_id, creditor_user_id in zip(debtor_ids, creditor_ids)
    ]


def optimize_group_coffee_debts(db, group_id: int) -> bool:
    open_rows = db.execute(
        """
        SELECT id, debtor_user_id, creditor_user_id, amount
        FROM coffee_ledger
        WHERE group_id = ? AND is_settled = 0
        ORDER BY id
        """,
        (group_id,),
    ).fetchall()
    if not open_rows:
        return False

    original_edges = defaultdict(int)
    balances = defaultdict(int)
    for row in open_rows:
        original_edges[(row["debtor_user_id"], row["creditor_user_id"])] += row["amount"]
        balances[row["debtor_user_id"]] -= row["amount"]
        balances[row["creditor_user_id"]] += row["amount"]

    debtors = [[user_id, -amount] for user_id, amount in balances.items() if amount < 0]
    creditors = [[user_id, amount] for user_id, amount in balances.items() if amount > 0]
    optimized_rows = []
    debtor_index = 0
    creditor_index = 0
    while debtor_index < len(debtors) and creditor_index < len(creditors):
        debtor_user_id, debt_amount = debtors[debtor_index]
        creditor_user_id, credit_amount = creditors[creditor_index]
        transfer_amount = min(debt_amount, credit_amount)
        optimized_rows.append((debtor_user_id, creditor_user_id, transfer_amount))
        debtors[debtor_index][1] -= transfer_amount
        creditors[creditor_index][1] -= transfer_amount
        if debtors[debtor_index][1] == 0:
            debtor_index += 1
        if creditors[creditor_index][1] == 0:
            creditor_index += 1

    optimized_edges = defaultdict(int)
    for debtor_user_id, creditor_user_id, amount in optimized_rows:
        optimized_edges[(debtor_user_id, creditor_user_id)] += amount

    if dict(original_edges) == dict(optimized_edges):
        return False

    db.executemany(
        """
        UPDATE coffee_ledger
        SET is_settled = 1, settled_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        [(row["id"],) for row in open_rows],
    )
    if optimized_rows:
        db.executemany(
            """
            INSERT INTO coffee_ledger
            (group_id, debtor_user_id, creditor_user_id, amount, reason, entry_type, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (group_id, debtor_user_id, creditor_user_id, amount, tr("Optimized from open balances"), "optimization", g.user["id"])
                for debtor_user_id, creditor_user_id, amount in optimized_rows
            ],
        )
    return True
