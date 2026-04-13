"""
app/jobs/consent_cleanup.py

Daily APScheduler job — purges expired consent requests.

Blueprint requirement (Chapter 5 COPPA section):
  "Parents have 7 days to provide VPC. If not provided, the
   unverified account and all associated temporary metadata
   are purged via a database cron job."

What this job does:
  1. Finds all PendingApproval records with status=PENDING
     that are older than CONSENT_GRACE_PERIOD_DAYS (7 days).
  2. For each expired record:
     a. Sets status = REJECTED with a reason
     b. Checks if the student has ANY approved parent-child link
     c. If no approved link exists → sets user.is_active = False
        (student can no longer log in)
  3. Commits in one transaction.
  4. Returns a summary dict for logging.

Called by: app/jobs/scheduler.py  _run_consent_cleanup()
Can also be triggered manually: POST /admin/jobs/consent-cleanup
"""

import datetime
import logging

from app.database.database import db
from app.consent.model import (
    PendingApproval, ParentChildMap,
    CONSENT_PENDING, CONSENT_REJECTED,
    CONSENT_GRACE_PERIOD_DAYS,
)
from app.auth.model import User

logger = logging.getLogger(__name__)


def run_consent_cleanup() -> dict:
    """
    Purge all PENDING consent requests older than the grace period.

    Returns:
        dict:
            purged_requests      int  — approvals marked REJECTED
            deactivated_accounts int  — student accounts deactivated
            skipped              int  — expired but student already has
                                        an approved link (kept active)
            ran_at               str  — ISO timestamp
    """
    cutoff = datetime.datetime.utcnow() - datetime.timedelta(
        days=CONSENT_GRACE_PERIOD_DAYS
    )

    # Fetch all PENDING records past their deadline
    expired_approvals = PendingApproval.query.filter(
        PendingApproval.status     == CONSENT_PENDING,
        PendingApproval.created_at <  cutoff,
    ).all()

    purged_count      = 0
    deactivated_count = 0
    skipped_count     = 0

    for approval in expired_approvals:

        # Mark the request as expired-rejected
        approval.status           = CONSENT_REJECTED
        approval.actioned_at      = datetime.datetime.utcnow()
        approval.rejection_reason = (
            f"Request automatically expired after "
            f"{CONSENT_GRACE_PERIOD_DAYS} days without guardian action."
        )
        approval.updated_at = datetime.datetime.utcnow()
        purged_count += 1

        # Check if this student has ANY verified parent link
        # (they may have been linked via a different guardian KCC ID)
        has_approved_link = ParentChildMap.query.filter_by(
            child_id=approval.student_id
        ).first()

        if has_approved_link:
            # Student is covered by another guardian — do NOT deactivate
            skipped_count += 1
            continue

        # No approved guardian exists — deactivate the account
        student = User.query.filter_by(
            id=approval.student_id, is_active=True
        ).first()

        if student:
            student.is_active  = False
            student.updated_at = datetime.datetime.utcnow()
            deactivated_count += 1
            logger.info(
                f"[consent_cleanup] Deactivated student "
                f"{student.id} ({student.full_name}) — "
                f"consent expired."
            )

    db.session.commit()

    result = {
        'purged_requests'     : purged_count,
        'deactivated_accounts': deactivated_count,
        'skipped'             : skipped_count,
        'ran_at'              : datetime.datetime.utcnow().isoformat(),
    }

    logger.info(f"[consent_cleanup] Completed: {result}")
    return result