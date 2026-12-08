# Social post links: a hand-kept list that feeds the social pages

Status: done 2026-12-07

**Related:** `docs/plans/social-app.md` (the concept pages `/social/a|b|c/`).

## Design log

Newest first.

| Date | Decision | Who | Status |
|---|---|---|---|
| 2026-12-07 | TikTok uses its Embed Player iframe (`tiktok.com/player/v1/<id>`), no script: a TikTok post entered on production showed only its fallback link, as browsers' tracking protection often blocks TikTok's `embed.js`. | Claude Code, after James's report | current |
| 2026-12-07 | ~~Each platform's embed script (Instagram, TikTok, X) loads from the platform, not vendored~~ — TikTok's script was dropped (row above); Instagram and X still load theirs from the platform, not vendored: the platforms serve them and they can't be pinned. Same as the Instagram embed before this plan. Facebook uses its plugin iframe, no SDK. | Claude Code, per the approved plan | current (TikTok part superseded) |
| 2026-12-07 | The social pages show the **newest 6** links. | James | current |
| 2026-12-07 | Links past the newest 6 are **hidden, not deleted**: they stay in the list marked "Not shown" and come back if a newer one is hidden or removed. | James | current |
| 2026-12-07 | ~~Adding a link past the limit deletes the oldest.~~ Not chosen: older links stay. | James | not chosen |
| 2026-12-07 | Platforms: **Instagram, Facebook, TikTok and X**. | James | current |
| 2026-12-07 | Staff add links with a **paste box plus a list** (newest at the bottom), not one big text box. | James | current |
| 2026-12-07 | ~~One big text box, one link per line.~~ Not chosen. | James | not chosen |
| 2026-12-07 | A hand-kept list of post links comes before any social media API sync. | James | current |

## Spec

Staff open a post on Instagram, Facebook, TikTok or X, copy its link from the address bar and paste it into the staff
portal. Links are added at the bottom of the list (easier than pushing everything down). The social pages show the
newest 6 active links, newest first.

### Phase 1: model, link checking, staff page (branch `social-posts-1`)

- **`SocialPost`** (`apps/social/models.py`): `url` (canonical, unique), `platform` (`SocialChannel.Platform`; only
  instagram, facebook, tiktok, x), `post_id`, `kind` (post / video, for Facebook), `is_active` (Hide). Ordered
  oldest first; `SocialPost.shown()` gives the newest `SHOW_COUNT` (6) active, newest first.
- **`apps/social/post_links.py`**: `parse_post_url(text)` checks and cleans a pasted link without any network call.
  Accepted: Instagram `/p|reel|tv/<id>`; Facebook `/<page>/posts/<id>`, `permalink.php?story_fbid=`,
  `/photo?fbid=`, `/<page>/videos/<id>`, `/reel/<id>`, `/watch/?v=`; TikTok `/@user/video/<id>`; X / Twitter
  `/<user>/status/<id>`. Refused with "open the post and copy the link from the address bar": share and short links
  (`vm.tiktok.com`, `t.co`, `fb.watch`, `facebook.com/share/…`, `instagr.am`). Profiles and other sites are refused.
  Tracking query strings are dropped.
- **Staff page** `/staff/social-posts/` (`staff:social_posts`, managers; Content nav, after Reviews): paste box + Add;
  the list oldest at the top, each row with platform, link, Shown / Not shown, Hide / Show and Remove (inline
  confirm). POST/redirect/GET. Help topic and page tip.
- **Seed:** `seed_social` adds the post that is hard-coded today (`FEATURED_POST_URL`).

### Phase 2: show them on the concept pages (branch `social-posts-2`)

- Concepts A and C show the newest 6 as each platform's official embed (Instagram `embed.js`, X `widgets.js`,
  Facebook's plugin iframe, TikTok's Embed Player iframe); each script once, only when a post of that platform is shown; a "View this
  post on …" link without JavaScript. With no posts, today's placeholder tiles stay. `FEATURED_POST_URL` goes.

## Next task

None: phases 1 and 2 are built (2026-12-07). Browser check on production:

- TikTok: checked by James 2026-12-07 (the Embed Player shows the video).
- Instagram, Facebook, X: not yet checked.
