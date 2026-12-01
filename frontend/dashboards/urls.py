from django.urls import path
from . import views

urlpatterns = [
    path('donor/', views.donor, name='donor_dashboard'),
    path('requester/', views.requester, name='requester_dashboard'),
    path('donor/profile/', views.donor_profile, name='donor_profile'),
    path('requester/profile/', views.requester_profile, name='requester_profile'),
    path('profile/', views.profile_redirect, name='profile_redirect'),
    path('profile/edit/', views.profile_edit, name='profile_edit'),
    path('profile/change-password/', views.change_password, name='change_password'),
    path('profile/deactivate/', views.deactivate_account, name='deactivate_account'),
    path('profile/toggle-notification/', views.toggle_notification, name='toggle_notification'),
    path('profile/toggle-availability/', views.toggle_availability, name='toggle_availability'),
    path('notifications/', views.notification_feed, name='notification_feed'),
    path('notifications/clear/', views.clear_notifications, name='clear_notifications'),
]
