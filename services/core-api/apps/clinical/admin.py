from django.contrib import admin
from apps.clinical.models import (
    Appointment,
    DoctorScheduleTemplate,
    Specialist,
    SpecialistType,
    TimeSlot,
    ClinicalKnowledgeChunk,
)


@admin.register(SpecialistType)
class SpecialistTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "hospital", "default_consultation_fee")
    list_filter = ("hospital",)
    search_fields = ("name", "code", "hospital__name")
    list_select_related = ("hospital",)


@admin.register(Specialist)
class SpecialistAdmin(admin.ModelAdmin):
    list_display = ("user", "specialist_type", "hospital", "license_number", "consultation_fee", "is_active")
    list_filter = ("hospital", "specialist_type", "is_active")
    search_fields = ("user__full_name", "user__email", "license_number")
    list_select_related = ("user", "specialist_type", "hospital")
    filter_horizontal = ("branches",)


@admin.register(DoctorScheduleTemplate)
class DoctorScheduleTemplateAdmin(admin.ModelAdmin):
    list_display = ("specialist", "branch", "day_of_week", "start_time", "end_time", "slot_duration_minutes", "is_active")
    list_filter = ("hospital", "branch", "day_of_week", "is_active")
    list_select_related = ("specialist__user", "branch")


@admin.register(TimeSlot)
class TimeSlotAdmin(admin.ModelAdmin):
    list_display = ("specialist", "branch", "start_at", "end_at", "status", "held_until")
    list_filter = ("status", "hospital", "branch")
    search_fields = ("specialist__user__full_name",)
    list_select_related = ("specialist__user", "branch", "hospital")
    raw_id_fields = ("specialist", "branch", "hospital")
    date_hierarchy = "start_at"


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "specialist", "branch", "slot_start", "status", "created_at")
    list_filter = ("status", "hospital", "branch")
    search_fields = ("id", "patient__email", "patient__full_name", "specialist__user__full_name")
    list_select_related = ("patient", "specialist__user", "branch", "slot")
    raw_id_fields = ("patient", "specialist", "slot", "branch", "hospital")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Slot Start", ordering="slot__start_at")
    def slot_start(self, obj: Appointment):
        return obj.slot.start_at


@admin.register(ClinicalKnowledgeChunk)
class ClinicalKnowledgeChunkAdmin(admin.ModelAdmin):
    list_display = ("title", "source_type", "hospital", "specialist_type", "created_at")
    list_filter = ("source_type", "hospital", "specialist_type")
    search_fields = ("title", "content")
    exclude = ("embedding",)