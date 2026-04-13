import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Date, Integer,
    Boolean, Numeric, Text, ForeignKey, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


class Tournament(Base, db.Model):
    """
    Represents a golf tournament or competition.
    Type OPEN: any eligible student can enter.
    Type ELITE: requires specific handicap index + evaluation level.
    """
    __tablename__ = 'tournaments'
    __table_args__ = (
        CheckConstraint(
            "type IN ('OPEN','ELITE')",
            name='check_tournament_type'
        ),
    )

    id          = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    academy_id  = Column(
        UUID(as_uuid=True),
        ForeignKey('academies.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    created_by  = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True
    )

    title       = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    location    = Column(String(200), nullable=True)
    date        = Column(Date, nullable=False)

    # OPEN | ELITE
    type        = Column(String(10), default='OPEN', nullable=False)

    # Eligibility gates (blueprint: reqHcp, reqLevel)
    # NULL means no requirement for that field
    required_hcp   = Column(Numeric(4, 1), nullable=True)   # max index allowed
    required_level = Column(Integer, nullable=True)          # min eval level

    is_active   = Column(Boolean, default=True, nullable=False)
    created_at  = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at  = Column(
        DateTime, default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow, nullable=False
    )

    academy  = relationship('Academy', foreign_keys=[academy_id])
    creator  = relationship('User', foreign_keys=[created_by])
    entries  = relationship(
        'TournamentEntry', back_populates='tournament',
        cascade='all, delete-orphan', lazy='dynamic'
    )

    def to_dict(self) -> dict:
        return {
            'id'            : str(self.id),
            'academy_id'    : str(self.academy_id),
            'title'         : self.title,
            'description'   : self.description,
            'location'      : self.location,
            'date'          : self.date.isoformat(),
            'type'          : self.type,
            'required_hcp'  : float(self.required_hcp) if self.required_hcp else None,
            'required_level': self.required_level,
            'is_active'     : self.is_active,
            'created_at'    : self.created_at.isoformat(),
            'updated_at'    : self.updated_at.isoformat(),
        }

    def __repr__(self):
        return f'<Tournament {self.title} [{self.type}]>'


class TournamentEntry(Base, db.Model):
    """Student entry into a tournament — created after eligibility check."""
    __tablename__ = 'tournament_entries'
    __table_args__ = (
        UniqueConstraint(
            'tournament_id', 'student_id',
            name='uq_tournament_entry'
        ),
    )

    id            = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tournament_id = Column(
        UUID(as_uuid=True),
        ForeignKey('tournaments.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    student_id    = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    # Snapshot of hcp_index at time of entry — for audit/scoring
    hcp_at_entry  = Column(Numeric(4, 1), nullable=True)
    created_at    = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    tournament = relationship('Tournament', back_populates='entries')
    student    = relationship('User', foreign_keys=[student_id])

    def to_dict(self) -> dict:
        return {
            'id'           : str(self.id),
            'tournament_id': str(self.tournament_id),
            'student_id'   : str(self.student_id),
            'student_name' : self.student.full_name if self.student else None,
            'hcp_at_entry' : float(self.hcp_at_entry) if self.hcp_at_entry else None,
            'created_at'   : self.created_at.isoformat(),
        }