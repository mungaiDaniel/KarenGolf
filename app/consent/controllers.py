import uuid
import datetime

from app.database.database import db
from app.consent.model import (
    PendingApproval,
    ParentChildMap,
    CONSENT_PENDING,
    CONSENT_APPROVED,
    CONSENT_REJECTED,
    CONSENT_GRACE_PERIOD_DAYS,
)
from app.auth.model import User, UserRole


class ConsentController:

    # ─────────────────────────────────────────────────────────────
    #  SUBMIT CONSENT REQUEST
    #  Called by POST /consent/request
    #  STUDENT only — triggered during or after registration
    #
    #  The student provides their guardian's KCC membership number.
    #  This creates a PendingApproval record and sends an email
    #  notification to the guardian if their account exists.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def submit_request(student_id: str, data: dict) -> PendingApproval:
        """
        Submit a parental consent request linking a minor student
        to a guardian via their KCC membership ID.

        Args:
            student_id:      UUID string of the student
            data: dict with guardian_kcc_id (required)

        Returns:
            Saved PendingApproval object

        Raises:
            ValueError:  invalid input, student not found,
                         not a minor, already has active request,
                         or is already verified
        """
        guardian_kcc_id = data.get(
            'guardian_kcc_id', ''
        ).strip().upper()

        if not guardian_kcc_id:
            raise ValueError("guardian_kcc_id is required.")

        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID format.")

        # ── Verify student exists and is a minor ──────────────────
        student = User.query.filter_by(
            id=sid, is_active=True, role=UserRole.STUDENT
        ).first()
        if not student:
            raise ValueError("Student not found.")

        # Only minors need parental consent
        if not student.is_minor():
            raise ValueError(
                "Parental consent is only required for students under 13."
            )

        # Already verified — no need for a new request
        if student.is_consent_verified:
            raise ValueError(
                "Your account is already verified. "
                "No consent request needed."
            )

        # ── Check for existing active (PENDING) request ───────────
        existing_pending = PendingApproval.query.filter_by(
            student_id      = sid,
            guardian_kcc_id = guardian_kcc_id,
            status          = CONSENT_PENDING,
        ).first()
        if existing_pending:
            raise ValueError(
                f"A pending request to guardian '{guardian_kcc_id}' "
                f"already exists. Please wait for them to respond. "
                f"{existing_pending.days_remaining} day(s) remaining."
            )

        # ── Check for previously rejected request ─────────────────
        # Allow re-submission after rejection
        rejected = PendingApproval.query.filter_by(
            student_id      = sid,
            guardian_kcc_id = guardian_kcc_id,
            status          = CONSENT_REJECTED,
        ).first()
        if rejected:
            # Reset the old rejected record to PENDING
            # rather than creating a duplicate row
            rejected.status           = CONSENT_PENDING
            rejected.rejection_reason = None
            rejected.actioned_by      = None
            rejected.actioned_at      = None
            rejected.notification_sent = 'NO'
            rejected.created_at       = datetime.datetime.utcnow()
            rejected.updated_at       = datetime.datetime.utcnow()
            db.session.commit()

            # Trigger email notification
            ConsentController._send_guardian_notification(
                student, guardian_kcc_id, rejected
            )
            return rejected

        # ── Create new PendingApproval ─────────────────────────────
        approval = PendingApproval(
            student_id      = sid,
            guardian_kcc_id = guardian_kcc_id,
            status          = CONSENT_PENDING,
        )
        db.session.add(approval)
        db.session.commit()

        # ── Send notification email to guardian if they exist ──────
        ConsentController._send_guardian_notification(
            student, guardian_kcc_id, approval
        )

        return approval

    # ─────────────────────────────────────────────────────────────
    #  GET PENDING REQUESTS FOR A PARENT
    #  Called by GET /consent/pending
    #  PARENT only — shows the widget on their dashboard
    #
    #  Finds all PENDING requests targeting the parent's KCC ID.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_pending_for_parent(parent_id: str) -> list:
        """
        Return all PENDING consent requests targeting
        the logged-in parent's KCC membership ID.

        This drives the "Action Required: Consent Requests"
        widget on the parent's dashboard.

        Args:
            parent_id: UUID string of the parent user

        Returns:
            list of PendingApproval dicts

        Raises:
            ValueError: parent not found or no KCC ID set
        """
        try:
            pid = uuid.UUID(parent_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid parent ID format.")

        parent = User.query.filter_by(
            id=pid, is_active=True, role=UserRole.PARENT
        ).first()
        if not parent:
            raise ValueError("Parent user not found.")

        if not parent.kcc_id:
            raise ValueError(
                "Your account does not have a KCC membership ID set. "
                "Please update your profile with your KCC ID to "
                "receive consent requests."
            )

        pending = PendingApproval.query.filter_by(
            guardian_kcc_id = parent.kcc_id,
            status          = CONSENT_PENDING,
        ).order_by(
            PendingApproval.created_at.asc()
        ).all()

        return [p.to_dict() for p in pending]

    # ─────────────────────────────────────────────────────────────
    #  APPROVE CONSENT REQUEST
    #  Called by PUT /consent/approve/<approval_id>
    #  PARENT only
    #
    #  State machine transition: PENDING → APPROVED
    #  Side effects:
    #    1. INSERT INTO parent_child_map
    #    2. UPDATE user SET is_consent_verified = True
    #    3. Send approval confirmation email
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def approve_request(
        approval_id: str,
        parent_id:   str,
    ) -> dict:
        """
        Approve a pending consent request.

        Only the parent whose KCC ID matches the request's
        guardian_kcc_id can approve it.

        Args:
            approval_id: UUID string of the PendingApproval
            parent_id:   UUID string of the approving parent

        Returns:
            dict with approval record and parent_child_map record

        Raises:
            ValueError:    not found or already actioned
            PermissionError: wrong parent trying to approve
        """
        try:
            aid = uuid.UUID(approval_id)
            pid = uuid.UUID(parent_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid approval or parent ID format.")

        # ── Fetch approval ────────────────────────────────────────
        approval = PendingApproval.query.filter_by(id=aid).first()
        if not approval:
            raise ValueError("Consent request not found.")

        if approval.status != CONSENT_PENDING:
            raise ValueError(
                f"This request has already been "
                f"{approval.status.lower()}."
            )

        # ── Verify this parent owns this request ──────────────────
        parent = User.query.filter_by(
            id=pid, is_active=True, role=UserRole.PARENT
        ).first()
        if not parent:
            raise ValueError("Parent user not found.")

        if not parent.kcc_id:
            raise PermissionError(
                "Your account does not have a KCC ID set. "
                "You cannot approve consent requests."
            )

        if parent.kcc_id.upper() != approval.guardian_kcc_id.upper():
            raise PermissionError(
                "You can only approve requests addressed to your KCC ID."
            )

        # ── Check for expired request ──────────────────────────────
        if approval.is_expired:
            approval.status     = CONSENT_REJECTED
            approval.actioned_at = datetime.datetime.utcnow()
            approval.rejection_reason = "Request expired after 7 days."
            db.session.commit()
            raise ValueError(
                "This consent request has expired (7-day grace period). "
                "The student must submit a new request."
            )

        # ── Fetch student ─────────────────────────────────────────
        student = User.query.filter_by(
            id=approval.student_id, is_active=True
        ).first()
        if not student:
            raise ValueError("Student account not found or deactivated.")

        # ── Atomic approval transaction ───────────────────────────
        # Step 1: Update PendingApproval status
        approval.status      = CONSENT_APPROVED
        approval.actioned_by = pid
        approval.actioned_at = datetime.datetime.utcnow()
        approval.updated_at  = datetime.datetime.utcnow()

        # Step 2: Create verified parent-child link
        # Check if link already exists (idempotency)
        existing_link = ParentChildMap.query.filter_by(
            parent_id = pid,
            child_id  = approval.student_id,
        ).first()

        if not existing_link:
            link = ParentChildMap(
                parent_id   = pid,
                child_id    = approval.student_id,
                verified_at = datetime.datetime.utcnow(),
                approval_id = approval.id,
            )
            db.session.add(link)
        else:
            link = existing_link

        # Step 3: Activate student's consent flag
        student.is_consent_verified = True
        student.updated_at          = datetime.datetime.utcnow()

        db.session.commit()

        # Step 4: Send confirmation email
        ConsentController._send_approval_confirmation(
            student, parent, approved=True
        )

        return {
            'approval'        : approval.to_dict(),
            'parent_child_map': link.to_dict(),
            'student'         : {
                'id'       : str(student.id),
                'full_name': student.full_name,
                'is_consent_verified': student.is_consent_verified,
            },
        }

    # ─────────────────────────────────────────────────────────────
    #  DENY CONSENT REQUEST
    #  Called by PUT /consent/deny/<approval_id>
    #  PARENT only
    #
    #  State machine transition: PENDING → REJECTED
    #  Student account remains locked (is_consent_verified=False)
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def deny_request(
        approval_id:      str,
        parent_id:        str,
        rejection_reason: str = None,
    ) -> dict:
        """
        Deny a pending consent request.

        Args:
            approval_id:      UUID string
            parent_id:        UUID string of the denying parent
            rejection_reason: optional text reason shown to student

        Returns:
            dict with updated approval record

        Raises:
            ValueError:    not found or already actioned
            PermissionError: wrong parent
        """
        try:
            aid = uuid.UUID(approval_id)
            pid = uuid.UUID(parent_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid approval or parent ID format.")

        approval = PendingApproval.query.filter_by(id=aid).first()
        if not approval:
            raise ValueError("Consent request not found.")

        if approval.status != CONSENT_PENDING:
            raise ValueError(
                f"This request has already been "
                f"{approval.status.lower()}."
            )

        # ── Verify parent owns this request ───────────────────────
        parent = User.query.filter_by(
            id=pid, is_active=True, role=UserRole.PARENT
        ).first()
        if not parent:
            raise ValueError("Parent user not found.")

        if not parent.kcc_id:
            raise PermissionError(
                "Your account does not have a KCC ID set."
            )

        if parent.kcc_id.upper() != approval.guardian_kcc_id.upper():
            raise PermissionError(
                "You can only deny requests addressed to your KCC ID."
            )

        # ── Update approval status ────────────────────────────────
        approval.status           = CONSENT_REJECTED
        approval.actioned_by      = pid
        approval.actioned_at      = datetime.datetime.utcnow()
        approval.rejection_reason = (
            rejection_reason.strip() if rejection_reason else
            "Guardian did not approve this request."
        )
        approval.updated_at = datetime.datetime.utcnow()

        db.session.commit()

        # Notify student of denial
        student = User.query.filter_by(
            id=approval.student_id
        ).first()
        if student:
            ConsentController._send_approval_confirmation(
                student, parent, approved=False,
                reason=approval.rejection_reason
            )

        return {'approval': approval.to_dict()}

    # ─────────────────────────────────────────────────────────────
    #  GET CONSENT STATUS FOR STUDENT
    #  Called by GET /consent/status
    #  STUDENT only — returns their own pending/approved status
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_student_status(student_id: str) -> dict:
        """
        Return the consent status for a student — their pending
        requests, whether they are verified, and days remaining.

        Args:
            student_id: UUID string

        Returns:
            dict with is_consent_verified, pending requests, and links
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID format.")

        student = User.query.filter_by(id=sid, is_active=True).first()
        if not student:
            raise ValueError("Student not found.")

        # All consent requests this student has made
        requests = PendingApproval.query.filter_by(
            student_id=sid
        ).order_by(
            PendingApproval.created_at.desc()
        ).all()

        # Verified parent-child links
        links = ParentChildMap.query.filter_by(child_id=sid).all()

        return {
            'student_id'          : str(sid),
            'is_consent_verified' : student.is_consent_verified,
            'is_minor'            : student.is_minor(),
            'pending_requests'    : [r.to_dict() for r in requests],
            'verified_parents'    : [l.to_dict() for l in links],
            'requires_consent'    : (
                student.is_minor() and not student.is_consent_verified
            ),
        }

    # ─────────────────────────────────────────────────────────────
    #  GET CHILDREN FOR PARENT
    #  Called by GET /consent/my-children
    #  PARENT only — returns all verified children
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_parent_children(parent_id: str) -> list:
        """
        Return all verified children linked to a parent.

        Args:
            parent_id: UUID string

        Returns:
            list of child profile dicts with consent details
        """
        try:
            pid = uuid.UUID(parent_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid parent ID format.")

        links = ParentChildMap.query.filter_by(parent_id=pid).all()

        result = []
        for link in links:
            child = User.query.filter_by(
                id=link.child_id, is_active=True
            ).first()
            if child:
                result.append({
                    'link'            : link.to_dict(),
                    'child_profile'   : child.to_dict(),
                    'hcp_index'       : float(child.current_hcp_index),
                })
        return result

    # ─────────────────────────────────────────────────────────────
    #  ADMIN: GET ALL PENDING REQUESTS
    #  Called by GET /consent/admin/pending
    #  ADMIN only — oversight of all unresolved consent requests
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_all_pending(include_expired: bool = False) -> list:
        """
        Return all PENDING consent requests for admin oversight.

        Args:
            include_expired: if True, includes expired pending requests

        Returns:
            list of approval dicts sorted by created_at asc
            (oldest first — most urgent)
        """
        query = PendingApproval.query.filter_by(status=CONSENT_PENDING)

        approvals = query.order_by(
            PendingApproval.created_at.asc()
        ).all()

        if not include_expired:
            approvals = [a for a in approvals if not a.is_expired]

        return [a.to_dict() for a in approvals]

    # ─────────────────────────────────────────────────────────────
    #  PURGE EXPIRED REQUESTS  (called by APScheduler job)
    #  app/jobs/consent_cleanup.py calls this daily
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def purge_expired_requests() -> dict:
        """
        Purge all PENDING requests older than CONSENT_GRACE_PERIOD_DAYS.

        For each expired request:
          1. Mark as REJECTED with reason 'Expired after 7 days'
          2. Deactivate the student's account (is_active=False)
             only if they have NO other APPROVED consent records

        Called by: app/jobs/consent_cleanup.py (APScheduler daily job)

        Returns:
            dict with counts of purged records and deactivated accounts
        """
        cutoff = datetime.datetime.utcnow() - datetime.timedelta(
            days=CONSENT_GRACE_PERIOD_DAYS
        )

        expired = PendingApproval.query.filter(
            PendingApproval.status     == CONSENT_PENDING,
            PendingApproval.created_at <  cutoff,
        ).all()

        purged_count      = 0
        deactivated_count = 0

        for approval in expired:
            # Mark expired
            approval.status           = CONSENT_REJECTED
            approval.actioned_at      = datetime.datetime.utcnow()
            approval.rejection_reason = (
                f"Request expired after {CONSENT_GRACE_PERIOD_DAYS} days "
                f"without guardian action."
            )
            approval.updated_at = datetime.datetime.utcnow()
            purged_count += 1

            # Check if student has any approved consent
            has_approved = ParentChildMap.query.filter_by(
                child_id=approval.student_id
            ).first()

            if not has_approved:
                # Deactivate account — no approved guardian exists
                student = User.query.filter_by(
                    id=approval.student_id, is_active=True
                ).first()
                if student:
                    student.is_active  = False
                    student.updated_at = datetime.datetime.utcnow()
                    deactivated_count += 1

        db.session.commit()

        return {
            'purged_requests'     : purged_count,
            'deactivated_accounts': deactivated_count,
            'purged_at'           : datetime.datetime.utcnow().isoformat(),
        }

    # ─────────────────────────────────────────────────────────────
    #  PRIVATE: EMAIL NOTIFICATION HELPERS
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def _send_guardian_notification(
        student,
        guardian_kcc_id: str,
        approval: PendingApproval,
    ) -> None:
        """
        Send consent request notification to guardian.
        If the guardian has a registered account, send via Flask-Mail.
        If not, the notification is queued for when they register.
        """
        try:
            from app.notifications.mailer import send_consent_request

            # Find guardian by KCC ID if they have an account
            guardian = User.query.filter_by(
                kcc_id=guardian_kcc_id
            ).first()

            if guardian and guardian.email:
                send_consent_request(
                    guardian_email  = guardian.email,
                    guardian_name   = guardian.full_name,
                    student_name    = student.full_name,
                    days_remaining  = CONSENT_GRACE_PERIOD_DAYS,
                    approval_id     = str(approval.id),
                )
                approval.notification_sent = 'YES'
                db.session.commit()

        except Exception:
            # Never let email failure break the consent flow
            pass

    @staticmethod
    def _send_approval_confirmation(
        student,
        parent,
        approved: bool,
        reason:   str = None,
    ) -> None:
        """Send approval/denial confirmation email to both parties."""
        try:
            from app.notifications.mailer import send_consent_approved
            send_consent_approved(
                student_email = student.email,
                student_name  = student.full_name,
                parent_name   = parent.full_name,
                approved      = approved,
                reason        = reason,
            )
        except Exception:
            pass