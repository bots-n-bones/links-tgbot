# Hostinger VPS

URL: https://bnb-links.srv1681126.hstgr.cloud

Server: `root@187.124.164.63`, project: `/docker/bnb-links`, Compose directory:
`/docker/bnb-links/deploy/hostinger`. The existing Traefik handles HTTPS.
PostgreSQL and Redis have dedicated persistent volumes and no public ports.
Production secrets exist only in `deploy/hostinger/.env` on the VPS.

For an initial deployment using the legacy PostgreSQL service, run from the
Compose directory on the server:

```sh
docker compose build api
docker compose up -d db redis
docker compose run --rm --no-deps api alembic -c db/alembic.ini upgrade head
docker compose up -d api worker
docker compose ps
```

Telegram Login uses `TELEGRAM_CLIENT_ID` (or the numeric bot ID from
`BOT_TOKEN`) and the new `telegram-login.js` library. In BotFather's mini app,
select the bot → Login Widget → Allowed URLs, and register:

- `https://bnb-links.srv1681126.hstgr.cloud`
- `https://bnb-links.srv1681126.hstgr.cloud/login`

Keep the default RS256 signing algorithm. This JavaScript flow does not need
Client Secret. The server verifies Telegram's JWT signature, issuer, audience,
expiry, and a browser-bound nonce. `/login/callback` accepts POST JSON with
`id_token`, or a signed profile plus browser nonce from the compatibility flow;
legacy GET login is disabled. Existing user sessions remain valid.

Set `ADMIN_USER_ID` to the owner's Telegram ID before the first migration.
If migrations already ran, create a workspace after login in `/account`.
Set `OPENAI_API_KEY` for real LLM, embeddings, and research; the application
uses its existing fake clients without this key.

Start the full application stack, including the Telegram bot and scheduled
tasks:

```sh
docker compose up -d
```

Use a separate bot token if another deployment already polls the same bot.
To inspect logs: `docker compose logs --tail=100 api worker`.

The Telegram Login SDK is vendored in `api/static/vendor/telegram-login.js`
from the URL recorded in its header. The OAuth server currently requires an
explicit `origin` query parameter, while the published SDK sends `redirect_uri`
only. The vendored copy adds `origin` and pins the trusted OAuth server URL.
To update the SDK, retain these compatibility fixes and check the popup URL.

Some Telegram authorization responses still use signed-profile results. The SDK
accepts that message format and retrieves `/auth/get` after the popup closes if
no message arrived, matching Telegram's legacy SDK behavior. The API verifies
HMAC with `BOT_TOKEN`, a maximum profile age of 10 minutes, and the browser nonce
before creating the same user session. It never trusts unsigned profile data.


## Current v2 deployment

Production uses Redis database 2 and queue `bnb_v2_production`.

The nine v2 tables are served by the self-hosted Supabase stack at
`/docker/bnb-supabase`. The server's application `.env` sets
`COMPOSE_FILE=compose.yml:compose.supabase.yml` and supplies
`BNB_SUPABASE_DATABASE_URL` for the API, worker, bot, and scheduler. The
application connects directly over `bnb-links_default` as `bnb_links_app`.
Apply schema changes with an administrative database connection. The
application role has row-level access to the v2 tables and cannot run DDL.
The API and worker share the `postphotos` volume.

Studio is available on the VPS loopback interface at port `18480` behind
HTTP Basic authentication. To reach it from a workstation, forward the port
with `ssh -N -L 18480:127.0.0.1:18480 helloiam-studio`.

The old PostgreSQL service retains `linkcollector` and the pre-cutover
`linkcollector_v2`. The directory recorded in
`/docker/bnb-supabase/bnb-links-cutover-path` contains the pre-cutover dump,
environment, and exact service image references. A rollback after the new
database starts receiving writes requires reconciling those writes before
reconnecting the application to the old database.

Production has `ENV=production`, `LOCAL_ADMIN_AUTO_LOGIN=false`, and
`OUTBOUND_PUBLIC_DNS=false`. All application services run as UID 10001.
Beat stores its runtime schedule in `/tmp`. Do not start a second local bot
with the production token. Health checks PostgreSQL and Redis; process health
for bot/worker must also be checked through logs and Celery inspection.

Backups before v2 deployment: `/docker/bnb-links-backups/pre-v2-code.tar.gz`,
`pre-v2-database.dump`, and image `bnb-links-app:pre-v2`.

## Server-side Telegram OIDC login

Set TELEGRAM_CLIENT_ID and TELEGRAM_CLIENT_SECRET only in the server .env. The login button uses /login/telegram, then Telegram Authorization Code + S256 PKCE, state and nonce. Register the exact redirect URL https://bnb-links.srv1681126.hstgr.cloud/login in BotFather Allowed URLs. The GET /login callback exchanges the one-use code on the server and verifies the signed ID token. Existing popup mode remains available only when the secret is not configured.

## GitHub autodeploy

The systemd timer checks the production repository's `main` branch on the VPS
once a minute. It builds the selected commit and updates the four app services
in the existing Compose project. The script checks the API and Celery worker
and reapplies the previous image configuration if the checks fail. Schema
changes still require the administrative migration procedure above.

Before enabling the timer, bring `main` up to date with the production v2
source. The old v1 code in GitHub cannot run against the current production
schema. Clone the approved repository into `/var/lib/bnb-links-deploy/repo`
with read-only access for the VPS. Keep the parent directory accessible only
to root. For a private repository, use a read-only GitHub deploy key.

On the VPS, initialize `/docker/bnb-links/deploy/hostinger/compose.release.yml`
with `services: {}` and append `:compose.release.yml` to the existing
`COMPOSE_FILE` value in the server's `.env`. Install `autodeploy/deploy.sh`
as `/usr/local/libexec/bnb-links-deploy` and install both unit files in
`/etc/systemd/system`. Run `systemctl daemon-reload`, then start
`bnb-links-deploy.service` and check the result with
`journalctl -u bnb-links-deploy.service`. Enable recurring updates with
`systemctl enable --now bnb-links-deploy.timer` after the first run succeeds.
