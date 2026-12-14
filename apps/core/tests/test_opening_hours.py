import datetime
import json
import re
import zoneinfo

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase
from django.urls import reverse

from apps.content.models import ContentGroup, ContentSlot
from apps.core.context_processors import opening_hours
from apps.core.hours import OpeningWeek, format_time
from apps.core.models import OpeningHours, SiteSettings
from apps.staff.permissions import MANAGER_GROUP

User = get_user_model()
EASTERN = zoneinfo.ZoneInfo('America/New_York')
T = datetime.time


def at(day, hour, minute=0):
    """An Eastern time in the week of Monday 2026-11-30 (day 0 = Monday)."""
    return datetime.datetime(2026, 11, 30, hour, minute, tzinfo=EASTERN) + datetime.timedelta(days=day)


def week():
    return OpeningWeek.load()


class SeedTests(TestCase):
    """Migration core/0051 fills the table with the hours the site showed before."""

    def test_seven_days_with_current_hours(self):
        self.assertEqual(OpeningHours.objects.count(), 7)
        self.assertEqual(
            week().lines,
            [
                ('Sunday – Thursday', '11 AM – 11 PM'),
                ('Friday & Saturday', '11 AM – 12 AM'),
            ],
        )


class ModelTests(TestCase):
    def test_open_day_needs_both_times(self):
        row = OpeningHours(weekday=0, opens=T(11), closes=None)
        with self.assertRaises(ValidationError):
            row.clean()

    def test_equal_times_refused(self):
        with self.assertRaises(ValidationError):
            OpeningHours(weekday=0, opens=T(11), closes=T(11)).clean()

    def test_closed_day_needs_no_times(self):
        OpeningHours(weekday=0, is_closed=True).clean()

    def test_overnight(self):
        self.assertTrue(OpeningHours(weekday=0, opens=T(11), closes=T(0)).overnight)
        self.assertTrue(OpeningHours(weekday=0, opens=T(18), closes=T(2)).overnight)
        self.assertFalse(OpeningHours(weekday=0, opens=T(11), closes=T(23)).overnight)


class LinesTests(TestCase):
    def test_format_time(self):
        self.assertEqual(format_time(T(0)), '12 AM')
        self.assertEqual(format_time(T(12)), '12 PM')
        self.assertEqual(format_time(T(23, 30)), '11:30 PM')

    def test_closed_day_splits_the_run(self):
        OpeningHours.objects.filter(weekday=1).update(is_closed=True)  # Tuesday
        self.assertEqual(
            week().lines,
            [
                ('Sunday & Monday', '11 AM – 11 PM'),
                ('Tuesday', 'Closed'),
                ('Wednesday & Thursday', '11 AM – 11 PM'),
                ('Friday & Saturday', '11 AM – 12 AM'),
            ],
        )


class SchemaTests(TestCase):
    def test_groups_days_and_skips_closed(self):
        OpeningHours.objects.filter(weekday=2).update(is_closed=True)  # Wednesday
        schema = week().schema
        self.assertEqual(schema[0]['dayOfWeek'], ['Monday', 'Tuesday', 'Thursday', 'Sunday'])
        self.assertEqual((schema[0]['opens'], schema[0]['closes']), ('11:00', '23:00'))
        self.assertEqual(schema[1]['dayOfWeek'], ['Friday', 'Saturday'])
        self.assertEqual(schema[1]['closes'], '00:00')
        self.assertNotIn('Wednesday', json.dumps(schema))


class StatusTests(TestCase):
    def test_open_during_the_day(self):
        status = week().status(at(0, 15))
        self.assertTrue(status.is_open)
        self.assertEqual(status.text, 'Open now · until 11 PM')

    def test_before_opening(self):
        self.assertEqual(week().status(at(0, 9)).text, 'Closed · opens 11 AM')

    def test_after_closing_opens_tomorrow(self):
        self.assertEqual(week().status(at(0, 23, 30)).text, 'Closed · opens tomorrow 11 AM')

    def test_open_until_midnight(self):
        self.assertEqual(week().status(at(4, 23, 30)).text, 'Open now · until 12 AM')

    def test_overnight_carries_past_midnight(self):
        OpeningHours.objects.filter(weekday=4).update(closes=T(2))  # Friday until 2 AM
        status = week().status(at(5, 1, 30))  # Saturday 1:30 AM
        self.assertTrue(status.is_open)
        self.assertEqual(status.text, 'Open now · until 2 AM')
        self.assertFalse(week().status(at(5, 2, 30)).is_open)

    def test_skips_closed_days(self):
        OpeningHours.objects.filter(weekday__in=[1, 2]).update(is_closed=True)
        self.assertEqual(week().status(at(0, 23, 30)).text, 'Closed · opens Thursday 11 AM')

    def test_no_open_days(self):
        OpeningHours.objects.update(is_closed=True)
        self.assertEqual(week().status(at(0, 12)).text, 'Closed')


class PublicPagesTests(TestCase):
    def test_footer_and_json_ld_follow_the_table(self):
        OpeningHours.objects.filter(weekday__in=[4, 5]).update(closes=T(1, 30))
        html = self.client.get(reverse('core:privacy')).content.decode()
        self.assertIn('Friday &amp; Saturday: 11 AM – 1:30 AM', html)
        ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
        spec = json.loads(ld)['@graph'][0]['openingHoursSpecification']  # the restaurant
        self.assertIn(
            {
                '@type': 'OpeningHoursSpecification',
                'dayOfWeek': ['Friday', 'Saturday'],
                'opens': '11:00',
                'closes': '01:30',
            },
            spec,
        )

    def test_note_under_the_hours_in_footer_and_hours_slot(self):
        # The kitchen and late-events note (James 2026-12-07), one paragraph per line.
        html = self.client.get(reverse('core:privacy')).content.decode()
        self.assertIn('<p class="footer-hours hours-note">Kitchen closes one hour before closing.</p>', html)
        self.assertIn('<p class="footer-hours hours-note">We may stay open later for special events.</p>', html)
        site = SiteSettings.load()
        site.hours_note = ''
        site.save()
        self.assertNotIn('hours-note', self.client.get(reverse('core:privacy')).content.decode())

    def test_hours_slot_renders_the_table(self):
        group = ContentGroup.objects.create(slug='g', label='G')
        ContentSlot.objects.create(slug='g_hours', label='Hours', group=group, component_type='hours')
        request = RequestFactory().get('/')
        html = render_to_string('core/components/content_section.html', {'group': group, **opening_hours(request)})
        self.assertIn('Sunday – Thursday: &nbsp;11 AM – 11 PM', html)
        self.assertIn('<p class="hours-note">Kitchen closes one hour before closing.</p>', html)


class PortalTests(TestCase):
    url = reverse('staff:hours')

    def login(self, manager):
        user = User.objects.create_user('u', password='x', is_staff=True)
        if manager:
            user.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(user)

    def post_data(self, **changes):
        data = {'form-TOTAL_FORMS': '7', 'form-INITIAL_FORMS': '7', 'hours_note': SiteSettings.load().hours_note}
        for i, row in enumerate(OpeningHours.objects.all()):
            data[f'form-{i}-id'] = row.pk
            data[f'form-{i}-opens'] = row.opens.strftime('%H:%M')
            data[f'form-{i}-closes'] = row.closes.strftime('%H:%M')
        data.update(changes)
        return data

    def test_tier2_sees_hours_read_only_and_cannot_save(self):
        self.login(manager=False)
        response = self.client.get(self.url)
        self.assertContains(response, 'Sunday – Thursday')
        self.assertNotContains(response, 'Save Hours')
        self.assertContains(response, 'disabled')
        self.assertEqual(self.client.post(self.url, self.post_data()).status_code, 403)

    def test_manager_saves_hours(self):
        self.login(manager=True)
        response = self.client.post(
            self.url,
            self.post_data(
                **{
                    'form-0-closes': '22:00',
                    'form-1-is_closed': 'on',
                }
            ),
        )
        self.assertRedirects(response, self.url)
        self.assertEqual(OpeningHours.objects.get(weekday=0).closes, T(22))
        self.assertTrue(OpeningHours.objects.get(weekday=1).is_closed)

    def test_manager_edits_the_note_and_tier2_cannot(self):
        self.login(manager=True)
        note = 'Kitchen closes at 10 PM.'
        self.assertRedirects(self.client.post(self.url, self.post_data(hours_note=note)), self.url)
        self.assertEqual(SiteSettings.load().hours_note, note)
        self.assertContains(self.client.get(self.url), note)

    def test_tier2_sees_the_note_read_only(self):
        self.login(manager=False)
        html = self.client.get(self.url).content.decode()
        self.assertRegex(html, r'<textarea name="hours_note"[^>]*disabled')

    def test_invalid_day_saves_nothing(self):
        self.login(manager=True)
        response = self.client.post(
            self.url,
            self.post_data(
                **{
                    'form-0-closes': '20:00',
                    'form-1-opens': '',
                }
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter an opening time')
        self.assertEqual(OpeningHours.objects.get(weekday=0).closes, T(23))

    def test_nav_link(self):
        self.login(manager=False)
        self.assertContains(self.client.get(reverse('staff:dashboard')), self.url)
