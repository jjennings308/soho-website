from django.urls import path

from .views import ConfirmView, PreferencesView, SubscribeView, UnsubscribeView

app_name = 'members'

urlpatterns = [
    path('subscribe/', SubscribeView.as_view(), name='subscribe'),
    path('subscribe/confirm/<uuid:token>/', ConfirmView.as_view(), name='confirm'),
    path('subscribe/preferences/<uuid:token>/', PreferencesView.as_view(), name='preferences'),
    path('unsubscribe/<uuid:token>/', UnsubscribeView.as_view(), name='unsubscribe'),
]
