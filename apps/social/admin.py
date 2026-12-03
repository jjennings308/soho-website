from django.contrib import admin

from .models import QuickLink, SocialChannel


@admin.register(SocialChannel)
class SocialChannelAdmin(admin.ModelAdmin):
    list_display = ('label', 'platform', 'handle', 'url', 'order', 'is_active', 'show_in_footer')
    list_editable = ('order', 'is_active')
    list_filter = ('platform', 'is_active')
    search_fields = ('label', 'handle')


@admin.register(QuickLink)
class QuickLinkAdmin(admin.ModelAdmin):
    list_display = ('label', 'url', 'note', 'is_primary', 'order', 'is_active')
    list_editable = ('order', 'is_active')
    list_filter = ('is_active', 'is_primary')
    search_fields = ('label',)
