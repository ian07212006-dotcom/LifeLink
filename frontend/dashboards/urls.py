from django.urls import path
from . import views

# Authenticated role dashboards rendered by frontend.dashboards.views.
urlpatterns = [
    path('donor/', views.donor, name='donor_dashboard'),
    path('requester/', views.requester, name='requester_dashboard'),
]
