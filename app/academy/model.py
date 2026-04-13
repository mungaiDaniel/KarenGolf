import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Text,
    Boolean, ForeignKey, UniqueConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


class Academy( db.Model):
    """
    Represents a golf academy within Karen Country Club.

    An Academy is the central hub of the platform:
      - Has many Coaches    (via AcademyCoach)
      - Has many Students   (via AcademyMember)
      - Has many Channels   (chat rooms)
      - Has many Events     (classes, clinics, tournaments)
      - Has a Leaderboard   (handicap ranking of its students)

    KCC can have multiple academies:
      e.g. 'Elite Squad', 'Junior Development', 'Beginners Academy'
    """

    __tablename__ = 'academies'

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Identity ──────────────────────────────────────────────────
    name = Column(
        String(150),
        nullable=False,
        unique=True
    )

    # Location within KCC premises
    # e.g. 'Main Course', 'Practice Range', 'Putting Green'
    location = Column(
        String(150),
        nullable=True
    )

    description = Column(
        Text,
        nullable=True
    )

    # Contact email for this academy
    contact_email = Column(
        String(120),
        nullable=True
    )

    # Whether this academy is actively enrolling students
    is_active = Column(
        Boolean,
        default=True,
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
    # Academy → many AcademyCoach records
    coaches = relationship(
        'AcademyCoach',
        back_populates='academy',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    # Academy → many AcademyMember records
    members = relationship(
        'AcademyMember',
        back_populates='academy',
        cascade='all, delete-orphan',
        lazy='dynamic'
    )

    def to_dict(
        self,
        include_coaches: bool = False,
        include_members: bool = False
    ) -> dict:
        data = {
            'id'           : str(self.id),
            'name'         : self.name,
            'location'     : self.location,
            'description'  : self.description,
            'contact_email': self.contact_email,
            'is_active'    : self.is_active,
            'created_at'   : self.created_at.isoformat(),
            'updated_at'   : self.updated_at.isoformat(),
        }
        if include_coaches:
            data['coaches'] = [
                c.to_dict() for c in self.coaches
            ]
        if include_members:
            data['members'] = [
                m.to_dict() for m in self.members
            ]
        return data

    def __repr__(self):
        return f'<Academy {self.name}>'


# ─────────────────────────────────────────────────────────────────────────────

class AcademyCoach(db.Model):
    """
    Many-to-many join: Academy ↔ Coach (User with role=COACH).

    A coach can belong to multiple academies.
    An academy can have multiple coaches.

    is_head_coach: True for the primary coach of the academy.
    Only one head coach per academy is allowed (enforced in controller).

    This table is referenced by:
      - chat/controllers.py  → coaches can write in academy channels
      - event/controllers.py → coaches can manage academy events
      - scorecard/model.py   → coaches can view academy scorecards
    """

    __tablename__ = 'academy_coaches'

    __table_args__ = (
        UniqueConstraint(
            'academy_id', 'coach_id',
            name='uq_academy_coach'
        ),
    )

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Keys ──────────────────────────────────────────────
    academy_id = Column(
        UUID(as_uuid=True),
        ForeignKey('academies.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    coach_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # ── Role within Academy ───────────────────────────────────────
    is_head_coach = Column(
        Boolean,
        default=False,
        nullable=False
    )

    # ── Timestamps ────────────────────────────────────────────────
    joined_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    academy = relationship(
        'Academy',
        back_populates='coaches'
    )

    coach = relationship(
        'User',
        foreign_keys=[coach_id]
    )

    def to_dict(self) -> dict:
        return {
            'id'           : str(self.id),
            'academy_id'   : str(self.academy_id),
            'coach_id'     : str(self.coach_id),
            'coach_name'   : self.coach.full_name if self.coach else None,
            'is_head_coach': self.is_head_coach,
            'joined_at'    : self.joined_at.isoformat(),
        }

    def __repr__(self):
        return (
            f'<AcademyCoach academy={self.academy_id} '
            f'coach={self.coach_id}>'
        )


# ─────────────────────────────────────────────────────────────────────────────

class AcademyMember(db.Model):
    """
    Many-to-many join: Academy ↔ Student (User with role=STUDENT).

    A student can belong to only ONE academy at a time.
    This is enforced in the controller — attempting to enrol in a
    second academy raises a ValueError.

    This table is referenced by:
      - handicap/controllers.py → leaderboard queries
      - chat/controllers.py     → students can write in academy channels
      - event/controllers.py    → students can RSVP academy events
    """

    __tablename__ = 'academy_members'

    __table_args__ = (
        UniqueConstraint(
            'academy_id', 'student_id',
            name='uq_academy_member'
        ),
    )

    # ── Primary Key ───────────────────────────────────────────────
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False
    )

    # ── Foreign Keys ──────────────────────────────────────────────
    academy_id = Column(
        UUID(as_uuid=True),
        ForeignKey('academies.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )

    # ── Timestamps ────────────────────────────────────────────────
    enrolled_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────
    academy = relationship(
        'Academy',
        back_populates='members'
    )

    student = relationship(
        'User',
        foreign_keys=[student_id]
    )

    def to_dict(self) -> dict:
        return {
            'id'          : str(self.id),
            'academy_id'  : str(self.academy_id),
            'student_id'  : str(self.student_id),
            'student_name': self.student.full_name if self.student else None,
            'hcp_index'   : float(self.student.current_hcp_index)
                            if self.student else None,
            'enrolled_at' : self.enrolled_at.isoformat(),
        }

    def __repr__(self):
        return (
            f'<AcademyMember academy={self.academy_id} '
            f'student={self.student_id}>'
        )