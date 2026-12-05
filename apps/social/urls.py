from django.urls import path

from . import views

app_name = 'social'

# TODO: pick one concept, move to /social/, remove the others (docs/plans/social-app.md).
# These are review pages: noindex, not in the nav or a sitemap.
urlpatterns = [
    path('a/', views.ConceptAView.as_view(), name='concept_a'),
    path('b/', views.ConceptBView.as_view(), name='concept_b'),
    path('c/', views.ConceptCView.as_view(), name='concept_c'),
]
