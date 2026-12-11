from django import forms
from django.db.models import Count, Max, Q
from django_ckeditor_5.widgets import CKEditor5Widget

from apps.core.models import ColorScheme, OpeningHours, SitePopup, SiteSettings
from apps.events.models import EventDay
from apps.media.models import MediaCategory, MediaItem
from apps.members.models import Interest, Newsletter, SignupSource
from apps.menu.models import (
    Menu,
    MenuCategory,
    MenuItem,
    MenuItemAddon,
    MenuItemCategoryAssignment,
    MenuItemVariation,
    MenuSubCategory,
    OptionChoice,
    OptionGroup,
)


class EventForm(forms.ModelForm):
    class Meta:
        model = EventDay
        fields = [
            'date',
            'event_type',
            'label',
            'team',
            'home_away',
            'game_time',
            'limited_menu',
            'is_active',
        ]
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'sp-input'}),
            'game_time': forms.TimeInput(attrs={'type': 'time', 'class': 'sp-input'}),
        }


# (heading, fields) of the item page's Details section, in page order.
MENU_ITEM_GROUPS = [
    ('Basics', ['name', 'short_description', 'description']),
    ('Price', ['price_display', 'price', 'sale_price']),
    (
        'Dietary & allergens',
        [
            'is_vegetarian',
            'is_vegan',
            'is_gluten_free',
            'is_dairy_free',
            'is_nut_free',
            'contains_shellfish',
            'is_raw',
            'allergen_info',
            'spice_level',
            'calories',
        ],
    ),
    ('Labels', ['is_featured', 'is_chef_special', 'is_new', 'is_seasonal']),
    ('Availability', ['is_available', 'available_from', 'available_until']),
]


class MenuItemForm(forms.ModelForm):
    """Details section of the staff item page. Slug, has_variations / has_addons,
    preparation_time and recurrence fields are deliberately left out."""

    class Meta:
        model = MenuItem
        # addons_heading is drawn in the Add-ons card (Sizes & add-ons tab), not in a Details group.
        fields = [name for _, names in MENU_ITEM_GROUPS for name in names] + ['addons_heading']
        labels = {
            'addons_heading': 'Heading in the pop-up',
            'price_display': 'Show price as',
            'sale_price': 'Sale price',
            'is_vegetarian': 'Vegetarian',
            'is_gluten_free': 'Gluten friendly',
            'is_vegan': 'Vegan friendly',
            'is_dairy_free': 'Dairy sensitive',
            'is_nut_free': 'Nut sensitive',
            'contains_shellfish': 'Contains shellfish',
            'is_raw': 'Raw or undercooked (*)',
            'allergen_info': 'Allergen info',
            'is_featured': 'Featured',
            'is_chef_special': "Chef's special",
            'is_new': 'New',
            'is_seasonal': 'Seasonal',
            'is_available': 'Available',
            'available_from': 'Available from',
            'available_until': 'Available until',
        }
        help_texts = {
            'available_from': 'Eastern time. Customers only see the item during these hours. Leave blank for no start time.',
            'available_until': 'A time earlier than the start runs past midnight (22:00 until 02:00). Leave blank for no end time.',
        }
        widgets = {
            'description': CKEditor5Widget(config_name='default'),
            'allergen_info': forms.Textarea(attrs={'rows': 2}),
            'available_from': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
            'available_until': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M'),
        }

    def __init__(self, *args, read_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput) or name == 'description':
                pass
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault('class', 'sp-select')
            elif isinstance(widget, forms.Textarea):
                widget.attrs.setdefault('class', 'sp-textarea')
            else:
                widget.attrs.setdefault('class', 'sp-input')
            if read_only:
                field.disabled = True

    def groups(self):
        """[(heading, [bound fields])] for the template."""
        return [(title, [self[name] for name in names]) for title, names in MENU_ITEM_GROUPS]


class _OptionForm(forms.ModelForm):
    """One size or add-on row on the item page."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'sp-input')


class VariationForm(_OptionForm):
    class Meta:
        model = MenuItemVariation
        fields = ['name', 'size', 'quantity', 'price', 'description', 'order', 'is_default', 'is_available']
        labels = {'size': 'Size note', 'order': 'Position', 'is_default': 'Default', 'is_available': 'Available'}


class AddonForm(_OptionForm):
    class Meta:
        model = MenuItemAddon
        fields = ['name', 'price', 'description', 'order', 'is_default', 'is_available']
        labels = {'order': 'Position', 'is_default': 'Default', 'is_available': 'Available'}
        help_texts = {
            'price': 'Blank for no price.',
            'description': 'Shown under the name when a guest opens the item.',
        }


# Sizes and add-ons on the item page: no blank rows — "Add a size" adds one in the browser.
VariationFormSet = forms.inlineformset_factory(
    MenuItem, MenuItemVariation, form=VariationForm, extra=0, can_delete=True
)
AddonFormSet = forms.inlineformset_factory(MenuItem, MenuItemAddon, form=AddonForm, extra=0, can_delete=True)


class PlacementForm(forms.ModelForm):
    """One saved placement on the item page's On menus tab (the category is fixed)."""

    class Meta:
        model = MenuItemCategoryAssignment
        fields = ['subcategory', 'order', 'override_price', 'note', 'is_active']
        labels = {'order': 'Position', 'override_price': 'Special price', 'is_active': 'Shown'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['order'].required = False
        self.fields['subcategory'].empty_label = 'None'
        subcategories = MenuSubCategory.objects.filter(Q(is_active=True) | Q(pk=self.instance.subcategory_id))
        if self.instance.category_id:
            subcategories = subcategories.filter(category_id=self.instance.category_id)
        self.fields['subcategory'].queryset = subcategories.select_related('category').order_by('order', 'name')
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault('class', 'sp-select')
            elif not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'sp-input')

    def clean(self):
        cleaned = super().clean()
        category = cleaned.get('category') or (self.instance.category if self.instance.category_id else None)
        subcategory = cleaned.get('subcategory')
        if subcategory and category and subcategory.category_id != category.pk:
            self.add_error('subcategory', f"That subcategory isn't part of {category.name}.")
        elif category and self.instance.menu_item_id and 'subcategory' not in self.errors:
            # Once per subcategory of a category (James 2026-12-07); the model constraint is the backstop.
            taken = MenuItemCategoryAssignment.objects.filter(
                menu_item_id=self.instance.menu_item_id, category=category, subcategory=subcategory
            ).exclude(pk=self.instance.pk)
            if taken.exists():
                where = (
                    f'{category.name} › {subcategory.name}' if subcategory else f'{category.name} with no subcategory'
                )
                self.add_error('subcategory', f'Already in {where}. Pick another subcategory.')
        # Blank position: keep it, or go to the end of the category.
        if cleaned.get('order') is None and 'order' not in self.errors:
            if self.instance.pk:
                cleaned['order'] = self.instance.order
            elif category:
                last = category.item_assignments.aggregate(last=Max('order'))['last']
                cleaned['order'] = (last or 0) + 1
        return cleaned


class _CategoryChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, category):
        menus = sorted(a.menu.title for a in category.menu_assignments.all())
        return f'{category.name} — {", ".join(menus) if menus else "not on a menu"}'


class PlacementAddForm(PlacementForm):
    """Put the item in a category, or in another subcategory of one it's in. A category it's already in that has no
    subcategories isn't offered."""

    category = _CategoryChoiceField(
        queryset=MenuCategory.objects.none(),
        error_messages={'invalid_choice': 'Choose one of the categories listed.'},
    )
    field_order = ['category', 'subcategory', 'order', 'override_price', 'note', 'is_active']

    class Meta(PlacementForm.Meta):
        fields = ['category', 'subcategory', 'order', 'override_price', 'note', 'is_active']

    def __init__(self, *args, item, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.menu_item = item
        self.fields['category'].widget.attrs.setdefault('class', 'sp-select')
        full = MenuCategory.objects.filter(item_assignments__menu_item=item, subcategories__isnull=True)
        self.fields['category'].queryset = (
            MenuCategory.objects.filter(is_active=True)
            .exclude(pk__in=full.values('pk'))
            .prefetch_related('menu_assignments__menu')
            .order_by('name')
        )


# (heading, field names, menu types it applies to or None for all) of the menu Settings form.
MENU_GROUPS = [
    ('Basics', ['title', 'display_name', 'description', 'menu_type'], None),
    ('Where it shows', ['role', 'is_active', 'active_from', 'active_until', 'days_of_week'], None),
    ('Weekly features', ['valid_from', 'valid_until'], 'weekly_specials'),
    ('Promotion', ['color_scheme', 'homepage_slot', 'homepage_card_image', 'homepage_grid_images'], 'promo'),
]


class MenuForm(forms.ModelForm):
    """
    Settings of a menu. Slug and the legacy is_default are left out. Taking a live
    role or homepage slot, or leaving a role empty, must be confirmed (confirm_live).
    The help texts say what each setting really does on the public site.
    """

    days_of_week = forms.TypedMultipleChoiceField(
        choices=Menu.DAYS_OF_WEEK,
        coerce=int,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label='Days of the week',
        help_text='The days this menu runs (Eastern time). On other days the promotion, its homepage '
        'slot and the menu\'s own page still show, marked "Not available today" with the days '
        "it runs. None ticked means every day. A live role isn't affected.",
    )
    confirm_live = forms.BooleanField(required=False, label='Yes, change the live site')

    class Meta:
        model = Menu
        fields = [name for _, names, _types in MENU_GROUPS for name in names]
        labels = {
            'display_name': 'Display name',
            'menu_type': 'Type',
            'role': 'Live menu role',
            'is_active': 'Active',
            'active_from': 'Active from',
            'active_until': 'Active until',
            'valid_from': 'Valid from',
            'valid_until': 'Valid until',
            'color_scheme': 'Color scheme',
            'homepage_slot': 'Homepage slot',
            'homepage_card_image': 'Homepage card image',
            'homepage_grid_images': 'Homepage grid photos',
        }
        help_texts = {
            'title': 'For staff.',
            'display_name': 'What customers see. Blank uses the title.',
            'role': 'Sets which menu customers get on the menu pages. Only one menu can hold each role.',
            'is_active': "Off hides a promotion, its homepage slot and the menu's own page. "
            'A menu holding a live role still shows: change its role first.',
            'active_from': "Applies to promotions and the menu's own page, not to a live role or homepage slot.",
            'active_until': "Applies to promotions and the menu's own page, not to a live role or homepage slot.",
            'valid_from': "The menu shows as this week's features from this day.",
            'valid_until': 'Last day it shows.',
            'color_scheme': 'Blank uses the default scheme.',
            'homepage_slot': 'Only one menu can be in each slot. Shows while the menu is Active.',
            'homepage_card_image': 'The card beside the hero. Text only hides the photo and emoji.',
            'homepage_grid_images': 'Small photos in the homepage grid. Off makes the grid text-only.',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 2}),
            'active_from': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'active_until': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'valid_from': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'valid_until': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, read_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.needs_confirm = False
        if self.instance.menu_type not in dict(Menu.MENU_TYPE_CHOICES):
            del self.fields['menu_type']  # legacy type (soho-menu): keep it as it is
        elif not self.instance.pk:
            self.fields['menu_type'].choices = [('', 'Choose a type…')] + Menu.MENU_TYPE_CHOICES
            self.initial['menu_type'] = ''
        self.fields['color_scheme'].empty_label = 'Default scheme'
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.CheckboxSelectMultiple)):
                pass
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault('class', 'sp-select')
            elif isinstance(widget, forms.Textarea):
                widget.attrs.setdefault('class', 'sp-textarea')
            else:
                widget.attrs.setdefault('class', 'sp-input')
            if read_only:
                field.disabled = True

    def clean(self):
        cleaned = super().clean()
        menu_type = cleaned.get('menu_type', self.instance.menu_type)
        # Hidden sections don't apply to other types (only promos may have custom colors).
        if menu_type != 'promo':
            cleaned['color_scheme'], cleaned['homepage_slot'] = None, 'none'
            cleaned['homepage_card_image'], cleaned['homepage_grid_images'] = 'image', True
        if menu_type != 'weekly_specials':
            cleaned['valid_from'], cleaned['valid_until'] = None, None
        warnings = self._live_changes(cleaned)
        if warnings and not cleaned.get('confirm_live'):
            self.needs_confirm = True
            for warning in warnings:
                self.add_error(None, warning)
        return cleaned

    def _live_changes(self, cleaned):
        menus = Menu.objects.exclude(pk=self.instance.pk)
        roles = dict(Menu.ROLE_CHOICES)
        role, old_role = cleaned.get('role'), self.instance.role if self.instance.pk else 'none'
        slot, old_slot = cleaned.get('homepage_slot'), self.instance.homepage_slot if self.instance.pk else 'none'
        warnings = []
        if role and role != old_role:
            holder = menus.filter(role=role).first() if role != 'none' else None
            if holder:
                warnings.append(
                    f'"{holder.title}" is the {roles[role]} now. Saving replaces it, and customers '
                    'see this menu straight away.'
                )
            if old_role != 'none':
                warnings.append(
                    f'This menu is the {roles[old_role]} now. Nothing will replace it, so customers '
                    'see "coming soon" there.'
                )
        if slot and slot not in ('none', old_slot):
            holder = menus.filter(homepage_slot=slot).first()
            if holder:
                warnings.append(f'"{holder.title}" is in that homepage slot now. Saving takes it out.')
        return warnings

    def save(self, commit=True):
        menu = super().save(commit=commit)
        if commit and menu.homepage_slot != 'none':
            Menu.objects.filter(homepage_slot=menu.homepage_slot).exclude(pk=menu.pk).update(homepage_slot='none')
        return menu

    @property
    def selected_type(self):
        return self['menu_type'].value() or '' if 'menu_type' in self.fields else self.instance.menu_type

    def groups(self):
        """[(heading, menu type or None, [bound fields])] for the template."""
        return [
            (title, only_for, [self[name] for name in names if name in self.fields])
            for title, names, only_for in MENU_GROUPS
        ]


class MenuCategoryAddForm(forms.Form):
    """Put an existing category on a menu: offers active ones not on it yet, by type."""

    category = forms.TypedChoiceField(
        coerce=int,
        label='Category',
        error_messages={'invalid_choice': "Choose a category that isn't on this menu yet."},
    )

    def __init__(self, *args, menu, **kwargs):
        super().__init__(*args, **kwargs)
        categories = (
            MenuCategory.objects.filter(is_active=True)
            .exclude(menu_assignments__menu=menu)
            .annotate(item_count=Count('item_assignments'))
            .order_by('name')
        )
        self.has_choices = bool(categories)
        groups = [
            (
                label,
                [
                    (c.pk, f'{c.name} ({c.item_count} item{"" if c.item_count == 1 else "s"})')
                    for c in categories
                    if c.category_type == code
                ],
            )
            for code, label in MenuCategory.CATEGORY_TYPE_CHOICES
        ]
        self.fields['category'].choices = [('', 'Choose a category…')] + [g for g in groups if g[1]]
        self.fields['category'].widget.attrs['class'] = 'sp-select'


class MenuCategoryNewForm(forms.ModelForm):
    """Create a category on the spot. Blank display name would hide its heading, so it defaults to the name."""

    class Meta:
        model = MenuCategory
        fields = ['name', 'display_name', 'category_type']
        labels = {'display_name': 'Heading customers see', 'category_type': 'Type'}
        help_texts = {'name': 'For staff.', 'display_name': 'Blank uses the name.', 'category_type': ''}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'sp-select' if isinstance(field.widget, forms.Select) else 'sp-input'

    def clean_name(self):
        name = self.cleaned_data['name']
        if MenuCategory.objects.filter(name__iexact=name).exists():
            raise forms.ValidationError('A category with this name already exists. Add it from the list above.')
        return name

    def clean_display_name(self):
        return self.cleaned_data['display_name'] or self.cleaned_data.get('name', '')


# (heading, field names) of the category settings form.
CATEGORY_GROUPS = [
    ('Basics', ['name', 'display_name', 'category_type']),
    ('On the menu page', ['subtitle', 'description', 'background_image', 'show_disclaimer']),
    ('Visibility', ['is_active', 'order']),
]


class CategoryForm(forms.ModelForm):
    """
    All of a category's settings. Slug is left out (CSV ID). Switching Shown off
    hides the category on every menu showing it, so it must be confirmed (confirm_hide).
    """

    confirm_hide = forms.BooleanField(required=False, label='Yes, hide it on those menus')

    class Meta:
        model = MenuCategory
        fields = [name for _, names in CATEGORY_GROUPS for name in names]
        labels = {
            'display_name': 'Heading customers see',
            'category_type': 'Type',
            'subtitle': 'Subtitle',
            'background_image': 'Background image',
            'show_disclaimer': 'Show the menu disclaimer under this section',
            'is_active': 'Shown',
            'order': 'Default order',
        }
        help_texts = {
            'name': 'For staff, and how spreadsheets find the category by name.',
            'display_name': 'Blank hides the heading and the subtitle (the description still shows).',
            'category_type': 'Food or drinks.',
            'subtitle': "A short line in small capitals under the heading, e.g. 'Includes your choice of side'.",
            'description': 'A sentence under the heading.',
            'background_image': 'Optional photo behind the section, darkened so the text stays readable.',
            'show_disclaimer': 'The consumer advisory (raw or undercooked food). Needed when a choice is marked *.',
            'is_active': 'Off hides this category on every menu showing it.',
            'order': "Used where categories aren't arranged by a menu. Each menu sets its own order on its "
            'Categories tab.',
        }
        widgets = {'description': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, read_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.needs_confirm = False
        images = self.fields['background_image']
        images.queryset = (
            MediaItem.objects.filter(owner_type='staff', media_type='image').exclude(file='').order_by('name')
        )
        images.empty_label = 'No background image'
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                pass
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault('class', 'sp-select')
            elif isinstance(widget, forms.Textarea):
                widget.attrs.setdefault('class', 'sp-textarea')
            else:
                widget.attrs.setdefault('class', 'sp-input')
            if read_only:
                field.disabled = True

    def clean_name(self):
        name = self.cleaned_data['name']
        if MenuCategory.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another category already has this name.')
        return name

    def clean(self):
        cleaned = super().clean()
        if self.instance.pk and self.instance.is_active and cleaned.get('is_active') is False:
            menus = [
                m.title
                for m in Menu.objects.filter(menu_category_assignments__category=self.instance).order_by('title')
            ]
            if menus and not cleaned.get('confirm_hide'):
                self.needs_confirm = True
                self.add_error(None, f'Switching Shown off hides this category on {", ".join(menus)}.')
        return cleaned

    def groups(self):
        return [(title, [self[name] for name in names]) for title, names in CATEGORY_GROUPS]


def _unique_group_name(form, name):
    """Spreadsheets find a group by name too, so two groups can't share one (ignoring case)."""
    if OptionGroup.objects.filter(name__iexact=name).exclude(pk=form.instance.pk).exists():
        raise forms.ValidationError('Another option group already has this name.')
    return name


class OptionGroupNewForm(forms.ModelForm):
    """Create an option group on a category's page; it is attached straight away."""

    class Meta:
        model = OptionGroup
        fields = ['name', 'is_add_on']
        labels = {'name': 'New group name', 'is_add_on': 'Choices cost extra (show prices)'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name'].widget.attrs.update({'class': 'sp-input', 'placeholder': 'e.g. Dressings'})

    def clean_name(self):
        return _unique_group_name(self, self.cleaned_data['name'])


class OptionGroupForm(forms.ModelForm):
    """An option group's own settings on its editor page. Slug is left out (CSV ID)."""

    class Meta:
        model = OptionGroup
        fields = ['name', 'note', 'is_add_on', 'is_active']
        labels = {'note': 'Price or note', 'is_add_on': 'Choices cost extra (show prices)', 'is_active': 'Shown'}
        help_texts = {
            'name': 'The small heading customers see, e.g. Signature Sauces & Dry Rubs.',
            'note': "Shown on the right, where an item's price goes: a price such as 7, or a short note such as "
            'Prices vary.',
            'is_add_on': "Shows each choice's upcharge, e.g. Steak +8. Leave off for free choices such as dressings.",
            'is_active': 'Off hides this group in every category it is in.',
        }

    def __init__(self, *args, read_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'sp-input')
            if read_only:
                field.disabled = True

    def clean_name(self):
        return _unique_group_name(self, self.cleaned_data['name'])


class OptionChoiceForm(_OptionForm):
    class Meta:
        model = OptionChoice
        fields = ['name', 'upcharge', 'order', 'cooked_to_order', 'is_active']
        labels = {
            'upcharge': 'Upcharge',
            'order': 'Position',
            'cooked_to_order': 'Cooked to order (*)',
            'is_active': 'Shown',
        }


# Choices on the group editor: no blank rows — "Add a choice" adds one in the browser. A group may have none.
OptionChoiceFormSet = forms.inlineformset_factory(
    OptionGroup, OptionChoice, form=OptionChoiceForm, extra=0, can_delete=True
)


class NewsletterForm(forms.ModelForm):
    class Meta:
        model = Newsletter
        fields = ['subject', 'body', 'interests']
        widgets = {
            'body': CKEditor5Widget(config_name='newsletter', attrs={'required': True}),
            'interests': forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Active interests, plus any hidden one already on this draft so saving never drops it silently.
        keep = self.instance.interests.values_list('pk', flat=True) if self.instance.pk else []
        self.fields['interests'].queryset = Interest.objects.filter(Q(is_active=True) | Q(pk__in=keep))
        self.fields['interests'].required = False


class InterestForm(forms.ModelForm):
    class Meta:
        model = Interest
        fields = ['name', 'description', 'display_order', 'is_active']
        labels = {'name': 'Name', 'display_order': 'Order', 'is_active': 'Show on the signup choices'}
        help_texts = {
            'name': 'What visitors see next to the tick box, e.g. Events.',
            'description': 'Optional short line under the name.',
            'display_order': 'Lower numbers come first.',
        }


class SignupSourceForm(forms.ModelForm):
    """Add or edit a sign-up source. The slug is typed on create only; it is in printed links, so it never changes."""

    class Meta:
        model = SignupSource
        fields = ['label', 'slug', 'page_heading', 'page_intro', 'is_active']
        labels = {'label': 'Name', 'slug': 'Link name', 'page_heading': 'Page heading', 'page_intro': 'Page intro'}
        help_texts = {
            'label': 'Staff-only, e.g. Table QR codes.',
            'slug': 'Letters, numbers and dashes. Used in the link and QR code; it cannot be changed later.',
            'page_heading': 'Optional. Leave blank for the standard heading.',
            'page_intro': 'Optional. Leave blank for the standard intro.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            # Links and QR codes already out in the world use the slug.
            del self.fields['slug']
            if self.instance.popup_id:
                del self.fields['is_active']  # a popup's source follows the popup


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = [
            'notification_email',
            'email',
            'phone',
            'reservations_url',
        ]
        labels = {
            'notification_email': 'Internal notification email',
            'email': 'Public contact email',
            'phone': 'Phone number',
            'reservations_url': 'Reservations URL',
        }
        help_texts = {
            'notification_email': 'Where inquiry and contact-form alerts are sent (staff only — not shown on site).',
            'email': 'Displayed on the site and in the footer.',
            'reservations_url': 'Link shown on the homepage reservation bar.',
        }

    # Not a SiteSettings field: the active block of content slot menu_footer (apps.content.services), so categories
    # with "Show the menu disclaimer" and raw items' pop-ups show the same text (James 2026-12-07).
    raw_disclaimer = forms.CharField(
        label='Raw food disclaimer',
        required=False,
        widget=forms.Textarea(attrs={'rows': 3, 'class': 'sp-textarea'}),
        help_text=(
            'The consumer advisory. Shown at the bottom of the pop-up for items ticked Raw or undercooked, and under '
            'categories set to show the disclaimer. One paragraph per line.'
        ),
    )


class ColorSchemeForm(forms.ModelForm):
    class Meta:
        model = ColorScheme
        fields = ['name', 'primary_color', 'accent_color', 'text_color', 'bg_color', 'is_default']
        widgets = {
            'primary_color': forms.TextInput(attrs={'type': 'color'}),
            'accent_color': forms.TextInput(attrs={'type': 'color'}),
            'text_color': forms.TextInput(attrs={'type': 'color'}),
            'bg_color': forms.TextInput(attrs={'type': 'color'}),
        }


class MediaItemUploadForm(forms.ModelForm):
    """Form for uploading a new image to the media library."""

    class Meta:
        model = MediaItem
        fields = ['file', 'name', 'category', 'alt_text', 'caption', 'is_published']
        widgets = {
            'alt_text': forms.TextInput(attrs={'placeholder': 'Describe the image for accessibility'}),
            'caption': forms.TextInput(attrs={'placeholder': 'Public caption shown in gallery lightbox'}),
        }
        labels = {
            'file': 'Image file',
            'is_published': 'Publish immediately',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = MediaCategory.objects.order_by('display_order', 'name')
        self.fields['category'].required = False
        self.fields['alt_text'].required = False
        self.fields['caption'].required = False


class MediaItemEditForm(forms.ModelForm):
    """Form for editing an existing MediaItem's metadata."""

    class Meta:
        model = MediaItem
        fields = ['name', 'category', 'alt_text', 'caption', 'display_order', 'is_published']
        widgets = {
            'alt_text': forms.TextInput(attrs={'placeholder': 'Describe the image for accessibility'}),
            'caption': forms.TextInput(attrs={'placeholder': 'Public caption shown in gallery lightbox'}),
            'display_order': forms.NumberInput(attrs={'min': 0}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].queryset = MediaCategory.objects.order_by('display_order', 'name')
        self.fields['category'].required = False
        self.fields['alt_text'].required = False
        self.fields['caption'].required = False


class PopupForm(forms.ModelForm):
    """
    Every popup setting (site popups plan D17-D22). The picture is chosen with the shared media picker, which fills the
    hidden `image` field. Colours are hex values: popup colours are data staff choose (see Deviations).
    """

    image = forms.ModelChoiceField(
        queryset=MediaItem.objects.filter(owner_type='staff', media_type='image'),
        required=False,
        widget=forms.HiddenInput,
    )

    class Meta:
        model = SitePopup
        fields = [
            'title',
            'heading',
            'body',
            'image',
            'cta_label',
            'cta_url',
            'subscribe_mode',
            'hide_from_subscribers',
            'bg_color',
            'text_color',
            'primary_color',
            'accent_color',
            'style',
            'trigger',
            'show_delay',
            'scroll_percent',
            'show_on',
            'dismiss_days',
            'priority',
            'starts_at',
            'ends_at',
        ]
        widgets = {
            'body': CKEditor5Widget(config_name='popup'),
            # popup_form.js reads these two: it shows the scroll field, and switches "hide from subscribers" on.
            'subscribe_mode': forms.Select(attrs={'x-model': 'subscribeMode', '@change': 'modeChanged()'}),
            'trigger': forms.Select(attrs={'x-model': 'trigger'}),
            'bg_color': forms.TextInput(attrs={'type': 'color'}),
            'text_color': forms.TextInput(attrs={'type': 'color'}),
            'primary_color': forms.TextInput(attrs={'type': 'color'}),
            'accent_color': forms.TextInput(attrs={'type': 'color'}),
            'starts_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
            'ends_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M'),
        }
        labels = {
            'title': 'Internal name',
            'subscribe_mode': 'Mailing list',
            'hide_from_subscribers': 'Hide from people who already subscribed',
            'show_delay': 'Show after (seconds)',
            'scroll_percent': 'Show after scrolling (percent of the page)',
            'show_on': 'Show on',
            'trigger': 'Appears',
            'dismiss_days': 'Stay away after closing (days)',
            'starts_at': 'Start',
            'ends_at': 'End',
        }
        help_texts = {
            'show_delay': 'Also the fallback on a page too short to scroll.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['body'].required = False
        # The portal's own input classes, so the template can print `{{ field }}` as is.
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.Select):
                widget.attrs['class'] = 'sp-select'
            elif isinstance(widget, forms.CheckboxInput):
                widget.attrs['class'] = 'sp-check'
            elif name in ('bg_color', 'text_color', 'primary_color', 'accent_color'):
                widget.attrs['class'] = 'sp-color-picker'
            elif isinstance(widget, (forms.TextInput, forms.NumberInput, forms.DateTimeInput, forms.URLInput)):
                widget.attrs['class'] = 'sp-input'
        for name in ('starts_at', 'ends_at'):
            self.fields[name].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M']


# ── Opening hours ─────────────────────────────────────────────────────────────


class OpeningHoursForm(forms.ModelForm):
    """One weekday. The model's clean() checks the times."""

    class Meta:
        model = OpeningHours
        fields = ['is_closed', 'opens', 'closes']
        labels = {'is_closed': 'Closed'}
        widgets = {
            'opens': forms.TimeInput(attrs={'type': 'time', 'class': 'sp-input'}, format='%H:%M'),
            'closes': forms.TimeInput(attrs={'type': 'time', 'class': 'sp-input'}, format='%H:%M'),
        }

    def __init__(self, *args, read_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        if read_only:
            for field in self.fields.values():
                field.disabled = True


class HoursNoteForm(forms.ModelForm):
    """The note under the hours (SiteSettings.hours_note), saved with the hours on the Hours page."""

    class Meta:
        model = SiteSettings
        fields = ['hours_note']
        widgets = {'hours_note': forms.Textarea(attrs={'rows': 2, 'class': 'sp-textarea'})}

    def __init__(self, *args, read_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        if read_only:
            self.fields['hours_note'].disabled = True


OpeningHoursFormSet = forms.modelformset_factory(
    OpeningHours,
    form=OpeningHoursForm,
    extra=0,
    can_delete=False,
)
