
from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = (
        "product_name",
        "sku",
        "quantity",
        "unit_price",
        "total_price",
    )


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):

    list_display = (
        "order_number",
        "full_name",
        "phone",
        "delivery_method",
        "delivery_fee",
        "delivery_fee_confirmed",
        "total",
        "payment_method",
        "payment_status",
        "status",
        "created_at",
    )

    list_filter = (
        "status",
        "payment_status",
        "payment_method",
        "delivery_method",
        "delivery_fee_confirmed",
        "created_at",
    )

    search_fields = (
        "order_number",
        "full_name",
        "email",
        "phone",
    )

    readonly_fields = (
        "order_number",
        "subtotal",
        "total",
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("Order Information", {
            "fields": (
                "order_number",
                "user",
                "status",
            )
        }),
        ("Customer Information", {
            "fields": (
                "full_name",
                "email",
                "phone",
            )
        }),
        ("Delivery Information", {
            "fields": (
                "delivery_method",
                "county",
                "town",
                "delivery_address",
                "delivery_fee",
                "delivery_fee_confirmed",
            )
        }),
        ("Payment Information", {
            "fields": (
                "payment_method",
                "payment_status",
            )
        }),
        ("Order Amounts", {
            "fields": (
                "subtotal",
                "total",
            )
        }),
        ("Additional Information", {
            "fields": (
                "notes",
                "created_at",
                "updated_at",
            )
        }),
    )

    inlines = [
        OrderItemInline,
    ]

    def save_model(self, request, obj, form, change):
        # Recalculate the order total whenever the delivery fee changes.
        obj.total = obj.subtotal + obj.delivery_fee
        super().save_model(request, obj, form, change)
