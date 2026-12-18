from django.contrib import admin
from django.urls import path
from django.shortcuts import redirect
from appointments import auth_views
from appointments import registration
urlpatterns = [
    path("", lambda request: redirect("customer_login")),
    path("customer/login/", auth_views.customer_login, name="customer_login"),
    path("internal/login/", auth_views.internal_login, name="internal_login"),
    path("customer/logout/", auth_views.customer_logout, name="customer_logout"),
    path("internal/logout/", auth_views.internal_logout, name="internal_logout"),
    path("customer/dashboard/", auth_views.customer_dashboard, name="customer_dashboard"),
    path("internal/dashboard/", auth_views.internal_dashboard, name="internal_dashboard"),
    path("django-admin/", admin.site.urls),
]
urlpatterns += [path("customer/register/", registration.register, name="register"), path("customer/password-reset/", registration.register, name="password_reset")]
