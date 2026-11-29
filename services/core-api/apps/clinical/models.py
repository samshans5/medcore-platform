from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from apps.common.models import TimeStampedUUIDModel
from apps.tenancy.models import Hospital, HospitalBranch
from pgvector.django import HnswIndex, VectorField


class SpecialistType(TimeStampedUUIDModel):
    hospital = models.ForeignKey(
        Hospital, on_delete=models.CASCADE, related_name="specialist_types"
    )
    name = models.CharField(max_length=120)  # e.g., Cardiology, Dermatology
    code = models.CharField(max_length=32)
    description = models.TextField(blank=True, default="")
    default_consultation_fee = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = "clinical_specialist_type"
        constraints = [
            models.UniqueConstraint(
                fields=["hospital", "code"], name="uq_specialist_type_code_per_hospital"
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.hospital.slug})"


class Specialist(TimeStampedUUIDModel):
    hospital = models.ForeignKey(
        Hospital, on_delete=models.CASCADE, related_name="specialists"
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="specialist_profile"
    )
    specialist_type = models.ForeignKey(
        SpecialistType, on_delete=models.PROTECT, related_name="specialists"
    )
    branches = models.ManyToManyField(HospitalBranch, related_name="specialists")
    license_number = models.CharField(max_length=100)
    years_of_experience = models.PositiveSmallIntegerField(default=0)
    bio = models.TextField(blank=True, default="")
    consultation_fee = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "clinical_specialist"
        constraints = [
            models.UniqueConstraint(
                fields=["hospital", "license_number"], name="uq_specialist_license_per_hospital"
            )
        ]

    def __str__(self) -> str:
        return f"Dr. {self.user.full_name} ({self.specialist_type.name})"


class DoctorScheduleTemplate(TimeStampedUUIDModel):
    """Recurring weekly availability rule used by the Dynamic Slot Engine."""

    class DayOfWeek(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE)
    branch = models.ForeignKey(HospitalBranch, on_delete=models.CASCADE)
    specialist = models.ForeignKey(
        Specialist, on_delete=models.CASCADE, related_name="schedule_templates"
    )
    day_of_week = models.PositiveSmallIntegerField(choices=DayOfWeek.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_duration_minutes = models.PositiveSmallIntegerField(default=20)
    buffer_minutes = models.PositiveSmallIntegerField(default=5)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "clinical_schedule_template"
        indexes = [
            models.Index(fields=["specialist", "day_of_week", "is_active"]),
        ]

    def clean(self) -> None:
        if self.end_time <= self.start_time:
            raise ValidationError("end_time must be after start_time.")


class TimeSlot(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        HELD = "HELD", "Held (Pending Payment)"
        BOOKED = "BOOKED", "Booked"
        BLOCKED = "BLOCKED", "Blocked"

    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name="slots")
    branch = models.ForeignKey(HospitalBranch, on_delete=models.CASCADE, related_name="slots")
    specialist = models.ForeignKey(Specialist, on_delete=models.CASCADE, related_name="slots")
    start_at = models.DateTimeField(db_index=True)
    end_at = models.DateTimeField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.AVAILABLE, db_index=True
    )
    held_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "clinical_time_slot"
        constraints = [
            models.UniqueConstraint(
                fields=["specialist", "start_at"], name="uq_specialist_slot_start"
            )
        ]
        indexes = [
            models.Index(fields=["hospital", "branch", "status", "start_at"]),
            models.Index(fields=["specialist", "status", "start_at"]),
        ]


class Appointment(TimeStampedUUIDModel):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        CHECKED_IN = "checked_in", "Checked In"
        IN_CONSULTATION = "in_consultation", "In Consultation"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        NO_SHOW = "no_show", "No Show"

    ALLOWED_TRANSITIONS: dict[str, set[str]] = {
        Status.SCHEDULED: {Status.CHECKED_IN, Status.CANCELLED, Status.NO_SHOW},
        Status.CHECKED_IN: {Status.IN_CONSULTATION, Status.CANCELLED, Status.NO_SHOW},
        Status.IN_CONSULTATION: {Status.COMPLETED},
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
        Status.NO_SHOW: set(),
    }

    hospital = models.ForeignKey(
        Hospital, on_delete=models.CASCADE, related_name="appointments"
    )
    branch = models.ForeignKey(
        HospitalBranch, on_delete=models.CASCADE, related_name="appointments"
    )
    specialist = models.ForeignKey(
        Specialist, on_delete=models.PROTECT, related_name="appointments"
    )
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="patient_appointments"
    )
    slot = models.OneToOneField(
        TimeSlot, on_delete=models.PROTECT, related_name="appointment"
    )
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.SCHEDULED, db_index=True
    )
    chief_complaint = models.TextField(blank=True, default="")
    triage_session_id = models.UUIDField(null=True, blank=True)
    clinical_summary = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "clinical_appointment"
        indexes = [
            models.Index(fields=["hospital", "branch", "status"]),
            models.Index(fields=["patient", "created_at"]),
        ]

    def transition_to(self, new_status: str) -> None:
        allowed = self.ALLOWED_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise ValidationError(
                f"Invalid state transition from '{self.status}' to '{new_status}'."
            )
        self.status = new_status


class ClinicalKnowledgeChunk(TimeStampedUUIDModel):
    """Vectorized clinical triage protocols & specialist profiles for RAG."""

    class SourceType(models.TextChoices):
        TRIAGE_PROTOCOL = "triage_protocol", "Triage Protocol"
        SPECIALIST_PROFILE = "specialist_profile", "Specialist Profile"

    hospital = models.ForeignKey(
        Hospital, on_delete=models.CASCADE, related_name="knowledge_chunks"
    )
    specialist_type = models.ForeignKey(
        SpecialistType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="knowledge_chunks",
    )
    specialist = models.ForeignKey(
        Specialist,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="knowledge_chunks",
    )
    source_type = models.CharField(
        max_length=32, choices=SourceType.choices, default=SourceType.TRIAGE_PROTOCOL
    )
    title = models.CharField(max_length=255)
    content = models.TextField()
    metadata = models.JSONField(default=dict, blank=True)
    embedding = VectorField(dimensions=1536)

    class Meta:
        db_table = "clinical_knowledge_chunk"
        indexes = [
            models.Index(fields=["hospital", "source_type"]),
            HnswIndex(
                name="idx_clinical_chunk_emb_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
        ]

    def __str__(self) -> str:
        return f"[{self.source_type}] {self.title}"