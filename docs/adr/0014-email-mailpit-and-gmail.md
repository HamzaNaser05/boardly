# ADR 0014: Send email over SMTP, Mailpit by default and Gmail when configured

- Status: Accepted
- Date: 2026-12-16

## Context

Boardly sends verification emails (FR-AUTH-08) and board invitations (FR-COL-03). These must be able to reach real inboxes. The app runs locally for now (ADR 0011), so AWS SES is not available. Without their own domain, email services like Brevo, Resend, Mailgun and SES either send only to approved addresses or often land in spam. A test with a Gmail App Password delivered to a real inbox.

Not everyone who runs the app has a Gmail password: automated tests on GitHub (CI), and a mentor or reviewer who clones the repo.

## Decision

The API sends all email over SMTP. Six settings in `.env` decide where it goes: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `MAIL_FROM`. When the API itself runs in Docker, `DOCKER_SMTP_HOST` is used instead of `SMTP_HOST`, because Mailpit has another address there (ADR 0017).

- **Mailpit (default).** A local container that catches every email and shows it at http://localhost:8025. Used for coding, automated tests, CI and anyone who clones the repo. `.env.example` uses these values.
- **Gmail (when configured).** `smtp.gmail.com`, port 587, with TLS and a Gmail App Password in `.env`. The API checks the server's certificate before it sends the password, so a fake Gmail cannot read it. Used for demos and inviting real people.
- **Later, on AWS:** the same settings are set in AWS, with the password in Secrets Manager. Switching to SES is possible if a domain is bought; it is only new setting values.

## Consequences

The code has one email path and never knows which server it uses. A fresh clone works with no password (NFR-OPS-01), and tests never send real emails. The Gmail App Password lives only in a git-ignored `.env`. Gmail allows about 500 emails a day and sends from the owner's Gmail address, which is fine for a capstone but not for a real product.
