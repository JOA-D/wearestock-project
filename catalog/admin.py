from django.contrib import admin
from .models import Category, Product, ProductImage, ProductVariant

class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1

class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "store", "category", "base_price", "is_active")
    list_filter = ("store", "is_active", "is_featured")
    search_fields = ("name", "description", "variants__sku")
    inlines = [ProductImageInline, ProductVariantInline]

admin.site.register(Category)
