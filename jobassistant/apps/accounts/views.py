import logging

from django.conf import settings
from django.core.mail import send_mail
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import EmailVerificationToken, PasswordResetToken, User
from .serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    ResetPasswordSerializer,
    SignupSerializer,
    UserSerializer,
)

logger = logging.getLogger("django")


def _tokens_for_user(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


def _send_verification_email(user: User, request):
    token = EmailVerificationToken.objects.create(user=user)
    verify_url = request.build_absolute_uri(f"/api/v1/auth/verify-email/{token.token}/")
    send_mail(
        subject="Verify your Job Search Assistant account",
        message=f"Hi {user.full_name or user.email},\n\nVerify your email: {verify_url}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )


@extend_schema(request=SignupSerializer, responses={201: UserSerializer})
class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        _send_verification_email(user, request)
        return Response(
            {"user": UserSerializer(user).data, "tokens": _tokens_for_user(user)},
            status=status.HTTP_201_CREATED,
        )


@extend_schema(request=None, responses={200: UserSerializer})
class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get("email", "")
        password = request.data.get("password", "")
        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            return Response({"detail": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)

        if not user.check_password(password) or not user.is_active:
            return Response({"detail": "Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)

        user.last_login_ip = request.META.get("REMOTE_ADDR")
        user.save(update_fields=["last_login_ip"])
        return Response({"user": UserSerializer(user).data, "tokens": _tokens_for_user(user)})


@extend_schema(request=None, responses={205: None})
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            RefreshToken(request.data["refresh"]).blacklist()
        except Exception:
            pass
        return Response(status=status.HTTP_205_RESET_CONTENT)


@extend_schema(responses={200: None})
class VerifyEmailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, token):
        try:
            record = EmailVerificationToken.objects.get(token=token)
        except EmailVerificationToken.DoesNotExist:
            return Response({"detail": "Invalid token"}, status=status.HTTP_400_BAD_REQUEST)

        if not record.is_valid():
            return Response({"detail": "Token expired or already used"}, status=status.HTTP_400_BAD_REQUEST)

        record.used = True
        record.save(update_fields=["used"])
        record.user.is_verified = True
        record.user.save(update_fields=["is_verified"])
        return Response({"detail": "Email verified successfully"})


@extend_schema(request=ForgotPasswordSerializer, responses={200: None})
class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        # Always return 200 to avoid leaking which emails are registered.
        try:
            user = User.objects.get(email__iexact=email)
            token = PasswordResetToken.objects.create(user=user)
            reset_url = f"/reset-password?token={token.token}"
            send_mail(
                subject="Reset your password",
                message=f"Use this link to reset your password: {reset_url}\nThis link expires in 2 hours.",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
        except User.DoesNotExist:
            logger.info("Password reset requested for unknown email: %s", email)

        return Response({"detail": "If that email exists, a reset link has been sent."})


@extend_schema(request=ResetPasswordSerializer, responses={200: None})
class ResetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record = PasswordResetToken.objects.get(token=serializer.validated_data["token"])
        except PasswordResetToken.DoesNotExist:
            return Response({"detail": "Invalid token"}, status=status.HTTP_400_BAD_REQUEST)

        if not record.is_valid():
            return Response({"detail": "Token expired or already used"}, status=status.HTTP_400_BAD_REQUEST)

        record.user.set_password(serializer.validated_data["new_password"])
        record.user.save(update_fields=["password"])
        record.used = True
        record.save(update_fields=["used"])
        return Response({"detail": "Password reset successfully"})


@extend_schema(request=ChangePasswordSerializer, responses={200: None})
class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["old_password"]):
            return Response({"detail": "Old password is incorrect"}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        return Response({"detail": "Password changed successfully"})


@extend_schema(responses={200: UserSerializer})
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)
