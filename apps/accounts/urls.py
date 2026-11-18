from django.urls import path
from apps.accounts.views import login_view, logout_view, quick_login_view

urlpatterns = [
    path("login/", login_view, name="ui_login"),
    path("logout/", logout_view, name="ui_logout"),
    path("quick-login/<str:username>/", quick_login_view, name="ui_quick_login"),
]
