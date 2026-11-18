from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from apps.accounts.models import User, StudentProfile, WardenProfile

class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    verbose_name_plural = "Student Profile"

class WardenProfileInline(admin.StackedInline):
    model = WardenProfile
    can_delete = False
    verbose_name_plural = "Warden Profile"

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "registration_number", "role", "institution_id", "is_totp_enabled", "is_active")
    list_filter = ("role", "institution_id", "is_totp_enabled", "is_active")
    search_fields = ("username", "registration_number", "email", "phone_number")
    inlines = [StudentProfileInline, WardenProfileInline]
    fieldsets = BaseUserAdmin.fieldsets + (
        ("P04 Exchange Platform Roles & Multi-Tenancy", {
            "fields": ("institution_id", "role", "registration_number", "phone_number", "is_totp_enabled"),
        }),
    )

@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "gender", "academic_programme", "year_of_study", "institution_id")
    list_filter = ("gender", "year_of_study", "institution_id")
    search_fields = ("user__username", "user__registration_number", "academic_programme")

@admin.register(WardenProfile)
class WardenProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "assigned_hostel", "institution_id")
    list_filter = ("assigned_hostel", "institution_id")
    search_fields = ("user__username",)
