import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Date,
    Integer, Numeric, Boolean, Text,
    ForeignKey
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


class Scorecard(db.Model):
    """
    Represents one complete round of golf played by a student.

    Relationships:
        Scorecard → User    (student who played)
        Scorecard → Tee     (tee set played, holds WHS rating data)
        Scorecard → [HoleScore]  (individual hole-by-hole scores)

    WHS flow:
        1. Student submits gross_score + holes_played + hole_scores array
        2. Controller calls apply_net_double_bogey_cap() → adjusted_gross
        3. Controller calls process_round() → score_differential
        4. Controller calls compute_new_handicap_index() → new index
        5. All values stored here, user.current_hcp_index updated

    is_qualifying:
        True  → counts toward handicap index (>= 9 holes)
        False → saved as practice only, no effect on index

    is_verified:
        False → submitted by student, pending coach review
        True  → coach has reviewed and approved the round
    """

    __tablename__ = 'scorecards'

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Keys ──────────────────────────────────────────────
    # Student who played this round
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # Tee set played — provides course_rating and slope_rating
    # for WHS differential calculation
    # NO CASCADE: deleting a tee must NOT delete scoring history
    tee_id = Column(
        UUID(as_uuid=True),
        ForeignKey('tees.id', ondelete='RESTRICT'),
        nullable=False,
        index=True
    )

    # ── Round Identity ────────────────────────────────────────────
    played_at = Column(
        Date,
        default=datetime.date.today,
        nullable=False,
        index=True
    )

    # Format of play — used by WHS engine for Playing Handicap allowance
    # Values: 'strokeplay_casual', 'strokeplay_competition',
    #         'stableford', 'match_play'
    format_type = Column(
        String(30),
        default='strokeplay_casual',
        nullable=False
    )

    # ── Score Fields ──────────────────────────────────────────────
    # Number of holes completed (9–18 for qualifying, 1–8 practice)
    holes_played = Column(
        Integer,
        nullable=False,
        default=18
    )

    # Original gross score submitted by student (before any cap)
    gross_score = Column(
        Integer,
        nullable=False
    )

    # Gross score AFTER Net Double Bogey cap applied per hole
    # This is what goes into the WHS differential formula
    adjusted_gross = Column(
        Numeric(5, 1),
        nullable=True
    )

    # ── WHS Computed Fields ───────────────────────────────────────
    # Calculated by engine.calculate_score_differential()
    # Stored to 1 decimal place. None if not a qualifying round.
    score_differential = Column(
        Numeric(4, 1),
        nullable=True
    )

    # Player's Course Handicap on this specific tee at time of play
    # Calculated by engine.calculate_course_handicap()
    course_handicap = Column(
        Integer,
        nullable=True
    )

    # Playing Handicap after format allowance applied
    # Calculated by engine.calculate_playing_handicap()
    playing_handicap = Column(
        Integer,
        nullable=True
    )

    # Playing Conditions Calculation applied to this round (-1 to +3)
    # Default 0. Can be updated retroactively by COACH/ADMIN.
    pcc = Column(
        Integer,
        default=0,
        nullable=False
    )

    # ── Qualifying Flag ───────────────────────────────────────────
    # True  → round counts toward handicap index (>= 9 holes)
    # False → practice round (saved but does not affect index)
    is_qualifying = Column(
        Boolean,
        default=True,
        nullable=False
    )

    # ── Verification ──────────────────────────────────────────────
    # False → submitted, pending coach review
    # True  → coach has approved this round
    is_verified = Column(
        Boolean,
        default=False,
        nullable=False
    )

    # Coach who verified this round (nullable — set on approval)
    verified_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True
    )

    verified_at = Column(
        DateTime,
        nullable=True
    )

    # ── Anomaly Detection ─────────────────────────────────────────
    # Result from engine.detect_scoring_anomalies()
    # 'none', 'low', 'medium', 'high'
    anomaly_severity = Column(
        String(10),
        nullable=True
    )

    # Coach/admin notes on this round
    notes = Column(
        Text,
        nullable=True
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
        back_populates='scorecards'
    )

    verifier = relationship(
        'User',
        foreign_keys=[verified_by]
    )

    tee = relationship(
        'Tee',
        back_populates='scorecards'
    )

    # One Scorecard → many HoleScores (cascade: delete hole scores with card)
    hole_scores = relationship(
        'HoleScore',
        back_populates='scorecard',
        cascade='all, delete-orphan',
        order_by='HoleScore.hole_number',
        lazy='dynamic'
    )

    def to_dict(self, include_holes=False) -> dict:
        data = {
            'id'                : str(self.id),
            'student_id'        : str(self.student_id),
            'tee_id'            : str(self.tee_id),
            'played_at'         : self.played_at.isoformat(),
            'format_type'       : self.format_type,
            'holes_played'      : self.holes_played,
            'gross_score'       : self.gross_score,
            'adjusted_gross'    : float(self.adjusted_gross)
                                  if self.adjusted_gross else None,
            'score_differential': float(self.score_differential)
                                  if self.score_differential else None,
            'course_handicap'   : self.course_handicap,
            'playing_handicap'  : self.playing_handicap,
            'pcc'               : self.pcc,
            'is_qualifying'     : self.is_qualifying,
            'is_verified'       : self.is_verified,
            'verified_by'       : str(self.verified_by)
                                  if self.verified_by else None,
            'verified_at'       : self.verified_at.isoformat()
                                  if self.verified_at else None,
            'anomaly_severity'  : self.anomaly_severity,
            'notes'             : self.notes,
            'created_at'        : self.created_at.isoformat(),
            'updated_at'        : self.updated_at.isoformat(),
        }
        if include_holes:
            data['hole_scores'] = [h.to_dict() for h in self.hole_scores]
        return data

    def __repr__(self):
        return (
            f'<Scorecard student={self.student_id} '
            f'played={self.played_at} diff={self.score_differential}>'
        )


# ─────────────────────────────────────────────────────────────────────────────

class HoleScore(db.Model):
    """
    Represents the score for a single hole within a Scorecard.

    Every qualifying Scorecard has 9–18 HoleScore records.
    These are used by the engine for:
      - Net Double Bogey cap calculation (apply_net_double_bogey_cap)
      - Stableford points calculation (calculate_stableford_points)
      - Anomaly detection (detect_scoring_anomalies)

    The hole_id links back to the Hole model which holds
    GeoJSON data (green_center, fairway_geometry etc.) used
    by the React Native MapLibre map.
    """

    __tablename__ = 'hole_scores'

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Keys ──────────────────────────────────────────────
    scorecard_id = Column(
        UUID(as_uuid=True),
        ForeignKey('scorecards.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # Links to the Hole model for par, stroke_index, GeoJSON data
    # NO CASCADE: hole definition must outlive individual scores
    hole_id = Column(
        UUID(as_uuid=True),
        ForeignKey('holes.id', ondelete='RESTRICT'),
        nullable=False
    )

    # ── Score Fields ──────────────────────────────────────────────
    # Denormalised for fast NDB cap calculations without joins
    hole_number  = Column(Integer, nullable=False)  # 1–18
    par          = Column(Integer, nullable=False)  # 3/4/5
    stroke_index = Column(Integer, nullable=False)  # 1–18

    # Raw strokes taken by the student on this hole
    strokes = Column(Integer, nullable=False)

    # Strokes AFTER Net Double Bogey cap applied
    # = min(strokes, par + 2 + strokes_received)
    adjusted_strokes = Column(Integer, nullable=True)

    # Number of handicap strokes received on this specific hole
    # Determined by course_handicap vs stroke_index
    strokes_received = Column(Integer, default=0, nullable=False)

    # Stableford points for this hole (0–5)
    # Calculated by engine.calculate_stableford_points()
    # None for strokeplay-only rounds
    stableford_points = Column(Integer, nullable=True)

    # ── Timestamps ────────────────────────────────────────────────
    created_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    scorecard = relationship(
        'Scorecard',
        back_populates='hole_scores'
    )

    hole = relationship(
        'Hole',
        back_populates='hole_scores'
    )

    def to_dict(self) -> dict:
        return {
            'id'               : str(self.id),
            'scorecard_id'     : str(self.scorecard_id),
            'hole_id'          : str(self.hole_id),
            'hole_number'      : self.hole_number,
            'par'              : self.par,
            'stroke_index'     : self.stroke_index,
            'strokes'          : self.strokes,
            'adjusted_strokes' : self.adjusted_strokes,
            'strokes_received' : self.strokes_received,
            'stableford_points': self.stableford_points,
            'created_at'       : self.created_at.isoformat(),
        }

    def __repr__(self):
        return (
            f'<HoleScore hole={self.hole_number} '
            f'strokes={self.strokes} par={self.par}>'
        )