from datetime import timedelta
from importlib import import_module

from django.apps import apps as django_apps
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.core.models import SitePopup


def popup(title='P', **kwargs):
    return SitePopup.objects.create(title=title, heading=title, **kwargs)


class LivePopupTests(TestCase):
    def test_only_active_popups_inside_their_dates_are_live(self):
        now = timezone.now()
        live = popup('live', is_active=True)
        popup('off')
        popup('later', is_active=True, starts_at=now + timedelta(days=1))
        popup('over', is_active=True, ends_at=now - timedelta(days=1))
        window = popup('window', is_active=True, starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1))
        self.assertEqual(set(SitePopup.objects.live(now)), {live, window})

    def test_highest_priority_first_then_newest(self):
        low = popup('low', is_active=True, priority=0)
        high = popup('high', is_active=True, priority=5)
        newer_low = popup('newer low', is_active=True, priority=0)
        self.assertEqual(list(SitePopup.objects.live()), [high, newer_low, low])
        self.assertEqual(SitePopup.get_active(), high)

    def test_no_live_popup_means_none(self):
        popup('off')
        self.assertIsNone(SitePopup.get_active())

    def test_activating_one_leaves_the_others_on(self):
        first = popup('first', is_active=True)
        second = popup('second')
        second.activate()
        first.refresh_from_db()
        self.assertTrue(first.is_active)
        self.assertTrue(SitePopup.objects.get(pk=second.pk).is_active)


class PopupValidationTests(TestCase):
    def test_end_must_be_after_start(self):
        now = timezone.now()
        with self.assertRaises(ValidationError) as caught:
            popup('bad', starts_at=now, ends_at=now - timedelta(hours=1)).full_clean()
        self.assertIn('ends_at', caught.exception.message_dict)

    def test_scroll_percent_is_ten_to_ninety(self):
        for bad in (5, 95):
            with self.assertRaises(ValidationError) as caught:
                popup('bad', scroll_percent=bad).full_clean()
            self.assertIn('scroll_percent', caught.exception.message_dict)
        popup('ok', scroll_percent=50).full_clean()

    def test_new_popups_get_the_plan_defaults(self):
        made = popup('defaults')
        self.assertEqual(
            (made.subscribe_mode, made.hide_from_subscribers, made.priority, made.dismiss_days),
            ('none', False, 0, 14),
        )
        self.assertEqual(
            (made.show_on, made.trigger, made.style, made.scroll_percent), ('all_but_menu', 'delay', 'modal', 50)
        )
        self.assertIsNone(made.starts_at)
        self.assertIsNone(made.ends_at)


class PopupDataMigrationTests(TestCase):
    """0057 moves show_subscribe_form onto subscribe_mode (plan D25). The old column is gone, so the function is
    exercised on a stand-in for the historical model."""

    def test_the_form_flag_becomes_form_mode_that_hides_from_subscribers(self):
        migration = import_module('apps.core.migrations.0057_popup_subscribe_mode_data')

        class FakeQuerySet:
            def __init__(self, calls):
                self.calls = calls

            def filter(self, **kwargs):
                self.calls.append(('filter', kwargs))
                return self

            def update(self, **kwargs):
                self.calls.append(('update', kwargs))

        calls = []

        class FakePopup:
            objects = FakeQuerySet(calls)

        class FakeApps:
            def get_model(self, app, name):
                return FakePopup

        migration.form_flag_to_mode(FakeApps(), None)
        self.assertEqual(
            calls,
            [
                ('filter', {'show_subscribe_form': True}),
                ('update', {'subscribe_mode': 'form', 'hide_from_subscribers': True}),
            ],
        )
        self.assertIs(django_apps.get_model('core', 'SitePopup'), SitePopup)  # the real model has no old flag
        self.assertFalse(hasattr(SitePopup, 'show_subscribe_form'))
