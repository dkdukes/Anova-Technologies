
import logging

from django.db import transaction
from django.utils.html import format_html, format_html_join

from .models import Order, EmailNotification
from .email_service import send_notification


logger = logging.getLogger(__name__)


def format_money(amount):
    return f"KSh {amount:,.2f}"


def build_purchase_confirmation_email(order):
    """
    Build the HTML and plain-text purchase confirmation.
    """

    items = list(order.items.all())

    item_rows = format_html_join(
        "",
        """
        <tr>
            <td style="padding:12px;border-bottom:1px solid #eee;">
                {}
            </td>
            <td style="padding:12px;border-bottom:1px solid #eee;text-align:center;">
                {}
            </td>
            <td style="padding:12px;border-bottom:1px solid #eee;text-align:right;">
                {}
            </td>
            <td style="padding:12px;border-bottom:1px solid #eee;text-align:right;">
                {}
            </td>
        </tr>
        """,
        (
            (
                item.product_name,
                item.quantity,
                format_money(item.unit_price),
                format_money(item.total_price),
            )
            for item in items
        ),
    )

    delivery_method = (
        order.get_delivery_method_display()
        if order.delivery_method
        else "Not specified"
    )

    subject = (
        f"Payment confirmed - Order {order.order_number} "
        "| Anova Technologies"
    )

    html_content = format_html(
        """
        <!DOCTYPE html>
        <html>
        <body style="margin:0;padding:20px;background:#f4f6f9;
                     font-family:Arial,sans-serif;color:#222;">

            <div style="max-width:650px;margin:auto;background:#fff;
                        border-radius:10px;overflow:hidden;">

                <div style="background:#111827;padding:28px;
                            text-align:center;">
                    <h1 style="color:#fff;margin:0;">
                        Anova <span style="color:#3b82f6;">Technologies</span>
                    </h1>
                    <p style="color:#d1d5db;margin-bottom:0;">
                        Thank you for shopping with us!
                    </p>
                </div>

                <div style="padding:28px;">

                    <h2 style="color:#16a34a;">
                        Payment successful!
                    </h2>

                    <p>Hello {},</p>

                    <p>
                        We have successfully received your payment.
                        Your order is now confirmed.
                    </p>

                    <div style="background:#f3f4f6;padding:16px;
                                border-radius:8px;margin:20px 0;">
                        <p style="margin:5px 0;">
                            <strong>Order number:</strong> {}
                        </p>
                        <p style="margin:5px 0;">
                            <strong>Payment status:</strong> Paid
                        </p>
                    </div>

                    <h3>Order summary</h3>

                    <table style="width:100%;border-collapse:collapse;
                                  font-size:14px;">
                        <thead>
                            <tr style="background:#f3f4f6;">
                                <th style="padding:12px;text-align:left;">
                                    Product
                                </th>
                                <th style="padding:12px;text-align:center;">
                                    Qty
                                </th>
                                <th style="padding:12px;text-align:right;">
                                    Unit price
                                </th>
                                <th style="padding:12px;text-align:right;">
                                    Total
                                </th>
                            </tr>
                        </thead>

                        <tbody>
                            {}
                        </tbody>
                    </table>

                    <div style="margin-top:20px;text-align:right;">
                        <p>
                            Subtotal:
                            <strong>{}</strong>
                        </p>
                        <p>
                            Delivery fee:
                            <strong>{}</strong>
                        </p>
                        <h2 style="color:#2563eb;">
                            Total paid: {}
                        </h2>
                    </div>

                    <hr style="border:none;border-top:1px solid #eee;
                               margin:25px 0;">

                    <h3>Delivery information</h3>

                    <p><strong>Name:</strong> {}</p>
                    <p><strong>Phone:</strong> {}</p>
                    <p><strong>Delivery method:</strong> {}</p>
                    <p><strong>County:</strong> {}</p>
                    <p><strong>Town:</strong> {}</p>
                    <p><strong>Address:</strong> {}</p>

                    <p style="margin-top:25px;">
                        We will keep you updated as your order progresses.
                    </p>

                    <p>
                        Thank you for choosing Anova Technologies.
                    </p>

                </div>

                <div style="background:#111827;color:#d1d5db;
                            padding:20px;text-align:center;font-size:13px;">
                    <p>Anova Technologies</p>
                    <p>Quality technology. Reliable service.</p>
                    <p>
                        Questions?
                        Contact us at
                        <a href="mailto:{}" style="color:#60a5fa;">
                            {}
                        </a>
                    </p>
                </div>

            </div>
        </body>
        </html>
        """,
        order.full_name,
        order.order_number,
        item_rows,
        format_money(order.subtotal),
        format_money(order.delivery_fee),
        format_money(order.total),
        order.full_name,
        order.phone,
        delivery_method,
        order.county,
        order.town,
        order.delivery_address,
        order.email,
        order.email,
    )

    text_lines = [
        "ANOVA TECHNOLOGIES",
        "",
        f"Hello {order.full_name},",
        "",
        "Your payment was successful and your order is confirmed.",
        f"Order number: {order.order_number}",
        "",
        "ORDER SUMMARY",
    ]

    for item in items:
        text_lines.append(
            f"{item.product_name} x {item.quantity} - "
            f"{format_money(item.total_price)}"
        )

    text_lines.extend([
        "",
        f"Subtotal: {format_money(order.subtotal)}",
        f"Delivery fee: {format_money(order.delivery_fee)}",
        f"TOTAL PAID: {format_money(order.total)}",
        "",
        "DELIVERY INFORMATION",
        f"Name: {order.full_name}",
        f"Phone: {order.phone}",
        f"Delivery method: {delivery_method}",
        f"County: {order.county}",
        f"Town: {order.town}",
        f"Address: {order.delivery_address}",
        "",
        "Thank you for shopping with Anova Technologies.",
    ])

    return (
        subject,
        str(html_content),
        "\n".join(text_lines),
    )


def send_purchase_confirmation(order_id):
    """
    Create and send one purchase confirmation notification.

    This function runs after the payment transaction commits.
    """

    try:
        order = (
            Order.objects
            .prefetch_related("items")
            .get(pk=order_id)
        )

        if order.payment_status != "paid":
            logger.warning(
                "Purchase confirmation skipped: order %s is not paid.",
                order.order_number,
            )
            return False

        notification, _ = EmailNotification.objects.get_or_create(
            order=order,
            email_type="purchase_confirmation",
            order_item=None,
            defaults={
                "recipient_email": order.email,
            },
        )

        if notification.status == "sent":
            logger.info(
                "Purchase confirmation already sent for %s.",
                order.order_number,
            )
            return True

        # Use the current order email if it was updated.
        if notification.recipient_email != order.email:
            notification.recipient_email = order.email
            notification.save(
                update_fields=[
                    "recipient_email",
                    "updated_at",
                ]
            )

        subject, html_content, text_content = (
            build_purchase_confirmation_email(order)
        )

        return send_notification(
            notification_id=notification.pk,
            subject=subject,
            html_content=html_content,
            text_content=text_content,
        )

    except Exception:
        logger.exception(
            "Could not process purchase confirmation for order %s.",
            order_id,
        )
        return False


def queue_purchase_confirmation(order_id):
    """
    Schedule purchase confirmation after the current transaction commits.
    """

    transaction.on_commit(
        lambda: send_purchase_confirmation(order_id),
        robust=True,
    )
