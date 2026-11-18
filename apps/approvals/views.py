from rest_framework import status, views, permissions
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse
from apps.accounts.permissions import IsHostelWarden
from apps.exchanges.serializers import ExchangeProposalSerializer
from apps.approvals.serializers import ApprovalRecordSerializer, WardenApprovalActionSerializer
from apps.approvals.services.approval_service import ApprovalRoutingService
from apps.core.exceptions import (
    UnauthorizedParticipantException,
    PolicyViolationException,
    P04BaseException
)

class WardenApprovalQueueView(views.APIView):
    permission_classes = [IsHostelWarden]

    @extend_schema(
        summary="List proposals pending administrative review scoped by warden assignment",
        responses={200: ExchangeProposalSerializer(many=True)}
    )
    def get(self, request):
        proposals = ApprovalRoutingService.get_pending_approvals_for_user(request.user)
        serializer = ExchangeProposalSerializer(proposals, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class WardenApprovalActionView(views.APIView):
    permission_classes = [IsHostelWarden]

    @extend_schema(
        summary="Approve or reject a swap proposal with mandatory remarks (Module M5)",
        request=WardenApprovalActionSerializer,
        responses={
            200: OpenApiResponse(description="Proposal review action processed successfully"),
            400: OpenApiResponse(description="Validation error / Missing remarks"),
            403: OpenApiResponse(description="Forbidden: Scope or authority mismatch"),
            422: OpenApiResponse(description="Unprocessable: Pre-approval ERP hold failed"),
        }
    )
    def post(self, request, pk):
        action_serializer = WardenApprovalActionSerializer(data=request.data)
        if not action_serializer.is_valid():
            return Response(action_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = action_serializer.validated_data
        try:
            proposal, record = ApprovalRoutingService.process_approval_action(
                proposal_id=str(pk),
                approver=request.user,
                decision=data["decision"],
                remarks=data["remarks"]
            )
            return Response(
                {
                    "message": f"Proposal successfully {proposal.get_status_display().lower()}.",
                    "proposal": ExchangeProposalSerializer(proposal).data,
                    "approval_record": ApprovalRecordSerializer(record).data
                },
                status=status.HTTP_200_OK
            )
        except UnauthorizedParticipantException as exc:
            return Response({"error": "AUTHORITY_FORBIDDEN", "detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except PolicyViolationException as exc:
            return Response({"error": "PRE_APPROVAL_POLICY_FAIL", "detail": str(exc), "reasons": exc.reasons}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        except P04BaseException as exc:
            return Response({"error": "APPROVAL_ERROR", "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
