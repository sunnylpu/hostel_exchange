from django.urls import path
from apps.approvals.views import WardenApprovalQueueView, WardenApprovalActionView

urlpatterns = [
    path("queue/", WardenApprovalQueueView.as_view(), name="warden_approval_queue"),
    path("<uuid:pk>/action/", WardenApprovalActionView.as_view(), name="warden_approval_action"),
]
