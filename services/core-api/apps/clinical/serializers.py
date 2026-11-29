from rest_framework import serializers
from apps.clinical.models import Appointment, Specialist, SpecialistType, TimeSlot


class SpecialistTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SpecialistType
        fields = ["id", "hospital", "name", "code", "description", "default_consultation_fee"]


class SpecialistSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    specialist_type_name = serializers.CharField(source="specialist_type.name", read_only=True)

    class Meta:
        model = Specialist
        fields = [
            "id",
            "hospital",
            "full_name",
            "specialist_type",
            "specialist_type_name",
            "branches",
            "license_number",
            "years_of_experience",
            "bio",
            "consultation_fee",
        ]


class TimeSlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimeSlot
        fields = ["id", "hospital", "branch", "specialist", "start_at", "end_at", "status"]


class BookAppointmentSerializer(serializers.Serializer):
    slot_id = serializers.UUIDField()
    chief_complaint = serializers.CharField(required=False, allow_blank=True, default="")
    triage_session_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    hold_for_payment = serializers.BooleanField(required=False, default=False)


class AppointmentSerializer(serializers.ModelSerializer):
    slot_start_at = serializers.DateTimeField(source="slot.start_at", read_only=True)
    slot_end_at = serializers.DateTimeField(source="slot.end_at", read_only=True)
    specialist_name = serializers.CharField(source="specialist.user.full_name", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "hospital",
            "branch",
            "specialist",
            "specialist_name",
            "patient",
            "slot",
            "slot_start_at",
            "slot_end_at",
            "status",
            "chief_complaint",
            "triage_session_id",
            "created_at",
        ]


class AppointmentDetailSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    patient_email = serializers.EmailField(source="patient.email", read_only=True)
    specialist_name = serializers.CharField(source="specialist.user.full_name", read_only=True)
    specialty_name = serializers.CharField(source="specialist.specialist_type.name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    hospital_name = serializers.CharField(source="hospital.name", read_only=True)
    slot_start = serializers.DateTimeField(source="slot.start_at", read_only=True)
    slot_end = serializers.DateTimeField(source="slot.end_at", read_only=True)
    slot_status = serializers.CharField(source="slot.status", read_only=True)
    consultation_fee = serializers.DecimalField(
        source="specialist.consultation_fee", max_digits=10, decimal_places=2, read_only=True
    )

    class Meta:
        model = Appointment
        fields = [
            "id",
            "hospital",
            "hospital_name",
            "branch",
            "branch_name",
            "patient",
            "patient_name",
            "patient_email",
            "specialist",
            "specialist_name",
            "specialty_name",
            "slot",
            "slot_start",
            "slot_end",
            "slot_status",
            "status",
            "chief_complaint",
            "triage_session_id",
            "consultation_fee",
            "created_at",
        ]


class AppointmentStatusTransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Appointment.Status.choices)

