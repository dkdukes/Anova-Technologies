
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from rest_framework import generics, permissions, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from products.models import Product
from orders.models import OrderItem
from .models import Review
from .serializers import ReviewSerializer
from django.utils import timezone
from .models import Review, ReviewInvitation


def customer_can_review(user, product):
    """
    A customer can review a product only if it appears
    in one of their delivered orders.
    """
    return OrderItem.objects.filter(
        order__user=user,
        order__status="delivered",
        product=product,
    ).exists()


class ProductReviewListView(generics.ListAPIView):
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        return Review.objects.filter(
            product__slug=self.kwargs["slug"],
            is_approved=True,
        ).select_related("user", "product")


class ProductReviewCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, slug):
        product = get_object_or_404(
            Product,
            slug=slug,
        )

        # Verify that the customer purchased and received the product.
        if not customer_can_review(request.user, product):
            return Response(
                {
                    "detail": (
                        "You can review this product only after "
                        "purchasing and receiving it."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                review = Review.objects.create(
                    product=product,
                    user=request.user,
                    rating=serializer.validated_data["rating"],
                    title=serializer.validated_data.get("title", ""),
                    comment=serializer.validated_data["comment"],
                    is_approved=False,
                )

        except IntegrityError:
            raise ValidationError({
                "detail": (
                    "You have already reviewed this product. "
                    "Update your existing review instead."
                )
            })

        return Response(
            {
                "message": (
                    "Your review has been submitted for approval."
                ),
                "review": ReviewSerializer(review).data,
            },
            status=status.HTTP_201_CREATED,
        )


class ProductReviewEligibilityView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, slug):
        product = get_object_or_404(
            Product,
            slug=slug,
        )

        can_review = customer_can_review(
            request.user,
            product,
        )

        has_review = Review.objects.filter(
            product=product,
            user=request.user,
        ).exists()

        return Response({
            "can_review": can_review,
            "has_review": has_review,
        })



class ReviewInvitationView(APIView):
    """
    Public endpoint for validating a review invitation
    and retrieving the purchased product.
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request, token):
        token_hash = ReviewInvitation.hash_token(token)

        invitation = get_object_or_404(
            ReviewInvitation.objects.select_related(
                "order_item__product",
                "order_item__order",
            ),
            token_hash=token_hash,
        )

        order = invitation.order_item.order
        product = invitation.order_item.product

        if invitation.is_used:
            return Response(
                {"detail": "This review invitation has already been used."},
                status=status.HTTP_410_GONE,
            )

        if invitation.expires_at <= timezone.now():
            return Response(
                {"detail": "This review invitation has expired."},
                status=status.HTTP_410_GONE,
            )

        if order.status != "delivered" or order.payment_status != "paid":
            return Response(
                {"detail": "This order is not eligible for review."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response({
            "valid": True,
            "order_number": order.order_number,
            "product": {
                "id": product.id,
                "name": invitation.order_item.product_name,
                "slug": product.slug,
            },
        })


class ReviewInvitationSubmitView(APIView):
    """
    Submit a verified product review using an invitation token.
    Customers do not need to authenticate.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, token):
        token_hash = ReviewInvitation.hash_token(token)

        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            with transaction.atomic():

                invitation = get_object_or_404(
                    ReviewInvitation.objects.select_for_update().select_related(
                        "order_item__product",
                        "order_item__order",
                    ),
                    token_hash=token_hash,
                )

                order_item = invitation.order_item
                order = order_item.order

                if invitation.is_used:
                    return Response(
                        {
                            "detail": (
                                "This review invitation has already been used."
                            )
                        },
                        status=status.HTTP_410_GONE,
                    )

                if invitation.expires_at <= timezone.now():
                    return Response(
                        {"detail": "This review invitation has expired."},
                        status=status.HTTP_410_GONE,
                    )

                if (
                    order.status != "delivered"
                    or order.payment_status != "paid"
                ):
                    return Response(
                        {
                            "detail": (
                                "This order is not eligible for review."
                            )
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )

                # Associate the review with the account that
                # originally placed the order, if applicable.
                review_user = None

                if (
                    request.user.is_authenticated
                    and order.user_id == request.user.id
                ):
                    review_user = request.user

                review = Review.objects.create(
                    product=order_item.product,
                    order_item=order_item,
                    user=review_user,
                    rating=serializer.validated_data["rating"],
                    title=serializer.validated_data.get("title", ""),
                    comment=serializer.validated_data["comment"],
                    is_approved=False,
                )

                invitation.used_at = timezone.now()
                invitation.save(update_fields=["used_at", "updated_at"])

        except IntegrityError:
            return Response(
                {
                    "detail": (
                        "A review already exists for this product "
                        "under this customer account."
                    )
                },
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            {
                "message": (
                    "Your review has been submitted for approval. "
                    "Thank you for your feedback!"
                ),
                "review": ReviewSerializer(review).data,
            },
            status=status.HTTP_201_CREATED,
        )
