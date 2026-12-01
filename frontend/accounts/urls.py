from django.urls import path
from . import views

# Public account pages: sign in, collect signup details, set a password, change/reset password, and log out.
urlpatterns = [
    path('login/', views.login_page, name='login'),
    path('signup/', views.signup_page, name='signup'),
    path('verify-email/', views.verify_email_page, name='verify_email'),
    path('register-as/', views.register_as_page, name='register_as'),
    path('register/donor/', views.register_donor_page, name='register_donor'),
    path('register/requester/', views.register_requester_page, name='register_requester'),
    path('register/<str:role>/', views.register_role_page, name='register_role'),
    path('password/', views.password_page, name='password'),
    path('change-password/', views.change_password_page, name='change_password_page'),
    path('password/change/', views.change_password_page),
    path('api/send-reset-code/', views.api_send_reset_code, name='send_reset_code'),
    path('api/validate-reset-code/', views.api_validate_reset_code, name='validate_reset_code'),
    path('api/check-availability/', views.api_check_availability, name='check_availability'),
    path('api/resend-signup-code/', views.api_resend_signup_code, name='resend_signup_code'),
    path('logout/', views.logout_page, name='logout'),
    path('restricted/', views.restricted_page, name='restricted'),
    path('pending-verification/', views.pending_verification_page, name='pending_verification'),
    path('pending-verification/logout/', views.pending_verification_logout, name='pending_verification_logout'),
    path('registration-approved/', views.registration_approved_page, name='registration_approved'),
    path('registration-approved/continue/', views.registration_approved_continue, name='registration_approved_continue'),
    path('registration-rejected/', views.registration_rejected_page, name='registration_rejected'),
    path('registration-rejected/logout/', views.registration_rejected_logout, name='registration_rejected_logout'),
]
