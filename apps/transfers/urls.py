from django.urls import path
from apps.transfers.views import (
    ExecuteSwapView,
    StudentTransferRecordsView,
    DownloadTransferLetterPDFView
)

urlpatterns = [
    path("execute/<uuid:pk>/", ExecuteSwapView.as_view(), name="transfer_execute_swap"),
    path("records/me/", StudentTransferRecordsView.as_view(), name="transfer_records_me"),
    path("records/<uuid:pk>/pdf/", DownloadTransferLetterPDFView.as_view(), name="transfer_download_pdf"),
]
