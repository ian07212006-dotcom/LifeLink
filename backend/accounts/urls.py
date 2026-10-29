from django.urls import path

from .views import lookups, register
from .api_views import (
    match_donors,
    create_request,
    get_received_requests,
    hospital_coordinates,
    update_request_action,
)


# API endpoints called by signup.js, requester_modals.js, and dashboard clients.
urlpatterns = [
    path('lookups/', lookups, name='api-lookups'),
    path('register/', register, name='api-register'),
    path('hospital-coordinates/', hospital_coordinates, name='api-hospital-coordinates'),
    path('match-donors/', match_donors, name='api-match-donors'),
    path('requests/', create_request, name='api-create-request'),
    path('requests/received/', get_received_requests, name='api-get-received-requests'),
    path('requests/<int:request_id>/action/', update_request_action, name='api-request-action'),
]
