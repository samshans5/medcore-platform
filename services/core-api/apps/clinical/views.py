from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.clinical.models import Appointment, Specialist, TimeSlot
from apps.clinical.serializers import (
    AppointmentSerializer,
    AppointmentStatusTransitionSerializer,
    BookAppointmentSerializer,
    SpecialistSerializer,
    TimeSlotSerializer,
AppointmentDetailSerializer,
)
from apps.clinical.services import SlotUnavailableError, book_appointment_slot
from apps.iam.models import Role
from apps.iam.permissions import HasRole
from django.db import transaction


class SpecialistListView(generics.ListAPIView):
    serializer_class = SpecialistSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Specialist.objects.filter(is_active=True).select_related("user", "specialist_type")
        hospital_id = self.request.query_params.get("hospital_id")
        branch_id = self.request.query_params.get("branch_id")
        specialty_code = self.request.query_params.get("specialty_code")
        if hospital_id:
            qs = qs.filter(hospital_id=hospital_id)
        if branch_id:
            qs = qs.filter(branches__id=branch_id)
        if specialty_code:
            qs = qs.filter(specialist_type__code__iexact=specialty_code)
        return qs.distinct()


class AvailableSlotListView(generics.ListAPIView):
    serializer_class = TimeSlotSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = TimeSlot.objects.filter(status=TimeSlot.Status.AVAILABLE).order_by("start_at")
        specialist_id = self.request.query_params.get("specialist_id")
        branch_id = self.request.query_params.get("branch_id")
        hospital_id = self.request.query_params.get("hospital_id")
        if specialist_id:
            qs = qs.filter(specialist_id=specialist_id)
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        if hospital_id:
            qs = qs.filter(hospital_id=hospital_id)
        return qs


class BookAppointmentView(APIView):
    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = {Role.PATIENT, Role.RECEPTIONIST, Role.BRANCH_MANAGER, Role.HOSPITAL_ADMIN}

    def post(self, request):
        serializer = BookAppointmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            appointment = book_appointment_slot(
                slot_id=str(data["slot_id"]),
                patient=request.user,
                chief_complaint=data["chief_complaint"],
                triage_session_id=data["triage_session_id"],
                hold_for_payment=data["hold_for_payment"],
            )
        except SlotUnavailableError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        return Response(
            AppointmentSerializer(appointment).data,
            status=status.HTTP_201_CREATED,
        )


class AppointmentTransitionView(APIView):
    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = {Role.DOCTOR, Role.RECEPTIONIST, Role.BRANCH_MANAGER, Role.HOSPITAL_ADMIN}

    def patch(self, request, appointment_id):
        appointment = get_object_or_404(Appointment, id=appointment_id)
        if (
            request.user.role != Role.PLATFORM_SUPERADMIN
            and appointment.hospital_id != request.user.hospital_id
        ):
            return Response({"detail": "Cross-tenant access denied."}, status=status.HTTP_403_FORBIDDEN)

        serializer = AppointmentStatusTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            appointment.transition_to(serializer.validated_data["status"])
            appointment.save(update_fields=["status", "updated_at"])
        except DjangoValidationError as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)

        return Response(AppointmentSerializer(appointment).data, status=status.HTTP_200_OK)


class AppointmentListView(APIView):
    """
    Role-scoped appointment feed:
      - PATIENT: sees only their own appointments.
      - DOCTOR: sees appointments assigned to their Specialist profile.
      - HOSPITAL_ADMIN / BRANCH_MANAGER / RECEPTIONIST: sees tenant appointments.
      - PLATFORM_SUPERADMIN: sees all appointments.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        qs = Appointment.objects.select_related(
            "hospital",
            "branch",
            "patient",
            "specialist__user",
            "specialist__specialist_type",
            "slot",
        ).order_by("-slot__start_at")

        if user.role == Role.PATIENT:
            qs = qs.filter(patient=user)
        elif user.role == Role.DOCTOR:
            qs = qs.filter(specialist__user=user)
        elif user.role != Role.PLATFORM_SUPERADMIN:
            qs = qs.filter(hospital_id=user.hospital_id)

        return Response(AppointmentDetailSerializer(qs[:50], many=True).data)


class AppointmentStatusUpdateView(APIView):
    """Enforces Appointment.transition_to() state machine for staff & patient cancellations."""

    permission_classes = [IsAuthenticated]

    def patch(self, request, appointment_id):
        serializer = AppointmentStatusTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]

        with transaction.atomic():
            appointment = get_object_or_404(
                Appointment.objects.select_for_update().select_related("slot"),
                id=appointment_id,
            )
            user = request.user
            if user.role == Role.PATIENT and appointment.patient_id != user.id:
                return Response({"detail": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
            if user.role not in (Role.PATIENT, Role.PLATFORM_SUPERADMIN) and appointment.hospital_id != user.hospital_id:
                return Response({"detail": "Tenant mismatch."}, status=status.HTTP_403_FORBIDDEN)

            try:
                appointment.transition_to(new_status)
                appointment.save(update_fields=["status", "updated_at"])
                if new_status == Appointment.Status.CANCELLED and appointment.slot.status != TimeSlot.Status.AVAILABLE:
                    appointment.slot.status = TimeSlot.Status.AVAILABLE
                    appointment.slot.held_until = None
                    appointment.slot.save(update_fields=["status", "held_until", "updated_at"])
            except ValueError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

        return Response(AppointmentDetailSerializer(appointment).data)