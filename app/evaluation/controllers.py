import uuid
import datetime
from typing import Optional

from sqlalchemy import func

from app.database.database import db
from app.evaluation.model import Evaluation, CoachEvaluation, LEVEL_DESCRIPTIONS
from app.auth.model import User, UserRole


class EvaluationController:

    # ─────────────────────────────────────────────────────────────
    #  SUBMIT EVALUATION  (COACH → STUDENT)
    #  Called by POST /evaluation/
    #  COACH only — enforced at route level
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def submit_evaluation(coach_id: str, data: dict) -> Evaluation:
        """
        Submit a Level 1–8 formal evaluation for a student.

        Args:
            coach_id: UUID string of the submitting coach
            data: dict from request body:
                student_id         string  required
                level              int     required  1–8
                technical_metrics  dict    required
                etiquette_passed   bool    optional  default False
                rules_passed       bool    optional  default False
                passed             bool    optional  default False
                remarks            string  optional

        Returns:
            Saved Evaluation object

        Raises:
            ValueError: invalid input or student/coach not found
        """
        student_id_str = data.get('student_id', '').strip()
        level          = data.get('level')
        metrics        = data.get('technical_metrics', {})
        etiquette      = bool(data.get('etiquette_passed', False))
        rules          = bool(data.get('rules_passed', False))
        passed         = bool(data.get('passed', False))
        remarks        = data.get('remarks', '').strip() or None

        # ── Validate UUIDs ────────────────────────────────────────
        try:
            cid = uuid.UUID(coach_id)
            sid = uuid.UUID(student_id_str)
        except (ValueError, AttributeError):
            raise ValueError("Invalid coach ID or student ID format.")

        # ── Validate level ────────────────────────────────────────
        if level is None:
            raise ValueError("level is required.")
        try:
            level = int(level)
        except (TypeError, ValueError):
            raise ValueError("level must be an integer.")

        if not (1 <= level <= 8):
            raise ValueError(
                f"level must be between 1 and 8. "
                f"Got {level}. KGU Junior track has 8 levels."
            )

        # ── Validate metrics is a dict ────────────────────────────
        if not isinstance(metrics, dict):
            raise ValueError(
                "technical_metrics must be a JSON object (dict)."
            )

        # ── Verify coach exists ───────────────────────────────────
        coach = User.query.filter_by(
            id=cid, is_active=True, role=UserRole.COACH
        ).first()
        if not coach:
            raise ValueError("Coach not found or user is not a COACH.")

        # ── Verify student exists ─────────────────────────────────
        student = User.query.filter_by(
            id=sid, is_active=True, role=UserRole.STUDENT
        ).first()
        if not student:
            raise ValueError("Student not found.")

        # ── Build and save ────────────────────────────────────────
        evaluation = Evaluation(
            student_id        = sid,
            coach_id          = cid,
            level             = level,
            technical_metrics = metrics,
            etiquette_passed  = etiquette,
            rules_passed      = rules,
            passed            = passed,
            remarks           = remarks,
            evaluated_on      = datetime.datetime.utcnow(),
        )

        db.session.add(evaluation)
        db.session.commit()

        return evaluation

    # ─────────────────────────────────────────────────────────────
    #  GET STUDENT EVALUATIONS
    #  Called by GET /evaluation/student/<student_id>
    #  STUDENT (own) | COACH | PARENT (child) | ADMIN
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_student_evaluations(
        student_id: str,
        level:      Optional[int] = None,
    ) -> dict:
        """
        Return all evaluations for a student, optionally filtered by level.

        Also returns a progression summary showing which levels
        have been passed — used by the mobile app dashboard.

        Args:
            student_id: UUID string
            level:      optional filter (1–8)

        Returns:
            dict: { evaluations, progression_summary, highest_level_passed }
        """
        try:
            sid = uuid.UUID(student_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid student ID format.")

        student = User.query.filter_by(id=sid, is_active=True).first()
        if not student:
            raise ValueError("Student not found.")

        query = Evaluation.query.filter_by(student_id=sid)

        if level is not None:
            if not (1 <= level <= 8):
                raise ValueError("level filter must be between 1 and 8.")
            query = query.filter_by(level=level)

        evaluations = query.order_by(
            Evaluation.level.asc(),
            Evaluation.evaluated_on.desc()
        ).all()

        # ── Progression summary ───────────────────────────────────
        # Which levels has the student passed?
        # A level is "passed" if at least one evaluation at that level
        # has passed=True.
        passed_levels = set()
        level_attempts = {}

        for ev in evaluations:
            if ev.level not in level_attempts:
                level_attempts[ev.level] = 0
            level_attempts[ev.level] += 1
            if ev.passed:
                passed_levels.add(ev.level)

        highest_passed = max(passed_levels) if passed_levels else 0

        progression = []
        for lvl in range(1, 9):
            progression.append({
                'level'      : lvl,
                'description': LEVEL_DESCRIPTIONS.get(lvl, ''),
                'passed'     : lvl in passed_levels,
                'attempts'   : level_attempts.get(lvl, 0),
                'status'     : (
                    'passed'    if lvl in passed_levels else
                    'attempted' if lvl in level_attempts else
                    'locked'    if lvl > highest_passed + 1 else
                    'available'
                ),
            })

        return {
            'student_id'          : str(sid),
            'full_name'           : student.full_name,
            'evaluations'         : [e.to_dict() for e in evaluations],
            'progression_summary' : progression,
            'highest_level_passed': highest_passed,
            'total_evaluations'   : len(evaluations),
        }

    # ─────────────────────────────────────────────────────────────
    #  GET SINGLE EVALUATION
    #  Called by GET /evaluation/<evaluation_id>
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_evaluation(
        evaluation_id:     str,
        requesting_user_id: str,
        requesting_role:    str,
    ) -> Evaluation:
        """
        Fetch a single evaluation by ID.
        Access control:
          - STUDENT: own evaluations only
          - COACH: evaluations they conducted
          - PARENT: their child's evaluations
          - ADMIN: any evaluation

        Raises:
            ValueError:    not found
            PermissionError: access denied
        """
        try:
            eid = uuid.UUID(evaluation_id)
            rid = uuid.UUID(requesting_user_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid evaluation or user ID format.")

        evaluation = Evaluation.query.filter_by(id=eid).first()
        if not evaluation:
            raise ValueError("Evaluation not found.")

        # ── Access control ────────────────────────────────────────
        if requesting_role == 'STUDENT':
            if evaluation.student_id != rid:
                raise PermissionError(
                    "You can only view your own evaluations."
                )
        elif requesting_role == 'COACH':
            if evaluation.coach_id != rid:
                raise PermissionError(
                    "You can only view evaluations you conducted."
                )
        elif requesting_role == 'PARENT':
            from app.consent.model import ParentChildMap
            link = ParentChildMap.query.filter_by(
                parent_id=rid,
                child_id=evaluation.student_id
            ).first()
            if not link:
                raise PermissionError(
                    "You can only view your child's evaluations."
                )

        return evaluation

    # ─────────────────────────────────────────────────────────────
    #  UPDATE EVALUATION
    #  Called by PATCH /evaluation/<evaluation_id>
    #  COACH only — can only update their own evaluations
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def update_evaluation(
        evaluation_id: str,
        coach_id:      str,
        data:          dict,
    ) -> Evaluation:
        """
        Update an existing evaluation.
        Only the coach who created it can update it.

        Raises:
            ValueError:    not found or invalid input
            PermissionError: different coach trying to edit
        """
        try:
            eid = uuid.UUID(evaluation_id)
            cid = uuid.UUID(coach_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid evaluation or coach ID format.")

        evaluation = Evaluation.query.filter_by(id=eid).first()
        if not evaluation:
            raise ValueError("Evaluation not found.")

        if evaluation.coach_id != cid:
            raise PermissionError(
                "You can only edit evaluations you conducted."
            )

        # ── Apply updates ─────────────────────────────────────────
        updatable = [
            'technical_metrics', 'etiquette_passed',
            'rules_passed', 'passed', 'remarks'
        ]
        for field in updatable:
            if field in data:
                value = data[field]
                if field == 'technical_metrics' and not isinstance(value, dict):
                    raise ValueError("technical_metrics must be a JSON object.")
                if field == 'remarks':
                    value = value.strip() if value else None
                setattr(evaluation, field, value)

        evaluation.updated_at = datetime.datetime.utcnow()
        db.session.commit()

        return evaluation


# ─────────────────────────────────────────────────────────────────────────────


class CoachEvaluationController:

    # ─────────────────────────────────────────────────────────────
    #  SUBMIT ANONYMOUS COACH RATING
    #  Called by POST /evaluation/coach-rating
    #  STUDENT and PARENT only
    #
    #  CRITICAL ANONYMITY RULE:
    #    author_id is stored but NEVER returned to the coach.
    #    Only ADMIN can see individual reviews with author_id.
    #    Coaches only ever see their aggregate average.
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def submit_coach_rating(author_id: str, data: dict) -> CoachEvaluation:
        """
        Submit an anonymous rating for a coach.

        Args:
            author_id: UUID string of submitter (student or parent)
            data: dict:
                coach_id  string  required
                rating    int     required  1–5
                feedback  string  optional

        Returns:
            Saved CoachEvaluation object

        Raises:
            ValueError: invalid input, coach not found, or duplicate
        """
        coach_id_str = data.get('coach_id', '').strip()
        rating       = data.get('rating')
        feedback     = data.get('feedback', '').strip() or None

        try:
            aid = uuid.UUID(author_id)
            cid = uuid.UUID(coach_id_str)
        except (ValueError, AttributeError):
            raise ValueError("Invalid author or coach ID format.")

        # ── Validate rating ───────────────────────────────────────
        if rating is None:
            raise ValueError("rating is required.")
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            raise ValueError("rating must be an integer.")

        if not (1 <= rating <= 5):
            raise ValueError("rating must be between 1 and 5.")

        # ── Verify coach exists ───────────────────────────────────
        coach = User.query.filter_by(
            id=cid, is_active=True, role=UserRole.COACH
        ).first()
        if not coach:
            raise ValueError("Coach not found or user is not a COACH.")

        # ── One review per author per coach ───────────────────────
        # Prevent spamming the same coach with multiple reviews
        existing = CoachEvaluation.query.filter_by(
            author_id=aid,
            coach_id=cid
        ).first()
        if existing:
            raise ValueError(
                "You have already submitted a rating for this coach. "
                "Each person can rate a coach only once."
            )

        # ── Save ──────────────────────────────────────────────────
        coach_eval = CoachEvaluation(
            coach_id  = cid,
            author_id = aid,
            rating    = rating,
            feedback  = feedback,
        )

        db.session.add(coach_eval)
        db.session.commit()

        # Return WITHOUT author_id in the serialised response
        return coach_eval

    # ─────────────────────────────────────────────────────────────
    #  GET COACH AGGREGATE RATINGS
    #  Called by GET /evaluation/coach-rating/<coach_id>
    #
    #  COACH role → aggregate only (avg + count) — no author_id ever
    #  ADMIN role → full individual reviews with author_id
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_coach_ratings(
        coach_id:       str,
        requesting_role: str,
    ) -> dict:
        """
        Return coach ratings based on caller's role.

        COACH:  aggregate only (average_rating, total_reviews)
        ADMIN:  full individual reviews including author_id

        Args:
            coach_id:        UUID string of the coach
            requesting_role: role string from JWT claim

        Returns:
            dict with aggregates, and individual reviews for ADMIN only

        Raises:
            ValueError: coach not found
        """
        try:
            cid = uuid.UUID(coach_id)
        except (ValueError, AttributeError):
            raise ValueError("Invalid coach ID format.")

        coach = User.query.filter_by(
            id=cid, is_active=True, role=UserRole.COACH
        ).first()
        if not coach:
            raise ValueError("Coach not found.")

        # ── Aggregate metrics (safe for all roles) ────────────────
        aggregate = db.session.query(
            func.avg(CoachEvaluation.rating).label('average_rating'),
            func.count(CoachEvaluation.id).label('total_reviews'),
            func.min(CoachEvaluation.rating).label('lowest_rating'),
            func.max(CoachEvaluation.rating).label('highest_rating'),
        ).filter_by(coach_id=cid).first()

        avg_rating    = round(float(aggregate.average_rating), 2) \
                        if aggregate.average_rating else 0.0
        total_reviews = aggregate.total_reviews or 0
        lowest        = aggregate.lowest_rating or 0
        highest       = aggregate.highest_rating or 0

        # ── Rating distribution (safe for all roles) ──────────────
        distribution = {}
        for star in range(1, 6):
            count = CoachEvaluation.query.filter_by(
                coach_id=cid, rating=star
            ).count()
            distribution[str(star)] = count

        result = {
            'coach_id'        : str(cid),
            'coach_name'      : coach.full_name,
            'average_rating'  : avg_rating,
            'total_reviews'   : total_reviews,
            'lowest_rating'   : lowest,
            'highest_rating'  : highest,
            'rating_distribution': distribution,
        }

        # ── ADMIN ONLY: include individual reviews with author_id ──
        if requesting_role == 'ADMIN':
            reviews = CoachEvaluation.query.filter_by(
                coach_id=cid
            ).order_by(
                CoachEvaluation.created_at.desc()
            ).all()
            result['reviews'] = [
                r.to_dict(include_author=True) for r in reviews
            ]

        return result

    # ─────────────────────────────────────────────────────────────
    #  GET ALL COACH RATINGS SUMMARY (ADMIN DASHBOARD)
    #  Called by GET /evaluation/coach-rating/all
    #  ADMIN only
    # ─────────────────────────────────────────────────────────────

    @staticmethod
    def get_all_coach_ratings_summary() -> list:
        """
        Return aggregate rating summary for ALL coaches.
        Used by the Admin Dashboard to monitor coach performance.

        Returns:
            list of dicts sorted by average_rating descending
        """
        coaches = User.query.filter_by(
            role=UserRole.COACH, is_active=True
        ).all()

        summaries = []
        for coach in coaches:
            aggregate = db.session.query(
                func.avg(CoachEvaluation.rating).label('avg'),
                func.count(CoachEvaluation.id).label('total'),
            ).filter_by(coach_id=coach.id).first()

            summaries.append({
                'coach_id'      : str(coach.id),
                'coach_name'    : coach.full_name,
                'average_rating': round(float(aggregate.avg), 2)
                                  if aggregate.avg else 0.0,
                'total_reviews' : aggregate.total or 0,
            })

        # Sort by average descending (best coach first)
        summaries.sort(key=lambda x: x['average_rating'], reverse=True)
        return summaries