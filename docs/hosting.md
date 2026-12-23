# Hosting

Pick one. The app and its features are the same everywhere, and [moving](../handover.md)
from one to another is an export and an import.

| | Cost | Address | Stays online |
|---|---|---|---|
| [Cloudflare](#cloudflare) | Free plan is enough for a club | Your own domain, HTTPS included | Always |
| [Docker](#docker) | Your server | Whatever you point at it | While the server runs |
| [Laptop](#laptop) | Nothing | Changes with the network | While the laptop is awake |

## Cloudflare

The app runs as two Workers. `lunchbreak-elo` answers on the public address and serves the
static files. `lunchbreak-elo-app` is private and holds the app and its SQLite database in
one Durable Object. While people play on the board, a small second object per game
(`LiveGame`) sends each move to everyone watching. Every push to `main` that passes the tests is published by
[the Tests workflow](../.github/workflows/tests.yml). Publishing never touches the data.

### Set it up once

You need a domain whose DNS is on Cloudflare.

1. For your own copy of this project, first remove `"DEMO": "1"` from
   [cloudflare/app/wrangler.jsonc](../cloudflare/app/wrangler.jsonc), unless you want a
   [public demo](#public-demo). Then change the address in two places:
   `PUBLIC_URL` in [cloudflare/app/wrangler.jsonc](../cloudflare/app/wrangler.jsonc) and
   `routes` in [cloudflare/front/wrangler.jsonc](../cloudflare/front/wrangler.jsonc).
   The address must not have a DNS record yet: Cloudflare creates it.
2. In the Cloudflare dashboard, create an API token from the **Edit Cloudflare Workers**
   template. Limit it to your account and to the domain's zone.
3. In the GitHub repository, open **Settings → Secrets and variables → Actions** and add:
   - `CLOUDFLARE_API_TOKEN`: the token
   - `CLOUDFLARE_ACCOUNT_ID`: shown on the Workers overview page of the dashboard
   - `SETUP_CODE`: a long password you make up
4. In **Actions → Tests**, choose **Run workflow** on `main`.
5. Open the address, choose **Create account** and enter the setup code. This first
   account runs the site.
6. Create a group and send its link or QR code from the **Invite** page. On Cloudflare,
   people can only register with an invite link.

To publish from your own computer instead, set the same three values as environment
variables and run `scripts/deploy_cloudflare.sh`.

### Good to know

- **Email:** the hosted app sends none. When someone forgets their password, the site
  admin makes a reset link on the **Data** page and sends it to them.
- **Backups:** the app keeps one for each of the last 7 days of use, plus one before each
  import. Restore or download them on the **Data** page. They live in the same database,
  so download a copy now and then.
- **Limits:** the free plan stops answering for the rest of the day (UTC) after 100,000
  requests or 100,000 written rows. A club of friends stays far below both.
  [Current limits](https://developers.cloudflare.com/durable-objects/platform/pricing/).
- **Setup code:** it does nothing once the first account exists.

## Public demo

The app in this repository's Cloudflare settings is a demo that anyone can try. The setting is
`DEMO=1`, on every kind of hosting. **Never turn it on for a real club.**

- **Try the demo** gives each visitor a sample club of their own, without a sign-up or an email
  address. Only they and the people they invite can see it.
- A demo club is deleted on its 30th day, with its people and games. The visitor can also end it
  at once from their menu. On Cloudflare the clean-up runs just after midnight UTC. Elsewhere it
  runs whenever someone starts a demo, or when you send a POST to `/demo/tidy`.
- Visitors cannot upload photos, send email, or enter anyone's real address. They can start 5
  clubs a day per network and 40 a day in total, and one network can only write so much. The
  numbers are at the top of [services/demo.py](../elo_club/services/demo.py).
- Accounts and clubs made outside the demo are never deleted. There are no daily backups, because
  they would keep what the demo promised to delete, so keep nothing important there.
- The limits do not count page views. If someone hammers the site, the free plan stops answering
  until midnight UTC, at no cost. A
  [rate limiting rule](https://developers.cloudflare.com/waf/rate-limiting-rules/) for the domain
  helps against that.
- Cloudflare itself can
  [restore a database](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/#pitr-point-in-time-recovery-api)
  to any point in the last 30 days. Only the owner of the Cloudflare account can do so.

## Docker

```bash
SETUP_CODE=something-long PUBLIC_URL=https://elo.example.com TRUST_PROXY=1 docker compose up --build -d
```

Put a reverse proxy that adds HTTPS, such as Caddy, in front of port 5000. Leave
`TRUST_PROXY` out when there is none. The data is in the `club-data` volume.

Keep it at one gunicorn worker process, as the [Dockerfile](../Dockerfile) does.

## Laptop

```bash
python app.py
```

On Windows, `start-lan.bat` also installs what is needed. The **Invite** page shows the
address to share. It works only on the same network or VPN, and when the laptop gets a new
address, old links stop working.
