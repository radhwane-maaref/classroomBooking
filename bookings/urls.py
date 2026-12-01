from django.urls import path

from .views import (
    AllBookingsListView,
    BookingCancelView,
    BookingCreateView,
    DashboardView,
    MyBookingsListView,
)

app_name = "bookings"

urlpatterns = [
    path("", DashboardView.as_view(), name="dashboard"),
    path("bookings/new/", BookingCreateView.as_view(), name="booking_create"),
    path("bookings/mine/", MyBookingsListView.as_view(), name="my_bookings"),
    path("bookings/<int:pk>/cancel/", BookingCancelView.as_view(), name="booking_cancel"),
    path("bookings/manage/", AllBookingsListView.as_view(), name="all_bookings"),
]
