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

1. For your own copy of this project, change the address in two places:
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
