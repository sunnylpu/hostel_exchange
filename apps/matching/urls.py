from django.urls import path
from apps.matching.views import DetectCyclesView

urlpatterns = [
    path("detect/", DetectCyclesView.as_view(), name="matching_detect_cycles"),
]
