from django.urls import path

from . import views

urlpatterns = [
    path('landing/', views.front_page, name='landing'),
]
