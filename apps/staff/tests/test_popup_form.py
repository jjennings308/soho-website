from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from apps.core.models import SitePopup
from apps.core.services import duplicate_popup
from apps.media.models import MediaItem
from apps.members.models import SignupSource, SoHoMember

from .test_permissions import TierTestCase

FULL = {
    'title': 'Gift cards',
    'heading': 'Give the gift of great food',
    'body': '<p>Buy <strong>now</strong></p>',
    'cta_label': 'Buy',
    'cta_url': 'https://example.com/gift',
    'subscribe_mode': 'button',
    'hide_from_subscribers': 'on',
    'bg_color': '#000000',
    'text_color': '#ffffff',
    'primary_color': '#112233',
    'accent_color': '#445566',
    'style': 'slide_in',
    'trigger': 'scroll',
    'show_delay': 4,
    'scroll_percent': 60,
    'show_on': 'home',
    'dismiss_days': 7,
    'priority': 5,
    'starts_at': '2026-12-01T09:00',
    'ends_at': '2026-12-31T22:30',
}


class PopupEditorTests(TierTestCase):
    def setUp(self):
        self.client.force_login(self.tier1())

    def test_add_saves_every_field(self):
        image = MediaItem.objects.create(name='Card', owner_type='staff', media_type='image')
        response = self.client.post(reverse('staff:popup_add'), {**FULL, 'image': image.pk})
        popup = SitePopup.objects.get()
        self.assertRedirects(response, reverse('staff:popup_edit', args=[popup.pk]))
        self.assertEqual(
            (popup.title, popup.heading, popup.cta_label, popup.cta_url, popup.image),
            ('Gift cards', 'Give the gift of great food', 'Buy', 'https://example.com/gift', image),
        )
        self.assertEqual(
            (popup.subscribe_mode, popup.hide_from_subscribers, popup.style, popup.trigger, popup.show_on),
            ('button', True, 'slide_in', 'scroll', 'home'),
        )
        self.assertEqual((popup.show_delay, popup.scroll_percent, popup.dismiss_days, popup.priority), (4, 60, 7, 5))
        self.assertEqual((popup.primary_color, popup.accent_color), ('#112233', '#445566'))
        self.assertIn('<strong>now</strong>', popup.body)
        self.assertEqual((timezone.localtime(popup.starts_at).hour, timezone.localtime(popup.ends_at).minute), (9, 30))
        self.assertFalse(popup.is_active)  # starts switched off
        self.assertEqual(popup.signup_source.slug, f'popup-{popup.pk}')

    def test_edit_saves_and_shows_current_values(self):
        popup = SitePopup.objects.create(title='T', heading='H', subscribe_mode='form', trigger='scroll')
        page = self.client.get(reverse('staff:popup_edit', args=[popup.pk])).content.decode()
        self.assertRegex(page, r'<option value="form" selected>')
        self.assertRegex(page, r'<option value="scroll" selected>')
        self.client.post(reverse('staff:popup_edit', args=[popup.pk]), {**FULL, 'title': 'Renamed'})
        popup.refresh_from_db()
        self.assertEqual((popup.title, popup.priority), ('Renamed', 5))

    def test_end_before_start_and_bad_scroll_percent_are_refused(self):
        response = self.client.post(
            reverse('staff:popup_add'),
            {**FULL, 'starts_at': '2026-12-31T10:00', 'ends_at': '2026-12-01T10:00', 'scroll_percent': 5},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SitePopup.objects.count(), 0)
        self.assertContains(response, 'The end must be after the start.')
        self.assertContains(response, 'Choose a number from 10 to 90.')

    def test_a_picture_that_is_not_a_staff_image_is_refused(self):
        video = MediaItem.objects.create(name='Clip', owner_type='staff', media_type='video')
        response = self.client.post(reverse('staff:popup_add'), {**FULL, 'image': video.pk})
        self.assertEqual(SitePopup.objects.count(), 0)
        self.assertEqual(response.status_code, 200)

    def test_read_only_staff_are_refused(self):
        popup = SitePopup.objects.create(title='T', heading='H')
        self.client.force_login(self.tier2())
        for name, args in [('popups', []), ('popup_add', []), ('popup_edit', [popup.pk])]:
            self.assertEqual(self.client.get(reverse(f'staff:{name}', args=args)).status_code, 403)
        for name, args in [('popup_preview', []), ('popup_copy', [popup.pk]), ('popup_add', [])]:
            self.assertEqual(self.client.post(reverse(f'staff:{name}', args=args), FULL).status_code, 403)
        self.assertEqual(SitePopup.objects.count(), 1)


class PopupPreviewTests(TierTestCase):
    def setUp(self):
        self.client.force_login(self.tier1())
        self.url = reverse('staff:popup_preview')

    def test_returns_the_real_component_for_unsaved_values_and_saves_nothing(self):
        response = self.client.post(self.url, {**FULL, 'subscribe_mode': 'form'})
        html = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertIn('Give the gift of great food', html)
        self.assertIn('site-popup--slide_in', html)
        self.assertIn('data-preview="true"', html)
        self.assertIn('name="first_name"', html)  # the signup form is there
        self.assertEqual(SitePopup.objects.count(), 0)

    def test_an_invalid_form_still_draws_something(self):
        response = self.client.post(self.url, {'heading': 'Only a heading', 'style': 'nonsense', 'priority': 'x'})
        self.assertContains(response, 'Only a heading')
        self.assertContains(response, 'site-popup--modal')  # the model default stands in for the bad value

    def test_the_signup_form_in_a_preview_uses_the_saved_popups_source(self):
        popup = SitePopup.objects.create(title='T', heading='H')
        response = self.client.post(self.url, {**FULL, 'subscribe_mode': 'form', 'popup_id': popup.pk})
        self.assertContains(response, f'name="src" value="popup-{popup.pk}"')

    def test_blocks_signups_and_navigation_inside_the_frame(self):
        html = self.client.post(self.url, FULL).content.decode()
        self.assertIn("addEventListener('submit'", html)

    def test_needs_a_manager_and_a_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(self.url, FULL).status_code, 302)
        self.client.force_login(self.tier2())
        self.assertEqual(self.client.post(self.url, FULL).status_code, 403)


class PopupListTests(TierTestCase):
    def setUp(self):
        self.client.force_login(self.tier1())
        self.now = timezone.now()

    def make(self, title, **kwargs):
        return SitePopup.objects.create(title=title, heading=title, **kwargs)

    def test_status_for_each_date_case(self):
        day = timedelta(days=1)
        cases = {
            'live': self.make('a', is_active=True),
            'live ': self.make('b', is_active=True, starts_at=self.now - day, ends_at=self.now + day),
            'scheduled': self.make('c', is_active=True, starts_at=self.now + day),
            'expired': self.make('d', is_active=True, ends_at=self.now - day),
            'off': self.make('e', is_active=False, starts_at=self.now + day),
        }
        for expected, popup in cases.items():
            self.assertEqual(popup.status(), expected.strip(), popup.title)

    def test_list_sorts_by_status_then_priority_and_counts_sign_ups(self):
        day = timedelta(days=1)
        off = self.make('off', priority=99)
        expired = self.make('expired', is_active=True, ends_at=self.now - day)
        scheduled = self.make('scheduled', is_active=True, starts_at=self.now + day)
        low = self.make('low', is_active=True, priority=1)
        high = self.make('high', is_active=True, priority=7)
        SoHoMember.objects.create(email='a@example.com', first_name='A', source=high.signup_source)
        SoHoMember.objects.create(email='b@example.com', first_name='B', source=high.signup_source)
        response = self.client.get(reverse('staff:popups'))
        popups = response.context['popups']
        self.assertEqual([p.pk for p in popups], [high.pk, low.pk, scheduled.pk, expired.pk, off.pk])
        self.assertEqual(popups[0].signup_count, 2)
        self.assertEqual([p.status_name for p in popups], ['Live', 'Live', 'Scheduled', 'Expired', 'Off'])
        self.assertContains(response, 'Duplicate')

    def test_list_query_count_does_not_grow(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        url = reverse('staff:popups')

        def queries():
            with CaptureQueriesContext(connection) as context:
                self.client.get(url)
            return len(context)

        self.make('one', is_active=True)
        self.client.get(url)  # warm caches
        before = queries()
        for n in range(4):
            self.make(f'more {n}', is_active=True)
        self.assertEqual(queries(), before)

    def test_switching_on_leaves_the_others_on(self):
        a = self.make('a', is_active=True)
        b = self.make('b')
        self.client.post(reverse('staff:popup_toggle', args=[b.pk]))
        a.refresh_from_db()
        b.refresh_from_db()
        self.assertTrue(a.is_active and b.is_active)


class PopupDuplicateTests(TierTestCase):
    def setUp(self):
        self.client.force_login(self.tier1())

    def test_copy_has_every_setting_a_new_source_and_is_off(self):
        original = SitePopup.objects.create(
            title='Gift cards',
            heading='H',
            body='<p>x</p>',
            subscribe_mode='form',
            style='slide_in',
            priority=3,
            dismiss_days=30,
            is_active=True,
        )
        response = self.client.post(reverse('staff:popup_copy', args=[original.pk]))
        copy = SitePopup.objects.exclude(pk=original.pk).get()
        self.assertRedirects(response, reverse('staff:popup_edit', args=[copy.pk]))
        self.assertEqual(copy.title, 'Gift cards (copy)')
        self.assertFalse(copy.is_active)
        self.assertEqual(
            (copy.heading, copy.body, copy.subscribe_mode, copy.style, copy.priority, copy.dismiss_days),
            ('H', '<p>x</p>', 'form', 'slide_in', 3, 30),
        )
        self.assertEqual(copy.signup_source.slug, f'popup-{copy.pk}')
        self.assertNotEqual(copy.signup_source.pk, original.signup_source.pk)
        self.assertEqual(SignupSource.objects.filter(popup__in=[original, copy]).count(), 2)
        original.refresh_from_db()
        self.assertTrue(original.is_active)

    def test_a_long_title_still_fits(self):
        original = SitePopup.objects.create(title='x' * 100, heading='H')
        copy = duplicate_popup(original)
        self.assertEqual(len(copy.title), 100)
        self.assertTrue(copy.title.endswith(' (copy)'))
