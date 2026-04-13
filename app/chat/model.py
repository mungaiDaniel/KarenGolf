import uuid
import datetime

from sqlalchemy import (
    Column, String, DateTime, Text, ForeignKey, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database.database import db
from base_model import Base


class Channel(Base, db.Model):
    """
    A chat channel belonging to an academy.
    Type ACADEMY: general academy channel.
    Type TOURNAMENT: attached to a specific tournament.
    RBAC:
      COACH/STUDENT → read + write
      PARENT        → read ONLY (critical child-safety feature)
    """
    __tablename__ = 'channels'
    __table_args__ = (
        CheckConstraint(
            "type IN ('ACADEMY','TOURNAMENT')",
            name='check_channel_type'
        ),
    )

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    academy_id = Column(
        UUID(as_uuid=True),
        ForeignKey('academies.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    name       = Column(String(100), nullable=False)
    type       = Column(String(15), default='ACADEMY', nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    messages = relationship(
        'Message', back_populates='channel',
        cascade='all, delete-orphan', lazy='dynamic'
    )

    def to_dict(self) -> dict:
        return {
            'id'        : str(self.id),
            'academy_id': str(self.academy_id),
            'name'      : self.name,
            'type'      : self.type,
            'created_at': self.created_at.isoformat(),
        }


class Message(Base, db.Model):
    """
    A single message in a Channel.
    sender_id is always stored — prevents sender spoofing.
    """
    __tablename__ = 'messages'

    id         = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    channel_id = Column(
        UUID(as_uuid=True),
        ForeignKey('channels.id', ondelete='CASCADE'),
        nullable=False, index=True
    )
    sender_id  = Column(
        UUID(as_uuid=True),
        ForeignKey('users.id', ondelete='CASCADE'),
        nullable=False
    )
    content    = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    channel = relationship('Channel', back_populates='messages')
    sender  = relationship('User', foreign_keys=[sender_id])

    def to_dict(self) -> dict:
        return {
            'id'          : str(self.id),
            'channel_id'  : str(self.channel_id),
            'sender_id'   : str(self.sender_id),
            'sender_name' : self.sender.full_name if self.sender else None,
            'sender_role' : self.sender.role.value if self.sender else None,
            'content'     : self.content,
            'created_at'  : self.created_at.isoformat(),
        }