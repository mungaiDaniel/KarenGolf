import uuid
import datetime
from decimal import Decimal
from typing import Optional

from app.database.database import db
from app.auth.model import User, UserRole
from app.course.model import Tee
from app.scorecard.model import Scorecard

from app.handicap.engine import (
    calculate_course_handicap,
    calculate_playing_handicap,
    calculate_expected_score,
    compute_new_handicap_index,
    ALLOWANCES,
)


class HandicapController:

    # ─────────────────────────────────────────────────────────────
    #  GET HANDICAP SUMMARY
    #  Called by GET /handicap/<student_id>
    #
    #  Returns everything the mobile app dashboard needs in one call:
    #    - Current Handicap Index
    #    - Total qualifying rounds
    #    - Best differential ever
    #    - Last 20 differentials for the trend chart
    #    - Low / high differential in last 20 rounds
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_handicap_summary(student_id: str) -> dict:
        """
        Return the full handicap summary for a student.

        Args:
            student_id: UUID string of the student

        Returns:
            dict with current index, stats, and trend data

        Raises:
            ValueError: student not found
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID format.")

        student = User.query.filter_by(
            id=sid, is_active=True
        ).first()

        if not student:
            raise ValueError("Student not found.")

        if student.role != UserRole.STUDENT:
            raise ValueError("Handicap data is only available for students.")

        # ── Fetch last 20 qualifying rounds ───────────────────────
        recent_scorecards = (
            Scorecard.query
            .filter_by(student_id=sid, is_qualifying=True)
            .filter(Scorecard.score_differential.isnot(None))
            .order_by(Scorecard.played_at.desc())
            .limit(20)
            .all()
        )

        # ── Total qualifying rounds ever ──────────────────────────
        total_qualifying = Scorecard.query.filter_by(
            student_id=sid, is_qualifying=True
        ).filter(
            Scorecard.score_differential.isnot(None)
        ).count()

        # ── Build differential trend (newest first) ───────────────
        # Used by the React Native Recharts Handicap trend chart
        differential_trend = [
            {
                'date'              : s.played_at.isoformat(),
                'score_differential': float(s.score_differential),
                'course_handicap'   : s.course_handicap,
                'holes_played'      : s.holes_played,
                'format_type'       : s.format_type,
                'is_verified'       : s.is_verified,
            }
            for s in recent_scorecards
        ]

        # ── Stats from last 20 rounds ─────────────────────────────
        diffs = [float(s.score_differential) for s in recent_scorecards]

        best_differential  = round(min(diffs), 1) if diffs else None
        worst_differential = round(max(diffs), 1) if diffs else None
        average_differential = (
            round(sum(diffs) / len(diffs), 1) if diffs else None
        )

        # ── Best ever differential (all time) ─────────────────────
        best_ever_scorecard = (
            Scorecard.query
            .filter_by(student_id=sid, is_qualifying=True)
            .filter(Scorecard.score_differential.isnot(None))
            .order_by(Scorecard.score_differential.asc())
            .first()
        )
        best_ever = (
            float(best_ever_scorecard.score_differential)
            if best_ever_scorecard else None
        )

        # ── Rounds played this calendar year ─────────────────────
        this_year = datetime.date.today().year
        rounds_this_year = Scorecard.query.filter_by(
            student_id=sid, is_qualifying=True
        ).filter(
            db.extract('year', Scorecard.played_at) == this_year,
            Scorecard.score_differential.isnot(None)
        ).count()

        return {
            'student_id'           : str(student.id),
            'full_name'            : student.full_name,
            'current_hcp_index'    : float(student.current_hcp_index),
            'total_qualifying_rounds': total_qualifying,
            'rounds_this_year'     : rounds_this_year,
            'best_differential_last_20'  : best_differential,
            'worst_differential_last_20' : worst_differential,
            'average_differential_last_20': average_differential,
            'best_differential_ever': best_ever,
            'differential_trend'   : differential_trend,
        }

    # ─────────────────────────────────────────────────────────────
    #  CALCULATE COURSE HANDICAP FOR A TEE
    #  Called by GET /handicap/<student_id>/course-handicap/<tee_id>
    #
    #  Called BEFORE a round starts.
    #  Tells the student how many strokes they receive on a specific tee.
    #  Also shows Playing Handicap for each available format.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_course_handicap(student_id: str, tee_id: str) -> dict:
        """
        Calculate the Course Handicap and Playing Handicaps for a
        student on a specific tee set.

        Called by the mobile app's "Select Tee" screen so the student
        knows their strokes before starting a round.

        Args:
            student_id: UUID string
            tee_id:     UUID string of the selected tee

        Returns:
            dict with course_handicap and playing_handicap per format

        Raises:
            ValueError: student or tee not found
        """
        try:
            sid = uuid.UUID(student_id)
            tid = uuid.UUID(tee_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID or tee ID format.")

        student = User.query.filter_by(id=sid, is_active=True).first()
        if not student:
            raise ValueError("Student not found.")

        if student.role != UserRole.STUDENT:
            raise ValueError(
                "Course handicap calculation is only for students."
            )

        tee = Tee.query.filter_by(id=tid).first()
        if not tee:
            raise ValueError("Tee not found.")

        hcp_index = float(student.current_hcp_index)

        # ── Course Handicap ────────────────────────────────────────
        course_hcp = calculate_course_handicap(
            hcp_index     = hcp_index,
            slope_rating  = tee.slope_rating,
            course_rating = float(tee.course_rating),
            par           = tee.par,
        )

        # ── Playing Handicap per format ────────────────────────────
        playing_handicaps = {
            fmt: calculate_playing_handicap(course_hcp, fmt)
            for fmt in ALLOWANCES.keys()
        }

        # ── Expected score for 9-hole preview ─────────────────────
        # Shown on the course selection screen as information
        expected_9 = float(
            calculate_expected_score(hcp_index, 9)
        )

        return {
            'student_id'       : str(student.id),
            'full_name'        : student.full_name,
            'hcp_index'        : hcp_index,
            'tee_id'           : str(tee.id),
            'tee_color'        : tee.color,
            'tee_label'        : tee.label,
            'course_rating'    : float(tee.course_rating),
            'slope_rating'     : tee.slope_rating,
            'par'              : tee.par,
            'course_handicap'  : course_hcp,
            'playing_handicaps': playing_handicaps,
            'expected_score_9_holes': round(expected_9, 1),
            'message'          : (
                f"On the {tee.color} tees you receive "
                f"{course_hcp} stroke(s)."
            ),
        }

    # ─────────────────────────────────────────────────────────────
    #  RECALCULATE HANDICAP INDEX (ADMIN / MANUAL TRIGGER)
    #  Called by POST /handicap/<student_id>/recalculate
    #  ADMIN only — for correcting index after scorecard edits
    #
    #  Fetches all qualifying differentials fresh from the DB
    #  and recomputes the index from scratch using the WHS engine.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def recalculate_handicap_index(student_id: str) -> dict:
        """
        Force-recalculate a student's Handicap Index from their
        most recent 20 qualifying differentials.

        Used by ADMIN after:
          - A scorecard is edited or disqualified
          - A PCC value is applied retroactively
          - A coach verifies a previously unverified round

        Args:
            student_id: UUID string

        Returns:
            dict with old index, new index, and differentials used

        Raises:
            ValueError: student not found
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID format.")

        student = User.query.filter_by(id=sid, is_active=True).first()
        if not student:
            raise ValueError("Student not found.")

        old_index = float(student.current_hcp_index)

        # ── Fetch last 20 qualifying differentials ─────────────────
        recent_scorecards = (
            Scorecard.query
            .filter_by(student_id=sid, is_qualifying=True)
            .filter(Scorecard.score_differential.isnot(None))
            .order_by(Scorecard.played_at.desc())
            .limit(20)
            .all()
        )

        differentials = [
            float(s.score_differential)
            for s in recent_scorecards
        ]

        if not differentials:
            # No qualifying rounds — reset to 0.0
            new_index = 0.0
            student.current_hcp_index = Decimal('0.0')
        else:
            new_decimal = compute_new_handicap_index(differentials)
            new_index   = float(new_decimal)
            student.current_hcp_index = new_decimal

        student.updated_at = datetime.datetime.utcnow()
        db.session.commit()

        return {
            'student_id'        : str(student.id),
            'full_name'         : student.full_name,
            'old_hcp_index'     : old_index,
            'new_hcp_index'     : new_index,
            'index_change'      : round(new_index - old_index, 1),
            'differentials_used': differentials,
            'rounds_counted'    : len(differentials),
            'recalculated_at'   : datetime.datetime.utcnow().isoformat(),
        }

    # ─────────────────────────────────────────────────────────────
    #  GET ACADEMY LEADERBOARD
    #  Called by GET /handicap/leaderboard/<academy_id>
    #  PUBLIC within academy — all roles can view
    #
    #  Returns all active students in an academy ranked by
    #  current Handicap Index (lowest = best player = rank 1).
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_leaderboard(academy_id: str, limit: int = 50) -> list:
        """
        Return ranked leaderboard of students in an academy.

        Sorted by current_hcp_index ascending (lowest index = best).
        Only includes students with at least one qualifying round.

        Args:
            academy_id: UUID string of the academy
            limit:      max students to return (default 50)

        Returns:
            list of dicts with rank, name, index, rounds_played

        Raises:
            ValueError: invalid academy_id format
        """
        try:
            aid = uuid.UUID(academy_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid academy ID format.")

        # ── Import here to avoid circular import ──────────────────
        from app.academy.model import AcademyMember

        # Get all student IDs in this academy
        member_ids = [
            m.student_id
            for m in AcademyMember.query.filter_by(
                academy_id=aid
            ).all()
        ]

        if not member_ids:
            return []

        # ── Fetch students with at least one qualifying round ──────
        students = (
            User.query
            .filter(
                User.id.in_(member_ids),
                User.role == UserRole.STUDENT,
                User.is_active == True,
            )
            .order_by(User.current_hcp_index.asc())
            .limit(limit)
            .all()
        )

        leaderboard = []
        for rank, student in enumerate(students, start=1):

            # Count qualifying rounds for this student
            rounds = Scorecard.query.filter_by(
                student_id=student.id, is_qualifying=True
            ).filter(
                Scorecard.score_differential.isnot(None)
            ).count()

            # Only include students with at least 1 qualifying round
            if rounds == 0:
                continue

            # Get their last played date
            last_round = (
                Scorecard.query
                .filter_by(student_id=student.id, is_qualifying=True)
                .order_by(Scorecard.played_at.desc())
                .first()
            )

            leaderboard.append({
                'rank'              : rank,
                'student_id'        : str(student.id),
                'full_name'         : student.full_name,
                'current_hcp_index' : float(student.current_hcp_index),
                'qualifying_rounds' : rounds,
                'last_played'       : (
                    last_round.played_at.isoformat()
                    if last_round else None
                ),
            })

        return leaderboard

    # ─────────────────────────────────────────────────────────────
    #  CHECK TOURNAMENT ELIGIBILITY
    #  Called by GET /handicap/<student_id>/eligibility
    #
    #  Checks if a student meets the handicap and evaluation level
    #  requirements for tournaments.
    #  Blueprint says: "If a student's hcp or level is too low for
    #  an Elite tournament, the RSVP button disables."
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def check_eligibility(
        student_id:     str,
        required_hcp:   Optional[float] = None,
        required_level: Optional[int]   = None,
    ) -> dict:
        """
        Check if a student meets the eligibility requirements for
        a tournament or event.

        Args:
            student_id:     UUID string
            required_hcp:   maximum handicap index allowed (e.g. 9.9)
            required_level: minimum evaluation level required (1–8)

        Returns:
            dict with is_eligible bool and breakdown per criterion

        Raises:
            ValueError: student not found
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID format.")

        student = User.query.filter_by(id=sid, is_active=True).first()
        if not student:
            raise ValueError("Student not found.")

        current_index = float(student.current_hcp_index)

        checks = {}
        is_eligible = True

        # ── Handicap check ────────────────────────────────────────
        if required_hcp is not None:
            hcp_ok = current_index <= required_hcp
            checks['handicap'] = {
                'required'   : required_hcp,
                'current'    : current_index,
                'passed'     : hcp_ok,
                'message'    : (
                    f"Index {current_index:.1f} meets requirement "
                    f"(<= {required_hcp})"
                    if hcp_ok else
                    f"Index {current_index:.1f} does not meet requirement "
                    f"(<= {required_hcp} required)"
                ),
            }
            if not hcp_ok:
                is_eligible = False

        # ── Evaluation level check ────────────────────────────────
        if required_level is not None:
            from app.evaluation.model import Evaluation
            highest_level = (
                db.session.query(
                    db.func.max(Evaluation.level)
                )
                .filter_by(student_id=sid)
                .scalar()
            ) or 0

            level_ok = highest_level >= required_level
            checks['evaluation_level'] = {
                'required'   : required_level,
                'current'    : highest_level,
                'passed'     : level_ok,
                'message'    : (
                    f"Level {highest_level} meets requirement "
                    f"(>= {required_level})"
                    if level_ok else
                    f"Level {highest_level} does not meet requirement "
                    f"(>= Level {required_level} required)"
                ),
            }
            if not level_ok:
                is_eligible = False

        # ── Consent check ─────────────────────────────────────────
        # A student with unverified consent cannot enter tournaments
        if not student.is_consent_verified:
            checks['consent'] = {
                'passed' : False,
                'message': "Account pending parental consent approval.",
            }
            is_eligible = False
        else:
            checks['consent'] = {
                'passed' : True,
                'message': "Parental consent verified.",
            }

        return {
            'student_id'       : str(student.id),
            'full_name'        : student.full_name,
            'current_hcp_index': current_index,
            'is_eligible'      : is_eligible,
            'checks'           : checks,
        }