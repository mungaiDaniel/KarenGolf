
import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Text,
    ForeignKey, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


# ─────────────────────────────────────────────────────────────────────────────
#  CONSENT STATUS VALUES
# ─────────────────────────────────────────────────────────────────────────────

CONSENT_PENDING  = 'PENDING'
CONSENT_APPROVED = 'APPROVED'
CONSENT_REJECTED = 'REJECTED'

VALID_STATUSES = [CONSENT_PENDING, CONSENT_APPROVED, CONSENT_REJECTED]

# Grace period: 7 days from created_at before the job purges
# unverified accounts and their pending requests
CONSENT_GRACE_PERIOD_DAYS = 7


class PendingApproval(db.Model):
    """
    Tracks a minor student's consent request awaiting guardian approval.

    DEFERRED-LINK FLOW (from blueprint Refactor Chapter 1):

      Step 1 — Student registers (age < 13), provides guardian's KCC ID:
               INSERT INTO pending_approvals
               (student_id, guardian_kcc_id, status=PENDING)

      Step 2 — Guardian logs in / registers using that KCC ID:
               SELECT * FROM pending_approvals
               WHERE guardian_kcc_id = 'KCC-1042'
               → Parent sees "Pending Child Link Requests" widget

      Step 3 — Parent clicks Approve:
               UPDATE pending_approvals SET status='APPROVED'
               → Controller:
                 a) INSERT INTO parent_child_map (parent_id, child_id, verified_at)
                 b) UPDATE users SET is_consent_verified=True
                 c) Send approval email to student/parent

      Step 4 — If 7 days pass without action:
               APScheduler job (app/jobs/consent_cleanup.py) runs:
               Purges PENDING records older than 7 days +
               deactivates the minor's account

    STATUS values:
      PENDING  → waiting for parent action
      APPROVED → parent approved, student account activated
      REJECTED → parent denied, student account remains locked

    UNIQUENESS:
      (student_id, guardian_kcc_id) — a student can only send
      one request per guardian KCC ID (prevents spam).
    """

    __tablename__ = 'pending_approvals'

    __table_args__ = (
        UniqueConstraint(
            'student_id', 'guardian_kcc_id',
            name='uq_pending_approval_student_guardian'
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED')",
            name='check_consent_status'
        ),
    )

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Student making the request ────────────────────────────────
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # ── Guardian's KCC Membership Number ─────────────────────────
    # The student provides this during registration.
    # When the parent logs in with this KCC ID, they see this request.
    # Format example: 'KCC-1042'
    guardian_kcc_id = Column(
        String(20),
        nullable=False,
        index=True
    )

    # ── Consent State Machine ─────────────────────────────────────
    # PENDING  → initial state on creation
    # APPROVED → parent approved via PUT /consent/approve/<id>
    # REJECTED → parent denied via PUT /consent/deny/<id>
    status = Column(
        String(10),
        default=CONSENT_PENDING,
        nullable=False,
        index=True
    )

    # ── Audit fields ──────────────────────────────────────────────
    # Who actioned this request (parent user ID) — set on approve/deny
    actioned_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True
    )

    # When the parent actioned it
    actioned_at = Column(
        DateTime,
        nullable=True
    )

    # Optional reason for rejection — shown to student
    rejection_reason = Column(
        Text,
        nullable=True
    )

    # Email notification sent flag — set by mailer
    notification_sent = Column(
        String(3),  # 'YES' / 'NO'
        default='NO',
        nullable=False
    )

    # ── Timestamps ────────────────────────────────────────────────
    created_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    # Using back_populates (not backref) per blueprint coding standards.
    # The reverse side is User.pending_approvals defined in app/auth/model.py
    student = relationship(
        'User',
        foreign_keys=[student_id],
        back_populates='pending_approvals',
        lazy='select'
    )

    actioned_by_user = relationship(
        'User',
        foreign_keys=[actioned_by],
        lazy='select'
    )

    @property
    def is_expired(self) -> bool:
        """
        Returns True if this PENDING request is older than
        CONSENT_GRACE_PERIOD_DAYS (7 days) and has not been actioned.
        Used by the consent_cleanup scheduler job.
        """
        if self.status != CONSENT_PENDING:
            return False
        expiry = self.created_at + datetime.timedelta(
            days=CONSENT_GRACE_PERIOD_DAYS
        )
        return datetime.datetime.utcnow() > expiry

    @property
    def days_remaining(self) -> int:
        """
        Returns how many days remain before this PENDING request expires.
        Returns 0 if already expired or not PENDING.
        """
        if self.status != CONSENT_PENDING:
            return 0
        expiry = self.created_at + datetime.timedelta(
            days=CONSENT_GRACE_PERIOD_DAYS
        )
        remaining = (expiry - datetime.datetime.utcnow()).days
        return max(0, remaining)

    def to_dict(self) -> dict:
        return {
            'id'               : str(self.id),
            'student_id'       : str(self.student_id),
            'student_name'     : (
                self.student.full_name if self.student else None
            ),
            'guardian_kcc_id'  : self.guardian_kcc_id,
            'status'           : self.status,
            'actioned_by'      : (
                str(self.actioned_by) if self.actioned_by else None
            ),
            'actioned_at'      : (
                self.actioned_at.isoformat() if self.actioned_at else None
            ),
            'rejection_reason' : self.rejection_reason,
            'days_remaining'   : self.days_remaining,
            'is_expired'       : self.is_expired,
            'notification_sent': self.notification_sent,
            'created_at'       : self.created_at.isoformat(),
            'updated_at'       : self.updated_at.isoformat(),
        }

    def __repr__(self):
        return (
            f'<PendingApproval student={self.student_id} '
            f'guardian={self.guardian_kcc_id} status={self.status}>'
        )


# ─────────────────────────────────────────────────────────────────────────────

class ParentChildMap(db.Model):
    """
    The verified, permanent link between a PARENT and their CHILD.

    Created ONLY when a PendingApproval transitions to APPROVED.
    This is the gateway for all COPPA-gated data access:

      - Parent can view child's scorecards, evaluations, handicap
      - Parent can read (but not write) chat messages in the child's
        academy channels
      - Parent sees child's attendance records

    verified_at is set at the moment of approval — this is the
    cryptographic audit trail the blueprint requires.

    PRIMARY KEY is composite (parent_id, child_id) — one entry
    per parent-child pair, no duplicates.
    """

    __tablename__ = 'parent_child_map'

    # ── Blueprint Spec: Composite Primary Key ─────────────────────
    # The blueprint explicitly requires (parent_id, child_id) as the
    # composite PK — no surrogate UUID. This enforces DB-level
    # uniqueness without a separate UniqueConstraint.
    parent_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        primary_key=True,
        nullable=False
    )

    child_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        primary_key=True,
        nullable=False
    )

    # ── Audit Trail ───────────────────────────────────────────────
    # Timestamp of when consent was granted — required by COPPA
    verified_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )

    # The PendingApproval ID this link was created from — for audit trail
    approval_id = Column(
        UUID(as_uuid=True),
        ForeignKey('pending_approvals.id', ondelete='SET NULL'),
        nullable=True
    )

    # ── Relationships ─────────────────────────────────────────────
    # Using back_populates (not backref) per blueprint coding standards.
    # The reverse side is User.children / User.parents defined
    # in app/auth/model.py
    parent = relationship(
        'User',
        foreign_keys=[parent_id],
        back_populates='children',
        lazy='select'
    )

    child = relationship(
        'User',
        foreign_keys=[child_id],
        back_populates='parents',
        lazy='select'
    )

    approval = relationship(
        'PendingApproval',
        foreign_keys=[approval_id],
        lazy='select'
    )

    def to_dict(self) -> dict:
        return {
            'parent_id'  : str(self.parent_id),
            'parent_name': self.parent.full_name if self.parent else None,
            'child_id'   : str(self.child_id),
            'child_name' : self.child.full_name if self.child else None,
            'verified_at': self.verified_at.isoformat(),
            'approval_id': str(self.approval_id) if self.approval_id else None,
        }

    def __repr__(self):
        return (
            f'<ParentChildMap parent={self.parent_id} '
            f'child={self.child_id}>'
        )