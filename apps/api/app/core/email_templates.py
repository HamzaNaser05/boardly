# The HTML below needs long lines (inline styles), so this file skips the line-length rule.
# ruff: noqa: E501
"""The content of the emails we send: a plain-text version and an HTML version.

Every email carries both. Mail apps show the HTML version; the text version is the
fallback for apps that cannot show HTML.

The HTML follows the usual rules for email, which are different from web pages:
- a table for the layout and only inline `style="..."`: many mail apps ignore a
  <style> block and modern CSS layout,
- no images from the internet: mail apps often block them, so the logo is plain text,
- every piece of user text goes through html.escape(), so a name like "<b>Hi</b>"
  shows up as text and can never become HTML.
"""

from dataclasses import dataclass
from datetime import datetime
from html import escape

APP_NAME = "Boardly"

# Colours, so the whole email can be restyled in one place.
BRAND_COLOR = "#2563eb"
PAGE_BACKGROUND = "#f1f5f9"
CARD_BACKGROUND = "#ffffff"
TEXT_COLOR = "#1e293b"
MUTED_COLOR = "#64748b"
INFO_BACKGROUND = "#f8fafc"
BORDER_COLOR = "#e2e8f0"

FONT = "-apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


@dataclass(frozen=True)
class EmailContent:
    subject: str
    text: str
    html: str


def format_moment(moment: datetime) -> str:
    """Write a moment like "Dec 19, 2026, 5:55 PM UTC" (the same for every reader).

    The time zone is always UTC for now. The user's own time zone is a setting that
    comes with the settings feature.
    """
    time_of_day = moment.strftime("%I:%M %p").lstrip("0")
    return f"{moment:%b} {moment.day}, {moment.year}, {time_of_day} UTC"


def _html_page(
    *,
    title: str,
    preheader: str,
    heading: str,
    greeting: str,
    message: str,
    button: str,
    link: str,
    facts: list[tuple[str, str]],
    link_note: str,
    reason: str,
    ignore_note: str,
) -> str:
    """The HTML version of an email: the same design for every email we send.

    Pass plain text. This function escapes every value, so an email cannot forget to.
    `facts` are the lines in the grey box, e.g. ("Sent", "Dec 19, 2026, 5:55 PM UTC").
    """
    safe_link = escape(link)
    fact_lines = "\n                  ".join(
        f"<strong>{escape(label)}:</strong> {escape(value)}<br>" for label, value in facts
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
</head>
<body style="margin:0;padding:0;background-color:{PAGE_BACKGROUND};">
<!-- The preview line some mail apps show next to the subject. Not visible in the email. -->
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:{PAGE_BACKGROUND};">{escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{PAGE_BACKGROUND};">
  <tr>
    <td align="center" style="padding:32px 16px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;">
        <tr>
          <td style="padding:0 0 20px 4px;font-family:{FONT};">
            <table role="presentation" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td width="36" height="36" align="center" valign="middle" style="background-color:{BRAND_COLOR};border-radius:8px;color:#ffffff;font-family:{FONT};font-size:20px;font-weight:700;">B</td>
                <td style="padding-left:10px;font-family:{FONT};font-size:22px;font-weight:700;color:{TEXT_COLOR};">{APP_NAME}</td>
              </tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="background-color:{CARD_BACKGROUND};border:1px solid {BORDER_COLOR};border-radius:12px;padding:36px 32px;font-family:{FONT};color:{TEXT_COLOR};">
            <h1 style="margin:0 0 16px 0;font-size:24px;line-height:1.3;color:{TEXT_COLOR};">{escape(heading)}</h1>
            <p style="margin:0 0 12px 0;font-size:16px;line-height:1.6;">{escape(greeting)}</p>
            <p style="margin:0 0 28px 0;font-size:16px;line-height:1.6;">{escape(message)}</p>
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 28px 0;">
              <tr>
                <td align="center" style="background-color:{BRAND_COLOR};border-radius:8px;">
                  <a href="{safe_link}" style="display:inline-block;padding:14px 28px;font-family:{FONT};font-size:16px;font-weight:600;color:#ffffff;text-decoration:none;">{escape(button)}</a>
                </td>
              </tr>
            </table>
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:0 0 28px 0;background-color:{INFO_BACKGROUND};border:1px solid {BORDER_COLOR};border-radius:8px;">
              <tr>
                <td style="padding:14px 16px;font-family:{FONT};font-size:14px;line-height:1.7;color:{TEXT_COLOR};">
                  {fact_lines}
                  <span style="color:{MUTED_COLOR};">{escape(link_note)}</span>
                </td>
              </tr>
            </table>
            <p style="margin:0 0 6px 0;font-size:13px;line-height:1.5;color:{MUTED_COLOR};">If the button does not work, copy this link into your browser:</p>
            <p style="margin:0;font-size:13px;line-height:1.5;word-break:break-all;"><a href="{safe_link}" style="color:{BRAND_COLOR};">{safe_link}</a></p>
          </td>
        </tr>
        <tr>
          <td style="padding:20px 8px 0 8px;font-family:{FONT};font-size:12px;line-height:1.6;color:{MUTED_COLOR};text-align:center;">
            {escape(reason)}<br>
            {escape(ignore_note)}
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>
</body>
</html>
"""


def verification_email(
    *, name: str, to_email: str, link: str, sent_at: datetime, expires_at: datetime
) -> EmailContent:
    """The email with the link that verifies an account (FR-AUTH-08)."""
    subject = f"Verify your {APP_NAME} account"
    sent = format_moment(sent_at)
    expires = format_moment(expires_at)

    text = f"""Hi {name},

Welcome to {APP_NAME}! Please confirm your email address to verify your account.

Open this link to verify:
{link}

Sent:    {sent}
Expires: {expires} (the link works once)

If you did not create a {APP_NAME} account, you can safely ignore this email.

-- The {APP_NAME} team
"""

    html = _html_page(
        title=subject,
        preheader=f"Confirm your email address. The link expires on {expires}.",
        heading="Verify your email address",
        greeting=f"Hi {name},",
        message=f"Welcome to {APP_NAME}! Please confirm your email address to verify your account.",
        button="Verify my email",
        link=link,
        facts=[("Sent", sent), ("Expires", expires)],
        link_note="The link works once.",
        reason=f"You received this email because an account was created on {APP_NAME} with {to_email}.",
        ignore_note="If this was not you, you can safely ignore this email.",
    )
    return EmailContent(subject=subject, text=text, html=html)


def invitation_email(
    *,
    inviter_name: str,
    to_email: str,
    board_title: str,
    role: str,
    link: str,
    sent_at: datetime,
    expires_at: datetime,
) -> EmailContent:
    """The email that invites someone to a board (FR-COL-03).

    `role` is the name to show, e.g. "Editor". There is no name in the greeting: the person
    may not have an account yet.
    """
    # A subject must be one line. A title or a name can hold a line break, so join the words.
    subject = " ".join(f"{inviter_name} invited you to {board_title} on {APP_NAME}".split())
    sent = format_moment(sent_at)
    expires = format_moment(expires_at)
    valid_for = f"{(expires_at - sent_at).days} days"
    message = f'{inviter_name} invited you to the board "{board_title}" on {APP_NAME}.'
    # FR-COL-05: only a verified account with this email address can accept.
    link_note = f"The link works once, for a verified account with the email {to_email}."

    text = f"""Hi,

{message}

Open this link to answer:
{link}

Invited by: {inviter_name}
For:        {to_email}
Board:      {board_title}
Role:       {role}
Sent:       {sent}
Expires:    {expires} (valid for {valid_for})

{link_note}

If you do not know {inviter_name}, you can safely ignore this email.

-- The {APP_NAME} team
"""

    html = _html_page(
        title=subject,
        preheader=f"Your role: {role}. The invitation expires on {expires}.",
        heading="You are invited to a board",
        greeting="Hi,",
        message=message,
        button="View invitation",
        link=link,
        facts=[
            ("Invited by", inviter_name),
            ("For", to_email),
            ("Board", board_title),
            ("Role", role),
            ("Sent", sent),
            ("Expires", f"{expires} (valid for {valid_for})"),
        ],
        link_note=link_note,
        reason=f"You received this email because {inviter_name} invited {to_email} to a board on {APP_NAME}.",
        ignore_note=f"If you do not know {inviter_name}, you can safely ignore this email.",
    )
    return EmailContent(subject=subject, text=text, html=html)
