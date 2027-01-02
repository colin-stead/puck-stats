# puck-stats
Fun NHL stat project built in python.

## Local setup

Copy `.env.example` to `.env`. It sets `DEBUG=true`, which local development needs: without it
the app requires a `SECRET_KEY` and redirects everything to HTTPS.

## Deployment

**Environment variables**
- `SECRET_KEY` (required): generate a new one with
  `python -c "import secrets; print(secrets.token_urlsafe(60))"`.
- `ALLOWED_HOSTS` (required): the site's domain, or several separated by commas.
- `DEBUG`: leave unset.
- `BEHIND_PROXY=true`: set this if one reverse proxy (nginx, Caddy, or the hosting platform's)
  handles HTTPS. The proxy must overwrite `X-Forwarded-Proto` and add the client's address to
  `X-Forwarded-For`. Without the setting, HTTPS can redirect in a loop and all visitors share one
  rate limit. Don't set it if visitors can reach gunicorn directly, or they could forge those
  headers. With more than one proxy, adjust `NUM_PROXIES` in `config/settings.py`.
- `GEMINI_API_KEY`, `YOUTUBE_API_KEY`: in Google Cloud, restrict each key to its own API and set a
  quota or budget cap.

**Processes**
- `python manage.py migrate`, then `python manage.py refresh_players --rebuild-snapshots` once.
- Web: `gunicorn config.wsgi --threads 4 --timeout 60`. A page can wait up to 30 seconds on Gemini.
- Exactly one `celery -A config worker -B -l info`, on the same disk as the web process.

**Web server**
- Serve `frontend/dist` (from `npm run build`) and proxy `/api` to gunicorn on the same domain.
  Serve `index.html` for other paths.
- Only expose `frontend/dist`. `.env`, `db.sqlite3` and `.celery_broker/` must not be downloadable.
- Send these headers with the frontend (Django already sets its own on `/api`):

```
Strict-Transport-Security: max-age=2592000
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Content-Security-Policy: default-src 'self'; img-src 'self' data: https://assets.nhle.com https://cms.nhl.bamgrid.com; style-src 'self' 'unsafe-inline'; frame-src https://www.youtube.com; object-src 'none'; base-uri 'self'; form-action 'none'; frame-ancestors 'none'
```

YouTube embeds need the referrer, so don't use a stricter `Referrer-Policy`.
