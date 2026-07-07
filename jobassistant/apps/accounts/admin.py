from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import AuditLog, EmailVerificationToken, PasswordResetToken, Role, User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    ordering = ("-created_at",)
    list_display = ("email", "full_name", "is_verified", "is_active", "is_staff", "created_at")
    list_filter = ("is_verified", "is_active", "is_staff", "roles")
    search_fields = ("email", "full_name", "phone_number")
    filter_horizontal = ("roles", "groups", "user_permissions")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("full_name", "phone_number")}),
        ("Permissions", {"fields": (
            "is_active", "is_staff", "is_superuser", "is_verified", "roles", "groups", "user_permissions"
        )}),
        ("Important dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "password1", "password2")}),)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "description", "created_at")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "user", "ip_address", "status_code", "created_at")
    list_filter = ("method", "status_code")
    search_fields = ("action", "path", "user__email")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False


admin.site.register(EmailVerificationToken)
admin.site.register(PasswordResetToken)
