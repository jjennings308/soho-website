# Production cutover + staging environment

Status: done 2026-12-09

**Goal:** Serve the Django site at `sohopittsburgh.com` (prod) and turn `soho.tazcomputer.com` into a password-protected staging/client-QA environment.

---

## Target state

| Hostname | Role | Code | Settings | Data |
|---|---|---|---|---|
| `sohopittsburgh.com` | **Production** | `main` branch, `/var/www/soho` | `config.settings.prod` | Live DB + media (client edits here) |
| `www.sohopittsburgh.com` | 301 → apex | — | — | — |
| `soho.tazcomputer.com` | **Staging / client QA** | any branch, `/var/www/soho-staging` | `config.settings.staging` | Throwaway copy of prod, refreshed on demand |
| GoDaddy builder default URL | Old site (reference/rollback) | — | — | — |

Release flow: feature branch → refresh staging from prod → deploy the branch to staging (migrates) → client QA → PR into
`main` → `scripts/release.sh` deploys prod. (`AGENTS.project.md`: the `dev` branch is retired.)

---

## Current DNS (GoDaddy, `ns63/ns64.domaincontrol.com`) — zone export 2026-12-08

Full export saved as `docs/plans/sohopittsburgh.com-zone-2026-12-08.txt`.

**The only cutover change:**

| Type | Name | Before | After |
|---|---|---|---|
| A | `@` | `WebsiteBuilder Site` (GoDaddy-managed; resolves to `76.223.105.230`, `13.248.243.5`) | `<VPS_IP>` |

Disconnect the domain in the GoDaddy builder first so it doesn't rewrite the record.

**Do not touch:**

| Purpose | Records |
|---|---|
| Web | `www` CNAME `@` (already correct) |
| Microsoft 365 mail | MX `0 sohopittsburgh-com.mail.protection.outlook.com`; TXT `NETORGFT7634544.onmicrosoft.com`; CNAMEs `autodiscover`, `msoid`, `lyncdiscover`, `sip`; SRV `_sip._tls`, `_sipfederationtls._tcp` |
| SPF | TXT `v=spf1 include:secureserver.net -all` (review later, see follow-ups) |
| smtp2go | CNAME `em1335428` → `return.smtp2go.net`; `s1335428._domainkey` → `dkim.smtp2go.net`; `link` → `track.smtp2go.net` |
| Legacy GoDaddy email | CNAMEs `e`, `email`, `imap`, `pop`, `smtp`, `webmail`, `mobilemail`, `pda` (cleanup is a separate task) |
| GoDaddy | `_domainconnect` CNAME, NS, SOA |
| Harmless | `ftp` CNAME `@` (will point at the VPS; optional delete later) |

-----------------

## Phase 0 — Prep (no visible change)

- [x] Save the pre-cutover DNS baseline
  - 2026-12-08: zone export committed as `docs/plans/sohopittsburgh.com-zone-2026-12-08.txt` (includes the smtp2go
    records)
- [x] Check GoDaddy **domain forwarding** is off for `sohopittsburgh.com` (off, 2026-12-08)
- [x] Check how the domain is connected in the GoDaddy builder (Airo / Websites + Marketing). Note the builder's default `*.godaddysites.com` URL. If the builder manages the DNS, disconnect the domain in the builder at cutover so it doesn't rewrite the A records
  - 2026-12-08: checked; the builder can unpublish and republish the site, so it stays available as the rollback
- [x] Save the old URL list: `curl -s https://sohopittsburgh.com/sitemap.xml` → `old-site-urls.txt`
  - 2026-12-08: `sitemap.xml` is only an index (`docs/plans/old-site-sitemap.xml`); its `sitemap.website.xml` lists
    eight pages, saved in `docs/plans/old-site-urls.txt`.
- [x] Archive the old site (no export available from the builder): `wget --mirror --convert-links --page-requisites --adjust-extension https://sohopittsburgh.com` into the homelab, plus full-page screenshots of key pages (done 2026-12-08)
- [x] Do **not** cancel any GoDaddy subscription — M365 email is billed through GoDaddy (standing rule; nothing cancelled)
- [x] **24–48 h before cutover:** lower the TTL on the apex A records to GoDaddy's minimum (usually 600 s) (lowered 2026-12-08)

## Phase 1 — Code on a feature branch (env-aware settings)

Branch `cutover-phase-1`, merged into `main` by PR. Safe to deploy before the cutover: with `SITE_URL` unset or set
to today's address, production behaves as now.

- [x] `SITE_URL`, `ALLOWED_HOSTS`, and `CSRF_TRUSTED_ORIGINS` come from settings/env, never hardcoded
  - Built 2026-12-08: `SITE_URL` in `base.py` (dev default `http://localhost:8000`); `prod.py` requires it, https and
    its host in `ALLOWED_HOSTS` (`config/settings/hosts.py`), else it won't start. `CSRF_TRUSTED_ORIGINS` defaults to
    `https://` + each allowed host, overridable in `.env`.
  - **Before deploying phase 1 code, add `SITE_URL=https://soho.tazcomputer.com` to the server's `.env`** (James).
    Without it the deploy stops at `check --deploy` and the running site is left as it was.
- [x] JSON-LD, canonical tag, sitemap, and OG tags build absolute URLs from `SITE_URL`
  - [x] JSON-LD (2026-12-08): built in `apps/core/structured_data.py`, rendered by `{% restaurant_json_ld %}` in
    `base.html` after `<meta charset>`. `url`, `menu` (`/menu/`, was the old site's `/food`) and `image` (Site settings
    logo, else `static/img/logo.webp`; was a dead WordPress placeholder) come from `SITE_URL`; `sameAs` from Site
    settings. Name, phone, address and geo stay fixed in `RESTAURANT_FACTS` (moving them to Site settings: ask James).
  - [x] `apps.core.context_processors.site_address` gives templates `SITE_URL` and `STAGING` (`base.py`:
    `STAGING = False`)
  - [x] Canonical and share tags (2026-12-08), `templates/base.html`: `<link rel="canonical">` and `og:url` are
    `SITE_URL` + the path (query strings dropped), in `{% block canonical %}`, which noindex pages empty (social
    concepts A and C, the members confirm/unsubscribe pages, now `noindex`, and the 404/403 pages). `og:title`,
    `og:description` (repeats the page's meta description; a test keeps them equal on every sitemap page),
    `og:image` = the hero banner (James), `twitter:card` `summary_large_image`.
  - [x] `/sitemap.xml` (`config/sitemap.py`, our own view so the host is `SITE_URL`): the public pages plus each
    currently active menu's page; no `lastmod`. Left out: social concepts, members token pages, staff, the item API,
    `/healthz/` and `/contact/` (a redirect to `/about/#contact`). Tests in `apps/staff/tests/test_public_seo.py`
    (top layer: they reach several apps).
- [x] Umami script only renders when `UMAMI_WEBSITE_ID` is set (unset on staging)
  - Built 2026-12-08: `UMAMI_WEBSITE_ID` / `UMAMI_SCRIPT_URL` in `base.py` from `.env`; the script renders only with an
    ID and `STAGING` off, with `data-domains` = `SITE_URL`'s host, in `{% block analytics %}`, which the members
    confirm/unsubscribe pages empty (AGENTS.md: no analytics on token pages; they had it before). Dev machines no
    longer report.
  - **Before deploying phase 1 code, add `UMAMI_WEBSITE_ID=f97138e1-30e9-4cea-a9f2-139dde925a53` to the server's
    `.env`** (James), or production stops recording visits. At the cutover, optionally change the website's domain
    in the Umami dashboard to `sohopittsburgh.com`.
- [x] `robots.txt` view: normal on prod, `Disallow: /` when `STAGING=True`
  - Built 2026-12-08 (`apps/core/views.py` `robots_txt`): production disallows `/staff/`, `/admin/` and `/menu/api/` and
    names `SITE_URL/sitemap.xml`. The social concept and members token pages stay crawlable so crawlers can see their
    `noindex`. Unreadable while the site is behind basic auth; it starts working at the cutover.
- [x] Context processor exposes `STAGING`; `base.html` shows a fixed "STAGING — changes here are not live" banner
  - Built 2026-12-08: `templates/partials/_staging_banner.html`, a bar fixed along the bottom (never over the nav;
    clicks pass through), on the public site and the staff portal; `.staging-banner` in `static/src/input.css`.
- [x] `config/settings/staging.py` inherits from `config/settings/prod.py`:
  - Built 2026-12-08. Its `.env` (Phase 3) needs `SITE_URL=https://soho.tazcomputer.com`, `ALLOWED_HOSTS`, its own
    `SECRET_KEY`, DB settings, staging's SMTP2GO user and `STAGING_EMAIL_REDIRECT_TO` (required, or it won't start).
    Backend `apps.core.mail_backends.RedirectSMTPBackend`; noindex `apps.core.middleware.NoIndexMiddleware`; HSTS one
    hour, no preload (W021 silenced); `alerts` cache in memory. CI runs `check --deploy` on it too.
  - `STAGING = True`, `SITE_URL = "https://soho.tazcomputer.com"`, its own `SECRET_KEY`, DB, `MEDIA_ROOT`
  - Separate smtp2go SMTP user (prod credentials never on staging)
  - Redirect email backend: every recipient → James, subject prefixed `[STAGING]`
  - `X-Robots-Tag: noindex, nofollow` on every response (also set in nginx in Phase 3), a shorter HSTS, and its own
    in-memory `alerts` cache (from the old staging plan)
- [x] 301 redirect map for old builder URLs → new Django URLs (from `old-site-urls.txt`)
  - Built 2026-12-08: `config/old_site_redirects.py`, included last in `config/urls.py` so real pages win. All eight
    old pages, with or without a trailing slash: `/home` → `/`, `/about-soho` → `/about/`, `/food` →
    `/menu/?type=food`, `/drinks-1` → `/menu/?type=drinks`, `/dessert` → `/menu/sweet-street/` (the food menu when
    Sweet Street isn't showing), `/gallery` → `/gallery/`, `/private-events` → `/` (the inquiry button is there),
    `/jobs` → `/about/#contact`. A test fails if `old-site-urls.txt` gains a page with no redirect. `/dessert` is a
    302 (`TEMPORARY_REDIRECTS`, 2026-12-08): its target changes with Sweet Street; the rest are 301s.

## Next task

None: the plan is done (2026-12-09). Production is https://sohopittsburgh.com; staging is https://soho.tazcomputer.com
(`scripts/stage.sh <branch> [--refresh]`). What's left is optional or separate work, listed under Follow-ups.

## Phase 2 — Prod takes `sohopittsburgh.com`

- [x] Deploy Phase 1 code to prod (`main`): `c5a4d90`, 2026-12-08
- [x] `ALLOWED_HOSTS` gets `sohopittsburgh.com` and `www.sohopittsburgh.com` early, next to `soho.tazcomputer.com`
  (done in the rehearsal, Phase 2a). `CSRF_TRUSTED_ORIGINS` follows automatically: it defaults to `https://` + each
  allowed host.
- [x] Nginx: a separate file `/etc/nginx/sites-available/sohopittsburgh.com` (Phase 2a), so the
  `soho.tazcomputer.com` block that becomes staging is never touched
- [x] At cutover: remove the two `auth_basic` lines from the `sohopittsburgh.com` nginx file; `sudo nginx -t` and
  reload
- [x] **DNS:** edit the single `WebsiteBuilder Site` A row (`@`) to `209.46.125.163`; don't delete it and add a new one
- [x] Wait for propagation: `dig +short sohopittsburgh.com @8.8.8.8` returns **only** the VPS IP
- [x] Only once DNS and the cert are live: change `.env` to `SITE_URL=https://sohopittsburgh.com` and restart
  (`soho.service`). Before then, canonical, sitemap and share links must keep the address that works. `deploy.sh`'s
  health check follows `SITE_URL`'s host, so the next release checks `sohopittsburgh.com` with nothing else to change.
- [x] After cutover, reissue the cert by webroot so it renews on its own (the DNS-01 cert from Phase 2a can't; it
  **must** be replaced before it expires, 90 days from 2026-12-08):
  `sudo certbot certonly --webroot -w /var/www/soho -d sohopittsburgh.com -d www.sohopittsburgh.com --force-renewal`,
  then `sudo certbot renew --dry-run`
  - 2026-12-09: reissued (valid to 2027-03-09, apex and `www`); `certbot.timer` active.
- [ ] Verify (see checklist below)
- [ ] *Optional, recommended:* Google Search Console: submit `sitemap.xml` (add the domain property first if the
  builder didn't already verify it). Speeds up re-indexing and reports pages Google can't load
- [ ] *Optional:* website URL on listings. The domain didn't change and every old address redirects, so they keep
  working; worth checking only the Google Business Profile menu link (→ `https://sohopittsburgh.com/menu/`)

## Phase 2a — rehearsal (done 2026-12-08)

- [x] Cert for `sohopittsburgh.com` and `www.sohopittsburgh.com` issued by manual DNS-01 (`_acme-challenge` TXT
  records), before DNS moved
- [x] Separate nginx file `/etc/nginx/sites-available/sohopittsburgh.com`: serves the apex, `www` → apex 301, port 80
  → https; behind basic auth until the cutover. Copy in `deploy/nginx/sohopittsburgh.com`; port 80 serves
  `/.well-known/acme-challenge/` from `/var/www/soho`, so the webroot reissue in Phase 2 works
- [x] `ALLOWED_HOSTS` updated on the server
- [x] Laptop hosts-file test passed (`sohopittsburgh.com` pointed at the VPS locally)
- [x] Cleanup: the laptop's hosts entry commented out and the `_acme-challenge` TXT records deleted in GoDaddy
  (2026-12-08)

## Phase 3 — Build staging and swap `soho.tazcomputer.com`

Staging: `/var/www/soho-staging` (its own clone, `.venv`, `.env`, `media/`, `logs/`), database `soho_staging`,
`soho-staging.service` on `127.0.0.1:8001`, `config.settings.staging`, served at `soho.tazcomputer.com` behind basic
auth. Production is untouched until step B7.

### Part A — code (branch `staging-phase-3`, built 2026-12-09)

- [x] `scripts/deploy.sh` takes `SOHO_APP_DIR`, `SOHO_SERVICE`, `SOHO_BRANCH`, `SOHO_HEALTH_URL` and
  `SOHO_ANY_BRANCH=1` (staging may switch to any branch, rebased ones included; refused for `/var/www/soho`). One lock
  per install. Production's defaults are unchanged.
- [x] `scripts/deploy_staging.sh [branch] [--force]` (on the VPS): staging's settings, then production's
  `deploy.sh`, so a feature branch never changes the script that deploys it.
- [x] `scripts/refresh_staging.sh [--yes] [--no-start]` (on the VPS): locks, safety checks (refuses production's
  database or `SITE_URL`), `pg_dump` production → drop, create and restore `soho_staging` as its own user → `rsync`
  media → `migrate` → start → health check. `--no-start` stops after the media, for the deploy to migrate with the
  branch's own code. Failures are logged (`logs/refresh.log`) and emailed through production's `notify_admins`.
- [x] `scripts/stage.sh <branch> [--refresh] [--force]` (on the laptop, like `release.sh`): checks the branch is on
  GitHub and matches the local copy, asks, then runs the scripts above over SSH.
- [x] Reference copies: `deploy/systemd/soho.service` (production, as on the VPS), `deploy/systemd/soho-staging.service`,
  `deploy/nginx/soho.tazcomputer.com` (as staging), listed in `deploy/README.md`.

### Part B — on the VPS (James, with sudo; after the Part A PR is merged and released)

Done 2026-12-09. Checked: `https://soho.tazcomputer.com` asks for the login (realm "SoHo Staging"), media included,
sends `X-Robots-Tag: noindex, nofollow`, shows the STAGING banner, has no Umami script and a `Disallow: /`
`robots.txt`; production no longer answers to `soho.tazcomputer.com` (400); a test email from staging arrived at
James marked `[STAGING]`. Two script fixes came out of B6 (#50): `refresh_staging.sh` starts from `/`, and
`deploy.sh`'s failure message says whether the service restarted.

Production's release puts the new scripts and copies in `/var/www/soho`. Run these as your login user.

- [x] **B1. Database:**
  ```bash
  sudo -u postgres createuser --pwprompt soho_staging     # make up a password; it goes in staging's .env (B3)
  sudo -u postgres createdb -O soho_staging soho_staging
  ```
- [x] **B2. Clone and Python:**
  ```bash
  sudo install -d -o www-data -g www-data /var/www/soho-staging
  sudo -u www-data git clone https://github.com/jjennings308/soho-website.git /var/www/soho-staging
  cd /var/www/soho-staging
  sudo -u www-data python3 -m venv .venv
  sudo -u www-data .venv/bin/pip install --no-cache-dir -r requirements/production.txt
  sudo -u www-data mkdir -p logs media
  ```
- [x] **B3. SMTP2GO:** create a separate SMTP user for staging (production's login never goes on staging).
- [x] **B4. Staging's `.env`** (private from the start):
  ```bash
  sudo -u www-data install -m 600 /dev/null /var/www/soho-staging/.env
  sudo -u www-data nano /var/www/soho-staging/.env
  ```
  Contents (see `.env.example` for what each does):
  ```
  SECRET_KEY=<new: python3 -c "import secrets; print(secrets.token_urlsafe(64))">
  ALLOWED_HOSTS=soho.tazcomputer.com
  SITE_URL=https://soho.tazcomputer.com
  DB_NAME=soho_staging
  DB_USER=soho_staging
  DB_PASSWORD=<from B1>
  DB_HOST=localhost
  DB_PORT=5432
  EMAIL_HOST=mail.smtp2go.com
  EMAIL_PORT=587
  EMAIL_HOST_USER=<staging's SMTP2GO user, from B3>
  EMAIL_HOST_PASSWORD=<its password>
  ADMIN_EMAIL=<James>
  STAGING_EMAIL_REDIRECT_TO=<James>
  ```
  Never copy production's `SECRET_KEY`, SMTP login or `UMAMI_WEBSITE_ID`.
- [x] **B5. Service** (installed, not started yet):
  ```bash
  sudo cp /var/www/soho/deploy/systemd/soho-staging.service /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable soho-staging
  ```
- [x] **B6. First refresh and deploy**, from the laptop: `scripts/stage.sh main --refresh`. Then on the VPS:
  `curl -s -o /dev/null -w '%{http_code}\n' -H 'Host: soho.tazcomputer.com' -H 'X-Forwarded-Proto: https' http://127.0.0.1:8001/healthz/`
  should print `200`. Until B7, the deploy's "through nginx" check still reaches production, so only the direct check
  proves staging.
- [x] **B7. nginx:** switch `soho.tazcomputer.com` to staging:
  ```bash
  sudo cp /var/www/soho/deploy/nginx/soho.tazcomputer.com /etc/nginx/sites-available/soho.tazcomputer.com
  sudo nginx -t && sudo systemctl reload nginx
  ```
  Check: `https://soho.tazcomputer.com` asks for the login, shows the STAGING banner, and its responses carry
  `X-Robots-Tag: noindex, nofollow`.
- [x] **B8. Production:** remove `soho.tazcomputer.com` from `ALLOWED_HOSTS` in `/var/www/soho/.env`, then
  `sudo systemctl restart soho.service`. Check `https://sohopittsburgh.com` still loads.
- [x] **B9. Client login:** `sudo htpasswd /etc/nginx/.htpasswd <name>` (production no longer uses this file). Send
  the client the login and explain staging is for review only; content edits happen on the live site.
- [x] **B10.** Update `AGENTS.project.md` (staging known gap closed) and the decision log; then this plan is done.

### Using staging

- `scripts/stage.sh my-branch` puts a pushed branch on staging; `scripts/stage.sh main` puts it back.
- Add `--refresh` for a fresh copy of production's data and media first, and always when moving staging off a branch
  that added migrations (the refresh restores production's database without migrating, then the deploy migrates
  with the new branch's code).
- Staging mail goes only to `STAGING_EMAIL_REDIRECT_TO`, marked `[STAGING]`; no analytics; `noindex`.

---

## Cutover-day checklist

Pick a quiet weekday morning. Avoid Friday/Saturday and holiday-event weeks.

Checked 2026-12-09 from the dev machine: DNS, redirects, the cert, canonical / OG / JSON-LD / Umami domain,
`robots.txt`, `sitemap.xml` and all eight old addresses. James checked the admin and staff login, the form email,
mail to an `@sohopittsburgh.com` mailbox and Umami the same day.

- [x] `https://sohopittsburgh.com` loads the new site with a valid cert
- [x] `http://sohopittsburgh.com` → 301 → https apex
- [x] `https://www.sohopittsburgh.com` → 301 → apex
- [x] `dig +short sohopittsburgh.com @1.1.1.1` and `@8.8.8.8` show only the VPS IP
- [x] Admin login works over the new domain (CSRF OK)
- [x] Website form sends via smtp2go and arrives
- [x] Restaurant email still works: send a test **to** an `@sohopittsburgh.com` mailbox from an outside account
- [x] Old URLs from `old-site-urls.txt` redirect to sensible pages
- [x] View source: canonical, JSON-LD, and OG URLs use `https://sohopittsburgh.com`
- [x] Umami shows hits for the new domain
- [ ] *Optional:* raise the TTL back to 1 h once stable (a short TTL costs nothing noticeable and keeps rollback fast)

## Rollback

1. Set the apex A record back to `WebsiteBuilder Site`, or reconnect the domain in the GoDaddy builder if it was
   disconnected.
2. Takes effect within the lowered TTL (~10 min).

Email is unaffected either way (MX/TXT never change).

---

## Follow-ups (after cutover, separate change)

Not part of this plan; each is its own change if James wants it.

- Optional (James 2026-12-09): submit `sitemap.xml` in Search Console, check the Google Business Profile menu link,
  raise the apex TTL back to 1 h
- ~~Tighten production's `.env` permissions~~ (done 2026-12-09: `640` `www-data:www-data`; `james`, in the
  `www-data` group, can still read it for the nightly backup; `backup_prod.sh --check` passes)
- Add DMARC: start with `_dmarc` TXT `v=DMARC1; p=none; rua=mailto:<address>` and tighten later
- Review the apex SPF with Microsoft 365 in mind. smtp2go passes through its own return-path subdomain + DKIM, so it doesn't need to be in the apex SPF
- Unpublish the GoDaddy builder site once stable (republish is available if ever needed), then decide when the
  builder plan can be cancelled (check it isn't bundled with M365)

---

## Decision log

Newest first.

| Date | Decision | Who | Status | Why |
|---|---|---|---|---|
| 2026-12-09 | Plan done: staging live at `soho.tazcomputer.com`; optional items and the `.env` permissions become follow-ups | James | current | Every required step and check is done |
| 2026-12-09 | Staging's Gunicorn error log is in its own `logs/`, not `/var/log` | James (approved step 5) | current | `www-data` can write there without a root-made file; the log goes with the install |
| 2026-12-09 | Staging's media is behind basic auth too (production's old block had `auth_basic off` for `/media/`) | James (approved step 5) | current | Staging is review-only; nothing on it should be public |
| 2026-12-09 | `stage.sh --refresh` restores without migrating (`refresh_staging.sh --no-start`), then deploys with `--force` | James (approved step 4) | current | A branch's migrations must run on production's schema, never on the previous branch's |
| 2026-12-09 | Staging deploys and refreshes always run production's copies of the scripts (`/var/www/soho/scripts/`) | James (approved step 2) | current | The reviewed scripts on `main` deploy every branch; a feature branch can't change its own deploy |
| 2026-12-09 | Staging: `/var/www/soho-staging`, `soho-staging.service` on `127.0.0.1:8001`, database `soho_staging` | James (approved Phase 3) | current | Same shape as production on its own port, folder, database and service |
| 2026-12-09 | Search Console, listings and raising the TTL are optional after the cutover | James | current | Same domain as the old site and every old address redirects, so nothing breaks without them |
| 2026-12-08 | `/dessert` redirects with a 302; the other old-site redirects stay 301 | James | current | Its target is Sweet Street only while that menu shows, else the food menu; a 301 is cached by browsers and search engines |
| 2026-12-08 | `deploy.sh` health-checks `SITE_URL`'s host from `.env` (`SOHO_HEALTH_HOST` still overrides); the nginx check always runs, with the basic-auth login only when the netrc exists | James | current | One `.env` change at cutover moves the check too, with no release timed to cutover day; a missing login now fails loudly (401) instead of skipping |
| 2026-12-08 | Cert for the new domain pre-issued by manual DNS-01, then reissued by webroot after cutover | James | current | The site has a valid cert the moment the A record changes; a manual DNS-01 cert can't renew itself, webroot can |
| 2026-12-08 | `sohopittsburgh.com` gets its own nginx file instead of joining the existing server block | James | current | Production's domain is rehearsed and switched without touching the `soho.tazcomputer.com` block that becomes staging |
| 2026-12-08 | Old-site redirects: `/private-events` → home page, `/jobs` → `/about/#contact`, `/dessert` → Sweet Street (food menu when off), the rest to their new pages | James | current | No private-events or jobs page on the new site; the inquiry button is on the home page; a redirect must never land on a 404 |
| 2026-12-08 | Staging banner fixed along the bottom of the page, clicks pass through; shown in the staff portal too | James (approved step 6) | current | A top bar would cover the fixed nav; staff edit on staging during QA too |
| 2026-12-08 | Staging refuses to start without `STAGING_EMAIL_REDIRECT_TO`; HSTS one hour, no preload | James (approved step 6) | current | Mail must never fall through to real recipients; a staging mistake shouldn't pin browsers to https for a year |
| 2026-12-08 | Umami only with `UMAMI_WEBSITE_ID` set and not staging, `data-domains` = `SITE_URL`'s host, none on token pages | James (approved step 5) | current | Dev and staging never pollute production's numbers; AGENTS.md excludes token pages from analytics |
| 2026-12-08 | robots.txt blocks only `/staff/`, `/admin/`, `/menu/api/`; noindex pages stay crawlable | James (approved step 4) | current | A crawler must fetch a page to see its `noindex`; a robots block can leave the bare address in results |
| 2026-12-08 | Default share image is the hero banner (`static/img/hero_banner.webp`); a page can override `og_image` | James | current | A photo makes a better share card than the logo |
| 2026-12-08 | Own `/sitemap.xml` view instead of `django.contrib.sitemaps`; no `lastmod` | James (approved step 3) | current | Django's takes the host from the request or the sites framework, not `SITE_URL`; pages don't track edit dates |
| 2026-12-08 | JSON-LD links (url, menu, logo) come from `SITE_URL`; name, phone, address and geo stay fixed in code for now | James (approved step 2) | current | Fixes the dead logo and the old `/food` link without risking blank Site settings fields dropping the address |
| 2026-12-08 | Production refuses to start without an https `SITE_URL` whose host is in `ALLOWED_HOSTS`; `CSRF_TRUSTED_ORIGINS` defaults from `ALLOWED_HOSTS` | James (approved step 1) | current | A wrong address would go into canonical and sitemap links; failing at `check --deploy` leaves the running site untouched |
| 2026-12-08 | This is the one plan for the move and staging; `docs/plans/staging.md` is folded in and removed | James | current | One plan per feature; the two disagreed on which install moves |
| 2026-12-08 | Phase 1 goes on a feature branch merged into `main` by PR; staging deploys any branch | James | current | `dev` was retired 2026-12-05 |
| 2026-12-08 | ~~`dev` → staging, `main` → prod~~ | James | superseded | `dev` is retired; see the row above |
| 2026-12-08 | Staging gets a plain copy of production (not disguised) and real mail redirected to James — both listed under Deviations in `AGENTS.project.md` | James | current | Client QA needs real content; the redirect backend means no customer or restaurant is ever emailed |
| 2026-12-08 | The existing `/var/www/soho` install becomes prod; staging is a new clone | James | current | Client content lives in the current DB; it never moves |
| 2026-12-08 | Staging on the same VPS | James | current | Simplest and cheapest; isolation via a separate dir, DB, service, and socket |
| 2026-12-08 | Client edits content on prod only; staging is throwaway | James | current | Data flows down; avoids prod↔staging content merges |
| 2026-12-08 | Apex `sohopittsburgh.com` is canonical; `www` CNAME → apex + Nginx 301 | James | current | Cleaner URL; `www` CNAME already exists |
| 2026-12-08 | Cutover changes only the apex A records | James | current | MX (M365), M365 verification TXT, SPF, and smtp2go records must stay intact |
| 2026-12-08 | Old site kept on its GoDaddy builder URL instead of `old.sohopittsburgh.com` | James | current | Hosted builder; no files to move. Serves as the reference and rollback target |
| 2026-12-08 | smtp2go is outbound-only for the website; staging uses a separate smtp2go user + recipient-redirect backend | James | current | Restaurant mail stays on M365; staging must never email the restaurant or customers |
| 2026-12-06 | ~~Today's install becomes staging and production is a fresh install~~ (old `staging.md`) | James | superseded | Client content lives in today's database; it never moves |
