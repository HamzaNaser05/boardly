"""Tests for the content of the emails: verification (FR-AUTH-08), invitation (FR-COL-03)."""

from datetime import UTC, datetime, timedelta

from app.core.email_templates import (
    APP_NAME,
    EmailContent,
    format_moment,
    invitation_email,
    verification_email,
)

SENT_AT = datetime(2026, 12, 19, 17, 55, 41, tzinfo=UTC)
EXPIRES_AT = SENT_AT + timedelta(hours=24)
LINK = "http://localhost:5173/verify-email?token=abc123"


def make_email(name: str = "Hamza", to_email: str = "hamza@example.com", link: str = LINK):  # type: ignore[no-untyped-def]
    return verification_email(
        name=name, to_email=to_email, link=link, sent_at=SENT_AT, expires_at=EXPIRES_AT
    )


def test_a_moment_is_written_with_month_day_year_time_and_utc() -> None:
    assert format_moment(SENT_AT) == "Dec 19, 2026, 5:55 PM UTC"


def test_a_moment_has_no_leading_zero_on_the_day_or_hour() -> None:
    moment = datetime(2026, 1, 5, 9, 7, tzinfo=UTC)

    assert format_moment(moment) == "Jan 5, 2026, 9:07 AM UTC"


def test_midnight_and_noon() -> None:
    assert format_moment(datetime(2026, 3, 1, 0, 30, tzinfo=UTC)) == "Mar 1, 2026, 12:30 AM UTC"
    assert format_moment(datetime(2026, 3, 1, 12, 0, tzinfo=UTC)) == "Mar 1, 2026, 12:00 PM UTC"


def test_the_email_names_the_app_and_has_a_subject() -> None:
    email = make_email()

    assert email.subject == f"Verify your {APP_NAME} account"
    assert APP_NAME in email.text
    assert APP_NAME in email.html


def test_both_versions_have_the_link_the_dates_and_the_name() -> None:
    email = make_email()

    for version in (email.text, email.html):
        assert LINK in version
        assert "Dec 19, 2026, 5:55 PM UTC" in version  # sent
        assert "Dec 20, 2026, 5:55 PM UTC" in version  # expires, 24 hours later
        assert "Hamza" in version


def test_the_html_is_a_complete_page_with_a_button() -> None:
    html = make_email().html

    assert html.startswith("<!DOCTYPE html>")
    assert f'href="{LINK}"' in html
    assert "Verify my email" in html


def test_the_html_loads_nothing_from_the_internet() -> None:
    # Mail apps often block images and scripts; the email must look right without them.
    html = make_email().html

    assert "<img" not in html
    assert "<script" not in html
    assert "src=" not in html


def test_user_text_cannot_become_html() -> None:
    email = make_email(name='<script>alert("hi")</script>', to_email="a<b>@example.com")

    assert "<script>alert" not in email.html
    assert "&lt;script&gt;alert(&quot;hi&quot;)&lt;/script&gt;" in email.html
    assert "a<b>@example.com" not in email.html
    # The text version is plain text: nothing to escape, and nothing is interpreted.
    assert '<script>alert("hi")</script>' in email.text


def test_a_link_with_special_characters_cannot_break_out_of_the_attribute() -> None:
    email = make_email(link='http://x/verify-email?token=a"onmouseover="evil')

    assert 'token=a"onmouseover' not in email.html
    assert "token=a&quot;onmouseover=&quot;evil" in email.html


# --- The invitation email (FR-COL-03) ---

INVITATION_LINK = "http://localhost:5173/accept-invitation?token=abc123"


def make_invitation(inviter_name: str = "Hamza", board_title: str = "Roadmap") -> EmailContent:
    return invitation_email(
        inviter_name=inviter_name,
        to_email="sara@example.com",
        board_title=board_title,
        role="Editor",
        link=INVITATION_LINK,
        sent_at=SENT_AT,
        expires_at=SENT_AT + timedelta(days=7),
    )


def test_both_versions_of_an_invitation_show_everything_the_reader_needs() -> None:
    email = make_invitation()

    assert email.subject == f"Hamza invited you to Roadmap on {APP_NAME}"
    for version in (email.text, email.html):
        for expected in (
            "Hamza",
            "sara@example.com",
            "Roadmap",
            "Editor",
            "Dec 19, 2026, 5:55 PM UTC",  # sent
            "Dec 26, 2026, 5:55 PM UTC",  # expires
            "valid for 7 days",
            INVITATION_LINK,
        ):
            assert expected in version


def test_a_board_title_or_a_name_cannot_become_html() -> None:
    email = make_invitation(inviter_name="<b>Eve</b>", board_title="<img src=x>")

    assert "<b>Eve" not in email.html
    assert "<img" not in email.html
    assert "&lt;img src=x&gt;" in email.html


def test_a_line_break_in_the_title_does_not_break_the_subject() -> None:
    # Python refuses to build an email whose subject has a line break.
    email = make_invitation(board_title="Road\r\nmap")

    assert email.subject == f"Hamza invited you to Road map on {APP_NAME}"
