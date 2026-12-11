from django.urls import reverse

from apps.core.models import SitePopup

from .test_permissions import TierTestCase

BASE = {
    'title': 'T',
    'heading': 'H',
    'body': '',
    'show_delay': 2,
    'bg_color': '#000000',
    'text_color': '#ffffff',
    'primary_color': '#c9972a',
    'accent_color': '#c9972a',
}


class PopupFormSignupFlagTests(TierTestCase):
    """Until the editor is rebuilt (plan phase 6) the form keeps its one signup checkbox; it drives subscribe_mode."""

    def setUp(self):
        self.client.force_login(self.tier1())

    def test_ticking_the_box_means_form_mode_hidden_from_subscribers(self):
        self.client.post(reverse('staff:popup_add'), {**BASE, 'show_subscribe_form': 'on'})
        popup = SitePopup.objects.get()
        self.assertEqual((popup.subscribe_mode, popup.hide_from_subscribers), ('form', True))

    def test_unticking_it_goes_back_to_nothing(self):
        popup = SitePopup.objects.create(title='T', heading='H', subscribe_mode='form', hide_from_subscribers=True)
        self.client.post(reverse('staff:popup_edit', args=[popup.pk]), BASE)
        popup.refresh_from_db()
        self.assertEqual((popup.subscribe_mode, popup.hide_from_subscribers), ('none', False))

    def test_a_button_mode_popup_is_left_alone_when_the_box_stays_unticked(self):
        popup = SitePopup.objects.create(title='T', heading='H', subscribe_mode='button')
        self.client.post(reverse('staff:popup_edit', args=[popup.pk]), BASE)
        popup.refresh_from_db()
        self.assertEqual(popup.subscribe_mode, 'button')

    def test_the_edit_page_shows_the_box_ticked_for_form_mode(self):
        popup = SitePopup.objects.create(title='T', heading='H', subscribe_mode='form')
        html = self.client.get(reverse('staff:popup_edit', args=[popup.pk])).content.decode()
        self.assertRegex(html, r'id="id_show_subscribe_form"[^>]*\s+checked')
