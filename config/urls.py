from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path

from registry import views

urlpatterns = [
    path("", views.registry, name="registry"),
    path("reports.csv", views.export_csv, name="export_csv"),
    path("upload/", views.upload, name="upload"),
    path("versions/<int:pk>/", views.version, name="version"),
    path("demo/<str:name>.xlsx", views.demo_file, name="demo_file"),
    path("login/", auth.LoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
]
