# Feature: "Not available today" banner for day-limited items

Status: done 2026-12-07

**Mockup:** https://claude.ai/artifact/4MVstsKa1kAFSUXaY6yaK9

## Design log

Newest first.

| Date | Decision | Who | Status |
|---|---|---|---|
| 2026-12-07 | The Promotions menu card (`promo_card`) keeps the row bar, an exception to the overlay rule. | James | current |
| 2026-12-07 | On item cards the pill sits bottom right, level with "View Details →", since top right holds the price. | James | current |
| 2026-12-07 | Menu item cards also use the corner pill instead of the row strip. | James | current |
| 2026-12-07 | The homepage hero promo cards show a corner pill, "Not today · Mon–Fri" (mockup option C), instead of the strip across the top. All hero cards get the same extra top padding, available or not, so the pill clears the centred title and the cards stay the same height; the item text stays dimmed. | James | current |
| 2026-12-06 | Availability markers on cards are overlays and never change a card's size. | James | current |
| 2026-12-04 | ~~Hero promo card: a "Not available today" strip across the top (mockup option A).~~ Replaced by the corner pill. | Claude Code, accepted by James | superseded |
| 2026-12-04 | The optional "Available tomorrow (Saturday)" wording is skipped. | James | current |
| 2026-12-04 | ~~Item cards show the row banner under the text, not an overlay on the photo: their photos are too small.~~ Replaced by the corner pill (2026-12-07). | Claude Code, accepted by James | superseded |
| 2026-12-04 | ~~Card banner sits over the top of the photo on display cards.~~ Replaced by the row banner, which was then replaced by the corner pill. | James | superseded |
| 2026-12-04 | Outside its time band an item stays hidden; only the days rule changes. | James | current |
| 2026-12-04 | Items and menus limited to certain days stay visible on off days, dimmed, with a "Not available today" banner. The homepage promo cards show it too. | James | current |

## Next task

None: the hero card and item card pills are built.

## Original spec (2026-12-04)

Kept as written; where it differs from the design log above, the log wins.

**Project:** SoHo Pittsburgh website (`jjennings308/soho-website`), branch `dev`
**Decision (James, 2026-12-04):** Items limited to certain days (desserts first, via the ticked-days fix James just made) are **no longer hidden** on off days. They stay visible, slightly dimmed, with a banner saying when they're available.
**Mockup:** https://claude.ai/artifact/4MVstsKa1kAFSUXaY6yaK9 (bar style is the chosen default)
**How to work:** Follow AGENTS.md and AGENTS.project.md. Make surgical edits. Run the release checks (`python manage.py test`), then **ask before committing**. If this doc and the code or the docs disagree, stop and flag it.

---

## Step 0: find the current logic (read before changing anything)

James's recent fix filters out day-limited items when today isn't one of their ticked days. Before editing:

- Find the days field(s) on the item model (and/or category/menu, wherever the ticks live) and the code that **excludes** items on off days. Grep `apps/menu/` for weekday/day logic, `weekday()`, `isoweekday`, `days`, and check `apps/menu/tests/test_availability.py`.
- Report back what you found (field names, where filtering happens, which views/templates are affected) **before** making changes if it differs materially from this plan.

## Changes

### 1. Model: single source of truth (item model)

Add to the model that holds the ticked days (per the "logic lives on the model" principle, like `display_price`):

- `is_available_today` (property): `True` if no days are ticked (= every day), or today's weekday is ticked. Use `django.utils.timezone.localdate()` so it follows `TIME_ZONE`, not server UTC.
- `available_days_display` (property): readable list of ticked days in week order (Mon→Sun).
  - 1 day: `"Saturday"`; 2 days: `"Saturday and Sunday"`; 3+ consecutive: `"Friday–Sunday"`; 3+ non-consecutive: `"Tue, Thu, Sat"`.
  - Empty string when no days ticked (every day).
- Optional nicety: if tomorrow is the next available day, `available_days_display` callers may show "Available tomorrow (Saturday)". Only add if trivial; otherwise skip.

### 2. Stop hiding, start flagging (views/querysets)

- Remove the off-day **exclusion** from the querysets/views that currently hide these items (menu page and wherever the display cards are built). Keep every other filter (active, etc.) as is.
- If the exclusion lives in a shared helper used by something that *should* still hide off-day items (e.g. a homepage slot that only shows what's orderable today), flag it and ask rather than changing it.

### 3. Shared partial: `_availability_banner.html`

One partial, two variants, so the menu rows and the cards don't duplicate markup (see technical-learnings: duplicated template logic must be fixed in each copy, so avoid it):

```django
{# usage: {% include "menu/partials/_availability_banner.html" with item=item variant="row" %} #}
{% if not item.is_available_today %}
  {% if variant == "card" %}
  <div class="absolute inset-x-0 top-0 z-10 px-3.5 py-2 avail-banner avail-banner--card">
    <strong class="block text-[13px] uppercase tracking-wider">Not available today</strong>
    <span class="text-[13px]">Available {{ item.available_days_display }}</span>
  </div>
  {% else %}
  <div class="mt-2 flex items-center gap-2.5 rounded-md px-3.5 py-2.5 text-sm avail-banner avail-banner--row">
    <svg ... aria-hidden="true"><!-- calendar stroke icon --></svg>
    <span><strong>Not available today</strong> — Available {{ item.available_days_display }}</span>
  </div>
  {% endif %}
{% endif %}
```

Put the path wherever the existing menu partials live; match conventions.

### 4. Templates

- **Menu page item rows:** include the partial with `variant="row"` below the description. Add a dim class to the row's name/description/price when `not item.is_available_today` (mockup uses ~55% opacity; the banner itself is **not** dimmed).
- **Display cards:** the image wrapper must be `position: relative` (`relative`); include the partial with `variant="card"` **inside** that wrapper, after the `<img>`. The banner is absolutely positioned **over** the photo (z-index above it), top edge. It must **not** take layout space or shrink the image. Dim the card body text, not the banner.
- Check every template that renders these items (menu page, card partials, any promo/specials card that can show a dessert). Remember promo and main-menu template hierarchies are intentionally separate. Apply to each that shows day-limited items and list them in your summary.

### 5. Styles

- Use existing theme tokens, not hard-coded hex: card banner = accent background (gold-ish) at ~94% opacity with dark text; row banner = subtle tinted surface with accent border and accent-colored "Not available today". Define `.avail-banner--row` / `.avail-banner--card` in `input.css` (reused across pages) using `var(--color-…)` tokens. If a token with alpha is awkward, use `color-mix(in srgb, var(--token) 94%, transparent)`.
- Text contrast ≥ 4.5:1 on both variants.

### 6. Tests (`apps/menu/tests/test_availability.py` or nearby)

- `is_available_today`: no days ticked → True; today ticked → True; today not ticked → False. Freeze the date (patch `timezone.localdate` or use a fixed date) so tests don't depend on the real weekday.
- `available_days_display`: one day, two days, consecutive range, non-consecutive list, none.
- View test: on an off day the item **is present** in the menu page response and the response contains "Not available today" and the days text; on an on day the banner text is absent.
- Update/replace any existing test that asserted off-day items are **hidden**.

---

## Done when

- Release checks pass.
- On dev (pick a day a dessert isn't ticked, or temporarily tick only other days): the dessert shows on the menu page with the row banner and dimmed text; on display cards the banner sits over the top of the photo and the photo is the same size as on other cards.
- Items with no days ticked, and items available today, look exactly as before.
- Summarize the diff (list every template touched), then **ask James before committing**. Suggested commits: (1) model properties + tests, (2) view change + partial + templates + CSS.
