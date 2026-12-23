"""Sending email over SMTP (ADR 0014).

The code never knows which mail server it talks to: the SMTP_* settings decide.
By default that is Mailpit, which catches every email on your computer (read them at
http://localhost:8025). With a Gmail App Password in .env, the email reaches a real inbox.
"""

import smtplib
import ssl
from email.message import EmailMessage

from anyio import to_thread

from app.core.config import get_settings

# Without a limit, a mail server that does not answer would keep the request waiting forever.
SMTP_TIMEOUT_SECONDS = 10


class EmailSendError(Exception):
    """The email could not be sent: the server is unreachable or refused it."""


def _send(message: EmailMessage) -> None:
    settings = get_settings()
    try:
        with smtplib.SMTP(
            settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_SECONDS
        ) as smtp:
            if settings.smtp_use_tls:
                # Switch the connection to encrypted before sending the password (Gmail).
                # The context also checks the certificate, so we know it is really Gmail.
                # Python does not check it by default, and somebody on the same network could
                # then pretend to be Gmail and read the password.
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        # OSError: server unreachable or timed out. SMTPException: server said no.
        raise EmailSendError("Could not send the email.") from error


async def send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
    """Send an email. Raises EmailSendError if it cannot be sent.

    `text` is the plain-text version. With `html` the email carries both versions:
    mail apps show the HTML, and fall back to the text if they cannot.

    smtplib waits for the server, so it runs in a separate thread. Run directly, it
    would freeze the whole API while it waits (the same reason as password hashing).
    """
    message = EmailMessage()
    message["From"] = get_settings().mail_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    if html is not None:
        message.add_alternative(html, subtype="html")
    await to_thread.run_sync(_send, message)
