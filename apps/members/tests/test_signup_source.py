from importlib import import_module

from django.apps import apps as django_apps
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse

from apps.core.models import SitePopup
from apps.members.models import SignupSource, SoHoMember
from apps.members.newsletter import on_member_confirmed


class SeededSourcesTests(TestCase):
    def test_default_sources_exist(self):
        self.assertEqual(
            set(SignupSource.objects.filter(popup__isnull=True).values_list('slug', flat=True)),
            {'subscribe-page', 'footer'},
        )

    def test_seed_is_safe_to_run_again(self):
        seed = import_module('apps.members.migrations.0007_seed_signup_sources').seed
        before = SignupSource.objects.count()
        seed(django_apps, None)
        self.assertEqual(SignupSource.objects.count(), before)


class PopupSourceTests(TestCase):
    def test_a_popup_gets_its_own_source_on_first_save_only(self):
        popup = SitePopup.objects.create(title='Gift cards', heading='Gift cards')
        source = popup.signup_source
        self.assertEqual((source.slug, source.label), (f'popup-{popup.pk}', 'Popup: Gift cards'))
        self.assertTrue(source.is_active)
        popup.title = 'Gift cards 2026'
        popup.save()
        self.assertEqual(SignupSource.objects.filter(popup=popup).count(), 1)
        popup.signup_source.refresh_from_db()
        self.assertEqual(popup.signup_source.slug, f'popup-{popup.pk}')  # slugs never change

    def test_deleting_a_popup_keeps_its_source_and_sign_ups(self):
        popup = SitePopup.objects.create(title='Old promo', heading='Old promo')
        source = popup.signup_source
        member = SoHoMember.objects.create(email='a@example.com', first_name='Ann', source=source)
        popup.delete()
        source.refresh_from_db()
        self.assertIsNone(source.popup)
        member.refresh_from_db()
        self.assertEqual(member.source, source)

    def test_a_source_with_sign_ups_cannot_be_deleted(self):
        source = SignupSource.objects.get(slug='footer')
        SoHoMember.objects.create(email='a@example.com', first_name='Ann', source=source)
        with self.assertRaises(ProtectedError):
            source.delete()

    def test_existing_popups_get_a_source_from_the_migration(self):
        create_sources = import_module('apps.members.migrations.0008_popup_signup_sources').create_sources
        popup = SitePopup.objects.create(title='Before', heading='Before')
        SignupSource.objects.filter(popup=popup).delete()  # as if it predates the signal
        create_sources(django_apps, None)
        create_sources(django_apps, None)  # twice: still one
        self.assertEqual(SignupSource.objects.filter(popup=popup).count(), 1)


class MemberSourceTests(TestCase):
    def test_members_can_have_no_source(self):
        self.assertIsNone(SoHoMember.objects.create(email='n@example.com', first_name='No').source)


class OnMemberConfirmedTests(TestCase):
    def test_confirming_activates_and_stamps_the_time(self):
        member = SoHoMember.objects.create(email='a@example.com', first_name='Ann', is_active=False)
        self.assertTrue(on_member_confirmed(member))
        member.refresh_from_db()
        self.assertTrue(member.is_active and member.is_email_subscribed)
        self.assertIsNotNone(member.confirmed_at)

    def test_a_second_click_changes_nothing(self):
        member = SoHoMember.objects.create(email='a@example.com', first_name='Ann', is_active=False)
        on_member_confirmed(member)
        stamp = SoHoMember.objects.get(pk=member.pk).confirmed_at
        self.assertFalse(on_member_confirmed(member))
        self.assertEqual(SoHoMember.objects.get(pk=member.pk).confirmed_at, stamp)

    def test_confirming_an_unsubscribed_member_resubscribes_them(self):
        member = SoHoMember.objects.create(
            email='a@example.com', first_name='Ann', is_active=True, is_email_subscribed=False
        )
        self.assertTrue(on_member_confirmed(member))
        member.refresh_from_db()
        self.assertTrue(member.is_email_subscribed)

    def test_the_confirmation_link_still_works(self):
        member = SoHoMember.objects.create(email='a@example.com', first_name='Ann', is_active=False)
        response = self.client.get(reverse('members:confirm', kwargs={'token': member.confirmation_token}))
        self.assertContains(response, "You're in")
        member.refresh_from_db()
        self.assertTrue(member.is_active)
