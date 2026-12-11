"""
Staff portal help: topic list for /staff/help/ and the short tip shown at the
top of each portal page (staff/partials/_page_tip.html).

The full help text lives in templates/staff/help.html, one <section> per topic
id below. Keep the two in sync when adding a topic or a portal page.
"""

from .permissions import MANAGER, STAFF, SUPERUSER

# (topic id, title, minimum tier) in the order shown on the help page.
TOPICS = [
    ('getting-around', 'Getting around the portal', STAFF),
    ('dashboard', 'Dashboard', STAFF),
    ('menu-mode', 'Menu mode (full vs. limited menu)', STAFF),
    ('hours', 'Opening hours', STAFF),
    ('events', 'Events calendar', STAFF),
    ('menu-items', 'Menu items and photos', STAFF),
    ('menus-explained', 'How menus work', STAFF),
    ('inquiries', 'Event inquiries', MANAGER),
    ('media', 'Media library (photos)', MANAGER),
    ('newsletter', 'Newsletter', MANAGER),
    ('popups', 'Site popups', MANAGER),
    ('reviews', 'Reviews', MANAGER),
    ('social-posts', 'Social posts', MANAGER),
    ('colors', 'Color reference', STAFF),
    ('settings', 'Site settings and color schemes', SUPERUSER),
    ('menu-import', 'Import / export (menu and events spreadsheets)', MANAGER),
]

# url_name → (topic id, one-line tip). Every portal page should have an entry.
PAGE_TIPS = {
    'dashboard': ('dashboard', "Today's status at a glance — menu mode, events, and anything waiting on you."),
    'menu_mode': (
        'menu-mode',
        'Automatic follows the events calendar. Use a Force option only to override it, and switch back to Automatic afterwards.',
    ),
    'hours': (
        'hours',
        'The one place to set opening hours and the note under them (kitchen closing, late events). Saving updates the footer, the About page and the hours given to Google. Closing at or before the opening time means after midnight.',
    ),
    'events': (
        'events',
        'Home games switch the site to the limited menu automatically. Away games stay on the full menu unless you turn limited menu on.',
    ),
    'event_add': (
        'events',
        'Set a game time so the limited menu starts a couple of hours before kickoff; leave it blank for all day.',
    ),
    'event_edit': (
        'events',
        'Untick “Limited menu” for events that keep full service; untick “Active” to hide an event without deleting it.',
    ),
    'menus': (
        'menus-explained',
        'Every menu, what it does on the site and whether it is on. Open one to change it, or use + Add Menu.',
    ),
    'menu_add': (
        'menus-explained',
        'Give the menu a title and type and save it. It then opens on its Categories tab, so you can add what it shows.',
    ),
    'menu_detail': (
        'menus-explained',
        'Settings: changing the live role or a homepage slot affects the site straight away, so the page asks first. The Promotion settings also choose whether the homepage card and grid show item photos. Categories: each change saves on its own, and items belong to the category, so they change on every menu showing it.',
    ),
    'categories': (
        'menus-explained',
        'Every category, including ones that are switched off or on no menu. Open one to change its heading, subtitle, description, background photo or disclaimer, or use + Add Category.',
    ),
    'category_add': (
        'menus-explained',
        "Fill in the settings and save. A new category is on no menu: put it on one from the menu's Categories tab, then add its items.",
    ),
    'category': (
        'menus-explained',
        'A category is shared: changes here show on every menu listed at the top. Switching Shown off hides it on all of them, so the page asks first. Option groups (sauces, dressings, add-ons) save each change on their own.',
    ),
    'option_group': (
        'menus-explained',
        'A list of choices shown at the end of a category. If it is in several categories, a change here shows in all of them. Press Save once for the name and every choice.',
    ),
    'menu_item_list': ('menu-items', 'Find an item by name or filter, then tap its name (or Edit) to open it.'),
    'menu_item_add': (
        'menu-items',
        'Only the name is required. Saving opens the new item on its On menus tab: add it to a category there so customers can see it.',
    ),
    'menu_item': (
        'menu-items',
        'Everything about one item. Managers change the Details and Sizes & add-ons tabs, then press Save once for both. On menus and Pictures save each change on their own.',
    ),
    'inquiries': (
        'inquiries',
        'New private-event requests arrive here and by email. Mark them Contacted once you have reached out, Closed when done. Likely spam is filed under Spam.',
    ),
    'media_library': ('media', 'New photos start hidden. Click Show on a photo to publish it to the public gallery.'),
    'media_upload': (
        'media',
        'Give each photo a clear name and a short description (alt text) for visitors using screen readers.',
    ),
    'media_edit': (
        'media',
        'Name and category are for finding photos; the caption is what visitors see in the gallery.',
    ),
    'newsletter': (
        'newsletter',
        'Drafts can be edited until they are sent. Use Duplicate on a sent newsletter to start a new one.',
    ),
    'newsletter_compose': (
        'newsletter',
        'Write and save as a draft first — nothing is sent until you press Send Now on the next page. Tick interests to aim it at those readers.',
    ),
    'newsletter_edit': (
        'newsletter',
        'Write and save as a draft first — nothing is sent until you press Send Now on the next page.',
    ),
    'newsletter_detail': (
        'newsletter',
        'Check the preview and the audience. Send Now goes to the people counted here and cannot be undone.',
    ),
    'newsletter_interests': (
        'newsletter',
        'Interests are the tick boxes people see after confirming. Hide one rather than deleting it; people who ticked it keep it.',
    ),
    'newsletter_interest_add': (
        'newsletter',
        'Use a short name people recognise, like Events. The optional line under it explains what they will get.',
    ),
    'newsletter_interest_edit': (
        'newsletter',
        "Renaming changes what visitors see. Untick the show box to hide it from new sign-ups without losing anyone's choice.",
    ),
    'newsletter_sources': (
        'newsletter',
        'A sign-up source is where a subscriber joined: the subscribe page, the footer, a popup, a table QR code. Download a QR code from its row.',
    ),
    'newsletter_source_add': (
        'newsletter',
        'Pick a short link name (like tables); it goes in the QR code and can not be changed later.',
    ),
    'newsletter_source_edit': (
        'newsletter',
        'The heading and intro replace the standard text on the subscribe page for people who arrive through this source.',
    ),
    'popups': (
        'popups',
        'Several popups can be on at once; a visitor sees at most one per page, the live one with the highest priority. Use Preview on site to see one as visitors do.',
    ),
    'popup_add': (
        'popups',
        'Popups start switched off. Save, check the preview on the right, then switch it on from the list when you are ready.',
    ),
    'popup_edit': (
        'popups',
        'Changes to a live popup show on the site straight away. To change a popup people have already closed, make a copy: they will see the copy.',
    ),
    'reviews': (
        'reviews',
        'Imported reviews arrive Hidden. Make the ones to show Active; the first three Featured appear on the homepage.',
    ),
    'social_posts': (
        'social-posts',
        'Paste a post link and Add: it goes at the bottom. The social pages show the newest 6 that aren’t hidden.',
    ),
    'colors': ('colors', 'The site’s named theme colors, for reference when choosing banner and panel colors.'),
    'settings': ('settings', 'Changes here affect the whole site immediately.'),
    'color_scheme_add': ('settings', 'Color schemes style promo menus and popups. Only one can be the default.'),
    'color_scheme_edit': ('settings', 'Changing a scheme restyles every promo menu and popup that uses it.'),
    'menu_import': (
        'menu-import',
        'Export a file (Whole menu covers the menu on one sheet; Events is the calendar), edit it in Excel or Google Sheets, save as CSV and upload it here. Nothing is saved until you confirm the preview. The Newsletter subscribers box downloads the email list.',
    ),
    'menu_import_preview': (
        'menu-import',
        'Check every highlighted change. Confirm saves the whole file at once; any error means nothing is saved.',
    ),
}
