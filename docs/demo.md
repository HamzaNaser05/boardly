# Demo

A tour of Boardly in about 10 minutes, with two people in two browsers.

## Before you start

```bash
cp .env.example .env                             # first time only
docker compose --profile app up -d --build       # start everything
```

- The app: http://localhost:8080
- The emails: http://localhost:8025 (Mailpit)
- Use two different browsers, or one normal and one private window. Two normal windows of one browser share the same log-in.
- At most 5 sign-ups and 5 log-ins per minute work, because of the rate limits.

## The tour

| | Do this | What it shows |
|---|---|---|
| 1 | Sign up as the first person. Open Settings, press "Verify account" and open the link in the email. | Accounts, email verification |
| 2 | Create a board with the lists "To do" and "Done", and two cards. Open a card and add a due date and a comment. | Boards, lists, cards, comments |
| 3 | Drag a card to "Done". | The card moves at once, before the server answers |
| 4 | Press "Share" and invite a second email address as Viewer. In the second browser, open the link from the email, sign up, verify and accept. | Invitations by email |
| 5 | Show the board in both browsers: the second person has no buttons to change it. Then make them an Editor in the members window. | The buttons appear at once |
| 6 | Drag a card in one browser and watch the other. | Live updates |
| 7 | Stop one of the two API containers (below) and move another card. | The browsers connect to the other container by themselves |
| 8 | Make the first person a Super Admin (below), reload the page and open "Admin". | Users, permission groups, all boards and the activity log |

For step 7. The second command starts the container again:

```bash
docker stop boardly-api-1
docker start boardly-api-1
```

To see that both containers answer calls:

```bash
docker compose --profile app logs --tail 20 web
```

For step 8, with the email address of the first person:

```bash
docker compose --profile app exec api python -m scripts.create_super_admin you@example.com
```
