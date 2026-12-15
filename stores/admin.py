from django.contrib import admin
from .models import Store, Membership

class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0

@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "currency", "is_active", "created_at")
    search_fields = ("name", "slug", "contact_email")
    inlines = [MembershipInline]

admin.site.register(Membership)
