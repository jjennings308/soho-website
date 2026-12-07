# New `social` app + three social page concepts (/social/a, /social/b, /social/c)

**Project:** SoHo Pittsburgh website (`jjennings308/soho-website`), branch `dev`
**Goal:** Create a `social` Django app that owns the restaurant's social channel data. Then build three alternative social page designs at `/social/a/`, `/social/b/` and `/social/c/` so the client can compare them on the dev/staging site and pick one.
**Design reference:** https://claude.ai/artifact/UEgucRS1Wtdj7vEz2hi5wb (boards A, B, C). The layouts below are the spec. Colors and fonts in the mockups were guesses: **use the site's real theme tokens and fonts** unless a concept below says otherwise.
**How to work:** Follow AGENTS.md and AGENTS.project.md. Work in the phases below and **stop for James's confirmation at the end of each phase**. Make surgical edits to existing files. Run the release checks (`python manage.py test`), then **ask before committing**. If this doc and the code or the docs disagree, stop and flag it.

---

## Phase 0: Look before building (no code changes)

Read and report back briefly on:

- docs/architecture/README.md, and how existing apps are laid out (`apps/<name>/`, app config naming, where templates and tests live).
- How app URLs are included in the root urlconf, and the namespace convention.
- `base.html`: block names (`title`, `extra_css`, `extra_head`/meta, `content`, etc.), the header/nav and footer partials, and whether there's a robots/meta block.
- `theme.css` / `input.css`: the color and font custom properties available (`--color-*`, font families).
- `tailwind.config.js` `content` globs. Do they already cover `apps/*/templates/**`?
- Whether any model or setting already holds social URLs, the address, phone or hours (footer, JSON-LD, reservations bar). **Don't duplicate them. Flag them.**
- How `ContentGroup` / `ContentSlot` / `ContentBlock` is used by the About page, and how a template fetches a group.
- The existing pattern for template tags vs. view context (see technical-learnings: a template tag when the view has no opinion).

---

## Phase 1: The `social` app (models, admin, seed data)

Create `apps/social/` following the existing app conventions, and add it to `INSTALLED_APPS`.

### Models

**`SocialChannel`**: one row per social presence. It's the single source of truth for every place a social link appears.

| field | type | notes |
|---|---|---|
| `platform` | CharField, choices | `instagram`, `facebook`, `tiktok`, `google`, `yelp`, `x`, `other` |
| `label` | CharField | Display name, e.g. "Instagram" |
| `handle` | CharField, blank | e.g. `@sohopittsburgh` |
| `url` | URLField | |
| `blurb` | CharField(200), blank | "What you'll find here" line (concept A) |
| `cta_label` | CharField(40), blank | e.g. "Follow on Instagram" |
| `order` | PositiveIntegerField | default 0 |
| `is_active` | BooleanField | default True |
| `show_in_footer` | BooleanField | default True (for later use) |

`Meta.ordering = ["order", "label"]`. `__str__` returns the label. Add a custom manager or queryset with `.active()`.

**`QuickLink`**: the buttons on the link-in-bio hub (concept B).

| field | type | notes |
|---|---|---|
| `label` | CharField | e.g. "Tonight's Specials" |
| `url` | CharField | Accepts an absolute URL **or** a site path (`/menu/`). Validate that it starts with `/` or `http`. |
| `note` | CharField(40), blank | Small right-aligned hint, e.g. "Updated daily" |
| `is_primary` | BooleanField | The filled accent button (Reserve). At most one should be primary; enforce it in `clean()`. |
| `order` / `is_active` | | Same as above |

Don't build a feed or post model yet. The Instagram feed sync is a later phase (see bottom).

### Admin

Register both models with `list_display`, `list_editable` on `order` and `is_active`, and `list_filter` on `platform` / `is_active`.

### Template tag

`apps/social/templatetags/social_tags.py` with `{% get_social_channels as channels %}` (active channels, ordered), so the footer and JSON-LD can use it later without involving any view.

### Seed command

`python manage.py seed_social`. It must be idempotent (`update_or_create` keyed on `platform` / `label`). It creates:

- Channels for Instagram, Facebook, TikTok and Google, with **placeholder** handles and URLs that are obviously fake (e.g. `https://www.instagram.com/REPLACE_ME/`). Copy the blurbs and CTAs from concept A below.
- Quick links: Reserve a Table (primary), Tonight's Specials, Full Menu, Happy Hour, Order Delivery, Upcoming Events, Directions & Parking. Point them at the real site URLs where those pages exist (use `reverse()` names you found in Phase 0) and `#` otherwise.

### Tests (`apps/social/tests/`)

- `.active()` excludes inactive rows, and ordering is respected.
- `QuickLink.clean()` rejects a second primary link and rejects bad URL formats.
- `seed_social` run twice gives the same row counts.
- The template tag returns only active channels.

**Stop here.** Summarize the changes and ask before committing. Suggested commit: `social: add app, SocialChannel/QuickLink models, admin, seed command`.

---

## Phase 2: The three concept pages

### Routing and views

- `apps/social/urls.py` with `app_name = "social"`, and routes `a/`, `b/`, `c/` (names `concept_a`, `concept_b`, `concept_c`). Include it at `social/` in the root urlconf. With `APPEND_SLASH`, `/social/a` redirects to `/social/a/`, which is fine.
- Simple class-based views (`TemplateView` subclasses or one view with a `concept` kwarg, whichever matches house style). Pass `channels` and `quick_links` (active, ordered) in the context. The view owns this data because the page layout depends on it.
- These are **review pages**. Each one must render `<meta name="robots" content="noindex, nofollow">` through the base template's head block, and none may be added to the sitemap or nav. Leave a `# TODO: pick one concept, move to /social/, remove the others` comment in `urls.py`.

### Shared pieces

- `social/partials/channel_icon.html`: a simple inline stroke SVG per `platform` (a camera for Instagram, people for Facebook, a play button for TikTok, a star for Google, a fallback link icon). Add `aria-hidden="true"` and use `currentColor`. Official brand marks can replace these later if the client supplies them.
- `social/partials/photo_placeholder.html`: a dashed tile with a centered uppercase label such as "[Cocktail photo]" and an optional caption bar. Use it for all post and video slots.
- CSS: page-specific styles go in `{% block extra_css %}` with scoped prefixes `.soc-a-`, `.soc-b-`, `.soc-c-` (house rule). Prefer Tailwind utilities with `var(--token)` values. Confirm the Tailwind `content` globs include the new templates and rebuild the CSS.
- Placeholder copy goes in square brackets (`[STREET ADDRESS]`, `[11 PM]`). If Phase 0 found real address, phone or hours data, use it instead.
- Every layout must work at phone width: grids collapse (`repeat(auto-fit, minmax(...))` or responsive Tailwind columns), button rows wrap, touch targets are at least 44px.

### Concept A: "The Social Wall" (`social/concept_a.html`, extends `base.html`)

Uses the site's normal header, nav and footer, and the dark site theme.

1. **Intro**, centered: eyebrow "SoHo on Social"; serif headline "Our kitchen, our bar, our North Shore — as it happens."; one line of supporting copy. Make this text a `ContentGroup` (slug `social-intro`) using the existing content system, so the client can edit it. Fall back to the copy above if the group is missing.
2. **Channel cards**: a responsive grid (4 across on desktop) with one card per `SocialChannel`. Each card has an icon in a square outline, the label, the handle in accent color, the blurb, and a full-width outline button with `cta_label` linking to `url` (`target="_blank" rel="noopener"`).
3. **"Latest on Instagram"** header with a "See all on Instagram →" link to the Instagram channel URL. Below it, 8 square placeholder tiles (4×2) with caption bars. Underneath, a small muted note: "Posts load automatically from Instagram." (It isn't wired up yet; that's the later phase.)
4. **"Tag us #[SoHoPGH]" band**: a raised-surface strip with a short line of copy and two buttons: "Leave a Google Review" (accent, Google channel URL) and "Check in on Facebook" (outline).
5. **Email signup**: headline "Not on social? Get it by email.", one line of copy, an email input with a visually hidden `<label>`, and a "Sign Up" button. **There's no backend.** The form has no action and a `# TODO`, and nothing gets saved.

### Concept B: "Link-in-Bio Hub" (`social/concept_b.html`, **standalone**, does not extend `base.html`)

A phone-first page meant to be the link in the restaurant's Instagram/TikTok bio and the target of a table-tent QR code. Give it its own minimal `<head>` (site CSS, fonts, favicon, the noindex meta). On desktop, center it in a column about 420px wide on the dark background.

1. A circular logo badge (use the real logo through the media manager if one exists, otherwise "SoHo" in the serif font), "SoHo Pittsburgh", "Bar & grille on the North Shore", and an "Open now · until [11 PM]" status line with a green dot. If Phase 0 found real hours data, compute open/closed server-side. Otherwise render the static placeholder.
2. Stacked full-width buttons from `QuickLink`: the primary one is filled with the accent color, the rest are outlined dark buttons with the label on the left and `note` muted on the right.
3. A row of square icon buttons, one per `SocialChannel`, each with an `aria-label`.
4. A small footer line: address · city · phone.

### Concept C: "On the North Shore" (`social/concept_c.html`, extends `base.html`)

An editorial "What's Happening" page in a **light** palette: cream background `#F4EFE6`, ink `#1C1A17`, oxblood accent `#7A2E2A`. Scope these as custom properties on a `.soc-c-page` wrapper rather than changing global tokens, and leave the site header and footer as they are.

1. **Hero**: a two-column layout that stacks on mobile. On the left, a 16:10 video placeholder with a round play badge and a "This week's reel" tag. On the right, the eyebrow "On the North Shore", the serif headline "What's happening at SoHo", one line of copy, and outlined chips linking to each channel.
2. **"Coming up" band** (dark background): the heading plus "All events on Facebook →", and 3 event cards, each with a date block (month and day) on the left, then title, time and a "Details & RSVP" link. Use a **hard-coded placeholder list in the view** for now. A real `events` app is a separate decision. Don't create one.
3. **Two columns** (feed, then sidebar on mobile):
   - **"From our feed"**: 6 cards in a 3×2 grid, each with a 4:5 photo placeholder, then a "INSTAGRAM · 2h" source line in accent color and a caption. Mix the sources (Instagram/TikTok/Facebook). Use placeholder data from the view.
   - **Sidebar**: three white cards. "Game days" (copy plus a link to the menu), "Loved your visit?" ("Rated [X.X] on Google from [N] reviews" plus a link to write a Google review), and "Find us" (each channel and its handle, plus the hashtag).

### Tests

- Each of `/social/a/`, `/social/b/` and `/social/c/` returns 200 and uses the expected template.
- Each page contains the noindex meta.
- An active channel's handle appears on A and C. An inactive channel's doesn't.
- B renders the primary quick link exactly once with the primary styling class.

**Stop here.** Summarize the changes and ask before committing. Suggested commit: `social: add concept pages A/B/C for client review`.

---

## Deploy (after James approves and merges to `main`)

On the server, after pulling:

```bash
sudo -u www-data /var/www/soho/.venv/bin/python manage.py migrate
sudo -u www-data /var/www/soho/.venv/bin/python manage.py seed_social
sudo -u www-data /var/www/soho/.venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart soho.service
```

Then replace the placeholder handles and URLs in the admin with the client's real accounts.

---

## Not in this plan (later, once the client picks a concept)

- Move the chosen concept to `/social/`, delete the other two templates and routes, and remove the noindex. Keep B at a short path (e.g. `/links/`) if it's kept alongside A or C.
- Use `get_social_channels` for the site footer icons and the `sameAs` array in the Restaurant JSON-LD in `base.html`.
- Before any feed sync: a hand-kept list of post links staff paste in (`docs/plans/social-posts.md`, James 2026-12-07).
- Instagram feed sync: a `SocialPost` model, a management command on a timer that fetches and caches posts and images, long-lived token refresh, and a fallback to the static tiles when the API fails. Instagram's API requires a Business/Creator account linked to a Facebook Page. Confirm the client has one.
- Real events (an `events` app managed in the Django admin) if concept C is chosen.
- Make the email signup work (pick a provider first).

## Done when

- The release checks pass.
- On dev, `/social/a/`, `/social/b/` and `/social/c/` render, match the layouts above, and work at phone width.
- Changing a channel's handle or order in the admin updates all three pages.
- Nothing outside the new app changed except `INSTALLED_APPS`, the root urlconf, and (if needed) the Tailwind `content` globs.
