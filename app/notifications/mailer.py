"""
app/notifications/mailer.py

Flask-Mail helpers for every transactional email in the platform.

Three email types required by the blueprint:
  1. send_consent_request   — notifies guardian of a pending approval
  2. send_consent_approved  — confirms approval or denial to both parties
  3. send_purge_warning     — 24hr warning before account deactivation

All functions are wrapped in try/except so an email failure NEVER
breaks the main application flow. Errors are logged only.

Flask-Mail is configured via config.py:
    MAIL_SERVER, MAIL_PORT, MAIL_USE_TLS,
    MAIL_USERNAME, MAIL_PASSWORD, MAIL_DEFAULT_SENDER
"""

import logging
from flask import current_app, render_template_string
from flask_mail import Message

logger = logging.getLogger(__name__)


def _get_mail():
    """Lazy import to avoid circular dependency at module load time."""
    from app.extensions import mail
    return mail


# ─────────────────────────────────────────────────────────────────────────────
#  EMAIL 1: Consent Request Notification to Guardian
# ─────────────────────────────────────────────────────────────────────────────

def send_consent_request(
    guardian_email: str,
    guardian_name:  str,
    student_name:   str,
    days_remaining: int,
    approval_id:    str,
) -> bool:
    """
    Notify a guardian that a student has submitted a consent request
    linking to their KCC membership ID.

    Sent immediately when:
        ConsentController.submit_request() is called AND
        the guardian already has a registered account with a matching email.

    Args:
        guardian_email: recipient email
        guardian_name:  guardian's full name
        student_name:   student's full name
        days_remaining: how many days until the request expires (7)
        approval_id:    UUID string — for the guardian to reference

    Returns:
        True if sent successfully, False on any error
    """
    subject = (
        f"[KCC Junior Golf] Action Required: "
        f"{student_name} is requesting your consent"
    )

    body = render_template_string(
        CONSENT_REQUEST_TEMPLATE,
        guardian_name  = guardian_name,
        student_name   = student_name,
        days_remaining = days_remaining,
        approval_id    = approval_id,
    )

    return _send(
        to      = guardian_email,
        subject = subject,
        body    = body,
    )


# ─────────────────────────────────────────────────────────────────────────────
#  EMAIL 2: Approval / Denial Confirmation
# ─────────────────────────────────────────────────────────────────────────────

def send_consent_approved(
    student_email: str,
    student_name:  str,
    parent_name:   str,
    approved:      bool,
    reason:        str = None,
) -> bool:
    """
    Notify the student (and optionally the parent) of the decision.

    Sent when:
        ConsentController.approve_request() or deny_request() completes.

    Args:
        student_email: student's email address
        student_name:  student's full name
        parent_name:   parent's full name
        approved:      True = approved, False = denied
        reason:        optional denial reason

    Returns:
        True if sent, False on error
    """
    if approved:
        subject = "[KCC Junior Golf] Your account has been activated!"
        body    = render_template_string(
            CONSENT_APPROVED_TEMPLATE,
            student_name = student_name,
            parent_name  = parent_name,
        )
    else:
        subject = "[KCC Junior Golf] Consent request update"
        body    = render_template_string(
            CONSENT_DENIED_TEMPLATE,
            student_name = student_name,
            parent_name  = parent_name,
            reason       = reason or "No reason provided.",
        )

    return _send(
        to      = student_email,
        subject = subject,
        body    = body,
    )


# ─────────────────────────────────────────────────────────────────────────────
#  EMAIL 3: Purge Warning (24 hours before deactivation)
# ─────────────────────────────────────────────────────────────────────────────

def send_purge_warning(
    student_email:   str,
    student_name:    str,
    guardian_kcc_id: str,
    hours_remaining: int = 24,
) -> bool:
    """
    Warn a student that their account will be deactivated soon
    unless their guardian approves their consent request.

    Can be called from the consent_cleanup job 24hrs before purge
    (optional enhancement — not mandatory for MVP).

    Args:
        student_email:   student's email address
        student_name:    student's full name
        guardian_kcc_id: the KCC ID the student sent the request to
        hours_remaining: hours until deactivation

    Returns:
        True if sent, False on error
    """
    subject = (
        f"[KCC Junior Golf] URGENT: Your account expires in "
        f"{hours_remaining} hour(s)"
    )
    body = render_template_string(
        PURGE_WARNING_TEMPLATE,
        student_name    = student_name,
        guardian_kcc_id = guardian_kcc_id,
        hours_remaining = hours_remaining,
    )
    return _send(
        to      = student_email,
        subject = subject,
        body    = body,
    )


# ─────────────────────────────────────────────────────────────────────────────
#  INTERNAL SEND HELPER
# ─────────────────────────────────────────────────────────────────────────────

def _send(to: str, subject: str, body: str) -> bool:
    """
    Send a plain-text email via Flask-Mail.
    Never raises — logs errors and returns False on failure.
    """
    try:
        mail = _get_mail()
        msg  = Message(
            subject    = subject,
            recipients = [to],
            body       = body,
        )
        mail.send(msg)
        logger.info(f"[mailer] Email sent to {to}: {subject}")
        return True
    except Exception as e:
        logger.error(
            f"[mailer] Failed to send '{subject}' to {to}: {str(e)}"
        )
        return False


# ─────────────────────────────────────────────────────────────────────────────
#  EMAIL TEMPLATES (Jinja2 strings)
#  Plain text — compatible with all email clients.
#  Kept in this file for simplicity; can be moved to .txt files
#  in app/notifications/templates/ as the platform grows.
# ─────────────────────────────────────────────────────────────────────────────

CONSENT_REQUEST_TEMPLATE = """\
Dear {{ guardian_name }},

A junior golfer named {{ student_name }} has submitted a request
to link your KCC membership to their account on the
Karen Country Club Junior Golf Development Platform.

They have listed your KCC membership as their guardian's ID.

ACTION REQUIRED:
Please log in to the KCC Junior Golf app and navigate to
"My Dashboard" → "Consent Requests" to approve or deny this request.

You have {{ days_remaining }} day(s) to respond.
If no action is taken, the student's account will be automatically
deactivated for safety.

Reference ID: {{ approval_id }}

If you do not recognise this student, please click "Deny" to
reject the request.

Kind regards,
Karen Country Club Junior Golf Programme
academy@karencountryclub.org
"""


CONSENT_APPROVED_TEMPLATE = """\
Dear {{ student_name }},

Great news! Your guardian {{ parent_name }} has approved your
account on the Karen Country Club Junior Golf Development Platform.

Your account is now fully active. You can:
  - Submit scorecards and track your WHS Handicap Index
  - Participate in academy events and tournaments
  - Communicate with your coach and teammates

Log in now to get started:
https://junior.karencountryclub.org

Welcome to the programme!

Karen Country Club Junior Golf
academy@karencountryclub.org
"""


CONSENT_DENIED_TEMPLATE = """\
Dear {{ student_name }},

We wanted to let you know that {{ parent_name }} has not approved
your account registration on the Karen Country Club Junior Golf
Development Platform.

Reason: {{ reason }}

If you believe this is a mistake, please speak with your
parent or guardian and ask them to log in to approve your account,
or contact us at academy@karencountryclub.org for assistance.

Karen Country Club Junior Golf
academy@karencountryclub.org
"""


PURGE_WARNING_TEMPLATE = """\
Dear {{ student_name }},

This is an urgent reminder that your Karen Country Club Junior Golf
account will be automatically deactivated in {{ hours_remaining }} hour(s).

Your consent request was sent to KCC member: {{ guardian_kcc_id }}

To prevent deactivation, please ask your parent or guardian
to log in to the KCC Junior Golf app and approve your request
under "My Dashboard" → "Consent Requests".

If you need help, contact us at academy@karencountryclub.org

Karen Country Club Junior Golf
academy@karencountryclub.org
"""