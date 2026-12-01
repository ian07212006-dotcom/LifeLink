from django.urls import path
from . import views

urlpatterns = [
    # Admin Portal entry & authentication
    path('', views.admin_dashboard, name='admin_dashboard'),
    path('dashboard/', views.admin_dashboard, name='admin_dashboard_explicit'),
    path('login/', views.admin_login, name='admin_login'),
    path('logout/', views.admin_logout, name='admin_logout'),

    # Async JSON modal endpoints
    path('api/applications/<int:app_id>/', views.application_details_json, name='admin_api_application_details'),
    path('api/records/<int:record_id>/', views.record_details_json, name='admin_api_record_details'),
    path('api/donors/<int:user_id>/', views.donor_details_json, name='admin_api_donor_details'),
]

