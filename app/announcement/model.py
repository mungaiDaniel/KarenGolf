import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Text, Boolean, ForeignKey, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


class Announcement(Base, db.Model):
    """
    Platform-wide or academy-scoped announcement.
    is_public=True: visible on the public landing page (no auth).
    is_public=False: visible only to authenticated academy members.
    Types: Event | System | News  (from blueprint mock data)
    Priority: HIGH | NORMAL  (HIGH shows red side-bar indicator)
    """
    __tablename__ = 'announcements'
    __table_args__ = (
        CheckConstraint(
            "type IN ('Event','System','News')",
            name='check_announcement_type'
        ),
        CheckConstraint(
            "priority IN ('HIGH','NORMAL')",
            name='check_announcement_priority'
        ),
    )

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    author_id  = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='SET NULL'), nullable=True
    )
    # NULL academy_id = platform-wide; set for academy-scoped posts
    academy_id = Column(
        UUID(as_uuid=True),
        ForeignKey('academies.id', ondelete='CASCADE'), nullable=True
    )

    title     = Column(String(200), nullable=False)
    body      = Column(Text, nullable=False)
    type      = Column(String(10), default='News', nullable=False)
    priority  = Column(String(10), default='NORMAL', nullable=False)
    is_public = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow, nullable=False
    )

    author  = relationship('User', foreign_keys=[author_id])
    academy = relationship('Academy', foreign_keys=[academy_id])

    def to_dict(self) -> dict:
        return {
            'id'         : str(self.id),
            'author_id'  : str(self.author_id) if self.author_id else None,
            'author_name': self.author.full_name if self.author else 'System',
            'author_role': self.author.role.value if self.author else 'ADMIN',
            'academy_id' : str(self.academy_id) if self.academy_id else None,
            'title'      : self.title,
            'body'       : self.body,
            'type'       : self.type,
            'priority'   : self.priority,
            'is_public'  : self.is_public,
            'created_at' : self.created_at.isoformat(),
            'updated_at' : self.updated_at.isoformat(),
        }

    def __repr__(self):
        return f'<Announcement {self.title} [{self.type}]>'