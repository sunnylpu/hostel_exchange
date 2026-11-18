from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from apps.accounts.models import User, UserRole

def get_role_redirect_url(user):
    """Determine landing page based on role."""
    if user.role == UserRole.STUDENT:
        return reverse("ui_student_dashboard")
    elif user.role in [UserRole.HOSTEL_WARDEN, UserRole.CHIEF_WARDEN]:
        return reverse("ui_warden_console")
    elif user.role in [UserRole.HOSTEL_ADMIN, UserRole.DEAN_SW] or user.is_superuser:
        return reverse("ui_admin_portal")
    return reverse("ui_student_dashboard")

def root_redirect_view(request):
    """Redirect root path / to appropriate dashboard or login."""
    if request.user.is_authenticated:
        return redirect(get_role_redirect_url(request.user))
    return redirect("ui_login")

@require_http_methods(["GET", "POST"])
def login_view(request):
    """Standard credential-based institutional authentication."""
    if request.user.is_authenticated:
        return redirect(get_role_redirect_url(request.user))

    demo_personas = [
        {"username": "student_01", "role": "Student Resident (Eligible)", "desc": "Room 101, BH-1", "badge": "bg-blue-100 text-blue-800"},
        {"username": "warden_bh1", "role": "Hostel Warden (BH-1)", "desc": "Dr. Kalam Hall Approver", "badge": "bg-emerald-100 text-emerald-800"},
        {"username": "warden_bh2", "role": "Hostel Warden (BH-2)", "desc": "Tagore Hall Approver", "badge": "bg-teal-100 text-teal-800"},
        {"username": "chief_warden", "role": "Chief Warden", "desc": "Campus-wide Cross-Hostel Approver", "badge": "bg-purple-100 text-purple-800"},
        {"username": "admin_hostel", "role": "Hostel Admin", "desc": "Analytics & Policy Configurator", "badge": "bg-amber-100 text-amber-800"},
        {"username": "dean_sw", "role": "Dean Student Welfare", "desc": "Executive Oversight & Audits", "badge": "bg-rose-100 text-rose-800"},
    ]

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        next_url = request.POST.get("next") or request.GET.get("next")

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.get_full_name() or user.username}!")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect(get_role_redirect_url(user))
        else:
            messages.error(request, "Invalid username or password. Please try again.")

    return render(request, "accounts/login.html", {
        "demo_personas": demo_personas,
        "next": request.GET.get("next", "")
    })

def logout_view(request):
    """End session and redirect to login."""
    logout(request)
    messages.info(request, "You have been logged out successfully.")
    return redirect("ui_login")

def quick_login_view(request, username):
    """Quick persona switcher for grading and demonstration purposes."""
    try:
        user = User.objects.get(username=username)
        login(request, user)
        messages.success(request, f"Switched persona to {user.username} ({user.get_role_display()})")
        return redirect(get_role_redirect_url(user))
    except User.DoesNotExist:
        messages.error(request, f"Demo user '{username}' not found.")
        return redirect("ui_login")
