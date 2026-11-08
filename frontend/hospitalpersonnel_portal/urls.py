from django.urls import path

from . import views

urlpatterns = [
    path('', views.hospital_dashboard, name='hospital_dashboard'),
]