from django.conf import settings
from django.db import models
from django.db.models import Q

from products.models import Product


class Order(models.Model):

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("confirmed", "Confirmed"),
        ("processing", "Processing"),
        ("shipped", "Shipped"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("pending", "Pending"),
        ("paid", "Paid"),
        ("failed", "Failed"),
        ("refunded", "Refunded"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("paystack", "Paystack"),
        ("mpesa", "M-Pesa"),
        ("card", "Card"),
        ("cod", "Cash on Delivery"),
    ]

    DELIVERY_METHOD_CHOICES = [
        ("own_delivery", "I'll arrange my own delivery (Uber, Bolt or own delivery)"),
        ("pickup_mtaani", "Pickup Mtaani"),
        ("matatu_courier", "Matatu / Courier Services"),
        ("rider_nairobi_cbd", "Rider – Nairobi CBD"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )

    order_number = models.CharField(
        max_length=30,
        unique=True,
        editable=False,
    )

    # Customer information
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=30)

    # Delivery information
    delivery_method = models.CharField(
        max_length=30,
        choices=DELIVERY_METHOD_CHOICES,
        blank=True,
        default="",
    )
    county = models.CharField(max_length=100)
    town = models.CharField(max_length=100)
    delivery_address = models.TextField()
    delivery_fee_confirmed = models.BooleanField(default=False)

    # Payment
    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        default="paystack",
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS_CHOICES,
        default="pending",
    )

    # Store only a SHA-256 hash of the one-time checkout authorization token.
    # The raw token is returned to the customer once when the order is created.
    payment_token_hash = models.CharField(
        max_length=64,
        blank=True,
        default="",
    )

    # Order status
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )

    # Money
    subtotal = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    delivery_fee = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )
    total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0,
    )

    notes = models.TextField(blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.order_number

    def save(self, *args, **kwargs):
        if not self.order_number:
            last_order = Order.objects.order_by("-id").first()
            number = last_order.id + 1 if last_order else 1
            self.order_number = f"ANV-{number:06d}"

        super().save(*args, **kwargs)


class OrderItem(models.Model):

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    product_name = models.CharField(max_length=255)
    sku = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    total_price = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.product_name} × {self.quantity}"



class EmailNotification(models.Model):
    """
    Tracks transactional emails sent to customers.

    Supports purchase confirmations and product review invitations.
    """

    EMAIL_TYPE_CHOICES = [
        ("purchase_confirmation", "Purchase Confirmation"),
        ("review_invitation", "Review Invitation"),
    ]

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("sent", "Sent"),
        ("failed", "Failed"),
    ]

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="email_notifications",
    )

    order_item = models.ForeignKey(
        OrderItem,
        on_delete=models.CASCADE,
        related_name="email_notifications",
        blank=True,
        null=True,
    )

    email_type = models.CharField(
        max_length=30,
        choices=EMAIL_TYPE_CHOICES,
    )

    recipient_email = models.EmailField()

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="pending",
    )

    attempts = models.PositiveIntegerField(default=0)

    last_error = models.TextField(blank=True, default="")

    sent_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["order", "email_type"],
                condition=Q(order_item__isnull=True),
                name="unique_order_email_notification",
            ),
            models.UniqueConstraint(
                fields=["order_item", "email_type"],
                condition=Q(order_item__isnull=False),
                name="unique_item_email_notification",
            ),
        ]

    def __str__(self):
        return (
            f"{self.order.order_number} - "
            f"{self.email_type} - {self.status}"
        )
