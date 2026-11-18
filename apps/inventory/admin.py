from django.contrib import admin
from apps.inventory.models import Hostel, Block, Room, Bed, BedOccupancy

@admin.register(Hostel)
class HostelAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "gender_segregation", "institution_id")
    list_filter = ("gender_segregation", "institution_id")
    search_fields = ("name", "code")

@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "hostel", "institution_id")
    list_filter = ("hostel", "institution_id")
    search_fields = ("name", "code", "hostel__name")

@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("room_number", "block", "floor", "category", "capacity", "institution_id")
    list_filter = ("category", "floor", "block__hostel", "institution_id")
    search_fields = ("room_number", "block__name", "block__hostel__code")

@admin.register(Bed)
class BedAdmin(admin.ModelAdmin):
    list_display = ("bed_code", "room", "current_occupant", "institution_id")
    list_filter = ("room__block__hostel", "institution_id")
    search_fields = ("bed_code", "room__room_number")

@admin.register(BedOccupancy)
class BedOccupancyAdmin(admin.ModelAdmin):
    list_display = ("student", "bed", "is_active", "allocated_at", "vacated_at", "institution_id")
    list_filter = ("is_active", "institution_id", "bed__room__block__hostel")
    search_fields = ("student__username", "student__registration_number", "bed__bed_code", "bed__room__room_number")
    readonly_fields = ("allocated_at",)
