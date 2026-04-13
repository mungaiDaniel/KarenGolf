"""
app/admin/controllers.py

Admin-only business logic:
  1. Bulk KCC roster import via Excel/CSV
  2. Platform-wide stats dashboard
"""

import datetime
from typing import Tuple

from app.database.database import db
from app.kcc_member.model import KccMember
from app.admin.ingestion import parse_roster_file
from app.auth.model import User, UserRole
from app.scorecard.model import Scorecard
from app.consent.model import PendingApproval, CONSENT_PENDING
from app.evaluation.model import CoachEvaluation
from sqlalchemy import func


class AdminController:

    # ─────────────────────────────────────────────────────────────
    #  BULK ROSTER IMPORT
    #  Called by POST /admin/import-roster
    #  Accepts multipart/form-data with field name 'file'
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def import_roster(file_bytes: bytes, filename: str) -> dict:
        """
        Parse uploaded Excel/CSV file and upsert KCC member records.

        Uses ON CONFLICT logic:
          - If member_number exists → update full_name, phone, email
          - If new → insert

        Args:
            file_bytes: raw file content
            filename:   original file name (for format detection)

        Returns:
            dict with inserted, updated, skipped counts and row errors

        Raises:
            ValueError: unsupported format or missing required columns
        """
        valid_members, parse_errors = parse_roster_file(
            file_bytes, filename
        )

        if not valid_members:
            return {
                'inserted'    : 0,
                'updated'     : 0,
                'skipped'     : 0,
                'total_rows'  : 0,
                'errors'      : parse_errors,
                'imported_at' : datetime.datetime.utcnow().isoformat(),
            }

        inserted = 0
        updated  = 0

        for member_data in valid_members:
            existing = KccMember.query.filter_by(
                member_number=member_data['member_number']
            ).first()

            if existing:
                existing.full_name    = member_data['full_name']
                existing.phone_number = member_data['phone_number']
                existing.email        = member_data['email']
                existing.is_active    = True
                existing.updated_at   = datetime.datetime.utcnow()
                updated += 1
            else:
                db.session.add(KccMember(**member_data))
                inserted += 1

        db.session.commit()

        return {
            'inserted'    : inserted,
            'updated'     : updated,
            'skipped'     : len(parse_errors),
            'total_rows'  : len(valid_members) + len(parse_errors),
            'errors'      : parse_errors,
            'imported_at' : datetime.datetime.utcnow().isoformat(),
        }

    # ─────────────────────────────────────────────────────────────
    #  PLATFORM STATS (Admin Dashboard Overview)
    #  Called by GET /admin/stats
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_platform_stats() -> dict:
        """
        Return high-level platform statistics for the admin dashboard.
        All counts are live from the database.
        """
        total_users     = User.query.filter_by(is_active=True).count()
        total_students  = User.query.filter_by(
            role=UserRole.STUDENT, is_active=True
        ).count()
        total_coaches   = User.query.filter_by(
            role=UserRole.COACH, is_active=True
        ).count()
        total_parents   = User.query.filter_by(
            role=UserRole.PARENT, is_active=True
        ).count()

        # Consent
        pending_consent = PendingApproval.query.filter_by(
            status=CONSENT_PENDING
        ).count()
        unverified_minors = User.query.filter_by(
            role=UserRole.STUDENT,
            is_active=True,
            is_consent_verified=False
        ).count()

        # Scorecards
        total_rounds = Scorecard.query.filter_by(
            is_qualifying=True
        ).count()
        unverified_rounds = Scorecard.query.filter_by(
            is_verified=False, is_qualifying=True
        ).count()

        # KCC Members
        total_kcc_members = KccMember.query.filter_by(is_active=True).count()

        # Coach ratings summary
        coach_rating_avg = db.session.query(
            func.avg(CoachEvaluation.rating)
        ).scalar()

        return {
            'users': {
                'total'   : total_users,
                'students': total_students,
                'coaches' : total_coaches,
                'parents' : total_parents,
            },
            'consent': {
                'pending_requests'  : pending_consent,
                'unverified_minors' : unverified_minors,
            },
            'scorecards': {
                'total_qualifying' : total_rounds,
                'pending_review'   : unverified_rounds,
            },
            'kcc_registry': {
                'total_members': total_kcc_members,
            },
            'coach_ratings': {
                'platform_average': (
                    round(float(coach_rating_avg), 2)
                    if coach_rating_avg else 0.0
                ),
            },
            'generated_at': datetime.datetime.utcnow().isoformat(),
        }