import logging
import re
import smtplib
import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from apps.core.utils import clear_throttle, client_ip, honeypot_tripped, is_throttled

from .forms import InterestPreferencesForm
from .models import Interest, SignupSource, SoHoMember
from .newsletter import on_member_confirmed

logger = logging.getLogger(__name__)

# Confirmation emails allowed per visitor IP per hour, and the minimum gap
# between confirmation emails to any one address.
SUBSCRIBE_EMAILS_PER_IP_PER_HOUR = 3
SUBSCRIBE_EMAIL_RESEND_SECONDS = 15 * 60


SRC_PATTERN = re.compile(r'[-a-zA-Z0-9_]{1,80}')


def _clean_src(value):
    """A sign-up source slug from the form's hidden `src` field, or '' if it is not a plausible slug."""
    return value if SRC_PATTERN.fullmatch(value or '') else ''


DEFAULT_SOURCE_SLUG = 'subscribe-page'


def _subscribe_form(request, context):
    """The signup form partial, with the visitor's `src` carried through so a re-rendered form keeps it."""
    context = {**context, 'src': _clean_src(request.POST.get('src', ''))}
    if request.POST.get('interests_shown'):
        # The subscribe page's form: keep the boxes (and what was ticked) when it re-renders.
        context['interest_choices'] = _signup_interest_choices(_posted_interest_ids(request))
    return render(request, 'members/partials/subscribe_form.html', context)


def _posted_interest_ids(request):
    return {int(v) for v in request.POST.getlist('interests') if v.isdigit()}


def _signup_interest_choices(ticked_ids=()):
    choices = list(Interest.objects.filter(is_active=True))
    for interest in choices:
        interest.is_ticked = interest.pk in ticked_ids
    return choices


class SubscribeView(View):
    def get(self, request):
        """
        The standalone subscribe page: where QR codes and popup buttons lead. An unknown, inactive or missing `?src=`
        falls back to the default source, so a stale printed code still works (site popups plan D6, D14).
        """
        slug = _clean_src(request.GET.get('src', ''))
        source = SignupSource.objects.filter(slug=slug, is_active=True).first() if slug else None
        if source is None:
            source = SignupSource.objects.filter(slug=DEFAULT_SOURCE_SLUG).first()
        return render(
            request,
            'members/subscribe.html',
            {
                'source': source,
                'src': source.slug if source else '',
                'hide_footer_signup': True,
                'interest_choices': _signup_interest_choices(),
            },
        )

    def post(self, request):
        if honeypot_tripped(request):
            return _subscribe_form(request, {'success': True})

        email = request.POST.get('email', '').strip().lower()
        first_name = request.POST.get('first_name', '').strip()

        if not email or not first_name:
            return _subscribe_form(
                request,
                {
                    'error': 'Please provide your first name and email address.',
                },
            )
        try:
            validate_email(email)
        except ValidationError:
            return _subscribe_form(
                request,
                {
                    'error': 'Please enter a valid email address.',
                },
            )
        first_name = first_name[: SoHoMember._meta.get_field('first_name').max_length]

        # A member's source is set once, when they first sign up, and never overwritten (plan D7, D15).
        # An unknown slug records no source; any known one counts, even if since switched off.
        src = _clean_src(request.POST.get('src', ''))
        source = SignupSource.objects.filter(slug=src).first() if src else None
        member, created = SoHoMember.objects.get_or_create(
            email=email,
            defaults={'first_name': first_name, 'source': source},
        )

        if member.is_active and member.is_email_subscribed:
            return _subscribe_form(
                request,
                {
                    'already_subscribed': True,
                },
            )

        if not created:
            # Unconfirmed sign-up being retried, or a past subscriber who
            # unsubscribed coming back. Either way they re-confirm by email.
            member.first_name = first_name
            member.save(update_fields=['first_name'])

        if request.POST.get('interests_shown') and (created or not member.is_active):
            # Only the subscribe page shows the boxes. A confirmed member's choices are theirs to change from the
            # preferences link, so a later sign-up form can't rewrite them.
            member.interests.set(Interest.objects.filter(is_active=True, pk__in=_posted_interest_ids(request)))

        if is_throttled(f'subscribe-ip:{client_ip(request)}', SUBSCRIBE_EMAILS_PER_IP_PER_HOUR, 3600):
            return _subscribe_form(
                request,
                {
                    'error': 'Too many sign-up attempts. Please try again later.',
                },
            )
        address_key = f'subscribe-email:{member.email}'
        if is_throttled(address_key, 1, SUBSCRIBE_EMAIL_RESEND_SECONDS):
            # A confirmation went to this address recently. Don't send
            # another, and don't reveal that to whoever is submitting.
            return _subscribe_form(request, {'success': True})

        # (Re-)send the confirmation email whether new or previously unconfirmed
        confirm_url = request.build_absolute_uri(
            reverse('members:confirm', kwargs={'token': member.confirmation_token})
        )
        html_body = render_to_string(
            'members/emails/confirm_subscription.html',
            {
                'member': member,
                'confirm_url': confirm_url,
            },
        )
        plain_body = render_to_string(
            'members/emails/confirm_subscription.txt',
            {
                'member': member,
                'confirm_url': confirm_url,
            },
        )
        try:
            send_mail(
                subject='Confirm your subscription to SoHo Pittsburgh',
                message=plain_body,
                from_email=None,  # uses DEFAULT_FROM_EMAIL
                recipient_list=[member.email],
                html_message=html_body,
                fail_silently=False,
            )
        except (smtplib.SMTPException, OSError):
            logger.exception('Subscription confirmation email failed for member %s', member.pk)
            # Nothing was sent, so let the visitor retry straight away
            clear_throttle(address_key)
            return _subscribe_form(
                request,
                {
                    'error': "We couldn't send your confirmation email just now. Please try again in a few minutes.",
                },
            )

        return _subscribe_form(
            request,
            {
                'success': True,
            },
        )


class ConfirmView(View):
    def get(self, request, token):
        member = get_object_or_404(SoHoMember, confirmation_token=token)
        on_member_confirmed(member)
        return render(
            request,
            'members/confirm_success.html',
            {'member': member, 'interest_choices': interest_choices(member)},
        )


def interest_choices(member):
    """The active interests, each marked with whether this member has ticked it."""
    ticked = set(member.interests.values_list('pk', flat=True))
    choices = list(Interest.objects.filter(is_active=True))
    for interest in choices:
        interest.is_ticked = interest.pk in ticked
    return choices


class PreferencesView(View):
    """
    Choose what to hear about. The private unsubscribe token in the URL is the authorization, as for unsubscribing,
    so a link in any newsletter works. GET shows the choices; POST saves and redirects back with a message.
    A normal form post (CSRF on), so it also works without JavaScript.
    """

    def get_member(self, token):
        # Never-confirmed addresses have no business here: the confirmation page is the way in.
        return get_object_or_404(SoHoMember, unsubscribe_token=token, is_active=True)

    def render_page(self, request, member, *, error=''):
        return render(
            request,
            'members/preferences.html',
            {'member': member, 'interest_choices': interest_choices(member), 'error': error},
        )

    def get(self, request, token):
        return self.render_page(request, self.get_member(token))

    def post(self, request, token):
        member = self.get_member(token)
        if not member.is_email_subscribed:
            return self.render_page(request, member)
        form = InterestPreferencesForm(request.POST, member=member)
        if not form.is_valid():
            return self.render_page(request, member, error=' '.join(form.errors['interests']))
        form.save()
        messages.success(request, 'Thanks, your choices are saved.')
        return redirect('members:preferences', token=token)


@method_decorator(csrf_exempt, name='dispatch')
class UnsubscribeView(View):
    """
    GET shows a confirmation page; POST unsubscribes. GET must not act, because
    mail security scanners fetch every link in an email. POST is CSRF-exempt so
    mail clients can use RFC 8058 one-click unsubscribe (List-Unsubscribe-Post);
    the secret token in the URL is the authorization.
    """

    def get(self, request, token):
        member = get_object_or_404(SoHoMember, unsubscribe_token=token)
        return render(request, 'members/unsubscribe_confirm.html', {'member': member})

    def post(self, request, token):
        member = get_object_or_404(SoHoMember, unsubscribe_token=token)
        if member.is_email_subscribed:
            member.is_email_subscribed = False
            # Retire the old confirmation link so it can't silently re-subscribe them
            member.confirmation_token = uuid.uuid4()
            member.save(update_fields=['is_email_subscribed', 'confirmation_token'])
        return render(request, 'members/unsubscribe_success.html', {'member': member})
