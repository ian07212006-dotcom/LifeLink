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
    path('api/resend-signup-code/', views.api_resend_signup_code, name='resend_signup_code'),
    path('logout/', views.logout_page, name='logout'),
    path('restricted/', views.restricted_page, name='restricted'),
]
