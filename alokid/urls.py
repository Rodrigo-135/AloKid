from django.contrib.auth.views import LogoutView
from django.urls import include, path

from care import views

urlpatterns = [
    path("", views.home, name="home"),
    path("ingresar/", views.SignIn.as_view(), name="login"),
    path("salir/", LogoutView.as_view(), name="logout"),
    path("registro/", views.register, name="register"),
    path("buscar/", views.search, name="search"),
    path("cuidadoras/<int:pk>/", views.profile, name="profile"),
    path("cuidadoras/<int:pk>/solicitar/", views.request_booking, name="request_booking"),
    path("disponibilidad/", views.availability, name="availability"),
    path("disponibilidad/<int:pk>/quitar/", views.remove_slot, name="remove_slot"),
    path("reservas/", include("care.booking_urls")),
    path("panel/", views.dashboard, name="dashboard"),
    path("panel/revision/<int:pk>/", views.verify, name="verify"),
    path("panel/atender/<int:pk>/", views.attend, name="attend"),
    path("avisos/", views.notices, name="notices"),
    path("ayuda/", views.help_page, name="help"),
]
