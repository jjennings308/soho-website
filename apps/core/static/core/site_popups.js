/*
 * Site popups (docs/plans/done/site-popups.md, phase 4). The page renders every candidate popup hidden
 * (core/components/site_popup.html); this picks the first one this visitor qualifies for and shows only that one.
 *
 * What the browser remembers, per popup:  localStorage 'soho_popup_<id>' = {"until": <ms>, "closes": <n>}
 *   until   closed recently: stay away until this time (the popup's dismiss_days)
 *   closes  how many times it was closed; a subscribe popup (hide_from_subscribers) stops for good after 3 (D8)
 * and 'soho_subscribed' (set by the signup form and the confirmation page, D13).
 *
 * Qualifying, in the order the server sent them (highest priority first):
 *   a preview (manager's ?popup_preview=<id>) always; otherwise not "hide from subscribers" while subscribed, not
 *   inside its `until`, and not a subscribe popup closed 3 times.
 * Accessibility (D11): only a modal on a wide screen takes focus and keeps it inside; the slide-in card and the
 * phone bottom sheet never take focus. Escape closes any of them.
 */
function sitePopups() {
  const CLOSE_LIMIT = 3;
  const DAY_MS = 86400000;
  const phone = window.matchMedia('(max-width: 767px)');

  const read = (id) => {
    try { return JSON.parse(localStorage.getItem('soho_popup_' + id)) || {}; } catch (e) { return {}; }
  };
  const write = (id, value) => {
    try { localStorage.setItem('soho_popup_' + id, JSON.stringify(value)); } catch (e) { /* private mode */ }
  };
  const isSubscribed = () => {
    try { return !!localStorage.getItem('soho_subscribed'); } catch (e) { return false; }
  };
  const track = (name, id) => {
    if (window.umami && window.umami.track) window.umami.track(name, { id: id });  // Umami is optional (D21)
  };

  return {
    activeId: null,
    subscribed: isSubscribed(),
    popups: [],
    opener: null,

    init() {
      this.popups = [...this.$root.querySelectorAll('[data-popup]')].map((el) => ({
        el: el,
        id: Number(el.dataset.id),
        trigger: el.dataset.trigger,
        delay: Number(el.dataset.delay),
        scroll: Number(el.dataset.scroll),
        days: Number(el.dataset.dismissDays),
        hidesFromSubscribers: el.dataset.hideFromSubscribers === 'true',
        preview: el.dataset.preview === 'true',
        modal: el.dataset.style === 'modal',
      }));
      // On a phone every popup is a bottom sheet: it does not block the page, so it is not "modal" for screen readers.
      if (phone.matches) this.popups.forEach((p) => p.el.removeAttribute('aria-modal'));
      const chosen = this.popups.find((p) => this.qualifies(p));
      if (chosen) this.arm(chosen);
    },

    qualifies(p) {
      if (p.preview) return true;
      if (p.hidesFromSubscribers && this.subscribed) return false;
      const state = read(p.id);
      if (state.until && Date.now() < state.until) return false;
      if (p.hidesFromSubscribers && (state.closes || 0) >= CLOSE_LIMIT) return false;
      return true;
    },

    arm(p) {
      // A preview shows everything staff built, so it ignores this browser's own subscribed flag too: staff who
      // tested the signup would otherwise never see the button or form they are previewing.
      if (p.preview) { this.subscribed = false; this.show(p); return; }
      const byDelay = () => setTimeout(() => this.show(p), p.delay * 1000);
      const scrollable = () => document.documentElement.scrollHeight - window.innerHeight;
      if (p.trigger !== 'scroll' || scrollable() <= 0) { byDelay(); return; }  // a short page cannot be scrolled
      const check = () => {
        if ((window.scrollY / scrollable()) * 100 >= p.scroll) {
          window.removeEventListener('scroll', check);
          this.show(p);
        }
      };
      window.addEventListener('scroll', check, { passive: true });
      check();
    },

    isModal(p) {
      return p.modal && !phone.matches;
    },

    show(p) {
      if (this.activeId !== null) return;  // one popup per page view
      this.opener = document.activeElement;
      this.activeId = p.id;
      track('popup-shown', p.id);
      if (this.isModal(p)) this.$nextTick(() => p.el.focus());
    },

    active() {
      return this.popups.find((p) => p.id === this.activeId) || null;
    },

    // reason: 'button', 'escape', 'backdrop', or 'cta' / 'subscribe' when a link inside was clicked (that counts as a
    // close too, D4). Previews remember nothing.
    closeActive(reason) {
      const p = this.active();
      if (!p) return;
      if (!p.preview) {
        write(p.id, { until: Date.now() + p.days * DAY_MS, closes: (read(p.id).closes || 0) + 1 });
      }
      if (reason === 'cta') track('popup-cta', p.id);
      else if (reason === 'subscribe') track('popup-subscribe-click', p.id);
      else track('popup-closed', p.id);
      this.activeId = null;
      if (this.isModal(p) && this.opener && document.contains(this.opener) && this.opener.focus) this.opener.focus();
    },

    // Keep Tab inside an open modal.
    trapFocus(event) {
      const p = this.active();
      if (!p || !this.isModal(p)) return;
      const focusable = [...p.el.querySelectorAll('a[href], button:not([disabled]), input:not([type=hidden]), [tabindex]:not([tabindex="-1"])')]
        .filter((el) => el.offsetParent !== null);
      if (!focusable.length) { event.preventDefault(); return; }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && (document.activeElement === first || document.activeElement === p.el)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    },
  };
}
