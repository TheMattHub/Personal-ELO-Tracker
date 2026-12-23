from __future__ import annotations

import json
import re
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from flask import current_app, url_for

from .presentation import tr

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def email_looks_valid(email: str) -> bool:
    return bool(EMAIL_PATTERN.match(email.strip()))


def placeholder_name_from_email(email: str) -> str:
    local_part = email.split("@", 1)[0]
    pieces = [piece for piece in re.split(r"[._+-]+", local_part) if piece]
    if not pieces:
        return email
    return " ".join(piece[:1].upper() + piece[1:] for piece in pieces[:3])


def send_app_email(recipient: str, subject: str, body: str, reply_to: str | None = None) -> str:
    if not recipient:
        return "skipped"
    smtp_host = current_app.config.get("SMTP_HOST", "").strip()
    sender = current_app.config.get("MAIL_SENDER", "").strip()
    if smtp_host and sender:
        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        if reply_to:
            message["Reply-To"] = reply_to
        message.set_content(body)
        try:
            with smtplib.SMTP(smtp_host, current_app.config.get("SMTP_PORT", 587), timeout=10) as smtp:
                if current_app.config.get("SMTP_USE_TLS", True):
                    smtp.starttls()
                username = current_app.config.get("SMTP_USERNAME", "").strip()
                password = current_app.config.get("SMTP_PASSWORD", "")
                if username:
                    smtp.login(username, password)
                smtp.send_message(message)
            return "sent"
        except OSError:
            pass
    if current_app.config["HOSTED"]:
        return "skipped"
    outbox_path = Path(current_app.config["MAIL_OUTBOX"])
    outbox_path.parent.mkdir(parents=True, exist_ok=True)
    with outbox_path.open("a", encoding="utf-8") as outbox:
        outbox.write(
            json.dumps(
                {
                    "to": recipient,
                    "subject": subject,
                    "body": body,
                    "reply_to": reply_to,
                    "sent_at": datetime.now(timezone.utc).isoformat(),
                },
                ensure_ascii=False,
            )
        )
        outbox.write("\n")
    return "logged"


def send_group_removal_email(
    member_name: str,
    member_email: str,
    group_name: str,
    removed_by_name: str,
    removed_by_email: str,
) -> str:
    subject = tr("Removed from {group_name}", group_name=group_name)
    body = tr(
        "Hello {member_name},\n\nYou have been removed from the group \"{group_name}\" in Lunchbreak ELO by {removed_by_name} ({removed_by_email}).\nIf you think this was a mistake, reply to this email or contact that person directly.\n",
        member_name=member_name,
        group_name=group_name,
        removed_by_name=removed_by_name,
        removed_by_email=removed_by_email,
    )
    return send_app_email(member_email, subject, body, reply_to=removed_by_email or None)


def send_account_deletion_email(
    member_name: str,
    member_email: str,
    removed_by_name: str,
    removed_by_email: str,
) -> str:
    subject = tr("Account deleted")
    body = tr(
        "Hello {member_name},\n\nYour Lunchbreak ELO account has been deleted by {removed_by_name} ({removed_by_email}).\nIf you think this was a mistake, reply to this email or contact that person directly.\n",
        member_name=member_name,
        removed_by_name=removed_by_name,
        removed_by_email=removed_by_email,
    )
    return send_app_email(member_email, subject, body, reply_to=removed_by_email or None)


def send_placeholder_invite_email(
    member_email: str,
    member_name: str,
    group_name: str,
    invite_url: str,
    invited_by_name: str,
    invited_by_email: str,
) -> str:
    subject = tr("You have been invited to {group_name}", group_name=group_name)
    body = tr(
        "Hello {member_name},\n\n{invited_by_name} ({invited_by_email}) logged a match for you in \"{group_name}\" using this email address.\nA temporary placeholder account has been created for you. Register with this same email to claim your games, ratings, and coffees.\n\nUse this invite link to open the app:\n{invite_url}\n",
        member_name=member_name,
        invited_by_name=invited_by_name,
        invited_by_email=invited_by_email,
        group_name=group_name,
        invite_url=invite_url,
    )
    return send_app_email(member_email, subject, body, reply_to=invited_by_email or None)


def default_challenge_message(challenger_name: str, opponent_name: str) -> str:
    return tr(
        "{challenger_name} has thrown down a chess gauntlet for {opponent_name}. The pieces are warming up, the kings are nervous, and at least one pawn has already packed a tiny suitcase.",
        challenger_name=challenger_name,
        opponent_name=opponent_name,
    )


def send_challenge_email(group, challenger, opponent, message: str) -> str:
    subject = tr("Chess challenge from {challenger_name}", challenger_name=challenger["name"])
    challenge_url = url_for("group_challenges", slug=group["slug"], _external=True)
    body = tr(
        "Hello {opponent_name},\n\n{challenger_name} challenged you in \"{group_name}\".\n\nMessage:\n{message}\n\nOpen the challenge board here:\n{challenge_url}\n\nMay your blunders be instructive, your forks be legal, and your king avoid unnecessary cardio.\n",
        opponent_name=opponent["name"],
        challenger_name=challenger["name"],
        group_name=group["name"],
        message=message,
        challenge_url=challenge_url,
    )
    return send_app_email(opponent["email"], subject, body, reply_to=challenger["email"] or None)
