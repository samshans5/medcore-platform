from django.urls import path
from apps.clinical.views import (
    AppointmentTransitionView,
    AvailableSlotListView,
    BookAppointmentView,
    SpecialistListView,
    AppointmentListView,
    AppointmentStatusUpdateView,
)

urlpatterns = [
    path("specialists/", SpecialistListView.as_view(), name="specialist-list"),
    path("slots/", AvailableSlotListView.as_view(), name="slot-list"),
    path("appointments/book/", BookAppointmentView.as_view(), name="appointment-book"),
    path(
        "appointments/<uuid:appointment_id>/status/",
        AppointmentTransitionView.as_view(),
        name="appointment-transition",
    ),
    path("appointments/", AppointmentListView.as_view(), name="appointment-list"),
    path(
        "appointments/<uuid:appointment_id>/status/",
        AppointmentStatusUpdateView.as_view(),
        name="appointment-status-update",
    ),
]
