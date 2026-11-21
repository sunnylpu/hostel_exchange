import os
from django.http import HttpResponse, Http404, FileResponse
from rest_framework import status, views, permissions
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse
from apps.transfers.models import TransferRecord
from apps.transfers.serializers import TransferRecordSerializer
from apps.transfers.services.atomic_swap_service import AtomicSwapExecutor
from apps.transfers.pdf import TransferLetterPDFGenerator
from apps.exchanges.serializers import ExchangeProposalSerializer
from apps.core.exceptions import (
    ConcurrencyConflictException,
    P04BaseException
)

class ExecuteSwapView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = None

    @extend_schema(
        summary="Execute atomic deadlock-free bed rotation for an APPROVED proposal (Module M6)",
        responses={
            200: OpenApiResponse(description="Atomic swap successfully committed"),
            400: OpenApiResponse(description="Proposal not in APPROVED status"),
            409: OpenApiResponse(description="Conflict: Preconditions failed, 100% atomic rollback"),
        }
    )
    def post(self, request, pk):
        try:
            proposal, records = AtomicSwapExecutor.execute_swap(
                proposal_id=str(pk),
                auto_dispatch_pdf=True
            )
            return Response(
                {
                    "message": "Bed rotation committed atomically with zero deadlocks.",
                    "proposal": ExchangeProposalSerializer(proposal).data,
                    "transfer_records": TransferRecordSerializer(
                        records, many=True, context={"request": request}
                    ).data
                },
                status=status.HTTP_200_OK
            )
        except ConcurrencyConflictException as exc:
            return Response(
                {"error": "CONCURRENCY_CONFLICT", "detail": str(exc)},
                status=status.HTTP_409_CONFLICT
            )
        except P04BaseException as exc:
            return Response({"error": "EXECUTION_ERROR", "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class StudentTransferRecordsView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="List official bed transfer records for authenticated student",
        responses={200: TransferRecordSerializer(many=True)}
    )
    def get(self, request):
        if request.user.is_staff or request.user.role in ["HOSTEL_WARDEN", "CHIEF_WARDEN", "HOSTEL_ADMIN"]:
            records = TransferRecord.objects.filter(institution_id=request.user.institution_id)
        else:
            records = TransferRecord.objects.filter(student=request.user)

        serializer = TransferRecordSerializer(records, many=True, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class DownloadTransferLetterPDFView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Download or stream official PDF room transfer certificate",
        responses={200: OpenApiResponse(description="PDF binary stream")}
    )
    def get(self, request, pk):
        record = TransferRecord.objects.filter(id=pk).select_related("student").first()
        if not record:
            raise Http404("Transfer record not found.")

        # Permission check: Student owner or staff
        if not (request.user.is_staff or request.user == record.student or request.user.role in ["HOSTEL_WARDEN", "CHIEF_WARDEN", "HOSTEL_ADMIN"]):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        # Generate on-demand if not already generated
        if not record.pdf_letter_file or not os.path.exists(record.pdf_letter_file.path):
            TransferLetterPDFGenerator.generate_pdf_for_record(str(record.id))
            record.refresh_from_db()

        response = FileResponse(
            record.pdf_letter_file.open("rb"),
            content_type="application/pdf"
        )
        filename = f"Transfer_Order_{str(record.id)[:8]}.pdf"
        response["Content-Disposition"] = f'inline; filename="{filename}"'
        response["X-Verification-Hash"] = record.verification_hash
        return response
