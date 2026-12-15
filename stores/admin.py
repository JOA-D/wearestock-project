from django.contrib import admin
from .models import Store, Membership


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "currency", "shipping_fee", "is_active", "created_at")
    list_filter = ("is_active", "currency")
    search_fields = ("name", "slug", "contact_email")
    inlines = [MembershipInline]


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("store", "user", "role", "created_at")
    list_filter = ("store", "role")
    search_fields = ("store__name", "user__email", "user__username")
