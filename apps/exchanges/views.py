from rest_framework import status, views, permissions
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse
from apps.accounts.permissions import IsStudent
from apps.exchanges.models import ExchangeRequest, ExchangeProposal
from apps.exchanges.serializers import (
    ExchangeRequestSerializer,
    ExchangeRequestCreateSerializer,
    ExchangeProposalSerializer
)
from apps.exchanges.services.request_service import RequestLifecycleService
from apps.core.exceptions import (
    ActiveRequestConflictException,
    PolicyViolationException,
    RequestLockedException,
    P04BaseException
)

class StudentExchangeRequestListCreateView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="List user's exchange requests or all requests for staff",
        responses={200: ExchangeRequestSerializer(many=True)}
    )
    def get(self, request):
        if request.user.is_staff or request.user.role in ["HOSTEL_WARDEN", "CHIEF_WARDEN", "HOSTEL_ADMIN"]:
            requests = ExchangeRequest.objects.filter(institution_id=request.user.institution_id)
        else:
            requests = ExchangeRequest.objects.filter(student=request.user)
        serializer = ExchangeRequestSerializer(requests, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Submit a new exchange request (Module M1)",
        request=ExchangeRequestCreateSerializer,
        responses={
            201: ExchangeRequestSerializer,
            400: OpenApiResponse(description="Bad request"),
            409: OpenApiResponse(description="Conflict: Active request already exists"),
            422: OpenApiResponse(description="Policy violation / student ineligible"),
        }
    )
    def post(self, request):
        create_serializer = ExchangeRequestCreateSerializer(data=request.data)
        if not create_serializer.is_valid():
            return Response(create_serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = create_serializer.validated_data
        try:
            req_obj = RequestLifecycleService.create_request(
                student=request.user,
                target_hostel_ids=data.get("target_hostel_ids", []),
                target_room_types=data.get("target_room_types", []),
                specific_target_room_id=data.get("specific_target_room_id"),
                reason_category=data.get("reason_category", "PERSONAL"),
                notes=data.get("notes", "")
            )
            return Response(
                ExchangeRequestSerializer(req_obj).data,
                status=status.HTTP_201_CREATED
            )
        except ActiveRequestConflictException as exc:
            return Response({"error": "ACTIVE_REQUEST_CONFLICT", "detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except PolicyViolationException as exc:
            return Response(
                {"error": "POLICY_VIOLATION", "detail": str(exc), "reasons": exc.reasons},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY
            )
        except P04BaseException as exc:
            return Response({"error": "REQUEST_ERROR", "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class StudentActiveRequestView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Retrieve student's currently active exchange request",
        responses={200: ExchangeRequestSerializer, 404: OpenApiResponse(description="No active request")}
    )
    def get(self, request):
        req = RequestLifecycleService.get_active_request(request.user)
        if not req:
            return Response({"detail": "No active exchange request found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(ExchangeRequestSerializer(req).data, status=status.HTTP_200_OK)


class StudentExchangeRequestDetailView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Retrieve specific exchange request details",
        responses={200: ExchangeRequestSerializer, 404: OpenApiResponse(description="Not found")}
    )
    def get(self, request, pk):
        req = ExchangeRequest.objects.filter(id=pk).first()
        if not req:
            return Response({"detail": "Exchange request not found."}, status=status.HTTP_404_NOT_FOUND)
        if not (request.user.is_staff or request.user == req.student or request.user.role in ["HOSTEL_WARDEN", "CHIEF_WARDEN"]):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response(ExchangeRequestSerializer(req).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Modify open exchange request preferences",
        request=ExchangeRequestCreateSerializer,
        responses={200: ExchangeRequestSerializer, 400: OpenApiResponse(description="Modification error"), 422: OpenApiResponse(description="Policy violation")}
    )
    def put(self, request, pk):
        serializer = ExchangeRequestCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            updated = RequestLifecycleService.update_request(
                request_id=pk,
                student=request.user,
                target_hostel_ids=data.get("target_hostel_ids"),
                target_room_types=data.get("target_room_types"),
                specific_target_room_id=data.get("specific_target_room_id"),
                reason_category=data.get("reason_category"),
                notes=data.get("notes")
            )
            return Response(ExchangeRequestSerializer(updated).data, status=status.HTTP_200_OK)
        except RequestLockedException as exc:
            return Response({"error": "REQUEST_LOCKED", "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except PolicyViolationException as exc:
            return Response({"error": "POLICY_VIOLATION", "reasons": exc.reasons}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        except P04BaseException as exc:
            return Response({"error": "UPDATE_FAILED", "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @extend_schema(
        summary="Withdraw an open exchange request",
        responses={200: ExchangeRequestSerializer, 400: OpenApiResponse(description="Withdrawal failed")}
    )
    def delete(self, request, pk):
        try:
            withdrawn = RequestLifecycleService.withdraw_request(request_id=pk, student=request.user)
            return Response(ExchangeRequestSerializer(withdrawn).data, status=status.HTTP_200_OK)
        except RequestLockedException as exc:
            return Response({"error": "REQUEST_LOCKED", "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except P04BaseException as exc:
            return Response({"error": "WITHDRAWAL_FAILED", "detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
