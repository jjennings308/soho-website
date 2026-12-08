# Production cutover + staging environment

**Status:** Planning
**Goal:** Serve the Django site at `sohopittsburgh.com` (prod) and turn `soho.tazcomputer.com` into a password-protected staging/client-QA environment.

---

## Target state

| Hostname | Role | Code | Settings | Data |
|---|---|---|---|---|
| `sohopittsburgh.com` | **Production** | `main` branch, `/var/www/soho` | `soho.settings.production` | Live DB + media (client edits here) |
| `www.sohopittsburgh.com` | 301 → apex | — | — | — |
| `soho.tazcomputer.com` | **Staging / client QA** | `dev` branch, `/var/www/soho-staging` | `soho.settings.staging` | Throwaway copy of prod, refreshed on demand |
| GoDaddy builder default URL | Old site (reference/rollback) | — | — | — |

Release flow: commit on `dev` → refresh staging from prod → pull on staging → migrate → client QA → merge `dev` → `main` → pull on prod.

---

## Current DNS (GoDaddy, `ns63/ns64.domaincontrol.com`) — captured 2026-12-08

| Type | Name | Value | Cutover action |
|---|---|---|---|
| A | `@` | `76.223.105.230` (GoDaddy builder) | **Delete** |
| A | `@` | `13.248.243.5` (GoDaddy builder) | **Delete** |
| A | `@` | — | **Add** → `209.46.125.163` |
| CNAME | `www` | `sohopittsburgh.com` | Keep (already correct) |
| MX | `@` | `0 sohopittsburgh-com.mail.protection.outlook.com` | **Do not touch** (Microsoft 365 via GoDaddy) |
| TXT | `@` | `NETORGFT7634544.onmicrosoft.com` | **Do not touch** (M365 domain verification) |
| TXT | `@` | `v=spf1 include:secureserver.net -all` | **Do not touch** during cutover (see follow-ups) |
| CNAME | `em1335428` | `return.smtp2go.net` | **Do not touch** (smtp2go return-path / SPF) |
| CNAME | `s1335428._domainkey` | `dkim.smtp2go.net` | **Do not touch** (smtp2go DKIM) |
| CNAME | `link` | `track.smtp2go.net` | **Do not touch** (smtp2go click tracking) |
| TXT | `_dmarc` | none | Follow-up, not part of cutover |

Rule: the cutover changes **only the apex A record(s)**. Nothing else.

---

## Phase 0 — Prep (no visible change)

- [ ] Screenshot the full GoDaddy DNS page (includes smtp2go records) and save to `~/projects/soho-website/` as the pre-cutover baseline
- [ ] Check GoDaddy **domain forwarding** is off for `sohopittsburgh.com`
- [ ] Check how the domain is connected in the GoDaddy builder (Airo / Websites + Marketing). Note the builder's default `*.godaddysites.com` URL. If the builder manages the DNS, disconnect the domain in the builder at cutover so it doesn't rewrite the A records
- [ ] Save the old URL list: `curl -s https://sohopittsburgh.com/sitemap.xml` → `old-site-urls.txt`
- [ ] Archive the old site (no export available from the builder): `wget --mirror --convert-links --page-requisites --adjust-extension https://sohopittsburgh.com` into the homelab, plus full-page screenshots of key pages
- [ ] Do **not** cancel any GoDaddy subscription — M365 email is billed through GoDaddy
- [ ] **24–48 h before cutover:** lower the TTL on the apex A records to GoDaddy's minimum (usually 600 s)

## Phase 1 — Code on `dev` (env-aware settings)

- [ ] `SITE_URL`, `ALLOWED_HOSTS`, and `CSRF_TRUSTED_ORIGINS` come from settings/env, never hardcoded
- [ ] JSON-LD, canonical tag, sitemap, and OG tags build absolute URLs from `SITE_URL`
- [ ] Umami script only renders when `UMAMI_WEBSITE_ID` is set (unset on staging)
- [ ] `robots.txt` view: normal on prod, `Disallow: /` when `STAGING=True`
- [ ] Context processor exposes `STAGING`; `base.html` shows a fixed "STAGING — changes here are not live" banner
- [ ] `soho/settings/staging.py` inherits from `production.py`:
  - `STAGING = True`, `SITE_URL = "https://soho.tazcomputer.com"`, its own `SECRET_KEY`, DB, `MEDIA_ROOT`
  - Separate smtp2go SMTP user (prod credentials never on staging)
  - Redirect email backend: every recipient → James, subject prefixed `[STAGING]`
- [ ] 301 redirect map for old builder URLs → new Django URLs (from `old-site-urls.txt`)

## Phase 2 — Prod takes `sohopittsburgh.com`

- [ ] Deploy Phase 1 code to prod (`main`), with prod settings `SITE_URL=https://sohopittsburgh.com`
- [ ] Nginx: add `sohopittsburgh.com` to the prod server block (keep `soho.tazcomputer.com` on it for now). Add a `www.sohopittsburgh.com` server block that does `return 301 https://sohopittsburgh.com$request_uri;`
- [ ] `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` include both the new and old hostnames for the transition
- [ ] **DNS:** delete both GoDaddy A records and add one A `@` → `209.46.125.163`
- [ ] Wait for propagation: `dig +short sohopittsburgh.com @8.8.8.8` returns **only** the VPS IP
- [ ] Cert: `sudo certbot --nginx -d sohopittsburgh.com -d www.sohopittsburgh.com`
- [ ] Verify (see checklist below)
- [ ] Google Search Console: add the domain property and submit the sitemap
- [ ] Google Business Profile, Yelp, OpenTable/Resy, and social bios: confirm the website URL

## Phase 3 — Build staging and swap `soho.tazcomputer.com`

- [ ] `sudo -u postgres createuser soho_staging` + `createdb -O soho_staging soho_staging`
- [ ] Clone the repo to `/var/www/soho-staging` on the `dev` branch; create `.venv`; install requirements
- [ ] `soho-staging.service` (own Gunicorn socket, `DJANGO_SETTINGS_MODULE=soho.settings.staging`, runs as `www-data`)
- [ ] `scripts/refresh-staging.sh`: `pg_dump` prod → drop/restore `soho_staging` → rsync media → `migrate` → `collectstatic` → restart `soho-staging`
- [ ] Run the first refresh
- [ ] Nginx: point the `soho.tazcomputer.com` server block at the staging socket; add `auth_basic` and `add_header X-Robots-Tag "noindex, nofollow" always;`
- [ ] Remove `soho.tazcomputer.com` from prod's `ALLOWED_HOSTS`
- [ ] Send the client the staging login and explain that staging is for review only and content edits happen on the live site

---

## Cutover-day checklist

Pick a quiet weekday morning. Avoid Friday/Saturday and holiday-event weeks.

- [ ] `https://sohopittsburgh.com` loads the new site with a valid cert
- [ ] `http://sohopittsburgh.com` → 301 → https apex
- [ ] `https://www.sohopittsburgh.com` → 301 → apex
- [ ] `dig +short sohopittsburgh.com @1.1.1.1` and `@8.8.8.8` show only the VPS IP
- [ ] Admin login works over the new domain (CSRF OK)
- [ ] Website form sends via smtp2go and arrives
- [ ] Restaurant email still works: send a test **to** an `@sohopittsburgh.com` mailbox from an outside account
- [ ] Old URLs from `old-site-urls.txt` redirect to sensible pages
- [ ] View source: canonical, JSON-LD, and OG URLs use `https://sohopittsburgh.com`
- [ ] Umami shows hits for the new domain
- [ ] Raise the TTL back to 1 h once stable

## Rollback

1. GoDaddy DNS: delete A `@` → VPS; restore A `@` → `76.223.105.230` and `13.248.243.5`
2. Reconnect the domain in the GoDaddy builder if it was disconnected
3. Takes effect within the lowered TTL (~10 min)

Email is unaffected either way (MX/TXT never change).

---

## Follow-ups (after cutover, separate change)

- Add DMARC: start with `_dmarc` TXT `v=DMARC1; p=none; rua=mailto:<address>` and tighten later
- Review the apex SPF with Microsoft 365 in mind. smtp2go passes through its own return-path subdomain + DKIM, so it doesn't need to be in the apex SPF
- Decide when the old GoDaddy builder plan can be cancelled (check it isn't bundled with M365)

---

## Decision log

| Date | Decision | Why |
|---|---|---|
| 2026-12-08 | The existing `/var/www/soho` install becomes prod; staging is a new clone | Client content lives in the current DB; it never moves |
| 2026-12-08 | Staging on the same VPS | Simplest and cheapest; isolation via a separate dir, DB, service, and socket |
| 2026-12-08 | `dev` → staging, `main` → prod | Matches the existing branch workflow |
| 2026-12-08 | Client edits content on prod only; staging is throwaway | Data flows down; avoids prod↔staging content merges |
| 2026-12-08 | Apex `sohopittsburgh.com` is canonical; `www` CNAME → apex + Nginx 301 | Cleaner URL; `www` CNAME already exists |
| 2026-12-08 | Cutover changes only the apex A records | MX (M365), M365 verification TXT, SPF, and smtp2go records must stay intact |
| 2026-12-08 | Old site kept on its GoDaddy builder URL instead of `old.sohopittsburgh.com` | Hosted builder; no files to move. Serves as the reference and rollback target |
| 2026-12-08 | smtp2go is outbound-only for the website; staging uses a separate smtp2go user + recipient-redirect backend | Restaurant mail stays on M365; staging must never email the restaurant or customers |
