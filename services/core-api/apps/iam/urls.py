from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from apps.iam.tokens import MedCoreTokenObtainPairSerializer
from apps.iam.views import PatientRegisterView, StaffProvisionView
from rest_framework_simplejwt.views import TokenObtainPairView


class MedCoreTokenObtainPairView(TokenObtainPairView):
    serializer_class = MedCoreTokenObtainPairSerializer


urlpatterns = [
    path("register/patient/", PatientRegisterView.as_view(), name="patient-register"),
    path("staff/", StaffProvisionView.as_view(), name="staff-provision"),
    path("token/", MedCoreTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
]