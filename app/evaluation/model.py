import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Integer,
    Boolean, Text, ForeignKey, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


# ─────────────────────────────────────────────────────────────────────────────
#  LEVEL DEFINITIONS (KGU Junior Development Track)
#
#  Levels 1–8 map to the Kenyan Golf Union's junior development
#  programme. Each level has target scores and skills that a coach
#  assesses. technical_metrics stores the level-specific scores
#  as JSONB — flexible enough for different criteria per level.
#
#  Level 1–2 : Beginner    — basic grip, stance, putting 5/10
#  Level 3–4 : Developing  — chipping, 9-hole play, etiquette
#  Level 5–6 : Intermediate — full swing, course management
#  Level 7–8 : Advanced    — competition play, WHS compliance
# ─────────────────────────────────────────────────────────────────────────────

LEVEL_DESCRIPTIONS = {
    1: 'Beginner — Grip, posture, putting (5/10)',
    2: 'Beginner+ — Short game intro, pace of play',
    3: 'Developing — Chipping, 9-hole play, basic rules',
    4: 'Developing+ — Water hazard rules, bunker play',
    5: 'Intermediate — Full swing, iron play, course management',
    6: 'Intermediate+ — On-course scoring, WHS intro',
    7: 'Advanced — Competition play, handicap registered',
    8: 'Elite — KGU squad eligible, full WHS compliance',
}


class Evaluation(db.Model):
    """
    Represents a formal Level-based assessment conducted by a COACH
    on a STUDENT within the KGU Junior Development Programme.

    A student progresses from Level 1 to Level 8 through these
    evaluations. Each evaluation captures:
      - The level being assessed (1–8)
      - Technical metrics (putting score, chipping, long game etc.)
        stored as JSONB — flexible per level
      - Etiquette and rules knowledge checkboxes
      - Coach remarks
      - Whether the student passed this level

    The JSONB technical_metrics field stores level-specific data:
    Example for Level 1:
      {
        "putting_score": 7,
        "putting_target": 5,
        "grip_correct": true,
        "stance_correct": true,
        "follow_through": false
      }

    Example for Level 5:
      {
        "iron_accuracy": 6,
        "driver_consistency": 4,
        "course_management_score": 3,
        "bunker_escapes": 2,
        "target_score": 72
      }

    SECURITY NOTE:
      - COACH can create evaluations for students in their academy
      - STUDENT can read their own evaluations only
      - PARENT can read their child's evaluations
      - ADMIN has full access
      - author_id is always visible (not anonymous — this is a formal assessment)
    """

    __tablename__ = 'evaluations'

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Keys ──────────────────────────────────────────────
    # Student being evaluated
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # Coach conducting the evaluation
    coach_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # ── Evaluation Level ──────────────────────────────────────────
    # Must be 1–8 per KGU Junior Development Track
    level = Column(
        Integer,
        nullable=False
    )

    __table_args__ = (
        CheckConstraint('level >= 1 AND level <= 8', name='check_level_range'),
    )

    # ── Technical Metrics (JSONB) ─────────────────────────────────
    # Stores level-specific skill assessment data.
    # Schema varies per level — see LEVEL_DESCRIPTIONS above.
    # Always a dict — never null (use empty dict {} if no metrics).
    technical_metrics = Column(
        JSONB,
        nullable=False,
        default=dict
    )

    # ── Etiquette & Rules Assessment ──────────────────────────────
    # These are the checkbox fields from the EvaluationWizard UI
    etiquette_passed  = Column(Boolean, default=False, nullable=False)
    rules_passed      = Column(Boolean, default=False, nullable=False)

    # ── Outcome ───────────────────────────────────────────────────
    # Whether the student passed this level evaluation
    # True  → student advances to next level
    # False → student needs more practice, re-evaluation required
    passed = Column(
        Boolean,
        default=False,
        nullable=False
    )

    # ── Coach Remarks ─────────────────────────────────────────────
    # Free-text notes from the coach about the student's performance
    # and specific areas for improvement.
    remarks = Column(
        Text,
        nullable=True
    )

    # ── Date of Evaluation ────────────────────────────────────────
    evaluated_on = Column(
        DateTime,
        default=datetime.datetime.utcnow,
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
    student = relationship(
        'User',
        foreign_keys=[student_id],
        back_populates='evaluations_received'
    )

    coach = relationship(
        'User',
        foreign_keys=[coach_id],
        back_populates='evaluations_given'
    )

    def to_dict(self) -> dict:
        return {
            'id'               : str(self.id),
            'student_id'       : str(self.student_id),
            'coach_id'         : str(self.coach_id),
            'level'            : self.level,
            'level_description': LEVEL_DESCRIPTIONS.get(self.level, ''),
            'technical_metrics': self.technical_metrics,
            'etiquette_passed' : self.etiquette_passed,
            'rules_passed'     : self.rules_passed,
            'passed'           : self.passed,
            'remarks'          : self.remarks,
            'evaluated_on'     : self.evaluated_on.isoformat(),
            'created_at'       : self.created_at.isoformat(),
            'updated_at'       : self.updated_at.isoformat(),
        }

    def __repr__(self):
        return (
            f'<Evaluation student={self.student_id} '
            f'level={self.level} passed={self.passed}>'
        )


# ─────────────────────────────────────────────────────────────────────────────

class CoachEvaluation(db.Model):
    """
    Anonymous feedback submitted by STUDENTS or PARENTS
    rating a COACH's performance.

    ANONYMITY RULES (critical — from blueprint):
      - author_id is stored in the database for ADMIN audit trail
      - COACHES can NEVER see the author_id of their own reviews
      - COACHES only see their aggregate average rating and total count
      - Only ADMINS can query individual reviews with author_id
      - The route enforces this by returning different serialisations
        based on the requesting user's role

    This is enforced at TWO levels:
      1. Controller: get_coach_ratings() returns only aggregates for COACH role
      2. to_dict(include_author=False) default hides author_id

    Rating scale: 1–5 stars
    """

    __tablename__ = 'coach_evaluations'

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Keys ──────────────────────────────────────────────
    # The coach being rated
    coach_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # The person who submitted this review
    # NEVER exposed to the coach — only to ADMIN
    author_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False
    )

    # ── Rating ────────────────────────────────────────────────────
    # 1–5 star rating
    rating = Column(
        Integer,
        nullable=False
    )

    __table_args__ = (
        CheckConstraint('rating >= 1 AND rating <= 5', name='check_rating_range'),
    )

    # ── Feedback ─────────────────────────────────────────────────
    # Optional constructive feedback text
    # Never shown to the coach with author attribution
    feedback = Column(
        Text,
        nullable=True
    )

    # ── Timestamps ────────────────────────────────────────────────
    created_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    coach = relationship(
        'User',
        foreign_keys=[coach_id]
    )

    author = relationship(
        'User',
        foreign_keys=[author_id]
    )

    def to_dict(self, include_author: bool = False) -> dict:
        """
        Serialise to dict.

        Args:
            include_author: ADMIN only — set True to include author_id.
                            Never set True for COACH responses.

        Returns:
            dict — author_id omitted unless include_author=True
        """
        data = {
            'id'        : str(self.id),
            'coach_id'  : str(self.coach_id),
            'rating'    : self.rating,
            'feedback'  : self.feedback,
            'created_at': self.created_at.isoformat(),
        }
        # ADMIN ONLY — never expose author to coach
        if include_author:
            data['author_id'] = str(self.author_id)
        return data

    def __repr__(self):
        return (
            f'<CoachEvaluation coach={self.coach_id} '
            f'rating={self.rating}>'
        )