from rest_framework import status, views, permissions
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from apps.accounts.permissions import IsHostelAdmin
from apps.matching.services import MatchingEngineService
from apps.core.exceptions import MatchingTimeoutException

class DetectCyclesView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = None

    @extend_schema(
        summary="Trigger multi-party cycle detection engine (Module M3)",
        parameters=[
            OpenApiParameter("max_chain_length", int, description="Maximum cycle length (2 to 5)", required=False),
            OpenApiParameter("auto_lock", bool, description="Automatically lock top candidate cycles into proposals", required=False),
        ],
        responses={
            200: OpenApiResponse(description="Cycle detection results"),
            504: OpenApiResponse(description="Cycle search timed out (> 5s)"),
        }
    )
    def post(self, request):
        max_chain_length = request.query_params.get("max_chain_length")
        if max_chain_length:
            try:
                max_chain_length = int(max_chain_length)
            except ValueError:
                return Response({"error": "Invalid max_chain_length."}, status=status.HTTP_400_BAD_REQUEST)

        auto_lock = request.query_params.get("auto_lock", "false").lower() in ["true", "1"]

        try:
            results = MatchingEngineService.run_cycle_detection(
                institution_id=request.user.institution_id,
                max_chain_length=max_chain_length,
                auto_lock_top=auto_lock
            )
            return Response(results, status=status.HTTP_200_OK)
        except MatchingTimeoutException as exc:
            return Response(
                {"error": "MATCHING_TIMEOUT", "detail": str(exc)},
                status=status.HTTP_504_GATEWAY_TIMEOUT
            )
