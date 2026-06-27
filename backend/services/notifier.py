import smtplib
from datetime import date, timedelta
from email.message import EmailMessage

from backend.config import settings
from backend.database import SessionLocal
from backend.models import Task


def check_and_notify() -> None:
    if not settings.notifications_enabled:
        return

    db = SessionLocal()
    try:
        cutoff = date.today() + timedelta(days=settings.notify_days_ahead)
        due_soon = (
            db.query(Task)
            .filter(Task.due_date <= cutoff, Task.due_date >= date.today(), Task.status != "done")
            .all()
        )
        if not due_soon:
            return
        _send_email(due_soon)
    finally:
        db.close()


def _send_email(tasks: list[Task]) -> None:
    lines = [f"Tasks due within {settings.notify_days_ahead} days:\n"]
    for task in tasks:
        lines.append(f"  • [{task.due_date}] {task.title} ({task.status})")

    msg = EmailMessage()
    msg["Subject"] = f"Juvignac — {len(tasks)} task(s) due soon"
    msg["From"] = settings.smtp_username
    msg["To"] = settings.notify_recipient_email
    msg.set_content("\n".join(lines))

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(msg)
