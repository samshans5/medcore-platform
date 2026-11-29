from django.contrib import admin
from apps.tenancy.models import Hospital, HospitalBranch


class HospitalBranchInline(admin.TabularInline):
    model = HospitalBranch
    extra = 0
    fields = ("code", "name", "city", "timezone", "is_active")


@admin.register(Hospital)
class HospitalAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "registration_number", "contact_email", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "slug", "registration_number", "contact_email")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [HospitalBranchInline]


@admin.register(HospitalBranch)
class HospitalBranchAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "hospital", "city", "timezone", "is_active")
    list_filter = ("hospital", "city", "is_active")
    search_fields = ("name", "code", "city", "hospital__name")
    list_select_related = ("hospital",)