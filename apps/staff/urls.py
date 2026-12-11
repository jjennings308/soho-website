from django.urls import path

from . import views
from .views import (
    InquiryDeleteView,
    InquiryListView,
    InquiryStatusView,
    MediaDeleteView,
    MediaEditView,
    MediaImportView,
    MediaLibraryView,
    MediaToggleView,
    MediaUploadView,
    ReviewDeleteView,
    ReviewFeatureView,
    ReviewImportView,
    ReviewListView,
    ReviewToggleView,
)

app_name = 'staff'

urlpatterns = [
    path('login/', views.StaffLoginView.as_view(), name='login'),
    path('logout/', views.StaffLogoutView.as_view(), name='logout'),
    path('', views.DashboardView.as_view(), name='dashboard'),
    path('settings/', views.StaffSettingsView.as_view(), name='settings'),
    path('settings/colors/add/', views.ColorSchemeAddView.as_view(), name='color_scheme_add'),
    path('settings/colors/<int:pk>/edit/', views.ColorSchemeEditView.as_view(), name='color_scheme_edit'),
    path('settings/colors/<int:pk>/delete/', views.ColorSchemeDeleteView.as_view(), name='color_scheme_delete'),
    # Menu mode
    path('menu-mode/', views.MenuModeView.as_view(), name='menu_mode'),
    path('hours/', views.OpeningHoursView.as_view(), name='hours'),
    # Events
    path('events/', views.EventListView.as_view(), name='events'),
    path('events/add/', views.EventAddView.as_view(), name='event_add'),
    path('events/<int:pk>/edit/', views.EventEditView.as_view(), name='event_edit'),
    path('events/<int:pk>/toggle/', views.EventToggleView.as_view(), name='event_toggle'),
    path('events/<int:pk>/delete/', views.EventDeleteView.as_view(), name='event_delete'),
    # Media Library (apps.media — replacing apps.gallery)
    path('media/', MediaLibraryView.as_view(), name='media_library'),
    path('media/upload/', MediaUploadView.as_view(), name='media_upload'),
    path('media/picker/', views.MediaPickerView.as_view(), name='media_picker'),
    path('media/import/', MediaImportView.as_view(), name='media_import'),
    path('media/<int:pk>/edit/', MediaEditView.as_view(), name='media_edit'),
    path('media/<int:pk>/toggle/', MediaToggleView.as_view(), name='media_toggle'),
    path('media/<int:pk>/delete/', MediaDeleteView.as_view(), name='media_delete'),
    # Popups
    path('popups/', views.PopupListView.as_view(), name='popups'),
    path('popups/add/', views.PopupAddView.as_view(), name='popup_add'),
    path('popups/preview/', views.PopupPreviewView.as_view(), name='popup_preview'),
    path('popups/<int:pk>/copy/', views.PopupCopyView.as_view(), name='popup_copy'),
    path('popups/<int:pk>/edit/', views.PopupEditView.as_view(), name='popup_edit'),
    path('popups/<int:pk>/toggle/', views.PopupToggleView.as_view(), name='popup_toggle'),
    path('popups/<int:pk>/delete/', views.PopupDeleteView.as_view(), name='popup_delete'),
    # Inquiries
    path('inquiries/', InquiryListView.as_view(), name='inquiries'),
    path('inquiries/<int:pk>/status/', InquiryStatusView.as_view(), name='inquiry_status'),
    path('inquiries/<int:pk>/delete/', InquiryDeleteView.as_view(), name='inquiry_delete'),
    # Reviews
    path('reviews/', ReviewListView.as_view(), name='reviews'),
    path('reviews/import/', ReviewImportView.as_view(), name='review_import'),
    path('reviews/<int:pk>/toggle/', ReviewToggleView.as_view(), name='review_toggle'),
    path('reviews/<int:pk>/feature/', ReviewFeatureView.as_view(), name='review_feature'),
    path('reviews/<int:pk>/delete/', ReviewDeleteView.as_view(), name='review_delete'),
    path('social-posts/', views.SocialPostsView.as_view(), name='social_posts'),
    # Menu Items
    path('menu/menus/', views.MenuListView.as_view(), name='menus'),
    path('menu/menus/add/', views.MenuAddView.as_view(), name='menu_add'),
    path('menu/menus/<int:pk>/', views.MenuDetailView.as_view(), name='menu_detail'),
    path('menu/menus/<int:pk>/categories/', views.MenuCategoriesView.as_view(), name='menu_categories'),
    path(
        'menu/menus/<int:pk>/categories/items/', views.MenuCategoryItemPickerView.as_view(), name='menu_category_items'
    ),
    path('menu/categories/', views.CategoryListView.as_view(), name='categories'),
    path('menu/categories/add/', views.CategoryAddView.as_view(), name='category_add'),
    path('menu/categories/<int:pk>/', views.CategoryDetailView.as_view(), name='category'),
    path(
        'menu/categories/<int:pk>/option-groups/',
        views.CategoryOptionGroupsView.as_view(),
        name='category_option_groups',
    ),
    path('menu/option-groups/<int:pk>/', views.OptionGroupDetailView.as_view(), name='option_group'),
    path('menu/items/', views.MenuItemListView.as_view(), name='menu_item_list'),
    path('menu/items/add/', views.MenuItemAddView.as_view(), name='menu_item_add'),
    path('menu/items/<int:pk>/', views.MenuItemDetailView.as_view(), name='menu_item'),
    path('menu/items/<int:pk>/placements/', views.MenuItemPlacementsView.as_view(), name='menu_item_placements'),
    path('menu/items/<int:pk>/pictures/', views.MenuItemPicturesView.as_view(), name='menu_item_pictures'),
    path('menu/items/<int:pk>/pictures/picker/', views.MenuItemPickerView.as_view(), name='menu_item_picker'),
    path('menu/items/<int:pk>/images/', views.MenuItemImagesView.as_view(), name='menu_item_images'),
    # Color reference
    path('colors/', views.ColorReferenceView.as_view(), name='colors'),
    path('help/', views.StaffHelpView.as_view(), name='help'),
    # Menu CSV import / export (superuser only)
    path('import/', views.MenuImportView.as_view(), name='menu_import'),
    path('import/preview/', views.MenuImportPreviewView.as_view(), name='menu_import_preview'),
    path('import/template/<slug:kind>.csv', views.MenuImportTemplateView.as_view(), name='menu_import_template'),
    # Before export/<kind>.csv, which would otherwise take this URL.
    path('export/subscribers.csv', views.SubscriberExportView.as_view(), name='subscribers_export'),
    path('export/<slug:kind>.csv', views.MenuExportView.as_view(), name='menu_export'),
    # Newsletter
    path('newsletter/', views.NewsletterListView.as_view(), name='newsletter'),
    path('newsletter/compose/', views.NewsletterComposeView.as_view(), name='newsletter_compose'),
    path('newsletter/sources/', views.NewsletterSourceListView.as_view(), name='newsletter_sources'),
    path('newsletter/sources/add/', views.NewsletterSourceAddView.as_view(), name='newsletter_source_add'),
    path('newsletter/sources/<int:pk>/edit/', views.NewsletterSourceEditView.as_view(), name='newsletter_source_edit'),
    path(
        'newsletter/sources/<int:pk>/qr.svg',
        views.NewsletterSourceQrView.as_view(),
        {'fmt': 'svg'},
        name='newsletter_source_qr_svg',
    ),
    path(
        'newsletter/sources/<int:pk>/qr.png',
        views.NewsletterSourceQrView.as_view(),
        {'fmt': 'png'},
        name='newsletter_source_qr_png',
    ),
    path('newsletter/interests/', views.NewsletterInterestListView.as_view(), name='newsletter_interests'),
    path('newsletter/interests/add/', views.NewsletterInterestAddView.as_view(), name='newsletter_interest_add'),
    path(
        'newsletter/interests/<int:pk>/edit/',
        views.NewsletterInterestEditView.as_view(),
        name='newsletter_interest_edit',
    ),
    path('newsletter/<int:pk>/', views.NewsletterDetailView.as_view(), name='newsletter_detail'),
    path('newsletter/<int:pk>/edit/', views.NewsletterEditView.as_view(), name='newsletter_edit'),
    path('newsletter/<int:pk>/send/', views.NewsletterSendView.as_view(), name='newsletter_send'),
    path('newsletter/<int:pk>/copy/', views.NewsletterCopyView.as_view(), name='newsletter_copy'),
    path('newsletter/<int:pk>/delete/', views.NewsletterDeleteView.as_view(), name='newsletter_delete'),
]
