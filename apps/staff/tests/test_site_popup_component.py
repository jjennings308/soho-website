from django.test import TestCase
from django.urls import reverse

from apps.core.models import SitePopup
from apps.members.models import SignupSource


def popup(title='P', **kwargs):
    kwargs.setdefault('is_active', True)
    return SitePopup.objects.create(title=title, heading=f'Heading {title}', **kwargs)


def home_html(client):
    return client.get(reverse('core:home')).content.decode()


def block(html, pk):
    """The markup of one popup: from its dialog's data-id to the next popup (or the end of the component)."""
    marker = html.index(f'data-id="{pk}"')
    start = html.rindex('<div class="site-popup ', 0, marker)  # the dialog's own opening tag
    next_popup = html.find('<div class="site-popup ', marker)
    return html[start : next_popup if next_popup != -1 else len(html)]


class PopupMarkupTests(TestCase):
    def test_dialog_attributes_and_labelling(self):
        made = popup()
        html = home_html(self.client)
        self.assertRegex(html, rf'role="dialog"[^>]*aria-labelledby="popup-title-{made.pk}"')
        self.assertIn(f'id="popup-title-{made.pk}"', html)
        self.assertIn('aria-modal="true"', block(html, made.pk))  # modal style (the script drops it on a phone)
        self.assertIn('aria-label="Close"', html)

    def test_the_slide_in_style_is_not_aria_modal_and_has_no_backdrop(self):
        made = popup(style='slide_in')
        html = home_html(self.client)
        section = block(html, made.pk)
        self.assertNotIn('aria-modal', section)
        self.assertNotIn('site-popup__backdrop', html)
        self.assertIn('role="dialog"', html[html.index('site-popup--slide_in') :])

    def test_the_modal_has_a_backdrop(self):
        popup()
        self.assertIn('site-popup__backdrop', home_html(self.client))

    def test_every_setting_the_script_needs_is_in_data_attributes(self):
        made = popup(trigger='scroll', scroll_percent=70, dismiss_days=30, show_delay=5, hide_from_subscribers=True)
        section = block(home_html(self.client), made.pk)
        for fragment in (
            'data-trigger="scroll"',
            'data-scroll="70"',
            'data-dismiss-days="30"',
            'data-delay="5"',
            'data-hide-from-subscribers="true"',
            'data-preview="false"',
            'data-style="modal"',
        ):
            self.assertIn(fragment, section)

    def test_the_script_is_loaded_before_alpine_runs_it(self):
        popup()
        html = home_html(self.client)
        self.assertRegex(html, r'<script src="[^"]*core/site_popups[^"]*\.js"></script>')
        self.assertLess(html.index('site_popups'), html.index('x-data="sitePopups()"'))


class PopupSubscribeModeTests(TestCase):
    def test_none_shows_no_subscribe_part(self):
        made = popup(subscribe_mode='none', cta_label='Buy', cta_url='https://x.example')
        section = block(home_html(self.client), made.pk)
        self.assertNotIn('site-popup__subscribe', section)
        self.assertIn('href="https://x.example"', section)

    def test_button_links_to_the_subscribe_page_with_the_popups_source(self):
        made = popup(subscribe_mode='button')
        section = block(home_html(self.client), made.pk)
        self.assertIn(f'{reverse("members:subscribe")}?src=popup-{made.pk}', section)
        self.assertIn('Join our list', section)
        self.assertNotIn('data-subscribe-widget', section)

    def test_form_carries_the_popups_source_as_a_hidden_field(self):
        made = popup(subscribe_mode='form')
        section = block(home_html(self.client), made.pk)
        self.assertIn('data-subscribe-widget', section)
        self.assertIn(f'<input type="hidden" name="src" value="popup-{made.pk}">', section)

    def test_the_cta_and_the_subscribe_part_work_together(self):
        made = popup(subscribe_mode='form', cta_label='Buy gift cards', cta_url='https://x.example')
        section = block(home_html(self.client), made.pk)
        self.assertIn('Buy gift cards', section)
        self.assertIn('data-subscribe-widget', section)

    def test_a_label_without_a_link_is_not_a_button(self):
        made = popup(cta_label='Buy')
        self.assertNotIn('site-popup__button', block(home_html(self.client), made.pk))

    def test_the_subscribe_part_hides_when_the_visitor_is_subscribed(self):
        made = popup(subscribe_mode='form')
        self.assertIn('x-show="!subscribed"', block(home_html(self.client), made.pk))

    def test_footer_form_has_its_own_source(self):
        html = home_html(self.client)
        self.assertIn('<input type="hidden" name="src" value="footer">', html)
        self.assertTrue(SignupSource.objects.filter(slug='footer').exists())

    def test_each_popups_source_comes_with_the_popup_query(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        for n in range(3):
            popup(f'p{n}', subscribe_mode='form')
        with CaptureQueriesContext(connection) as captured:
            home_html(self.client)
        # A source fetched on its own would be a per-popup query; it must only appear joined to its popup.
        alone = [q['sql'] for q in captured if 'FROM "members_signupsource"' in q['sql']]
        self.assertEqual(alone, [])


class PopupBodyTests(TestCase):
    def test_rich_text_body_is_rendered_as_html(self):
        made = popup(body='<p>Join us for <strong>events</strong></p>')
        self.assertIn('<strong>events</strong>', block(home_html(self.client), made.pk))

    def test_old_plain_text_still_shows(self):
        made = popup(body='Join our mailing list for events and specials')
        self.assertIn('Join our mailing list for events and specials', block(home_html(self.client), made.pk))


class SubscribeFormSourceTests(TestCase):
    """A re-rendered form (error, success) keeps the visitor's src so the fetch-replaced form still carries it."""

    def post(self, **data):
        return self.client.post(reverse('members:subscribe'), data)

    def test_error_response_keeps_a_plausible_src(self):
        response = self.post(email='', first_name='', src='popup-7')
        self.assertContains(response, '<input type="hidden" name="src" value="popup-7">')

    def test_an_odd_src_is_dropped(self):
        response = self.post(email='', first_name='', src='"><script>alert(1)</script>')
        self.assertNotContains(response, 'name="src"')
        self.assertNotContains(response, '<script>alert')

    def test_a_missing_src_adds_no_field(self):
        self.assertNotContains(self.post(email='', first_name=''), 'name="src"')
