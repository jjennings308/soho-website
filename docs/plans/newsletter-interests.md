# Newsletter interests

Status: in progress (phase 3 built, awaiting approval)

**Goal:** People who join the mailing list can tick what they want to hear about (Events, Weekly features, …) on the
page the confirmation link opens, and staff can send a newsletter to just the people interested in a topic.

## Decisions (James, 2026-12-10)

- Interests **choose each newsletter's audience**.
- The list of interests is **staff-editable** (add, rename, reorder, hide) in the staff portal.
- **Ticking nothing means "send me everything"**, so no existing member is cut off.
- People can **change their choices later** from a link in every newsletter.
- The tick boxes are on the page the confirmation link opens, not inside the confirmation email; the signup form
  (name and email) is unchanged. *Ask James: confirm this reading.*

## Data model (`apps/members/models.py`, one migration per model change)

- `Interest`: `name`, `slug` (generated when empty, never changes on rename), `description` (optional one line shown
  under the box), `display_order`, `is_active`. Staff hide rather than delete. `db_table='members_interest'`.
- `SoHoMember.interests`: many-to-many, blank.
- `Newsletter.interests`: many-to-many, blank. Empty means everyone, which is also what every already-sent newsletter
  means.
- Starter list from the idempotent command `manage.py seed_interests`: Events, Weekly features, Menu updates, Game
  days, Special offers. Run once on the server and on staging after the release.

## Who receives a newsletter (`apps/members/newsletter.py`, `audience()`)

Active, subscribed members. If the newsletter has no interests, that's everyone. Otherwise members who ticked **any**
of its interests **plus** members who ticked **nothing**, each counted once. An interest hidden later still counts for
members who ticked it earlier.

## Phases (one branch and PR each; stop for approval after each)

1. **Data, sending and admin** (`newsletter-interests-data`): models, migrations, `audience()`, `seed_interests`,
   Django admin, tests. Nothing visible to the public.
2. **Public pages** (`newsletter-interests-public`): the preferences form and page, the tick boxes on the confirmation
   page, the "Choose what you hear about" link in newsletters, styling, tests.
3. **Staff portal** (`newsletter-interests-staff`): the interests list, add and edit; the audience picker on compose
   and edit; the recipient count on the newsletter page; help text and tests.

## Next task

Phase 1 (PR #54, branch `newsletter-interests-data`): models, migrations 0002–0004, `audience()`, `seed_interests`,
admin, 19 tests. After it is merged and released, James runs `manage.py seed_interests` on the server and on staging
(as `www-data`, from the app folder).

Phase 2 is built on `newsletter-interests-public` (2026-12-10): preferences page, tick boxes on the confirmation page,
"Choose what you hear about" link in every newsletter, styles, tests. Stage with `scripts/stage.sh newsletter-interests-public`
after Phase 1's branch is merged or alongside it (it builds on Phase 1's migrations). James tested it on staging: good.

Phase 3 is built on `newsletter-interests-staff` (2026-12-10): Interests page, add/edit, audience tick boxes on compose and
edit, audience and count on the newsletter page, Duplicate copies the audience, help text, 14 tests. Stage with
`scripts/stage.sh newsletter-interests-staff`. Last step: after all three PRs are merged and released, run `seed_interests`
on production, then set the plan to done and move it to `docs/plans/done/`.

## Design log

Newest first.

| Date | Decision | Who | Status | Why |
|---|---|---|---|---|
| 2026-12-10 | Interest pages are manager-only (Tier 1), like the rest of the Newsletter section; the plan said Tier 2 would see them read-only | Claude, James confirmed 2026-12-10 | current | Tier 2 already gets 403 on every newsletter page; one rule is simpler |
| 2026-12-10 | Duplicate copies a newsletter's audience | Claude, James confirmed 2026-12-10 | current | A copy of a targeted newsletter is normally targeted the same way |
| 2026-12-10 | Ticking nothing means every newsletter | James | current | Nobody already on the list stops receiving mail |
| 2026-12-10 | Staff-editable interest list (a model), hidden rather than deleted | James | current | Staff can change topics without a release; hiding keeps what people already ticked |
| 2026-12-10 | Interests choose each newsletter's audience; people can change them from a newsletter link | James | current | Targeting is the point; a link in every email keeps choices current |
| 2026-12-10 | ~~Record interests only, every newsletter still to everyone~~ | James | not chosen | Targeting was wanted from the start |
| 2026-12-10 | ~~Fixed list of interests in code~~ | James | not chosen | Every change would need a release |
