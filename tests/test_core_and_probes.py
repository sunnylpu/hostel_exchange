import pytest
from django.urls import reverse
from django.test import Client
from apps.accounts.models import User, UserRole

@pytest.mark.django_db
class TestObservabilityProbes:
    def test_health_check_endpoint(self):
        client = Client()
        response = client.get(reverse("health_check"))
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "p04-hostel-room-exchange"

    def test_readiness_check_endpoint(self):
        client = Client()
        response = client.get(reverse("readiness_check"))
        assert response.status_code == 200
        data = response.json()
        assert data["ready"] is True
        assert data["checks"]["database"] is True
        assert data["checks"]["cache"] is True

@pytest.mark.django_db
class TestMultiTenancyAndAccounts:
    def test_user_tenant_and_roles(self):
        user = User.objects.create_user(
            username="test_student",
            password="Password@123",
            institution_id="LPU_MAIN",
            role=UserRole.STUDENT,
            registration_number="12311029"
        )
        assert user.institution_id == "LPU_MAIN"
        assert user.is_student is True
        assert user.is_hostel_warden is False
        assert str(user.id) is not None
