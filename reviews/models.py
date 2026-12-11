
import hashlib

from django.conf import settings
from django.core.validators import (
    MinValueValidator,
    MaxValueValidator,
)
from django.db import models


class Review(models.Model):

    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="reviews",
    )

    # Registered customers can have an account.
    # Guest customers can submit reviews without one.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="product_reviews",
    )

    # The exact purchased item associated with this review.
    order_item = models.OneToOneField(
        "orders.OrderItem",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="review",
    )

    rating = models.PositiveSmallIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(5),
        ]
    )

    title = models.CharField(
        max_length=150,
        blank=True,
    )

    comment = models.TextField(max_length=2000)

    is_approved = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["product", "user"],
                name="unique_review_per_product_user",
            ),
        ]

    @property
    def is_verified_purchase(self):
        return self.order_item_id is not None

    def __str__(self):
        reviewer = (
            self.user.username
            if self.user
            else "Guest customer"
        )

        return f"{self.product} - {self.rating}/5 by {reviewer}"


class ReviewInvitation(models.Model):
    """
    Secure invitation allowing a customer to review
    a product purchased in a delivered order.

    Only the SHA-256 token hash is stored.
    """

    order_item = models.OneToOneField(
        "orders.OrderItem",
        on_delete=models.CASCADE,
        related_name="review_invitation",
    )

    token_hash = models.CharField(
        max_length=64,
        unique=True,
    )

    expires_at = models.DateTimeField()

    used_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    @staticmethod
    def hash_token(token):
        return hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

    @property
    def is_used(self):
        return self.used_at is not None

    def __str__(self):
        return (
            f"Review invitation - "
            f"{self.order_item.product_name}"
        )
