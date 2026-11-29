from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.iam.models import Role
from apps.iam.permissions import HasRole
from apps.iam.serializers import PatientRegistrationSerializer, StaffProvisionSerializer
from apps.iam.tokens import MedCoreTokenObtainPairSerializer


class PatientRegisterView(APIView):
    """Self-service Patient signup returning an immediate RS256 JWT pair."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PatientRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        refresh = MedCoreTokenObtainPairSerializer.get_token(user)
        return Response(
            {
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": user.role,
                },
                "tokens": {
                    "access": str(refresh.access_token),
                    "refresh": str(refresh),
                },
            },
            status=status.HTTP_201_CREATED,
        )


class StaffProvisionView(APIView):
    """Allows Hospital Admins / Branch Managers to onboard Doctors, Receptionists, etc."""

    permission_classes = [IsAuthenticated, HasRole]
    allowed_roles = {Role.HOSPITAL_ADMIN, Role.BRANCH_MANAGER}

    def post(self, request):
        serializer = StaffProvisionSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        staff_user = serializer.save()
        return Response(
            {
                "id": str(staff_user.id),
                "email": staff_user.email,
                "full_name": staff_user.full_name,
                "role": staff_user.role,
                "hospital_id": str(staff_user.hospital_id),
            },
            status=status.HTTP_201_CREATED,
        )