import hashlib
import hmac
import json
import logging
import os
import uuid
from decimal import Decimal

import requests

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.models import Order
from products.models import Product
from .models import Payment


logger = logging.getLogger(__name__)
PAYSTACK_BASE_URL = "https://api.paystack.co"


def get_paystack_secret():
    return (
        getattr(settings, "PAYSTACK_SECRET_KEY", None)
        or os.environ.get("PAYSTACK_SECRET_KEY")
    )


def get_currency():
    return (
        getattr(settings, "PAYSTACK_CURRENCY", "KES")
        or "KES"
    ).upper()


def get_callback_url():
    return (
        getattr(settings, "PAYSTACK_CALLBACK_URL", None)
        or os.environ.get("PAYSTACK_CALLBACK_URL")
    )


def verify_with_paystack(reference):
    """Verify a transaction directly with Paystack, never from browser data."""
    secret_key = get_paystack_secret()
    if not secret_key:
        return None, "Paystack secret key is not configured."

    try:
        response = requests.get(
            f"{PAYSTACK_BASE_URL}/transaction/verify/{reference}",
            headers={
                "Authorization": f"Bearer {secret_key}",
                "Content-Type": "application/json",
            },
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()
    except requests.RequestException:
        logger.exception("Could not contact Paystack to verify reference %s", reference)
        return None, "Unable to contact Paystack. Please try again."
    except ValueError:
        logger.exception("Paystack returned invalid JSON while verifying %s", reference)
        return None, "Paystack returned an invalid response."

    if not result.get("status"):
        return None, result.get("message") or "Paystack verification was unsuccessful."

    data = result.get("data")
    if not isinstance(data, dict):
        return None, "Paystack returned incomplete transaction details."

    return data, None


def mark_payment_successful(payment, verified_data):
    """Mark a verified transaction paid and decrement stock exactly once."""
    with transaction.atomic():
        payment = (
            Payment.objects.select_for_update()
            .select_related("order")
            .get(pk=payment.pk)
        )
        order = Order.objects.select_for_update().get(pk=payment.order_id)

        if payment.is_verified:
            return order

        expected_amount = int(
            (payment.amount * 100).quantize(Decimal("1"))
        )
        actual_amount = verified_data.get("amount")

        try:
            actual_amount = int(actual_amount)
        except (TypeError, ValueError):
            raise ValueError("Paystack returned an invalid payment amount.")

        if (
            verified_data.get("status") != "success"
            or verified_data.get("reference") != payment.paystack_reference
            or actual_amount != expected_amount
            or str(verified_data.get("currency", "")).upper() != get_currency()
        ):
            raise ValueError(
                "Paystack transaction details do not match this order."
            )

        if order.payment_status == "paid":
            payment.is_verified = True
            payment.result_code = "success"
            payment.result_description = "Payment already recorded for this order."
            payment.save(update_fields=[
                "is_verified", "result_code", "result_description", "updated_at"
            ])
            return order

        # Lock the payment row and use is_verified as the idempotency guard.
        payment.is_verified = True
        payment.result_code = "success"
        payment.result_description = (
            verified_data.get("gateway_response") or "Payment successful."
        )
        payment.save(update_fields=[
            "is_verified", "result_code", "result_description", "updated_at"
        ])

        order.payment_method = "paystack"
        order.payment_status = "paid"
        order.save(update_fields=[
            "payment_method", "payment_status", "updated_at"
        ])

        # Decrement each product once. A shortage is recorded for staff review;
        # it must not cause a confirmed Paystack payment to be silently discarded.
        inventory_warnings = []
        for item in order.items.all():
            updated = Product.objects.filter(
                pk=item.product_id,
                stock_quantity__gte=item.quantity,
            ).update(
                stock_quantity=F("stock_quantity") - item.quantity
            )
            if updated == 0:
                inventory_warnings.append(
                    f"Inventory warning: insufficient stock for {item.product_name} "
                    f"(requested {item.quantity}) after successful payment."
                )

        if inventory_warnings:
            existing_notes = (order.notes or "").strip()
            warning_text = "\n".join(inventory_warnings)
            order.notes = "\n".join(
                part for part in (existing_notes, warning_text) if part
            )
            order.save(update_fields=["notes", "updated_at"])
            logger.error(
                "Inventory shortage after successful payment for order %s: %s",
                order.order_number,
                warning_text,
            )

        return order


class PaystackInitializeView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        order_id = request.data.get("order_id")
        payment_token = request.data.get("payment_token")

        if not order_id or not payment_token:
            return Response(
                {"error": "Order ID and payment authorization token are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        secret_key = get_paystack_secret()
        if not secret_key:
            return Response(
                {"error": "Paystack is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            order = Order.objects.get(pk=order_id)
        except (Order.DoesNotExist, ValueError, TypeError):
            return Response(
                {"error": "Order not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if order.payment_status == "paid":
            return Response(
                {"error": "This order has already been paid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not order.payment_token_hash:
            return Response(
                {"error": "This order cannot be authorized for online payment. Please create a new order."},
                status=status.HTTP_403_FORBIDDEN,
            )

        supplied_hash = hashlib.sha256(
            str(payment_token).encode("utf-8")
        ).hexdigest()
        if not hmac.compare_digest(order.payment_token_hash, supplied_hash):
            return Response(
                {"error": "Invalid payment authorization for this order."},
                status=status.HTTP_403_FORBIDDEN,
            )

        amount = order.total
        if amount <= 0:
            return Response(
                {"error": "Order amount must be greater than zero."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        reference = f"ANV-{uuid.uuid4().hex}"
        amount_in_subunits = int(
            (amount * 100).quantize(Decimal("1"))
        )

        payload = {
            "email": order.email,
            "amount": amount_in_subunits,
            "currency": get_currency(),
            "reference": reference,
            "metadata": {
                "order_id": order.id,
                "order_number": order.order_number,
            },
        }
        callback_url = get_callback_url()
        if callback_url:
            payload["callback_url"] = callback_url

        try:
            response = requests.post(
                f"{PAYSTACK_BASE_URL}/transaction/initialize",
                json=payload,
                headers={
                    "Authorization": f"Bearer {secret_key}",
                    "Content-Type": "application/json",
                },
                timeout=30,
            )
            response.raise_for_status()
            result = response.json()
        except requests.RequestException:
            logger.exception("Paystack initialization failed for order %s", order.order_number)
            return Response(
                {"error": "Unable to initialize Paystack payment. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except ValueError:
            logger.exception("Paystack returned invalid initialization JSON for order %s", order.order_number)
            return Response(
                {"error": "Paystack returned an invalid response."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if not result.get("status"):
            return Response(
                {"error": result.get("message") or "Payment initialization failed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = result.get("data") or {}
        authorization_url = data.get("authorization_url")
        returned_reference = data.get("reference")
        if not authorization_url or not returned_reference:
            logger.error("Paystack initialization response missing URL/reference for order %s", order.order_number)
            return Response(
                {"error": "Paystack did not return a valid payment link."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        # Payment is OneToOne with Order. A retry may replace an earlier
        # unverified reference; verification always uses the currently stored ref.
        with transaction.atomic():
            payment, _ = Payment.objects.update_or_create(
                order=order,
                defaults={
                    "amount": amount,
                    "payment_method": "paystack",
                    "paystack_reference": returned_reference,
                    "is_verified": False,
                    "result_code": None,
                    "result_description": None,
                },
            )
            order.payment_method = "paystack"
            order.save(update_fields=["payment_method", "updated_at"])

        return Response(
            {
                "success": True,
                "authorization_url": authorization_url,
                "access_code": data.get("access_code"),
                "reference": payment.paystack_reference,
                "order_number": order.order_number,
            },
            status=status.HTTP_200_OK,
        )


class PaystackVerifyView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, reference):
        try:
            payment = Payment.objects.select_related("order").get(
                paystack_reference=reference
            )
        except Payment.DoesNotExist:
            return Response(
                {"error": "Payment reference not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if payment.is_verified:
            return Response({
                "success": True,
                "message": "Payment already verified.",
                "order_number": payment.order.order_number,
                "payment_status": payment.order.payment_status,
            })

        verified_data, error = verify_with_paystack(reference)
        if error:
            return Response(
                {"error": error},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if verified_data.get("reference") != reference:
            return Response(
                {"error": "Transaction reference mismatch."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if verified_data.get("status") != "success":
            return Response(
                {
                    "success": False,
                    "message": "Payment has not been completed.",
                    "payment_status": verified_data.get("status") or "pending",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            order = mark_payment_successful(payment, verified_data)
        except ValueError as error:
            logger.warning("Paystack verification mismatch for %s: %s", reference, error)
            return Response(
                {"error": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({
            "success": True,
            "message": "Payment verified successfully.",
            "order_number": order.order_number,
            "payment_status": order.payment_status,
        })


@method_decorator(csrf_exempt, name="dispatch")
class PaystackWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw_body = request.body
        signature = request.headers.get("X-Paystack-Signature")
        secret_key = get_paystack_secret()

        if not secret_key or not signature:
            return JsonResponse({"error": "Missing Paystack signature."}, status=401)

        # Paystack signs the raw request body with HMAC SHA-512 using the
        # Paystack secret key. Verify before parsing or trusting the payload.
        expected_signature = hmac.new(
            secret_key.encode("utf-8"),
            raw_body,
            hashlib.sha512,
        ).hexdigest()
        if not hmac.compare_digest(expected_signature, signature):
            return JsonResponse({"error": "Invalid Paystack signature."}, status=401)

        try:
            event = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"error": "Invalid webhook payload."}, status=400)

        if event.get("event") != "charge.success":
            return JsonResponse({"received": True}, status=200)

        data = event.get("data") or {}
        reference = data.get("reference")
        if not reference:
            return JsonResponse({"error": "Webhook reference is missing."}, status=400)

        try:
            payment = Payment.objects.get(paystack_reference=reference)
        except Payment.DoesNotExist:
            # Acknowledge unknown references to avoid endless webhook retries.
            logger.warning("Received Paystack success webhook for unknown reference %s", reference)
            return JsonResponse({"received": True}, status=200)

        verified_data, error = verify_with_paystack(reference)
        if error:
            logger.error("Could not verify webhook payment %s: %s", reference, error)
            return JsonResponse({"error": "Could not verify Paystack transaction."}, status=503)

        try:
            mark_payment_successful(payment, verified_data)
        except ValueError as error:
            logger.error("Rejected Paystack webhook for %s: %s", reference, error)
            return JsonResponse({"error": str(error)}, status=400)

        return JsonResponse({"received": True}, status=200)
