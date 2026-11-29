from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from apps.iam.models import Role, User
from apps.tenancy.models import HospitalBranch


class PatientRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=10, style={"input_type": "password"})

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone", "password"]
        read_only_fields = ["id"]

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def create(self, validated_data: dict) -> User:
        # Enforce PATIENT role and null tenant server-side (prevent privilege escalation)
        return User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            full_name=validated_data["full_name"],
            phone=validated_data.get("phone", ""),
            role=Role.PATIENT,
            hospital=None,
        )


class StaffProvisionSerializer(serializers.ModelSerializer):
    """Used by Hospital Admins / Branch Managers to provision clinic staff."""

    password = serializers.CharField(write_only=True, min_length=12)
    branch_ids = serializers.PrimaryKeyRelatedField(
        queryset=HospitalBranch.objects.all(),
        many=True,
        required=False,
        write_only=True,
    )

    ALLOWED_STAFF_ROLES = {
        Role.HOSPITAL_ADMIN,
        Role.BRANCH_MANAGER,
        Role.DOCTOR,
        Role.RECEPTIONIST,
    }

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "phone", "role", "password", "branch_ids"]
        read_only_fields = ["id"]

    def validate_role(self, value: str) -> str:
        if value not in self.ALLOWED_STAFF_ROLES:
            raise serializers.ValidationError(f"Cannot provision role '{value}' via staff endpoint.")
        return value

    def validate(self, attrs: dict) -> dict:
        request_user: User = self.context["request"].user
        target_hospital = request_user.hospital
        if not target_hospital:
            raise serializers.ValidationError("Staff provisioning requires an active hospital tenant.")

        branches = attrs.get("branch_ids", [])
        for branch in branches:
            if branch.hospital_id != target_hospital.id:
                raise serializers.ValidationError(
                    f"Branch '{branch.code}' does not belong to your hospital."
                )
        attrs["hospital"] = target_hospital
        return attrs

    def create(self, validated_data: dict) -> User:
        branches = validated_data.pop("branch_ids", [])
        hospital = validated_data.pop("hospital")
        password = validated_data.pop("password")
        user = User.objects.create_user(
            email=validated_data["email"].strip().lower(),
            password=password,
            full_name=validated_data["full_name"],
            phone=validated_data.get("phone", ""),
            role=validated_data["role"],
            hospital=hospital,
        )
        if branches:
            user.branches.set(branches)
        return user