import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Text,
    Boolean, ForeignKey, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


class Event(Base, db.Model):
    """
    Represents a scheduled academy event: classes, clinics, competitions.
    Created by COACH or ADMIN. Students RSVP. Coach marks attendance.
    """
    __tablename__ = 'events'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    academy_id = Column(
        UUID(as_uuid=True),
        ForeignKey('academies.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    created_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'),
        nullable=True
    )

    title       = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    location    = Column(String(200), nullable=True)

    # ISO datetime strings stored as DateTime
    start_time  = Column(DateTime, nullable=False)
    end_time    = Column(DateTime, nullable=False)

    # Event type for the calendar and RSVP eligibility checks
    # CLASS | CLINIC | COMPETITION | OTHER
    event_type  = Column(String(20), default='CLASS', nullable=False)

    is_active   = Column(Boolean, default=True, nullable=False)
    created_at  = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at  = Column(
        DateTime, default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow, nullable=False
    )

    academy      = relationship('Academy', foreign_keys=[academy_id])
    creator      = relationship('User', foreign_keys=[created_by])
    attendances  = relationship(
        'Attendance', back_populates='event',
        cascade='all, delete-orphan', lazy='dynamic'
    )
    rsvps        = relationship(
        'EventRSVP', back_populates='event',
        cascade='all, delete-orphan', lazy='dynamic'
    )

    def to_dict(self) -> dict:
        return {
            'id'         : str(self.id),
            'academy_id' : str(self.academy_id),
            'created_by' : str(self.created_by) if self.created_by else None,
            'title'      : self.title,
            'description': self.description,
            'location'   : self.location,
            'start_time' : self.start_time.isoformat(),
            'end_time'   : self.end_time.isoformat(),
            'event_type' : self.event_type,
            'is_active'  : self.is_active,
            'created_at' : self.created_at.isoformat(),
            'updated_at' : self.updated_at.isoformat(),
        }

    def __repr__(self):
        return f'<Event {self.title} @ {self.start_time}>'


class Attendance(Base, db.Model):
    """
    Coach-recorded attendance for an Event.
    PRESENT | ABSENT | EXCUSED per student per event.
    UNIQUE(event_id, student_id) — one record per student per event.
    """
    __tablename__ = 'attendance'
    __table_args__ = (
        UniqueConstraint('event_id', 'student_id', name='uq_attendance'),
        CheckConstraint(
            "status IN ('PRESENT','ABSENT','EXCUSED')",
            name='check_attendance_status'
        ),
    )

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id   = Column(
        UUID(as_uuid=True),
        ForeignKey('events.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    status      = Column(String(10), default='ABSENT', nullable=False)
    recorded_by = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True
    )
    recorded_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    event   = relationship('Event', back_populates='attendances')
    student = relationship('User', foreign_keys=[student_id])
    recorder = relationship('User', foreign_keys=[recorded_by])

    def to_dict(self) -> dict:
        return {
            'id'          : str(self.id),
            'event_id'    : str(self.event_id),
            'student_id'  : str(self.student_id),
            'student_name': self.student.full_name if self.student else None,
            'status'      : self.status,
            'recorded_by' : str(self.recorded_by) if self.recorded_by else None,
            'recorded_at' : self.recorded_at.isoformat(),
        }


class EventRSVP(Base, db.Model):
    """Student RSVP to an event. UNIQUE(event_id, student_id)."""
    __tablename__ = 'event_rsvps'
    __table_args__ = (
        UniqueConstraint('event_id', 'student_id', name='uq_event_rsvp'),
    )

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id   = Column(
        UUID(as_uuid=True),
        ForeignKey('events.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    student_id = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    event   = relationship('Event', back_populates='rsvps')
    student = relationship('User', foreign_keys=[student_id])

    def to_dict(self) -> dict:
        return {
            'id'          : str(self.id),
            'event_id'    : str(self.event_id),
            'student_id'  : str(self.student_id),
            'student_name': self.student.full_name if self.student else None,
            'created_at'  : self.created_at.isoformat(),
        }