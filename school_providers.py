import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote, urlsplit

import requests

from school_admin import InputError


def available():
    return {
        "paystack": bool(os.environ.get("PAYSTACK_SECRET_KEY")),
        "email": all(os.environ.get(key) for key in ("SMTP_HOST", "SMTP_FROM")),
        "sms": all(os.environ.get(key) for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM")),
    }


def paystack_request(method, resource, **kwargs):
    key = os.environ.get("PAYSTACK_SECRET_KEY")
    if not key:
        raise InputError("This school has not configured Paystack.")
    try:
        response = requests.request(
            method, f"https://api.paystack.co/{resource}",
            headers={"Authorization": f"Bearer {key}"}, timeout=12, allow_redirects=False, **kwargs,
        )
        response.raise_for_status()
        body = response.json()
        if response.is_redirect or body.get("status") is not True or not isinstance(body.get("data"), dict):
            raise ValueError
        return body["data"]
    except (requests.RequestException, ValueError, AttributeError):
        raise InputError("Paystack could not complete that request. Try again from the portal.") from None


def open_checkout(reference, amount, email, callback):
    payment = paystack_request("POST", "transaction/initialize", json={
        "reference": reference, "email": email, "amount": amount, "currency": "GHS", "callback_url": callback,
    })
    location = payment.get("authorization_url", "")
    if not isinstance(location, str):
        raise InputError("Paystack did not return a valid checkout link.")
    url = urlsplit(location)
    if url.scheme != "https" or url.netloc != "checkout.paystack.com":
        raise InputError("Paystack did not return a valid checkout link.")
    return location


def verified_checkout(reference):
    response = paystack_request("GET", "transaction/verify/" + quote(reference, safe=""))
    if response.get("status") != "success" or response.get("currency") != "GHS" or response.get("reference") != reference:
        raise InputError("This payment has not been confirmed.")
    if type(response.get("amount")) is not int or response["amount"] <= 0:
        raise InputError("Paystack returned an invalid payment amount.")
    return response["amount"]


def validate_recipient(channel, recipient):
    valid = (re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", recipient) if channel == "email"
             else re.fullmatch(r"\+[1-9][0-9]{7,14}", recipient))
    if not valid:
        raise InputError("Enter one email address or a mobile number with its country code.")


def deliver_message(channel, recipient, subject, body):
    if channel not in ("email", "sms") or not available()[channel]:
        raise InputError(f"{channel.upper()} delivery is not configured for this school.")
    validate_recipient(channel, recipient)
    try:
        if channel == "email":
            message = EmailMessage()
            message["From"] = os.environ["SMTP_FROM"]
            message["To"] = recipient
            message["Subject"] = " ".join(subject.splitlines())
            message.set_content(body)
            with smtplib.SMTP_SSL(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", "465")),
                                  timeout=12, context=ssl.create_default_context()) as connection:
                if os.environ.get("SMTP_USERNAME"):
                    connection.login(os.environ["SMTP_USERNAME"], os.environ.get("SMTP_PASSWORD", ""))
                connection.send_message(message)
        else:
            sid = os.environ["TWILIO_ACCOUNT_SID"]
            if not re.fullmatch(r"AC[0-9A-Fa-f]{32}", sid):
                raise ValueError
            result = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                data={"From": os.environ["TWILIO_FROM"], "To": recipient, "Body": f"{subject}\n{body}"},
                auth=(sid, os.environ["TWILIO_AUTH_TOKEN"]), timeout=12, allow_redirects=False,
            )
            result.raise_for_status()
            if result.status_code != 201:
                raise ValueError
    except (OSError, smtplib.SMTPException, requests.RequestException, ValueError):
        raise InputError("The delivery provider did not accept the message. Check the delivery settings.") from None
