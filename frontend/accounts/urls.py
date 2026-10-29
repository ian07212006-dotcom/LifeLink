from django.urls import path
from . import views

# Public account pages: sign in, collect signup details, set a password, and log out.
urlpatterns = [
    path('login/', views.login_page, name='login'),

    path('signup/', views.signup_page, name='signup'),

    path('password/', views.password_page, name='password'),

    path('logout/', views.logout_page, name='logout'),
]
