import uuid
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from apps.tenancy.models import Hospital, HospitalBranch


class Role(models.TextChoices):
    PLATFORM_SUPERADMIN = "PLATFORM_SUPERADMIN", "Platform SuperAdmin"
    HOSPITAL_ADMIN = "HOSPITAL_ADMIN", "Hospital Admin"
    BRANCH_MANAGER = "BRANCH_MANAGER", "Branch Manager"
    DOCTOR = "DOCTOR", "Doctor / Specialist"
    RECEPTIONIST = "RECEPTIONIST", "Receptionist"
    PATIENT = "PATIENT", "Patient"


class UserManager(BaseUserManager):
    def create_user(self, email: str, password: str | None = None, **extra_fields):
        if not email:
            raise ValueError("Email address is required.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str, **extra_fields):
        extra_fields.setdefault("role", Role.PLATFORM_SUPERADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, db_index=True)
    full_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=32, blank=True, default="")
    role = models.CharField(max_length=32, choices=Role.choices, default=Role.PATIENT, db_index=True)

    # Multi-tenant scope (null for PLATFORM_SUPERADMIN and cross-hospital PATIENT accounts)
    hospital = models.ForeignKey(
        Hospital,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="users",
    )
    branches = models.ManyToManyField(HospitalBranch, blank=True, related_name="assigned_users")

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "iam_user"
        indexes = [
            models.Index(fields=["hospital", "role"]),
        ]

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"
