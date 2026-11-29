from django.db import models
from apps.common.models import TimeStampedUUIDModel


class Hospital(TimeStampedUUIDModel):
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=120, unique=True)
    registration_number = models.CharField(max_length=100, unique=True)
    contact_email = models.EmailField()
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "tenancy_hospital"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class HospitalBranch(TimeStampedUUIDModel):
    hospital = models.ForeignKey(
        Hospital, on_delete=models.CASCADE, related_name="branches"
    )
    name = models.CharField(max_length=255)
    code = models.CharField(max_length=32)
    city = models.CharField(max_length=120, db_index=True)
    address = models.TextField()
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "tenancy_branch"
        constraints = [
            models.UniqueConstraint(
                fields=["hospital", "code"], name="uq_branch_code_per_hospital"
            )
        ]
        indexes = [
            models.Index(fields=["hospital", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.hospital.name} - {self.name}"
