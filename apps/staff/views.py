from io import StringIO

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import transaction
from django.db.models import Count, Max, Prefetch, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.utils.text import slugify
from django.views import View

from apps.content.services import set_slot_text, slot_text
from apps.core.hours import OpeningWeek
from apps.core.models import ColorScheme, EventInquiry, OpeningHours, Review, SitePopup, SiteSettings
from apps.core.services import duplicate_popup
from apps.events import importers as event_importers
from apps.events.models import EventDay
from apps.media.models import MediaCategory, MediaItem
from apps.media.services import delete_media_item
from apps.members.export import export_csv as export_subscribers_csv
from apps.members.models import Interest, Newsletter, SignupSource, SoHoMember
from apps.members.newsletter import audience, send_newsletter
from apps.members.qr import qr_response
from apps.menu import importers as menu_importers
from apps.menu import whole_menu
from apps.menu.models import (
    CategoryOptionGroup,
    Menu,
    MenuCategory,
    MenuCategoryAssignment,
    MenuItem,
    MenuItemCategoryAssignment,
    OptionChoice,
    OptionGroup,
)
from apps.social.forms import SocialPostForm
from apps.social.models import SHOW_COUNT, SocialPost

from .forms import (
    AddonFormSet,
    CategoryForm,
    ColorSchemeForm,
    EventForm,
    HoursNoteForm,
    InterestForm,
    MediaItemEditForm,
    MediaItemUploadForm,
    MenuCategoryAddForm,
    MenuCategoryNewForm,
    MenuForm,
    MenuItemForm,
    NewsletterForm,
    OpeningHoursFormSet,
    OptionChoiceFormSet,
    OptionGroupForm,
    OptionGroupNewForm,
    PlacementAddForm,
    PlacementForm,
    PopupForm,
    SignupSourceForm,
    SiteSettingsForm,
    VariationFormSet,
)
from .help import TOPICS
from .media_stats import media_library_stats
from .permissions import MANAGER, STAFF, SUPERUSER, has_access, is_manager


def _safe_next(request, *candidates, default):
    """
    Return the first candidate URL that stays on this site, else `default`.
    Guards ?next= / Referer values against open redirects and javascript: URLs.
    """
    for url in candidates:
        if url and url_has_allowed_host_and_scheme(
            url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return url
    return default


class StaffRequiredMixin(LoginRequiredMixin):
    login_url = '/staff/login/'
    # Access tier required — see apps/staff/permissions.py. Defaults to
    # manager so a new view is never accidentally open to read-only staff.
    staff_access = MANAGER

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not has_access(request.user, self.staff_access, request.method):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


# ── Auth ──────────────────────────────────────────────────────────────────────


class StaffLoginView(LoginView):
    template_name = 'staff/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        return '/staff/'


class StaffLogoutView(LogoutView):
    next_page = '/staff/login/'


# ── Dashboard ─────────────────────────────────────────────────────────────────


def _with_freshness_badge(menu):
    """Dashboard row for a menu: green ≤7 days since update, gold ≤14, red after."""
    days = (timezone.now() - menu.updated_at).days
    if days <= 7:
        badge_class, badge_label = 'sp-pill--green', f'Updated {days}d ago'
    elif days <= 14:
        badge_class, badge_label = 'sp-pill--gold', f'Updated {days}d ago'
    else:
        badge_class, badge_label = 'sp-pill--red', f'Stale — {days}d ago'
    return {'menu': menu, 'badge_class': badge_class, 'badge_label': badge_label}


class DashboardView(StaffRequiredMixin, View):
    staff_access = STAFF

    def get(self, request):
        menu_mode = EventDay.get_current_menu_mode()
        today_events = EventDay.get_todays_events()
        upcoming = EventDay.objects.filter(date__gt=timezone.localdate(), is_active=True).order_by(
            'date', 'game_time'
        )[:5]
        site = SiteSettings.load()
        subscriber_count = SoHoMember.objects.filter(is_active=True, is_email_subscribed=True).count()
        draft_count = Newsletter.objects.filter(sent_at__isnull=True).count()
        media = media_library_stats()
        new_inquiry_count = EventInquiry.objects.filter(status='new').count()
        live_popups = list(SitePopup.objects.live())
        promo_menus = [
            _with_freshness_badge(m)
            for m in Menu.objects.filter(menu_type='promo').select_related('color_scheme').order_by('title')
        ]
        specials_menus = [
            _with_freshness_badge(m) for m in Menu.objects.filter(menu_type='weekly_specials').order_by('-valid_from')
        ]

        return render(
            request,
            'staff/dashboard.html',
            {
                'menu_mode': menu_mode,
                'today_events': today_events,
                'upcoming': upcoming,
                'site': site,
                'subscriber_count': subscriber_count,
                'draft_count': draft_count,
                'media': media,
                'new_inquiry_count': new_inquiry_count,
                'live_popups': live_popups,
                'promo_menus': promo_menus,
                'specials_menus': specials_menus,
            },
        )


# ── Menu Mode ─────────────────────────────────────────────────────────────────


class MenuModeView(StaffRequiredMixin, View):
    staff_access = STAFF

    def get(self, request):
        site = SiteSettings.load()
        menu_mode = EventDay.get_current_menu_mode()
        return render(
            request,
            'staff/menu_mode.html',
            {
                'site': site,
                'menu_mode': menu_mode,
            },
        )

    def post(self, request):
        site = SiteSettings.load()
        action = request.POST.get('action')
        if action == 'force_full':
            site.force_full_menu = True
            site.force_game_day_mode = False
        elif action == 'force_game_day':
            site.force_full_menu = False
            site.force_game_day_mode = True
        elif action == 'auto':
            site.force_full_menu = False
            site.force_game_day_mode = False
        site.save(update_fields=['force_full_menu', 'force_game_day_mode'])
        return redirect('staff:menu_mode')


# ── Opening hours ─────────────────────────────────────────────────────────────


class OpeningHoursView(StaffRequiredMixin, View):
    """The weekly hours — the one place the site's hours are set (docs/architecture/README.md *Opening hours*)."""

    staff_access = STAFF

    def render_page(self, request, formset, note_form):
        return render(
            request,
            'staff/hours.html',
            {
                'formset': formset,
                'note_form': note_form,
                'week': OpeningWeek.load(),
            },
        )

    def get(self, request):
        read_only = not is_manager(request.user)
        formset = OpeningHoursFormSet(queryset=OpeningHours.objects.all(), form_kwargs={'read_only': read_only})
        note_form = HoursNoteForm(instance=SiteSettings.load(), read_only=read_only)
        return self.render_page(request, formset, note_form)

    def post(self, request):
        formset = OpeningHoursFormSet(request.POST, queryset=OpeningHours.objects.all())
        note_form = HoursNoteForm(request.POST, instance=SiteSettings.load())
        if not (formset.is_valid() and note_form.is_valid()):
            return self.render_page(request, formset, note_form)
        with transaction.atomic():
            formset.save()
            note_form.save()
        messages.success(request, 'Hours saved. The website shows the new hours now.')
        return redirect('staff:hours')


# ── Events ────────────────────────────────────────────────────────────────────


class EventListView(StaffRequiredMixin, View):
    staff_access = STAFF

    def get(self, request):
        upcoming = EventDay.objects.filter(date__gt=timezone.localdate()).order_by('date', 'game_time')
        past = EventDay.objects.filter(date__lt=timezone.localdate()).order_by('-date', 'game_time')[:20]
        return render(
            request,
            'staff/events/list.html',
            {
                'upcoming': upcoming,
                'past': past,
            },
        )


class EventAddView(StaffRequiredMixin, View):
    def get(self, request):
        return render(request, 'staff/events/form.html', {'form': EventForm(), 'title': 'Add Event'})

    def post(self, request):
        form = EventForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('staff:events')
        return render(request, 'staff/events/form.html', {'form': form, 'title': 'Add Event'})


class EventEditView(StaffRequiredMixin, View):
    def get(self, request, pk):
        event = get_object_or_404(EventDay, pk=pk)
        return render(
            request,
            'staff/events/form.html',
            {
                'form': EventForm(instance=event),
                'event': event,
                'title': 'Edit Event',
            },
        )

    def post(self, request, pk):
        event = get_object_or_404(EventDay, pk=pk)
        form = EventForm(request.POST, instance=event)
        if form.is_valid():
            form.save()
            return redirect('staff:events')
        return render(
            request,
            'staff/events/form.html',
            {
                'form': form,
                'event': event,
                'title': 'Edit Event',
            },
        )


class EventToggleView(StaffRequiredMixin, View):
    def post(self, request, pk):
        event = get_object_or_404(EventDay, pk=pk)
        event.is_active = not event.is_active
        event.save(update_fields=['is_active'])
        return redirect('staff:events')


class EventDeleteView(StaffRequiredMixin, View):
    def post(self, request, pk):
        event = get_object_or_404(EventDay, pk=pk)
        event.delete()
        return redirect('staff:events')


# ── Media Library ─────────────────────────────────────────────────────────────

# Items per page in the library grid. None shows everything on one page: turned off for the initial media setup
# (James 2026-12-08); set it back to 48 when the library is sorted.
MEDIA_PAGE_SIZE = None


class MediaLibraryView(StaffRequiredMixin, View):
    def get(self, request):
        qs = MediaItem.objects.filter(owner_type='staff').select_related('category')

        # Filters
        category_slug = request.GET.get('category', '')
        pub_filter = request.GET.get('pub', '')
        search = request.GET.get('q', '').strip()

        if category_slug == 'none':
            qs = qs.filter(category__isnull=True)
        elif category_slug:
            qs = qs.filter(category__slug=category_slug)
        if pub_filter == 'published':
            qs = qs.filter(is_published=True)
        elif pub_filter == 'hidden':
            qs = qs.filter(is_published=False)
        if search:
            qs = qs.filter(name__icontains=search)

        qs = qs.order_by('category__display_order', 'category__name', 'display_order', 'name')

        # Simple pagination
        try:
            page = max(1, int(request.GET.get('page', 1)))
        except (ValueError, TypeError):
            page = 1
        total = qs.count()
        if MEDIA_PAGE_SIZE is None:
            page, pages, items = 1, 1, qs
        else:
            offset = (page - 1) * MEDIA_PAGE_SIZE
            items = qs[offset : offset + MEDIA_PAGE_SIZE]
            pages = max(1, (total + MEDIA_PAGE_SIZE - 1) // MEDIA_PAGE_SIZE)

        categories = MediaCategory.objects.order_by('display_order', 'name')

        return render(
            request,
            'staff/media/list.html',
            {
                'items': items,
                'categories': categories,
                'category_slug': category_slug,
                'pub_filter': pub_filter,
                'search': search,
                'page': page,
                'pages': pages,
                'total': total,
            },
        )


class MediaUploadView(StaffRequiredMixin, View):
    def get(self, request):
        return render(request, 'staff/media/upload.html', {'form': MediaItemUploadForm()})

    def post(self, request):
        form = MediaItemUploadForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.owner_type = 'staff'
            item.media_type = 'image'
            item.is_approved = True
            item.uploaded_by = request.user
            item.save()
            messages.success(request, f'"{item.name}" uploaded successfully.')
            return redirect('staff:media_library')
        return render(request, 'staff/media/upload.html', {'form': form})


class MediaImportView(StaffRequiredMixin, View):
    def post(self, request):
        out = StringIO()
        call_command('import_media_files', stdout=out)
        lines = [line for line in out.getvalue().strip().splitlines() if line.strip()]
        messages.success(request, lines[-1] if lines else 'Import complete.')
        return redirect('staff:media_library')


class MediaToggleView(StaffRequiredMixin, View):
    def post(self, request, pk):
        item = get_object_or_404(MediaItem, pk=pk, owner_type='staff')
        item.is_published = not item.is_published
        item.save(update_fields=['is_published'])
        # Return to the same page the user was on
        next_url = _safe_next(
            request, request.POST.get('next'), request.META.get('HTTP_REFERER'), default=reverse('staff:media_library')
        )
        return redirect(next_url)


class MediaDeleteView(StaffRequiredMixin, View):
    def post(self, request, pk):
        from django.db.models import ProtectedError

        item = get_object_or_404(MediaItem, pk=pk, owner_type='staff')
        try:
            delete_media_item(item)
            messages.success(request, f'"{item.name}" moved to deleted archive and removed from library.')
        except ProtectedError as exc:
            # Build a human-readable list of what's referencing this item
            refs = ', '.join(f'{obj._meta.verbose_name} #{obj.pk}' for obj in list(exc.protected_objects)[:5])
            messages.error(
                request,
                f'Cannot delete "{item.name}" — it is used by: {refs}. Remove those assignments first, then delete.',
            )
        next_url = _safe_next(request, request.POST.get('next'), default=reverse('staff:media_library'))
        return redirect(next_url)


class MediaEditView(StaffRequiredMixin, View):
    def _ctx(self, form, item, back_url):
        return {'form': form, 'item': item, 'back_url': back_url}

    def get(self, request, pk):
        item = get_object_or_404(MediaItem, pk=pk, owner_type='staff')
        back_url = _safe_next(request, request.GET.get('next'), default=reverse('staff:media_library'))
        return render(request, 'staff/media/edit.html', self._ctx(MediaItemEditForm(instance=item), item, back_url))

    def post(self, request, pk):
        item = get_object_or_404(MediaItem, pk=pk, owner_type='staff')
        back_url = _safe_next(request, request.POST.get('next'), default=reverse('staff:media_library'))
        form = MediaItemEditForm(request.POST, instance=item)
        if form.is_valid():
            form.save()
            messages.success(request, f'"{item.name}" updated.')
            return redirect(back_url)
        return render(request, 'staff/media/edit.html', self._ctx(form, item, back_url))


# ── Newsletter ────────────────────────────────────────────────────────────────


class NewsletterListView(StaffRequiredMixin, View):
    def get(self, request):
        newsletters = Newsletter.objects.order_by('-created_at')
        return render(request, 'staff/newsletter/list.html', {'newsletters': newsletters})


class NewsletterComposeView(StaffRequiredMixin, View):
    def get(self, request):
        return render(request, 'staff/newsletter/compose.html', {'form': NewsletterForm()})

    def post(self, request):
        form = NewsletterForm(request.POST)
        if form.is_valid():
            newsletter = form.save()
            return redirect('staff:newsletter_detail', pk=newsletter.pk)
        return render(request, 'staff/newsletter/compose.html', {'form': form})


class NewsletterDetailView(StaffRequiredMixin, View):
    def get(self, request, pk):
        newsletter = get_object_or_404(Newsletter, pk=pk)
        return render(
            request,
            'staff/newsletter/detail.html',
            {
                'newsletter': newsletter,
                'subscriber_count': audience(newsletter).count(),
                'interests': newsletter.interests.all(),
            },
        )


class NewsletterEditView(StaffRequiredMixin, View):
    def get(self, request, pk):
        newsletter = get_object_or_404(Newsletter, pk=pk, sent_at__isnull=True)
        return render(
            request,
            'staff/newsletter/compose.html',
            {
                'form': NewsletterForm(instance=newsletter),
                'newsletter': newsletter,
                'title': 'Edit Draft',
            },
        )

    def post(self, request, pk):
        newsletter = get_object_or_404(Newsletter, pk=pk, sent_at__isnull=True)
        form = NewsletterForm(request.POST, instance=newsletter)
        if form.is_valid():
            form.save()
            return redirect('staff:newsletter_detail', pk=newsletter.pk)
        return render(
            request,
            'staff/newsletter/compose.html',
            {
                'form': form,
                'newsletter': newsletter,
                'title': 'Edit Draft',
            },
        )


class NewsletterSendView(StaffRequiredMixin, View):
    def post(self, request, pk):
        newsletter = get_object_or_404(Newsletter, pk=pk)
        result = send_newsletter(newsletter, sent_by=request.user, base_url=request.build_absolute_uri('/'))
        if result is None:
            messages.warning(request, 'This newsletter has already been sent.')
        elif result.sent == 0 and result.failed == 0:
            messages.warning(request, 'There are no active subscribers — nothing was sent.')
        elif result.sent == 0:
            messages.error(
                request,
                'Sending failed for every subscriber — the newsletter is still a draft. '
                'Check the mail settings and try again.',
            )
        elif result.failed:
            messages.warning(request, f'Sent to {result.sent} subscriber(s); {result.failed} failed (see error log).')
        else:
            messages.success(request, f'Sent to {result.sent} subscriber(s).')
        return redirect('staff:newsletter_detail', pk=pk)


class NewsletterCopyView(StaffRequiredMixin, View):
    def post(self, request, pk):
        original = get_object_or_404(Newsletter, pk=pk)
        copy = Newsletter.objects.create(
            subject=f'Copy of {original.subject}',
            body=original.body,
        )
        copy.interests.set(original.interests.all())
        return redirect('staff:newsletter_edit', pk=copy.pk)


class NewsletterDeleteView(StaffRequiredMixin, View):
    def post(self, request, pk):
        newsletter = get_object_or_404(Newsletter, pk=pk, sent_at__isnull=True)
        newsletter.delete()
        return redirect('staff:newsletter')


class NewsletterInterestListView(StaffRequiredMixin, View):
    def get(self, request):
        # Count only people a newsletter could reach: confirmed and still subscribed.
        reachable = Q(members__is_active=True, members__is_email_subscribed=True)
        interests = Interest.objects.annotate(member_count=Count('members', filter=reachable, distinct=True))
        return render(request, 'staff/newsletter/interests.html', {'interests': interests})


class NewsletterInterestAddView(StaffRequiredMixin, View):
    def get(self, request):
        return render(
            request, 'staff/newsletter/interest_form.html', {'form': InterestForm(), 'title': 'Add Interest'}
        )

    def post(self, request):
        form = InterestForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Interest added.')
            return redirect('staff:newsletter_interests')
        return render(request, 'staff/newsletter/interest_form.html', {'form': form, 'title': 'Add Interest'})


class NewsletterInterestEditView(StaffRequiredMixin, View):
    def _render(self, request, form, interest):
        context = {'form': form, 'interest': interest, 'title': 'Edit Interest'}
        return render(request, 'staff/newsletter/interest_form.html', context)

    def get(self, request, pk):
        interest = get_object_or_404(Interest, pk=pk)
        return self._render(request, InterestForm(instance=interest), interest)

    def post(self, request, pk):
        interest = get_object_or_404(Interest, pk=pk)
        form = InterestForm(request.POST, instance=interest)
        if form.is_valid():
            form.save()
            messages.success(request, 'Interest saved.')
            return redirect('staff:newsletter_interests')
        return self._render(request, form, interest)


class NewsletterSourceListView(StaffRequiredMixin, View):
    def get(self, request):
        sources = SignupSource.objects.select_related('popup').annotate(member_count=Count('members'))
        return render(request, 'staff/newsletter/sources.html', {'sources': sources})


class NewsletterSourceAddView(StaffRequiredMixin, View):
    def get(self, request):
        return render(
            request, 'staff/newsletter/source_form.html', {'form': SignupSourceForm(), 'title': 'Add sign-up source'}
        )

    def post(self, request):
        form = SignupSourceForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Sign-up source added.')
            return redirect('staff:newsletter_sources')
        return render(request, 'staff/newsletter/source_form.html', {'form': form, 'title': 'Add sign-up source'})


class NewsletterSourceEditView(StaffRequiredMixin, View):
    def _render(self, request, form, source):
        context = {'form': form, 'source': source, 'title': 'Edit sign-up source'}
        return render(request, 'staff/newsletter/source_form.html', context)

    def get(self, request, pk):
        source = get_object_or_404(SignupSource, pk=pk)
        return self._render(request, SignupSourceForm(instance=source), source)

    def post(self, request, pk):
        source = get_object_or_404(SignupSource, pk=pk)
        form = SignupSourceForm(request.POST, instance=source)
        if form.is_valid():
            form.save()
            messages.success(request, 'Sign-up source saved.')
            return redirect('staff:newsletter_sources')
        return self._render(request, form, source)


class NewsletterSourceQrView(StaffRequiredMixin, View):
    """Download the source's QR code as SVG (print) or PNG. It encodes <SITE_URL>/subscribe/?src=<slug>."""

    def get(self, request, pk, fmt):
        source = get_object_or_404(SignupSource, pk=pk)
        return qr_response(source.slug, fmt)


# ── Event Inquiries ───────────────────────────────────────────────────────────


class InquiryListView(StaffRequiredMixin, View):
    def get(self, request):
        status_filter = request.GET.get('status', '')
        # Spam is kept for review but left out of "All" so it doesn't bury real inquiries.
        qs = EventInquiry.objects.all()
        qs = qs.filter(status=status_filter) if status_filter else qs.exclude(status='spam')
        counts = {
            'total': EventInquiry.objects.exclude(status='spam').count(),
            'new': EventInquiry.objects.filter(status='new').count(),
            'contacted': EventInquiry.objects.filter(status='contacted').count(),
            'closed': EventInquiry.objects.filter(status='closed').count(),
            'spam': EventInquiry.objects.filter(status='spam').count(),
        }
        return render(
            request,
            'staff/inquiries/list.html',
            {
                'inquiries': qs,
                'status_filter': status_filter,
                'counts': counts,
            },
        )


class InquiryStatusView(StaffRequiredMixin, View):
    def post(self, request, pk):
        inquiry = get_object_or_404(EventInquiry, pk=pk)
        status = request.POST.get('status')
        if status in dict(EventInquiry.STATUS_CHOICES):
            inquiry.status = status
            inquiry.save(update_fields=['status'])
        return redirect(_safe_next(request, request.META.get('HTTP_REFERER'), default=reverse('staff:inquiries')))


class InquiryDeleteView(StaffRequiredMixin, View):
    def post(self, request, pk):
        inquiry = get_object_or_404(EventInquiry, pk=pk)
        inquiry.delete()
        return redirect('staff:inquiries')


# ── Popups ────────────────────────────────────────────────────────────────────


# The content slot holding the raw food disclaimer (consumer advisory), shown by menu templates.
RAW_DISCLAIMER_SLOT = 'menu_footer'


class StaffSettingsView(StaffRequiredMixin, View):
    staff_access = SUPERUSER

    def get(self, request):
        site = SiteSettings.load()
        form = SiteSettingsForm(instance=site, initial={'raw_disclaimer': slot_text(RAW_DISCLAIMER_SLOT)})
        return render(
            request,
            'staff/settings.html',
            {
                'form': form,
                'color_schemes': ColorScheme.objects.order_by('-is_default', 'name'),
            },
        )

    def post(self, request):
        site = SiteSettings.load()
        form = SiteSettingsForm(request.POST, instance=site)
        if form.is_valid():
            with transaction.atomic():
                form.save()
                set_slot_text(RAW_DISCLAIMER_SLOT, 'Menu Footer Disclaimer', form.cleaned_data['raw_disclaimer'])
            messages.success(request, 'Settings saved.')
            return redirect('staff:settings')
        return render(
            request,
            'staff/settings.html',
            {
                'form': form,
                'color_schemes': ColorScheme.objects.order_by('-is_default', 'name'),
            },
        )


class ColorSchemeAddView(StaffRequiredMixin, View):
    staff_access = SUPERUSER

    def get(self, request):
        return render(
            request, 'staff/color_scheme_form.html', {'form': ColorSchemeForm(), 'title': 'Add Color Scheme'}
        )

    def post(self, request):
        form = ColorSchemeForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('staff:settings')
        return render(request, 'staff/color_scheme_form.html', {'form': form, 'title': 'Add Color Scheme'})


class ColorSchemeEditView(StaffRequiredMixin, View):
    staff_access = SUPERUSER

    def get(self, request, pk):
        scheme = get_object_or_404(ColorScheme, pk=pk)
        return render(
            request,
            'staff/color_scheme_form.html',
            {'form': ColorSchemeForm(instance=scheme), 'scheme': scheme, 'title': f'Edit — {scheme.name}'},
        )

    def post(self, request, pk):
        scheme = get_object_or_404(ColorScheme, pk=pk)
        form = ColorSchemeForm(request.POST, instance=scheme)
        if form.is_valid():
            form.save()
            return redirect('staff:settings')
        return render(
            request, 'staff/color_scheme_form.html', {'form': form, 'scheme': scheme, 'title': f'Edit — {scheme.name}'}
        )


class ColorSchemeDeleteView(StaffRequiredMixin, View):
    staff_access = SUPERUSER

    def post(self, request, pk):
        get_object_or_404(ColorScheme, pk=pk).delete()
        return redirect('staff:settings')


POPUP_STATUS_ORDER = {
    SitePopup.STATUS_LIVE: 0,
    SitePopup.STATUS_SCHEDULED: 1,
    SitePopup.STATUS_EXPIRED: 2,
    SitePopup.STATUS_OFF: 3,
}


class PopupListView(StaffRequiredMixin, View):
    def get(self, request):
        # Sign-ups: members whose source is this popup's own source (plan D21). No stored counters.
        popups = list(SitePopup.objects.annotate(signup_count=Count('signup_source__members')))
        now = timezone.now()
        for popup in popups:
            popup.status_key = popup.status(now)
            popup.status_name = SitePopup.STATUS_LABELS[popup.status_key]
        # Live first, then scheduled, expired, off; higher priority first within each (plan D22).
        popups.sort(key=lambda p: (POPUP_STATUS_ORDER[p.status_key], -p.priority, -p.created_at.timestamp()))
        return render(request, 'staff/popup/list.html', {'popups': popups})


def _popup_form_context(form, popup=None, *, title):
    schemes = list(ColorScheme.objects.order_by('-is_default', 'name'))
    return {
        'form': form,
        'popup': popup,
        'title': title,
        'color_schemes': schemes,
        'scheme_presets': {
            str(scheme.pk): {
                'bg_color': scheme.bg_color,
                'text_color': scheme.text_color,
                'primary_color': scheme.primary_color,
                'accent_color': scheme.accent_color,
            }
            for scheme in schemes
        },
        'picture_categories': MediaCategory.objects.all(),
    }


class PopupAddView(StaffRequiredMixin, View):
    def get(self, request):
        return render(request, 'staff/popup/form.html', _popup_form_context(PopupForm(), title='Add popup'))

    def post(self, request):
        form = PopupForm(request.POST)
        if form.is_valid():
            popup = form.save()
            messages.success(request, 'Popup saved. It starts switched off: activate it from the list when ready.')
            return redirect('staff:popup_edit', pk=popup.pk)
        return render(request, 'staff/popup/form.html', _popup_form_context(form, title='Add popup'))


class PopupEditView(StaffRequiredMixin, View):
    def get(self, request, pk):
        popup = get_object_or_404(SitePopup, pk=pk)
        return render(
            request, 'staff/popup/form.html', _popup_form_context(PopupForm(instance=popup), popup, title='Edit popup')
        )

    def post(self, request, pk):
        popup = get_object_or_404(SitePopup, pk=pk)
        form = PopupForm(request.POST, instance=popup)
        if form.is_valid():
            form.save()
            messages.success(request, 'Popup saved.')
            return redirect('staff:popups')
        return render(request, 'staff/popup/form.html', _popup_form_context(form, popup, title='Edit popup'))


class PopupPreviewView(StaffRequiredMixin, View):
    """
    POST the popup form's current values, get back a page holding the real popup component for them (plan D20a).
    Nothing is saved. Invalid fields fall back to the model's defaults so the preview always draws something. The page
    goes into an iframe on the form, which gives it the public site's own styles and a true phone width.
    """

    def post(self, request):
        form = PopupForm(request.POST)
        form.is_valid()  # builds form.instance from every field that is valid; the rest keep their defaults
        popup = form.instance
        pk = request.POST.get('popup_id', '')
        saved = SitePopup.objects.filter(pk=int(pk)).first() if pk.isdigit() else None
        # The component uses pk for ids and for the sign-up source; a new popup has none yet.
        popup.pk = saved.pk if saved else 0
        popup.is_preview = True
        return render(request, 'staff/popup/preview_frame.html', {'popup_candidates': [popup]})


class PopupCopyView(StaffRequiredMixin, View):
    def post(self, request, pk):
        popup = get_object_or_404(SitePopup, pk=pk)
        copy = duplicate_popup(popup)
        messages.success(request, f'Copied. "{copy.title}" is switched off.')
        return redirect('staff:popup_edit', pk=copy.pk)


class PopupToggleView(StaffRequiredMixin, View):
    def post(self, request, pk):
        popup = get_object_or_404(SitePopup, pk=pk)
        if popup.is_active:
            popup.deactivate()
        else:
            popup.activate()
        return redirect('staff:popups')


class PopupDeleteView(StaffRequiredMixin, View):
    def post(self, request, pk):
        popup = get_object_or_404(SitePopup, pk=pk)
        popup.delete()
        return redirect('staff:popups')


# ── Menu and events CSV import / export (Staff Manager tier) ──────────────────────

MENU_IMPORT_SESSION_KEY = 'menu_import'
MENU_IMPORT_MAX_BYTES = 2 * 1024 * 1024


def _is_import_kind(kind):
    return kind in (whole_menu.KIND, event_importers.NAME) or kind in menu_importers.KINDS


def _engine_kind(kind):
    """What menu_importers.parse/apply/export take for a kind name (not whole_menu)."""
    return event_importers.KIND if kind == event_importers.NAME else kind


def _menu_kind_or_404(kind):
    if not _is_import_kind(kind):
        raise Http404
    return kind


def _csv_download(text, filename):
    response = HttpResponse(text, content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


class MenuImportView(StaffRequiredMixin, View):
    """Choose a kind and upload a CSV; it waits in the session for the preview."""

    staff_access = MANAGER

    def _render(self, request, error=None, selected=''):
        kinds = (
            [
                {
                    'name': whole_menu.KIND,
                    'step': 0,
                    'label': 'Whole menu',
                    'description': whole_menu.DESCRIPTION,
                    'columns': [(c, whole_menu.EXAMPLE.get(c, '')) for c in whole_menu.COLUMNS],
                }
            ]
            + [
                {
                    'name': k,
                    'step': n,
                    'label': f'{n}. {k}',
                    'description': menu_importers.KIND_DESCRIPTIONS[k],
                    'columns': [
                        (c.name, menu_importers.KIND_EXAMPLES[k].get(c.name, ''))
                        for c in menu_importers.KINDS[k].columns
                    ],
                }
                for n, k in enumerate(menu_importers.KIND_ORDER, start=1)
            ]
            + [
                {
                    'name': event_importers.NAME,
                    'step': 0,
                    'label': event_importers.LABEL,
                    'description': event_importers.DESCRIPTION,
                    'columns': [
                        (c.name, event_importers.KIND.example.get(c.name, '')) for c in event_importers.KIND.columns
                    ],
                }
            ]
        )
        if selected not in {k['name'] for k in kinds}:
            selected = whole_menu.KIND
        return render(
            request,
            'staff/menu_import/upload.html',
            {
                'kinds': kinds,
                'error': error,
                'selected': selected,
                'pending': request.session.get(MENU_IMPORT_SESSION_KEY),
                'subscriber_count': SoHoMember.objects.filter(is_active=True, is_email_subscribed=True).count(),
                'interest_names': list(Interest.objects.filter(is_active=True).values_list('name', flat=True)),
            },
        )

    def get(self, request):
        return self._render(request, selected=request.GET.get('kind', ''))

    def post(self, request):
        kind = request.POST.get('kind', '')
        upload = request.FILES.get('file')
        if not _is_import_kind(kind):
            return self._render(request, 'Choose what the file contains.', kind)
        if not upload:
            return self._render(request, 'Choose a CSV file to upload.', kind)
        if upload.size > MENU_IMPORT_MAX_BYTES:
            return self._render(request, 'That file is larger than 2 MB — is it really a CSV export?', kind)
        text = menu_importers.read_csv_bytes(upload.read())
        request.session[MENU_IMPORT_SESSION_KEY] = {'kind': kind, 'text': text, 'filename': upload.name}
        return redirect('staff:menu_import_preview')


class MenuImportPreviewView(StaffRequiredMixin, View):
    """Show what the upload would change; Confirm saves it all, or nothing."""

    staff_access = MANAGER

    def _render(self, request, pending, result):
        if pending['kind'] == whole_menu.KIND:
            return render(
                request,
                'staff/menu_import/preview_sheet.html',
                {
                    'pending': pending,
                    'result': result,
                    'stages': [
                        {
                            'kind': s.kind,
                            'result': s.result,
                            'rows': [r for r in s.result.rows if r.action != 'unchanged'],
                            'counts': {a: s.result.count(a) for a in ('new', 'update', 'unchanged', 'error')},
                        }
                        for s in result.stages
                    ],
                    'row_errors': sorted(result.row_errors.items()),
                    'counts': {a: result.count(a) for a in ('new', 'update', 'unchanged', 'error')},
                },
            )
        rows = [r for r in result.rows if r.action != 'unchanged']
        return render(
            request,
            'staff/menu_import/preview.html',
            {
                'pending': pending,
                'result': result,
                'rows': rows,
                'counts': {a: result.count(a) for a in ('new', 'update', 'unchanged', 'error')},
            },
        )

    def get(self, request):
        pending = request.session.get(MENU_IMPORT_SESSION_KEY)
        if not pending:
            messages.info(request, 'Upload a CSV file to preview it.')
            return redirect('staff:menu_import')
        if pending['kind'] == whole_menu.KIND:
            return self._render(request, pending, whole_menu.parse_sheet(pending['text']))
        return self._render(request, pending, menu_importers.parse(_engine_kind(pending['kind']), pending['text']))

    def post(self, request):
        pending = request.session.get(MENU_IMPORT_SESSION_KEY)
        if request.POST.get('action') == 'cancel' or not pending:
            request.session.pop(MENU_IMPORT_SESSION_KEY, None)
            messages.info(request, 'Import cancelled — nothing was saved.')
            return redirect('staff:menu_import')
        try:
            if pending['kind'] == whole_menu.KIND:
                result = whole_menu.apply_sheet(pending['text'])
            else:
                result = menu_importers.apply(_engine_kind(pending['kind']), pending['text'])
        except (menu_importers.ImportRefused, whole_menu.SheetRefused) as exc:
            # The data changed since the preview (or the file was always bad): show why.
            messages.error(request, 'Nothing was saved — the file has errors.')
            return self._render(request, pending, exc.result)
        request.session.pop(MENU_IMPORT_SESSION_KEY, None)
        messages.success(
            request,
            f'Imported {pending["filename"]}: {result.count("new")} added, '
            f'{result.count("update")} updated, {result.count("unchanged")} unchanged.',
        )
        if pending['kind'] == event_importers.NAME:
            return redirect('staff:events')
        return redirect('staff:menu_import')


class MenuImportTemplateView(StaffRequiredMixin, View):
    staff_access = MANAGER

    def get(self, request, kind):
        kind = _menu_kind_or_404(kind)
        text = (
            whole_menu.template_csv() if kind == whole_menu.KIND else menu_importers.template_csv(_engine_kind(kind))
        )
        return _csv_download(text, f'{kind}-template.csv')


class MenuExportView(StaffRequiredMixin, View):
    staff_access = MANAGER

    def get(self, request, kind):
        kind = _menu_kind_or_404(kind)
        text = whole_menu.export_csv() if kind == whole_menu.KIND else menu_importers.export_csv(_engine_kind(kind))
        return _csv_download(text, f'{kind}-{timezone.localdate().isoformat()}.csv')


class SubscriberExportView(StaffRequiredMixin, View):
    """Newsletter subscribers (confirmed, still subscribed) with a Y / N / blank column per interest."""

    staff_access = MANAGER

    def get(self, request):
        return _csv_download(export_subscribers_csv(), f'subscribers-{timezone.localdate().isoformat()}.csv')


# ── Help ──────────────────────────────────────────────────────────────────────


class StaffHelpView(StaffRequiredMixin, View):
    staff_access = STAFF

    def get(self, request):
        topics = [
            {'id': topic_id, 'title': title}
            for topic_id, title, level in TOPICS
            if has_access(request.user, level, 'GET')  # topics for pages this user can open
        ]
        return render(
            request,
            'staff/help.html',
            {
                'topics': topics,
                'visible': {t['id'] for t in topics},
            },
        )


# ── Color Reference ───────────────────────────────────────────────────────────


class ColorReferenceView(StaffRequiredMixin, View):
    staff_access = STAFF

    def get(self, request):
        backgrounds = [
            {'var': '--color-bg-primary', 'label': 'Page background'},
            {'var': '--color-bg-secondary', 'label': 'Cards / panels'},
            {'var': '--color-bg-tertiary', 'label': 'Section backgrounds'},
            {'var': '--color-bg-accent', 'label': 'CTA / buttons'},
            {'var': '--color-bg-surface-light', 'label': 'Light surface'},
            {'var': '--color-bg-surface-light-raised', 'label': 'Light surface raised'},
            {'var': '--color-footer-bg', 'label': 'Footer background'},
        ]
        texts = [
            {'var': '--color-text-primary', 'label': 'Main body text'},
            {'var': '--color-text-secondary', 'label': 'Supporting text'},
            {'var': '--color-text-tertiary', 'label': 'Text on light bg'},
            {'var': '--color-text-accent', 'label': 'Links / prices'},
            {'var': '--color-text-heading', 'label': 'Headings'},
            {'var': '--color-footer-text', 'label': 'Footer primary'},
            {'var': '--color-footer-muted', 'label': 'Footer muted'},
            {'var': '--color-footer-subtle', 'label': 'Footer subtle'},
        ]
        golds = [
            {'var': '--color-gold-primary', 'label': 'Sandy gold (brand)'},
            {'var': '--color-gold-bright', 'label': 'Gold bright / hover'},
            {'var': '--color-gold-deep', 'label': 'Gold deep / borders'},
            {'var': '--color-gold-light', 'label': 'Gold light / tint'},
            {'var': '--color-accent-red', 'label': 'Brand red'},
            {'var': '--color-accent-red-deep', 'label': 'Red deep / hover'},
            {'var': '--color-accent-red-light', 'label': 'Red light / tint'},
        ]
        combos = [
            {'bg': '--color-bg-primary', 'text': '--color-text-primary'},
            {'bg': '--color-bg-secondary', 'text': '--color-text-primary'},
            {'bg': '--color-bg-tertiary', 'text': '--color-text-tertiary'},
            {'bg': '--color-bg-accent', 'text': '--color-text-heading'},
            {'bg': '--color-footer-bg', 'text': '--color-footer-text'},
        ]
        return render(
            request,
            'staff/colors.html',
            {
                'backgrounds': backgrounds,
                'texts': texts,
                'golds': golds,
                'combos': combos,
            },
        )


# ── Reviews ───────────────────────────────────────────────────────────────────


class ReviewListView(StaffRequiredMixin, View):
    def get(self, request):
        reviews = Review.objects.order_by('display_order', '-created_at')
        return render(request, 'staff/reviews/list.html', {'reviews': reviews})


class ReviewImportView(StaffRequiredMixin, View):
    def post(self, request):
        source = request.POST.get('source', '').strip()
        if source not in ('google', 'yelp'):
            messages.error(request, 'Unknown source.')
            return redirect('staff:reviews')

        out = StringIO()
        try:
            call_command('import_reviews', f'--source={source}', stdout=out)
            lines = [line for line in out.getvalue().strip().splitlines() if line.strip()]
            messages.success(request, lines[-1] if lines else 'Import complete.')
        except Exception as e:
            messages.error(request, f'Import failed: {e}')

        return redirect('staff:reviews')


class ReviewToggleView(StaffRequiredMixin, View):
    def post(self, request, pk):
        review = get_object_or_404(Review, pk=pk)
        review.is_active = not review.is_active
        review.save(update_fields=['is_active'])
        return redirect('staff:reviews')


class ReviewFeatureView(StaffRequiredMixin, View):
    def post(self, request, pk):
        review = get_object_or_404(Review, pk=pk)
        review.is_featured = not review.is_featured
        review.save(update_fields=['is_featured'])
        return redirect('staff:reviews')


class ReviewDeleteView(StaffRequiredMixin, View):
    def post(self, request, pk):
        review = get_object_or_404(Review, pk=pk)
        review.delete()
        messages.success(request, 'Review deleted.')
        return redirect('staff:reviews')


# ── Social posts ──────────────────────────────────────────────────────────────


class SocialPostsView(StaffRequiredMixin, View):
    """
    The hand-kept list of post links for the social pages (docs/plans/social-posts.md). Managers only, like the other
    Content pages. POST action=add|hide|show|remove, then back to the list.
    """

    staff_access = MANAGER
    template_name = 'staff/social_posts.html'

    def get(self, request):
        return self.render_page(request, SocialPostForm())

    def render_page(self, request, form):
        posts = list(SocialPost.objects.all())
        shown = {post.pk for post in SocialPost.shown()}
        for post in posts:
            post.is_shown = post.pk in shown
        return render(request, self.template_name, {'form': form, 'posts': posts, 'show_count': SHOW_COUNT})

    def post(self, request):
        action = request.POST.get('action')
        if action == 'add':
            form = SocialPostForm(request.POST)
            if not form.is_valid():
                return self.render_page(request, form)
            post = form.save()
            messages.success(request, f'{post.get_platform_display()} post added at the bottom of the list.')
            return redirect('staff:social_posts')

        pk = request.POST.get('pk', '')
        if not pk.isdigit():
            raise Http404
        post = get_object_or_404(SocialPost, pk=pk)
        if action in ('hide', 'show'):
            post.is_active = action == 'show'
            post.save(update_fields=['is_active', 'updated_at'])
            messages.success(request, 'Post shown again.' if post.is_active else 'Post hidden.')
        elif action == 'remove':
            post.delete()
            messages.success(request, 'Post removed from the list.')
        else:
            messages.error(request, 'Unknown action.')
        return redirect('staff:social_posts')


# ── Menu Items ────────────────────────────────────────────────────────────────


class MenuItemListView(StaffRequiredMixin, View):
    staff_access = STAFF

    def get(self, request):
        from apps.menu.models import MenuItem

        qs = MenuItem.objects.prefetch_related('images').order_by('name')

        search = request.GET.get('q', '').strip()
        avail_filter = request.GET.get('avail', '')
        flag_filter = request.GET.get('flag', '')

        if search:
            qs = qs.filter(name__icontains=search)
        if avail_filter == 'available':
            qs = qs.filter(is_available=True)
        elif avail_filter == 'unavailable':
            qs = qs.filter(is_available=False)
        if flag_filter == 'featured':
            qs = qs.filter(is_featured=True)
        elif flag_filter == 'new':
            qs = qs.filter(is_new=True)
        elif flag_filter == 'chef':
            qs = qs.filter(is_chef_special=True)
        elif flag_filter == 'seasonal':
            qs = qs.filter(is_seasonal=True)

        total = qs.count()

        return render(
            request,
            'staff/menu/item_list.html',
            {
                'items': qs,
                'total': total,
                'search': search,
                'avail_filter': avail_filter,
                'flag_filter': flag_filter,
            },
        )


def _placements_context(item, can_edit, row_forms=None, add_form=None, notice=''):
    """
    Context for staff/menu/_item_placements.html: one row per category the item
    is in, with the menus that category reaches. row_forms: {pk: bound form}.
    """
    from apps.menu.models import MenuItemCategoryAssignment

    placements = (
        MenuItemCategoryAssignment.objects.filter(menu_item=item)
        .select_related('category', 'subcategory')
        .prefetch_related('category__menu_assignments__menu')
        .order_by('category__name')
    )
    rows = []
    for placement in placements:
        form = None
        if can_edit:
            form = (row_forms or {}).get(placement.pk) or PlacementForm(instance=placement, prefix=f'p{placement.pk}')
        rows.append(
            {
                'placement': placement,
                'form': form,
                'menus': sorted(a.menu.title for a in placement.category.menu_assignments.all()),
            }
        )
    if can_edit and add_form is None:
        add_form = PlacementAddForm(item=item, prefix='new')
    return {
        'item': item,
        'can_edit': can_edit,
        'placement_rows': rows,
        'add_form': add_form,
        'placement_notice': notice,
    }


def _item_url(item, back_url):
    """The item page, carrying ?next= only when it isn't the plain list URL."""
    url = reverse('staff:menu_item', args=[item.pk])
    if back_url != reverse('staff:menu_item_list'):
        url += '?' + urlencode({'next': back_url})
    return url


def _unique_slug(model, name, fallback):
    """Slug from the name; -2, -3 … if taken (two records may share a name)."""
    base = slugify(name)[: model._meta.get_field('slug').max_length - 10] or fallback
    slug, n = base, 1
    while model.objects.filter(slug=slug).exists():
        n += 1
        slug = f'{base}-{n}'
    return slug


class MenuItemDetailView(StaffRequiredMixin, View):
    """
    The item page. GET is open to every staff tier (read-only for Tier 2);
    POST saves Details + Sizes & add-ons together and needs a manager
    (StaffRequiredMixin).
    """

    staff_access = STAFF

    def _render(self, request, item, form, back_url, variations=None, addons=None):
        can_edit = is_manager(request.user)
        if can_edit and variations is None:
            variations = VariationFormSet(instance=item, prefix='variations')
            addons = AddonFormSet(instance=item, prefix='addons')
        # After a failed save, open on Sizes & add-ons if that's the only part with errors.
        options_invalid = (
            can_edit and variations.is_bound and form.is_valid() and not (variations.is_valid() and addons.is_valid())
        )
        return render(
            request,
            'staff/menu/item.html',
            {
                'item': item,
                'form': form,
                'variations': variations,
                'addons': addons,
                'back_url': back_url,
                'can_edit': can_edit,
                'initial_tab': 'sizes' if options_invalid else 'details',
                **_placements_context(item, can_edit),
                'pictures': _item_pictures(item),
                'picture_categories': MediaCategory.objects.all() if can_edit else [],
                'picker_category': getattr(_picker_default_category(item), 'slug', '') if can_edit else '',
            },
        )

    def _back_url(self, request, data):
        return _safe_next(request, data.get('next'), default=reverse('staff:menu_item_list'))

    def get(self, request, pk):
        from apps.menu.models import MenuItem

        item = get_object_or_404(MenuItem, pk=pk)
        form = MenuItemForm(instance=item, read_only=not is_manager(request.user))
        return self._render(request, item, form, self._back_url(request, request.GET))

    def post(self, request, pk):
        from apps.menu.models import MenuItem

        item = get_object_or_404(MenuItem, pk=pk)
        back_url = self._back_url(request, request.POST)
        form = MenuItemForm(request.POST, instance=item)
        variations = VariationFormSet(request.POST, instance=item, prefix='variations')
        addons = AddonFormSet(request.POST, instance=item, prefix='addons')
        if all([form.is_valid(), variations.is_valid(), addons.is_valid()]):
            with transaction.atomic():
                form.save()
                variations.save()
                addons.save()
                item.sync_option_flags()
            messages.success(request, 'Saved.')
            return redirect(_item_url(item, back_url))
        return self._render(request, item, form, back_url, variations, addons)


class MenuListView(StaffRequiredMixin, View):
    staff_access = STAFF

    def get(self, request):
        menus = Menu.objects.annotate(category_count=Count('menu_category_assignments')).order_by('menu_type', 'title')
        return render(request, 'staff/menu/menu_list.html', {'menus': menus})


class MenuAddView(StaffRequiredMixin, View):
    """New menu: the Settings form. Saving opens its page."""

    staff_access = MANAGER

    def get(self, request):
        return render(
            request, 'staff/menu/menu_form.html', {'form': MenuForm(), 'title': 'Add Menu', 'can_edit': True}
        )

    def post(self, request):
        form = MenuForm(request.POST)
        if not form.is_valid():
            return render(request, 'staff/menu/menu_form.html', {'form': form, 'title': 'Add Menu', 'can_edit': True})
        menu = form.save(commit=False)
        menu.slug = _unique_slug(Menu, menu.title, 'menu')
        menu.save()
        form.save_m2m()
        form.save()  # empties the homepage slot's previous holder
        messages.success(request, f'Added "{menu.title}". Now add its categories.')
        return redirect(reverse('staff:menu_detail', args=[menu.pk]) + '#categories')


class MenuDetailView(StaffRequiredMixin, View):
    """One menu. GET is open to every staff tier (read-only for Tier 2); POST needs a manager."""

    staff_access = STAFF

    def _render(self, request, menu, form, open_category=None):
        can_edit = is_manager(request.user)
        return render(
            request,
            'staff/menu/menu_form.html',
            {
                'form': form,
                'title': menu.title,
                **_menu_categories_context(menu, can_edit, open_category=open_category),
            },
        )

    def get(self, request, pk):
        menu = get_object_or_404(Menu, pk=pk)
        # ?open=<category pk>: a Categories action without JavaScript comes back with that category open.
        open_param = request.GET.get('open', '')
        open_category = int(open_param) if open_param.isdigit() else None
        form = MenuForm(instance=menu, read_only=not is_manager(request.user))
        return self._render(request, menu, form, open_category)

    def post(self, request, pk):
        menu = get_object_or_404(Menu, pk=pk)
        form = MenuForm(request.POST, instance=menu)
        if not form.is_valid():
            return self._render(request, Menu.objects.get(pk=pk), form)
        form.save()
        messages.success(request, 'Saved.')
        return redirect('staff:menu_detail', pk=menu.pk)


class CategoryListView(StaffRequiredMixin, View):
    """Every category, including inactive ones and ones on no menu."""

    staff_access = STAFF

    def get(self, request):
        categories = (
            MenuCategory.objects.annotate(item_count=Count('item_assignments', distinct=True))
            .prefetch_related(
                Prefetch(
                    'menu_assignments',
                    queryset=MenuCategoryAssignment.objects.select_related('menu').order_by('menu__title'),
                )
            )
            .order_by('category_type', 'order', 'name')
        )
        return render(request, 'staff/menu/category_list.html', {'categories': categories})


class CategoryAddView(StaffRequiredMixin, View):
    """New category: the full settings form. Saving opens its page; it isn't on any menu yet."""

    staff_access = MANAGER

    def _render(self, request, form):
        # Blank display name would hide the heading, so on create it defaults to the name (as B2's + New category).
        form.fields['display_name'].help_text = 'Blank uses the name.'
        return render(
            request,
            'staff/menu/category_form.html',
            {
                'category': None,
                'form': form,
                'can_edit': True,
                'back_url': reverse('staff:categories'),
            },
        )

    def get(self, request):
        return self._render(request, CategoryForm())

    def post(self, request):
        form = CategoryForm(request.POST)
        if not form.is_valid():
            return self._render(request, form)
        category = form.save(commit=False)
        category.display_name = category.display_name or category.name
        category.slug = _unique_slug(MenuCategory, category.name, 'category')
        category.save()
        messages.success(request, f'Added "{category.name}". Put it on a menu from the menu\'s Categories tab.')
        return redirect('staff:category', pk=category.pk)


class CategoryDetailView(StaffRequiredMixin, View):
    """A category's settings. GET is open to every staff tier (read-only for Tier 2); POST needs a manager."""

    staff_access = STAFF

    def _render(self, request, category, form, back_url):
        menus = Menu.objects.filter(menu_category_assignments__category=category).order_by('title')
        can_edit = is_manager(request.user)
        return render(
            request,
            'staff/menu/category_form.html',
            {
                'category': category,
                'form': form,
                'menus': menus,
                'back_url': back_url,
                'can_edit': can_edit,
                'item_count': category.item_assignments.count(),
                **_category_groups_context(category, can_edit),
            },
        )

    def _back_url(self, request, data):
        return _safe_next(request, data.get('next'), default=reverse('staff:categories'))

    def get(self, request, pk):
        category = get_object_or_404(MenuCategory, pk=pk)
        form = CategoryForm(instance=category, read_only=not is_manager(request.user))
        return self._render(request, category, form, self._back_url(request, request.GET))

    def post(self, request, pk):
        category = get_object_or_404(MenuCategory, pk=pk)
        back_url = self._back_url(request, request.POST)
        form = CategoryForm(request.POST, instance=category)
        if not form.is_valid():
            return self._render(request, MenuCategory.objects.get(pk=pk), form, back_url)
        form.save()
        messages.success(request, 'Saved.')
        url = reverse('staff:category', args=[category.pk])
        if back_url != reverse('staff:categories'):
            url += '?' + urlencode({'next': back_url})
        return redirect(url)


def _group_links(category):
    """The category's attached (active) option-group links, in order."""
    return list(category.option_group_links.filter(is_active=True).select_related('group').order_by('order', 'pk'))


def _tidy_group_links(category):
    """Number the attached groups 1..n in their current order (detached links keep theirs)."""
    links = _group_links(category)
    for position, link in enumerate(links, start=1):
        if link.order != position:
            link.order = position
            link.save(update_fields=['order', 'updated_at'])
    return links


def _category_groups_context(category, can_edit, notice='', new_form=None, attach_error=''):
    """Option groups section of a category's page (also the response to every action)."""
    links = _group_links(category)
    group_ids = [link.group_id for link in links]
    choices = {}
    for choice in OptionChoice.objects.filter(group_id__in=group_ids, is_active=True).order_by('order', 'id'):
        choices.setdefault(choice.group_id, []).append(choice)
    also_in = {}
    others = (
        CategoryOptionGroup.objects.filter(group_id__in=group_ids, is_active=True)
        .exclude(category=category)
        .select_related('category')
        .order_by('category__name')
    )
    for link in others:
        also_in.setdefault(link.group_id, []).append(link.category.name)
    rows = [
        {
            'link': link,
            'group': link.group,
            'choices': choices.get(link.group_id, []),
            'also_in': also_in.get(link.group_id, []),
        }
        for link in links
    ]
    attachable = OptionGroup.objects.exclude(pk__in=group_ids).order_by('name') if can_edit else []
    return {
        'group_rows': rows,
        'attachable_groups': attachable,
        'groups_notice': notice,
        'group_new_form': new_form or (OptionGroupNewForm(prefix='newgroup') if can_edit else None),
        'attach_error': attach_error,
        'category_url': reverse('staff:category', args=[category.pk]),
    }


class CategoryOptionGroupsView(StaffRequiredMixin, View):
    """
    Option groups section of a category's page. POST action=attach|new|up|down|detach
    saves straight away; fetch() gets the re-rendered partial back, a plain post is
    redirected to the category page. Detach switches the link off (CSV imports never
    delete, so the portal doesn't either); attaching the same group again switches it back on.
    """

    staff_access = MANAGER

    def _respond(self, request, category, notice='', invalid=False, **kwargs):
        if request.headers.get('X-Requested-With') == 'fetch':
            return render(
                request,
                'staff/menu/_category_option_groups.html',
                {
                    'category': category,
                    'can_edit': True,
                    **_category_groups_context(category, True, notice=notice, **kwargs),
                },
            )
        if invalid:
            messages.error(request, 'Nothing was saved — please check that entry and try again.')
        elif notice:
            messages.success(request, notice)
        return redirect(reverse('staff:category', args=[category.pk]) + '#option-groups')

    def _attach(self, category, group):
        """Add the group at the end; a detached link is switched back on rather than duplicated."""
        link = CategoryOptionGroup.objects.filter(category=category, group=group).first()
        if link and link.is_active:
            return
        position = len(_tidy_group_links(category)) + 1
        if link:
            link.is_active, link.order = True, position
            link.save(update_fields=['is_active', 'order', 'updated_at'])
        else:
            CategoryOptionGroup.objects.create(category=category, group=group, order=position)

    def get(self, request, pk):
        category = get_object_or_404(MenuCategory, pk=pk)
        return render(
            request,
            'staff/menu/_category_option_groups.html',
            {'category': category, 'can_edit': True, **_category_groups_context(category, True)},
        )

    def post(self, request, pk):
        category = get_object_or_404(MenuCategory, pk=pk)
        action = request.POST.get('action')
        if action == 'attach':
            group_id = request.POST.get('group', '')
            group = OptionGroup.objects.filter(pk=group_id if group_id.isdigit() else 0).first()
            if group is None:
                return self._respond(request, category, invalid=True, attach_error='Choose a group to add.')
            with transaction.atomic():
                self._attach(category, group)
            return self._respond(request, category, f'Added {group.name}.')
        if action == 'new':
            form = OptionGroupNewForm(request.POST, prefix='newgroup')
            if not form.is_valid():
                return self._respond(request, category, invalid=True, new_form=form)
            with transaction.atomic():
                group = form.save()
                self._attach(category, group)
            return self._respond(request, category, f'Created {group.name}. Open it to add its choices.')
        if action not in ('up', 'down', 'detach'):
            return HttpResponse('Unknown action', status=400)
        link_id = request.POST.get('link', '')
        link = get_object_or_404(
            CategoryOptionGroup, pk=link_id if link_id.isdigit() else 0, category=category, is_active=True
        )
        with transaction.atomic():
            if action == 'detach':
                link.is_active = False
                link.save(update_fields=['is_active', 'updated_at'])
                _tidy_group_links(category)
                return self._respond(request, category, f'Took {link.group.name} off this category.')
            links = _tidy_group_links(category)
            index = next(i for i, other in enumerate(links) if other.pk == link.pk)
            swap = index - 1 if action == 'up' else index + 1
            if 0 <= swap < len(links):
                other = links[swap]
                link.order, other.order = other.order, link.order
                link.save(update_fields=['order', 'updated_at'])
                other.save(update_fields=['order', 'updated_at'])
        return self._respond(request, category)


class OptionGroupDetailView(StaffRequiredMixin, View):
    """An option group and its choices. GET is open to every staff tier (read-only for Tier 2); POST needs a manager."""

    staff_access = STAFF

    def _back_url(self, request, data):
        return _safe_next(request, data.get('next'), default=reverse('staff:categories'))

    def _render(self, request, group, form, choices, back_url):
        categories = MenuCategory.objects.filter(
            option_group_links__group=group, option_group_links__is_active=True
        ).order_by('name')
        return render(
            request,
            'staff/menu/option_group_form.html',
            {
                'group': group,
                'form': form,
                'choices': choices,
                'back_url': back_url,
                'can_edit': is_manager(request.user),
                'used_in': categories,
                'saved_choices': group.choices.order_by('order', 'id'),
            },
        )

    def get(self, request, pk):
        group = get_object_or_404(OptionGroup, pk=pk)
        read_only = not is_manager(request.user)
        form = OptionGroupForm(instance=group, read_only=read_only)
        choices = None if read_only else OptionChoiceFormSet(instance=group, prefix='choices')
        return self._render(request, group, form, choices, self._back_url(request, request.GET))

    def post(self, request, pk):
        group = get_object_or_404(OptionGroup, pk=pk)
        back_url = self._back_url(request, request.POST)
        form = OptionGroupForm(request.POST, instance=group)
        choices = OptionChoiceFormSet(request.POST, instance=group, prefix='choices')
        if not (form.is_valid() and choices.is_valid()):
            return self._render(request, OptionGroup.objects.get(pk=pk), form, choices, back_url)
        with transaction.atomic():
            form.save()
            choices.save()
        messages.success(request, 'Saved.')
        url = reverse('staff:option_group', args=[group.pk])
        if back_url != reverse('staff:categories'):
            url += '?' + urlencode({'next': back_url})
        return redirect(url)


def _menu_assignments(menu):
    return list(menu.menu_category_assignments.select_related('category').order_by('display_order', 'pk'))


def _tidy_menu_categories(menu):
    """Number the menu's categories 1..n in their current order."""
    assignments = _menu_assignments(menu)
    for n, assignment in enumerate(assignments, start=1):
        if assignment.display_order != n:
            assignment.display_order = n
            assignment.save(update_fields=['display_order'])
    return assignments


def _category_placements(category):
    """A category's placements in the order customers see them."""
    return list(
        MenuItemCategoryAssignment.objects.filter(category=category)
        .select_related('menu_item', 'subcategory')
        .order_by('subcategory__order', 'order', 'menu_item__name', 'pk')
    )


def _tidy_category_items(category):
    """Number the category's placements 1..n in their current order."""
    placements = _category_placements(category)
    for n, placement in enumerate(placements, start=1):
        if placement.order != n:
            placement.order = n
            placement.save(update_fields=['order'])
    return placements


def _menu_categories_context(
    menu, can_edit, add_form=None, new_form=None, notice='', new_form_open=False, open_category=None
):
    """Context for staff/menu/_menu_categories.html: each category on the menu with its items."""
    placements = (
        MenuItemCategoryAssignment.objects.select_related('menu_item', 'subcategory')
        .prefetch_related('menu_item__variations')
        .order_by('subcategory__order', 'order', 'menu_item__name', 'pk')
    )
    assignments = (
        menu.menu_category_assignments.select_related('category')
        .prefetch_related(
            Prefetch('category__item_assignments', queryset=placements, to_attr='staff_placements'),
            'category__menu_assignments__menu',
        )
        .order_by('display_order', 'pk')
    )
    assignments = list(assignments)
    for a in assignments:
        # Items move only within their subcategory: that's how customers see them grouped.
        items = a.category.staff_placements
        for i, placement in enumerate(items):
            placement.can_up = i > 0 and items[i - 1].subcategory_id == placement.subcategory_id
            placement.can_down = i + 1 < len(items) and items[i + 1].subcategory_id == placement.subcategory_id
    rows = [
        {
            'assignment': a,
            'category': a.category,
            'placements': a.category.staff_placements,
            'has_groups': any(p.subcategory_id for p in a.category.staff_placements),
            'also_on': sorted(x.menu.title for x in a.category.menu_assignments.all() if x.menu_id != menu.pk),
        }
        for a in assignments
    ]
    if can_edit:
        add_form = add_form or MenuCategoryAddForm(menu=menu, prefix='add')
        new_form = new_form or MenuCategoryNewForm(
            prefix='newcat', initial={'category_type': 'drinks' if menu.menu_type == 'drinks' else 'food'}
        )
    return {
        'menu': menu,
        'can_edit': can_edit,
        'category_rows': rows,
        'add_form': add_form,
        'new_form': new_form,
        'menu_url': reverse('staff:menu_detail', args=[menu.pk]) + '#categories',
        'categories_notice': notice,
        'new_form_open': new_form_open,
        'open_category': open_category,
    }


class MenuCategoriesView(StaffRequiredMixin, View):
    """
    Categories on a menu. GET: the partial. POST action=add|new|up|down|remove, or
    items_add|item_up|item_down|item_remove for the items in a category, saves straight
    away; a fetch() request gets the partial back, a plain form post is redirected to
    the menu page. Removing only unlinks: categories and items are never deleted.
    """

    staff_access = MANAGER

    def _respond(self, request, menu, notice='', invalid=False, category=None, **kwargs):
        if request.headers.get('X-Requested-With') == 'fetch':
            return render(
                request,
                'staff/menu/_menu_categories.html',
                _menu_categories_context(menu, True, notice=notice, **kwargs),
            )
        if invalid:
            messages.error(request, 'Nothing was saved — please check that entry and try again.')
        elif notice:
            messages.success(request, notice)
        url = reverse('staff:menu_detail', args=[menu.pk])
        if category is not None:
            # Back to the category the change was made in, open (2026-12-07: moving items lost the place).
            return redirect(f'{url}?open={category.pk}#category-{category.pk}')
        return redirect(url + '#categories')

    def get(self, request, pk):
        menu = get_object_or_404(Menu, pk=pk)
        return render(request, 'staff/menu/_menu_categories.html', _menu_categories_context(menu, True))

    def post(self, request, pk):
        menu = get_object_or_404(Menu, pk=pk)
        action = request.POST.get('action')
        with transaction.atomic():
            if action in ('items_add', 'item_up', 'item_down', 'item_remove'):
                return self._items(request, menu, action)
            assignments = _tidy_menu_categories(menu)
            if action == 'add':
                return self._add(request, menu, assignments)
            if action == 'new':
                return self._new(request, menu, assignments)
            if action not in ('up', 'down', 'remove'):
                return HttpResponse('Unknown action', status=400)
            assignment_id = request.POST.get('assignment', '')
            assignment = get_object_or_404(
                MenuCategoryAssignment, pk=assignment_id if assignment_id.isdigit() else 0, menu=menu
            )
            name = assignment.category.name
            if action == 'remove':
                assignment.delete()
                _tidy_menu_categories(menu)
                return self._respond(request, menu, f'Took {name} off this menu. Its items are unchanged.')
            index = next(i for i, a in enumerate(assignments) if a.pk == assignment.pk)
            other = index - 1 if action == 'up' else index + 1
            if 0 <= other < len(assignments):
                assignments[index], assignments[other] = assignments[other], assignments[index]
                for n, a in enumerate(assignments, start=1):
                    a.display_order = n
                    a.save(update_fields=['display_order'])
        return self._respond(request, menu, category=assignment.category)

    def _items(self, request, menu, action):
        if action == 'items_add':
            assignment = self._assignment(request, menu)
            notice = self._add_items(assignment.category, request.POST.getlist('item_ids'))
            return self._respond(request, menu, notice, category=assignment.category)
        placement_id = request.POST.get('placement', '')
        placement = get_object_or_404(
            MenuItemCategoryAssignment.objects.select_related('category', 'menu_item'),
            pk=placement_id if placement_id.isdigit() else 0,
            category__menu_assignments__menu=menu,
        )
        if action == 'item_remove':
            placement.delete()
            notice = f'Took {placement.menu_item.name} out of {placement.category.name}.'
            return self._respond(request, menu, notice, category=placement.category)
        placements = _tidy_category_items(placement.category)
        index = next(i for i, p in enumerate(placements) if p.pk == placement.pk)
        other = index - 1 if action == 'item_up' else index + 1
        if 0 <= other < len(placements) and placements[other].subcategory_id == placements[index].subcategory_id:
            placements[index].order, placements[other].order = placements[other].order, placements[index].order
            placements[index].save(update_fields=['order'])
            placements[other].save(update_fields=['order'])
        return self._respond(request, menu, category=placement.category)

    def _assignment(self, request, menu):
        assignment_id = request.POST.get('assignment', '')
        return get_object_or_404(
            MenuCategoryAssignment.objects.select_related('category'),
            pk=assignment_id if assignment_id.isdigit() else 0,
            menu=menu,
        )

    def _add_items(self, category, ids):
        ids = list(dict.fromkeys(int(i) for i in ids if str(i).isdigit()))  # in the order picked
        items = {i.pk: i for i in MenuItem.objects.filter(pk__in=ids).exclude(category_assignments__category=category)}
        order = category.item_assignments.aggregate(last=Max('order'))['last'] or 0
        added = 0
        for pk in ids:
            if pk in items:
                order += 1
                added += 1
                MenuItemCategoryAssignment.objects.create(menu_item=items[pk], category=category, order=order)
        if not added:
            return 'No new items added.'
        return f'Added {added} item{"" if added == 1 else "s"} to {category.name}.'

    def _add(self, request, menu, assignments):
        form = MenuCategoryAddForm(request.POST, menu=menu, prefix='add')
        if not form.is_valid():
            return self._respond(request, menu, invalid=True, add_form=form)
        category = get_object_or_404(MenuCategory, pk=form.cleaned_data['category'])
        MenuCategoryAssignment.objects.create(menu=menu, category=category, display_order=len(assignments) + 1)
        count = category.item_assignments.count()
        return self._respond(request, menu, f'Added {category.name} with {count} item{"" if count == 1 else "s"}.')

    def _new(self, request, menu, assignments):
        form = MenuCategoryNewForm(request.POST, prefix='newcat')
        if not form.is_valid():
            return self._respond(request, menu, invalid=True, new_form=form, new_form_open=True)
        category = form.save(commit=False)
        category.slug = _unique_slug(MenuCategory, category.name, 'category')
        category.save()
        MenuCategoryAssignment.objects.create(menu=menu, category=category, display_order=len(assignments) + 1)
        return self._respond(request, menu, f'Created {category.name}. It has no items yet.')


ITEM_PICKER_PAGE_SIZE = 48


class MenuCategoryItemPickerView(StaffRequiredMixin, View):
    """GET ?assignment=&q=&page= → a page of the item library for a category on this menu."""

    staff_access = MANAGER

    def get(self, request, pk):
        assignment_id = request.GET.get('assignment', '')
        assignment = get_object_or_404(
            MenuCategoryAssignment, pk=assignment_id if assignment_id.isdigit() else 0, menu_id=pk
        )
        items = MenuItem.objects.prefetch_related('variations').order_by('name', 'pk')
        q = request.GET.get('q', '').strip()
        if q:
            items = items.filter(name__icontains=q)
        try:
            page = max(1, int(request.GET.get('page', 1)))
        except ValueError:
            page = 1
        start = (page - 1) * ITEM_PICKER_PAGE_SIZE
        found = list(items[start : start + ITEM_PICKER_PAGE_SIZE + 1])
        placed = set(assignment.category.item_assignments.values_list('menu_item_id', flat=True))
        for item in found:
            item.added = item.pk in placed
        return render(
            request,
            'staff/menu/_item_picker_grid.html',
            {
                'items': found[:ITEM_PICKER_PAGE_SIZE],
                'next_page': page + 1 if len(found) > ITEM_PICKER_PAGE_SIZE else None,
            },
        )


class MenuItemAddView(StaffRequiredMixin, View):
    """New item: the Details form. Saving opens its item page for sizes and pictures."""

    staff_access = MANAGER

    def _render(self, request, form, back_url):
        return render(request, 'staff/menu/item_add.html', {'form': form, 'back_url': back_url})

    def _back_url(self, request, data):
        return _safe_next(request, data.get('next'), default=reverse('staff:menu_item_list'))

    def get(self, request):
        return self._render(request, MenuItemForm(), self._back_url(request, request.GET))

    def post(self, request):
        back_url = self._back_url(request, request.POST)
        form = MenuItemForm(request.POST)
        if not form.is_valid():
            return self._render(request, form, back_url)
        item = form.save(commit=False)
        item.slug = _unique_slug(MenuItem, item.name, 'item')
        item.save()
        messages.success(
            request,
            f'Added "{item.name}". Customers won\'t see it until you add it to a category below.',
        )
        return redirect(_item_url(item, back_url) + '#menus')


class MenuItemPlacementsView(StaffRequiredMixin, View):
    """
    On menus tab. GET: the partial. POST action=add|save|remove saves straight
    away; a fetch() request gets the re-rendered partial back, a plain form post
    is redirected to the item page. Remove deletes the placement only.
    """

    staff_access = MANAGER

    def _item(self, pk):
        from apps.menu.models import MenuItem

        return get_object_or_404(MenuItem, pk=pk)

    def _partial(self, request, item, **kwargs):
        return render(request, 'staff/menu/_item_placements.html', _placements_context(item, True, **kwargs))

    def _respond(self, request, item, notice='', invalid=False, **kwargs):
        if request.headers.get('X-Requested-With') == 'fetch':
            return self._partial(request, item, notice=notice, **kwargs)
        if invalid:
            messages.error(request, 'Nothing was saved — please check that entry and try again.')
        elif notice:
            messages.success(request, notice)
        return redirect(reverse('staff:menu_item', args=[item.pk]) + '#menus')

    def get(self, request, pk):
        return self._partial(request, self._item(pk))

    def post(self, request, pk):
        from apps.menu.models import MenuItemCategoryAssignment

        item = self._item(pk)
        action = request.POST.get('action')
        if action == 'add':
            form = PlacementAddForm(request.POST, item=item, prefix='new')
            if not form.is_valid():
                return self._respond(request, item, invalid=True, add_form=form)
            placement = form.save()
            return self._respond(request, item, f'Added to {placement.category.name}.')
        if action not in ('save', 'remove'):
            return HttpResponse('Unknown action', status=400)
        placement_id = request.POST.get('placement', '')
        placement = get_object_or_404(
            MenuItemCategoryAssignment, pk=placement_id if placement_id.isdigit() else 0, menu_item=item
        )
        if action == 'remove':
            name = placement.category.name
            placement.delete()
            return self._respond(request, item, f'Removed from {name}.')
        form = PlacementForm(request.POST, instance=placement, prefix=f'p{placement.pk}')
        if not form.is_valid():
            return self._respond(request, item, invalid=True, row_forms={placement.pk: form})
        form.save()
        return self._respond(request, item, f'Saved {placement.category.name}.')


class MenuItemImagesView(StaffRequiredMixin, View):
    """Old images page: pictures now live on the item page."""

    def get(self, request, pk):
        return redirect(reverse('staff:menu_item', args=[pk]) + '#pictures')


# ── Menu item pictures (item page, Pictures section) ─────────────────────────

PICKER_PAGE_SIZE = 48


def _item_pictures(item):
    return list(item.images.select_related('media_item').order_by('display_order', 'pk'))


def _tidy_pictures(item):
    """Number the pictures 1..n in their current order and make sure one is main."""
    pictures = _item_pictures(item)
    for n, picture in enumerate(pictures, start=1):
        if picture.display_order != n:
            picture.display_order = n
            picture.save(update_fields=['display_order', 'updated_at'])
    if pictures and not any(p.is_primary for p in pictures):
        pictures[0].is_primary = True
        pictures[0].save()
    return pictures


def _picker_default_category(item):
    """The media category named like the item's first placement's category, if any."""
    placement = item.category_assignments.select_related('category').order_by('pk').first()
    if not placement:
        return None
    return MediaCategory.objects.filter(name__iexact=placement.category.name).first()


class MenuItemPicturesView(StaffRequiredMixin, View):
    """
    GET: the Pictures section partial. POST action=add|remove|primary|up|down
    changes the item's pictures; a fetch() request gets the re-rendered partial
    back, a plain form post is redirected to the item page.
    Removing only unlinks the picture — the MediaItem and its file stay.
    """

    staff_access = MANAGER

    def _item(self, pk):
        from apps.menu.models import MenuItem

        return get_object_or_404(MenuItem, pk=pk)

    def _respond(self, request, item, notice=''):
        if request.headers.get('X-Requested-With') == 'fetch':
            return render(
                request,
                'staff/menu/_item_pictures.html',
                {
                    'item': item,
                    'pictures': _item_pictures(item),
                    'can_edit': True,
                    'notice': notice,
                },
            )
        if notice:
            messages.success(request, notice)
        return redirect(reverse('staff:menu_item', args=[item.pk]) + '#pictures')

    def get(self, request, pk):
        item = self._item(pk)
        return render(
            request,
            'staff/menu/_item_pictures.html',
            {
                'item': item,
                'pictures': _item_pictures(item),
                'can_edit': True,
            },
        )

    def post(self, request, pk):
        from apps.menu.models import MenuItemImage

        item = self._item(pk)
        action = request.POST.get('action')
        with transaction.atomic():
            pictures = _tidy_pictures(item)
            if action == 'add':
                return self._respond(request, item, self._add(item, pictures, request.POST.getlist('media_ids')))
            if action not in ('remove', 'primary', 'up', 'down'):
                return HttpResponse('Unknown action', status=400)
            picture_id = request.POST.get('picture', '')
            picture = get_object_or_404(MenuItemImage, pk=picture_id if picture_id.isdigit() else 0, menu_item=item)
            index = next(i for i, p in enumerate(pictures) if p.pk == picture.pk)
            if action == 'remove':
                if picture.is_primary and len(pictures) > 1:
                    # The picture after it becomes main (or the one before, if it was last).
                    heir = pictures[index + 1] if index + 1 < len(pictures) else pictures[index - 1]
                    heir.is_primary = True
                    heir.save()
                picture.delete()
            elif action == 'primary':
                picture.is_primary = True
                picture.save()
            else:
                other = index - 1 if action == 'up' else index + 1
                if 0 <= other < len(pictures):
                    pictures[index], pictures[other] = pictures[other], pictures[index]
                    for n, p in enumerate(pictures, start=1):
                        p.display_order = n
                        p.save(update_fields=['display_order', 'updated_at'])
            _tidy_pictures(item)
        return self._respond(request, item)

    def _add(self, item, pictures, ids):
        from apps.menu.models import MenuItemImage

        ids = [i for i in ids if str(i).isdigit()]
        attached = {p.media_item_id for p in pictures}
        media = MediaItem.objects.filter(pk__in=ids, owner_type='staff', media_type='image').exclude(pk__in=attached)
        by_pk = {m.pk: m for m in media}
        order = len(pictures)
        added = 0
        for pk in dict.fromkeys(int(i) for i in ids):  # keep the order they were picked in
            if pk in by_pk:
                order += 1
                MenuItemImage.objects.create(menu_item=item, media_item=by_pk[pk], display_order=order)
                added += 1
        _tidy_pictures(item)
        return f'Added {added} picture{"" if added == 1 else "s"}.' if added else 'No new pictures added.'


def _picker_page(request, *, default_slug='', added_ids=()):
    """
    One page of the media picker grid (images in the staff library). Query: ?q= name search, ?category= slug
    (absent = default_slug, present but blank = all), ?page=. Pictures in added_ids show as already added.
    """
    qs = (
        MediaItem.objects.filter(owner_type='staff', media_type='image')
        .exclude(file='')
        .select_related('category')
        .order_by('name', 'pk')
    )
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(name__icontains=q)
    slug = request.GET['category'] if 'category' in request.GET else default_slug
    if slug:
        qs = qs.filter(category__slug=slug)
    try:
        page = max(1, int(request.GET.get('page', 1)))
    except ValueError:
        page = 1
    start = (page - 1) * PICKER_PAGE_SIZE
    media = list(qs[start : start + PICKER_PAGE_SIZE + 1])
    added = set(added_ids)
    for m in media:
        m.added = m.pk in added
    return render(
        request,
        'staff/menu/_picker_grid.html',
        {
            'media': media[:PICKER_PAGE_SIZE],
            'next_page': page + 1 if len(media) > PICKER_PAGE_SIZE else None,
        },
    )


class MediaPickerView(StaffRequiredMixin, View):
    """GET ?q=&category=&page= → a page of the media picker grid, for forms that choose one picture."""

    staff_access = MANAGER

    def get(self, request):
        return _picker_page(request)


class MenuItemPickerView(StaffRequiredMixin, View):
    """The same grid for one menu item: starts on the category matching its placement and marks pictures it has."""

    staff_access = MANAGER

    def get(self, request, pk):
        from apps.menu.models import MenuItem

        item = get_object_or_404(MenuItem, pk=pk)
        default = _picker_default_category(item)
        return _picker_page(
            request,
            default_slug=default.slug if default else '',
            added_ids=item.images.values_list('media_item_id', flat=True),
        )
