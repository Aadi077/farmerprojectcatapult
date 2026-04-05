import logging
import smtplib
from email.mime.text import MIMEText
from typing import Any

from celery import Celery

from config import settings

logger = logging.getLogger(__name__)

celery_app = Celery(
    "animal_ids",
    broker=settings.CELERY_BROKER_URL,
)
celery_app.conf.task_always_eager = settings.CELERY_TASK_ALWAYS_EAGER
celery_app.conf.task_eager_propagates = False


@celery_app.task
def send_webhook_notification(payload: dict[str, Any]) -> None:
    url = settings.WEBHOOK_URL
    if not url:
        logger.info("WEBHOOK_URL not set; skip webhook for alert %s", payload.get("event_id"))
        return
    try:
        import httpx

        with httpx.Client(timeout=15.0) as client:
            r = client.post(url, json=payload)
            r.raise_for_status()
    except Exception as e:
        logger.warning("webhook notification failed: %s", e)


@celery_app.task
def send_email_notification(payload: dict[str, Any]) -> None:
    if not (
        settings.SMTP_HOST
        and settings.ALERT_EMAIL_TO
        and settings.SMTP_USER
        and settings.SMTP_PASSWORD
    ):
        logger.info("SMTP not fully configured; skip email for alert %s", payload.get("event_id"))
        return
    try:
        body = (
            f"Animal IDS alert\n"
            f"Camera: {payload.get('camera_name')}\n"
            f"Species: {payload.get('species')}\n"
            f"Confidence: {payload.get('confidence')}\n"
        )
        msg = MIMEText(body)
        msg["Subject"] = f"Animal IDS: {payload.get('species')} at {payload.get('camera_name')}"
        msg["From"] = settings.SMTP_USER
        msg["To"] = settings.ALERT_EMAIL_TO
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as smtp:
            smtp.starttls()
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
    except Exception as e:
        logger.warning("email notification failed: %s", e)


@celery_app.task
def send_sms_notification(payload: dict[str, Any]) -> None:
    if not (
        settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
        and settings.TWILIO_FROM_NUMBER
        and settings.ALERT_SMS_TO
    ):
        logger.info("Twilio not configured; skip SMS for alert %s", payload.get("event_id"))
        return
    try:
        from urllib.parse import urlencode

        import httpx

        auth = (settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.TWILIO_ACCOUNT_SID}/Messages.json"
        text = (
            f"Animal IDS: {payload.get('species')} "
            f"({payload.get('confidence'):.0%}) at {payload.get('camera_name')}"
        )
        data = urlencode(
            {
                "To": settings.ALERT_SMS_TO,
                "From": settings.TWILIO_FROM_NUMBER,
                "Body": text,
            }
        )
        with httpx.Client(auth=auth, timeout=20.0) as client:
            r = client.post(
                url,
                content=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if r.status_code >= 400:
                logger.warning("twilio error %s: %s", r.status_code, r.text)
    except Exception as e:
        logger.warning("sms notification failed: %s", e)
