import uuid
import datetime
from decimal import Decimal
from typing import List, Optional

from app.database.database import db
from app.scorecard.model import Scorecard, HoleScore
from app.course.model import Tee, Hole
from app.auth.model import User, UserRole

from app.handicap.engine import (
    apply_net_double_bogey_cap,
    calculate_course_handicap,
    calculate_stableford_points,
    detect_scoring_anomalies,
    process_round,
    compute_new_handicap_index,
)


class ScorecardController:

    # ─────────────────────────────────────────────────────────────
    #  SUBMIT SCORECARD (SYNC)
    #  Called by POST /scorecard/sync
    #  STUDENT only (with consent_required enforced at route level)
    #
    #  Full pipeline in one atomic transaction:
    #    1. Validate tee exists
    #    2. Build hole_scores array from submitted holes
    #    3. Apply Net Double Bogey cap per hole
    #    4. Run process_round() through WHS engine
    #    5. Run detect_scoring_anomalies() for coach review flag
    #    6. Save Scorecard + all HoleScore records
    #    7. If qualifying, recalculate Handicap Index
    #    8. Update user.current_hcp_index
    #    9. Commit entire transaction atomically
    #   10. Return scorecard + new handicap index
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def submit_scorecard(student_id: str, data: dict) -> dict:
        """
        Submit a round scorecard through the full WHS 2024 pipeline.

        Args:
            student_id: UUID string of the logged-in student
            data: dict from request body containing:
                tee_id       string   required  UUID of the tee played
                holes_played int      required  9–18
                gross_score  int      required  total strokes
                hole_scores  list     required  per-hole breakdown
                format_type  string   optional  default 'strokeplay_casual'
                pcc          int      optional  default 0
                played_at    string   optional  ISO date, defaults to today
                notes        string   optional  student notes

        Returns:
            dict: { scorecard, new_handicap_index, anomaly_report }

        Raises:
            ValueError:    invalid input or tee not found
            PermissionError: student consent not verified (minor)
        """

        # ── Parse and validate basic fields ──────────────────────
        tee_id_str   = data.get('tee_id', '').strip()
        holes_played = int(data.get('holes_played', 18))
        gross_score  = int(data.get('gross_score', 0))
        holes_data   = data.get('hole_scores', [])
        format_type  = data.get('format_type', 'strokeplay_casual')
        pcc          = int(data.get('pcc', 0))
        notes        = data.get('notes', '').strip() or None
        played_at_str = data.get('played_at', None)

        if not tee_id_str:
            raise ValueError("tee_id is required.")

        if gross_score <= 0:
            raise ValueError("gross_score must be greater than 0.")

        if not holes_data or not isinstance(holes_data, list):
            raise ValueError(
                "hole_scores is required and must be a list of hole objects."
            )

        if len(holes_data) != holes_played:
            raise ValueError(
                f"hole_scores contains {len(holes_data)} holes "
                f"but holes_played is {holes_played}. They must match."
            )

        # ── Parse played_at ───────────────────────────────────────
        if played_at_str:
            try:
                played_at = datetime.date.fromisoformat(played_at_str)
            except ValueError:
                raise ValueError(
                    "played_at must be a valid ISO date (YYYY-MM-DD)."
                )
        else:
            played_at = datetime.date.today()

        # ── Fetch student ─────────────────────────────────────────
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID.")

        student = User.query.filter_by(id=sid, is_active=True).first()
        if not student:
            raise ValueError("Student not found.")

        # ── Fetch tee + course data ───────────────────────────────
        try:
            tid = uuid.UUID(tee_id_str)
        except (ValueError, AttributeError):
            raise ValueError("Invalid tee_id format.")

        tee = Tee.query.filter_by(id=tid).first()
        if not tee:
            raise ValueError("Tee not found.")

        # ── Fetch all hole definitions for this tee ───────────────
        # We need par and stroke_index for every hole submitted
        hole_defs = {
            h.hole_number: h
            for h in Hole.query.filter_by(tee_id=tid).all()
        }

        # ── Build validated hole_scores array ─────────────────────
        # This is what the engine functions expect:
        # [{ hole_number, strokes, par, stroke_index }]
        validated_holes = []
        submitted_hole_numbers = []

        for i, h in enumerate(holes_data):
            hole_number = int(h.get('hole_number', 0))
            strokes     = int(h.get('strokes', 0))

            if hole_number < 1 or hole_number > 18:
                raise ValueError(
                    f"Row {i+1}: hole_number must be between 1 and 18."
                )

            if strokes < 1:
                raise ValueError(
                    f"Hole {hole_number}: strokes must be at least 1."
                )

            if hole_number in submitted_hole_numbers:
                raise ValueError(
                    f"Duplicate hole_number {hole_number} in hole_scores."
                )

            submitted_hole_numbers.append(hole_number)

            # Get par and stroke_index from the Hole definition
            hole_def = hole_defs.get(hole_number)
            if not hole_def:
                raise ValueError(
                    f"Hole {hole_number} not found for this tee. "
                    f"Ensure all holes are defined before submitting scores."
                )

            validated_holes.append({
                'hole_number' : hole_number,
                'strokes'     : strokes,
                'par'         : hole_def.par,
                'stroke_index': hole_def.stroke_index,
                'hole_id'     : hole_def.id,
            })

        # ── Step 1: Calculate course handicap ─────────────────────
        # Needed before NDB cap so we know strokes received per hole
        course_hcp = calculate_course_handicap(
            hcp_index     = float(student.current_hcp_index),
            slope_rating  = tee.slope_rating,
            course_rating = float(tee.course_rating),
            par           = tee.par,
        )

        # ── Step 2: Apply Net Double Bogey cap ────────────────────
        adjusted_gross = apply_net_double_bogey_cap(
            hole_scores     = validated_holes,
            course_handicap = course_hcp,
        )

        # ── Step 3: Run WHS engine pipeline ──────────────────────
        round_result = process_round(
            gross_score   = adjusted_gross,
            holes_played  = holes_played,
            hcp_index     = float(student.current_hcp_index),
            course_rating = float(tee.course_rating),
            slope_rating  = tee.slope_rating,
            par           = tee.par,
            format_type   = format_type,
            pcc           = pcc,
        )

        # ── Step 4: Run anomaly detection ─────────────────────────
        anomaly_report = detect_scoring_anomalies(
            hole_scores = validated_holes,
            hcp_index   = float(student.current_hcp_index),
        )

        # ── Step 5: Build Scorecard record ────────────────────────
        scorecard = Scorecard(
            student_id         = sid,
            tee_id             = tid,
            played_at          = played_at,
            format_type        = format_type,
            holes_played       = holes_played,
            gross_score        = gross_score,
            adjusted_gross     = round_result['adjusted_gross'],
            score_differential = round_result['score_differential'],
            course_handicap    = round_result['course_handicap'],
            playing_handicap   = round_result['playing_handicap'],
            pcc                = pcc,
            is_qualifying      = round_result['is_qualifying'],
            is_verified        = False,
            anomaly_severity   = anomaly_report['severity'],
            notes              = notes,
        )

        db.session.add(scorecard)
        db.session.flush()   # get scorecard.id before saving hole_scores

        # ── Step 6: Build and save HoleScore records ──────────────
        for vh in validated_holes:
            # Calculate per-hole strokes received
            si               = vh['stroke_index']
            strokes_received = 0
            if course_hcp >= si:
                strokes_received = 1
            if course_hcp >= (si + 18):
                strokes_received = 2

            # Apply NDB cap per hole
            ndb_cap          = vh['par'] + 2 + strokes_received
            adjusted_strokes = min(vh['strokes'], ndb_cap)

            # Stableford points (calculated for all rounds, stored regardless)
            stableford_pts = calculate_stableford_points(
                gross_strokes    = vh['strokes'],
                par              = vh['par'],
                strokes_received = strokes_received,
            )

            hole_score = HoleScore(
                scorecard_id      = scorecard.id,
                hole_id           = vh['hole_id'],
                hole_number       = vh['hole_number'],
                par               = vh['par'],
                stroke_index      = vh['stroke_index'],
                strokes           = vh['strokes'],
                adjusted_strokes  = adjusted_strokes,
                strokes_received  = strokes_received,
                stableford_points = stableford_pts,
            )
            db.session.add(hole_score)

        # ── Step 7: Update Handicap Index (qualifying rounds only) ─
        new_hcp_index = float(student.current_hcp_index)

        if round_result['is_qualifying'] and round_result['score_differential']:

            # Fetch last 20 qualifying differentials including this new one
            recent_scorecards = (
                Scorecard.query
                .filter_by(student_id=sid, is_qualifying=True)
                .filter(Scorecard.score_differential.isnot(None))
                .order_by(Scorecard.played_at.desc())
                .limit(19)   # 19 existing + 1 new = 20
                .all()
            )

            existing_diffs = [
                float(s.score_differential)
                for s in recent_scorecards
            ]

            # Prepend the new differential (newest first)
            all_diffs = [round_result['score_differential']] + existing_diffs

            # Compute new index via WHS engine
            new_index = compute_new_handicap_index(all_diffs)
            new_hcp_index = float(new_index)

            # Update the student's profile
            student.current_hcp_index = new_index
            student.updated_at = datetime.datetime.utcnow()

        # ── Step 8: Commit everything atomically ──────────────────
        db.session.commit()

        return {
            'scorecard'        : scorecard.to_dict(include_holes=True),
            'new_handicap_index': new_hcp_index,
            'anomaly_report'   : anomaly_report,
        }

    # ─────────────────────────────────────────────────────────────
    #  GET SCORECARD HISTORY
    #  Called by GET /scorecard/history
    #  STUDENT → their own | COACH → their academy students | ADMIN → all
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_history(
        student_id:    str,
        qualifying_only: bool = False,
        limit:         int  = 20,
        offset:        int  = 0,
    ) -> dict:
        """
        Fetch scorecard history for a student.

        Args:
            student_id:      UUID string
            qualifying_only: if True, returns only qualifying rounds
            limit:           max records per page (default 20)
            offset:          pagination offset

        Returns:
            dict: { scorecards, total, limit, offset }
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID.")

        query = Scorecard.query.filter_by(student_id=sid)

        if qualifying_only:
            query = query.filter_by(is_qualifying=True)

        total      = query.count()
        scorecards = (
            query
            .order_by(Scorecard.played_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        return {
            'scorecards': [s.to_dict(include_holes=False) for s in scorecards],
            'total'     : total,
            'limit'     : limit,
            'offset'    : offset,
        }

    # ─────────────────────────────────────────────────────────────
    #  GET SINGLE SCORECARD
    #  Called by GET /scorecard/<scorecard_id>
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_scorecard(scorecard_id: str, requesting_user_id: str) -> Scorecard:
        """
        Fetch a single scorecard with all hole scores.

        Access rules enforced here:
          - STUDENT: can only view their own scorecards
          - COACH/ADMIN: can view any scorecard

        Args:
            scorecard_id:        UUID string
            requesting_user_id:  UUID string of the caller

        Returns:
            Scorecard object

        Raises:
            ValueError:    not found
            PermissionError: student trying to view another's scorecard
        """
        try:
            scid = uuid.UUID(scorecard_id)
            ruid = uuid.UUID(requesting_user_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid scorecard or user ID.")

        scorecard = Scorecard.query.filter_by(id=scid).first()
        if not scorecard:
            raise ValueError("Scorecard not found.")

        # Check access: student can only see own scorecards
        requester = User.query.filter_by(id=ruid, is_active=True).first()
        if not requester:
            raise ValueError("Requesting user not found.")

        if (
            requester.role == UserRole.STUDENT
            and scorecard.student_id != ruid
        ):
            raise PermissionError(
                "You can only view your own scorecards."
            )

        return scorecard

    # ─────────────────────────────────────────────────────────────
    #  VERIFY SCORECARD
    #  Called by PATCH /scorecard/<scorecard_id>/verify
    #  COACH and ADMIN only — enforced at route level
    #
    #  Coach reviews an anomaly-flagged or standard round and
    #  marks it as verified. Optionally adds notes.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def verify_scorecard(
        scorecard_id: str,
        coach_id:     str,
        notes:        Optional[str] = None,
    ) -> Scorecard:
        """
        Mark a scorecard as verified by a coach.

        Args:
            scorecard_id: UUID string of the scorecard
            coach_id:     UUID string of the verifying coach/admin
            notes:        optional coach comments

        Returns:
            Updated Scorecard object

        Raises:
            ValueError: scorecard not found or already verified
        """
        try:
            scid = uuid.UUID(scorecard_id)
            cid  = uuid.UUID(coach_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid scorecard or coach ID.")

        scorecard = Scorecard.query.filter_by(id=scid).first()
        if not scorecard:
            raise ValueError("Scorecard not found.")

        if scorecard.is_verified:
            raise ValueError(
                "This scorecard has already been verified."
            )

        scorecard.is_verified  = True
        scorecard.verified_by  = cid
        scorecard.verified_at  = datetime.datetime.utcnow()
        scorecard.updated_at   = datetime.datetime.utcnow()

        if notes:
            scorecard.notes = notes.strip()

        db.session.commit()

        return scorecard

    # ─────────────────────────────────────────────────────────────
    #  GET PENDING VERIFICATION
    #  Called by GET /scorecard/pending
    #  COACH and ADMIN only
    #
    #  Returns all unverified scorecards sorted by anomaly severity
    #  so coaches review high-risk rounds first.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_pending_verification(limit: int = 50) -> list:
        """
        Return all unverified scorecards, highest anomaly severity first.
        Used by the coach dashboard for round review workflow.

        Returns:
            list of scorecard dicts with anomaly details
        """
        # Order: high → medium → low → None severity
        severity_order = db.case(
            (Scorecard.anomaly_severity == 'high',   1),
            (Scorecard.anomaly_severity == 'medium', 2),
            (Scorecard.anomaly_severity == 'low',    3),
            else_=4
        )

        scorecards = (
            Scorecard.query
            .filter_by(is_verified=False)
            .filter(Scorecard.is_qualifying == True)
            .order_by(severity_order, Scorecard.played_at.desc())
            .limit(limit)
            .all()
        )

        return [s.to_dict(include_holes=False) for s in scorecards]

    # ─────────────────────────────────────────────────────────────
    #  GET DIFFERENTIALS FOR HANDICAP CHART
    #  Called by GET /scorecard/differentials/<student_id>
    #  Used by the React Native Handicap Progression chart
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_differentials(student_id: str, limit: int = 20) -> list:
        """
        Return the most recent qualifying differentials for a student.
        Used to plot the Handicap Index trend chart in the mobile app.

        Returns:
            list of dicts: { played_at, score_differential, is_verified }
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID.")

        scorecards = (
            Scorecard.query
            .filter_by(student_id=sid, is_qualifying=True)
            .filter(Scorecard.score_differential.isnot(None))
            .order_by(Scorecard.played_at.desc())
            .limit(limit)
            .all()
        )

        return [
            {
                'played_at'         : s.played_at.isoformat(),
                'score_differential': float(s.score_differential),
                'is_verified'       : s.is_verified,
                'format_type'       : s.format_type,
                'holes_played'      : s.holes_played,
            }
            for s in scorecards
        ]