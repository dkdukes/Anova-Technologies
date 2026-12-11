
import logging
import secrets

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.html import format_html

from orders.models import Order, EmailNotification
from orders.email_service import send_notification

from .models import ReviewInvitation


logger = logging.getLogger(__name__)

INVITATION_EXPIRY_DAYS = 30


def build_review_invitation_email(order, order_item, review_url):
    """
    Build the HTML and plain-text review invitation email.
    """

    product_name = order_item.product_name
    order_number = order.order_number

    subject = (
        f"How was your {product_name}? "
        f"Share your experience | Anova Technologies"
    )

    html_content = format_html(
        """
        <div style="
            max-width: 600px;
            margin: auto;
            font-family: Arial, sans-serif;
            color: #333;
            line-height: 1.6;
        ">
            <div style="
                background: #111827;
                padding: 25px;
                text-align: center;
            ">
                <h1 style="color: white; margin: 0;">
                    Anova Technologies
                </h1>
            </div>

            <div style="padding: 30px 20px;">
                <h2>How was your purchase?</h2>

                <p>Hello {customer},</p>

                <p>
                    Your order <strong>{order_number}</strong>
                    has been delivered successfully.
                </p>

                <p>
                    We'd love to hear what you think about
                    your purchase:
                </p>

                <div style="
                    background: #f3f4f6;
                    padding: 18px;
                    border-radius: 8px;
                    margin: 20px 0;
                ">
                    <h3 style="margin: 0;">
                        {product_name}
                    </h3>
                </div>

                <p>
                    Your feedback helps other customers make
                    informed purchasing decisions and helps
                    us improve our services.
                </p>

                <div style="text-align: center; margin: 30px 0;">
                    <a href="{review_url}" style="
                        display: inline-block;
                        background: #2563eb;
                        color: white;
                        padding: 14px 28px;
                        text-decoration: none;
                        border-radius: 6px;
                        font-weight: bold;
                    ">
                        Write a Product Review
                    </a>
                </div>

                <p>
                    You can submit your review without creating
                    an account.
                </p>

                <p style="font-size: 13px; color: #666;">
                    This invitation expires in
                    {expiry_days} days.
                </p>

                <p>
                    Thank you for shopping with Anova Technologies!
                </p>
            </div>

            <div style="
                background: #f3f4f6;
                padding: 18px;
                text-align: center;
                font-size: 12px;
                color: #666;
            ">
                Anova Technologies
            </div>
        </div>
        """,
        customer=order.full_name,
        order_number=order_number,
        product_name=product_name,
        review_url=review_url,
        expiry_days=INVITATION_EXPIRY_DAYS,
    )

    text_content = f"""
Hello {order.full_name},

Your order {order_number} has been delivered successfully.

We'd love to hear what you think about your purchase:

Product: {product_name}

Write your review here:
{review_url}

You can submit your review without creating an account.

This invitation expires in {INVITATION_EXPIRY_DAYS} days.

Thank you for shopping with Anova Technologies!
"""

    return subject, html_content, text_content


def create_or_refresh_invitation(order_item, notification):
    """
    Generate a new secure token for an invitation that
    has not yet been successfully emailed.

    Only the token hash is stored in the database.
    """

    raw_token = secrets.token_urlsafe(32)

    token_hash = ReviewInvitation.hash_token(raw_token)

    expires_at = timezone.now() + timedelta(
        days=INVITATION_EXPIRY_DAYS
    )

    with transaction.atomic():

        invitation, created = (
            ReviewInvitation.objects.get_or_create(
                order_item=order_item,
                defaults={
                    "token_hash": token_hash,
                    "expires_at": expires_at,
                },
            )
        )

        if not created:

            if invitation.used_at is not None:
                return None, None

            invitation.token_hash = token_hash
            invitation.expires_at = expires_at

            invitation.save(
                update_fields=[
                    "token_hash",
                    "expires_at",
                    "updated_at",
                ]
            )

    return invitation, raw_token


def send_review_invitation(order, order_item):
    """
    Create and send one review invitation for an order item.
    """

    notification, _ = EmailNotification.objects.get_or_create(
        order=order,
        order_item=order_item,
        email_type="review_invitation",
        defaults={
            "recipient_email": order.email,
        },
    )

    if notification.status == "sent":
        return True

    if not order.email:
        logger.error(
            "Review invitation skipped: order %s has no email.",
            order.order_number,
        )
        return False

    notification.recipient_email = order.email
    notification.save(update_fields=["recipient_email"])

    invitation, raw_token = create_or_refresh_invitation(
        order_item,
        notification,
    )

    if invitation is None:
        return False

    frontend_url = getattr(
        settings,
        "FRONTEND_URL",
        "https://anova-technologies.com",
    ).rstrip("/")

    review_url = (
        f"{frontend_url}/review-invitation/{raw_token}"
    )

    subject, html_content, text_content = (
        build_review_invitation_email(
            order,
            order_item,
            review_url,
        )
    )

    return send_notification(
        notification.id,
        subject,
        html_content,
        text_content,
    )


def queue_review_invitations(order_id):
    """
    Send review invitations for every purchased product
    after an order has been delivered and paid.

    Safe to call more than once because sent notifications
    are not sent again.
    """

    try:
        order = (
            Order.objects
            .prefetch_related("items")
            .get(id=order_id)
        )

    except Order.DoesNotExist:
        logger.error(
            "Review invitations skipped: order %s does not exist.",
            order_id,
        )
        return

    if order.status != "delivered":
        logger.warning(
            "Review invitations skipped: order %s is not delivered.",
            order.order_number,
        )
        return

    if order.payment_status != "paid":
        logger.warning(
            "Review invitations skipped: order %s is not paid.",
            order.order_number,
        )
        return

    for order_item in order.items.all():

        try:
            send_review_invitation(
                order,
                order_item,
            )

        except Exception:
            logger.exception(
                "Failed to process review invitation for "
                "order %s, item %s.",
                order.order_number,
                order_item.id,
            )
