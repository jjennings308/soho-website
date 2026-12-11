from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.core.models import SitePopup
from apps.core.popups import MAX_CANDIDATES
from apps.members.models import SoHoMember

from .test_permissions import TierTestCase

CANDIDATES = 'popup_candidates'


def popup(title='P', **kwargs):
    kwargs.setdefault('is_active', True)
    return SitePopup.objects.create(title=title, heading=f'Heading {title}', **kwargs)


def candidates(response):
    return list(response.context[CANDIDATES])


class PagesTests(TestCase):
    """Which pages get which popups (plan D5)."""

    def page(self, name, *args):
        return self.client.get(reverse(name, args=args))

    def test_home_gets_every_live_popup_whatever_show_on_says(self):
        for show_on in ('home', 'all_but_menu', 'all'):
            SitePopup.objects.all().delete()
            made = popup(show_on=show_on)
            self.assertEqual(candidates(self.page('core:home')), [made], show_on)

    def test_other_pages_follow_show_on(self):
        home_only = popup('home only', show_on='home')
        default = popup('default')
        everywhere = popup('everywhere', show_on='all')
        events = candidates(self.page('events:calendar'))
        self.assertEqual({p.pk for p in events}, {default.pk, everywhere.pk})
        self.assertNotIn(home_only, events)

    def test_menu_pages_only_get_popups_set_to_every_page(self):
        popup('default')
        everywhere = popup('everywhere', show_on='all')
        self.assertEqual(candidates(self.page('menu:full')), [everywhere])

    def test_never_on_legal_pages_or_sign_up_token_pages(self):
        popup(show_on='all')
        member = SoHoMember.objects.create(email='a@example.com', first_name='Ann', is_active=True)
        pages = [
            reverse('core:privacy'),
            reverse('core:terms'),
            reverse('core:accessibility'),
            reverse('members:unsubscribe', kwargs={'token': member.unsubscribe_token}),
            reverse('members:preferences', kwargs={'token': member.unsubscribe_token}),
            reverse('members:confirm', kwargs={'token': member.confirmation_token}),
        ]
        for url in pages:
            with self.subTest(url=url):
                self.assertEqual(candidates(self.client.get(url)), [])

    def test_error_pages_show_no_popup(self):
        popup(show_on='all')
        response = self.client.get('/no-such-page-here/')
        self.assertEqual(response.status_code, 404)
        self.assertNotContains(response, 'Heading P', status_code=404)

    def test_only_live_popups_inside_their_dates_are_offered_highest_priority_first(self):
        now = timezone.now()
        low = popup('low')
        high = popup('high', priority=5)
        popup('off', is_active=False)
        popup('later', starts_at=now + timedelta(days=1))
        popup('over', ends_at=now - timedelta(days=1))
        self.assertEqual(candidates(self.page('core:home')), [high, low])

    def test_at_most_five_candidates(self):
        for n in range(MAX_CANDIDATES + 3):
            popup(f'p{n}')
        self.assertEqual(len(candidates(self.page('core:home'))), MAX_CANDIDATES)

    def test_the_page_renders_the_top_candidate_only_and_no_popup_without_candidates(self):
        popup('low')
        popup('high', priority=5)
        html = self.page('core:home').content.decode()
        self.assertIn('Heading high', html)
        self.assertNotIn('Heading low', html)
        SitePopup.objects.all().delete()
        self.assertNotIn('sitePopup(', self.page('core:home').content.decode())

    def test_the_popup_is_in_the_base_template_so_other_pages_render_it(self):
        popup('everywhere')
        self.assertIn('Heading everywhere', self.page('events:calendar').content.decode())

    def test_partials_do_not_run_the_popup_query(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        popup()
        with CaptureQueriesContext(connection) as captured:
            self.client.post(reverse('members:subscribe'), {'email': '', 'first_name': ''})
        self.assertEqual([q['sql'] for q in captured if 'core_sitepopup' in q['sql']], [])


class StaffAndPreviewTests(TierTestCase):
    def setUp(self):
        self.popup = popup('live')
        self.off = popup('off', is_active=False)

    def home(self, **params):
        return self.client.get(reverse('core:home'), params)

    def test_logged_in_staff_see_no_popups(self):
        for make in (self.tier2, self.tier1):
            self.client.force_login(make())
            self.assertEqual(candidates(self.home()), [])
            self.client.logout()
            get_user_model().objects.all().delete()

    def test_a_manager_can_preview_any_popup_even_when_off(self):
        self.client.force_login(self.tier1())
        found = candidates(self.home(popup_preview=self.off.pk))
        self.assertEqual(found, [self.off])
        self.assertTrue(found[0].is_preview)
        self.assertIn('sitePopup(%d' % self.off.pk, self.home(popup_preview=self.off.pk).content.decode())

    def test_preview_ignores_the_schedule(self):
        ended = popup('ended', ends_at=timezone.now() - timedelta(days=3))
        self.client.force_login(self.superuser())
        self.assertEqual(candidates(self.home(popup_preview=ended.pk)), [ended])

    def test_preview_is_ignored_for_everyone_else(self):
        visitor = self.home(popup_preview=self.off.pk)
        self.assertEqual(candidates(visitor), [self.popup])
        self.assertFalse(candidates(visitor)[0].is_preview)
        self.client.force_login(self.tier2())
        self.assertEqual(candidates(self.home(popup_preview=self.off.pk)), [])

    def test_a_bad_preview_id_offers_nothing(self):
        self.client.force_login(self.tier1())
        for bad in ('99999', 'abc', ''):
            self.assertEqual(candidates(self.home(popup_preview=bad)), [])

    def test_a_previewed_popup_still_follows_show_on_for_the_page(self):
        home_only = popup('home only', show_on='home', is_active=False)
        self.client.force_login(self.tier1())
        self.assertEqual(candidates(self.client.get(reverse('events:calendar'), {'popup_preview': home_only.pk})), [])
