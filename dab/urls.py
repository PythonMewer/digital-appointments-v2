from django.contrib import admin
from django.urls import path
from django.shortcuts import redirect
from appointments import auth_views
from appointments import registration
from appointments import views
urlpatterns = [
    path("", lambda request: redirect("customer_login")),
    path("customer/login/", auth_views.customer_login, name="customer_login"),
    path("internal/login/", auth_views.internal_login, name="internal_login"),
    path("customer/logout/", auth_views.customer_logout, name="customer_logout"),
    path("internal/logout/", auth_views.internal_logout, name="internal_logout"),
    path("customer/dashboard/", views.customer_dashboard, name="customer_dashboard"),
    path("internal/dashboard/", views.internal_dashboard, name="internal_dashboard"),
    path("django-admin/", admin.site.urls),
]
urlpatterns += [path("customer/register/", registration.register, name="register"), path("customer/password-reset/", registration.register, name="password_reset")]
urlpatterns += [
    path("customer/appointments/<str:sp_id>/", views.customer_detail, name="customer_detail"),
    path("internal/appointments/<str:sp_id>/", views.internal_detail, name="internal_detail"),
]
urlpatterns += [
    path("customer/appointments/<str:sp_id>/book/", views.customer_book, name="customer_book"),
    path("internal/appointments/<str:sp_id>/book/", views.internal_book, name="internal_book"),
]
urlpatterns += [path("customer/appointments/<str:sp_id>/<str:fa_id>/edit/", views.customer_reschedule, name="customer_reschedule")]
urlpatterns += [path("internal/appointments/<str:sp_id>/<str:fa_id>/edit/", views.internal_reschedule, name="internal_reschedule")]
urlpatterns += [
    path("customer/appointments/<str:sp_id>/<str:fa_id>/cancel/", views.customer_cancel, name="customer_cancel"),
    path("internal/appointments/<str:sp_id>/<str:fa_id>/cancel/", views.internal_cancel, name="internal_cancel"),
]
urlpatterns += [path("internal/capacity/", views.capacity, name="capacity"), path("internal/capacity/<str:period_id>/", views.change_capacity, name="change_capacity")]
