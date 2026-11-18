from django.urls import path
from apps.exchanges.views import (
    StudentExchangeRequestListCreateView,
    StudentActiveRequestView,
    StudentExchangeRequestDetailView
)

urlpatterns = [
    path("requests/", StudentExchangeRequestListCreateView.as_view(), name="request_list_create"),
    path("requests/me/", StudentActiveRequestView.as_view(), name="request_active_me"),
    path("requests/<uuid:pk>/", StudentExchangeRequestDetailView.as_view(), name="request_detail"),
]
