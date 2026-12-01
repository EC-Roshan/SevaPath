import re
import datetime
from typing import Optional, Dict, Any, Tuple
from sqlalchemy.orm import Session

import config
from models import SMSDeliveryLog, User


def normalize_e164_phone(raw_phone: Optional[str], country_code: str = "+91") -> Optional[str]:
    """
    Normalize a phone number to E.164 format (e.g., +919876543210).
    Returns None if the input cannot form a valid E.164 number.
    """
    if not raw_phone:
        return None
    cleaned = re.sub(r"[\s\-\(\)]", "", str(raw_phone).strip())
    if cleaned.startswith("+"):
        digits = cleaned[1:]
        if re.fullmatch(r"\d{8,15}", digits):
            return f"+{digits}"
        return None

    # Strip leading zeros
    digits = re.sub(r"\D", "", cleaned).lstrip("0")
    cc = re.sub(r"[^\d+]", "", country_code or "+91")
    if not cc.startswith("+"):
        cc = f"+{cc}"
    candidate = f"{cc}{digits}"
    if re.fullmatch(r"\+\d{8,15}", candidate):
        return candidate
    return None


def mask_phone_number(phone: Optional[str]) -> str:
    if not phone:
        return "N/A"
    s = str(phone)
    if len(s) <= 4:
        return "****"
    return f"{s[:3]}****{s[-4:]}"


def _twilio_configured() -> bool:
    has_creds = bool(config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN)
    has_sender = bool(config.TWILIO_PHONE_NUMBER or config.TWILIO_MESSAGING_SERVICE_SID)
    return has_creds and has_sender


def dispatch_sms(
    db: Session,
    recipient_user: Optional[User],
    raw_phone: Optional[str],
    country_code: str,
    sms_consent: bool,
    event_type: str,
    message_body: str,
    notification_id: Optional[int] = None,
    preference_key: Optional[str] = None,
    sms_preferences: Optional[Dict[str, Any]] = None,
) -> SMSDeliveryLog:
    """
    Dispatches an SMS in either 'demo' mode (simulated, default) or 'live' Twilio mode.
    Never raises exceptions to the caller so business operations are preserved even if SMS fails.
    """
    normalized_phone = normalize_e164_phone(raw_phone, country_code)
    masked = mask_phone_number(normalized_phone or raw_phone)
    mode = "live" if (config.SMS_ENABLED and config.SMS_MODE == "live") else "demo"

    # Preference check
    if preference_key and isinstance(sms_preferences, dict):
        if sms_preferences.get(preference_key) is False:
            log = SMSDeliveryLog(
                recipient_user_id=recipient_user.id if recipient_user else None,
                notification_id=notification_id,
                event_type=event_type,
                masked_phone=masked,
                message_body=message_body,
                delivery_mode=mode,
                provider=config.SMS_PROVIDER,
                delivery_status="skipped",
                error_description=f"Recipient opted out of '{preference_key}' SMS notifications.",
            )
            db.add(log)
            db.flush()
            return log

    # Demo mode (default) -> simulate without external API calls
    if mode == "demo":
        log = SMSDeliveryLog(
            recipient_user_id=recipient_user.id if recipient_user else None,
            notification_id=notification_id,
            event_type=event_type,
            masked_phone=masked,
            message_body=message_body,
            delivery_mode="demo",
            provider=config.SMS_PROVIDER,
            provider_message_id=f"DEMO-{datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
            delivery_status="simulated",
            attempt_count=1,
            error_description=None if normalized_phone else "Simulated in demo mode (no valid E.164 phone).",
        )
        db.add(log)
        db.flush()
        return log

    # Live mode checks
    if not sms_consent:
        status_reason = "Recipient has not granted SMS consent."
    elif not normalized_phone:
        status_reason = "Recipient phone number is missing or invalid E.164 format."
    elif not _twilio_configured():
        status_reason = "Twilio credentials or sender number/Messaging Service SID not configured."
    elif config.SMS_ALLOWED_RECIPIENTS and normalized_phone not in config.SMS_ALLOWED_RECIPIENTS:
        status_reason = "Recipient not in SMS_ALLOWED_RECIPIENTS allowlist for prototype testing."
    else:
        status_reason = None

    if status_reason:
        log = SMSDeliveryLog(
            recipient_user_id=recipient_user.id if recipient_user else None,
            notification_id=notification_id,
            event_type=event_type,
            masked_phone=masked,
            message_body=message_body,
            delivery_mode="live",
            provider=config.SMS_PROVIDER,
            delivery_status="skipped",
            attempt_count=0,
            error_description=status_reason,
        )
        db.add(log)
        db.flush()
        return log

    # Live Twilio API invocation
    try:
        from twilio.rest import Client as TwilioClient

        client = TwilioClient(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
        create_kwargs: Dict[str, Any] = {
            "to": normalized_phone,
            "body": message_body,
        }
        if config.TWILIO_MESSAGING_SERVICE_SID:
            create_kwargs["messaging_service_sid"] = config.TWILIO_MESSAGING_SERVICE_SID
        else:
            create_kwargs["from_"] = config.TWILIO_PHONE_NUMBER

        msg = client.messages.create(**create_kwargs)
        log = SMSDeliveryLog(
            recipient_user_id=recipient_user.id if recipient_user else None,
            notification_id=notification_id,
            event_type=event_type,
            masked_phone=masked,
            message_body=message_body,
            delivery_mode="live",
            provider="twilio",
            provider_message_id=getattr(msg, "sid", None),
            delivery_status="provider_accepted",
            attempt_count=1,
        )
    except Exception as exc:
        log = SMSDeliveryLog(
            recipient_user_id=recipient_user.id if recipient_user else None,
            notification_id=notification_id,
            event_type=event_type,
            masked_phone=masked,
            message_body=message_body,
            delivery_mode="live",
            provider="twilio",
            delivery_status="failed",
            attempt_count=1,
            error_description=str(exc)[:500],
        )

    db.add(log)
    db.flush()
    return log
