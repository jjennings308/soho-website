import csv

from django.contrib import admin, messages
from django.db.models import Count
from django.http import HttpResponse

from .models import Interest, Newsletter, SoHoMember
from .newsletter import send_newsletter


@admin.register(Interest)
class InterestAdmin(admin.ModelAdmin):
    list_display = ['name', 'display_order', 'is_active', 'member_count']
    list_editable = ['display_order', 'is_active']
    readonly_fields = ['slug', 'created_at', 'updated_at']
    search_fields = ['name']

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_member_count=Count('members'))

    @admin.display(description='Members who ticked it', ordering='_member_count')
    def member_count(self, obj):
        return obj._member_count


@admin.register(SoHoMember)
class SoHoMemberAdmin(admin.ModelAdmin):
    list_display = [
        'email',
        'first_name',
        'last_name',
        'is_active',
        'is_email_subscribed',
        'interest_names',
        'source',
        'confirmed_at',
        'created_at',
    ]
    list_filter = ['is_active', 'is_email_subscribed', 'source', 'interests']
    filter_horizontal = ['interests']
    search_fields = ['email', 'first_name', 'last_name']
    readonly_fields = ['confirmation_token', 'unsubscribe_token', 'confirmed_at', 'created_at', 'updated_at']
    actions = ['mark_active', 'mark_inactive', 'unsubscribe_selected', 'export_active_csv']

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('source').prefetch_related('interests')

    @admin.display(description='Interests')
    def interest_names(self, obj):
        return ', '.join(i.name for i in obj.interests.all()) or '(none: gets everything)'

    @admin.action(description='Mark selected members as active')
    def mark_active(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} member(s) marked active.')

    @admin.action(description='Mark selected members as inactive')
    def mark_inactive(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} member(s) marked inactive.')

    @admin.action(description='Unsubscribe selected members')
    def unsubscribe_selected(self, request, queryset):
        updated = queryset.update(is_email_subscribed=False)
        self.message_user(request, f'{updated} member(s) unsubscribed.')

    @admin.action(description='Export active subscribers as CSV')
    def export_active_csv(self, request, queryset):
        active = queryset.filter(is_active=True, is_email_subscribed=True).prefetch_related('interests')
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="active_subscribers.csv"'
        writer = csv.writer(response)
        writer.writerow(['email', 'first_name', 'last_name', 'confirmed_at', 'interests'])
        for member in active:
            interests = '; '.join(i.name for i in member.interests.all())
            writer.writerow([member.email, member.first_name, member.last_name, member.confirmed_at, interests])
        return response


@admin.register(Newsletter)
class NewsletterAdmin(admin.ModelAdmin):
    list_display = ['subject', 'sent_at', 'recipient_count', 'sent_by', 'created_at']
    readonly_fields = ['sent_at', 'recipient_count', 'sent_by', 'created_at', 'updated_at']
    filter_horizontal = ['interests']
    actions = ['send_to_subscribers']

    @admin.action(description="Send to each newsletter's audience (all active subscribers if none chosen)")
    def send_to_subscribers(self, request, queryset):
        base_url = request.build_absolute_uri('/')
        for newsletter in queryset:
            result = send_newsletter(newsletter, sent_by=request.user, base_url=base_url)
            if result is None:
                self.message_user(
                    request, f'"{newsletter.subject}" has already been sent — skipped.', level=messages.WARNING
                )
            elif result.sent == 0 and result.failed == 0:
                self.message_user(request, 'No active subscribers to send to.', level=messages.WARNING)
            elif result.sent == 0:
                self.message_user(
                    request,
                    f'"{newsletter.subject}" failed for every subscriber — still a draft.',
                    level=messages.ERROR,
                )
            else:
                failed = f'; {result.failed} failed (see error log)' if result.failed else ''
                self.message_user(
                    request,
                    f'"{newsletter.subject}" sent to {result.sent} subscriber(s){failed}.',
                    level=messages.WARNING if result.failed else messages.SUCCESS,
                )
