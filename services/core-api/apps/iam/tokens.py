from rest_framework_simplejwt.serializers import TokenObtainPairSerializer


class MedCoreTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["email"] = user.email
        token["role"] = user.role
        token["tenant_id"] = str(user.hospital_id) if user.hospital_id else None
        token["branch_ids"] = [str(bid) for bid in user.branches.values_list("id", flat=True)]
        return token
