from django.urls import path

from . import booking_views as views

urlpatterns = [
    path("", views.bookings, name="bookings"),
    path("<int:pk>/", views.booking, name="booking"),
    path("<int:pk>/<str:action>/", views.action, name="action"),
    path("adjuntos/<int:pk>/", views.attachment, name="attachment"),
]
