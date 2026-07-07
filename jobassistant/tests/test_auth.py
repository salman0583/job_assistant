import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User


@pytest.mark.django_db
class TestAuthFlow:
    def test_signup_creates_user_and_returns_tokens(self):
        client = APIClient()
        resp = client.post(
            "/api/v1/auth/signup/",
            {"email": "a@example.com", "password": "StrongPass987!", "full_name": "A"},
            format="json",
        )
        assert resp.status_code == 201
        assert "tokens" in resp.data
        assert User.objects.filter(email="a@example.com").exists()

    def test_login_with_wrong_password_fails(self):
        User.objects.create_user(email="b@example.com", password="CorrectPass987!")
        client = APIClient()
        resp = client.post(
            "/api/v1/auth/login/", {"email": "b@example.com", "password": "wrong"}, format="json"
        )
        assert resp.status_code == 401

    def test_me_requires_authentication(self):
        client = APIClient()
        resp = client.get("/api/v1/auth/me/")
        assert resp.status_code == 401

    def test_forgot_password_never_leaks_whether_email_exists(self):
        client = APIClient()
        resp = client.post("/api/v1/auth/forgot-password/", {"email": "nobody@example.com"}, format="json")
        assert resp.status_code == 200
