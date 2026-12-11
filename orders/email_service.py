
import logging

import requests

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.core.validators import validate_email
from django.core.exceptions import ValidationError

from .models import EmailNotification


logger = logging.getLogger(__name__)

BREVO_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"
BREVO_TIMEOUT = 20



def send_brevo_email(
    recipient_email,
    subject,
    html_content,
    text_content,
):
    recipient_email = str(recipient_email or "").strip()

    try:
        validate_email(recipient_email)
    except ValidationError:
        raise ValueError(
            f"Invalid recipient email address: {recipient_email!r}"
        )

    api_key = getattr(settings, "BREVO_API_KEY", None)

    if not api_key:
        raise ValueError("BREVO_API_KEY is not configured.")

    sender_email = getattr(
        settings,
        "DEFAULT_FROM_EMAIL",
        "no-reply@anova-technologies.com",
    )

    payload = {
        "sender": {
            "name": "Anova Technologies",
            "email": sender_email,
        },
        "to": [
            {"email": recipient_email}
        ],
        "subject": subject,
        "htmlContent": html_content,
        "textContent": text_content,
    }

    headers = {
        "accept": "application/json",
        "api-key": api_key,
        "content-type": "application/json",
    }

    response = requests.post(
        "https://api.brevo.com/v3/smtp/email",
        headers=headers,
        json=payload,
        timeout=20,
    )

    if not response.ok:
        raise requests.HTTPError(
            f"Brevo API returned HTTP {response.status_code}: "
            f"{response.text[:1500]}",
            response=response,
        )

    return response.json()



def send_notification(
    notification_id,
    subject,
    html_content,
    text_content,
):
    """
    Send an email associated with an EmailNotification record.

    Successful notifications are not sent again.
    Failed attempts are recorded and can be retried.
    """

    try:
        # Lock the notification while sending to prevent
        # simultaneous workers from sending the same email.
        with transaction.atomic():
            notification = (
                EmailNotification.objects
                .select_for_update()
                .get(pk=notification_id)
            )

            if notification.status == "sent":
                logger.info(
                    "Notification %s was already sent.",
                    notification_id,
                )
                return True

            notification.attempts += 1
            notification.save(
                update_fields=["attempts", "updated_at"]
            )

            try:
                send_brevo_email(
                    recipient_email=notification.recipient_email,
                    subject=subject,
                    html_content=html_content,
                    text_content=text_content,
                )

                notification.status = "sent"
                notification.sent_at = timezone.now()
                notification.last_error = ""

                notification.save(
                    update_fields=[
                        "status",
                        "sent_at",
                        "last_error",
                        "updated_at",
                    ]
                )

                logger.info(
                    "Email notification %s sent successfully.",
                    notification_id,
                )

                return True

            except Exception as exc:
                notification.status = "failed"
                notification.last_error = str(exc)[:2000]

                notification.save(
                    update_fields=[
                        "status",
                        "last_error",
                        "updated_at",
                    ]
                )

                logger.exception(
                    "Failed to send email notification %s.",
                    notification_id,
                )

                return False

    except EmailNotification.DoesNotExist:
        logger.error(
            "Email notification %s does not exist.",
            notification_id,
        )
        return False

    except Exception:
        logger.exception(
            "Unexpected error processing notification %s.",
            notification_id,
        )
        return False
