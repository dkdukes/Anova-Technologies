
from django.contrib import admin

from .models import (
    Brand,
    Category,
    Product,
    ProductImage,
    ProductSpecification,
    SpecificationTemplate,
)


@admin.register(SpecificationTemplate)
class SpecificationTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "is_required",
        "sort_order",
    )

    list_filter = (
        "category",
        "is_required",
    )

    search_fields = (
        "name",
        "category__name",
    )

    ordering = (
        "category",
        "sort_order",
    )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "is_active",
        "created_at",
    )

    list_filter = (
        "is_active",
    )

    search_fields = (
        "name",
    )

    prepopulated_fields = {
        "slug": ("name",),
    }


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "is_active",
    )

    list_filter = (
        "is_active",
    )

    search_fields = (
        "name",
    )

    prepopulated_fields = {
        "slug": ("name",),
    }


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


class ProductSpecificationInline(admin.TabularInline):
    model = ProductSpecification
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):

    list_display = (
        "name",
        "brand",
        "category",
        "price",
        "sale_price",
        "stock_quantity",
        "condition",
        "is_featured",
        "status",
    )

    list_filter = (
        "category",
        "brand",
        "condition",
        "is_featured",
        "status",
    )

    search_fields = (
        "name",
        "sku",
        "brand__name",
        "category__name",
    )

    list_editable = (
        "is_featured",
    )

    prepopulated_fields = {
        "slug": ("name",),
    }

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    inlines = [
        ProductImageInline,
        ProductSpecificationInline,
    ]

    fieldsets = (

        (
            "Basic Information",
            {
                "fields": (
                    "name",
                    "slug",
                    "sku",
                    "category",
                    "brand",
                    "condition",
                    "status",
                ),
            },
        ),

        (
            "Featured Product",
            {
                "fields": (
                    "is_featured",
                ),
                "description": (
                    "Enable this option to display "
                    "the product in featured sections."
                ),
            },
        ),

        (
            "Description",
            {
                "fields": (
                    "short_description",
                    "description",
                    "highlights",
                ),
            },
        ),

        (
            "Pricing & Inventory",
            {
                "fields": (
                    "price",
                    "sale_price",
                    "sale_start_date",
                    "sale_end_date",
                    "stock_quantity",
                    "low_stock_threshold",
                    "warranty",
                ),
            },
        ),

        (
            "Delivery Information",
            {
                "fields": (
                    "weight",
                    "package_length",
                    "package_width",
                    "package_height",
                ),
            },
        ),

        (
            "Technical Specifications",
            {
                "fields": (
                    "model",
                    "cpu_cores",
                    "cpu_speed",
                    "display_size",
                    "drive_type",
                    "graphics_type",
                    "storage_capacity",
                    "system_memory",
                    "cpu_manufacturer",
                ),
                "classes": ("collapse",),
            },
        ),

        (
            "Product Classification",
            {
                "fields": (
                    "usage",
                    "courses",
                ),
                "classes": ("collapse",),
            },
        ),

        (
            "System Information",
            {
                "fields": (
                    "created_at",
                    "updated_at",
                ),
                "classes": ("collapse",),
            },
        ),
    )
